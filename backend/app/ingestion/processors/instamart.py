"""Swiggy Instamart processor (sales, inventory, city performance, ads).

Instamart sales reports state consumer-facing sales (GMV). Brand revenue is
derived through the configurable revenue-realisation rule in Settings, never
assumed equal to consumer sales.
"""
from __future__ import annotations

from .base import BaseProcessor, ParseContext


class InstamartProcessor(BaseProcessor):
    source_platform = "instamart"
    label = "Swiggy Instamart"
    path_keywords = ["instamart", "swiggy", "im_"]

    def transform(self, records, raw_rows, ctx: ParseContext):
        if ctx.template.dataset != "ad_performance":
            return records
        out = []
        for rec in records:
            if not (rec.get("spend") or 0) and not (rec.get("impressions") or 0) and not (rec.get("clicks") or 0):
                ctx.error(rec["_row"], "No activity in this period (no spend, impressions or clicks)", severity="skipped")
                continue
            out.append(rec)
        return out
