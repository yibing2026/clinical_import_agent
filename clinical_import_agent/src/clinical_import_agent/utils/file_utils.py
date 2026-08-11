"""File format detection, decompression, and MIME utilities."""

from __future__ import annotations

import hashlib
import mimetypes
import shutil
import tarfile
import zipfile
from pathlib import Path
from typing import Optional

from clinical_import_agent.models.enums import FileFormat


# ── magic-number signatures ─────────────────────────────────

_SIGNATURES: dict[bytes, FileFormat] = {
    b"\x50\x4B\x03\x04": FileFormat.ZIP,
    b"\x50\x4B\x05\x06": FileFormat.ZIP,   # empty zip
    b"\x50\x4B\x07\x08": FileFormat.ZIP,   # spanned zip
    # OOXML / xlsx — detected by extension, not magic bytes alone
    b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1": FileFormat.XLS,
    # tar
    b"ustar\x00": FileFormat.TAR,
    b"ustar  \x00": FileFormat.TAR,
    # gzip
    b"\x1F\x8B\x08": FileFormat.TGZ,
    # PDF
    b"\x25\x50\x44\x46": FileFormat.PDF,
}


def _read_head(path: Path, n: int = 512) -> bytes:
    with open(path, "rb") as fh:
        return fh.read(n)


def detect_format(path: Path) -> FileFormat:
    """Detect file format by extension + magic bytes.

    Returns the best-guess FileFormat enum value.
    """
    suffix = path.suffix.lower()

    # 1. Extension-first shortcuts
    if suffix == ".csv":
        return FileFormat.CSV
    if suffix == ".tsv":
        return FileFormat.TSV
    if suffix == ".xlsx":
        return FileFormat.XLSX
    if suffix == ".xls":
        # Could be HTML-wrapped xls; let magic bytes decide
        pass

    # 2. Magic-byte check
    head = _read_head(path)
    for magic, fmt in sorted(_SIGNATURES.items(), key=lambda x: -len(x[0])):
        if head.startswith(magic):
            # Distinguish ZIP vs XLSX
            if fmt == FileFormat.ZIP and suffix == ".xlsx":
                return FileFormat.XLSX
            if fmt == FileFormat.XLSX and suffix == ".zip":
                return FileFormat.ZIP
            return fmt

    # 3. Text-based fallback — sniff first lines
    try:
        text_head = head.decode("utf-8", errors="ignore")[:2000]
    except Exception:
        text_head = ""

    if text_head.startswith("%PDF"):
        return FileFormat.PDF

    # CSV / TSV sniffing
    if suffix in (".csv", ".txt", ""):
        if "\t" in text_head[:500]:
            return FileFormat.TSV
        if ";" in text_head[:500] and "," not in text_head[:500]:
            return FileFormat.SEMICOLON_CSV
        if "," in text_head[:500]:
            return FileFormat.CSV

    return FileFormat.UNKNOWN


def decompress_archive(
    path: Path,
    dest_dir: Path,
    max_uncompressed_bytes: int | None = None,
) -> list[Path]:
    """Decompress zip/tar/tgz into *dest_dir*, returning a list of extracted *files*.

    Preserves original relative paths inside the archive.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    resolved_dest = dest_dir.resolve()
    extracted: list[Path] = []

    def safe_destination(member_name: str) -> Path:
        """Return a destination only when the archive member stays under dest_dir."""
        candidate = (resolved_dest / member_name).resolve()
        if candidate != resolved_dest and resolved_dest not in candidate.parents:
            raise ValueError(f"Archive member escapes extraction directory: {member_name!r}")
        return candidate

    def validate_total_size(sizes: list[int]) -> None:
        if max_uncompressed_bytes is not None and sum(sizes) > max_uncompressed_bytes:
            raise ValueError(
                "Archive uncompressed size exceeds the configured upload limit"
            )

    if path.suffix.lower() == ".zip" or detect_format(path) == FileFormat.ZIP:
        with zipfile.ZipFile(path, "r") as zf:
            members = [info for info in zf.infolist() if not info.is_dir()]
            validate_total_size([info.file_size for info in members])
            for info in members:
                destination = safe_destination(info.filename)
                destination.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as source, destination.open("wb") as target:
                    shutil.copyfileobj(source, target)
                extracted.append(destination)

    elif path.suffix.lower() in (".tar", ".gz", ".tgz") or detect_format(path) in (
        FileFormat.TAR,
        FileFormat.TGZ,
    ):
        mode = "r:gz" if path.suffix.lower() in (".tgz", ".gz") else "r:"
        with tarfile.open(path, mode) as tf:
            members = [member for member in tf.getmembers() if member.isfile()]
            validate_total_size([member.size for member in members])
            for member in members:
                destination = safe_destination(member.name)
                source = tf.extractfile(member)
                if source is None:
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                with source, destination.open("wb") as target:
                    shutil.copyfileobj(source, target)
                extracted.append(destination)

    else:
        # Not an archive — just copy the file itself
        dest = dest_dir / path.name
        shutil.copy2(path, dest)
        extracted = [dest]

    return extracted


def compute_file_hash(path: Path, algo: str = "sha256") -> str:
    """Compute hex digest of a file."""
    h = hashlib.new(algo)
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
