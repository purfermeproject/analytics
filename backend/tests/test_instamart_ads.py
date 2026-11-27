"""Instamart Ads campaign report (layout from an original export; values synthetic)."""
from .test_api import upload

BLANK = ',""' * 29
PRE = (f'Selected Filters{BLANK}\nFrom Date,01/10/2026{BLANK[:-3]}\nTo Date,31/10/2026{BLANK[:-3]}\n'
       f'Ads Type,"Search Boost Ads, Display Ads"{BLANK[:-3]}\nCampaign Name or ID,All Campaigns{BLANK[:-3]}\n""{BLANK}\n')
HDR = ("CAMPAIGN_ID,CAMPAIGN_NAME,GOAL,CAMPAIGN_START_DATE,CAMPAIGN_END_DATE,CAMPAIGN_STATUS,BIDDING_TYPE,BUDGET_TYPE,AD_PROPERTY_COUNT,"
       "CITY_COUNT,KEYWORD_COUNT,PRODUCT_COUNT,BRAND_NAME,eCPM,eCPC,TOTAL_IMPRESSIONS,TOTAL_BUDGET,TOTAL_BUDGET_BURNT,TOTAL_CLICKS,TOTAL_CTR,"
       "TOTAL_A2C,A2C_RATE,TOTAL_GMV,TOTAL_CONVERSIONS,TOTAL_ATTRIBUTED_USER_COUNT,TOTAL_ROI,TOTAL_DIRECT_GMV_7_DAYS,TOTAL_DIRECT_ROI_7_DAYS,"
       "TOTAL_DIRECT_GMV_14_DAYS,TOTAL_DIRECT_ROI_14_DAYS\n")
ROWS = ("a1,Cookies CPC,NA,2026-08-15,,CAMPAIGN_STATUS_BOOKED,BIDDING_STRATEGY_TYPE_CPC,Daily,2,1,15,2,Brand,NA,9.5,10000,420,1000.0,100,1.00%,50,0.50%,2500.0,5,NA,2.5,2500.0,2.5,2500.0,2.5\n"
        "a2,Bars CPM,NA,2026-09-09,2026-10-02,CAMPAIGN_STATUS_PAUSED,BIDDING_STRATEGY_TYPE_CPM,Daily,1,1,5,1,Brand,0.5,NA,0,300,0,0,0.00%,0,0.00%,0.0,0,NA,0.0,0.0,0.0,0.0,0.0\n")
DATA = (PRE + HDR + ROWS).encode()


def test_instamart_ads_report(client):
    imp = upload(client, "Instamart_Ads_Oct_2026.csv", DATA, auto_commit=True)["imports"][0]
    assert imp["report_type"] == "instamart_ads" and imp["status"] == "committed"
    p = client.get(f"/api/imports/{imp['id']}").json()["preview"]
    assert p["date_range"] == ["2026-10-01", "2026-10-31"] and p["skipped_rows"] == 1  # inactive campaign skipped
    im = next(x for x in client.get("/api/ad-spend?from_month=2026-08&to_month=2026-10").json()["platforms"] if x["key"] == "instamart_ads")
    oct_ = {r["month"][:7]: r for r in im["rows"]}["2026-10"]
    assert (oct_["spend"], oct_["impressions"], oct_["clicks"], oct_["orders"], oct_["revenue"], oct_["roas"]) == (1000, 10000, 100, 5, 2500, 2.5)
    assert {r["month"][:7]: r for r in im["rows"]}["2026-08"]["spend"] is None  # not filed under campaign start month


def test_instamart_needs_platform_name_in_file_name(client):
    imp = upload(client, "campaign_report_123.csv", DATA)["imports"][0]
    assert imp["status"] == "needs_mapping"
