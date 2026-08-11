"""Transformation Service — executes validated transformation programs.

Takes parsed source DataFrames, feeds them into the sandbox, and returns
standard-table DataFrames ready for privacy, quality, and database layers.
"""

from __future__ import annotations

from uuid import UUID

import pandas as pd

from clinical_import_agent.models.schemas import MappingPlan
from clinical_import_agent.services.parser_service import ParseResult
from clinical_import_agent.security.sandbox import Sandbox
from clinical_import_agent.utils.logging import get_logger

logger = get_logger(__name__)


class TransformService:
    """Executes validated transformation programs in the sandbox."""

    def transform(
        self,
        task_id: UUID,
        plan: MappingPlan,
        parsed_files: list[ParseResult],
    ) -> dict[str, pd.DataFrame]:
        """Execute the transformation program against parsed source data.

        Returns a dict mapping standard table names to DataFrames.
        """
        # Build source_data dict: keys are "{file_path}/{sheet}"
        source_data: dict[str, pd.DataFrame] = {}
        for pr in parsed_files:
            if pr.is_empty:
                continue
            for sheet_name, df in pr.sheets.items():
                key = f"{pr.file_path}/{sheet_name}" if sheet_name != "data" else pr.file_path
                # Avoid duplicate keys
                if key in source_data:
                    key = f"{key}_{len(source_data)}"
                source_data[key] = df

        logger.info(
            "Executing transformation: %d source DataFrames → %d target tables",
            len(source_data),
            len(plan.target_tables),
        )

        try:
            result = Sandbox.execute(plan.transformation_program, source_data)
        except (ValueError, RuntimeError) as exc:
            logger.error("Transformation failed: %s", exc)
            raise

        # Log output shapes
        for table_name, df in result.items():
            logger.info("  → %s: %d rows × %d cols", table_name, *df.shape)

        return result
