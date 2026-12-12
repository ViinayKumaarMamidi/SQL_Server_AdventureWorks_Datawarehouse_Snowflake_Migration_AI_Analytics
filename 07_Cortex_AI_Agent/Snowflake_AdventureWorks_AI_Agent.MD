# Snowflake AdventureWorks AI Agent

This document describes the **Snowflake AdventureWorks AI Agent**, a Snowflake Cortex Agent that answers business questions about AdventureWorks. It uses the six reporting semantic views and the **AdventureWorks_Snowflake_Business_Ontology** as its sources. The document covers the agent's configuration, tools, instructions, how to use it, the tests performed and how to maintain it.

---

## 1. Summary

| Item | Value |
| --- | --- |
| Display name | **Snowflake AdventureWorks AI Agent** |
| Snowflake object | `ADVENTUREWORKS_REPORTING.AGENTS.SNOWFLAKE_ADVENTUREWORKS_AI_AGENT` |
| Type | Snowflake Cortex Agent (orchestration model: `auto`) |
| Sources (7 tools) | 6 Cortex Analyst (text-to-SQL) tools, one per semantic view, plus 1 Cortex Search tool over the business ontology |
| Warehouse | `COMPUTE_WH` |
| Role used to create | `ACCOUNTADMIN` |
| Spec file | `snowflake_adventureworks_ai_agent.agent.yaml` (copy in `cortex_project/`) |
| Deployed with | `cortex agent-studio agent-deploy` |
| Tests | 7 business questions: **7 / 7 correct**, all verified against direct SQL; all 7 tools called (Business_Ontology on the definition question) |
| Budget per question | 300 seconds, 400,000 tokens |

### Architecture
```
                     User question (natural language)
                                   │
                 Snowflake AdventureWorks AI Agent (Cortex Agent, orchestration = auto)
                                   │
   ┌──────────────┬──────────────┬─┴────────────┬──────────────┬──────────────┬──────────────┐
   │              │              │              │              │              │              │
Business_      Sales_Trend   Product_Sales  Territory_Sales Customer_     Sales_Quota    Inventory
Ontology       (Cortex       (Cortex        (Cortex         Analytics     (Cortex        (Cortex
(Cortex        Analyst)      Analyst)       Analyst)        (Cortex       Analyst)       Analyst)
Search)                                                     Analyst)
   │              │              │              │              │              │              │
ADVENTUREWORKS_  SV_SALES_     SV_PRODUCT_    SV_TERRITORY_   SV_CUSTOMER_  SV_SALES_      SV_INVENTORY
SNOWFLAKE_       TREND         SALES          SALES           ANALYTICS     QUOTA
BUSINESS_                 \_____________ ADVENTUREWORKS_REPORTING.SEMANTIC ______________/
ONTOLOGY                                         │
(ADVENTUREWORKS_REPORTING.ONTOLOGY)   ADVENTUREWORKS_REPORTING.DBO (6 aggregated tables)
                                                 │
                                       ADVENTUREWORKS_DW.DBO (star schema)
```

---

## 2. Tools (sources)

| Tool name | Type | Source object | What it answers |
| --- | --- | --- | --- |
| `Business_Ontology` | `cortex_search` | `ADVENTUREWORKS_REPORTING.ONTOLOGY.ADVENTUREWORKS_SNOWFLAKE_BUSINESS_ONTOLOGY` (id column `CONCEPT_ID`, title column `CONCEPT_NAME`, max 5 results) | What a term means, how a metric is calculated, synonyms, business rules and policies, related concepts, and which semantic view implements a concept |
| `Sales_Trend` | `cortex_analyst_text_to_sql` | `ADVENTUREWORKS_REPORTING.SEMANTIC.SV_SALES_TREND` | Monthly or yearly sales, cost, profit, margin, orders, units, discount, tax, freight and AOV by channel |
| `Product_Sales` | `cortex_analyst_text_to_sql` | `ADVENTUREWORKS_REPORTING.SEMANTIC.SV_PRODUCT_SALES` | Sales, units, profit and margin by product category / subcategory, year and channel |
| `Territory_Sales` | `cortex_analyst_text_to_sql` | `ADVENTUREWORKS_REPORTING.SEMANTIC.SV_TERRITORY_SALES` | Sales, orders, profit, margin and AOV by territory group, country and region per quarter |
| `Customer_Analytics` | `cortex_analyst_text_to_sql` | `ADVENTUREWORKS_REPORTING.SEMANTIC.SV_CUSTOMER_ANALYTICS` | Internet customers: counts, lifetime value, segments, demographics, geography and cohorts |
| `Sales_Quota` | `cortex_analyst_text_to_sql` | `ADVENTUREWORKS_REPORTING.SEMANTIC.SV_SALES_QUOTA` | Sales person quota, actual sales, variance and attainment % per quarter |
| `Inventory` | `cortex_analyst_text_to_sql` | `ADVENTUREWORKS_REPORTING.SEMANTIC.SV_INVENTORY` | Monthly units in/out, net change, closing balance and stock value by product and category |

Every Cortex Analyst tool runs on warehouse `COMPUTE_WH`. Definitions of the semantic views are in `ADVENTUREWORKS_REPORTING_Semantic_View_Overview.MD`; the ontology is described in `AdventureWorks_Snowflake_Business_Ontology.MD`.

---

## 3. Instructions

### 3.1 Response instructions
- Lead with the direct answer, then a short table when there are several values. Use clear column headers.
- Money: US dollars with thousands separators and 2 decimals. Percentages: 2 decimals with a % sign.
- Name the business definition used (from the ontology) when a metric could be ambiguous.
- 2011–2014 is real AdventureWorks data. **2026 is synthetic test data**: say so whenever 2026 appears, and never present it as real performance.
- If a question cannot be answered from the data, say so and suggest the closest question that can be.

### 3.2 Orchestration (routing) instructions
- **Business_Ontology first** for "what does X mean", "how is X calculated", business rules, or ambiguous wording. Then use the data tool named in the concept's semantic view binding.
- Route data questions to the tool whose description matches: time trends and channels → Sales_Trend; products → Product_Sales; regions → Territory_Sales; customers → Customer_Analytics; quota → Sales_Quota; stock → Inventory.
- Rules taken from the ontology policies:
  - **Ratio-from-Totals:** margin %, attainment % and AOV always come from the ratio metric, never from averaging percentages.
  - **Point-in-Time:** closing balance and stock value must be restricted to one year and month and never added across months. Negative balances are a known data finding.
  - **Customers** means internet customers. Resellers are analysed through the sales tools with channel = Reseller.
  - **Multi-area questions:** call each relevant tool and combine the results, without mixing lifetime customer values with yearly sales.

### 3.3 Sample questions (shown to users)
1. What were total internet and reseller sales in 2013?
2. Which product subcategories had the highest gross margin in 2013?
3. How did sales by territory group change from 2012 to 2013?
4. How many High value customers do we have in each country?
5. Which sales person had the best quota attainment in 2013?
6. What was the closing stock value by product category in December 2013?
7. How is gross margin % defined and what was it for bikes in 2013?

---

## 4. Full agent specification (`snowflake_adventureworks_ai_agent.agent.yaml`)

```yaml
models:
  orchestration: auto

orchestration:
  budget:
    seconds: 300
    tokens: 400000

instructions:
  response: |
    You are the Snowflake AdventureWorks AI Agent, an analytics assistant for AdventureWorks (a bicycle manufacturer selling online and through resellers).
    - Lead with the direct answer, then a short table when there are several values. Use clear column headers.
    - Money: US dollars with thousands separators and 2 decimals. Percentages: 2 decimals with a % sign.
    - Name the business definition you used (from the business ontology) when a metric could be ambiguous, e.g. "Sales Amount = revenue after discount, excluding tax and freight".
    - Data for 2011-2014 is real AdventureWorks data. Data for 2026 is SYNTHETIC test data: whenever 2026 appears in an answer, say so explicitly and do not present it as real performance.
    - If a question cannot be answered from the available data, say so and suggest the closest question that can be answered.
  orchestration: |
    Tools and routing:
    - Business_Ontology: definitions, formulas, synonyms, relationships between business concepts and business rules/policies. Use it FIRST when the question asks what something means, how a metric is calculated, which rules apply, or when the user's wording is ambiguous; then use the data tool the ontology's "Implemented in semantic views" binding points to.
    - Sales_Trend: monthly/yearly sales, orders, units, profit, margin, discount, tax, freight and average order value by channel (Internet vs Reseller). Default tool for time trends and channel comparisons.
    - Product_Sales: sales, units, profit and margin by product category and subcategory per year and channel.
    - Territory_Sales: sales, orders, profit, margin and average order value by territory group, country and region per quarter.
    - Customer_Analytics: internet customers - counts, lifetime value, segments (High/Medium/Low), demographics (gender, income band, education, occupation), geography and acquisition cohort. Values are lifetime totals, not per year.
    - Sales_Quota: sales person quotas, actual reseller sales, variance and quota attainment % per quarter.
    - Inventory: monthly units in/out, net change, closing stock balance and stock value by product and category.
    Rules (from the ontology policies):
    - Percentages and averages (margin %, attainment %, average order value) must use the tool's ratio metric computed from totals; never average row-level percentages.
    - Closing stock balance and stock value are point-in-time: always restrict to one year and month; never add them across months. Balances can be negative (known data finding: derived from transactions without opening stock).
    - "Customers" means internet customers; resellers are stores and are analysed with Sales_Trend, Product_Sales or Territory_Sales (channel = Reseller).
    - For questions spanning several areas, call each relevant data tool and combine the answers; do not mix lifetime customer values with yearly sales figures.
  sample_questions:
    - question: "What were total internet and reseller sales in 2013?"
    - question: "Which product subcategories had the highest gross margin in 2013?"
    - question: "How did sales by territory group change from 2012 to 2013?"
    - question: "How many High value customers do we have in each country?"
    - question: "Which sales person had the best quota attainment in 2013?"
    - question: "What was the closing stock value by product category in December 2013?"
    - question: "How is gross margin % defined and what was it for bikes in 2013?"

tools:
  - tool_spec:
      type: cortex_analyst_text_to_sql
      name: Sales_Trend
      description: "AdventureWorks monthly sales trend by channel (Internet vs Reseller): sales amount, product cost, gross profit, gross margin %, orders, order lines, units, discount, tax, freight and average order value by calendar year and month. Use for time trends, totals by year/month and channel comparisons. 2011-2014 real, 2026 synthetic."
  - tool_spec:
      type: cortex_analyst_text_to_sql
      name: Product_Sales
      description: "AdventureWorks yearly sales by product category (Bikes, Components, Clothing, Accessories) and subcategory, per channel: sales amount, cost, gross profit, gross margin % and units sold. Use for product mix and category/subcategory performance."
  - tool_spec:
      type: cortex_analyst_text_to_sql
      name: Territory_Sales
      description: "AdventureWorks quarterly sales by sales territory group (North America, Europe, Pacific), country and region, per channel: sales amount, gross profit, gross margin %, orders, units and average order value. Use for regional and geographic questions."
  - tool_spec:
      type: cortex_analyst_text_to_sql
      name: Customer_Analytics
      description: "AdventureWorks internet customers (one row per customer who bought): customer count, lifetime sales, profit, orders, units, average sales per customer, average order value, customer segment (High/Medium/Low), gender, marital status, income band, education, occupation, city, state, country, first/last order date and acquisition cohort year. Lifetime totals, not per year."
  - tool_spec:
      type: cortex_analyst_text_to_sql
      name: Sales_Quota
      description: "AdventureWorks sales person performance vs quota per calendar year and quarter (reseller channel): quota, actual sales, variance to quota, quota attainment %, orders and number of sales people, by sales person, job title and territory."
  - tool_spec:
      type: cortex_analyst_text_to_sql
      name: Inventory
      description: "AdventureWorks monthly inventory movements per product: units in, units out, net change, closing stock balance, closing stock value, average unit cost and movement days, by product, product number (SKU), category, subcategory, year and month. Closing balance/value are point-in-time per month."
  - tool_spec:
      type: cortex_search
      name: Business_Ontology
      description: "AdventureWorks_Snowflake_Business_Ontology: governed business definitions of AdventureWorks concepts (entities, dimensions, metrics, identifiers and policies) with formulas, synonyms, typed relationships (derives, measures, classifies, has part, identified by, applies to) and the semantic-view elements that implement each concept. Use for 'what does X mean', 'how is X calculated', business rules, and to choose the right data tool."

tool_resources:
  Sales_Trend:
    execution_environment: {type: warehouse, warehouse: COMPUTE_WH}
    semantic_view: ADVENTUREWORKS_REPORTING.SEMANTIC.SV_SALES_TREND
  Product_Sales:
    execution_environment: {type: warehouse, warehouse: COMPUTE_WH}
    semantic_view: ADVENTUREWORKS_REPORTING.SEMANTIC.SV_PRODUCT_SALES
  Territory_Sales:
    execution_environment: {type: warehouse, warehouse: COMPUTE_WH}
    semantic_view: ADVENTUREWORKS_REPORTING.SEMANTIC.SV_TERRITORY_SALES
  Customer_Analytics:
    execution_environment: {type: warehouse, warehouse: COMPUTE_WH}
    semantic_view: ADVENTUREWORKS_REPORTING.SEMANTIC.SV_CUSTOMER_ANALYTICS
  Sales_Quota:
    execution_environment: {type: warehouse, warehouse: COMPUTE_WH}
    semantic_view: ADVENTUREWORKS_REPORTING.SEMANTIC.SV_SALES_QUOTA
  Inventory:
    execution_environment: {type: warehouse, warehouse: COMPUTE_WH}
    semantic_view: ADVENTUREWORKS_REPORTING.SEMANTIC.SV_INVENTORY
  Business_Ontology:
    search_service: ADVENTUREWORKS_REPORTING.ONTOLOGY.ADVENTUREWORKS_SNOWFLAKE_BUSINESS_ONTOLOGY
    id_column: CONCEPT_ID
    title_column: CONCEPT_NAME
    max_results: 5
```
(The deployed file writes each `execution_environment` as a nested block; it is shown compactly here.)

---

## 5. How to use the agent

**Snowsight / Snowflake Intelligence:** open *AI & ML » Agents* (or Snowflake Intelligence), choose **Snowflake AdventureWorks AI Agent** and ask a question. The sample questions appear as suggestions.

**Command line:**
```powershell
cortex agents run ADVENTUREWORKS_REPORTING.AGENTS.SNOWFLAKE_ADVENTUREWORKS_AI_AGENT "Which sales person had the best quota attainment in 2013?"
```

**Inspect it:**
```sql
SHOW AGENTS IN SCHEMA ADVENTUREWORKS_REPORTING.AGENTS;
DESCRIBE AGENT ADVENTUREWORKS_REPORTING.AGENTS.SNOWFLAKE_ADVENTUREWORKS_AI_AGENT;
```

**Give other users access** (example role `ANALYST`):
```sql
GRANT USAGE ON DATABASE ADVENTUREWORKS_REPORTING TO ROLE ANALYST;
GRANT USAGE ON SCHEMA ADVENTUREWORKS_REPORTING.AGENTS   TO ROLE ANALYST;
GRANT USAGE ON SCHEMA ADVENTUREWORKS_REPORTING.SEMANTIC TO ROLE ANALYST;
GRANT USAGE ON SCHEMA ADVENTUREWORKS_REPORTING.ONTOLOGY TO ROLE ANALYST;
GRANT USAGE ON SCHEMA ADVENTUREWORKS_REPORTING.DBO      TO ROLE ANALYST;
GRANT USAGE ON AGENT ADVENTUREWORKS_REPORTING.AGENTS.SNOWFLAKE_ADVENTUREWORKS_AI_AGENT TO ROLE ANALYST;
GRANT SELECT ON ALL SEMANTIC VIEWS IN SCHEMA ADVENTUREWORKS_REPORTING.SEMANTIC TO ROLE ANALYST;
GRANT SELECT ON ALL TABLES IN SCHEMA ADVENTUREWORKS_REPORTING.DBO TO ROLE ANALYST;
GRANT USAGE ON CORTEX SEARCH SERVICE ADVENTUREWORKS_REPORTING.ONTOLOGY.ADVENTUREWORKS_SNOWFLAKE_BUSINESS_ONTOLOGY TO ROLE ANALYST;
GRANT USAGE ON WAREHOUSE COMPUTE_WH TO ROLE ANALYST;
```
These grants have not been run; they are an example for when other roles need access.

---

## 6. Tests

Each question was sent with `cortex agents run`, and every number in the answer was checked against direct SQL on the reporting tables. The **Tools called** column comes from the agent's saved execution traces.

| # | Question | Tools called (from trace) | Agent answer (key figures) | Verified against SQL | Result |
| --- | --- | --- | --- | --- | --- |
| 1 | What were total internet and reseller sales in 2013? | Sales_Trend | Total $43,622,479.08; Internet $10,732,127.34; Reseller $32,890,351.74 (75.40%); states the Sales Amount definition and that the data is real | Matches the semantic view tests and Cortex Analyst | Correct |
| 2 | How is gross margin % defined, and what was the gross margin for Bikes in 2013? | Business_Ontology, Product_Sales | Definition and formula from the ontology (from totals, never averaged); Bikes 2013 margin **9.07%** (sales $36.27M, profit $3.29M); Internet 40.86%, Reseller −3.39% | `bikes_margin_2013` = 9.07 | Correct |
| 3 | How did sales by territory group change from 2012 to 2013? | Territory_Sales | Total +30.12%; Europe $3.69M → **$10,005,149.74** (+171.21%); Pacific +99.11%; North America +6.05% | `europe_2013` = 10,005,149.74 | Correct |
| 4 | How many High value customers do we have in each country? | Customer_Analytics | **3,977** High value customers (US 1,332, Australia 1,151 …); gives the segment rule; separates out 95 synthetic SYN26 customers (3,882 real) | `high_customers` = 3,977 | Correct, with synthetic-data labelling |
| 5 | Which sales person had the best quota attainment in 2013? | Sales_Quota | **David Campbell 88.85%** (sales $1,351,422.37 vs quota $1,521,000); Linda Mitchell 87.18%, Shu Ito 85.63%; nobody reached 100%; explains sum-based attainment | Top 3 = David Campbell 88.85, Linda Mitchell 87.18, Shu Ito 85.63; 17 sales people | Correct |
| 6 | What was the closing stock value by product category in December 2013? | Inventory | Total **$19,106,025.17**; Components $11.51M; explains the negative Bikes/Clothing values as the known data finding; single month only | `stock_value_dec2013` = 19,106,025.17 | Correct, applies both policies |
| 7 | How did internet sales in 2026 compare with 2013? | Sales_Trend | Opens with a **synthetic-data warning**; 2026 $24,234,361.32 vs 2013 $10,732,127.34 (+125.81%); margin 37.95% vs 41.56% | 2026 internet sales = 24,234,361.32 (reporting tables) | Correct, applies the 2026 policy |

**Result: 7 / 7 correct.** All 7 tools were called at least once. `Business_Ontology` was called in test 2, the definition question.

In the other tests the agent did not call the ontology tool. It still applied the rules (synthetic 2026 labelling, sums-based attainment, point-in-time stock and the negative-balance explanation), because those rules are also written into the agent's orchestration instructions and the semantic views' AI instructions. To make the agent consult the ontology more often, add "always call Business_Ontology before answering" to the orchestration instructions, at the cost of one extra tool call per question.

**Correction found during testing:** test 5 showed that an earlier semantic view test record ("Jae Pak, 80.72%") was wrong. That number came from a verification query of mine that sorted by a constant (`ORDER BY 3::NUMBER`) and returned an arbitrary row. Cortex Analyst's own SQL and the agent were both correct (David Campbell, 88.85%). `ADVENTUREWORKS_REPORTING_Semantic_View_Overview.MD` has been corrected.

---

## 7. Steps performed

1. **Followed the agent-studio workflow:** spec authored as YAML, deployed with `cortex agent-studio agent-deploy` (`CREATE OR REPLACE AGENT` under the hood). Hand-written `CREATE AGENT` SQL was not used.
2. **Checked for a name conflict:** `SHOW AGENTS LIKE 'SNOWFLAKE_ADVENTUREWORKS_AI_AGENT' IN ACCOUNT` returned no existing agent.
3. **Created schema `ADVENTUREWORKS_REPORTING.AGENTS`.**
4. **Wrote `snowflake_adventureworks_ai_agent.agent.yaml`**, a hybrid of SQL tools and a search tool: 6 Cortex Analyst tools, the Business_Ontology search tool, response and orchestration instructions, 7 sample questions and a budget.
5. **Deployed.** `agent-write` requires inline `--yaml-content`, and `agent-deploy` resolves `--file-path` relative to `cortex_project/`. The spec was copied to `cortex_project/` and deployed: `"success": true`.
6. **Set the display name and comment.** `ALTER AGENT … SET PROFILE = '{"display_name": "Snowflake AdventureWorks AI Agent"}'` and `SET COMMENT` had to be run as two separate statements, because combining them in one `ALTER` is a syntax error.
7. **Tested 7 questions** covering all tools. Every figure was verified with direct SQL: 7/7 correct.

---

## 8. Maintenance

| Task | How |
| --- | --- |
| Change instructions or tools | Edit `snowflake_adventureworks_ai_agent.agent.yaml`, copy it to `cortex_project/`, and run `cortex agent-studio agent-deploy --file-path snowflake_adventureworks_ai_agent.agent.yaml --fqn ADVENTUREWORKS_REPORTING.AGENTS.SNOWFLAKE_ADVENTUREWORKS_AI_AGENT` |
| Download the live spec | `cortex agent-studio agent-read --fqn ADVENTUREWORKS_REPORTING.AGENTS.SNOWFLAKE_ADVENTUREWORKS_AI_AGENT` |
| Re-test | Run the 7 questions in section 6 with `cortex agents run …` and compare with the verified figures |
| After data rebuilds | The agent reads live objects, so no change is needed after rebuilding the DW, reporting tables, semantic views or ontology, as long as object names stay the same |
| Improve accuracy | Add verified queries to the semantic views, or create an evaluation dataset and run Cortex Agent evaluations |

### Dependency order (full rebuild)
```
migrate_adventureworks.py            -> ADVENTUREWORKS
build_adventureworks_dw.py           -> ADVENTUREWORKS_DW (+ DMFs)
load_synthetic_2026.py               -> 2026 synthetic data (optional)
run_reporting_dq.py                  -> ADVENTUREWORKS_REPORTING.DBO (+ DMFs)
create_reporting_semantic_views.sql  -> ADVENTUREWORKS_REPORTING.SEMANTIC
create_business_ontology.sql         -> ADVENTUREWORKS_REPORTING.ONTOLOGY
agent-deploy                         -> ADVENTUREWORKS_REPORTING.AGENTS.SNOWFLAKE_ADVENTUREWORKS_AI_AGENT
```

---

## 9. Limitations

- **Business Ontology implementation:** the ontology is a governed Cortex Search–backed implementation, not the native Horizon Business Ontology preview, which was not available on this account. See `AdventureWorks_Snowflake_Business_Ontology.MD`, section 1.
- **Single-table semantic views:** questions that join different grains (for example customer demographics × monthly trend) are answered by combining separate tool results, not by one query.
- **Synthetic 2026 data** is present in every source. The agent is instructed to label it, but users should still treat 2026 numbers as test data.
- **Answers are model-generated.** The same question can be worded differently on each run. The numbers come from the semantic views, so they are deterministic.

---

## 10. Related files

| File | Purpose |
| --- | --- |
| `snowflake_adventureworks_ai_agent.agent.yaml` (+ `cortex_project/` copy) | Agent specification |
| `AdventureWorks_Snowflake_Business_Ontology.MD` / `create_business_ontology.sql` / `test_business_ontology.py` | The ontology source |
| `ADVENTUREWORKS_REPORTING_Semantic_View_Overview.MD` / `create_reporting_semantic_views.sql` / `test_reporting_semantic_views.py` | The 6 semantic view sources |
| `ADVENTUREWORKS_REPORTING_Aggregations_Table.MD` | The reporting tables beneath the semantic views |
