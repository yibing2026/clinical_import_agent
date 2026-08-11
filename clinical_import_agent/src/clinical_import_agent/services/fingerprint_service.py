"""Structure fingerprinting and transformation program cache.

The fingerprint captures: hospital_code + sorted file paths + sorted column names per sheet.
This lets us reuse a previously-validated transformation program when the same hospital
uploads files with an identical structure.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from clinical_import_agent.config import get_settings
from clinical_import_agent.models.schemas import MappingPlan
from clinical_import_agent.services.parser_service import ParseResult
from clinical_import_agent.utils.logging import get_logger

logger = get_logger(__name__)


class FingerprintService:
    """Computes structural fingerprints and manages the program cache."""

    def __init__(self) -> None:
        self._cache_dir = get_settings().program_cache_dir
        self._cache_dir.mkdir(parents=True, exist_ok=True)

    # ── fingerprinting ─────────────────────────────────────

    def compute(
        self,
        hospital_code: str,
        parsed_files: list[ParseResult],
    ) -> str:
        """Compute a SHA-256 structural fingerprint.

        The fingerprint includes:
        - hospital_code
        - sorted relative file paths
        - per file: sorted sheet names, sorted column names per sheet
        """
        parts: list[str] = [hospital_code]

        # Sort files by path for determinism
        for pr in sorted(parsed_files, key=lambda p: p.file_path):
            parts.append(pr.file_path)
            for sheet in sorted(pr.sheets.keys()):
                cols = sorted(str(c) for c in pr.sheets[sheet].columns)
                parts.append(f"{sheet}:{','.join(cols)}")

        joined = "|".join(parts)
        fingerprint = hashlib.sha256(joined.encode("utf-8")).hexdigest()
        logger.info("Computed fingerprint %s for hospital '%s' (%d files)",
                     fingerprint[:12], hospital_code, len(parsed_files))
        return fingerprint

    # ── cache ──────────────────────────────────────────────

    def _cache_path(self, fingerprint: str) -> Path:
        return self._cache_dir / f"{fingerprint}.json"

    def lookup(self, fingerprint: str) -> MappingPlan | None:
        """Return a cached MappingPlan if it exists and is valid."""
        path = self._cache_path(fingerprint)
        if not path.exists():
            return None

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            plan = MappingPlan(**data)
            logger.info("Cache HIT for fingerprint %s", fingerprint[:12])
            return plan
        except Exception as exc:
            logger.warning("Cache entry for %s is corrupt: %s", fingerprint[:12], exc)
            return None

    def store(self, fingerprint: str, plan: MappingPlan) -> None:
        """Persist a MappingPlan into the cache."""
        path = self._cache_path(fingerprint)
        data = plan.model_dump(mode="json")
        data["_cached_at"] = datetime.now(timezone.utc).isoformat()
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info("Stored program in cache for fingerprint %s", fingerprint[:12])

    def list_cached(self) -> list[dict[str, str]]:
        """List all cached fingerprints with timestamps."""
        results: list[dict[str, str]] = []
        for p in sorted(self._cache_dir.glob("*.json")):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                results.append({
                    "fingerprint": p.stem,
                    "hospital_code": data.get("task_id", "unknown"),
                    "cached_at": data.get("_cached_at", "unknown"),
                    "tables": ", ".join(data.get("target_tables", [])),
                })
            except Exception:
                pass
        return results

    def remove(self, fingerprint: str) -> bool:
        """Delete a cached program.  Returns True if it existed."""
        path = self._cache_path(fingerprint)
        if path.exists():
            path.unlink()
            logger.info("Removed cached program for fingerprint %s", fingerprint[:12])
            return True
        return False
