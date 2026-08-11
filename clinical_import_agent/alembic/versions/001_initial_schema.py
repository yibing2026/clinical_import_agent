"""Initial schema — all clinical tables + audit tables + agent persistence tables.

Revision ID: 001
Revises: None
Create Date: 2026-08-03
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── Clinical tables ──────────────────────────────────────

    op.create_table(
        "patient",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("patient_id", sa.String(128), nullable=False, index=True),
        sa.Column("hospital_code", sa.String(50), nullable=False, index=True),
        sa.Column("namespace", sa.String(128), nullable=False),
        sa.Column("gender", sa.String(10), nullable=True),
        sa.Column("birth_year", sa.Integer(), nullable=True),
        sa.Column("age_at_first_visit", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
        sa.UniqueConstraint("patient_id", "namespace", name="uq_patient_id_namespace"),
    )
    op.create_index("ix_patient_hospital", "patient", ["hospital_code"])

    op.create_table(
        "encounter",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("encounter_id", sa.String(128), nullable=False, index=True),
        sa.Column("patient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("patient.id"), nullable=False),
        sa.Column("hospital_code", sa.String(50), nullable=False),
        sa.Column("visit_date", sa.Date(), nullable=True),
        sa.Column("department", sa.String(200), nullable=True),
        sa.Column("encounter_type", sa.String(50), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index("ix_encounter_patient", "encounter", ["patient_id"])

    op.create_table(
        "sample",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("sample_id", sa.String(128), nullable=False, index=True),
        sa.Column("patient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("patient.id"), nullable=False),
        sa.Column("encounter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("encounter.id"), nullable=True),
        sa.Column("hospital_code", sa.String(50), nullable=False),
        sa.Column("sample_type", sa.String(100), nullable=True),
        sa.Column("sample_site", sa.String(200), nullable=True),
        sa.Column("collection_date", sa.Date(), nullable=True),
        sa.Column("received_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index("ix_sample_patient", "sample", ["patient_id"])
    op.create_index("ix_sample_hospital", "sample", ["hospital_code"])

    op.create_table(
        "lab_item",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("sample_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("sample.id"), nullable=False),
        sa.Column("patient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("patient.id"), nullable=False),
        sa.Column("test_group", sa.String(200), nullable=True),
        sa.Column("item_name", sa.String(500), nullable=False),
        sa.Column("item_result", sa.Text(), nullable=True),
        sa.Column("result_unit", sa.String(50), nullable=True),
        sa.Column("reference_range", sa.String(200), nullable=True),
        sa.Column("abnormal_flag", sa.String(20), nullable=True),
        sa.Column("test_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index("ix_lab_item_sample", "lab_item", ["sample_id"])
    op.create_index("ix_lab_item_test_group", "lab_item", ["test_group"])

    op.create_table(
        "culture_item",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("sample_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("sample.id"), nullable=False),
        sa.Column("patient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("patient.id"), nullable=False),
        sa.Column("organism", sa.String(500), nullable=True),
        sa.Column("specimen_type", sa.String(200), nullable=True),
        sa.Column("colony_count", sa.String(100), nullable=True),
        sa.Column("antibiotic", sa.String(200), nullable=True),
        sa.Column("sensitivity", sa.String(50), nullable=True),
        sa.Column("test_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index("ix_culture_item_sample", "culture_item", ["sample_id"])

    op.create_table(
        "imaging_item",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("sample_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("sample.id"), nullable=False),
        sa.Column("patient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("patient.id"), nullable=False),
        sa.Column("modality", sa.String(50), nullable=True),
        sa.Column("body_region", sa.String(200), nullable=True),
        sa.Column("finding", sa.Text(), nullable=True),
        sa.Column("impression", sa.Text(), nullable=True),
        sa.Column("study_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index("ix_imaging_item_sample", "imaging_item", ["sample_id"])

    op.create_table(
        "pathogen_detection",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("sample_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("sample.id"), nullable=False),
        sa.Column("patient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("patient.id"), nullable=False),
        sa.Column("pathogen_name", sa.String(500), nullable=False),
        sa.Column("taxonomy_level", sa.String(50), nullable=True),
        sa.Column("reads_count", sa.Integer(), nullable=True),
        sa.Column("rpm", sa.Float(), nullable=True),
        sa.Column("relative_abundance", sa.Float(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("detection_method", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index("ix_pathogen_sample", "pathogen_detection", ["sample_id"])
    op.create_index("ix_pathogen_name", "pathogen_detection", ["pathogen_name"])

    op.create_table(
        "quality_evidence",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("sample_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("sample.id"), nullable=False),
        sa.Column("total_reads", sa.Integer(), nullable=True),
        sa.Column("mapped_reads", sa.Integer(), nullable=True),
        sa.Column("q30_rate", sa.Float(), nullable=True),
        sa.Column("gc_content", sa.Float(), nullable=True),
        sa.Column("internal_control", sa.String(200), nullable=True),
        sa.Column("sequencing_platform", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index("ix_quality_evidence_sample", "quality_evidence", ["sample_id"])

    op.create_table(
        "clinical_context",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("patient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("patient.id"), nullable=False),
        sa.Column("encounter_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("encounter.id"), nullable=True),
        sa.Column("chief_complaint", sa.Text(), nullable=True),
        sa.Column("diagnosis", sa.Text(), nullable=True),
        sa.Column("immune_status", sa.String(200), nullable=True),
        sa.Column("antibiotics_used", sa.Text(), nullable=True),
        sa.Column("colonization_risk", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index("ix_clinical_context_patient", "clinical_context", ["patient_id"])

    op.create_table(
        "interpretation",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("sample_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("sample.id"), nullable=False),
        sa.Column("patient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("patient.id"), nullable=False),
        sa.Column("conclusion", sa.Text(), nullable=True),
        sa.Column("pathogen_significance", sa.String(200), nullable=True),
        sa.Column("contamination_assessment", sa.String(200), nullable=True),
        sa.Column("reviewer", sa.String(100), nullable=True),
        sa.Column("review_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index("ix_interpretation_sample", "interpretation", ["sample_id"])

    # ── Audit tables ─────────────────────────────────────────

    op.create_table(
        "mapping_review",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("import_task_id", postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("source_file", sa.String(500), nullable=False),
        sa.Column("source_field", sa.String(500), nullable=False),
        sa.Column("target_table", sa.String(200), nullable=True),
        sa.Column("target_field", sa.String(200), nullable=True),
        sa.Column("transform_rule", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("reviewed", sa.String(20), default="pending"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index("ix_mapping_review_task", "mapping_review", ["import_task_id"])

    op.create_table(
        "import_issue",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("import_task_id", postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("source_file", sa.String(500), nullable=False),
        sa.Column("field_name", sa.String(500), nullable=True),
        sa.Column("issue_type", sa.String(100), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False, server_default="info"),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("fixed", sa.String(20), server_default="no"),
        sa.Column("fix_description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index("ix_import_issue_task", "import_issue", ["import_task_id"])

    # ── Agent persistence tables (NEW) ────────────────────────

    op.create_table(
        "task_record",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=False, unique=True, index=True),
        sa.Column("hospital_name", sa.String(200), nullable=False),
        sa.Column("hospital_code", sa.String(50), nullable=False),
        sa.Column("status", sa.String(50), nullable=False, server_default="pending"),
        sa.Column("progress_pct", sa.Float(), server_default="0.0"),
        sa.Column("current_step", sa.String(200), server_default=""),
        sa.Column("file_count", sa.Integer(), server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("inventory_json", postgresql.JSONB(), nullable=True),
        sa.Column("mapping_plan_json", postgresql.JSONB(), nullable=True),
        sa.Column("quality_review_json", postgresql.JSONB(), nullable=True),
        sa.Column("dry_run_result_json", postgresql.JSONB(), nullable=True),
        sa.Column("privacy_actions_json", postgresql.JSONB(), nullable=True),
        sa.Column("export_path", sa.String(1000), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index("ix_task_record_status", "task_record", ["status"])
    op.create_index("ix_task_record_hospital", "task_record", ["hospital_code"])

    op.create_table(
        "conversation_record",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("metadata_json", postgresql.JSONB(), server_default="{}"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index("ix_conversation_session", "conversation_record", ["session_id", "created_at"])

    op.create_table(
        "conversation_summary",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("summary_text", sa.Text(), nullable=False),
        sa.Column("start_message_idx", sa.Integer(), nullable=False),
        sa.Column("end_message_idx", sa.Integer(), nullable=False),
        sa.Column("token_count", sa.Integer(), server_default="0"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index("ix_summary_session", "conversation_summary", ["session_id", "created_at"])


def downgrade() -> None:
    op.drop_table("conversation_summary")
    op.drop_table("conversation_record")
    op.drop_table("task_record")
    op.drop_table("import_issue")
    op.drop_table("mapping_review")
    op.drop_table("interpretation")
    op.drop_table("clinical_context")
    op.drop_table("quality_evidence")
    op.drop_table("pathogen_detection")
    op.drop_table("imaging_item")
    op.drop_table("culture_item")
    op.drop_table("lab_item")
    op.drop_table("sample")
    op.drop_table("encounter")
    op.drop_table("patient")
