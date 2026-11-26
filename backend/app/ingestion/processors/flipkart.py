"""Flipkart Advertising and Flipkart Seller Hub processors.

Flipkart report layouts must be validated against original files supplied by
the user (see docs/INTEGRATION_REQUIREMENTS.md).
"""
from __future__ import annotations

from .base import BaseProcessor, ParseContext


class FlipkartAdsProcessor(BaseProcessor):
    source_platform = "flipkart_ads"
    label = "Flipkart Advertising"
    path_keywords = ["flipkart", "fk ads", "fk_ads"]


class FlipkartSellerProcessor(BaseProcessor):
    source_platform = "flipkart_seller"
    label = "Flipkart Seller Hub"
    path_keywords = ["flipkart", "seller hub"]

    def transform(self, records, raw_rows, ctx: ParseContext):
        """Sales reports that list sale, return and cancellation events in one file:
        returns/cancellations are moved to returned/cancelled units and carry no
        gross sales, so they are never counted as sales. (Heuristic on the event
        type text — confirm against an original report.)"""
        if ctx.template.dataset != "sales_performance" or ctx.template.key == "flipkart_seller_returns_report":
            return records
        for rec in records:
            status = str(rec.get("order_status") or "").lower()
            if "return" in status or "rto" in status:
                rec["returned_units"], rec["units_sold"] = rec.get("units_sold"), 0.0
                rec["gross_sales"] = rec["net_sales"] = 0.0
                rec["orders"] = 0
            elif "cancel" in status:
                rec["cancelled_units"], rec["units_sold"] = rec.get("units_sold"), 0.0
                rec["gross_sales"] = rec["net_sales"] = 0.0
                rec["orders"] = 0
        return records
