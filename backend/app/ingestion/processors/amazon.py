"""Amazon Advertising and Amazon Seller Central processors."""
from __future__ import annotations

import re

from .base import BaseProcessor, ParseContext

_WINDOW = re.compile(r"(\d+)\s*day", re.IGNORECASE)


class AmazonAdsProcessor(BaseProcessor):
    source_platform = "amazon_ads"
    label = "Amazon Advertising"
    path_keywords = ["amazon", "sponsored", "amzn"]

    def transform(self, records, raw_rows, ctx: ParseContext):
        if ctx.template.key == "amazon_ads_campaign_manager_export":
            records = self._campaign_manager(records, raw_rows, ctx)
        # Attribution window is encoded in column names, e.g. "7 Day Total Sales"
        header = ctx.headers.get("attributed_revenue") or ctx.headers.get("attributed_orders") or ""
        m = _WINDOW.search(header)
        if m:
            window = f"{m.group(1)}d"
            for r in records:
                r.setdefault("attribution_window", None)
                if not r["attribution_window"]:
                    r["attribution_window"] = window
        return records




def classify_settlement_amount(transaction_type: str, amount_type: str, description: str) -> str:
    """Map an Amazon settlement amount line to a financial field.

    Rules are configurable here and documented in docs/INTEGRATION_REQUIREMENTS.md;
    they must be confirmed against an original settlement file.
    """
    t, a, d = (transaction_type or "").lower(), (amount_type or "").lower(), (description or "").lower()
    if "tax" in d or d.startswith(("tcs", "tds")):
        return "taxes"
    if "refund" in t and d in ("principal", "shipping", "giftwrap"):
        return "refunds"
    if d == "principal" or (a == "itemprice" and d in ("principal", "giftwrap")):
        return "revenue"
    if "commission" in d or "referral" in d:
        return "marketplace_commission"
    if d.startswith("fba") or "fulfil" in d or "pick" in d or "weighthandling" in d or "closing fee" in d:
        return "fulfilment_charges"
    if "shipping" in d:
        return "shipping_charges"
    if "advertis" in d or "cost of advertising" in t.lower():
        return "advertising_cost"
    return "other_deductions"


def _settlement_transform(records, raw_rows, ctx: ParseContext):
    out = []
    for rec, raw in zip(records, raw_rows):
        desc = raw.get("amount description") or ""
        ttype = raw.get("transaction type") or ""
        if rec.get("settlement_amount") is None and not ttype:
            ctx.error(rec["_row"], "Settlement summary line (totals) skipped", severity="skipped")
            continue
        field = classify_settlement_amount(str(ttype), str(raw.get("amount type") or ""), str(desc))
        if rec.get("settlement_amount") is not None:
            rec[field] = rec["settlement_amount"]
        rec["transaction_type"] = f"{ttype}:{desc}".strip(":")
        out.append(rec)
    return out


def _ctr(v):
    from ..normalize import ParseError, parse_number
    try:
        return parse_number(v)
    except ParseError:
        return None


def _campaign_manager(self, records, raw_rows, ctx: ParseContext):
    """Campaign Manager export: skip campaigns with no activity; the export shows
    Impressions = 0, so estimate impressions from Clicks / CTR (CTR is a fraction)."""
    out, estimated = [], 0
    for rec, raw in zip(records, raw_rows):
        if not (rec.get("spend") or 0) and not (rec.get("clicks") or 0) and not (rec.get("attributed_orders") or 0):
            ctx.error(rec["_row"], "No activity in this period (no spend, no clicks)", severity="skipped")
            continue
        ctr = _ctr(raw.get("ctr"))
        if not rec.get("impressions") and rec.get("clicks") and ctr and ctr > 0:
            rec["impressions"] = round(rec["clicks"] / ctr)
            estimated += 1
        elif not rec.get("impressions"):
            rec["impressions"] = None  # unknown, not zero
        out.append(rec)
    if estimated:
        ctx.error(None, f"Impressions are 0 in this export; estimated for {estimated} campaigns from clicks ÷ CTR (approximate)", severity="warning")
    return out


AmazonAdsProcessor._campaign_manager = _campaign_manager  # type: ignore[attr-defined]


class AmazonSellerProcessor(BaseProcessor):
    source_platform = "amazon_seller"
    label = "Amazon Seller Central"
    path_keywords = ["amazon", "seller central", "amzn"]

    def transform(self, records, raw_rows, ctx: ParseContext):
        if ctx.template.dataset == "financial_transactions" and "amount description" in (raw_rows[0] if raw_rows else {}):
            return _settlement_transform(records, raw_rows, ctx)
        return records
