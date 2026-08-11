"""Database Service — writes standard tables to PostgreSQL.

- Creates the target database if it doesn't exist
- Inserts data using async SQLAlchemy with batch operations
- NEVER constructs SQL strings from user/LLM input — only ORM operations
- Manages transactions and rollback on failure
"""

from __future__ import annotations

from uuid import UUID

import pandas as pd
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from clinical_import_agent.db.base import Base
from clinical_import_agent.db.session import engine, async_session_factory
from clinical_import_agent.db.models import (
    Patient,
    Encounter,
    Sample,
    LabItem,
    CultureItem,
    ImagingItem,
    PathogenDetection,
    QualityEvidence,
    ClinicalContext,
    Interpretation,
    MappingReview,
    ImportIssue as ImportIssueORM,
)
from clinical_import_agent.models.schemas import (
    MappingPlan,
    QualityReview,
    ImportIssue,
)
from clinical_import_agent.utils.logging import get_logger

logger = get_logger(__name__)

# ── Map table name → ORM class ────────────────────────────

_TABLE_REGISTRY: dict[str, type] = {
    "patient": Patient,
    "encounter": Encounter,
    "sample": Sample,
    "lab_item": LabItem,
    "culture_item": CultureItem,
    "imaging_item": ImagingItem,
    "pathogen_detection": PathogenDetection,
    "quality_evidence": QualityEvidence,
    "clinical_context": ClinicalContext,
    "interpretation": Interpretation,
}


class DBService:
    """Writes standardized data to PostgreSQL using ORM-only operations."""

    # ── schema management ──────────────────────────────────

    async def ensure_database(self) -> bool:
        """Auto-create the database if it doesn't exist.

        Connects to the ``postgres`` maintenance database, checks for the
        target database, and creates it if missing.  Returns True if the
        database was created, False if it already existed.
        """
        import asyncpg
        from urllib.parse import urlparse, urlunparse
        from clinical_import_agent.config import get_settings

        settings = get_settings()
        parsed = urlparse(settings.database_url)
        db_name = parsed.path.lstrip("/")

        # Build a connection URL pointing at the 'postgres' maintenance DB
        maintenance_parts = (
            parsed.scheme,
            f"{parsed.username}:{parsed.password}@" if parsed.username else "",
            parsed.hostname or "",
            f":{parsed.port}" if parsed.port else "",
            "/postgres",
            "",
            "",
        )
        maintenance_url = f"postgresql://{maintenance_parts[1]}{maintenance_parts[2]}{maintenance_parts[3]}/postgres"

        try:
            conn = await asyncpg.connect(maintenance_url)
            try:
                exists = await conn.fetchval(
                    "SELECT 1 FROM pg_database WHERE datname = $1", db_name
                )
                if not exists:
                    await conn.execute(
                        f'CREATE DATABASE "{db_name}" OWNER "{parsed.username}"'
                    )
                    logger.info("Created database '%s'", db_name)
                    return True
                logger.info("Database '%s' already exists", db_name)
                return False
            finally:
                await conn.close()
        except Exception as exc:
            logger.warning("Could not auto-create database '%s': %s", db_name, exc)
            raise

    async def ensure_schema(self) -> None:
        """Create the three PostgreSQL schemas and all tables (no destructive ops)."""
        # Schemas must exist before tables are created because some ORM
        # models reference cross-schema foreign keys.
        async with engine.begin() as conn:
            await conn.execute(text("CREATE SCHEMA IF NOT EXISTS clinical"))
            await conn.execute(text("CREATE SCHEMA IF NOT EXISTS audit"))
            await conn.execute(text("CREATE SCHEMA IF NOT EXISTS agent"))
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Database schemas and tables verified/created.")

    # ── data ingestion ─────────────────────────────────────

    async def _dedup_patients(
        self,
        session: AsyncSession,
        df: pd.DataFrame,
    ) -> tuple[pd.DataFrame, set[str]]:
        """Return (new_patients_df, existing_patient_ids).

        Queries the database for already-existing patient IDs and removes
        them from the DataFrame before insert.  This ensures that repeat
        uploads from the same hospital don't create duplicate patient
        records.

        The dedup key is ``patient_id`` because it is deterministically
        derived from ``hospital_code + inpatient_no`` by the LLM-generated
        transformation code (via ``make_patient_id()``).
        """
        if "patient_id" not in df.columns or len(df) == 0:
            return df, set()

        incoming_ids: set[str] = set(df["patient_id"].dropna().astype(str))

        # Batch query: which of these already exist?
        existing_ids: set[str] = set()
        id_list = list(incoming_ids)
        batch_size = 500
        for i in range(0, len(id_list), batch_size):
            batch = id_list[i : i + batch_size]
            stmt = (
                text("SELECT patient_id FROM clinical.patient WHERE patient_id = ANY(:ids)")
                .bindparams(ids=batch)
            )
            result = await session.execute(stmt)
            existing_ids.update(row[0] for row in result.fetchall())

        new_count = len(incoming_ids) - len(existing_ids)
        dup_count = len(existing_ids)
        if dup_count > 0:
            logger.info(
                "Patient dedup: %d incoming, %d already exist, %d new",
                len(incoming_ids), dup_count, new_count,
            )

        if new_count == 0:
            return pd.DataFrame(columns=df.columns), existing_ids

        # Keep only new patients
        new_df = df[~df["patient_id"].astype(str).isin(existing_ids)].copy()
        return new_df, existing_ids

    async def write_tables(
        self,
        tables: dict[str, pd.DataFrame],
        batch_size: int = 1000,
    ) -> dict[str, int]:
        """Write all standard tables to PostgreSQL with patient dedup.

        The ``patient`` table is written first with deduplication: rows
        whose ``patient_id`` already exists in the database are skipped.
        All other tables are written in dependency order.
        """
        written: dict[str, int] = {}

        async with async_session_factory() as session:
            async with session.begin():
                # ── Patient table first (FK target) with dedup ───
                if "patient" in tables:
                    model = _TABLE_REGISTRY["patient"]
                    deduped_df, _ = await self._dedup_patients(session, tables["patient"])
                    if len(deduped_df) > 0:
                        count = await self._insert_dataframe(session, model, deduped_df, batch_size)
                    else:
                        count = 0
                    written["patient"] = count
                    logger.info("Wrote %d new rows to 'patient' (%d duplicates skipped)",
                                count, len(tables["patient"]) - count)

                # ── Remaining tables ─────────────────────────
                for tname, df in tables.items():
                    if tname == "patient":
                        continue
                    if tname not in _TABLE_REGISTRY:
                        logger.warning("Unknown table '%s' — skipping", tname)
                        continue

                    model = _TABLE_REGISTRY[tname]
                    count = await self._insert_dataframe(session, model, df, batch_size)
                    written[tname] = count
                    logger.info("Wrote %d rows to '%s'", count, tname)

        total = sum(written.values())
        logger.info("Database write complete: %d rows across %d tables", total, len(written))
        return written

    async def write_audit_records(
        self,
        task_id: UUID,
        mapping_plan: MappingPlan,
        quality_review: QualityReview,
        import_issues: list[ImportIssue],
    ) -> None:
        """Persist audit trail records (mapping_review + import_issue)."""
        async with async_session_factory() as session:
            async with session.begin():
                # Mapping review records
                for m in mapping_plan.mappings:
                    session.add(MappingReview(
                        import_task_id=task_id,
                        source_file=m.source_file,
                        source_field=", ".join(m.source_fields),
                        target_table=m.target_table,
                        target_field=m.target_field,
                        transform_rule=m.transform_rule,
                        confidence=m.confidence,
                    ))

                # Import issue records
                normalized_issues = [
                    ImportIssue.model_validate(issue) if isinstance(issue, dict) else issue
                    for issue in import_issues
                ]
                for iss in normalized_issues + quality_review.issues:
                    session.add(ImportIssueORM(
                        import_task_id=task_id,
                        source_file=iss.source_file,
                        field_name=iss.field_name,
                        issue_type=iss.issue_type,
                        severity=iss.severity,
                        description=iss.description,
                        fixed="yes" if iss.fixed else "no",
                        fix_description=iss.fix_description,
                    ))

            logger.info(
                "Audit records written: %d mappings, %d issues",
                len(mapping_plan.mappings),
                len(import_issues) + len(quality_review.issues),
            )

    # ── internals ──────────────────────────────────────────

    async def _insert_dataframe(
        self,
        session: AsyncSession,
        model: type,
        df: pd.DataFrame,
        batch_size: int,
    ) -> int:
        """Insert a DataFrame into the given ORM model's table.

        Uses ORM bulk-insert — NO raw SQL construction.
        """
        # Map DataFrame columns to ORM column names
        orm_cols = {c.name for c in model.__table__.columns}
        df_cols = [c for c in df.columns if c in orm_cols]

        if not df_cols:
            logger.warning("No matching columns for table '%s'", model.__tablename__)
            return 0

        records = df[df_cols].to_dict(orient="records")
        total = 0

        for i in range(0, len(records), batch_size):
            batch = records[i : i + batch_size]
            # Replace NaN with None for SQL compatibility
            clean_batch = [
                {k: (None if pd.isna(v) else v) for k, v in row.items()}
                for row in batch
            ]
            # Use ORM insert — safe from SQL injection
            stmt = model.__table__.insert().values(clean_batch)
            await session.execute(stmt)
            total += len(clean_batch)

        return total
