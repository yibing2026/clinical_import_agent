"""File reception, decompression, and file-tree discovery."""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Optional
from uuid import UUID

from clinical_import_agent.config import get_settings
from clinical_import_agent.models.enums import FileFormat
from clinical_import_agent.utils.file_utils import decompress_archive, detect_format
from clinical_import_agent.utils.logging import get_logger

logger = get_logger(__name__)


class FileService:
    """Handles upload storage and archive expansion."""

    def __init__(self) -> None:
        settings = get_settings()
        self._upload_dir = settings.upload_dir

    # ── public API ──────────────────────────────────────────

    def store_upload(
        self,
        task_id: UUID,
        file_name: str,
        content: bytes,
    ) -> Path:
        """Write a single uploaded file to disk, returning its *absolute* path."""
        task_dir = self._task_dir(task_id)
        task_dir.mkdir(parents=True, exist_ok=True)
        normalized_name = file_name.replace("\\", "/")
        upload_name = PurePosixPath(normalized_name)
        if (
            not file_name
            or upload_name.is_absolute()
            or len(upload_name.parts) != 1
            or upload_name.name in {"", ".", ".."}
        ):
            raise ValueError("Upload filename must be a single relative filename")

        dest = (task_dir / upload_name.name).resolve()
        if task_dir.resolve() not in dest.parents:
            raise ValueError("Upload filename resolves outside the task directory")
        dest.write_bytes(content)
        logger.info("Stored %s (%d bytes) → %s", file_name, len(content), dest)
        return dest

    def extract_all(self, task_id: UUID) -> list[Path]:
        """Decompress any archives found in the task directory.

        Returns the flattened list of *leaf* files (excluding directories).
        """
        task_dir = self._task_dir(task_id)
        extracted_dir = task_dir / "_extracted"
        leaf_files: list[Path] = []

        for p in sorted(task_dir.iterdir()):
            if p.is_dir():
                continue  # already extracted or metadata dir
            fmt = detect_format(p)
            if fmt in (FileFormat.ZIP, FileFormat.TAR, FileFormat.TGZ):
                logger.info("Expanding archive %s (detected %s)", p.name, fmt.value)
                max_bytes = get_settings().max_upload_size_mb * 1024 * 1024
                decompressed = decompress_archive(
                    p, extracted_dir, max_uncompressed_bytes=max_bytes
                )
                leaf_files.extend(decompressed)
            else:
                leaf_files.append(p)

        # Deduplicate and sort
        return sorted(set(leaf_files))

    def discover_files(self, task_id: UUID, relative: bool = True) -> list[Path]:
        """Return every data file under the task directory.

        If *relative* is True, paths are relative to the task root.
        """
        task_dir = self._task_dir(task_id)
        all_files: list[Path] = []
        for p in task_dir.rglob("*"):
            if p.is_file():
                all_files.append(
                    p.relative_to(task_dir) if relative else p.resolve()
                )
        return sorted(all_files)

    # ── helpers ─────────────────────────────────────────────

    def _task_dir(self, task_id: UUID) -> Path:
        return self._upload_dir / str(task_id)
