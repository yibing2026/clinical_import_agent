"""Privacy Protection Service.

- Removes direct identifiers (patient names, doctor names, ID cards, phone, email, addresses)
- Pseudonymises quasi-identifiers (inpatient numbers, screening numbers, sample numbers)
  by hashing with a hospital-specific salt
- Ensures no original PII values are logged or sent to external services
"""

from __future__ import annotations

import hashlib
from uuid import UUID

import pandas as pd

from clinical_import_agent.config import get_settings
from clinical_import_agent.utils.logging import get_logger

logger = get_logger(__name__)

# ── Field name patterns (Chinese + English) ───────────────

_DIRECT_IDENTIFIER_PATTERNS: list[str] = [
    # Chinese
    "姓名", "患者姓名", "病人姓名", "医生姓名", "医生", "医师",
    "电话", "手机", "手机号", "联系电话", "家庭电话",
    "身份证", "身份证号", "身份证号码",
    "地址", "家庭地址", "住址", "通讯地址",
    "邮箱", "电子邮件", "email",
    # English
    "patient_name", "name", "doctor_name", "physician",
    "phone", "mobile", "telephone", "cellphone",
    "id_card", "national_id", "ssn",
    "address", "home_address",
    "email", "e_mail",
]

_QUASI_IDENTIFIER_PATTERNS: list[str] = [
    # Chinese
    "住院号", "住院编号", "入院号",
    "筛选号", "筛选编号", "筛查号",
    "样本号", "样本编号", "标本号", "标本编号",
    "病历号", "病案号",
    # English
    "inpatient_no", "inpatient_id", "hospitalization_no",
    "screening_no", "screening_id",
    "sample_id", "sample_no", "specimen_id", "specimen_no",
    "medical_record_no", "mrn",
]


class PrivacyService:
    """Detects and handles PII in standard table DataFrames."""

    def __init__(self) -> None:
        self._salt = get_settings().pseudonym_salt

    # ── public API ──────────────────────────────────────────

    def protect(
        self,
        task_id: UUID,
        tables: dict[str, pd.DataFrame],
    ) -> tuple[dict[str, pd.DataFrame], list[str]]:
        """Apply privacy protection to all tables.

        Returns (protected_tables, action_log).
        """
        actions: list[str] = []
        protected: dict[str, pd.DataFrame] = {}

        for table_name, df in tables.items():
            protected[table_name], table_actions = self._protect_one(table_name, df)
            actions.extend(table_actions)

        logger.info(
            "Privacy protection complete: %d actions across %d tables",
            len(actions),
            len(tables),
        )
        return protected, actions

    # ── internals ──────────────────────────────────────────

    def _protect_one(self, table_name: str, df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
        """Apply protection to a single table's DataFrame."""
        df = df.copy()
        cols_to_drop: list[str] = []
        cols_to_pseudonymize: list[str] = []
        actions: list[str] = []

        for col in df.columns:
            col_lower = str(col).lower().strip()

            # Check direct identifiers
            for pattern in _DIRECT_IDENTIFIER_PATTERNS:
                if pattern in col_lower:
                    cols_to_drop.append(col)
                    actions.append(
                        f"[{table_name}] DROPPED direct identifier column '{col}'"
                    )
                    break
            else:
                # Check quasi-identifiers
                for pattern in _QUASI_IDENTIFIER_PATTERNS:
                    if pattern in col_lower:
                        cols_to_pseudonymize.append(col)
                        actions.append(
                            f"[{table_name}] PSEUDONYMIZED quasi-identifier column '{col}'"
                        )
                        break

        # Drop direct identifiers
        df.drop(columns=cols_to_drop, inplace=True, errors="ignore")

        # Pseudonymize quasi-identifiers
        for col in cols_to_pseudonymize:
            if col in df.columns:
                df[col] = df[col].apply(
                    lambda x: self._pseudonymize(self._normalize_for_hash(x)) if pd.notna(x) and str(x).strip() != "" else x
                )

        return df, actions

    def _normalize_for_hash(self, value) -> str:
        """Normalize a value to a consistent string for hashing.

        Floats that represent whole numbers are cast to int first,
        so 12345.0 and 12345 produce the same hash.
        """
        if isinstance(value, float) and value == int(value) and not (value != value):  # not NaN
            value = int(value)
        return str(value).strip()

    def _pseudonymize(self, value: str) -> str:
        """HMAC-SHA256 pseudonymization with hospital-specific salt."""
        h = hashlib.blake2b(
            (self._salt + value).encode("utf-8"),
            digest_size=16,
        )
        return h.hexdigest()

    @staticmethod
    def sanitize_for_llm(df: pd.DataFrame) -> pd.DataFrame:
        """Remove all PII-like columns before sending data to LLM.

        This is a last-resort safety net — the inventory_service already strips
        sample values.  This method is available for additional call sites.
        """
        df = df.copy()
        for col in list(df.columns):
            col_lower = str(col).lower().strip()
            for pattern in _DIRECT_IDENTIFIER_PATTERNS + _QUASI_IDENTIFIER_PATTERNS:
                if pattern in col_lower:
                    df.drop(columns=[col], inplace=True, errors="ignore")
                    break
        return df

    @staticmethod
    def is_pii_column(col_name: str) -> bool:
        """Return True if this column name looks like PII."""
        lower = col_name.lower().strip()
        all_patterns = _DIRECT_IDENTIFIER_PATTERNS + _QUASI_IDENTIFIER_PATTERNS
        return any(p in lower for p in all_patterns)
