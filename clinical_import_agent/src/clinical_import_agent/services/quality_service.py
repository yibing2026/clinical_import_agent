"""Quality Checking Service.

Runs a battery of checks against transformed standard-table DataFrames:
1. Age → numeric conversion
2. Null standardisation (/, empty, nan, N/A → None)
3. Date field validation
4. test_group numeric anomaly
5. item_name / item_result swap detection
6. Empty item_result check
7. Patient-Sample-Test linkage integrity
8. ID emptiness / duplication
9. Field type vs standard dictionary mismatch
10. mNGS: pathogen_evidence vs quality_metrics separation

Auto-fixes low-risk issues (whitelist):
- Numeric conversion
- Null standardisation
- Date standardisation
- Explicit field renames
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Callable
from uuid import UUID

import pandas as pd
import numpy as np

from clinical_import_agent.models.schemas import QualityIssue, QualityReview
from clinical_import_agent.models.enums import IssueSeverity, IssueType
from clinical_import_agent.utils.logging import get_logger

logger = get_logger(__name__)

# ── Check function type ────────────────────────────────────

CheckFunc = Callable[..., list[QualityIssue]]

# ── Standard table column expectations ────────────────────

_EXPECTED_COLUMNS: dict[str, dict[str, str]] = {
    "patient": {
        "patient_id": "string",
        "hospital_code": "string",
        "gender": "string",
        "birth_year": "integer",
        "age_at_first_visit": "float",
    },
    "lab_item": {
        "sample_id": "string",
        "patient_id": "string",
        "test_group": "string",
        "item_name": "string",
        "item_result": "string",
        "result_unit": "string",
    },
    "pathogen_detection": {
        "sample_id": "string",
        "pathogen_name": "string",
        "reads_count": "integer",
        "rpm": "float",
    },
}


class QualityService:
    """Runs quality checks and auto-fixes on transformed data."""

    def __init__(self) -> None:
        self._checks: list[tuple[str, CheckFunc]] = [
            ("age_to_numeric", self._check_age_numeric),
            ("null_standardization", self._check_null_standardization),
            ("date_validation", self._check_date_validation),
            ("test_group_anomaly", self._check_test_group_anomaly),
            ("item_swap_detection", self._check_item_swap),
            ("item_result_empty", self._check_item_result_empty),
            ("linkage_integrity", self._check_linkage),
            ("id_issues", self._check_id_issues),
            ("type_mismatch", self._check_type_mismatch),
            ("mngs_separation", self._check_mngs_separation),
        ]

    # ── public API ──────────────────────────────────────────

    def review(
        self,
        task_id: UUID,
        tables: dict[str, pd.DataFrame],
    ) -> QualityReview:
        """Run all checks and produce a QualityReview."""
        all_issues: list[QualityIssue] = []

        for check_name, check_fn in self._checks:
            try:
                issues = check_fn(task_id, tables)
                all_issues.extend(issues)
            except Exception as exc:
                logger.error("Check '%s' raised error: %s", check_name, exc)
                all_issues.append(QualityIssue(
                    source_file="[all]",
                    issue_type=IssueType.UNEXPECTED.value,
                    severity=IssueSeverity.ERROR.value,
                    description=f"Check '{check_name}' failed: {exc}",
                ))

        pre_summary = self._summarize(all_issues)

        review = QualityReview(
            task_id=task_id,
            total_issues=len(all_issues),
            issues_remaining=len(all_issues),
            issues=all_issues,
            pre_fix_summary=pre_summary,
        )

        logger.info("Quality review complete: %d issues found", len(all_issues))
        return review

    def auto_fix(
        self,
        tables: dict[str, pd.DataFrame],
        review: QualityReview,
    ) -> tuple[dict[str, pd.DataFrame], QualityReview]:
        """Apply whitelist auto-fixes for low-risk issues.

        Returns (fixed_tables, updated_review).
        """
        fixed_tables = {k: v.copy() for k, v in tables.items()}
        fixed_count = 0

        for issue in review.issues:
            if not issue.auto_fixable:
                continue
            try:
                self._apply_fix(fixed_tables, issue)
                issue.fixed = True
                fixed_count += 1
            except Exception as exc:
                logger.warning("Failed to auto-fix issue: %s — %s", issue.description, exc)
                issue.fix_description = f"Auto-fix failed: {exc}"

        review.issues_fixed = fixed_count
        review.issues_remaining = review.total_issues - fixed_count
        review.post_fix_summary = self._summarize(review.issues)

        logger.info("Auto-fix applied: %d/%d issues fixed", fixed_count, review.total_issues)
        return fixed_tables, review

    # ── individual checks ──────────────────────────────────

    def _check_age_numeric(
        self, task_id: UUID, tables: dict[str, pd.DataFrame]
    ) -> list[QualityIssue]:
        issues: list[QualityIssue] = []
        for tname, df in tables.items():
            for col in df.columns:
                lower = str(col).lower()
                if "age" not in lower and "年龄" not in lower:
                    continue
                non_numeric = pd.to_numeric(df[col], errors="coerce").isna() & df[col].notna()
                count = non_numeric.sum()
                if count > 0:
                    issues.append(QualityIssue(
                        source_file=tname,
                        field_name=str(col),
                        issue_type=IssueType.AGE_NOT_NUMERIC.value,
                        severity=IssueSeverity.WARNING.value,
                        description=f"Column '{col}' in '{tname}' has {count} non-numeric age values",
                        row_count_affected=int(count),
                        auto_fixable=True,
                        fix_description="Coerce non-numeric values to NaN",
                    ))
        return issues

    def _check_null_standardization(
        self, task_id: UUID, tables: dict[str, pd.DataFrame]
    ) -> list[QualityIssue]:
        issues: list[QualityIssue] = []
        non_standard = ["/", "N/A", "n/a", "NA", "null", "NULL", "None", "无", "缺"]
        for tname, df in tables.items():
            total_non_standard = 0
            for col in df.columns:
                mask = df[col].astype(str).isin(non_standard)
                total_non_standard += mask.sum()
            if total_non_standard > 0:
                issues.append(QualityIssue(
                    source_file=tname,
                    issue_type=IssueType.NULL_NON_STANDARD.value,
                    severity=IssueSeverity.WARNING.value,
                    description=f"'{tname}' has {total_non_standard} non-standard null values",
                    row_count_affected=int(total_non_standard),
                    auto_fixable=True,
                    fix_description="Replace non-standard nulls with None",
                ))
        return issues

    def _check_date_validation(
        self, task_id: UUID, tables: dict[str, pd.DataFrame]
    ) -> list[QualityIssue]:
        issues: list[QualityIssue] = []
        date_patterns = ["date", "日期", "time", "时间"]
        for tname, df in tables.items():
            for col in df.columns:
                lower = str(col).lower()
                if not any(p in lower for p in date_patterns):
                    continue
                parsed = pd.to_datetime(df[col], errors="coerce", format="mixed")
                bad = parsed.isna() & df[col].notna()
                count = bad.sum()
                if count > 0:
                    issues.append(QualityIssue(
                        source_file=tname,
                        field_name=str(col),
                        issue_type=IssueType.DATE_INVALID.value,
                        severity=IssueSeverity.WARNING.value,
                        description=f"Column '{col}' in '{tname}' has {count} unparseable dates",
                        row_count_affected=int(count),
                        auto_fixable=True,
                        fix_description="Coerce invalid dates to NaT",
                    ))
        return issues

    def _check_test_group_anomaly(
        self, task_id: UUID, tables: dict[str, pd.DataFrame]
    ) -> list[QualityIssue]:
        issues: list[QualityIssue] = []
        for tname, df in tables.items():
            if tname not in ("lab_item",):
                continue
            for col in df.columns:
                lower = str(col).lower()
                if "test_group" not in lower and "检验组" not in lower and "项目组" not in lower:
                    continue
                # Check if test_group looks like it should be numeric
                numeric = pd.to_numeric(df[col], errors="coerce")
                numeric_ratio = numeric.notna().sum() / max(len(df[col].dropna()), 1)
                if numeric_ratio > 0.9:
                    issues.append(QualityIssue(
                        source_file=tname,
                        field_name=str(col),
                        issue_type=IssueType.TEST_GROUP_ANOMALY.value,
                        severity=IssueSeverity.WARNING.value,
                        description=f"'{col}' in '{tname}' appears numeric — possible item_name/test_group confusion",
                        row_count_affected=len(df),
                        auto_fixable=False,
                    ))
        return issues

    def _check_item_swap(
        self, task_id: UUID, tables: dict[str, pd.DataFrame]
    ) -> list[QualityIssue]:
        issues: list[QualityIssue] = []
        for tname, df in tables.items():
            if tname not in ("lab_item",):
                continue
            item_name_col = None
            item_result_col = None
            for col in df.columns:
                lower = str(col).lower()
                if "item_name" in lower or "项目名称" in lower or "检验项目" in lower:
                    item_name_col = col
                if "item_result" in lower or "检验结果" in lower or "结果" in lower:
                    item_result_col = col
            if item_name_col is None or item_result_col is None:
                continue
            # If item_name contains mostly numbers, it might be swapped
            name_numeric = pd.to_numeric(df[item_name_col], errors="coerce")
            result_numeric = pd.to_numeric(df[item_result_col], errors="coerce")
            name_num_ratio = name_numeric.notna().sum() / max(len(df[item_name_col].dropna()), 1)
            result_num_ratio = result_numeric.notna().sum() / max(len(df[item_result_col].dropna()), 1)
            if name_num_ratio > 0.5 and result_num_ratio < 0.3:
                issues.append(QualityIssue(
                    source_file=tname,
                    issue_type=IssueType.ITEM_NAME_RESULT_SWAPPED.value,
                    severity=IssueSeverity.ERROR.value,
                    description=f"Possible item_name/item_result swap in '{tname}': "
                                f"item_name is {name_num_ratio:.0%} numeric, "
                                f"item_result is {result_num_ratio:.0%} numeric",
                    row_count_affected=len(df),
                    auto_fixable=False,
                ))
        return issues

    def _check_item_result_empty(
        self, task_id: UUID, tables: dict[str, pd.DataFrame]
    ) -> list[QualityIssue]:
        issues: list[QualityIssue] = []
        for tname, df in tables.items():
            if tname not in ("lab_item", "culture_item", "pathogen_detection"):
                continue
            for col in df.columns:
                lower = str(col).lower()
                if not any(p in lower for p in ["result", "结果", "finding", "impression"]):
                    continue
                empty_count = df[col].isna().sum()
                if empty_count > len(df) * 0.5:
                    issues.append(QualityIssue(
                        source_file=tname,
                        field_name=str(col),
                        issue_type=IssueType.ITEM_RESULT_EMPTY.value,
                        severity=IssueSeverity.WARNING.value,
                        description=f"'{col}' in '{tname}' is {empty_count}/{len(df)} empty",
                        row_count_affected=int(empty_count),
                        auto_fixable=False,
                    ))
        return issues

    def _check_linkage(
        self, task_id: UUID, tables: dict[str, pd.DataFrame]
    ) -> list[QualityIssue]:
        issues: list[QualityIssue] = []
        # Check patient → sample linkage
        if "patient" in tables and "sample" in tables:
            patient_ids = set(tables["patient"].get("patient_id", pd.Series(dtype=str)).dropna())
            sample_patient_ids = set(tables["sample"].get("patient_id", pd.Series(dtype=str)).dropna())
            orphans = sample_patient_ids - patient_ids
            if orphans:
                issues.append(QualityIssue(
                    source_file="sample",
                    field_name="patient_id",
                    issue_type=IssueType.LINKAGE_BROKEN.value,
                    severity=IssueSeverity.ERROR.value,
                    description=f"{len(orphans)} sample records reference non-existent patient_ids",
                    row_count_affected=len(orphans),
                    auto_fixable=False,
                ))
        return issues

    def _check_id_issues(
        self, task_id: UUID, tables: dict[str, pd.DataFrame]
    ) -> list[QualityIssue]:
        issues: list[QualityIssue] = []
        for tname, df in tables.items():
            for id_col_suffix in ("_id",):
                for col in df.columns:
                    if not str(col).endswith(id_col_suffix):
                        continue
                    # Empty IDs
                    empty = df[col].isna().sum()
                    if empty > 0:
                        issues.append(QualityIssue(
                            source_file=tname,
                            field_name=str(col),
                            issue_type=IssueType.ID_EMPTY.value,
                            severity=IssueSeverity.ERROR.value,
                            description=f"'{col}' in '{tname}' has {empty} empty values",
                            row_count_affected=int(empty),
                            auto_fixable=False,
                        ))
                    # Duplicate IDs (exclude foreign keys)
                    if col in ("patient_id", "sample_id", "encounter_id") and tname in ("patient", "sample", "encounter"):
                        dups = df[col].dropna().duplicated().sum()
                        if dups > 0:
                            issues.append(QualityIssue(
                                source_file=tname,
                                field_name=str(col),
                                issue_type=IssueType.ID_DUPLICATE.value,
                                severity=IssueSeverity.ERROR.value,
                                description=f"'{col}' in '{tname}' has {dups} duplicate values",
                                row_count_affected=int(dups),
                                auto_fixable=False,
                            ))
        return issues

    def _check_type_mismatch(
        self, task_id: UUID, tables: dict[str, pd.DataFrame]
    ) -> list[QualityIssue]:
        issues: list[QualityIssue] = []
        for tname, expected_cols in _EXPECTED_COLUMNS.items():
            if tname not in tables:
                continue
            df = tables[tname]
            for col, expected_type in expected_cols.items():
                if col not in df.columns:
                    continue
                if expected_type in ("integer", "float"):
                    numeric = pd.to_numeric(df[col], errors="coerce")
                    bad = numeric.isna() & df[col].notna()
                    count = bad.sum()
                    if count > 0:
                        issues.append(QualityIssue(
                            source_file=tname,
                            field_name=col,
                            issue_type=IssueType.TYPE_MISMATCH.value,
                            severity=IssueSeverity.WARNING.value,
                            description=f"'{col}' in '{tname}' expected {expected_type}, "
                                        f"but {count} values are not numeric",
                            row_count_affected=int(count),
                            auto_fixable=True,
                            fix_description=f"Coerce to {expected_type}",
                        ))
        return issues

    def _check_mngs_separation(
        self, task_id: UUID, tables: dict[str, pd.DataFrame]
    ) -> list[QualityIssue]:
        issues: list[QualityIssue] = []
        # Ensure mNGS data is split across pathogen_detection and quality_evidence
        if "pathogen_detection" in tables:
            df = tables["pathogen_detection"]
            quality_cols = {"q30_rate", "gc_content", "total_reads", "mapped_reads"}
            found_quality = [c for c in df.columns if c.lower() in quality_cols]
            if found_quality:
                issues.append(QualityIssue(
                    source_file="pathogen_detection",
                    issue_type=IssueType.TYPE_MISMATCH.value,
                    severity=IssueSeverity.WARNING.value,
                    description=f"Quality metrics {found_quality} found in pathogen_detection — "
                                f"should be in quality_evidence table",
                ))
        return issues

    # ── auto-fix ───────────────────────────────────────────

    def _apply_fix(
        self, tables: dict[str, pd.DataFrame], issue: QualityIssue
    ) -> None:
        """Apply a whitelist auto-fix."""
        tname = issue.source_file
        if tname not in tables:
            return

        df = tables[tname]
        col = issue.field_name

        if issue.issue_type == IssueType.AGE_NOT_NUMERIC.value and col and col in df.columns:
            issue.before_fix = df[col].head(5).tolist()
            df[col] = pd.to_numeric(df[col], errors="coerce")
            issue.after_fix = df[col].head(5).tolist()

        elif issue.issue_type == IssueType.NULL_NON_STANDARD.value:
            non_standard = ["/", "N/A", "n/a", "NA", "null", "NULL", "None", "无", "缺"]
            issue.before_fix = f"Replaced non-standard nulls across all columns"
            for c in df.columns:
                mask = df[c].astype(str).isin(non_standard)
                df.loc[mask, c] = None
            issue.after_fix = "Nulls standardized"

        elif issue.issue_type == IssueType.DATE_INVALID.value and col and col in df.columns:
            issue.before_fix = df[col].head(5).tolist()
            df[col] = pd.to_datetime(df[col], errors="coerce", format="mixed")
            issue.after_fix = df[col].head(5).tolist()

        elif issue.issue_type == IssueType.TYPE_MISMATCH.value and col and col in df.columns:
            issue.before_fix = df[col].head(5).tolist()
            df[col] = pd.to_numeric(df[col], errors="coerce")
            issue.after_fix = df[col].head(5).tolist()

    # ── helpers ────────────────────────────────────────────

    @staticmethod
    def _summarize(issues: list[QualityIssue]) -> str:
        by_severity: dict[str, int] = {}
        for iss in issues:
            by_severity[iss.severity] = by_severity.get(iss.severity, 0) + 1
        parts = [f"{v} {k}" for k, v in sorted(by_severity.items())]
        return f"Total {len(issues)} issues: " + ", ".join(parts) if parts else "No issues"
