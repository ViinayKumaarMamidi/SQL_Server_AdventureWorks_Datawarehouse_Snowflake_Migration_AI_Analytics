"""Visual end-to-end test of the AdventureWorks Semantic Views, Business Ontology and AI Agent.

For each layer the script runs sample metrics, checks them against direct SQL on the reporting tables,
and saves PNG charts in the current folder (prefix TEST_):

  Semantic views  (6 charts)  - one sample metric per view, queried with SEMANTIC_VIEW(...),
                                 each verified against the same calculation on the base table
  Ontology        (2 charts)  - metric lineage graph (derives edges) and search hit ranks
  Agent           (1 chart)   - agent answers vs SQL for sample questions (number extracted from the answer)
  Summary         (1 chart)   - pass/fail scorecard for all layers

Usage:  venv\\Scripts\\python.exe test_visual_semantic_ontology_agent.py
"""
import json
import os
import re
import subprocess

import matplotlib
matplotlib.use("Agg")  # write files, no window
import matplotlib.pyplot as plt
import networkx as nx
from snowflake.snowpark import Session

OUT = os.path.dirname(os.path.abspath(__file__))
SV = "ADVENTUREWORKS_REPORTING.SEMANTIC"
DBO = "ADVENTUREWORKS_REPORTING.DBO"
ONT = "ADVENTUREWORKS_REPORTING.ONTOLOGY"
AGENT = "ADVENTUREWORKS_REPORTING.AGENTS.SNOWFLAKE_ADVENTUREWORKS_AI_AGENT"
results = []  # (layer, test, passed)

s = Session.builder.config("connection_name", os.getenv("SNOWFLAKE_CONNECTION_NAME", "default")).create()
s.use_role("ACCOUNTADMIN")
s.use_warehouse("COMPUTE_WH")


def rows(sql):
    return [tuple(r) for r in s.sql(sql).collect()]


def same(a, b):
    """Two result sets are equal after rounding numbers to 2 decimals (order-independent)."""
    norm = lambda rs: sorted(tuple(round(float(v), 2) if isinstance(v, (int, float)) or hasattr(v, "as_integer_ratio") else v
                                   for v in r) for r in rs)
    return norm(a) == norm(b)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, name), dpi=130)
    plt.close(fig)
    print(f"  saved {name}")


def verified_title(title, ok):
    return f"{title}\n[{'PASS' if ok else 'FAIL'}: semantic view = direct SQL]"


# =============================================================================================
# 1. Semantic views - one sample metric each
# =============================================================================================
print("[1] Semantic views")

# 1.1 Sales trend: yearly sales by channel (stacked bars, 2026 hatched as synthetic)
sv = rows(f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_SALES_TREND
             DIMENSIONS monthly.calendar_year, monthly.channel METRICS monthly.total_sales)""")
ref = rows(f"SELECT CALENDARYEAR, CHANNEL, SUM(SALES_AMOUNT) FROM {DBO}.AGG_SALES_MONTHLY_BY_CHANNEL GROUP BY 1, 2")
ok = same(sv, ref); results.append(("Semantic view", "SV_SALES_TREND yearly sales by channel", ok))
years = sorted({r[0] for r in sv})
fig, ax = plt.subplots(figsize=(9, 5))
bottom = [0] * len(years)
for ch, color in (("Internet", "#2E86C1"), ("Reseller", "#F39C12")):
    vals = [next((float(r[2]) for r in sv if r[0] == y and r[1] == ch), 0) / 1e6 for y in years]
    bars = ax.bar([str(y) for y in years], vals, bottom=bottom, label=ch, color=color)
    for b, y in zip(bars, years):
        if y == 2026:
            b.set_hatch("//")
    bottom = [a + b for a, b in zip(bottom, vals)]
for i, t in enumerate(bottom):
    ax.text(i, t + 0.5, f"${t:,.1f}M", ha="center", fontsize=9)
ax.set_ylabel("Sales amount (USD millions)")
ax.set_title(verified_title("SV_SALES_TREND - total_sales by calendar_year and channel (2026 hatched = synthetic)", ok))
ax.legend()
save(fig, "TEST_SV1_sales_trend_by_year_channel.png")

# 1.2 Product sales: 2013 sales and gross margin % by category
sv = rows(f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_PRODUCT_SALES
             DIMENSIONS product_sales.product_category
             METRICS product_sales.total_sales, product_sales.gross_margin_pct
             WHERE product_sales.calendar_year = 2013)""")
ref = rows(f"""SELECT PRODUCT_CATEGORY, SUM(SALES_AMOUNT), ROUND(DIV0(SUM(GROSS_PROFIT), SUM(SALES_AMOUNT)) * 100, 2)
              FROM {DBO}.AGG_SALES_BY_PRODUCT_CATEGORY_YEAR WHERE CALENDARYEAR = 2013 GROUP BY 1""")
ok = same(sv, ref); results.append(("Semantic view", "SV_PRODUCT_SALES 2013 sales + margin by category", ok))
sv.sort(key=lambda r: -float(r[1]))
fig, ax = plt.subplots(figsize=(9, 5))
cats = [r[0] for r in sv]
ax.bar(cats, [float(r[1]) / 1e6 for r in sv], color="#27AE60")
ax.set_ylabel("Sales amount (USD millions)")
ax2 = ax.twinx()
ax2.plot(cats, [float(r[2]) for r in sv], "o-", color="#C0392B", label="Gross margin %")
for c, r in zip(cats, sv):
    ax2.annotate(f"{float(r[2]):.2f}%", (c, float(r[2])), textcoords="offset points", xytext=(0, 8), ha="center", color="#C0392B")
ax2.set_ylabel("Gross margin %", color="#C0392B")
ax.set_title(verified_title("SV_PRODUCT_SALES - 2013 total_sales (bars) and gross_margin_pct (line) by category", ok))
save(fig, "TEST_SV2_product_category_sales_margin_2013.png")

# 1.3 Territory sales: sales by territory group per year (real years only)
sv = rows(f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_TERRITORY_SALES
             DIMENSIONS territory_sales.calendar_year, territory_sales.territory_group
             METRICS territory_sales.total_sales WHERE territory_sales.calendar_year < 2026)""")
ref = rows(f"""SELECT CALENDARYEAR, SALESTERRITORYGROUP, SUM(SALES_AMOUNT) FROM {DBO}.AGG_SALES_BY_TERRITORY_QUARTER
              WHERE CALENDARYEAR < 2026 GROUP BY 1, 2""")
ok = same(sv, ref); results.append(("Semantic view", "SV_TERRITORY_SALES sales by group and year", ok))
fig, ax = plt.subplots(figsize=(9, 5))
for grp in sorted({r[1] for r in sv}):
    pts = sorted((r[0], float(r[2]) / 1e6) for r in sv if r[1] == grp)
    ax.plot([str(p[0]) for p in pts], [p[1] for p in pts], "o-", label=grp, linewidth=2)
ax.set_ylabel("Sales amount (USD millions)")
ax.set_title(verified_title("SV_TERRITORY_SALES - total_sales by territory_group, 2011-2014 (real data)", ok))
ax.legend()
save(fig, "TEST_SV3_territory_group_sales_trend.png")

# 1.4 Customer analytics: customers and average lifetime value by segment
sv = rows(f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_CUSTOMER_ANALYTICS
             DIMENSIONS customers.customer_segment
             METRICS customers.customer_count, customers.avg_sales_per_customer)""")
ref = rows(f"""SELECT CUSTOMER_SEGMENT, COUNT(CUSTOMERKEY), ROUND(AVG(SALES_AMOUNT), 2)
              FROM {DBO}.AGG_CUSTOMER_SALES_SUMMARY GROUP BY 1""")
ok = same(sv, ref); results.append(("Semantic view", "SV_CUSTOMER_ANALYTICS customers by segment", ok))
order = {"High": 0, "Medium": 1, "Low": 2}
sv.sort(key=lambda r: order.get(r[0], 9))
fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 5))
colors = ["#8E44AD", "#3498DB", "#95A5A6"]
a1.pie([r[1] for r in sv], labels=[f"{r[0]}\n{r[1]:,}" for r in sv], colors=colors, autopct="%1.1f%%", startangle=90)
a1.set_title("customer_count by customer_segment")
bars = a2.bar([r[0] for r in sv], [float(r[2]) for r in sv], color=colors)
for b in bars:
    a2.text(b.get_x() + b.get_width() / 2, b.get_height(), f"${b.get_height():,.0f}", ha="center", va="bottom")
a2.set_title("avg_sales_per_customer (lifetime, USD)")
fig.suptitle(verified_title("SV_CUSTOMER_ANALYTICS - segments", ok))
save(fig, "TEST_SV4_customer_segments.png")

# 1.5 Sales quota: 2013 attainment per sales person (100% line)
sv = rows(f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_SALES_QUOTA
             DIMENSIONS quota.sales_person METRICS quota.quota_attainment_pct WHERE quota.calendar_year = 2013)""")
ref = rows(f"""SELECT SALES_PERSON, ROUND(DIV0(SUM(SALES_AMOUNT), SUM(QUOTA_AMOUNT)) * 100, 2)
              FROM {DBO}.AGG_SALES_QUOTA_ATTAINMENT WHERE CALENDARYEAR = 2013 GROUP BY 1""")
ok = same(sv, ref); results.append(("Semantic view", "SV_SALES_QUOTA 2013 attainment per sales person", ok))
sv = sorted([r for r in sv if r[1] is not None and float(r[1]) > 0], key=lambda r: float(r[1]))
fig, ax = plt.subplots(figsize=(9, 6))
ax.barh([r[0] for r in sv], [float(r[1]) for r in sv], color=["#E74C3C" if float(r[1]) < 80 else "#F1C40F" if float(r[1]) < 100 else "#27AE60" for r in sv])
ax.axvline(100, color="black", linestyle="--", label="100% of quota")
for i, r in enumerate(sv):
    ax.text(float(r[1]) + 0.5, i, f"{float(r[1]):.2f}%", va="center", fontsize=8)
ax.set_xlabel("Quota attainment % (sum of sales / sum of quota)")
ax.set_title(verified_title("SV_SALES_QUOTA - quota_attainment_pct per sales_person, 2013", ok))
ax.legend()
save(fig, "TEST_SV5_quota_attainment_2013.png")

# 1.6 Inventory: Dec 2013 closing stock value by category (negative = known data finding)
sv = rows(f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_INVENTORY
             DIMENSIONS inventory.product_category METRICS inventory.closing_stock_value
             WHERE inventory.calendar_year = 2013 AND inventory.month_number = 12)""")
ref = rows(f"""SELECT PRODUCT_CATEGORY, SUM(CLOSING_STOCK_VALUE) FROM {DBO}.AGG_INVENTORY_MONTHLY
              WHERE CALENDARYEAR = 2013 AND MONTHNUMBEROFYEAR = 12 GROUP BY 1""")
ok = same(sv, ref); results.append(("Semantic view", "SV_INVENTORY Dec 2013 closing stock value", ok))
sv.sort(key=lambda r: -float(r[1]))
fig, ax = plt.subplots(figsize=(9, 5))
vals = [float(r[1]) / 1e6 for r in sv]
ax.bar([r[0] for r in sv], vals, color=["#16A085" if v >= 0 else "#E74C3C" for v in vals])
ax.axhline(0, color="black", linewidth=0.8)
for i, v in enumerate(vals):
    ax.text(i, v + (0.2 if v >= 0 else -0.6), f"${v:,.2f}M", ha="center", fontsize=9)
ax.set_ylabel("Closing stock value (USD millions)")
ax.set_title(verified_title("SV_INVENTORY - closing_stock_value by category, December 2013\n(red = negative, known data finding)", ok))
save(fig, "TEST_SV6_inventory_closing_value_dec2013.png")

# =============================================================================================
# 2. Ontology - lineage graph and search ranks
# =============================================================================================
print("[2] Ontology")
edges = rows(f"""SELECT s.CONCEPT_NAME, t.CONCEPT_NAME FROM {ONT}.ONTOLOGY_RELATIONSHIPS r
                JOIN {ONT}.ONTOLOGY_CONCEPTS s ON s.CONCEPT_ID = r.SOURCE_CONCEPT_ID
                JOIN {ONT}.ONTOLOGY_CONCEPTS t ON t.CONCEPT_ID = r.TARGET_CONCEPT_ID
                WHERE r.RELATIONSHIP_TYPE = 'derives'""")
bindings = dict(rows(f"""SELECT c.CONCEPT_NAME, COUNT(*) FROM {ONT}.ONTOLOGY_REPRESENTATIONS p
                        JOIN {ONT}.ONTOLOGY_CONCEPTS c ON c.CONCEPT_ID = p.CONCEPT_ID GROUP BY 1"""))
ok = len(edges) > 0 and all(e[0] in bindings or True for e in edges)
results.append(("Ontology", f"metric lineage graph ({len(edges)} derives edges)", len(edges) >= 10))
g = nx.DiGraph()
g.add_edges_from(edges)
# left-to-right layers: inputs on the left, derived metrics on the right
for layer, nodes in enumerate(nx.topological_generations(g)):
    for n in nodes:
        g.nodes[n]["layer"] = layer
pos = nx.multipartite_layout(g, subset_key="layer", align="vertical", scale=2)
fig, ax = plt.subplots(figsize=(15, 8))
sizes = {n: 1800 + 500 * bindings.get(n, 0) for n in g.nodes}
nx.draw_networkx_nodes(g, pos, ax=ax, node_size=[sizes[n] for n in g.nodes],
                       node_color=["#AED6F1" if bindings.get(n) else "#F5B7B1" for n in g.nodes], edgecolors="#2471A3")
nx.draw_networkx_edges(g, pos, ax=ax, arrows=True, arrowstyle="-|>", arrowsize=22, edge_color="#444", width=1.4,
                       node_size=[sizes[n] for n in g.nodes], min_target_margin=12, connectionstyle="arc3,rad=0.05")
nx.draw_networkx_labels(g, pos, ax=ax, font_size=9, font_weight="bold")
ax.set_title("AdventureWorks_Snowflake_Business_Ontology - metric lineage ('derives' relationships, input -> derived)\n"
             "node size = number of semantic view bindings; blue = bound to a semantic view")
ax.axis("off")
ax.margins(0.08)
save(fig, "TEST_ONT1_metric_lineage_graph.png")

search_tests = [
    ("what does gross margin mean", "Gross Margin %"),
    ("how is quota attainment calculated", "Quota Attainment %"),
    ("is the 2026 data real", "Synthetic 2026 Data Policy"),
    ("can I add stock on hand across months", "Point-in-Time Metric Policy"),
    ("what is customer lifetime value", "Customer Lifetime Value"),
    ("what is a reseller", "Reseller"),
    ("how are customer segments defined", "Customer Segment"),
    ("why is stock balance negative", "Negative Balance Data Finding"),
    ("what is AOV", "Average Order Value"),
    ("what does COGS mean", "Product Cost"),
]
ranks = []
for q, expected in search_tests:
    payload = json.dumps({"query": q, "columns": ["CONCEPT_NAME"], "limit": 5})
    res = json.loads(s.sql(f"SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('{ONT}.ADVENTUREWORKS_SNOWFLAKE_BUSINESS_ONTOLOGY', $${payload}$$)").collect()[0][0])
    names = [r["CONCEPT_NAME"] for r in res["results"]]
    rank = names.index(expected) + 1 if expected in names else 0
    ranks.append((q, expected, rank))
    results.append(("Ontology", f"search '{q}' -> {expected}", 1 <= rank <= 3))
fig, ax = plt.subplots(figsize=(11, 6))
labels = [f"{q}\n-> {e}" for q, e, _ in ranks]
vals = [6 - r if r else 0 for _, _, r in ranks]
bars = ax.barh(labels, vals, color=["#27AE60" if r == 1 else "#F1C40F" if r in (2, 3) else "#E74C3C" for _, _, r in ranks])
for b, (_, _, r) in zip(bars, ranks):
    ax.text(b.get_width() + 0.05, b.get_y() + b.get_height() / 2, f"rank {r}" if r else "not found", va="center")
ax.set_xticks([])
ax.invert_yaxis()
ax.set_title("Ontology search (Cortex Search) - rank of the expected concept\n(green = rank 1, yellow = rank 2-3, red = missing)")
save(fig, "TEST_ONT2_search_ranking.png")

# =============================================================================================
# 3. Agent - answers vs SQL
# =============================================================================================
print("[3] Agent (this takes a few minutes)")
agent_tests = [
    ("What were total reseller sales in 2013? Answer with the amount.",
     f"SELECT SUM(SALES_AMOUNT) FROM {DBO}.AGG_SALES_MONTHLY_BY_CHANNEL WHERE CALENDARYEAR = 2013 AND CHANNEL = 'Reseller'"),
    ("What was the gross margin % for the Bikes category in 2013?",
     f"SELECT ROUND(DIV0(SUM(GROSS_PROFIT), SUM(SALES_AMOUNT)) * 100, 2) FROM {DBO}.AGG_SALES_BY_PRODUCT_CATEGORY_YEAR WHERE CALENDARYEAR = 2013 AND PRODUCT_CATEGORY = 'Bikes'"),
    ("What were total Europe sales in 2013?",
     f"SELECT SUM(SALES_AMOUNT) FROM {DBO}.AGG_SALES_BY_TERRITORY_QUARTER WHERE CALENDARYEAR = 2013 AND SALESTERRITORYGROUP = 'Europe'"),
    ("How many customers are in the High segment?",
     f"SELECT COUNT(*) FROM {DBO}.AGG_CUSTOMER_SALES_SUMMARY WHERE CUSTOMER_SEGMENT = 'High'"),
    ("What was the highest sales person quota attainment % in 2013?",
     f"SELECT MAX(p) FROM (SELECT ROUND(DIV0(SUM(SALES_AMOUNT), SUM(QUOTA_AMOUNT)) * 100, 2) p FROM {DBO}.AGG_SALES_QUOTA_ATTAINMENT WHERE CALENDARYEAR = 2013 GROUP BY SALES_PERSON)"),
    ("What was the total closing stock value in December 2013?",
     f"SELECT SUM(CLOSING_STOCK_VALUE) FROM {DBO}.AGG_INVENTORY_MONTHLY WHERE CALENDARYEAR = 2013 AND MONTHNUMBEROFYEAR = 12"),
]
agent_rows = []
for question, ref_sql in agent_tests:
    expected = float(rows(ref_sql)[0][0])
    out = subprocess.run(["cortex", "agents", "run", AGENT, question], capture_output=True, text=True, shell=True, timeout=600).stdout
    numbers = [float(n.replace(",", "")) for n in re.findall(r"-?\d[\d,]*\.?\d*", out) if re.search(r"\d", n)]
    # pass if any number in the answer matches the expected value (1% tolerance for rounded wording like "$32.9M")
    tol = max(abs(expected) * 0.01, 0.01)
    found = next((n for n in numbers if abs(n - expected) <= tol or abs(n * 1e6 - expected) <= tol), None)
    agent_rows.append((question, expected, found))
    results.append(("Agent", question, found is not None))
    print(f"  {'PASS' if found is not None else 'FAIL'}  {question} expected={expected:,.2f} found={found}")
fig, ax = plt.subplots(figsize=(13, 2.8))
ax.axis("off")
table = ax.table(cellLoc="left", colLoc="left", colWidths=[0.55, 0.17, 0.17, 0.08],
                 colLabels=["Question to Snowflake AdventureWorks AI Agent", "Expected (SQL)", "Agent answer", "Result"],
                 cellText=[[q, f"{e:,.2f}", f"{f:,.2f}" if f is not None else "not found", "PASS" if f is not None else "FAIL"]
                           for q, e, f in agent_rows])
table.auto_set_font_size(False)
table.set_fontsize(9)
table.scale(1, 1.5)
for i, (_, _, f) in enumerate(agent_rows, start=1):
    table[(i, 3)].set_facecolor("#ABEBC6" if f is not None else "#F5B7B1")
ax.set_title("Snowflake AdventureWorks AI Agent - sample metric answers vs direct SQL", fontweight="bold")
save(fig, "TEST_AGENT1_answers_vs_sql.png")

# =============================================================================================
# 4. Summary scorecard
# =============================================================================================
print("[4] Summary")
layers = ["Semantic view", "Ontology", "Agent"]
passed = [sum(1 for l, _, p in results if l == layer and p) for layer in layers]
failed = [sum(1 for l, _, p in results if l == layer and not p) for layer in layers]
fig, ax = plt.subplots(figsize=(8, 4.5))
ax.bar(layers, passed, color="#27AE60", label="passed")
ax.bar(layers, failed, bottom=passed, color="#E74C3C", label="failed")
for i, (p, f) in enumerate(zip(passed, failed)):
    ax.text(i, p + f + 0.2, f"{p}/{p + f}", ha="center", fontweight="bold")
ax.set_ylim(0, max(p + f for p, f in zip(passed, failed)) + 2)
ax.set_ylabel("Tests")
ax.set_title(f"AdventureWorks visual test scorecard - {sum(passed)}/{sum(passed) + sum(failed)} passed")
ax.legend()
save(fig, "TEST_SUMMARY_scorecard.png")

for layer, test, p in results:
    print(f"  {'PASS' if p else 'FAIL'}  [{layer}] {test}")
print(f"\nDone: {sum(passed)} passed, {sum(failed)} failed")
s.close()
