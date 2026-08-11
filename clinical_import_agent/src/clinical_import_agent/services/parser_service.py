"""Multi-format file parser with fallback chain.

Strategy (for each file):
1. Try standard Excel parser (openpyxl for .xlsx, xlrd for .xls)
2. Fall back to TSV / CSV / semicolon-delimited text
3. Fall back to PDF table extraction (pdfplumber)
4. Return error only after all attempts fail.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from clinical_import_agent.models.enums import FileFormat
from clinical_import_agent.utils.file_utils import detect_format
from clinical_import_agent.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ParseResult:
    """Result of parsing one file (possibly containing multiple sheets)."""

    file_name: str
    file_path: str          # relative path
    format: FileFormat
    sheets: dict[str, pd.DataFrame] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return len(self.sheets) == 0

    @property
    def first_sheet_name(self) -> str | None:
        return next(iter(self.sheets), None)

    @property
    def first_sheet(self) -> pd.DataFrame | None:
        name = self.first_sheet_name
        return self.sheets[name] if name else None


class ParserService:
    """Multi-strategy file parser."""

    # ── public API ──────────────────────────────────────────

    def parse(self, full_path: Path, relative_path: str | None = None) -> ParseResult:
        """Parse a single file, trying every applicable strategy.

        *full_path*    — absolute path on disk
        *relative_path* — path relative to the task root (for display)
        """
        rel = relative_path or full_path.name
        fmt = detect_format(full_path)
        result = ParseResult(
            file_name=full_path.name,
            file_path=rel,
            format=fmt,
        )

        logger.info("Parsing %s (detected %s)", rel, fmt.value)

        try:
            if fmt == FileFormat.XLSX:
                self._parse_excel(full_path, result, engine="openpyxl")
            elif fmt == FileFormat.XLS:
                self._parse_excel(full_path, result, engine="xlrd")
            elif fmt == FileFormat.PDF:
                self._parse_pdf(full_path, result)
            elif fmt in (FileFormat.CSV, FileFormat.TSV, FileFormat.SEMICOLON_CSV):
                self._parse_delimited(full_path, result, fmt)
            else:
                # Unknown — try all strategies
                self._parse_with_fallbacks(full_path, result)
        except Exception as exc:
            logger.error("Parse error for %s: %s", rel, exc)
            result.errors.append(str(exc))

        return result

    # ── individual parsers ──────────────────────────────────

    def _parse_excel(
        self, path: Path, result: ParseResult, *, engine: str
    ) -> None:
        """Parse all sheets of an Excel file."""
        try:
            xl = pd.ExcelFile(path, engine=engine)  # type: ignore[arg-type]
        except Exception:
            raise

        for sheet in xl.sheet_names:
            try:
                df = pd.read_excel(xl, sheet_name=sheet)
                result.sheets[sheet] = self._clean_dataframe(df)
                logger.info("  sheet '%s': %d rows × %d cols", sheet, *df.shape)
            except Exception as exc:
                result.errors.append(f"Sheet '{sheet}': {exc}")

    def _parse_pdf(self, path: Path, result: ParseResult) -> None:
        """Extract tables from PDF using pdfplumber."""
        try:
            import pdfplumber
        except ImportError:
            result.errors.append("pdfplumber is not installed")
            return

        with pdfplumber.open(path) as pdf:
            all_tables: list[pd.DataFrame] = []
            for page_no, page in enumerate(pdf.pages, start=1):
                tables = page.extract_tables()
                for t_idx, table in enumerate(tables):
                    if not table:
                        continue
                    df = pd.DataFrame(table[1:], columns=table[0])
                    sheet_name = f"page{page_no}_table{t_idx + 1}"
                    result.sheets[sheet_name] = self._clean_dataframe(df)
                    all_tables.append(df)

            if not result.sheets:
                # Last-ditch: extract text
                text = "\n".join(
                    page.extract_text() or "" for page in pdf.pages
                )
                result.sheets["full_text"] = pd.DataFrame(
                    {"line": text.splitlines()}
                )

        if all_tables:
            logger.info(
                "  pdf: %d tables extracted across %d pages",
                len(all_tables),
                len(pdf.pages),
            )

    def _parse_delimited(
        self, path: Path, result: ParseResult, fmt: FileFormat
    ) -> None:
        """Parse CSV / TSV / semicolon-delimited text."""
        sep = {"csv": ",", "tsv": "\t", "semicolon_csv": ";"}.get(
            fmt.value, ","
        )

        # Try UTF-8 first, then common encodings
        for encoding in ("utf-8", "utf-8-sig", "gbk", "gb2312", "latin-1"):
            try:
                df = pd.read_csv(path, sep=sep, encoding=encoding, dtype=str)
                result.sheets["data"] = self._clean_dataframe(df)
                logger.info(
                    "  delimited (%s, %s): %d rows × %d cols",
                    sep,
                    encoding,
                    *df.shape,
                )
                return
            except (UnicodeDecodeError, UnicodeError):
                continue
            except Exception:
                continue  # Try next encoding; parsing error may be encoding-dependent

        if not result.sheets:
            result.errors.append("Could not parse as delimited text")

    def _parse_with_fallbacks(self, path: Path, result: ParseResult) -> None:
        """Unknown format — try Excel, then delimited, then PDF."""
        # 1. Try Excel
        for engine in ("openpyxl", "xlrd"):
            try:
                self._parse_excel(path, result, engine=engine)
                if result.sheets:
                    return
            except Exception:
                continue

        # 2. Try delimited (sniff separator)
        try:
            with open(path, "rb") as fh:
                head = fh.read(4096).decode("utf-8", errors="ignore")
            if "\t" in head:
                self._parse_delimited(path, result, FileFormat.TSV)
            elif ";" in head and "," not in head:
                self._parse_delimited(path, result, FileFormat.SEMICOLON_CSV)
            else:
                self._parse_delimited(path, result, FileFormat.CSV)
            if result.sheets:
                return
        except Exception:
            pass

        # 3. Try PDF
        try:
            self._parse_pdf(path, result)
            if result.sheets:
                return
        except Exception:
            pass

        if not result.sheets:
            result.errors.append("All parsing strategies failed")

    # ── helpers ─────────────────────────────────────────────

    @staticmethod
    def _clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
        """Basic cleanup: strip column names, convert to string-safe representation."""
        df = df.copy()
        df.columns = [str(c).strip() for c in df.columns]
        # Replace common null markers
        df.replace(
            to_replace=["", " ", "/", "N/A", "n/a", "NA", "null", "NULL", "None"],
            value=None,
            inplace=True,
        )
        return df
