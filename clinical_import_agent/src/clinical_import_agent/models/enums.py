"""Enums used across the application."""

from __future__ import annotations

from enum import Enum


class FileFormat(str, Enum):
    """Recognised file formats."""

    XLSX = "xlsx"
    XLS = "xls"
    CSV = "csv"
    TSV = "tsv"
    SEMICOLON_CSV = "semicolon_csv"
    PDF = "pdf"
    ZIP = "zip"
    TAR = "tar"
    TGZ = "tgz"
    UNKNOWN = "unknown"


class TaskStatus(str, Enum):
    """Import task lifecycle states."""

    PENDING = "pending"
    UPLOADING = "uploading"
    PARSING = "parsing"
    BUILDING_INVENTORY = "building_inventory"
    ANALYZING = "analyzing"          # LLM is thinking
    GENERATING_CODE = "generating_code"
    VALIDATING = "validating"        # AST check
    TRANSFORMING = "transforming"
    PRIVACY_CHECK = "privacy_check"
    QUALITY_CHECK = "quality_check"
    DRY_RUN_READY = "dry_run_ready"   # awaiting user confirmation
    IMPORTING = "importing"           # writing to DB
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class IssueSeverity(str, Enum):
    """Severity level of a quality or import issue."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class IssueType(str, Enum):
    """Known categories of import / quality issues."""

    # Parsing
    PARSE_ERROR = "parse_error"
    ENCODING_ERROR = "encoding_error"
    FORMAT_NOT_RECOGNIZED = "format_not_recognized"

    # Quality
    AGE_NOT_NUMERIC = "age_not_numeric"
    NULL_NON_STANDARD = "null_non_standard"
    DATE_INVALID = "date_invalid"
    TEST_GROUP_ANOMALY = "test_group_anomaly"
    ITEM_NAME_RESULT_SWAPPED = "item_name_result_swapped"
    ITEM_RESULT_EMPTY = "item_result_empty"
    LINKAGE_BROKEN = "linkage_broken"
    ID_EMPTY = "id_empty"
    ID_DUPLICATE = "id_duplicate"
    TYPE_MISMATCH = "type_mismatch"

    # Privacy
    PII_DETECTED = "pii_detected"
    QUASI_IDENTIFIER = "quasi_identifier"

    # Security
    AST_VALIDATION_FAILED = "ast_validation_failed"
    CODE_EXECUTION_ERROR = "code_execution_error"

    # LLM
    LLM_RESPONSE_INVALID = "llm_response_invalid"
    LLM_TIMEOUT = "llm_timeout"

    # General
    UNEXPECTED = "unexpected"


class PrivacyRisk(str, Enum):
    """Privacy risk level for a field."""

    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    DIRECT_IDENTIFIER = "direct_identifier"


class FieldSemantic(str, Enum):
    """Candidate semantic categories for source fields."""

    PATIENT_ID = "patient_id"
    PATIENT_NAME = "patient_name"
    GENDER = "gender"
    AGE = "age"
    BIRTH_DATE = "birth_date"
    INPATIENT_NO = "inpatient_no"
    SCREENING_NO = "screening_no"
    SAMPLE_ID = "sample_id"
    SAMPLE_TYPE = "sample_type"
    SAMPLE_SITE = "sample_site"
    COLLECTION_DATE = "collection_date"
    TEST_GROUP = "test_group"
    ITEM_NAME = "item_name"
    ITEM_RESULT = "item_result"
    RESULT_UNIT = "result_unit"
    REFERENCE_RANGE = "reference_range"
    ABNORMAL_FLAG = "abnormal_flag"
    TEST_DATE = "test_date"
    ORGANISM = "organism"
    ANTIBIOTIC = "antibiotic"
    SENSITIVITY = "sensitivity"
    IMAGING_MODALITY = "imaging_modality"
    FINDING = "finding"
    DIAGNOSIS = "diagnosis"
    DOCTOR_NAME = "doctor_name"
    DEPARTMENT = "department"
    PATHOGEN_NAME = "pathogen_name"
    READS_COUNT = "reads_count"
    UNKNOWN = "unknown"
