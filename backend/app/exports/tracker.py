"""Ad spend & recharge tracker workbook (Excel).

Generated from imported advertising reports. The user's own inputs are kept:
when an existing tracker is uploaded, its Recharge Log, Settings and any
manually typed Ad Data rows are carried over. Imported rows are tagged
"Imported: <file>" in the Source column; a manual row is dropped only when
imported data exists for the same platform and month (imported data wins).
"""
from __future__ import annotations

import io
from datetime import date, datetime

from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

DEFAULT_PLATFORMS = ["Amazon Ads", "Flipkart Ads", "Instamart Ads", "Meta Ads"]
AD_PLATFORM_LABEL = {"amazon_ads": "Amazon Ads", "flipkart_ads": "Flipkart Ads", "instamart_ads": "Instamart Ads",
                     "meta_ads": "Meta Ads", "google_ads": "Google Ads"}
IMPORTED_PREFIX = "Imported: "
NMONTHS, NDATA, NRECH = 24, 5000, 1000


def _d(v):
    if isinstance(v, datetime):
        return v.date()
    return v if isinstance(v, date) else None


def read_tracker(data: bytes) -> dict:
    """Read user inputs from an existing tracker workbook."""
    wb = load_workbook(io.BytesIO(data), data_only=True)
    out = {"start_month": None, "gst": {}, "opening": {}, "recharges": [], "manual_rows": []}
    if "Settings" in wb.sheetnames:
        st = wb["Settings"]
        out["start_month"] = _d(st["B3"].value)
        r = 6
        while st.cell(row=r, column=1).value:
            p = str(st.cell(row=r, column=1).value).strip()
            if st.cell(row=r, column=2).value is not None:
                out["gst"][p] = float(st.cell(row=r, column=2).value)
            if st.cell(row=r, column=3).value is not None:
                out["opening"][p] = float(st.cell(row=r, column=3).value)
            r += 1
    if "Recharge Log" in wb.sheetnames:
        for row in wb["Recharge Log"].iter_rows(min_row=2, max_col=6, values_only=True):
            if row[0] is None and row[1] is None and row[2] is None:
                continue
            out["recharges"].append([_d(row[0]) or row[0], *row[1:6]])
    if "Ad Data" in wb.sheetnames:
        for row in wb["Ad Data"].iter_rows(min_row=2, max_col=11, values_only=True):
            if not row[0] or row[4] is None:
                continue
            if isinstance(row[10], str) and row[10].startswith(IMPORTED_PREFIX):
                continue
            out["manual_rows"].append([row[0], _d(row[1]), _d(row[2]), *row[3:11]])
    return out


def build_tracker(imported_rows: list[list], existing: dict | None = None, data_note: str = "") -> tuple[bytes, dict]:
    """imported_rows: [platform label, period_start, period_end, campaign, spend, impressions, clicks, orders,
    revenue, attribution, source]. Returns (xlsx bytes, stats)."""
    existing = existing or {}
    gst, opening = existing.get("gst", {}), existing.get("opening", {})
    recharges = existing.get("recharges", [])
    imported_keys = {(r[0], r[1].year, r[1].month) for r in imported_rows if r[1]}
    manual, dropped = [], 0
    for r in existing.get("manual_rows", []):
        if r[1] and (r[0], r[1].year, r[1].month) in imported_keys:
            dropped += 1
            continue
        manual.append(r)
    rows = sorted(imported_rows + manual, key=lambda x: (x[1] or date.min, str(x[0]), -(x[4] or 0)))
    present = {r[0] for r in rows} | {r[1] for r in recharges if r[1]}
    PLATFORMS = DEFAULT_PLATFORMS + sorted(p for p in present if p and p not in DEFAULT_PLATFORMS)
    starts = [r[1] for r in rows if r[1]]
    start_month = existing.get("start_month") or (date(min(starts).year, min(starts).month, 1) if starts else date.today().replace(day=1))
    if not data_note:
        data_note = "Ad Data is filled from reports imported in Pur' Ferme Analytics (rows tagged 'Imported:'); rows you type yourself are kept."
    F = "Arial"; H = Font(name=F, bold=True, color="FFFFFF"); HF = PatternFill("solid", fgColor="36013F")
    B = Font(name=F); BL = Font(name=F, color="0000FF"); BOLD = Font(name=F, bold=True); GRN = Font(name=F, color="008000")
    YEL = PatternFill("solid", fgColor="FFFF00"); INP = PatternFill("solid", fgColor="FFFDE7"); CREAM = PatternFill("solid", fgColor="FBF3E3")
    thin = Side(style="thin", color="DDDDDD"); BOX = Border(top=thin, bottom=thin, left=thin, right=thin)
    INR = '₹#,##0;(₹#,##0);"-"'; INR2 = '₹#,##0.00;(₹#,##0.00);"-"'; INT = '#,##0;(#,##0);"-"'; PCT = '0.00%;(0.00%);"-"'; X = '0.00"x";(0.00"x");"-"'
    MON = "mmm yyyy"; DT = "dd-mmm-yyyy"
    NOTE = Font(name=F, italic=True, size=9, color="666666")

    def head(ws, r, labels, widths=None):
        for j, h in enumerate(labels, 1):
            c = ws.cell(row=r, column=j, value=h); c.font = H; c.fill = HF; c.border = BOX
            c.alignment = Alignment(wrap_text=True, vertical="center")
            if widths: ws.column_dimensions[get_column_letter(j)].width = widths[j - 1] if j - 1 < len(widths) else 15
        ws.row_dimensions[r].height = 32

    wb = Workbook()
    # ======================================================== How to use
    rm = wb.active; rm.title = "How to use"
    txt = [
        ("Pur' Ferme — Ad spend & recharge tracker (Amazon Ads · Flipkart Ads · Instamart Ads · Meta Ads)", "t"),
        ("", ""),
        ("EVERY MONTH (about 10 minutes)", "h"),
        ("1. Download last month's campaign report from each ad platform (as CSV/Excel, unchanged).", ""),
        ("2. AUTOMATIC: upload them in Pur' Ferme Analytics → Upload Reports → Import. Then Reports → 'Ad spend tracker (Excel)':", ""),
        ("   attach THIS file and click Update — you get it back with Ad Data refreshed; your recharges, settings and typed rows are kept.", ""),
        ("   MANUAL alternative: paste rows into 'Ad Data' yourself (Platform · Period start · Period end · Campaign · Spend · Impressions · Clicks · Orders · Revenue).", ""),
        ("3. Every time you top up an ad account, add a line in 'Recharge Log' (date, platform, amount incl. GST, reference).", ""),
        ("4. 'Monthly Summary' and 'Dashboard' update by themselves. Nothing else needs editing.", ""),
        ("", ""),
        ("WHICH CELLS TO EDIT", "h"),
        ("Light-yellow cells = your input (Ad Data, Recharge Log). Bright-yellow cells in Settings = assumptions. Everything else is a formula — don't type over it.", ""),
        ("", ""),
        ("EXAMPLES (format only — not real data)", "h"),
        ("Ad Data row:       Amazon Ads | 01-Dec-2026 | 31-Dec-2026 | SP - Cookies Auto | 12500 | 180000 | 1500 | 60 | 21000 | 7-day | Amazon Ads console", ""),
        ("Recharge Log row:  05-Dec-2026 | Meta Ads | 29500 | Card | Txn 123456 | December top-up", ""),
        ("", ""),
        ("RULES", "h"),
        ("• Use one row per campaign per period. Monthly periods (1st to last day) give the cleanest month totals. A row is counted in the month of its Period start.", ""),
        ("• Don't paste the same month twice for a platform. If a platform revises numbers, replace the old rows instead of adding new ones.", ""),
        ("• Spend = amount excl. GST as shown in the ad platform. Recharge = what you actually paid in (incl. GST).", ""),
        ("• Meta: Orders = 'Results' only when the result is a purchase; Revenue = Purchase ROAS × Spend; Clicks = Link clicks.", ""),
        ("• Each platform counts attributed orders its own way, so ROAS is best compared within a platform over time.", ""),
        ("• GST rate (default 18%) and opening wallet balances are in 'Settings'. Months start from the Start month in Settings and run for 24 months.", ""),
        ("", ""),
        ("DATA ALREADY LOADED", "h"),
        (data_note, ""),
    ]
    for i, (t, k) in enumerate(txt, 1):
        c = rm.cell(row=i, column=1, value=t)
        c.font = Font(name=F, bold=k in ("t", "h"), size=14 if k == "t" else 10, color="36013F" if k else "000000")
    rm.column_dimensions["A"].width = 150

    # ======================================================== Settings
    st = wb.create_sheet("Settings")
    st["A1"] = "Settings"; st["A1"].font = Font(name=F, bold=True, size=13, color="36013F")
    st["A3"] = "Start month"; st["A3"].font = BOLD
    st["B3"] = start_month; st["B3"].number_format = MON; st["B3"].font = BL; st["B3"].fill = YEL
    st["C3"] = "First month shown in the summaries (24 months from here)."; st["C3"].font = NOTE
    head(st, 5, ["Platform", "GST on ad spend", "Opening wallet balance before start month (₹)"], [18, 18, 40])
    for i, p in enumerate(PLATFORMS, 6):
        st.cell(row=i, column=1, value=p).font = BOLD
        g = st.cell(row=i, column=2, value=gst.get(p, 0.18)); g.font = BL; g.fill = YEL; g.number_format = "0%"
        o = st.cell(row=i, column=3, value=opening.get(p, 0)); o.font = BL; o.fill = YEL; o.number_format = INR
        for c in range(1, 4): st.cell(row=i, column=c).border = BOX
    st["B6"].comment = Comment("Assumption: 18% GST on digital advertising in India. Change per platform if your invoices differ.", "Tracker")
    st[f"A{7+len(PLATFORMS)}"] = "Platform names in Ad Data and Recharge Log must match this list (use the dropdowns)."; st[f"A{7+len(PLATFORMS)}"].font = NOTE
    PL = f"Settings!$A$6:$A${5+len(PLATFORMS)}"

    # ======================================================== Ad Data (input)
    ad = wb.create_sheet("Ad Data")
    ah = ["Platform", "Period start", "Period end", "Campaign", "Spend (₹, excl. GST)", "Impressions", "Clicks", "Orders", "Revenue (₹)",
          "Attribution", "Source / notes", "Month", "ROAS", "CPC (₹)", "CTR"]
    head(ad, 1, ah, [15, 13, 13, 42, 16, 13, 10, 9, 14, 30, 28, 11, 9, 10, 9])
    for j in range(12, 16): ad.cell(row=1, column=j).fill = PatternFill("solid", fgColor="6B4C70")
    for i in range(2, NDATA + 2):
        if i - 2 < len(rows):
            for j, v in enumerate(rows[i - 2], 1): ad.cell(row=i, column=j, value=v).font = B
        ad.cell(row=i, column=12, value=f'=IF(B{i}="","",DATE(YEAR(B{i}),MONTH(B{i}),1))').number_format = MON
        ad.cell(row=i, column=13, value=f'=IF(E{i}="","",IFERROR(I{i}/E{i},0))').number_format = X
        ad.cell(row=i, column=14, value=f'=IF(E{i}="","",IFERROR(E{i}/G{i},0))').number_format = INR2
        ad.cell(row=i, column=15, value=f'=IF(E{i}="","",IFERROR(G{i}/F{i},0))').number_format = PCT
        for col, fmt in ((2, DT), (3, DT), (5, INR2), (6, INT), (7, INT), (8, INT), (9, INR2)):
            ad.cell(row=i, column=col).number_format = fmt
        for col in range(1, 12): ad.cell(row=i, column=col).fill = INP
    dv = DataValidation(type="list", formula1=PL, allow_blank=True, showErrorMessage=True, errorTitle="Platform", error="Choose a platform from the list (Settings).")
    ad.add_data_validation(dv); dv.add(f"A2:A{NDATA+1}")
    dd = DataValidation(type="date", operator="greaterThan", formula1="DATE(2020,1,1)", allow_blank=True, showErrorMessage=True, error="Enter a date, e.g. 01-12-2026")
    ad.add_data_validation(dd); dd.add(f"B2:C{NDATA+1}")
    ad.freeze_panes = "E2"; ad.auto_filter.ref = f"A1:O{NDATA+1}"

    # ======================================================== Recharge Log (input)
    rl = wb.create_sheet("Recharge Log")
    head(rl, 1, ["Date", "Platform", "Amount paid (₹, incl. GST)", "Payment mode", "Reference / invoice no.", "Notes", "Month"], [13, 15, 22, 14, 24, 36, 11])
    rl.cell(row=1, column=7).fill = PatternFill("solid", fgColor="6B4C70")
    for i in range(2, NRECH + 2):
        if i - 2 < len(recharges):
            for j, v in enumerate(recharges[i - 2], 1): rl.cell(row=i, column=j, value=v).font = B
        rl.cell(row=i, column=1).number_format = DT; rl.cell(row=i, column=3).number_format = INR2
        rl.cell(row=i, column=7, value=f'=IF(A{i}="","",DATE(YEAR(A{i}),MONTH(A{i}),1))').number_format = MON
        for col in range(1, 7): rl.cell(row=i, column=col).fill = INP
    dv2 = DataValidation(type="list", formula1=PL, allow_blank=True, showErrorMessage=True, error="Choose a platform from the list."); rl.add_data_validation(dv2); dv2.add(f"B2:B{NRECH+1}")
    dd2 = DataValidation(type="date", operator="greaterThan", formula1="DATE(2020,1,1)", allow_blank=True, showErrorMessage=True, error="Enter a date"); rl.add_data_validation(dd2); dd2.add(f"A2:A{NRECH+1}")
    pm = DataValidation(type="list", formula1='"Card,UPI,Net banking,Bank transfer,Wallet adjustment,Other"', allow_blank=True); rl.add_data_validation(pm); pm.add(f"D2:D{NRECH+1}")
    rl.freeze_panes = "A2"; rl.auto_filter.ref = f"A1:G{NRECH+1}"

    # ======================================================== Monthly Summary (platform x month)
    A = lambda col: f"'Ad Data'!${col}$2:${col}${NDATA+1}"
    RL = lambda col: f"'Recharge Log'!${col}$2:${col}${NRECH+1}"
    ms = wb.create_sheet("Monthly Summary", 1)
    ms["A1"] = "Monthly summary by platform"; ms["A1"].font = Font(name=F, bold=True, size=13, color="36013F")
    ms["A2"] = "All formulas — add data in 'Ad Data' and 'Recharge Log'. '-' means no data for that month."; ms["A2"].font = NOTE
    mh = ["Platform", "Month", "Spend (₹)", "Impressions", "Clicks", "Orders", "Revenue (₹)", "ROAS", "CPC (₹)", "CTR", "Cost per order (₹)",
          "GST (₹)", "Spend incl. GST (₹)", "Recharged (₹)", "Recharged − Spend incl. GST (₹)", "Wallet balance (₹)"]
    HR = 4; head(ms, HR, mh, [15, 11, 13, 13, 10, 9, 14, 9, 10, 9, 15, 12, 16, 14, 20, 16])
    r = HR + 1
    for pi, p in enumerate(PLATFORMS):
        pstart = r
        for k in range(NMONTHS):
            mcell = f"=EDATE(Settings!$B$3,{k})"
            crit = f"{A('A')},$A{r},{A('L')},$B{r}"
            vals = [p, mcell, f"=SUMIFS({A('E')},{crit})", f"=SUMIFS({A('F')},{crit})", f"=SUMIFS({A('G')},{crit})", f"=SUMIFS({A('H')},{crit})",
                    f"=SUMIFS({A('I')},{crit})", f"=IFERROR(G{r}/C{r},0)", f"=IFERROR(C{r}/E{r},0)", f"=IFERROR(E{r}/D{r},0)", f"=IFERROR(C{r}/F{r},0)",
                    f"=C{r}*Settings!$B${6+pi}", f"=C{r}+L{r}", f"=SUMIFS({RL('C')},{RL('B')},$A{r},{RL('G')},$B{r})", f"=N{r}-M{r}",
                    f"=Settings!$C${6+pi}+SUM(N${pstart}:N{r})-SUM(M${pstart}:M{r})"]
            for j, v in enumerate(vals, 1):
                c = ms.cell(row=r, column=j, value=v); c.font = B; c.border = BOX
            r += 1
        tot = [f"{p} total", "", *[f"=SUM({get_column_letter(j)}{pstart}:{get_column_letter(j)}{r-1})" for j in range(3, 8)],
               f"=IFERROR(G{r}/C{r},0)", f"=IFERROR(C{r}/E{r},0)", f"=IFERROR(E{r}/D{r},0)", f"=IFERROR(C{r}/F{r},0)",
               f"=SUM(L{pstart}:L{r-1})", f"=SUM(M{pstart}:M{r-1})", f"=SUM(N{pstart}:N{r-1})", f"=N{r}-M{r}", f"=P{r-1}"]
        for j, v in enumerate(tot, 1):
            c = ms.cell(row=r, column=j, value=v); c.font = BOLD; c.fill = CREAM; c.border = BOX
        r += 2
    last = r - 1
    fm = {2: MON, 3: INR, 4: INT, 5: INT, 6: INT, 7: INR, 8: X, 9: INR2, 10: PCT, 11: INR, 12: INR, 13: INR, 14: INR, 15: INR, 16: INR}
    for row in ms.iter_rows(min_row=HR + 1, max_row=last):
        for c in row:
            if c.column in fm: c.number_format = fm[c.column]
    ms.freeze_panes = "C5"; ms.auto_filter.ref = f"A{HR}:P{last}"

    # ======================================================== Dashboard (all platforms by month)
    db = wb.create_sheet("Dashboard", 1)
    db["A1"] = "All platforms — monthly ad spend, results & recharges"; db["A1"].font = Font(name=F, bold=True, size=13, color="36013F")
    db["A2"] = "Updates automatically. Wallet balance = opening balance + all recharges − all spend incl. GST up to that month."; db["A2"].font = NOTE
    dh = ["Month"] + [f"{p} spend (₹)" for p in PLATFORMS] + ["Total spend (₹)", "Spend incl. GST (₹)", "Recharged (₹)", "Orders", "Revenue (₹)",
          "Blended ROAS", "Wallet balance, all platforms (₹)"]
    n = len(PLATFORMS)
    L = lambda k: get_column_letter(k)
    cT, cG, cR, cO, cV, cRO, cW = (n + 2 + i for i in range(7))  # total, incl GST, recharged, orders, revenue, ROAS, wallet
    head(db, 4, dh, [11] + [15] * n + [15, 17, 14, 10, 14, 12, 22])
    MS = lambda col: f"'Monthly Summary'!${col}${HR+1}:${col}${last}"
    for k in range(NMONTHS):
        rr = 5 + k
        vals = [f"=EDATE(Settings!$B$3,{k})"] + [f"=SUMIFS({MS('C')},{MS('A')},\"{p}\",{MS('B')},$A{rr})" for p in PLATFORMS] + [
            f"=SUM(B{rr}:{L(n+1)}{rr})", f"=SUMIFS({MS('M')},{MS('B')},$A{rr})", f"=SUMIFS({MS('N')},{MS('B')},$A{rr})",
            f"=SUMIFS({MS('F')},{MS('B')},$A{rr})", f"=SUMIFS({MS('G')},{MS('B')},$A{rr})", f"=IFERROR({L(cV)}{rr}/{L(cT)}{rr},0)",
            f"=SUM(Settings!$C$6:$C${5+n})+SUM({L(cR)}$5:{L(cR)}{rr})-SUM({L(cG)}$5:{L(cG)}{rr})"]
        for j, v in enumerate(vals, 1):
            c = db.cell(row=rr, column=j, value=v); c.font = B; c.border = BOX
    tr = 5 + NMONTHS
    tv = ["Total"] + [f"=SUM({L(j)}5:{L(j)}{tr-1})" for j in range(2, cRO)] + [f"=IFERROR({L(cV)}{tr}/{L(cT)}{tr},0)", f"={L(cW)}{tr-1}"]
    for j, v in enumerate(tv, 1):
        c = db.cell(row=tr, column=j, value=v); c.font = BOLD; c.fill = CREAM; c.border = BOX
    for row in db.iter_rows(min_row=5, max_row=tr):
        for c in row:
            c.number_format = MON if c.column == 1 else (X if c.column == cRO else (INT if c.column == cO else INR))
    db.cell(row=tr, column=1).number_format = "General"
    ch = BarChart(); ch.type = "col"; ch.grouping = "stacked"; ch.overlap = 100; ch.title = "Ad spend by platform (₹, excl. GST)"
    ch.add_data(Reference(db, min_col=2, max_col=1 + len(PLATFORMS), min_row=4, max_row=4 + NMONTHS), titles_from_data=True)
    ch.set_categories(Reference(db, min_col=1, min_row=5, max_row=4 + NMONTHS))
    ch.y_axis.number_format = '#,##0'; ch.x_axis.number_format = MON; ch.height, ch.width = 9, 26
    ch.roundedCorners = False; ch.legend.overlay = False; ch.title.overlay = False; ch.x_axis.delete = False; ch.y_axis.delete = False
    for s, col in zip(ch.series, ["257DE0", "00B894", "F2A600", "6A4CE2", "008A17"]):
        s.graphicalProperties.solidFill = col; s.graphicalProperties.line.solidFill = col
    db.add_chart(ch, f"A{tr+3}")
    db.freeze_panes = "B5"

    wb.calculation.fullCalcOnLoad = True
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue(), {"imported_rows": len(imported_rows), "manual_rows_kept": len(manual), "manual_rows_replaced": dropped,
                            "recharges": len(recharges), "platforms": PLATFORMS}
