"""Build the source_field_inventory from parsed files."""

from __future__ import annotations

import math
from typing import Any
from uuid import UUID

import pandas as pd

from clinical_import_agent.models.schemas import (
    SourceFieldEntry,
    SourceFileInventory,
    InventoryResult,
)
from clinical_import_agent.services.parser_service import ParseResult
from clinical_import_agent.utils.logging import get_logger

logger = get_logger(__name__)

# ── Heuristic semantic detection ──────────────────────────

_SEMANTIC_PATTERNS: dict[str, list[str]] = {
    "patient_id": ["patient_id", "patientid", "pt_id", "ptid", "病人id", "患者id", "患者编号"],
    "patient_name": ["patient_name", "name", "姓名", "患者姓名", "病人姓名"],
    "gender": ["gender", "sex", "性别"],
    "age": ["age", "年龄", "岁"],
    "birth_date": ["birth_date", "dob", "出生日期", "生日"],
    "inpatient_no": ["inpatient_no", "住院号", "住院编号", "入院号"],
    "screening_no": ["screening_no", "筛选号", "筛选编号", "筛查号"],
    "sample_id": ["sample_id", "样本号", "样本编号", "标本号", "标本编号"],
    "sample_type": ["sample_type", "样本类型", "标本类型"],
    "sample_site": ["sample_site", "采样部位", "标本部位"],
    "collection_date": ["collection_date", "采样日期", "收集日期", "取样日期"],
    "test_group": ["test_group", "检验组", "检查组", "项目组"],
    "item_name": ["item_name", "检验项目", "检查项目", "项目名称"],
    "item_result": ["item_result", "检验结果", "检查结果", "结果"],
    "result_unit": ["result_unit", "单位", "unit"],
    "reference_range": ["reference_range", "参考范围", "参考值", "reference"],
    "abnormal_flag": ["abnormal_flag", "异常标志", "flag"],
    "test_date": ["test_date", "检验日期", "检查日期", "报告日期"],
    "organism": ["organism", "病原菌", "菌种", "细菌"],
    "antibiotic": ["antibiotic", "抗生素", "抗菌素", "抗菌药物"],
    "sensitivity": ["sensitivity", "敏感性", "敏感度", "药敏"],
    "diagnosis": ["diagnosis", "诊断", "临床诊断"],
    "doctor_name": ["doctor_name", "医生", "医师", "主治医生"],
    "department": ["department", "科室", "部门"],
    "pathogen_name": ["pathogen_name", "病原体", "微生物"],
    "reads_count": ["reads_count", "reads数", "序列数", "reads"],
}

# ── Privacy risk patterns ─────────────────────────────────

_DIRECT_IDENTIFIER_PATTERNS = {
    "patient_name", "姓名", "患者姓名", "病人姓名", "医生姓名",
    "doctor_name", "医生", "医师", "phone", "电话", "手机",
    "id_card", "身份证", "address", "地址", "email", "邮箱",
}

_QUASI_IDENTIFIER_PATTERNS = {
    "inpatient_no", "住院号", "screening_no", "筛选号",
    "sample_id", "样本号", "标本号",
}


class InventoryService:
    """Scans parsed DataFrames and builds the source field inventory."""

    def build(self, task_id: UUID, hospital_code: str, parsed: list[ParseResult]) -> InventoryResult:
        """Create the full inventory from a list of ParseResults."""
        files: list[SourceFileInventory] = []
        total_fields = 0
        total_rows = 0

        for pr in parsed:
            if pr.is_empty:
                continue

            file_inv = self._inventory_one_file(pr)
            files.append(file_inv)
            total_fields += len(file_inv.fields)
            total_rows += file_inv.row_count

        return InventoryResult(
            task_id=task_id,
            hospital_code=hospital_code,
            files=files,
            total_fields=total_fields,
            total_rows=total_rows,
        )

    # ── internals ──────────────────────────────────────────

    def _inventory_one_file(self, pr: ParseResult) -> SourceFileInventory:
        fields: list[SourceFieldEntry] = []
        total_rows = 0
        total_cols = 0

        for sheet_name, df in pr.sheets.items():
            total_rows = max(total_rows, len(df))
            total_cols = max(total_cols, len(df.columns))

            for col in df.columns:
                series = df[col]
                entry = self._inventory_field(
                    file_name=pr.file_name,
                    file_path=pr.file_path,
                    sheet=sheet_name if len(pr.sheets) > 1 else None,
                    field_name=str(col),
                    series=series,
                )
                fields.append(entry)

        return SourceFileInventory(
            file_name=pr.file_name,
            file_path=pr.file_path,
            format=getattr(pr.format, "value", str(pr.format)),
            sheets=list(pr.sheets.keys()),
            row_count=total_rows,
            column_count=total_cols,
            fields=fields,
        )

    def _inventory_field(
        self,
        file_name: str,
        file_path: str,
        sheet: str | None,
        field_name: str,
        series: pd.Series,
    ) -> SourceFieldEntry:
        # Sample values (non-null, first 10)
        non_null = series.dropna()
        sample_values = non_null.head(10).tolist()

        # Missing ratio
        missing_ratio = 1.0 - (len(non_null) / max(len(series), 1))

        # Inferred type
        inferred_type = self._infer_type(series)

        # Candidate semantic
        candidate_semantic = self._detect_semantic(field_name)

        # Privacy risk
        privacy_risk = self._assess_privacy_risk(field_name)

        return SourceFieldEntry(
            file_name=file_name,
            file_path=file_path,
            sheet=sheet,
            field_name=field_name,
            sample_values=sample_values,
            inferred_type=inferred_type,
            missing_ratio=round(missing_ratio, 4),
            candidate_semantic=candidate_semantic,
            privacy_risk=privacy_risk,
        )

    @staticmethod
    def _infer_type(series: pd.Series) -> str:
        """Simple type inference: string, integer, float, date, boolean."""
        non_null = series.dropna()
        if len(non_null) == 0:
            return "string"

        # Try numeric
        numeric = pd.to_numeric(non_null, errors="coerce")
        if numeric.notna().sum() / len(non_null) > 0.8:
            if (numeric.dropna() == numeric.dropna().astype(int)).all():
                return "integer"
            return "float"

        # Try date
        try:
            dates = pd.to_datetime(non_null, errors="coerce", format="mixed")
            if dates.notna().sum() / len(non_null) > 0.8:
                return "date"
        except Exception:
            pass

        # Try boolean
        lower = non_null.astype(str).str.lower()
        bool_set = {"true", "false", "yes", "no", "是", "否", "1", "0", "阳性", "阴性"}
        if lower.isin(bool_set).sum() / len(non_null) > 0.8:
            return "boolean"

        return "string"

    @staticmethod
    def _detect_semantic(field_name: str) -> str:
        """Heuristic semantic detection based on field name patterns.

        Uses exact match against tokenized field names to avoid false
        matches like 'name' matching 'filename' or 'id' matching 'covid'.
        """
        lower = field_name.lower().strip()
        # Try exact match first (fast path)
        for semantic, patterns in _SEMANTIC_PATTERNS.items():
            if lower in patterns:
                return semantic
        # Try word-boundary sub-match: split on underscores and check tokens
        # e.g. "pt_id" → tokens ["pt", "id"] → matches "patient_id" via "id" token
        #       but "covid" → tokens ["covid"] → no match
        tokens = set(lower.replace("_", " ").replace("-", " ").split())
        for semantic, patterns in _SEMANTIC_PATTERNS.items():
            for pat in patterns:
                pat_tokens = set(pat.replace("_", " ").split())
                if tokens & pat_tokens:
                    return semantic
        return "unknown"

    @staticmethod
    def _assess_privacy_risk(field_name: str) -> str:
        """Heuristic privacy risk assessment."""
        lower = field_name.lower().strip()
        if any(p in lower for p in _DIRECT_IDENTIFIER_PATTERNS):
            return "direct_identifier"
        if any(p in lower for p in _QUASI_IDENTIFIER_PATTERNS):
            return "medium"
        return "none"
