"""Stable, privacy-preserving ID generation for patients, samples, encounters."""

from __future__ import annotations

import hashlib
import uuid

from clinical_import_agent.config import get_settings


def _namespace_uuid(hospital_code: str) -> uuid.UUID:
    """Derive a deterministic namespace UUID from the hospital code."""
    return uuid.uuid5(uuid.NAMESPACE_DNS, f"clinical-import.{hospital_code}")


def _hash_id(*parts: str) -> str:
    """SHA-256 hash of concatenated parts, truncated to 16 hex chars."""
    joined = "|".join(parts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:16]


def generate_patient_id(
    hospital_code: str,
    original_id: str | None = None,
    *extra_parts: str,
) -> str:
    """Generate a stable, hospital-scoped patient ID.

    If *original_id* is provided it becomes the main input; otherwise a
    random UUID is used.  The hospital_code is always included so IDs from
    different hospitals never collide.
    """
    salt = get_settings().pseudonym_salt
    base = original_id or str(uuid.uuid4())
    return f"P-{_hash_id(hospital_code, salt, base, *extra_parts)}"


def generate_sample_id(
    hospital_code: str,
    original_sample_id: str | None = None,
    patient_id: str | None = None,
    *extra_parts: str,
) -> str:
    """Generate a stable, hospital-scoped sample ID."""
    salt = get_settings().pseudonym_salt
    base = original_sample_id or str(uuid.uuid4())
    patient_part = patient_id or ""
    return f"S-{_hash_id(hospital_code, salt, base, patient_part, *extra_parts)}"


def generate_encounter_id(
    hospital_code: str,
    original_encounter_id: str | None = None,
    patient_id: str | None = None,
    *extra_parts: str,
) -> str:
    """Generate a stable, hospital-scoped encounter ID."""
    salt = get_settings().pseudonym_salt
    base = original_encounter_id or str(uuid.uuid4())
    patient_part = patient_id or ""
    return f"E-{_hash_id(hospital_code, salt, base, patient_part, *extra_parts)}"
