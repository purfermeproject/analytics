"""Meta Ads (Facebook / Instagram) processor.

Meta exports either have a "Day" breakdown (daily rows) or only
"Reporting starts"/"Reporting ends" (one row per entity for the period); both
are supported by the template's ``range`` date mode.

Purchases and purchase value
----------------------------
Exports with explicit "Purchases" / "Purchases conversion value" columns are
mapped directly by the template. Ads Manager's default export instead reports
the campaign's optimisation result in "Results" with a "Result indicator"
(validated against original Purferme exports, Jul–Nov 2026):

* ``Results`` counts purchases only when the indicator is a purchase action
  (e.g. ``actions:offsite_conversion.fb_pixel_purchase``). Results of other
  types (landing page views, add to cart) are NOT purchases and are ignored.
* Purchase value = ``Purchase ROAS (return on ad spend)`` × amount spent
  (or ``Results ROAS`` × spend when its indicator is a purchase value).
  A blank Purchase ROAS with spend means no purchases (0), not missing data.

Campaigns with no spend and no impressions in the period are skipped as
"no activity" (recorded in the import report), so inactive campaigns don't
clutter campaign tables.
"""
from __future__ import annotations

from ..normalize import ParseError, parse_number
from .base import BaseProcessor, ParseContext


def _num(v):
    try:
        return parse_number(v)
    except ParseError:
        return None


def _is_purchase(indicator) -> bool:
    return isinstance(indicator, str) and "purchase" in indicator.lower()


class MetaAdsProcessor(BaseProcessor):
    source_platform = "meta_ads"
    label = "Meta Ads"
    path_keywords = ["meta", "facebook", "fb_", "fb ", "instagram"]

    def transform(self, records, raw_rows, ctx: ParseContext):
        out = []
        for rec, raw in zip(records, raw_rows):
            spend = rec.get("spend")
            if (spend or 0) == 0 and (rec.get("impressions") or 0) == 0 and not rec.get("attributed_orders"):
                ctx.error(rec["_row"], "No activity in this period (no spend, no impressions)", severity="skipped")
                continue
            has_roas_col = "purchase roas return on ad spend" in raw
            roas = _num(raw.get("purchase roas return on ad spend"))
            if roas is None and _is_purchase(raw.get("result roas indicator")):
                roas = _num(raw.get("results roas"))
            if rec.get("attributed_orders") is None and "result indicator" in raw:
                if _is_purchase(raw.get("result indicator")):
                    rec["attributed_orders"] = _num(raw.get("results")) or 0.0
                elif has_roas_col and roas is None:
                    rec["attributed_orders"] = 0.0  # blank Purchase ROAS = no purchases in Meta exports
            if rec.get("attributed_revenue") is None and spend:
                if roas is not None:
                    rec["attributed_revenue"] = round(roas * spend, 2)
                elif has_roas_col:
                    rec["attributed_revenue"] = 0.0
            out.append(rec)
        return out
