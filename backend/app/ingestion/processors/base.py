"""Base class for platform-specific processing engines.

The generic mapping engine (``ingestion/parse.py``) does header detection,
column mapping, type parsing, validation and key generation for every
platform. A processor adds only what is genuinely platform specific — e.g.
Shopify's order-level values that appear on the first line of each order, or
Amazon's attribution window encoded in column names.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from ..templates import TemplateDef


@dataclass
class ParseContext:
    template: "TemplateDef"
    file_name: str
    sheet_name: str | None
    headers: dict[str, str] = field(default_factory=dict)  # field -> original header text
    errors: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    customer_hash_salt: str = ""

    def error(self, row: int | None, reason: str, column: str | None = None, raw=None, severity: str = "error") -> None:
        self.errors.append({
            "file_name": self.file_name, "sheet_name": self.sheet_name, "row_number": row,
            "column_name": column, "reason": reason, "severity": severity,
            "raw_value": None if raw is None else str(raw)[:500],
        })


class BaseProcessor:
    source_platform: str = ""
    label: str = ""
    path_keywords: list[str] = []

    def transform(self, records: list[dict], raw_rows: list[dict[str, object]], ctx: ParseContext) -> list[dict]:
        """Platform hook. ``raw_rows[i]`` maps normalised header -> raw value for records[i]."""
        return records
