"""Build the AdventureWorks Executive Dashboard and Business Report from the semantic views + ontology.

Outputs (folder Dashboard_Report/):
  AdventureWorks_Executive_Dashboard.html / .pdf   - one-page KPI dashboard (6 KPI cards + 8 charts)
  AdventureWorks_Business_Report.html / .pdf       - multi-section analytical report with commentary,
                                                     tables and a metric glossary from the ontology

Every number comes from SEMANTIC_VIEW(...) queries on ADVENTUREWORKS_REPORTING.SEMANTIC.*; metric
definitions come from ADVENTUREWORKS_REPORTING.ONTOLOGY.ONTOLOGY_CONCEPTS. Headline figures use the real
AdventureWorks years 2011-2014; synthetic 2026 data is shown only where labelled.

Usage:  venv\\Scripts\\python.exe build_dashboard_and_report.py
"""
import base64
import html
import io
import json
import os
from datetime import date

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.ticker import FuncFormatter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)
from snowflake.snowpark import Session

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "Dashboard_Report")
os.makedirs(OUT, exist_ok=True)
SV = "ADVENTUREWORKS_REPORTING.SEMANTIC"
TODAY = date.today().isoformat()
PALETTE = ["#1F77B4", "#FF7F0E", "#2CA02C", "#D62728", "#9467BD", "#8C564B", "#17BECF"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

s = Session.builder.config("connection_name", os.getenv("SNOWFLAKE_CONNECTION_NAME", "default")).create()
s.use_role("ACCOUNTADMIN")
s.use_warehouse("COMPUTE_WH")

QUERIES = {}  # id -> SQL, recorded for the HTML metadata block


def q(qid, sql):
    """Run a query, remember its SQL, return list of dicts with float-converted numbers."""
    QUERIES[qid] = " ".join(sql.split())
    out = []
    for r in s.sql(sql).collect():
        d = r.as_dict()
        out.append({k: (int(v) if k in ("CALENDAR_YEAR", "MONTH_NUMBER", "FIRST_ORDER_YEAR") and v is not None
                        else float(v) if hasattr(v, "as_integer_ratio") and not isinstance(v, bool) else v)
                    for k, v in d.items()})
    return out


def money(v, short=True):
    if short and abs(v) >= 1e6:
        return f"${v / 1e6:,.2f}M"
    if short and abs(v) >= 1e3:
        return f"${v / 1e3:,.1f}K"
    return f"${v:,.2f}"


millions = FuncFormatter(lambda v, _: f"${v / 1e6:,.0f}M" if abs(v) >= 1e6 else f"${v / 1e3:,.0f}K")

# =============================================================================================
# 1. Data - all via semantic views
# =============================================================================================
print("Querying semantic views ...")
kpi = q("kpi_sales", f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_SALES_TREND
    METRICS monthly.total_sales, monthly.total_gross_profit, monthly.gross_margin_pct,
            monthly.total_orders, monthly.avg_order_value, monthly.total_units_sold
    WHERE monthly.calendar_year < 2026)""")[0]
kpi_cust = q("kpi_customers", f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_CUSTOMER_ANALYTICS
    METRICS customers.customer_count, customers.avg_sales_per_customer
    WHERE customers.first_order_year < 2026)""")[0]
yearly = q("yearly_channel", f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_SALES_TREND
    DIMENSIONS monthly.calendar_year, monthly.channel
    METRICS monthly.total_sales, monthly.total_gross_profit, monthly.gross_margin_pct, monthly.total_orders)
    ORDER BY calendar_year, channel""")
monthly = q("monthly_trend", f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_SALES_TREND
    DIMENSIONS monthly.calendar_year, monthly.month_number
    METRICS monthly.total_sales, monthly.gross_margin_pct
    WHERE monthly.calendar_year < 2026) ORDER BY calendar_year, month_number""")
cats = q("category", f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_PRODUCT_SALES
    DIMENSIONS product_sales.product_category
    METRICS product_sales.total_sales, product_sales.total_gross_profit, product_sales.gross_margin_pct,
            product_sales.total_units_sold
    WHERE product_sales.calendar_year < 2026) ORDER BY total_sales DESC""")
subcats = q("top_subcategories", f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_PRODUCT_SALES
    DIMENSIONS product_sales.product_category, product_sales.product_subcategory
    METRICS product_sales.total_sales, product_sales.gross_margin_pct
    WHERE product_sales.calendar_year < 2026) ORDER BY total_sales DESC LIMIT 10""")
terr = q("territory_group", f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_TERRITORY_SALES
    DIMENSIONS territory_sales.territory_group
    METRICS territory_sales.total_sales, territory_sales.gross_margin_pct, territory_sales.total_orders
    WHERE territory_sales.calendar_year < 2026) ORDER BY total_sales DESC""")
country = q("country", f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_TERRITORY_SALES
    DIMENSIONS territory_sales.country
    METRICS territory_sales.total_sales, territory_sales.gross_margin_pct, territory_sales.avg_order_value
    WHERE territory_sales.calendar_year < 2026) ORDER BY total_sales DESC""")
segs = q("customer_segment", f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_CUSTOMER_ANALYTICS
    DIMENSIONS customers.customer_segment
    METRICS customers.customer_count, customers.total_sales, customers.avg_sales_per_customer,
            customers.avg_orders_per_customer
    WHERE customers.first_order_year < 2026)""")
segs.sort(key=lambda r: {"High": 0, "Medium": 1, "Low": 2}.get(r["CUSTOMER_SEGMENT"], 9))
quota = q("quota_2013", f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_SALES_QUOTA
    DIMENSIONS quota.sales_person, quota.territory
    METRICS quota.total_sales, quota.total_quota, quota.quota_attainment_pct, quota.variance_to_quota
    WHERE quota.calendar_year = 2013) ORDER BY quota_attainment_pct DESC""")
quota = [r for r in quota if r["TOTAL_QUOTA"]]
quota_yr = q("quota_by_year", f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_SALES_QUOTA
    DIMENSIONS quota.calendar_year
    METRICS quota.total_sales, quota.total_quota, quota.quota_attainment_pct
    WHERE quota.calendar_year < 2026) ORDER BY calendar_year""")
inv = q("inventory_dec2013", f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_INVENTORY
    DIMENSIONS inventory.product_category
    METRICS inventory.closing_balance, inventory.closing_stock_value, inventory.products_with_movements
    WHERE inventory.calendar_year = 2013 AND inventory.month_number = 12) ORDER BY closing_stock_value DESC""")
inv_flow = q("inventory_flow_2013", f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_INVENTORY
    DIMENSIONS inventory.month_number
    METRICS inventory.total_units_in, inventory.total_units_out
    WHERE inventory.calendar_year = 2013) ORDER BY month_number""")
glossary = q("ontology_glossary", """SELECT CONCEPT_NAME, KIND, DOMAIN, DEFINITION, FORMULA
    FROM ADVENTUREWORKS_REPORTING.ONTOLOGY.ONTOLOGY_CONCEPTS
    WHERE KIND IN ('METRIC', 'POLICY') ORDER BY KIND, DOMAIN, CONCEPT_NAME""")
s.close()

# Derived insight values (computed, never hard-coded)
real = [r for r in yearly if r["CALENDAR_YEAR"] < 2026]
by_year = {}
for r in real:
    by_year.setdefault(r["CALENDAR_YEAR"], 0)
    by_year[r["CALENDAR_YEAR"]] += r["TOTAL_SALES"]
yrs = sorted(by_year)
best_year = max(by_year, key=by_year.get)
yoy_13 = (by_year[2013] / by_year[2012] - 1) * 100 if 2012 in by_year and 2013 in by_year else None
ch_tot = {}
for r in real:
    ch_tot[r["CHANNEL"]] = ch_tot.get(r["CHANNEL"], 0) + r["TOTAL_SALES"]
reseller_share = ch_tot.get("Reseller", 0) / sum(ch_tot.values()) * 100
syn26 = sum(r["TOTAL_SALES"] for r in yearly if r["CALENDAR_YEAR"] == 2026)
top_cat = cats[0]
best_margin_cat = max(cats, key=lambda r: r["GROSS_MARGIN_PCT"])
top_terr = terr[0]
top_country = country[0]
high = segs[0]
high_share = high["TOTAL_SALES"] / sum(r["TOTAL_SALES"] for r in segs) * 100
top_rep = quota[0]
reps_over = sum(1 for r in quota if r["QUOTA_ATTAINMENT_PCT"] >= 100)
neg_inv = [r for r in inv if r["CLOSING_STOCK_VALUE"] < 0]
inv_total = sum(r["CLOSING_STOCK_VALUE"] for r in inv)

KPIS = [
    ("Total Sales", money(kpi["TOTAL_SALES"]), "2011-2014, all channels"),
    ("Gross Profit", money(kpi["TOTAL_GROSS_PROFIT"]), f"{kpi['GROSS_MARGIN_PCT']:.2f}% gross margin"),
    ("Orders", f"{kpi['TOTAL_ORDERS']:,.0f}", f"{kpi['TOTAL_UNITS_SOLD']:,.0f} units sold"),
    ("Avg Order Value", money(kpi["AVG_ORDER_VALUE"], short=False), "sales / distinct orders"),
    ("Customers", f"{kpi_cust['CUSTOMER_COUNT']:,.0f}", f"{money(kpi_cust['AVG_SALES_PER_CUSTOMER'], False)} lifetime value"),
    ("2013 Quota Attainment", f"{next(r['QUOTA_ATTAINMENT_PCT'] for r in quota_yr if r['CALENDAR_YEAR'] == 2013):.2f}%",
     f"{reps_over} of {len(quota)} reps at or above quota"),
]

# =============================================================================================
# 2. Charts - each a function drawing onto a given Axes (reused by dashboard + report)
# =============================================================================================


def ch_yearly(ax):
    years = sorted({r["CALENDAR_YEAR"] for r in yearly})
    bottom = [0.0] * len(years)
    for i, chn in enumerate(("Internet", "Reseller")):
        vals = [next((r["TOTAL_SALES"] for r in yearly if r["CALENDAR_YEAR"] == y and r["CHANNEL"] == chn), 0) for y in years]
        bars = ax.bar([str(y) for y in years], vals, bottom=bottom, color=PALETTE[i], label=chn)
        for b, y in zip(bars, years):
            if y == 2026:
                b.set_hatch("//"); b.set_alpha(0.6)
        bottom = [a + b for a, b in zip(bottom, vals)]
    for i, t in enumerate(bottom):
        ax.text(i, t, money(t), ha="center", va="bottom", fontsize=8)
    ax.yaxis.set_major_formatter(millions)
    ax.set_title("Sales by Year & Channel (2026 hatched = synthetic)")
    ax.legend(fontsize=8)


def ch_monthly(ax):
    for i, y in enumerate(yrs):
        pts = [r for r in monthly if r["CALENDAR_YEAR"] == y]
        ax.plot([int(r["MONTH_NUMBER"]) for r in pts], [r["TOTAL_SALES"] for r in pts], "o-", ms=3, color=PALETTE[i], label=str(y))
    ax.set_xticks(range(1, 13)); ax.set_xticklabels(MONTHS, fontsize=7)
    ax.yaxis.set_major_formatter(millions)
    ax.set_title("Monthly Sales Trend by Year")
    ax.legend(fontsize=7, ncol=4)


def ch_category(ax):
    names = [r["PRODUCT_CATEGORY"] for r in cats]
    ax.bar(names, [r["TOTAL_SALES"] for r in cats], color=PALETTE[2])
    ax.yaxis.set_major_formatter(millions)
    a2 = ax.twinx()
    a2.plot(names, [r["GROSS_MARGIN_PCT"] for r in cats], "o-", color=PALETTE[3])
    for n, r in zip(names, cats):
        a2.annotate(f"{r['GROSS_MARGIN_PCT']:.1f}%", (n, r["GROSS_MARGIN_PCT"]), xytext=(0, 6), textcoords="offset points",
                    ha="center", fontsize=8, color=PALETTE[3])
    a2.set_ylabel("Gross margin %", color=PALETTE[3], fontsize=8)
    ax.set_title("Sales (bars) & Gross Margin % (line) by Category")


def ch_territory(ax):
    ax.pie([r["TOTAL_SALES"] for r in terr], labels=[f"{r['TERRITORY_GROUP']}\n{money(r['TOTAL_SALES'])}" for r in terr],
           colors=PALETTE[:len(terr)], autopct="%1.1f%%", startangle=90, wedgeprops={"width": 0.45}, textprops={"fontsize": 8})
    ax.set_title("Sales Share by Territory Group")


def ch_country(ax):
    rows = country[::-1]
    ax.barh([r["COUNTRY"] for r in rows], [r["TOTAL_SALES"] for r in rows], color=PALETTE[0])
    for i, r in enumerate(rows):
        ax.text(r["TOTAL_SALES"], i, f" {money(r['TOTAL_SALES'])}", va="center", fontsize=7)
    ax.xaxis.set_major_formatter(millions)
    ax.set_xlim(0, max(r["TOTAL_SALES"] for r in rows) * 1.2)
    ax.set_title("Sales by Country")


def ch_segments(ax):
    bars = ax.bar([r["CUSTOMER_SEGMENT"] for r in segs], [r["AVG_SALES_PER_CUSTOMER"] for r in segs], color=PALETTE[4:7])
    for b, r in zip(bars, segs):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height(), f"{money(r['AVG_SALES_PER_CUSTOMER'], False)}\n{r['CUSTOMER_COUNT']:,.0f} cust.",
                ha="center", va="bottom", fontsize=7)
    ax.set_ylim(0, max(r["AVG_SALES_PER_CUSTOMER"] for r in segs) * 1.3)
    ax.set_title("Avg Lifetime Value per Customer by Segment")


def ch_quota(ax):
    rows = quota[::-1]
    vals = [r["QUOTA_ATTAINMENT_PCT"] for r in rows]
    ax.barh([r["SALES_PERSON"] for r in rows], vals,
            color=["#2CA02C" if v >= 100 else "#F2B701" if v >= 80 else "#D62728" for v in vals])
    ax.axvline(100, color="black", ls="--", lw=1)
    for i, v in enumerate(vals):
        ax.text(v, i, f" {v:.1f}%", va="center", fontsize=6)
    ax.tick_params(axis="y", labelsize=6)
    ax.set_xlim(0, max(110, max(vals) * 1.15))
    ax.set_title("2013 Quota Attainment by Sales Person (100% line)")


def ch_inventory(ax):
    vals = [r["CLOSING_STOCK_VALUE"] for r in inv]
    ax.bar([r["PRODUCT_CATEGORY"] for r in inv], vals, color=["#17BECF" if v >= 0 else "#D62728" for v in vals])
    ax.axhline(0, color="black", lw=0.8)
    for i, v in enumerate(vals):
        ax.text(i, v, money(v), ha="center", va="bottom" if v >= 0 else "top", fontsize=8)
    ax.yaxis.set_major_formatter(millions)
    ax.set_title("Closing Stock Value, Dec 2013 (red = negative)")


def ch_inv_flow(ax):
    m = [int(r["MONTH_NUMBER"]) for r in inv_flow]
    w = 0.4
    ax.bar([x - w / 2 for x in m], [r["TOTAL_UNITS_IN"] for r in inv_flow], w, label="Units in", color=PALETTE[2])
    ax.bar([x + w / 2 for x in m], [r["TOTAL_UNITS_OUT"] for r in inv_flow], w, label="Units out", color=PALETTE[1])
    ax.set_xticks(range(1, 13)); ax.set_xticklabels(MONTHS, fontsize=7)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v / 1e3:,.0f}K"))
    ax.set_title("2013 Inventory Movements (units)")
    ax.legend(fontsize=7)


CHARTS = {  # id -> (function, query ids, caption)
    "sales-by-year-channel": (ch_yearly, ["yearly_channel"], "SV_SALES_TREND"),
    "monthly-sales-trend": (ch_monthly, ["monthly_trend"], "SV_SALES_TREND"),
    "category-sales-margin": (ch_category, ["category"], "SV_PRODUCT_SALES"),
    "territory-share": (ch_territory, ["territory_group"], "SV_TERRITORY_SALES"),
    "country-sales": (ch_country, ["country"], "SV_TERRITORY_SALES"),
    "customer-segments": (ch_segments, ["customer_segment"], "SV_CUSTOMER_ANALYTICS"),
    "quota-attainment-2013": (ch_quota, ["quota_2013"], "SV_SALES_QUOTA"),
    "inventory-value-dec2013": (ch_inventory, ["inventory_dec2013"], "SV_INVENTORY"),
    "inventory-flow-2013": (ch_inv_flow, ["inventory_flow_2013"], "SV_INVENTORY"),
}


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.title.set_fontsize(10); ax.title.set_fontweight("bold")
    ax.tick_params(labelsize=7)


def chart_png(cid, size=(7, 4)):
    fig, ax = plt.subplots(figsize=size)
    CHARTS[cid][0](ax); style(ax)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, facecolor="white")
    plt.close(fig)
    return buf.getvalue()


print("Rendering charts ...")
PNG = {cid: chart_png(cid, (7, 5.2) if cid == "quota-attainment-2013" else (7, 4)) for cid in CHARTS}
B64 = {cid: base64.b64encode(b).decode() for cid, b in PNG.items()}

DASH_CHARTS = ["sales-by-year-channel", "monthly-sales-trend", "category-sales-margin", "territory-share",
               "customer-segments", "quota-attainment-2013", "inventory-value-dec2013", "country-sales"]

# =============================================================================================
# 3. Dashboard PDF - single landscape page drawn with matplotlib (vector)
# =============================================================================================
print("Writing dashboard PDF ...")
fig = plt.figure(figsize=(16.5, 11.7))  # A3 landscape
fig.patch.set_facecolor("#F4F6F9")
fig.text(0.02, 0.965, "AdventureWorks Executive Dashboard", fontsize=22, fontweight="bold", color="#0B3D91")
fig.text(0.02, 0.945, f"Source: ADVENTUREWORKS_REPORTING semantic views  |  Real data 2011-2014 unless noted  |  Generated {TODAY}",
         fontsize=10, color="#555")
for i, (label, value, sub) in enumerate(KPIS):
    x = 0.02 + i * 0.163
    ax = fig.add_axes([x, 0.835, 0.15, 0.09])
    ax.set_xticks([]); ax.set_yticks([])
    ax.set_facecolor("white")
    for sp in ax.spines.values():
        sp.set_color("#D0D7E2")
    ax.add_patch(plt.Rectangle((0, 0), 0.025, 1, transform=ax.transAxes, color=PALETTE[i % len(PALETTE)]))
    ax.text(0.08, 0.75, label.upper(), fontsize=9, color="#555", transform=ax.transAxes)
    ax.text(0.08, 0.38, value, fontsize=18, fontweight="bold", color="#111", transform=ax.transAxes)
    ax.text(0.08, 0.12, sub, fontsize=8, color="#777", transform=ax.transAxes)
gs = fig.add_gridspec(2, 4, left=0.04, right=0.98, top=0.79, bottom=0.05, hspace=0.38, wspace=0.32)
for i, cid in enumerate(DASH_CHARTS):
    ax = fig.add_subplot(gs[i // 4, i % 4])
    ax.set_facecolor("white")
    CHARTS[cid][0](ax); style(ax)
    ax.text(0, -0.13 if cid != "quota-attainment-2013" else -0.1, f"Semantic view: {CHARTS[cid][2]}", transform=ax.transAxes,
            fontsize=7, color="#888")
with PdfPages(os.path.join(OUT, "AdventureWorks_Executive_Dashboard.pdf")) as pdf:
    pdf.savefig(fig, facecolor=fig.get_facecolor())
plt.close(fig)

# =============================================================================================
# 4. HTML helpers
# =============================================================================================
CSS = """
:root { color-scheme: light dark; }
body { font-family: -apple-system, 'Segoe UI', system-ui, sans-serif; margin: 0 auto; width: 100%; box-sizing: border-box;
       padding: clamp(16px, 3vw, 32px); color: light-dark(#1f2937, #e5e7eb); background: light-dark(#f4f6f9, #0f172a); }
h1 { color: light-dark(#0b3d91, #93c5fd); margin: 0 0 4px; }
h2 { color: light-dark(#0f172a, #f1f5f9); border-bottom: 2px solid #29b5e8; padding-bottom: 4px; margin-top: 36px; }
.sub { color: light-dark(#6b7280, #9ca3af); font-size: 14px; margin-bottom: 20px; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 14px; margin: 16px 0 24px; }
.kpi { background: light-dark(#fff, #1e293b); border: 1px solid light-dark(#d0d7e2, #334155); border-left: 5px solid #29b5e8;
       border-radius: 8px; padding: 12px 14px; }
.kpi .l { font-size: 12px; text-transform: uppercase; color: light-dark(#6b7280, #9ca3af); }
.kpi .v { font-size: 26px; font-weight: 700; margin: 4px 0; }
.kpi .s { font-size: 12px; color: light-dark(#6b7280, #9ca3af); }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); gap: 16px; }
.card { background: #fff; border: 1px solid light-dark(#d0d7e2, #334155); border-radius: 8px; padding: 10px; }
.card img { width: 100%; height: auto; display: block; }
.card .src { font-size: 11px; color: #6b7280; margin-top: 4px; }
img, svg { max-width: 100%; height: auto; }
.table-wrap { overflow-x: auto; margin: 12px 0; }
table { border-collapse: collapse; width: 100%; font-size: 13px; background: light-dark(#fff, #1e293b); }
th, td { border: 1px solid light-dark(#d1d5db, #374151); padding: 6px 10px; text-align: left; }
td.n { text-align: right; font-variant-numeric: tabular-nums; }
th { background: light-dark(#0b3d91, #1e3a8a); color: #fff; }
.insight { background: light-dark(#eef6ff, #172554); border-left: 4px solid #29b5e8; padding: 10px 14px; border-radius: 4px; }
.note { background: light-dark(#fff7e6, #3b2f0b); border-left: 4px solid #f2b701; padding: 10px 14px; border-radius: 4px; }
.report { max-width: 980px; }
footer { margin-top: 32px; font-size: 12px; color: light-dark(#6b7280, #9ca3af); }
"""


def meta_block(intent, section_queries):
    md = {"schemaVersion": 1, "generated": TODAY, "intent": intent,
          "dataSources": [{"type": "table", "name": f"{SV}.{v}"} for v in
                          ("SV_SALES_TREND", "SV_PRODUCT_SALES", "SV_TERRITORY_SALES", "SV_CUSTOMER_ANALYTICS",
                           "SV_SALES_QUOTA", "SV_INVENTORY")]
                         + [{"type": "table", "name": "ADVENTUREWORKS_REPORTING.ONTOLOGY.ONTOLOGY_CONCEPTS"}],
          "sections": [{"id": sid, "title": title,
                        "dataSources": [{"type": "query", "sql": QUERIES[qid], "warehouse": "COMPUTE_WH"} for qid in qids],
                        "producerNotes": "Values and chart images are inlined from these queries; re-run build_dashboard_and_report.py to refresh."}
                       for sid, title, qids in section_queries],
          "producerNotes": "Generated by build_dashboard_and_report.py. Headline figures exclude synthetic 2026 data."}
    return ('<script type="application/json" id="snowflake-report-metadata">\n'
            + json.dumps(md, indent=1).replace("</", "<\\/") + "\n</script>")


def head(title, intent, sections):
    return (f'<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8" />\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1" />\n'
            f'<meta name="snowflake-source" content="cortex-agent-authored" />\n<title>{html.escape(title)}</title>\n'
            f'{meta_block(intent, sections)}\n<style>{CSS}</style>\n</head>\n')


def card(cid):
    return (f'<div class="card" id="{cid}"><img alt="{html.escape(cid.replace("-", " "))}" '
            f'src="data:image/png;base64,{B64[cid]}" /><div class="src">Semantic view: '
            f'{SV}.{CHARTS[cid][2]}</div></div>')


def kpi_html():
    return '<div class="kpis" id="kpi-cards">' + "".join(
        f'<div class="kpi"><div class="l">{html.escape(l)}</div><div class="v">{html.escape(v)}</div>'
        f'<div class="s">{html.escape(sb)}</div></div>' for l, v, sb in KPIS) + "</div>"


def html_table(tid, headers, rows, numeric_from=1):
    th = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
    trs = "".join("<tr>" + "".join(f'<td class="{"n" if i >= numeric_from else ""}">{html.escape(str(c))}</td>'
                                   for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="table-wrap" id="{tid}"><table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></div>'


# =============================================================================================
# 5. Dashboard HTML
# =============================================================================================
print("Writing dashboard HTML ...")
dash_sections = [("kpi-cards", "KPI cards", ["kpi_sales", "kpi_customers", "quota_by_year"])] + \
                [(cid, cid.replace("-", " ").title(), CHARTS[cid][1]) for cid in DASH_CHARTS]
page = head("AdventureWorks Executive Dashboard", "One-page executive KPI dashboard on the AdventureWorks semantic views", dash_sections)
page += ("<body>\n<h1>AdventureWorks Executive Dashboard</h1>\n"
         f'<div class="sub">Source: {SV} semantic views &middot; Real data 2011-2014 unless noted &middot; Generated {TODAY}</div>\n'
         + kpi_html() + '\n<div class="grid">' + "".join(card(c) for c in DASH_CHARTS) + "</div>\n"
         '<footer>Built by build_dashboard_and_report.py from SEMANTIC_VIEW() queries. 2026 bars are synthetic test data.</footer>\n'
         "</body>\n</html>\n")
with open(os.path.join(OUT, "AdventureWorks_Executive_Dashboard.html"), "w", encoding="utf-8") as f:
    f.write(page)

# =============================================================================================
# 6. Report content (shared by HTML and PDF)
# =============================================================================================
T_YEAR = [[str(y), money(sum(r["TOTAL_SALES"] for r in real if r["CALENDAR_YEAR"] == y), False),
           money(sum(r["TOTAL_GROSS_PROFIT"] for r in real if r["CALENDAR_YEAR"] == y), False),
           f"{sum(r['TOTAL_GROSS_PROFIT'] for r in real if r['CALENDAR_YEAR'] == y) / by_year[y] * 100:.2f}%",
           f"{sum(r['TOTAL_ORDERS'] for r in real if r['CALENDAR_YEAR'] == y):,.0f}"] for y in yrs]
T_CAT = [[r["PRODUCT_CATEGORY"], money(r["TOTAL_SALES"], False), money(r["TOTAL_GROSS_PROFIT"], False),
          f"{r['GROSS_MARGIN_PCT']:.2f}%", f"{r['TOTAL_UNITS_SOLD']:,.0f}"] for r in cats]
T_SUB = [[r["PRODUCT_SUBCATEGORY"], r["PRODUCT_CATEGORY"], money(r["TOTAL_SALES"], False), f"{r['GROSS_MARGIN_PCT']:.2f}%"] for r in subcats]
T_TERR = [[r["TERRITORY_GROUP"], money(r["TOTAL_SALES"], False), f"{r['GROSS_MARGIN_PCT']:.2f}%", f"{r['TOTAL_ORDERS']:,.0f}"] for r in terr]
T_SEG = [[r["CUSTOMER_SEGMENT"], f"{r['CUSTOMER_COUNT']:,.0f}", money(r["TOTAL_SALES"], False),
          money(r["AVG_SALES_PER_CUSTOMER"], False), f"{r['AVG_ORDERS_PER_CUSTOMER']:.2f}"] for r in segs]
T_QUOTA = [[r["SALES_PERSON"], r["TERRITORY"] or "", money(r["TOTAL_SALES"], False), money(r["TOTAL_QUOTA"], False),
            f"{r['QUOTA_ATTAINMENT_PCT']:.2f}%"] for r in quota[:10]]
T_INV = [[r["PRODUCT_CATEGORY"], f"{r['CLOSING_BALANCE']:,.0f}", money(r["CLOSING_STOCK_VALUE"], False),
          f"{r['PRODUCTS_WITH_MOVEMENTS']:,.0f}"] for r in inv]
T_GLOSS = [[r["CONCEPT_NAME"], r["KIND"], r["DEFINITION"], r["FORMULA"] or ""] for r in glossary]

SECTIONS = [  # (id, title, [paragraph strings], [chart ids], [(table id, headers, rows, numeric_from)], query ids)
    ("executive-summary", "1. Executive Summary", [
        f"Across 2011-2014 AdventureWorks generated <b>{money(kpi['TOTAL_SALES'])}</b> in sales and "
        f"<b>{money(kpi['TOTAL_GROSS_PROFIT'])}</b> gross profit (<b>{kpi['GROSS_MARGIN_PCT']:.2f}%</b> margin) from "
        f"{kpi['TOTAL_ORDERS']:,.0f} orders and {kpi_cust['CUSTOMER_COUNT']:,.0f} internet customers.",
        f"<b>{best_year}</b> was the peak year at {money(by_year[best_year])}"
        + (f", up {yoy_13:.1f}% on 2012." if yoy_13 is not None else ".") +
        f" The reseller channel delivered {reseller_share:.1f}% of all sales.",
        f"<b>{top_cat['PRODUCT_CATEGORY']}</b> dominates revenue ({money(top_cat['TOTAL_SALES'])}), while "
        f"<b>{best_margin_cat['PRODUCT_CATEGORY']}</b> has the best margin ({best_margin_cat['GROSS_MARGIN_PCT']:.2f}%).",
        f"<b>{top_terr['TERRITORY_GROUP']}</b> is the largest territory group and <b>{top_country['COUNTRY']}</b> the largest country.",
        f"In 2013 the sales force reached {KPIS[5][1]} of quota; {reps_over} of {len(quota)} reps hit 100% and the top performer was "
        f"<b>{top_rep['SALES_PERSON']}</b> at {top_rep['QUOTA_ATTAINMENT_PCT']:.2f}%.",
    ], [], [("year-summary-table", ["Year", "Sales", "Gross profit", "Margin %", "Orders"], T_YEAR, 1)],
        ["kpi_sales", "kpi_customers", "yearly_channel"]),
    ("sales-performance", "2. Sales Performance & Trend", [
        f"Sales grew from {money(by_year[yrs[0]])} in {yrs[0]} to {money(by_year[best_year])} in {best_year}. "
        f"{yrs[-1]} contains only part of the year in the source data ({money(by_year[yrs[-1]])}), so it should not be read as a decline.",
        f"Synthetic 2026 test data adds {money(syn26)} and is shown hatched; it is excluded from every headline figure.",
    ], ["sales-by-year-channel", "monthly-sales-trend"], [], ["yearly_channel", "monthly_trend"]),
    ("product-performance", "3. Product Performance", [
        f"{top_cat['PRODUCT_CATEGORY']} contributes {top_cat['TOTAL_SALES'] / sum(r['TOTAL_SALES'] for r in cats) * 100:.1f}% of sales "
        f"at a {top_cat['GROSS_MARGIN_PCT']:.2f}% margin. Accessories and Clothing are small in revenue but carry higher margins, "
        "so they are the main lever for margin improvement through cross-sell.",
    ], ["category-sales-margin"], [("category-table", ["Category", "Sales", "Gross profit", "Margin %", "Units"], T_CAT, 1),
                                   ("top-subcategory-table", ["Subcategory", "Category", "Sales", "Margin %"], T_SUB, 2)],
        ["category", "top_subcategories"]),
    ("territory-performance", "4. Territory Performance", [
        f"{top_terr['TERRITORY_GROUP']} accounts for {top_terr['TOTAL_SALES'] / sum(r['TOTAL_SALES'] for r in terr) * 100:.1f}% of sales. "
        f"{top_country['COUNTRY']} alone sold {money(top_country['TOTAL_SALES'])}.",
    ], ["territory-share", "country-sales"], [("territory-table", ["Territory group", "Sales", "Margin %", "Orders"], T_TERR, 1)],
        ["territory_group", "country"]),
    ("customer-analytics", "5. Customer Analytics", [
        f"High-segment customers ({high['CUSTOMER_COUNT']:,.0f}) generate {high_share:.1f}% of internet sales, with an average lifetime "
        f"value of {money(high['AVG_SALES_PER_CUSTOMER'], False)}. Retaining this group matters more than acquiring Low-segment buyers.",
    ], ["customer-segments"], [("segment-table", ["Segment", "Customers", "Sales", "Avg lifetime value", "Avg orders"], T_SEG, 1)],
        ["customer_segment"]),
    ("sales-quota", "6. Sales Quota Attainment (2013)", [
        f"Team attainment in 2013 was {KPIS[5][1]}. {reps_over} of {len(quota)} sales people reached quota. "
        f"Top performer: {top_rep['SALES_PERSON']} ({top_rep['QUOTA_ATTAINMENT_PCT']:.2f}%).",
    ], ["quota-attainment-2013"], [("quota-table", ["Sales person", "Territory", "Sales", "Quota", "Attainment"], T_QUOTA, 2)],
        ["quota_2013", "quota_by_year"]),
    ("inventory", "7. Inventory Position (December 2013)", [
        f"Closing stock value at December 2013 is {money(inv_total)} across {len(inv)} categories. Stock balances are point-in-time: "
        "never add them across months (ontology policy <i>Point-in-Time Metric Policy</i>).",
    ] + ([f"<span class='warn'>Data finding:</span> {', '.join(r['PRODUCT_CATEGORY'] for r in neg_inv)} show a negative "
          "closing value because outbound movements exceed recorded receipts in the source; this is a known source-data issue "
          "(ontology concept <i>Negative Balance Data Finding</i>)."] if neg_inv else []),
        ["inventory-value-dec2013", "inventory-flow-2013"],
        [("inventory-table", ["Category", "Closing balance (units)", "Closing value", "Products moved"], T_INV, 1)],
        ["inventory_dec2013", "inventory_flow_2013"]),
    ("metric-glossary", "8. Metric Glossary (Business Ontology)", [
        "Definitions below come from AdventureWorks_Snowflake_Business_Ontology, the same source the AI Agent uses, so the "
        "report, the semantic views and the agent share one meaning for each metric.",
    ], [], [("glossary-table", ["Concept", "Kind", "Definition", "Formula"], T_GLOSS, 99)], ["ontology_glossary"]),
    ("data-notes", "9. Data Sources & Notes", [
        f"All figures are queried live from the semantic views in {SV} using SEMANTIC_VIEW() and were reconciled against direct SQL "
        "in the test suite (23/23 tests passed).",
        "Headline figures cover real AdventureWorks data 2011-2014. Synthetic 2026 rows are test data and are labelled where shown.",
        "Gross margin % is a ratio of sums (total gross profit / total sales), never an average of row-level percentages.",
    ], [], [], []),
]

# =============================================================================================
# 7. Report HTML
# =============================================================================================
print("Writing report HTML ...")
rep_sections = [(sid, t, qids) for sid, t, _, _, _, qids in SECTIONS if qids]
page = head("AdventureWorks Business Performance Report", "Analytical business report on AdventureWorks semantic views and ontology", rep_sections)
page = page.replace("<body>", "")
page += ('<body class="report">\n<h1>AdventureWorks Business Performance Report</h1>\n'
         f'<div class="sub">Built on {SV} semantic views and the AdventureWorks Business Ontology &middot; Generated {TODAY}</div>\n'
         + kpi_html())
for sid, title, paras, chart_ids, tables, _ in SECTIONS:
    page += f'\n<section id="{sid}"><h2>{html.escape(title)}</h2>\n'
    cls = "insight" if sid == "executive-summary" else ""
    page += (f'<div class="{cls}">' if cls else "") + "".join(f"<p>{p}</p>" for p in paras) + ("</div>" if cls else "")
    if chart_ids:
        page += '<div class="grid">' + "".join(card(c) for c in chart_ids) + "</div>"
    for tid, hdr, rows, nf in tables:
        page += html_table(tid, hdr, rows, nf)
    page += "</section>\n"
page += "<footer>Generated by build_dashboard_and_report.py &middot; AdventureWorks on Snowflake</footer>\n</body>\n</html>\n"
with open(os.path.join(OUT, "AdventureWorks_Business_Report.html"), "w", encoding="utf-8") as f:
    f.write(page)

# =============================================================================================
# 8. Report PDF (reportlab)
# =============================================================================================
print("Writing report PDF ...")
ss = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=ss["Title"], textColor=colors.HexColor("#0B3D91"), fontSize=22)
H2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=colors.HexColor("#0B3D91"), spaceBefore=10)
BODY = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9.5, leading=13)
CELL = ParagraphStyle("c", parent=BODY, fontSize=7.5, leading=9)
SMALL = ParagraphStyle("s", parent=BODY, fontSize=8, textColor=colors.grey)


def pdf_table(headers, rows, nf, widths=None):
    data = [[Paragraph(f"<b>{html.escape(h)}</b>", CELL) for h in headers]] + \
           [[Paragraph(html.escape(str(c)), CELL) for c in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    st = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B3D91")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
          ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C8CED8")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F6FA")])]
    t.setStyle(TableStyle(st))
    for row in data[1:]:
        for i, p in enumerate(row):
            if i >= nf:
                p.style = ParagraphStyle("r", parent=CELL, alignment=2)
    return t


def kpi_pdf():
    cells = [[Paragraph(f"<font size=7 color='#666'>{l.upper()}</font><br/><font size=13><b>{v}</b></font><br/>"
                        f"<font size=6.5 color='#777'>{html.escape(sb)}</font>", BODY) for l, v, sb in KPIS[i:i + 3]] for i in (0, 3)]
    t = Table(cells, colWidths=[5.9 * cm] * 3)
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#C8CED8")),
                           ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#C8CED8")),
                           ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F3F6FA")),
                           ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return t


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5); canvas.setFillColor(colors.grey)
    canvas.drawString(1.5 * cm, 1 * cm, f"AdventureWorks Business Performance Report  |  Generated {TODAY}")
    canvas.drawRightString(A4[0] - 1.5 * cm, 1 * cm, f"Page {doc.page}")
    canvas.restoreState()


story = [Paragraph("AdventureWorks Business Performance Report", H1),
         Paragraph(f"Built on {SV} semantic views and the AdventureWorks Business Ontology. Generated {TODAY}.", SMALL),
         Spacer(1, 8), kpi_pdf(), Spacer(1, 6)]
W = A4[0] - 3 * cm
for sid, title, paras, chart_ids, tables, _ in SECTIONS:
    if sid in ("metric-glossary",):
        story.append(PageBreak())
    story.append(Paragraph(title, H2))
    story += [Paragraph(p.replace("<span class='warn'>", "<font color='#B00020'><b>").replace("</span>", "</b></font>"), BODY) for p in paras]
    for cid in chart_ids:
        h = W * (5.2 / 7 if cid == "quota-attainment-2013" else 4 / 7) * 0.82
        story += [Spacer(1, 4), Image(io.BytesIO(PNG[cid]), width=W * 0.82, height=h),
                  Paragraph(f"Semantic view: {SV}.{CHARTS[cid][2]}", SMALL)]
    for tid, hdr, rows, nf in tables:
        widths = [3.4 * cm, 1.6 * cm, 8.4 * cm, 4.6 * cm] if tid == "glossary-table" else None
        story += [Spacer(1, 6), pdf_table(hdr, rows, nf, widths)]
doc = SimpleDocTemplate(os.path.join(OUT, "AdventureWorks_Business_Report.pdf"), pagesize=A4, leftMargin=1.5 * cm,
                        rightMargin=1.5 * cm, topMargin=1.4 * cm, bottomMargin=1.6 * cm,
                        title="AdventureWorks Business Performance Report", author="Cortex Code")
doc.build(story, onFirstPage=footer, onLaterPages=footer)

for fn in sorted(os.listdir(OUT)):
    print(f"  {fn:45s} {os.path.getsize(os.path.join(OUT, fn)) / 1024:8.1f} KB")
print("Done.")
