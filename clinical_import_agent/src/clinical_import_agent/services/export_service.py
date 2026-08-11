"""Export Service — bundles all artifacts for download.

Produces:
- Standardised database tables (CSV inside zip)
- Mapping plan (JSON)
- Quality review (JSON)
- Import issues (JSON)
- Agent-generated transformation program (Python file)
- JSONL file for downstream model training
"""

from __future__ import annotations

import io
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

import pandas as pd

from clinical_import_agent.config import get_settings
from clinical_import_agent.models.schemas import (
    MappingPlan,
    QualityReview,
    ImportIssue,
    ExportManifest,
)
from clinical_import_agent.utils.logging import get_logger

logger = get_logger(__name__)


class ExportService:
    """Bundles all import artifacts into a downloadable zip archive."""

    def __init__(self) -> None:
        self._export_dir = get_settings().upload_dir / "_exports"
        self._export_dir.mkdir(parents=True, exist_ok=True)

    def export(
        self,
        task_id: UUID,
        hospital_code: str,
        hospital_name: str,
        tables: dict[str, pd.DataFrame],
        mapping_plan: MappingPlan,
        quality_review: QualityReview,
        import_issues: list[ImportIssue],
    ) -> Path:
        """Create a zip archive containing all artifacts.

        Returns the path to the generated zip file.
        """
        zip_path = self._export_dir / f"{task_id}_export.zip"

        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            # 1. Standard tables as CSV
            for tname, df in tables.items():
                csv_buf = io.StringIO()
                df.to_csv(csv_buf, index=False, encoding="utf-8-sig")
                zf.writestr(f"tables/{tname}.csv", csv_buf.getvalue())

            # 2. Mapping plan
            zf.writestr(
                "mapping_plan.json",
                mapping_plan.model_dump_json(indent=2, exclude={"transformation_program"}),
            )

            # 3. Transformation program
            zf.writestr(
                "transformation_program.py",
                mapping_plan.transformation_program or "# No program generated",
            )

            # 4. Quality review
            zf.writestr(
                "quality_review.json",
                quality_review.model_dump_json(indent=2),
            )

            # 5. Import issues
            issues_data = [i.model_dump(mode="json") for i in import_issues]
            zf.writestr(
                "import_issues.json",
                json.dumps(issues_data, indent=2, ensure_ascii=False),
            )

            # 6. JSONL for model training
            jsonl = self._build_jsonl(
                task_id, hospital_code, hospital_name,
                tables, mapping_plan, quality_review, import_issues,
            )
            zf.writestr("training_data.jsonl", jsonl)

            # 7. Manifest
            manifest = ExportManifest(
                task_id=task_id,
                hospital_code=hospital_code,
                hospital_name=hospital_name,
                exported_at=datetime.now(timezone.utc),
                standard_tables=list(tables.keys()),
                mapping_plan_included=True,
                quality_review_included=True,
                import_issues_included=True,
                programs_included=True,
                jsonl_included=True,
            )
            zf.writestr("manifest.json", manifest.model_dump_json(indent=2))

        logger.info("Export written to %s", zip_path)
        return zip_path

    # ── JSONL builder ──────────────────────────────────────

    def _build_jsonl(
        self,
        task_id: UUID,
        hospital_code: str,
        hospital_name: str,
        tables: dict[str, pd.DataFrame],
        mapping_plan: MappingPlan,
        quality_review: QualityReview,
        import_issues: list[ImportIssue],
    ) -> str:
        """Build JSONL for downstream model training.

        Each line records one mapping decision with context useful for
        fine-tuning an LLM to perform better clinical data mapping.
        """
        lines: list[str] = []

        for mapping in mapping_plan.mappings:
            record: dict[str, Any] = {
                "task_id": str(task_id),
                "hospital_code": hospital_code,
                "source_file": mapping.source_file,
                "source_sheet": mapping.source_sheet,
                "source_fields": mapping.source_fields,
                "target_table": mapping.target_table,
                "target_field": mapping.target_field,
                "transform_rule": mapping.transform_rule,
                "confidence": mapping.confidence,
                "quality_issues": len(quality_review.issues),
                "total_import_issues": len(import_issues),
            }
            # Ensure no newlines in JSONL — replace with space
            json_str = json.dumps(record, ensure_ascii=False)
            json_str = json_str.replace("\n", " ").replace("\r", " ")
            lines.append(json_str)

        return "\n".join(lines)
