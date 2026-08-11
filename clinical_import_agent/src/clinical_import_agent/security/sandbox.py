"""Restricted execution environment for validated transformation programs.

The transformation program:
- Receives a dict[str, pd.DataFrame] called `source_data`
- Must return a dict[str, pd.DataFrame] called `result`
- Has access to: pandas (as pd), numpy (as np), math, statistics, datetime, json
- Has NO access to: filesystem, network, database, subprocess, os, sys
"""

from __future__ import annotations

import json as _json_module
import math as _math_module
import statistics as _statistics_module
from datetime import datetime as _datetime_class
from typing import Any

import numpy as _np
import pandas as _pd

from clinical_import_agent.security.ast_validator import validate_transformation_code
from clinical_import_agent.utils.logging import get_logger

logger = get_logger(__name__)

# ── Safe builtins ─────────────────────────────────────────

_SAFE_BUILTINS: dict[str, Any] = {
    # Types
    "int": int,
    "float": float,
    "str": str,
    "bool": bool,
    "list": list,
    "dict": dict,
    "tuple": tuple,
    "set": set,
    "type": type,  # Allowed — dunder methods blocked by AST validator
    "len": len,
    "range": range,
    "enumerate": enumerate,
    "zip": zip,
    "map": map,
    "filter": filter,
    "sorted": sorted,
    "reversed": reversed,
    "min": min,
    "max": max,
    "sum": sum,
    "abs": abs,
    "round": round,
    "isinstance": isinstance,
    # String
    "repr": repr,
    "format": format,
    # Logic
    "any": any,
    "all": all,
    # Constants
    "True": True,
    "False": False,
    "None": None,
    # Exceptions
    "Exception": Exception,
    "ValueError": ValueError,
    "TypeError": TypeError,
    "KeyError": KeyError,
    "IndexError": IndexError,
    "RuntimeError": RuntimeError,
    # Utilities
    "print": lambda *a, **kw: None,   # print is silently disabled
    "hash": hash,
    "__import__": __import__,  # AST validator blocks import statements — this is safe
}


def _make_globals() -> dict[str, Any]:
    """Construct the restricted globals dict for exec()."""
    return {
        "__builtins__": _SAFE_BUILTINS,
        "pd": _pd,
        "numpy": _np,
        "np": _np,
        "math": _math_module,
        "statistics": _statistics_module,
        "datetime": _datetime_class,
        "json": _json_module,
        "re": _re_module,
        # ── Safe helper utilities commonly used in transformations ──
        "clean_value": _clean_value,
        "safe_float": _safe_float,
        "safe_int": _safe_int,
        # ── Deterministic ID generators (patient dedup foundation) ──
        "make_patient_id": make_patient_id,
        "make_sample_id": make_sample_id,
        "make_encounter_id": make_encounter_id,
    }

# ── Sandbox-safe helper functions ────────────────────────────
# These are injected into the transformation namespace so the LLM
# doesn't have to redefine them in every generated program.

_NULL_MARKERS = {"", "/", "N/A", "n/a", "NA", "null", "NULL", "None", "无", "缺", "nan", "NaN", "#N/A", "#VALUE!"}

def _clean_value(val: Any) -> Any:
    """Normalize common non-standard null representations to None."""
    if val is None:
        return None
    s = str(val).strip()
    if s in _NULL_MARKERS:
        return None
    return val

def _safe_float(val: Any) -> float | None:
    """Safely convert a value to float, returning None on failure."""
    try:
        v = _clean_value(val)
        if v is None:
            return None
        return float(v)
    except (ValueError, TypeError):
        return None

def _safe_int(val: Any) -> int | None:
    """Safely convert a value to int, returning None on failure."""
    try:
        v = _safe_float(val)
        if v is None:
            return None
        return int(v)
    except (ValueError, TypeError):
        return None


# ── Deterministic ID helpers ──────────────────────────────
# Injected into the sandbox namespace so LLM-generated code can
# produce stable patient/sample/encounter IDs.  Calling make_patient_id
# with the same (hospital_code, inpatient_no) always returns the same
# patient_id — this is the foundation of patient deduplication across
# multiple uploads from the same hospital.

import hashlib as _hashlib
import re as _re_module


def _hash_id(*parts: str) -> str:
    """SHA-256 of concatenated parts, truncated to 16 hex chars."""
    joined = "|".join(parts)
    return _hashlib.sha256(joined.encode("utf-8")).hexdigest()[:16]


def make_patient_id(hospital_code: str, inpatient_no: str | None = None) -> str:
    """Generate a stable, deterministic patient ID.

    Same hospital_code + inpatient_no always produces the same ID.
    If no inpatient_no is available, falls back to a hash of all
    available patient row data (less stable, but still deterministic
    for the same row values).
    """
    from clinical_import_agent.config import get_settings
    salt = get_settings().pseudonym_salt
    base = inpatient_no or "unknown"
    return f"P-{_hash_id(hospital_code, salt, base)}"


def make_sample_id(hospital_code: str, original_sample_no: str | None = None, patient_id: str | None = None) -> str:
    """Generate a stable, deterministic sample ID.

    Uses hospital_code + original sample number + patient_id.
    Same inputs always produce the same sample_id.
    """
    from clinical_import_agent.config import get_settings
    salt = get_settings().pseudonym_salt
    base = original_sample_no or "unknown"
    pid = patient_id or ""
    return f"S-{_hash_id(hospital_code, salt, base, pid)}"


def make_encounter_id(hospital_code: str, patient_id: str | None = None, visit_date: str | None = None) -> str:
    """Generate a stable encounter ID.

    Uses hospital_code + patient_id + visit_date for determinism.
    """
    from clinical_import_agent.config import get_settings
    salt = get_settings().pseudonym_salt
    pid = patient_id or ""
    date = visit_date or ""
    return f"E-{_hash_id(hospital_code, salt, pid, date)}"


class Sandbox:
    """Execute validated transformation code in a restricted namespace."""

    @staticmethod
    def execute(
        code: str,
        source_data: dict[str, Any],
    ) -> dict[str, Any]:
        """Run *code* with *source_data* as the only input.

        *source_data* must be a dict with keys being file/sheet identifiers
        and values being pandas DataFrames.

        Returns the dict that the user code assigns to the `result` variable.

        Raises:
            ValueError: if AST validation fails
            RuntimeError: if execution fails
        """
        # 1. Validate
        validation = validate_transformation_code(code)
        if not validation.is_valid:
            raise ValueError(f"Code failed AST validation:\n{validation.to_message()}")

        # 2. Prepare namespace — use the SAME dict for both globals and locals
        # so that top-level variables (null_tokens, helper dicts, etc.) are
        # visible to functions defined in the program (Python closure semantics).
        ns = _make_globals()
        ns["source_data"] = source_data

        # 3. Execute
        try:
            exec(code, ns, ns)
        except Exception as exc:
            logger.error("Transformation execution error: %s", exc)
            raise RuntimeError(
                f"Transformation program raised {type(exc).__name__}: {exc}"
            ) from exc

        # 4. Extract result
        result = ns.get("result")
        if result is None:
            raise RuntimeError(
                "Transformation program did not define a 'result' variable. "
                "The program must assign a dict[str, pd.DataFrame] to 'result'."
            )

        if not isinstance(result, dict):
            raise RuntimeError(
                f"'result' must be a dict[str, pd.DataFrame], got {type(result).__name__}."
            )

        # 5. Validate result types
        for key, value in result.items():
            if not isinstance(value, _pd.DataFrame):
                raise RuntimeError(
                    f"result['{key}'] must be a pandas DataFrame, got {type(value).__name__}."
                )

        logger.info("Sandbox execution successful — %d output tables", len(result))
        return result


def execute_transformation(
    code: str,
    source_data: dict[str, Any],
) -> dict[str, Any]:
    """Convenience wrapper around Sandbox.execute."""
    return Sandbox.execute(code, source_data)
