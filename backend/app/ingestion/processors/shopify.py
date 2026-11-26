"""Shopify processor.

The Shopify orders export has one row per line item. Order-level values
(financial status, taxes, shipping, totals, refunds, customer, address) are
printed on the first line of each order only, so this processor:

* forward-fills order-level descriptive fields (date, status, location) to all
  lines of the order,
* keeps order-level money values (taxes, shipping, refunds, order discount)
  on the first line only so they are counted exactly once,
* counts each order once (``orders`` = 1 on the first line, 0 otherwise),
* builds a stable order line ID,
* treats cancelled orders as cancelled units with zero net sales.
"""
from __future__ import annotations

from .base import BaseProcessor, ParseContext

FILL_FIELDS = ("date", "order_status", "city", "state", "country", "currency", "customer_hash")


class ShopifyProcessor(BaseProcessor):
    source_platform = "shopify"
    label = "Shopify"
    path_keywords = ["shopify"]

    def transform(self, records, raw_rows, ctx: ParseContext):
        if ctx.template.granularity != "order_line":
            return records
        seen_orders: dict[str, dict] = {}
        line_counter: dict[tuple, int] = {}
        for rec, raw in zip(records, raw_rows):
            oid = rec.get("order_id")
            if not oid:
                continue
            first = seen_orders.get(oid)
            if first is None:
                seen_orders[oid] = rec
                rec["orders"] = 1
            else:
                rec["orders"] = 0
                for f in FILL_FIELDS:
                    if rec.get(f) in (None, "") and first.get(f) not in (None, ""):
                        rec[f] = first[f]
            ident = rec.get("sku") or rec.get("product_name_raw") or "line"
            n = line_counter.get((oid, ident), 0) + 1
            line_counter[(oid, ident)] = n
            if not rec.get("order_line_id"):
                rec["order_line_id"] = f"{oid}:{ident}:{n}"
            cancelled = raw.get("cancelled at")
            if cancelled not in (None, ""):
                rec["cancelled_units"] = rec.get("units_sold")
                rec["net_sales"] = 0.0
                rec["order_status"] = rec.get("order_status") or "cancelled"
        return records
