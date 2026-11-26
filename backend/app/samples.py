"""SYNTHETIC SAMPLE DATA GENERATOR — FOR DEVELOPMENT AND TESTS ONLY.

Every file produced here is fabricated test data. Column layouts mirror the
*starter templates* in ``app/templates`` (which are themselves unverified until
checked against original platform downloads). These files are NOT original
platform reports and must never be used to validate real platform mappings.

All generated archives and files are prefixed ``SAMPLE_``.
"""
from __future__ import annotations

import csv
import io
import random
import zipfile
from datetime import date, timedelta

from openpyxl import Workbook

SAMPLE_NOTE = "SYNTHETIC SAMPLE DATA - not an original platform report"

PRODUCTS = [
    # internal_sku, name, category, weight_g, pack, mrp, cogs, gst, asin, fsn, shopify_sku, instamart_code, price
    ("PF-CK-CHOC-150", "SAMPLE Millet Choco Chip Cookies 150g", "Cookies", 150, 1, 199, 62, 18, "B0SAMPLE01", "FSNSAMPLE01", "PF-CK-CHOC-150", "IM10001", 179),
    ("PF-PB-CRN-340", "SAMPLE Crunchy Peanut Butter 340g", "Peanut Butter", 340, 1, 349, 118, 12, "B0SAMPLE02", "FSNSAMPLE02", "PF-PB-CRN-340", "IM10002", 319),
    ("PF-PR-RAGI-250", "SAMPLE Ragi Porridge Mix 250g", "Porridge", 250, 1, 249, 70, 5, "B0SAMPLE03", "FSNSAMPLE03", "PF-PR-RAGI-250", "IM10003", 229),
    ("PF-BAR-PNT-6", "SAMPLE Peanut Protein Bar (Pack of 6)", "Protein Bars", 240, 6, 540, 210, 18, "B0SAMPLE04", "FSNSAMPLE04", "PF-BAR-PNT-6", "IM10004", 499),
    ("PF-CMB-CK-3", "SAMPLE Cookie Combo (3 x 150g)", "Combos", 450, 3, 549, 186, 18, "B0SAMPLE05", "FSNSAMPLE05", "PF-CMB-CK-3", "IM10005", 499),
]
CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Pune", "Chennai"]


def _rng(seed: int = 7) -> random.Random:
    return random.Random(seed)


def _days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def _xlsx(rows: list[list], sheet: str = "Sheet1", preamble: list[str] | None = None) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    for line in preamble or []:
        ws.append([line])
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _csv(rows: list[list], delimiter: str = ",", preamble: list[str] | None = None) -> bytes:
    buf = io.StringIO()
    for line in preamble or []:
        buf.write(line + "\n")
    w = csv.writer(buf, delimiter=delimiter)
    for r in rows:
        w.writerow(r)
    return buf.getvalue().encode("utf-8")


def _zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


# --------------------------------------------------------------------------- Amazon
def amazon_ads_campaign_xlsx(start: date, end: date, seed: int = 1, scale: float = 1.0) -> bytes:
    r = _rng(seed)
    header = ["Date", "Currency", "Campaign Name", "Campaign ID", "Status", "Targeting Type", "Impressions", "Clicks",
              "Spend", "7 Day Total Sales (₹)", "7 Day Total Orders (#)", "7 Day Total Units (#)"]
    rows = [header]
    for d in _days(start, end):
        for cid, name in (("111", "SAMPLE SP Cookies Auto"), ("112", "SAMPLE SP Peanut Butter Exact")):
            imp = int(r.randint(3000, 9000) * scale)
            clk = int(imp * r.uniform(0.004, 0.012))
            spend = round(clk * r.uniform(6, 14), 2)
            orders = int(clk * r.uniform(0.05, 0.15))
            rows.append([d.strftime("%b %d, %Y"), "INR", name, cid, "ENABLED", "AUTO" if "Auto" in name else "MANUAL",
                         imp, clk, spend, round(orders * r.uniform(190, 330), 2), orders, orders])
    return _xlsx(rows, "Sponsored Product Campaign")


def amazon_ads_search_term_xlsx(start: date, end: date, seed: int = 2) -> bytes:
    r = _rng(seed)
    rows = [["Date", "Campaign Name", "Ad Group Name", "Targeting", "Match Type", "Customer Search Term", "Impressions",
             "Clicks", "Spend", "7 Day Total Sales", "7 Day Total Orders (#)", "7 Day Total Units (#)"]]
    for d in _days(start, end):
        for term in ("millet cookies", "healthy cookies", "peanut butter crunchy"):
            imp = r.randint(400, 1500)
            clk = max(1, int(imp * r.uniform(0.004, 0.01)))
            orders = int(clk * r.uniform(0.0, 0.2))
            rows.append([d.strftime("%d/%m/%Y"), "SAMPLE SP Cookies Auto", "Ad group 1", "*", "BROAD", term, imp, clk,
                         round(clk * r.uniform(5, 12), 2), round(orders * 210.0, 2), orders, orders])
    return _xlsx(rows, "Search Term Report")


def amazon_ads_advertised_product_xlsx(start: date, end: date, seed: int = 3) -> bytes:
    r = _rng(seed)
    rows = [["Date", "Campaign Name", "Ad Group Name", "Advertised SKU", "Advertised ASIN", "Impressions", "Clicks", "Spend",
             "7 Day Total Sales", "7 Day Total Orders (#)", "7 Day Total Units (#)"]]
    for d in _days(start, end):
        for p in PRODUCTS[:2]:
            imp = r.randint(2000, 6000)
            clk = int(imp * r.uniform(0.004, 0.012))
            orders = int(clk * r.uniform(0.05, 0.15))
            rows.append([d.isoformat(), "SAMPLE SP Cookies Auto", "Ad group 1", p[0], p[8], imp, clk,
                         round(clk * r.uniform(6, 13), 2), round(orders * p[12], 2), orders, orders])
    return _xlsx(rows, "Advertised Product")


def amazon_business_report_csv(seed: int = 4) -> bytes:
    r = _rng(seed)
    rows = [["(Parent) ASIN", "(Child) ASIN", "Title", "SKU", "Sessions - Total", "Page Views - Total", "Units Ordered",
             "Ordered Product Sales", "Total Order Items"]]
    for p in PRODUCTS:
        units = r.randint(80, 400)
        rows.append([p[8], p[8], p[1], p[0], units * r.randint(8, 14), units * 20, units, f"₹{units * p[12]:,.2f}", int(units * 0.95)])
    return _csv(rows)


def amazon_fba_inventory_csv(seed: int = 5) -> bytes:
    r = _rng(seed)
    rows = [["sku", "fnsku", "asin", "product-name", "afn-fulfillable-quantity", "afn-reserved-quantity",
             "afn-inbound-shipped-quantity", "afn-unsellable-quantity"]]
    for p in PRODUCTS:
        rows.append([p[0], "X00SAMPLE", p[8], p[1], r.randint(0, 400), r.randint(0, 20), r.randint(0, 100), r.randint(0, 5)])
    return _csv(rows, delimiter="\t")


def amazon_settlement_txt(start: date, end: date, seed: int = 6) -> bytes:
    r = _rng(seed)
    hdr = ["settlement-id", "settlement-start-date", "settlement-end-date", "deposit-date", "total-amount", "currency",
           "transaction-type", "order-id", "merchant-order-id", "adjustment-id", "shipment-id", "marketplace-name",
           "amount-type", "amount-description", "amount", "fulfillment-id", "posted-date", "posted-date-time",
           "order-item-code", "merchant-order-item-id", "merchant-adjustment-item-id", "sku", "quantity-purchased"]
    rows = [hdr, ["SAMPLE9001", start.isoformat(), end.isoformat(), (end + timedelta(days=2)).isoformat(), "54321.00", "INR"] + [""] * 17]
    for i, d in enumerate(_days(start, end)[::3]):
        p = PRODUCTS[i % len(PRODUCTS)]
        oid = f"402-SAMPLE-{i:04d}"
        for atype, desc, amt in (("ItemPrice", "Principal", p[12]), ("ItemPrice", "Tax", round(p[12] * 0.05, 2)),
                                 ("ItemFees", "Commission", -round(p[12] * 0.12, 2)), ("ItemFees", "FBAPerUnitFulfillmentFee", -45.0)):
            rows.append(["SAMPLE9001", "", "", "", "", "INR", "Order", oid, "", "", "", "Amazon.in", atype, desc, amt, "AFN",
                         d.isoformat(), "", "", "", "", p[0], 1])
    _ = r
    return _csv(rows, delimiter="\t")


def amazon_zip(start: date = date(2026, 10, 1), end: date = date(2026, 10, 31)) -> bytes:
    tag = start.strftime("%Y-%m-%d") + "_" + end.strftime("%Y-%m-%d")
    return _zip({
        "Campaign_Report.xlsx": amazon_ads_campaign_xlsx(start, end),
        "Search_Term_Report.xlsx": amazon_ads_search_term_xlsx(start, end),
        "Advertised_Product_Report.xlsx": amazon_ads_advertised_product_xlsx(start, end),
        f"Seller/BusinessReport_{tag}.csv": amazon_business_report_csv(),
        f"Seller/Inventory_Report_{end.isoformat()}.txt": amazon_fba_inventory_csv(),
        f"Seller/Settlement_Report_{tag}.txt": amazon_settlement_txt(start, end),
        "README_SAMPLE.txt": SAMPLE_NOTE.encode(),
    })


# --------------------------------------------------------------------------- Shopify
def shopify_orders_csv(start: date, end: date, seed: int = 11, n_orders: int = 60) -> bytes:
    r = _rng(seed)
    hdr = ["Name", "Email", "Financial Status", "Paid at", "Fulfillment Status", "Currency", "Subtotal", "Shipping", "Taxes",
           "Total", "Discount Code", "Discount Amount", "Created at", "Lineitem quantity", "Lineitem name", "Lineitem price",
           "Lineitem sku", "Lineitem discount", "Shipping City", "Shipping Province", "Shipping Country", "Cancelled at",
           "Refunded Amount"]
    rows = [hdr]
    days = _days(start, end)
    for i in range(n_orders):
        d = days[i % len(days)]
        lines = r.sample(PRODUCTS, r.randint(1, 3))
        qtys = [r.randint(1, 3) for _ in lines]
        subtotal = sum(p[12] * q for p, q in zip(lines, qtys))
        cancelled = i % 17 == 0
        for j, (p, q) in enumerate(zip(lines, qtys)):
            first = j == 0
            rows.append([
                f"#SAMPLE{1000 + i}", f"customer{i % 40}@example.com", "paid" if first else "", f"{d} 10:15:00 +0530" if first else "",
                "fulfilled" if first else "", "INR" if first else "", f"{subtotal:.2f}" if first else "",
                "49.00" if first else "", f"{subtotal * 0.05:.2f}" if first else "", f"{subtotal + 49:.2f}" if first else "",
                "", "0.00" if first else "", f"{d} 10:15:00 +0530", q, p[1], f"{p[12]:.2f}", p[0], "0.00",
                r.choice(CITIES) if first else "", "KA" if first else "", "IN" if first else "",
                f"{d} 18:00:00 +0530" if (cancelled and first) else "", "0.00" if first else "",
            ])
    return _csv(rows)


def shopify_sessions_csv(start: date, end: date, seed: int = 12) -> bytes:
    r = _rng(seed)
    return _csv([["Day", "Sessions"]] + [[d.isoformat(), r.randint(300, 900)] for d in _days(start, end)])


def shopify_zip(start: date = date(2026, 10, 1), end: date = date(2026, 10, 31)) -> bytes:
    return _zip({"Orders.csv": shopify_orders_csv(start, end), "Sessions_Report.csv": shopify_sessions_csv(start, end),
                 "README_SAMPLE.txt": SAMPLE_NOTE.encode()})


# --------------------------------------------------------------------------- Meta / Google
def meta_campaign_xlsx(start: date, end: date, seed: int = 21) -> bytes:
    r = _rng(seed)
    rows = [["Campaign name", "Day", "Campaign ID", "Amount spent (INR)", "Impressions", "Link clicks", "Purchases",
             "Purchases conversion value", "Attribution setting", "Reporting starts", "Reporting ends"]]
    for d in _days(start, end):
        for cid, name in (("23850001", "SAMPLE Shopify | Prospecting | Cookies"), ("23850002", "SAMPLE Amazon | Retargeting | PB")):
            imp = r.randint(8000, 20000)
            clk = int(imp * r.uniform(0.008, 0.02))
            pur = int(clk * r.uniform(0.01, 0.05))
            rows.append([name, d.isoformat(), cid, round(clk * r.uniform(4, 9), 2), imp, clk, pur, round(pur * 420.0, 2),
                         "7-day click or 1-day view", d.isoformat(), d.isoformat()])
    return _xlsx(rows, "Raw Data Report")


def google_campaign_csv(start: date, end: date, seed: int = 31) -> bytes:
    r = _rng(seed)
    pre = ["Campaign report", f"{start:%B %-d, %Y} - {end:%B %-d, %Y}"]
    rows = [["Campaign", "Campaign ID", "Day", "Currency code", "Impr.", "Clicks", "Cost", "Conversions", "Conv. value"]]
    total = 0.0
    for d in _days(start, end):
        imp = r.randint(1500, 5000)
        clk = int(imp * r.uniform(0.02, 0.05))
        cost = round(clk * r.uniform(3, 8), 2)
        total += cost
        conv = round(clk * r.uniform(0.01, 0.04), 2)
        rows.append(["SAMPLE Search | Brand", "9001", d.isoformat(), "INR", f"{imp:,}", clk, f"{cost:,.2f}", conv, f"{conv * 380:,.2f}"])
    rows.append(["Total: Account", "", "", "", "", "", f"{total:,.2f}", "", ""])
    return _csv(rows, preamble=pre)


def meta_zip(start: date = date(2026, 10, 1), end: date = date(2026, 10, 31)) -> bytes:
    return _zip({"Campaign_Report.xlsx": meta_campaign_xlsx(start, end), "README_SAMPLE.txt": SAMPLE_NOTE.encode()})


def google_zip(start: date = date(2026, 10, 1), end: date = date(2026, 10, 31)) -> bytes:
    return _zip({"Campaign report.csv": google_campaign_csv(start, end), "README_SAMPLE.txt": SAMPLE_NOTE.encode()})


# --------------------------------------------------------------------------- Flipkart / Instamart (generic starter layouts)
def flipkart_sales_xlsx(start: date, end: date, seed: int = 41) -> bytes:
    r = _rng(seed)
    rows = [["Order Date", "Order ID", "Order Item ID", "FSN", "SKU", "Product Title", "Event Type", "Item Quantity",
             "Final Invoice Amount", "Customer's Delivery State"]]
    for i, d in enumerate(_days(start, end)):
        for k in range(2):
            p = PRODUCTS[(i + k) % len(PRODUCTS)]
            q = r.randint(1, 3)
            rows.append([d.strftime("%d-%m-%Y"), f"OD-SAMPLE-{i}{k}", f"OI-SAMPLE-{i}{k}", p[9], p[0], p[1], "Sale", q,
                         round(q * p[12] * 0.97, 2), "Karnataka"])
    return _xlsx(rows, "Sales Report")


def flipkart_zip(start: date = date(2026, 10, 1), end: date = date(2026, 10, 31)) -> bytes:
    return _zip({"Sales_Report.xlsx": flipkart_sales_xlsx(start, end), "README_SAMPLE.txt": SAMPLE_NOTE.encode()})


def instamart_sales_xlsx(start: date, end: date, seed: int = 51) -> bytes:
    r = _rng(seed)
    rows = [["Date", "City", "Item Code", "Product Name", "Units Sold", "GMV"]]
    for d in _days(start, end):
        for c in CITIES[:3]:
            p = r.choice(PRODUCTS)
            u = r.randint(2, 20)
            rows.append([d.strftime("%d/%m/%Y"), c, p[11], p[1], u, round(u * p[5], 2)])
    return _xlsx(rows, "Sales")


def instamart_inventory_xlsx(snapshot: date, seed: int = 52) -> bytes:
    r = _rng(seed)
    rows = [["Date", "City", "Facility", "Item Code", "Product Name", "SOH"]]
    for c in CITIES[:3]:
        for p in PRODUCTS:
            rows.append([snapshot.strftime("%d/%m/%Y"), c, f"{c} POD 1", p[11], p[1], r.randint(0, 60)])
    return _xlsx(rows, "Inventory")


def instamart_zip(start: date = date(2026, 10, 1), end: date = date(2026, 10, 31)) -> bytes:
    return _zip({"Sales_Report.xlsx": instamart_sales_xlsx(start, end), "Inventory_Report.xlsx": instamart_inventory_xlsx(end),
                 "README_SAMPLE.txt": SAMPLE_NOTE.encode()})


def product_master_csv() -> bytes:
    rows = [["internal_sku", "name", "category", "weight_grams", "pack_size", "mrp", "cogs", "gst_rate", "amazon_asin",
             "amazon_seller_sku", "flipkart_fsn", "flipkart_sku", "shopify_sku", "instamart_item_code"]]
    for p in PRODUCTS:
        rows.append([p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7], p[8], p[0], p[9], p[0], p[10], p[11]])
    return _csv(rows)


def all_sample_files() -> dict[str, bytes]:
    return {
        "SAMPLE_Amazon_October_2026.zip": amazon_zip(),
        "SAMPLE_Shopify_October_2026.zip": shopify_zip(),
        "SAMPLE_Meta_Ads_October_2026.zip": meta_zip(),
        "SAMPLE_Google_Ads_October_2026.zip": google_zip(),
        "SAMPLE_Flipkart_October_2026.zip": flipkart_zip(),
        "SAMPLE_Instamart_October_2026.zip": instamart_zip(),
        "SAMPLE_product_master.csv": product_master_csv(),
    }
