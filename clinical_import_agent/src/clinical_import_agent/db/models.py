"""Standard-table ORM models matching the clinical data schema.

Tables are organised into three PostgreSQL schemas:

    clinical  — 10 standard tables (patient, encounter, sample, lab_item,
                culture_item, imaging_item, pathogen_detection,
                quality_evidence, clinical_context, interpretation)
    audit     — 2 audit-trail tables (mapping_review, import_issue)
    agent     — 3 runtime / persistence tables (task_record,
                conversation_record, conversation_summary)
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import (
    Column,
    DateTime,
    Date,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Index,
    func,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from clinical_import_agent.db.base import Base


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ═══════════════════════════════════════════════════════════════════
# Schema name constants (keep in one place so they're easy to change)
# ═══════════════════════════════════════════════════════════════════

CLINICAL_SCHEMA = "clinical"
AUDIT_SCHEMA    = "audit"
AGENT_SCHEMA    = "agent"


# ═══════════════════════════════════════════════════════════════════
# ── clinical.patient ──────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════

class Patient(Base):
    __tablename__ = "patient"
    __table_args__ = (
        UniqueConstraint("patient_id", "namespace", name="uq_patient_id_namespace"),
        Index("ix_patient_hospital", "hospital_code"),
        {"schema": CLINICAL_SCHEMA},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    patient_id = Column(String(128), nullable=False, index=True, comment="Generated stable patient ID")
    hospital_code = Column(String(50), nullable=False, index=True)
    namespace = Column(String(128), nullable=False, comment="ID namespace (e.g. hospital_code)")
    gender = Column(String(10), nullable=True)
    birth_year = Column(Integer, nullable=True)
    age_at_first_visit = Column(Float, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


# ═══════════════════════════════════════════════════════════════════
# ── clinical.encounter ────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════

class Encounter(Base):
    __tablename__ = "encounter"
    __table_args__ = (
        Index("ix_encounter_patient", "patient_id"),
        {"schema": CLINICAL_SCHEMA},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    encounter_id = Column(String(128), nullable=False, index=True)
    patient_id = Column(UUID(as_uuid=True), ForeignKey(f"{CLINICAL_SCHEMA}.patient.id"), nullable=False, index=True)
    hospital_code = Column(String(50), nullable=False)
    visit_date = Column(Date, nullable=True)
    department = Column(String(200), nullable=True)
    encounter_type = Column(String(50), nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    patient = relationship("Patient")


# ═══════════════════════════════════════════════════════════════════
# ── clinical.sample ───────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════

class Sample(Base):
    __tablename__ = "sample"
    __table_args__ = (
        Index("ix_sample_patient", "patient_id"),
        Index("ix_sample_hospital", "hospital_code"),
        {"schema": CLINICAL_SCHEMA},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    sample_id = Column(String(128), nullable=False, index=True)
    patient_id = Column(UUID(as_uuid=True), ForeignKey(f"{CLINICAL_SCHEMA}.patient.id"), nullable=False, index=True)
    encounter_id = Column(UUID(as_uuid=True), ForeignKey(f"{CLINICAL_SCHEMA}.encounter.id"), nullable=True, index=True)
    hospital_code = Column(String(50), nullable=False)
    sample_type = Column(String(100), nullable=True)
    sample_site = Column(String(200), nullable=True)
    collection_date = Column(Date, nullable=True)
    received_date = Column(Date, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    patient = relationship("Patient")
    encounter = relationship("Encounter")


# ═══════════════════════════════════════════════════════════════════
# ── clinical.lab_item ─────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════

class LabItem(Base):
    __tablename__ = "lab_item"
    __table_args__ = (
        Index("ix_lab_item_sample", "sample_id"),
        Index("ix_lab_item_test_group", "test_group"),
        {"schema": CLINICAL_SCHEMA},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    sample_id = Column(UUID(as_uuid=True), ForeignKey(f"{CLINICAL_SCHEMA}.sample.id"), nullable=False, index=True)
    patient_id = Column(UUID(as_uuid=True), ForeignKey(f"{CLINICAL_SCHEMA}.patient.id"), nullable=False, index=True)
    test_group = Column(String(200), nullable=True)
    item_name = Column(String(500), nullable=False)
    item_result = Column(Text, nullable=True)
    result_unit = Column(String(50), nullable=True)
    reference_range = Column(String(200), nullable=True)
    abnormal_flag = Column(String(20), nullable=True)
    test_date = Column(Date, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    sample = relationship("Sample")
    patient = relationship("Patient")


# ═══════════════════════════════════════════════════════════════════
# ── clinical.culture_item ─────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════

class CultureItem(Base):
    __tablename__ = "culture_item"
    __table_args__ = (
        Index("ix_culture_item_sample", "sample_id"),
        {"schema": CLINICAL_SCHEMA},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    sample_id = Column(UUID(as_uuid=True), ForeignKey(f"{CLINICAL_SCHEMA}.sample.id"), nullable=False, index=True)
    patient_id = Column(UUID(as_uuid=True), ForeignKey(f"{CLINICAL_SCHEMA}.patient.id"), nullable=False, index=True)
    organism = Column(String(500), nullable=True)
    specimen_type = Column(String(200), nullable=True)
    colony_count = Column(String(100), nullable=True)
    antibiotic = Column(String(200), nullable=True)
    sensitivity = Column(String(50), nullable=True)
    test_date = Column(Date, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    sample = relationship("Sample")
    patient = relationship("Patient")


# ═══════════════════════════════════════════════════════════════════
# ── clinical.imaging_item ─────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════

class ImagingItem(Base):
    __tablename__ = "imaging_item"
    __table_args__ = (
        Index("ix_imaging_item_sample", "sample_id"),
        {"schema": CLINICAL_SCHEMA},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    sample_id = Column(UUID(as_uuid=True), ForeignKey(f"{CLINICAL_SCHEMA}.sample.id"), nullable=False, index=True)
    patient_id = Column(UUID(as_uuid=True), ForeignKey(f"{CLINICAL_SCHEMA}.patient.id"), nullable=False, index=True)
    modality = Column(String(50), nullable=True)
    body_region = Column(String(200), nullable=True)
    finding = Column(Text, nullable=True)
    impression = Column(Text, nullable=True)
    study_date = Column(Date, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    sample = relationship("Sample")
    patient = relationship("Patient")


# ═══════════════════════════════════════════════════════════════════
# ── clinical.pathogen_detection  (mNGS) ───────────────────────────
# ═══════════════════════════════════════════════════════════════════

class PathogenDetection(Base):
    __tablename__ = "pathogen_detection"
    __table_args__ = (
        Index("ix_pathogen_sample", "sample_id"),
        Index("ix_pathogen_name", "pathogen_name"),
        {"schema": CLINICAL_SCHEMA},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    sample_id = Column(UUID(as_uuid=True), ForeignKey(f"{CLINICAL_SCHEMA}.sample.id"), nullable=False, index=True)
    patient_id = Column(UUID(as_uuid=True), ForeignKey(f"{CLINICAL_SCHEMA}.patient.id"), nullable=False, index=True)
    pathogen_name = Column(String(500), nullable=False)
    taxonomy_level = Column(String(50), nullable=True)
    reads_count = Column(Integer, nullable=True)
    rpm = Column(Float, nullable=True)
    relative_abundance = Column(Float, nullable=True)
    confidence = Column(Float, nullable=True)
    detection_method = Column(String(100), nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    sample = relationship("Sample")
    patient = relationship("Patient")


# ═══════════════════════════════════════════════════════════════════
# ── clinical.quality_evidence  (mNGS) ─────────────────────────────
# ═══════════════════════════════════════════════════════════════════

class QualityEvidence(Base):
    __tablename__ = "quality_evidence"
    __table_args__ = (
        Index("ix_quality_evidence_sample", "sample_id"),
        {"schema": CLINICAL_SCHEMA},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    sample_id = Column(UUID(as_uuid=True), ForeignKey(f"{CLINICAL_SCHEMA}.sample.id"), nullable=False, index=True)
    total_reads = Column(Integer, nullable=True)
    mapped_reads = Column(Integer, nullable=True)
    q30_rate = Column(Float, nullable=True)
    gc_content = Column(Float, nullable=True)
    internal_control = Column(String(200), nullable=True)
    sequencing_platform = Column(String(200), nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    sample = relationship("Sample")


# ═══════════════════════════════════════════════════════════════════
# ── clinical.clinical_context ─────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════

class ClinicalContext(Base):
    __tablename__ = "clinical_context"
    __table_args__ = (
        Index("ix_clinical_context_patient", "patient_id"),
        {"schema": CLINICAL_SCHEMA},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    patient_id = Column(UUID(as_uuid=True), ForeignKey(f"{CLINICAL_SCHEMA}.patient.id"), nullable=False, index=True)
    encounter_id = Column(UUID(as_uuid=True), ForeignKey(f"{CLINICAL_SCHEMA}.encounter.id"), nullable=True, index=True)
    chief_complaint = Column(Text, nullable=True)
    diagnosis = Column(Text, nullable=True)
    immune_status = Column(String(200), nullable=True)
    antibiotics_used = Column(Text, nullable=True)
    colonization_risk = Column(String(200), nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    patient = relationship("Patient")
    encounter = relationship("Encounter")


# ═══════════════════════════════════════════════════════════════════
# ── clinical.interpretation  (mNGS) ───────────────────────────────
# ═══════════════════════════════════════════════════════════════════

class Interpretation(Base):
    __tablename__ = "interpretation"
    __table_args__ = (
        Index("ix_interpretation_sample", "sample_id"),
        {"schema": CLINICAL_SCHEMA},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    sample_id = Column(UUID(as_uuid=True), ForeignKey(f"{CLINICAL_SCHEMA}.sample.id"), nullable=False, index=True)
    patient_id = Column(UUID(as_uuid=True), ForeignKey(f"{CLINICAL_SCHEMA}.patient.id"), nullable=False, index=True)
    conclusion = Column(Text, nullable=True)
    pathogen_significance = Column(String(200), nullable=True)
    contamination_assessment = Column(String(200), nullable=True)
    reviewer = Column(String(100), nullable=True)
    review_date = Column(Date, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    sample = relationship("Sample")
    patient = relationship("Patient")


# ═══════════════════════════════════════════════════════════════════
# ── audit.mapping_review ──────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════

class MappingReview(Base):
    __tablename__ = "mapping_review"
    __table_args__ = (
        Index("ix_mapping_review_task", "import_task_id"),
        {"schema": AUDIT_SCHEMA},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    import_task_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    source_file = Column(String(500), nullable=False)
    source_field = Column(String(500), nullable=False)
    target_table = Column(String(200), nullable=True)
    target_field = Column(String(200), nullable=True)
    transform_rule = Column(Text, nullable=True)
    confidence = Column(Float, nullable=True)
    reviewed = Column(String(20), default="pending")
    created_at = Column(DateTime, server_default=func.now())


# ═══════════════════════════════════════════════════════════════════
# ── audit.import_issue ────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════

class ImportIssue(Base):
    __tablename__ = "import_issue"
    __table_args__ = (
        Index("ix_import_issue_task", "import_task_id"),
        {"schema": AUDIT_SCHEMA},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    import_task_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    source_file = Column(String(500), nullable=False)
    field_name = Column(String(500), nullable=True)
    issue_type = Column(String(100), nullable=False)
    severity = Column(String(20), nullable=False, default="info")
    description = Column(Text, nullable=True)
    fixed = Column(String(20), default="no")
    fix_description = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())


# ═══════════════════════════════════════════════════════════════════
# ── agent.task_record ─────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════

class TaskRecord(Base):
    __tablename__ = "task_record"
    __table_args__ = (
        Index("ix_task_record_status", "status"),
        Index("ix_task_record_hospital", "hospital_code"),
        {"schema": AGENT_SCHEMA},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    task_id = Column(UUID(as_uuid=True), nullable=False, unique=True, index=True)
    hospital_name = Column(String(200), nullable=False)
    hospital_code = Column(String(50), nullable=False)
    status = Column(String(50), nullable=False, default="pending")
    progress_pct = Column(Float, default=0.0)
    current_step = Column(String(200), default="")
    file_count = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)

    # Pipeline intermediate results (JSONB)
    inventory_json = Column(JSONB, nullable=True)
    mapping_plan_json = Column(JSONB, nullable=True)
    quality_review_json = Column(JSONB, nullable=True)
    dry_run_result_json = Column(JSONB, nullable=True)
    privacy_actions_json = Column(JSONB, nullable=True)

    export_path = Column(String(1000), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


# ═══════════════════════════════════════════════════════════════════
# ── agent.conversation_record ─────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════

class ConversationRecord(Base):
    __tablename__ = "conversation_record"
    __table_args__ = (
        Index("ix_conversation_session", "session_id", "created_at"),
        {"schema": AGENT_SCHEMA},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    session_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    task_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)
    metadata_json = Column(JSONB, default={})
    created_at = Column(DateTime, server_default=func.now())


# ═══════════════════════════════════════════════════════════════════
# ── agent.conversation_summary ────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════

class ConversationSummary(Base):
    __tablename__ = "conversation_summary"
    __table_args__ = (
        Index("ix_summary_session", "session_id", "created_at"),
        {"schema": AGENT_SCHEMA},
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    session_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    summary_text = Column(Text, nullable=False)
    start_message_idx = Column(Integer, nullable=False)
    end_message_idx = Column(Integer, nullable=False)
    token_count = Column(Integer, default=0)
    created_at = Column(DateTime, server_default=func.now())
