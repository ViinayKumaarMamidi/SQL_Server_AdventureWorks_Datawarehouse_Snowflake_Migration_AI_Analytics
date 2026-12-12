# AdventureWorks_Snowflake_Business_Ontology

This document describes **AdventureWorks_Snowflake_Business_Ontology**, the governed business-meaning layer built on top of the six AdventureWorks semantic views. It covers the ontology model, every concept, relationship and representation, the objects that implement it, how the AI agent uses it, and the tests.

---

## 1. Summary

| Item | Value |
| --- | --- |
| Ontology name | `AdventureWorks_Snowflake_Business_Ontology` |
| Snowflake objects | Schema `ADVENTUREWORKS_REPORTING.ONTOLOGY`: tables `ONTOLOGY_CONCEPTS`, `ONTOLOGY_RELATIONSHIPS`, `ONTOLOGY_REPRESENTATIONS`; view `ONTOLOGY_SEARCH_DOCUMENTS`; Cortex Search service **`ADVENTUREWORKS_SNOWFLAKE_BUSINESS_ONTOLOGY`** |
| Built on | The 6 semantic views in `ADVENTUREWORKS_REPORTING.SEMANTIC` (SV_SALES_TREND, SV_PRODUCT_SALES, SV_TERRITORY_SALES, SV_CUSTOMER_ANALYTICS, SV_SALES_QUOTA, SV_INVENTORY) |
| Content | **38 concepts** (7 entities, 8 dimensions, 3 identifier terms, 16 metrics, 4 policies), **46 typed relationships**, **56 representations** (bindings to semantic view elements) |
| Domains | Sales, Customer, Workforce, Inventory, Governance |
| Create script | `create_business_ontology.sql` (re-runnable) |
| Test script | `test_business_ontology.py`: **19 / 19 passed** |
| Used by | Cortex Agent `ADVENTUREWORKS_REPORTING.AGENTS.SNOWFLAKE_ADVENTUREWORKS_AI_AGENT` (tool `Business_Ontology`) |

### Why it is built this way (important)
Snowflake's native **Business Ontology** (Horizon Catalog → Catalog » Business Ontology) is a **public preview that is rolling out in phases**. Its nodes, relationships and representations are authored through the `context-builder` skill in Snowflake CoCo. Checks on this account showed that this authoring path is not available here:
- the `context-builder` skill is not installed in this session, and is not in the skill catalog;
- `SHOW ONTOLOGY DOMAINS` is not recognised;
- `CREATE ONTOLOGY DOMAIN <name>` does not compile without further, undocumented syntax.

The ontology was therefore implemented as **governed Snowflake objects that follow the same Business Ontology model**:
- the same concept kinds: term, metric, entity, dimension and policy;
- the same standard relationship types, with the same direction rules;
- representations that bind concepts to semantic view elements;
- an `APPROVED` status, so only approved content is served.

It is exposed to Cortex through a **Cortex Search service**, which is how the agent retrieves it. When the native preview is enabled on the account, the content of these three tables can be imported into a native ontology domain with CoCo (for example *"Import this ontology into the AdventureWorks domain"*).

### Architecture
```
ADVENTUREWORKS_REPORTING.SEMANTIC  (6 semantic views: executable metrics)
          ▲  representations (56 bindings: concept -> SV metric/dimension/fact)
ADVENTUREWORKS_REPORTING.ONTOLOGY
   ONTOLOGY_CONCEPTS (38)  ──relationships (46)──  ONTOLOGY_CONCEPTS
          │
   ONTOLOGY_SEARCH_DOCUMENTS (one document per approved concept:
          definition + formula + synonyms + relationships + bindings)
          │
   Cortex Search service ADVENTUREWORKS_SNOWFLAKE_BUSINESS_ONTOLOGY
          │
   Cortex Agent SNOWFLAKE_ADVENTUREWORKS_AI_AGENT  (tool: Business_Ontology)
```

---

## 2. Ontology model

| Element | Table | Meaning |
| --- | --- | --- |
| **Concept (node)** | `ONTOLOGY_CONCEPTS` | One governed business concept with an approved definition. Columns: `CONCEPT_ID`, `CONCEPT_NAME`, `KIND`, `DOMAIN`, `DEFINITION`, `FORMULA` (metrics), `SYNONYMS` (array), `STATUS` (APPROVED), `OWNER` |
| **Relationship (edge)** | `ONTOLOGY_RELATIONSHIPS` | A typed, directed link *source → target* between two concepts (for example *Gross Profit derives Gross Margin %*). Columns: `SOURCE_CONCEPT_ID`, `RELATIONSHIP_TYPE`, `TARGET_CONCEPT_ID`, `STATUS` |
| **Representation (binding)** | `ONTOLOGY_REPRESENTATIONS` | The approved mapping from a concept to the semantic view element that implements it. Columns: `CONCEPT_ID`, `SEMANTIC_VIEW`, `ELEMENT_TYPE` (METRIC / DIMENSION / FACT / VIEW), `ELEMENT_NAME` |
| **Search document** | `ONTOLOGY_SEARCH_DOCUMENTS` (view) | One text document per approved concept, combining its definition, formula, synonyms, all relationships (both directions) and all bindings. This is what Cortex Search indexes |
| **Search endpoint** | Cortex Search `ADVENTUREWORKS_SNOWFLAKE_BUSINESS_ONTOLOGY` | Searches `DOCUMENT`, with filter attributes `KIND` and `DOMAIN`. Refresh: `TARGET_LAG = '1 day'` |

### Concept kinds
| Kind | Count | Meaning |
| --- | --- | --- |
| ENTITY | 7 | A business object (Sales Order, Customer, Product …) |
| DIMENSION | 8 | An attribute that classifies entities (Sales Channel, Customer Segment …) |
| TERM | 3 | General concepts; here the business identifiers (Sales Order Number, Customer Number, Product Number) |
| METRIC | 16 | Calculations or KPIs, with a formula |
| POLICY | 4 | Business rules that govern how other concepts are used |

### Relationship types used (stored direction source → target)
| Type | Meaning | Example |
| --- | --- | --- |
| has part | whole → component | Sales Order has part Order Line; Product Category has part Product Subcategory |
| identified by | entity → identifier | Customer identified by Customer Number |
| classifies | dimension → entity it categorises | Customer Segment classifies Customer |
| measures | metric → entity it quantifies | Sales Quota measures Sales Person |
| derives | input → output computed from it | Gross Profit derives Gross Margin % |
| applies to | policy → concept it governs | Point-in-Time Metric Policy applies to Closing Stock Balance |
| related to | symmetric association | Reseller related to Sales Channel |

---

## 3. Concepts (38)

### 3.1 Entities (7)
| Concept | Domain | Definition | Synonyms |
| --- | --- | --- | --- |
| Sales Order | Sales | A customer or reseller order identified by a sales order number. One order has one or more order lines. | order, purchase |
| Order Line | Sales | One product line on a sales order, with quantity, unit price, discount and line total. | line item, order detail |
| Customer | Customer | An individual who buys through the AdventureWorks website (Internet channel). Resellers are not customers in this ontology. | buyer, internet customer, shopper |
| Reseller | Sales | A store that buys AdventureWorks products to resell (Reseller channel). | store, dealer, retailer |
| Product | Inventory | A product sold or stocked by AdventureWorks, identified by its product number (SKU). | item, SKU |
| Sales Person | Workforce | An employee who sells to resellers and carries a quarterly sales quota. | sales rep, salesperson, account manager |
| Sales Territory | Sales | A geographic sales region (e.g. Northwest, France) grouped into North America, Europe and Pacific. | territory, sales region |

### 3.2 Dimensions (8)
| Concept | Domain | Definition | Synonyms |
| --- | --- | --- | --- |
| Sales Channel | Sales | How an order was placed: Internet (online customers) or Reseller (stores). | channel |
| Calendar Period | Sales | Calendar year, quarter and month of the order or movement date. The fiscal year starts 1 July, but reporting uses calendar periods. | year, quarter, month, period |
| Product Category | Inventory | Top level of the product hierarchy: Bikes, Components, Clothing, Accessories. Unknown = product without a subcategory. | category |
| Product Subcategory | Inventory | Second level of the product hierarchy, e.g. Mountain Bikes, Road Bikes, Helmets. | subcategory |
| Customer Segment | Customer | Value tier by lifetime internet sales: High ≥ 5,000; Medium ≥ 1,000; Low otherwise. | segment, value tier |
| Customer Geography | Customer | Country, state/province and city of a customer. | country, location |
| Income Band | Customer | Self-reported yearly income band, e.g. 25001-50000. | yearly income, income |
| Acquisition Cohort | Customer | Calendar year of a customer's first order. | cohort, first purchase year |

### 3.3 Identifier terms (3)
| Concept | Definition | Synonyms |
| --- | --- | --- |
| Sales Order Number | Business identifier of a sales order, e.g. SO43697. SO26… = synthetic 2026 order. | order number |
| Customer Number | Business identifier of a customer, e.g. AW00011000. SYN26… = synthetic 2026 customer. | account number, customer id |
| Product Number | Business identifier of a product, e.g. BK-M82B-38. | SKU, product code |

### 3.4 Metrics (16)
| Concept | Domain | Definition | Formula | Synonyms |
| --- | --- | --- | --- | --- |
| Sales Amount | Sales | Revenue after discount, summed over order lines. Excludes tax and freight. | SUM(qty × unit price − discount) | revenue, sales, net sales, turnover |
| Product Cost | Sales | Standard cost of the units sold, at the cost effective on the order date. | SUM(standard cost × qty) | cost, COGS |
| Gross Profit | Sales | Sales Amount minus Product Cost. | Sales Amount − Product Cost | profit |
| Gross Margin % | Sales | Gross Profit as a % of Sales Amount, always from totals. | SUM(Gross Profit) / SUM(Sales Amount) × 100 | margin, GM% |
| Order Count | Sales | Number of distinct sales orders. | COUNT(DISTINCT order number) | orders |
| Units Sold | Sales | Product units on order lines. | SUM(order quantity) | quantity, units |
| Average Order Value | Sales | Sales Amount per order. | SUM(Sales) / SUM(Orders) | AOV, basket size |
| Discount Amount | Sales | Discount given on order lines. | SUM(extended amount × discount %) | discounts |
| Customer Count | Customer | Distinct internet customers with at least one order. | COUNT(customer) | number of customers |
| Customer Lifetime Value | Customer | Total internet Sales Amount of a customer across all orders. | SUM(Sales) per customer | CLV, LTV |
| Sales Quota | Workforce | Quarterly sales target of a sales person. | SUM(quota amount) | quota, target |
| Quota Attainment % | Workforce | Reseller sales as a % of quota, from totals. | SUM(Sales) / SUM(Quota) × 100 | attainment |
| Units In | Inventory | Units received (purchase orders) or produced (work orders). | SUM(units in) | received, produced |
| Units Out | Inventory | Units shipped to sales orders. | SUM(units out) | shipped |
| Closing Stock Balance | Inventory | Running balance on the last movement day of a month. Point-in-time. | running SUM(in − out) | stock on hand |
| Closing Stock Value | Inventory | Closing balance × average unit cost of the month (an estimate). | Balance × avg unit cost | inventory value |

### 3.5 Policies (4)
| Concept | Rule |
| --- | --- |
| Synthetic 2026 Data Policy | 2026 data is synthetic test data. It must be labelled as synthetic in every answer and never presented as real results. Real data covers 2011–2014. |
| Point-in-Time Metric Policy | Stock balances and stock values describe one moment. Report them for a single month and never sum them across months. |
| Ratio-from-Totals Policy | Percentages and averages (margin %, attainment %, AOV) are computed from summed numerators and denominators, never by averaging row-level percentages. |
| Negative Balance Data Finding | Closing balances can be negative because they are derived from transactions without opening stock. Treat them as movement indicators, not physical stock counts. |

---

## 4. Relationships (46)

| Source | Type | Target |
| --- | --- | --- |
| Sales Order | has part | Order Line |
| Product Category | has part | Product Subcategory |
| Sales Order | identified by | Sales Order Number |
| Customer | identified by | Customer Number |
| Product | identified by | Product Number |
| Sales Channel | classifies | Sales Order |
| Calendar Period | classifies | Sales Order |
| Sales Territory | classifies | Sales Order |
| Sales Territory | classifies | Sales Person |
| Product Subcategory | classifies | Product |
| Product Category | classifies | Product |
| Customer Segment | classifies | Customer |
| Customer Geography | classifies | Customer |
| Income Band | classifies | Customer |
| Acquisition Cohort | classifies | Customer |
| Sales Amount | measures | Order Line |
| Units Sold | measures | Order Line |
| Order Count | measures | Sales Order |
| Customer Count | measures | Customer |
| Customer Lifetime Value | measures | Customer |
| Sales Quota | measures | Sales Person |
| Quota Attainment % | measures | Sales Person |
| Closing Stock Balance | measures | Product |
| Discount Amount | derives | Sales Amount |
| Sales Amount | derives | Gross Profit |
| Product Cost | derives | Gross Profit |
| Gross Profit | derives | Gross Margin % |
| Sales Amount | derives | Gross Margin % |
| Sales Amount | derives | Average Order Value |
| Order Count | derives | Average Order Value |
| Sales Amount | derives | Customer Lifetime Value |
| Customer Lifetime Value | derives | Customer Segment |
| Sales Amount | derives | Quota Attainment % |
| Sales Quota | derives | Quota Attainment % |
| Units In | derives | Closing Stock Balance |
| Units Out | derives | Closing Stock Balance |
| Closing Stock Balance | derives | Closing Stock Value |
| Reseller | related to | Sales Channel |
| Customer | related to | Sales Channel |
| Synthetic 2026 Data Policy | applies to | Calendar Period |
| Point-in-Time Metric Policy | applies to | Closing Stock Balance |
| Point-in-Time Metric Policy | applies to | Closing Stock Value |
| Ratio-from-Totals Policy | applies to | Gross Margin % |
| Ratio-from-Totals Policy | applies to | Quota Attainment % |
| Ratio-from-Totals Policy | applies to | Average Order Value |
| Negative Balance Data Finding | applies to | Closing Stock Balance |

**Metric lineage** (the `derives` edges):
```
Discount Amount ─┐
                 ▼
          Sales Amount ──┬──► Gross Profit ──► Gross Margin %
Product Cost ────────────┘          (Sales Amount also ──► Gross Margin %)
Sales Amount + Order Count ──► Average Order Value
Sales Amount ──► Customer Lifetime Value ──► Customer Segment
Sales Amount + Sales Quota ──► Quota Attainment %
Units In + Units Out ──► Closing Stock Balance ──► Closing Stock Value
```
An agent can follow these edges for "why did this change" questions (inputs) and impact questions (outputs).

---

## 5. Representations (56 bindings to the semantic views)

| Concept | Implemented in (semantic view → element) |
| --- | --- |
| Sales Amount | SV_SALES_TREND.monthly.total_sales · SV_PRODUCT_SALES.product_sales.total_sales · SV_TERRITORY_SALES.territory_sales.total_sales · SV_CUSTOMER_ANALYTICS.customers.total_sales · SV_SALES_QUOTA.quota.total_sales |
| Product Cost | SV_SALES_TREND.monthly.total_product_cost · SV_PRODUCT_SALES.product_sales.total_product_cost |
| Gross Profit | SV_SALES_TREND.monthly.total_gross_profit · SV_PRODUCT_SALES.product_sales.total_gross_profit · SV_TERRITORY_SALES.territory_sales.total_gross_profit · SV_CUSTOMER_ANALYTICS.customers.total_gross_profit |
| Gross Margin % | SV_SALES_TREND.monthly.gross_margin_pct · SV_PRODUCT_SALES.product_sales.gross_margin_pct · SV_TERRITORY_SALES.territory_sales.gross_margin_pct |
| Order Count | SV_SALES_TREND.monthly.total_orders · SV_TERRITORY_SALES.territory_sales.total_orders · SV_CUSTOMER_ANALYTICS.customers.total_orders · SV_SALES_QUOTA.quota.total_orders |
| Units Sold | SV_SALES_TREND.monthly.total_units_sold · SV_PRODUCT_SALES.product_sales.total_units_sold · SV_TERRITORY_SALES.territory_sales.total_units_sold |
| Average Order Value | SV_SALES_TREND.monthly.avg_order_value · SV_TERRITORY_SALES.territory_sales.avg_order_value · SV_CUSTOMER_ANALYTICS.customers.avg_order_value |
| Discount Amount | SV_SALES_TREND.monthly.total_discount |
| Customer Count | SV_CUSTOMER_ANALYTICS.customers.customer_count |
| Customer Lifetime Value | SV_CUSTOMER_ANALYTICS.customers.avg_sales_per_customer (metric) · SV_CUSTOMER_ANALYTICS.customers.customer_sales (fact) |
| Sales Quota | SV_SALES_QUOTA.quota.total_quota |
| Quota Attainment % | SV_SALES_QUOTA.quota.quota_attainment_pct |
| Units In / Units Out | SV_INVENTORY.inventory.total_units_in / total_units_out |
| Closing Stock Balance / Value | SV_INVENTORY.inventory.closing_balance / closing_stock_value |
| Sales Channel | SV_SALES_TREND.monthly.channel · SV_PRODUCT_SALES.product_sales.channel · SV_TERRITORY_SALES.territory_sales.channel |
| Calendar Period | SV_SALES_TREND.monthly.calendar_year · SV_TERRITORY_SALES.territory_sales.calendar_quarter · SV_SALES_QUOTA.quota.calendar_quarter · SV_INVENTORY.inventory.month_number |
| Product Category / Subcategory | SV_PRODUCT_SALES.product_sales.product_category / product_subcategory · SV_INVENTORY.inventory.product_category / product_subcategory |
| Customer Segment / Geography / Income Band / Acquisition Cohort | SV_CUSTOMER_ANALYTICS.customers.customer_segment / country / yearly_income / first_order_year |
| Sales Territory | SV_TERRITORY_SALES.territory_sales.region · SV_SALES_QUOTA.quota.territory |
| Customer | SV_CUSTOMER_ANALYTICS (whole view) |
| Sales Person | SV_SALES_QUOTA.quota.sales_person |
| Product | SV_INVENTORY.inventory.product_name |
| Customer Number / Product Number | SV_CUSTOMER_ANALYTICS.customers.customer_number / SV_INVENTORY.inventory.product_number |

**Why representations matter:** one concept (for example *Sales Amount*) has five valid implementations across the views. The ontology states that they all mean the same thing, and the agent can use the binding to pick the view whose grain fits the question.

---

## 6. Cortex Search service

```sql
CREATE OR REPLACE CORTEX SEARCH SERVICE ADVENTUREWORKS_REPORTING.ONTOLOGY.ADVENTUREWORKS_SNOWFLAKE_BUSINESS_ONTOLOGY
  ON DOCUMENT
  ATTRIBUTES KIND, DOMAIN
  WAREHOUSE = COMPUTE_WH
  TARGET_LAG = '1 day'
  AS SELECT CONCEPT_ID, CONCEPT_NAME, KIND, DOMAIN, DOCUMENT
     FROM ADVENTUREWORKS_REPORTING.ONTOLOGY.ONTOLOGY_SEARCH_DOCUMENTS;
```

Example search document (Gross Margin %):
> Gross Margin % (METRIC, Sales domain). Definition: Gross Profit as a percentage of Sales Amount, always computed from totals (never averaged). Formula: SUM(Gross Profit) / SUM(Sales Amount) x 100. Synonyms: margin, margin %, GM%. Relationships: Gross Profit derives Gross Margin %; Sales Amount derives Gross Margin %; Ratio-from-Totals Policy applies to Gross Margin %. Implemented in semantic views: SV_SALES_TREND.monthly.gross_margin_pct (METRIC); SV_PRODUCT_SALES.product_sales.gross_margin_pct (METRIC); SV_TERRITORY_SALES.territory_sales.gross_margin_pct (METRIC).

Query it directly:
```sql
SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW(
  'ADVENTUREWORKS_REPORTING.ONTOLOGY.ADVENTUREWORKS_SNOWFLAKE_BUSINESS_ONTOLOGY',
  '{"query": "how is quota attainment calculated", "columns": ["CONCEPT_NAME","KIND","DOCUMENT"], "limit": 3}');

-- filter to one kind
SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW(
  'ADVENTUREWORKS_REPORTING.ONTOLOGY.ADVENTUREWORKS_SNOWFLAKE_BUSINESS_ONTOLOGY',
  '{"query": "stock rules", "columns": ["CONCEPT_NAME"], "filter": {"@eq": {"KIND": "POLICY"}}, "limit": 5}');
```

---

## 7. Tests (`test_business_ontology.py`): 19 / 19 passed

| Group | Test | Result |
| --- | --- | --- |
| Integrity | 38 concepts loaded | PASS |
| Integrity | No orphan relationships (both ends exist) | PASS |
| Integrity | No self-relationships | PASS |
| Integrity | No orphan representations | PASS |
| Integrity | Only valid concept kinds (TERM / METRIC / ENTITY / DIMENSION / POLICY) | PASS |
| Integrity | Only standard relationship types | PASS |
| Integrity | Unique concept names | PASS |
| Bindings | All 56 representations resolve to an existing dimension / metric / fact / view (checked against `SHOW SEMANTIC DIMENSIONS / METRICS / FACTS`) | PASS |
| Bindings | Every one of the 6 semantic views is bound | PASS (6/6) |
| Coverage | Every METRIC concept has at least one representation | PASS |
| Coverage | Every concept has at least one relationship | PASS (after fix, see section 8) |
| Search | "what does gross margin mean" → Gross Margin % | PASS (rank 1) |
| Search | "how is quota attainment calculated" → Quota Attainment % | PASS (rank 1) |
| Search | "is the 2026 data real" → Synthetic 2026 Data Policy | PASS (rank 1) |
| Search | "can I add stock on hand across months" → Point-in-Time Metric Policy | PASS (rank 2) |
| Search | "what is customer lifetime value" → Customer Lifetime Value | PASS (rank 1) |
| Search | "what is a reseller" → Reseller | PASS (rank 1) |
| Search | "how are customer segments defined" → Customer Segment | PASS (rank 1) |
| Search | "why is stock balance negative" → Negative Balance Data Finding | PASS (rank 1) |

Agent-level tests that use the ontology are in `Snowflake_AdventureWorks_AI_Agent.MD`.

---

## 8. Steps performed

1. **Researched Snowflake Business Ontology** (Horizon Catalog): concept kinds, the 11 standard relationship types and their direction rules, representations, the steward lifecycle (draft / approved / deprecated), and how Cortex Agents follow `derives` and `has part` edges.
2. **Checked native availability:**
   - the `context-builder` skill is not available, and the skill catalog has no match;
   - `SHOW ONTOLOGY DOMAINS` gives a syntax error;
   - `CREATE ONTOLOGY DOMAIN <name>` does not compile without undocumented clauses.

   Conclusion: native authoring is not available on this account yet.
3. **Implemented the ontology with the same model** as governed objects in `ADVENTUREWORKS_REPORTING.ONTOLOGY`: concepts, typed relationships, representations, a search-document view and a Cortex Search service named `ADVENTUREWORKS_SNOWFLAKE_BUSINESS_ONTOLOGY` (`create_business_ontology.sql`).
4. **Wrote `test_business_ontology.py`.** The first run gave 18/19: *Discount Amount* had no relationship.
   **Fix:** added `Discount Amount derives Sales Amount` (sales = extended amount − discount), giving 46 relationships.
5. **Rebuilt and re-tested:** 19 / 19 passed.
6. **Connected the ontology to the Cortex Agent** as the `Business_Ontology` cortex_search tool.

---

## 9. How to maintain

| Task | How |
| --- | --- |
| Add or change a concept | Edit the `INSERT INTO ONTOLOGY_CONCEPTS` list in `create_business_ontology.sql` and re-run, or `INSERT` / `UPDATE` the table directly |
| Add a relationship | Add a row to `ONTOLOGY_RELATIONSHIPS` using a standard type and the stored direction (source → target) |
| Bind to a new semantic view element | Add a row to `ONTOLOGY_REPRESENTATIONS`; the test checks that the element exists |
| Retire a concept | `UPDATE ONTOLOGY_CONCEPTS SET STATUS = 'DEPRECATED'`. The search view serves only `APPROVED` concepts |
| Refresh search | Automatic within `TARGET_LAG = '1 day'`, or `ALTER CORTEX SEARCH SERVICE ... REFRESH` |
| Validate | `.\venv\Scripts\python.exe test_business_ontology.py` |
| Migrate to native Business Ontology | When the preview is enabled: in CoCo, run `context-builder` and import the concepts, relationships and representations into an `AdventureWorks` domain, then approve them |

**Rebuild:**
```powershell
.\venv\Scripts\python.exe -c "from snowflake.snowpark import Session; s=Session.builder.config('connection_name','<SNOWFLAKE_CONNECTION_NAME>').create(); s.connection.execute_string(open('create_business_ontology.sql',encoding='utf-8').read(), remove_comments=True)"
.\venv\Scripts\python.exe test_business_ontology.py
```

---

## 10. Related files

| File | Purpose |
| --- | --- |
| `create_business_ontology.sql` | Creates the ontology tables, search view and Cortex Search service |
| `test_business_ontology.py` | 19 ontology tests |
| `create_reporting_semantic_views.sql` / `ADVENTUREWORKS_REPORTING_Semantic_View_Overview.MD` | The 6 semantic views the ontology binds to |
| `Snowflake_AdventureWorks_AI_Agent.MD` | The Cortex Agent that uses this ontology |
