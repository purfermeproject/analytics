"""Meta Ads Manager default campaign export (layout validated against original exports; values here are synthetic)."""
from datetime import date

from app.ingestion.parse import parse_sheet

from .helpers import csv_bytes, one_sheet, template

HEADER = ["Reporting starts", "Reporting ends", "Campaign name", "Campaign delivery", "Attribution setting", "Results", "Result indicator",
          "Cost per results", "Ad set budget", "Ad set budget type", "Amount spent (INR)", "Impressions", "Reach", "Ends", "Meta leads",
          "Results ROAS", "Result ROAS indicator", "CPM (cost per 1,000 impressions) (INR)", "Frequency", "Clicks (all)",
          "Cost per unique click (all) (INR)", "shop_clicks", "Unique CTR (all)", "CPC (all) (INR)", "CPC (cost per link click) (INR)",
          "CTR (all)", "Link clicks", "Landing page views", "Instagram follows", "Adds to cart", "Checkouts initiated",
          "Purchase ROAS (return on ad spend)", "Results (initial)", "Results (initial) indicator"]


def row(name, results, indicator, spend, imp, link_clicks, roas, res_roas="", res_roas_ind=""):
    r = {h: "" for h in HEADER}
    r.update({"Reporting starts": "2026-10-01", "Reporting ends": "2026-10-31", "Campaign name": name, "Campaign delivery": "active",
              "Attribution setting": "7-day click, 1-day view", "Results": results, "Result indicator": indicator,
              "Ad set budget": "Using ad set budget", "Amount spent (INR)": spend, "Impressions": imp, "Link clicks": link_clicks,
              "Purchase ROAS (return on ad spend)": roas, "Results ROAS": res_roas, "Result ROAS indicator": res_roas_ind})
    return [r[h] for h in HEADER]


def test_default_meta_export():
    data = csv_bytes([HEADER,
                      row("Sales A", "10", "actions:offsite_conversion.fb_pixel_purchase", "1000", "5000", "100", "2.5"),
                      row("Traffic B", "500", "actions:omni_landing_page_view", "200", "8000", "450", ""),
                      row("ATC C", "20", "actions:offsite_conversion.fb_pixel_add_to_cart", "300", "3000", "90", "", "9.0",
                          "action_values:offsite_conversion.fb_pixel_add_to_cart"),
                      row("Paused D", "", "", "0", "0", "0", "")])
    sheet = one_sheet("Purferme-Project-Campaigns-1-Oct-2026-31-Oct-2026.csv", data)
    rep = parse_sheet(sheet, template("meta_ads_campaign"))
    recs = {r["campaign_name"]: r for r in rep.records}
    assert set(recs) == {"Sales A", "Traffic B", "ATC C"} and rep.skipped_rows == 1  # zero-activity campaign skipped
    a, b, c = recs["Sales A"], recs["Traffic B"], recs["ATC C"]
    assert (a["spend"], a["clicks"], a["attributed_orders"], a["attributed_revenue"]) == (1000, 100, 10, 2500)
    assert (b["attributed_orders"], b["attributed_revenue"]) == (0, 0)   # landing page views are not purchases
    assert (c["attributed_orders"], c["attributed_revenue"]) == (0, 0)   # add-to-cart value is not purchase value
    assert a["currency"] == "INR" and not a["is_daily"]
    assert (a["period_start"], a["period_end"]) == (date(2026, 10, 1), date(2026, 10, 31))


def test_meta_no_data_available_months(client):
    header = ('"Reporting starts","Reporting ends","Ad name","Ad delivery","Attribution setting",Results,"Result indicator",'
              '"Amount spent (INR)",Impressions,Reach,"Link clicks","Purchase ROAS (return on ad spend)"\n')
    data = (header + '"No data available."\n').encode()
    for name in ("Meta_Ads_Feb_2026.csv", "Meta_Ads_March_2026.csv"):  # identical bytes, different months
        r = client.post("/api/uploads", files=[("files", (name, data, "text/csv"))], data={"auto_commit": "true"}).json()
        imp = r["uploads"][0]["imports"][0]
        assert imp["status"] == "committed" and not imp.get("failed_records"), imp
        assert "No data available" in imp["note"]
