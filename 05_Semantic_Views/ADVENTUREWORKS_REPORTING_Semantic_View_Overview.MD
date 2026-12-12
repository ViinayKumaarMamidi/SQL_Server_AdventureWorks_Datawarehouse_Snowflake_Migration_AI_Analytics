# ADVENTUREWORKS_REPORTING: Semantic Views Overview

This document describes the six **semantic views** created on top of the aggregated reporting tables in `ADVENTUREWORKS_REPORTING.DBO`. For each view it covers the definition (tables, dimensions, facts, metrics, synonyms and AI instructions), example queries and the tests that verify it.

A **semantic view** is a Snowflake schema object that describes data in business terms. It defines **dimensions** (what you group and filter by), **facts** (row-level values) and **metrics** (aggregations), each with descriptions and synonyms. You can query it with SQL through `SEMANTIC_VIEW(...)`, and **Cortex Analyst** can use it to answer natural-language questions.

---

## 1. Summary

| Item | Value |
| --- | --- |
| Schema | `ADVENTUREWORKS_REPORTING.SEMANTIC` |
| Views | 6 (one per reporting table) |
| Source | `ADVENTUREWORKS_REPORTING.DBO` aggregated tables (built from `ADVENTUREWORKS_DW`) |
| Create script | `create_reporting_semantic_views.sql` (re-runnable: `CREATE OR REPLACE`) |
| Test script | `test_reporting_semantic_views.py` |
| Role / warehouse | `ACCOUNTADMIN` / `COMPUTE_WH` |
| Test result | **20 / 20 passed** (6 structure tests + 14 result-equivalence tests) plus 3 Cortex Analyst natural-language tests answered correctly |
| Data note | 2011–2014 is real AdventureWorks data; **2026 is synthetic test data**. Every view's AI instructions tell Cortex Analyst to mention this |

### Lineage
```
ADVENTUREWORKS_DW.DBO (facts + dimensions)
   └─ create_adventureworks_reporting.sql
        └─ ADVENTUREWORKS_REPORTING.DBO (6 aggregated tables, 49 DMFs)
             └─ create_reporting_semantic_views.sql
                  └─ ADVENTUREWORKS_REPORTING.SEMANTIC (6 semantic views)
```

### Views at a glance

| # | Semantic view | Base table | Logical table alias | Dims | Facts | Metrics | Answers questions like |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `SV_SALES_TREND` | AGG_SALES_MONTHLY_BY_CHANNEL | `monthly` | 4 | 0 | 11 | "Monthly internet vs reseller sales in 2013?" |
| 2 | `SV_PRODUCT_SALES` | AGG_SALES_BY_PRODUCT_CATEGORY_YEAR | `product_sales` | 4 | 0 | 6 | "Which bike subcategory sold most units?" |
| 3 | `SV_TERRITORY_SALES` | AGG_SALES_BY_TERRITORY_QUARTER | `territory_sales` | 6 | 0 | 6 | "Sales by region in Q4 2013?" |
| 4 | `SV_CUSTOMER_ANALYTICS` | AGG_CUSTOMER_SALES_SUMMARY | `customers` | 15 | 2 | 8 | "How many High-value customers per country?" |
| 5 | `SV_SALES_QUOTA` | AGG_SALES_QUOTA_ATTAINMENT | `quota` | 6 | 0 | 6 | "Who had the highest quota attainment?" |
| 6 | `SV_INVENTORY` | AGG_INVENTORY_MONTHLY | `inventory` | 8 | 0 | 8 | "Closing stock value by category in Dec 2013?" |

---

## 2. Design rules

- **One view per reporting table.** Each table already has its own grain (month × channel, customer, product × month, and so on), so a separate view keeps every metric correct at that grain. No relationships are needed because each view has a single logical table.
- **Primary keys** declare each table's grain (for example `PRIMARY KEY (CALENDARYEAR, MONTHNUMBEROFYEAR, CHANNEL)`). They match the `unique_grain` DMFs on the reporting tables, which already pass.
- **Ratio metrics are recomputed from sums**, never averaged from row-level percentages:
  - `gross_margin_pct = ROUND(DIV0(SUM(GROSS_PROFIT), SUM(SALES_AMOUNT)) * 100, 2)`
  - `avg_order_value = ROUND(DIV0(SUM(SALES_AMOUNT), SUM(ORDER_COUNT)), 2)`
  - `quota_attainment_pct = ROUND(DIV0(SUM(SALES_AMOUNT), SUM(QUOTA_AMOUNT)) * 100, 2)`

  This makes them correct at any level of grouping (year, quarter, country and so on).
- **Business names:** dimensions and metrics use readable snake_case names (`total_sales`, `customer_segment`) instead of physical column names. Each has a `COMMENT` and `WITH SYNONYMS` (for example `revenue`, `sales`, `AOV`, `SKU`), which helps Cortex Analyst map user wording to the right field.
- **AI_SQL_GENERATION instructions** on each view carry business rules Cortex Analyst must respect:
  - point-in-time inventory balances must not be summed across months;
  - attainment comes from sums;
  - 2026 is synthetic.

---

## 3. Semantic view details

### 3.1 `SV_SALES_TREND`
**Base table:** `AGG_SALES_MONTHLY_BY_CHANNEL` (alias `monthly`). **Grain / primary key:** `CALENDARYEAR, MONTHNUMBEROFYEAR, CHANNEL`.

| Type | Name | Expression | Synonyms / notes |
| --- | --- | --- | --- |
| Dimension | calendar_year | CALENDARYEAR | year |
| Dimension | month_number | MONTHNUMBEROFYEAR | month number (1–12) |
| Dimension | month_name | ENGLISHMONTHNAME | month |
| Dimension | channel | CHANNEL | sales channel: Internet / Reseller |
| Metric | total_sales | SUM(SALES_AMOUNT) | revenue, sales, sales amount |
| Metric | total_product_cost | SUM(PRODUCT_COST) | cost, COGS |
| Metric | total_gross_profit | SUM(GROSS_PROFIT) | profit |
| Metric | gross_margin_pct | ROUND(DIV0(SUM(GROSS_PROFIT), SUM(SALES_AMOUNT)) * 100, 2) | margin, margin % |
| Metric | total_orders | SUM(ORDER_COUNT) | orders |
| Metric | total_order_lines | SUM(ORDER_LINES) | |
| Metric | total_units_sold | SUM(UNITS_SOLD) | quantity, units |
| Metric | total_discount | SUM(DISCOUNT_AMOUNT) | discounts |
| Metric | total_tax | SUM(TAX_AMOUNT) | tax |
| Metric | total_freight | SUM(FREIGHT_AMOUNT) | shipping, freight |
| Metric | avg_order_value | ROUND(DIV0(SUM(SALES_AMOUNT), SUM(ORDER_COUNT)), 2) | AOV |

**AI instructions:** 2026 is synthetic; sort time series by year then month; round money to 2 decimals.

### 3.2 `SV_PRODUCT_SALES`
**Base table:** `AGG_SALES_BY_PRODUCT_CATEGORY_YEAR` (alias `product_sales`). **Grain:** `CALENDARYEAR, PRODUCT_CATEGORY, PRODUCT_SUBCATEGORY, CHANNEL`.

| Type | Name | Expression | Synonyms / notes |
| --- | --- | --- | --- |
| Dimension | calendar_year | CALENDARYEAR | year |
| Dimension | product_category | PRODUCT_CATEGORY | category (Bikes, Components, Clothing, Accessories; Unknown = no subcategory) |
| Dimension | product_subcategory | PRODUCT_SUBCATEGORY | subcategory |
| Dimension | channel | CHANNEL | sales channel |
| Metric | total_sales | SUM(SALES_AMOUNT) | revenue, sales |
| Metric | total_product_cost | SUM(PRODUCT_COST) | cost |
| Metric | total_gross_profit | SUM(GROSS_PROFIT) | profit |
| Metric | gross_margin_pct | ROUND(DIV0(SUM(GROSS_PROFIT), SUM(SALES_AMOUNT)) * 100, 2) | margin |
| Metric | total_units_sold | SUM(UNITS_SOLD) | units, quantity |
| Metric | order_line_orders | SUM(ORDER_COUNT) | Counts an order once per category, so orders spanning categories are double-counted |

**AI instructions:** prefer sales and units for comparisons; `order_line_orders` double-counts orders that span categories.

### 3.3 `SV_TERRITORY_SALES`
**Base table:** `AGG_SALES_BY_TERRITORY_QUARTER` (alias `territory_sales`). **Grain:** `CALENDARYEAR, CALENDARQUARTER, SALESTERRITORYGROUP, SALESTERRITORYCOUNTRY, SALESTERRITORYREGION, CHANNEL`.

| Type | Name | Expression | Synonyms / notes |
| --- | --- | --- | --- |
| Dimension | calendar_year | CALENDARYEAR | year |
| Dimension | calendar_quarter | CALENDARQUARTER | quarter, qtr (1–4) |
| Dimension | territory_group | SALESTERRITORYGROUP | continent, group (North America, Europe, Pacific) |
| Dimension | country | SALESTERRITORYCOUNTRY | nation |
| Dimension | region | SALESTERRITORYREGION | territory, sales territory |
| Dimension | channel | CHANNEL | sales channel |
| Metric | total_sales | SUM(SALES_AMOUNT) | revenue, sales |
| Metric | total_gross_profit | SUM(GROSS_PROFIT) | profit |
| Metric | gross_margin_pct | ROUND(DIV0(SUM(GROSS_PROFIT), SUM(SALES_AMOUNT)) * 100, 2) | margin |
| Metric | total_orders | SUM(ORDER_COUNT) | orders |
| Metric | total_units_sold | SUM(UNITS_SOLD) | units |
| Metric | avg_order_value | ROUND(DIV0(SUM(SALES_AMOUNT), SUM(ORDER_COUNT)), 2) | AOV |

### 3.4 `SV_CUSTOMER_ANALYTICS`
**Base table:** `AGG_CUSTOMER_SALES_SUMMARY` (alias `customers`). **Primary key:** `CUSTOMERKEY`; **unique:** `CUSTOMERALTERNATEKEY`.

| Type | Name | Expression | Synonyms / notes |
| --- | --- | --- | --- |
| Fact | customer_sales | SALES_AMOUNT | Lifetime sales of one customer |
| Fact | customer_orders | ORDER_COUNT | Lifetime orders of one customer |
| Dimension | customer_key | CUSTOMERKEY | |
| Dimension | customer_number | CUSTOMERALTERNATEKEY | account number (`SYN26…` = synthetic) |
| Dimension | customer_name | CUSTOMER_NAME | name, customer |
| Dimension | gender | GENDER | M / F |
| Dimension | marital_status | MARITALSTATUS | M / S |
| Dimension | yearly_income | YEARLYINCOME | income, income band |
| Dimension | education | ENGLISHEDUCATION | |
| Dimension | occupation | ENGLISHOCCUPATION | |
| Dimension | city | CITY | |
| Dimension | state_province | STATEPROVINCENAME | state |
| Dimension | country | COUNTRY | |
| Dimension | customer_segment | CUSTOMER_SEGMENT | segment, value tier (High ≥ 5,000; Medium ≥ 1,000; Low) |
| Dimension | first_order_date | FIRST_ORDER_DATE | first purchase |
| Dimension | last_order_date | LAST_ORDER_DATE | last purchase |
| Dimension | first_order_year | YEAR(FIRST_ORDER_DATE) | acquisition year, cohort (derived) |
| Metric | customer_count | COUNT(CUSTOMERKEY) | number of customers |
| Metric | total_sales | SUM(SALES_AMOUNT) | revenue, lifetime value |
| Metric | total_gross_profit | SUM(GROSS_PROFIT) | profit |
| Metric | total_orders | SUM(ORDER_COUNT) | orders |
| Metric | total_units_bought | SUM(UNITS_BOUGHT) | units |
| Metric | avg_sales_per_customer | ROUND(AVG(SALES_AMOUNT), 2) | average customer value |
| Metric | avg_order_value | ROUND(DIV0(SUM(SALES_AMOUNT), SUM(ORDER_COUNT)), 2) | AOV |
| Metric | avg_orders_per_customer | ROUND(AVG(ORDER_COUNT), 2) | purchase frequency |

**AI instructions:** only internet customers who bought at least once are included; values are lifetime totals (use `SV_SALES_TREND` for yearly trends).

### 3.5 `SV_SALES_QUOTA`
**Base table:** `AGG_SALES_QUOTA_ATTAINMENT` (alias `quota`). **Grain:** `EMPLOYEEKEY, CALENDARYEAR, CALENDARQUARTER`.

| Type | Name | Expression | Synonyms / notes |
| --- | --- | --- | --- |
| Dimension | employee_key | EMPLOYEEKEY | |
| Dimension | sales_person | SALES_PERSON | sales rep, salesperson, employee |
| Dimension | job_title | TITLE | title |
| Dimension | territory | TERRITORY | region (NULL for managers) |
| Dimension | calendar_year | CALENDARYEAR | year |
| Dimension | calendar_quarter | CALENDARQUARTER | quarter |
| Metric | total_quota | SUM(QUOTA_AMOUNT) | quota, target |
| Metric | total_sales | SUM(SALES_AMOUNT) | actual sales |
| Metric | variance_to_quota | SUM(SALES_AMOUNT) − SUM(QUOTA_AMOUNT) | variance, gap to quota |
| Metric | quota_attainment_pct | ROUND(DIV0(SUM(SALES_AMOUNT), SUM(QUOTA_AMOUNT)) * 100, 2) | attainment, percent of quota |
| Metric | total_orders | SUM(ORDER_COUNT) | orders |
| Metric | sales_people_count | COUNT(DISTINCT EMPLOYEEKEY) | number of sales people |

**AI instructions:** compute attainment from summed sales and quota, never by averaging percentages; some quarters have sales but no quota.

### 3.6 `SV_INVENTORY`
**Base table:** `AGG_INVENTORY_MONTHLY` (alias `inventory`). **Grain:** `PRODUCTKEY, CALENDARYEAR, MONTHNUMBEROFYEAR`.

| Type | Name | Expression | Synonyms / notes |
| --- | --- | --- | --- |
| Dimension | calendar_year | CALENDARYEAR | year |
| Dimension | month_number | MONTHNUMBEROFYEAR | month number |
| Dimension | month_name | ENGLISHMONTHNAME | month |
| Dimension | product_key | PRODUCTKEY | |
| Dimension | product_number | PRODUCTALTERNATEKEY | SKU, product code |
| Dimension | product_name | ENGLISHPRODUCTNAME | product |
| Dimension | product_category | PRODUCT_CATEGORY | category |
| Dimension | product_subcategory | PRODUCT_SUBCATEGORY | subcategory |
| Metric | total_units_in | SUM(UNITS_IN) | received, produced |
| Metric | total_units_out | SUM(UNITS_OUT) | shipped |
| Metric | net_change | SUM(NET_CHANGE) | net movement |
| Metric | closing_balance | SUM(CLOSING_BALANCE) | stock on hand, month end balance |
| Metric | closing_stock_value | SUM(CLOSING_STOCK_VALUE) | stock value, inventory value |
| Metric | avg_unit_cost | ROUND(AVG(AVG_UNIT_COST), 4) | unit cost |
| Metric | movement_days | SUM(MOVEMENT_DAYS) | |
| Metric | products_with_movements | COUNT(DISTINCT PRODUCTKEY) | number of products |

**AI instructions:** `closing_balance` and `closing_stock_value` are point-in-time values, so always restrict to a single year and month before summing. Balances can be negative; this is a known data finding (see `ADVENTUREWORKS_REPORTING_Aggregations_Table.MD`, section 5.5).

---

## 4. How to query the semantic views

### 4.1 SQL with `SEMANTIC_VIEW(...)`
```sql
-- Monthly internet vs reseller sales in 2013
SELECT * FROM SEMANTIC_VIEW(
    ADVENTUREWORKS_REPORTING.SEMANTIC.SV_SALES_TREND
    DIMENSIONS monthly.month_number, monthly.channel
    METRICS monthly.total_sales, monthly.gross_margin_pct
    WHERE monthly.calendar_year = 2013)
ORDER BY month_number, channel;

-- Top bike subcategories by units in 2013
SELECT * FROM SEMANTIC_VIEW(
    ADVENTUREWORKS_REPORTING.SEMANTIC.SV_PRODUCT_SALES
    DIMENSIONS product_sales.product_subcategory
    METRICS product_sales.total_units_sold, product_sales.total_sales
    WHERE product_sales.calendar_year = 2013 AND product_sales.product_category = 'Bikes')
ORDER BY total_units_sold DESC;

-- Sales by territory group per year
SELECT * FROM SEMANTIC_VIEW(
    ADVENTUREWORKS_REPORTING.SEMANTIC.SV_TERRITORY_SALES
    DIMENSIONS territory_sales.calendar_year, territory_sales.territory_group
    METRICS territory_sales.total_sales)
ORDER BY calendar_year, territory_group;

-- Customer segments per country
SELECT * FROM SEMANTIC_VIEW(
    ADVENTUREWORKS_REPORTING.SEMANTIC.SV_CUSTOMER_ANALYTICS
    DIMENSIONS customers.country, customers.customer_segment
    METRICS customers.customer_count, customers.avg_sales_per_customer)
ORDER BY country, customer_segment;

-- Quota attainment per sales person in 2013
SELECT * FROM SEMANTIC_VIEW(
    ADVENTUREWORKS_REPORTING.SEMANTIC.SV_SALES_QUOTA
    DIMENSIONS quota.sales_person
    METRICS quota.total_quota, quota.total_sales, quota.quota_attainment_pct
    WHERE quota.calendar_year = 2013)
ORDER BY quota_attainment_pct DESC;

-- Closing stock value by category, December 2013
SELECT * FROM SEMANTIC_VIEW(
    ADVENTUREWORKS_REPORTING.SEMANTIC.SV_INVENTORY
    DIMENSIONS inventory.product_category
    METRICS inventory.closing_stock_value
    WHERE inventory.calendar_year = 2013 AND inventory.month_number = 12)
ORDER BY closing_stock_value DESC;
```

### 4.2 Natural language with Cortex Analyst
```powershell
cortex analyst query "How many customers are in each customer segment?" --view=ADVENTUREWORKS_REPORTING.SEMANTIC.SV_CUSTOMER_ANALYTICS
```
The views can also be added as tools to a Cortex Agent or Snowflake Intelligence.

### 4.3 Inspecting the definitions
```sql
SHOW SEMANTIC VIEWS IN SCHEMA ADVENTUREWORKS_REPORTING.SEMANTIC;
DESCRIBE SEMANTIC VIEW ADVENTUREWORKS_REPORTING.SEMANTIC.SV_SALES_TREND;
SHOW SEMANTIC DIMENSIONS IN ADVENTUREWORKS_REPORTING.SEMANTIC.SV_CUSTOMER_ANALYTICS;
SHOW SEMANTIC METRICS    IN ADVENTUREWORKS_REPORTING.SEMANTIC.SV_CUSTOMER_ANALYTICS;
SHOW SEMANTIC FACTS      IN ADVENTUREWORKS_REPORTING.SEMANTIC.SV_CUSTOMER_ANALYTICS;
SELECT GET_DDL('SEMANTIC_VIEW', 'ADVENTUREWORKS_REPORTING.SEMANTIC.SV_INVENTORY');
```

---

## 5. Tests

Run: `.\venv\Scripts\python.exe test_reporting_semantic_views.py` (exit code 0 = all passed).

### 5.1 Structure tests (6)
These check that each view exists (`SHOW SEMANTIC VIEWS`) and exposes exactly the expected number of dimensions, metrics and facts (`SHOW SEMANTIC DIMENSIONS / METRICS / FACTS`).

| View | Expected (dims / metrics / facts) | Result |
| --- | --- | --- |
| SV_SALES_TREND | 4 / 11 / 0 | PASS |
| SV_PRODUCT_SALES | 4 / 6 / 0 | PASS |
| SV_TERRITORY_SALES | 6 / 6 / 0 | PASS |
| SV_CUSTOMER_ANALYTICS | 15 / 8 / 2 | PASS |
| SV_SALES_QUOTA | 6 / 6 / 0 | PASS |
| SV_INVENTORY | 8 / 8 / 0 | PASS |

### 5.2 Result-equivalence tests (14)
Each test runs a query through the semantic view, and the same question as plain SQL directly on the reporting table. The two result sets must be **identical**: every row and value, rounded to 2 decimals and compared order-independently. These tests cover grand totals, grouping by one or two dimensions, `WHERE` filters, ratio metrics, a derived dimension and point-in-time inventory metrics.

| # | Test | Semantic view query (abridged) | Rows | Result |
| --- | --- | --- | --- | --- |
| 1 | Sales, profit, margin by channel and year | SV_SALES_TREND: DIMENSIONS calendar_year, channel; METRICS total_sales, total_gross_profit, gross_margin_pct | 10 | PASS |
| 2 | 2013 monthly orders and AOV (filtered) | SV_SALES_TREND: month_number; total_orders, avg_order_value; WHERE calendar_year = 2013 | 12 | PASS |
| 3 | Grand totals (no dimensions) | SV_SALES_TREND: total_sales, total_units_sold, total_tax, total_freight, total_discount | 1 | PASS |
| 4 | Sales and margin by category | SV_PRODUCT_SALES: product_category; total_sales, gross_margin_pct | 6 | PASS |
| 5 | 2013 Bikes subcategories by channel | SV_PRODUCT_SALES: product_subcategory, channel; total_units_sold, total_sales; WHERE year = 2013 AND category = 'Bikes' | 6 | PASS |
| 6 | Sales by territory group and year | SV_TERRITORY_SALES: territory_group, calendar_year; total_sales, total_orders | 15 | PASS |
| 7 | 2013 Q4 regions, margin and AOV | SV_TERRITORY_SALES: region; gross_margin_pct, avg_order_value; WHERE year = 2013 AND quarter = 4 | 10 | PASS |
| 8 | Customers and value by segment | SV_CUSTOMER_ANALYTICS: customer_segment; customer_count, total_sales, avg_sales_per_customer | 3 | PASS |
| 9 | Country × income band, orders per customer | SV_CUSTOMER_ANALYTICS: country, yearly_income; customer_count, avg_orders_per_customer | 30 | PASS |
| 10 | Acquisition cohort (derived dimension) | SV_CUSTOMER_ANALYTICS: first_order_year; customer_count, total_sales | 5 | PASS |
| 11 | Yearly quota attainment (sum-based) | SV_SALES_QUOTA: calendar_year; total_quota, total_sales, variance_to_quota, quota_attainment_pct | 5 | PASS |
| 12 | 2013 attainment per sales person | SV_SALES_QUOTA: sales_person; quota_attainment_pct, total_orders; WHERE year = 2013 | 17 | PASS |
| 13 | Units in/out by category and year | SV_INVENTORY: product_category, calendar_year; total_units_in, total_units_out, net_change | 26 | PASS |
| 14 | Dec 2013 closing stock by category | SV_INVENTORY: product_category; closing_balance, closing_stock_value, products_with_movements; WHERE year = 2013 AND month = 12 | 5 | PASS |

**Total: 20 / 20 passed.**

Example of one test pair (#11):
```sql
-- semantic view
SELECT * FROM SEMANTIC_VIEW(ADVENTUREWORKS_REPORTING.SEMANTIC.SV_SALES_QUOTA
    DIMENSIONS quota.calendar_year
    METRICS quota.total_quota, quota.total_sales, quota.variance_to_quota, quota.quota_attainment_pct);
-- reference (must return the same rows)
SELECT CALENDARYEAR, SUM(QUOTA_AMOUNT), SUM(SALES_AMOUNT), SUM(SALES_AMOUNT) - SUM(QUOTA_AMOUNT),
       ROUND(DIV0(SUM(SALES_AMOUNT), SUM(QUOTA_AMOUNT)) * 100, 2)
FROM ADVENTUREWORKS_REPORTING.DBO.AGG_SALES_QUOTA_ATTAINMENT GROUP BY 1;
```

### 5.3 Cortex Analyst natural-language tests (3)

| Question | View | Generated SQL (abridged) | Answer | Result |
| --- | --- | --- | --- | --- |
| How many customers are in each customer segment? | SV_CUSTOMER_ANALYTICS | DIMENSIONS customer_segment METRICS customer_count | Low 8,146 · Medium 6,710 · High 3,977 | Correct |
| What were total internet and reseller sales in 2013? | SV_SALES_TREND | METRICS total_sales DIMENSIONS channel WHERE calendar_year = 2013 | Reseller $32,890,351.74 · Internet $10,732,127.34 | Correct |
| Which sales person had the highest quota attainment in 2013? | SV_SALES_QUOTA | METRICS quota_attainment_pct DIMENSIONS sales_person WHERE calendar_year = 2013 ORDER BY … DESC LIMIT 1 | David Campbell, 88.85% | Correct (uses the sum-based attainment metric, as instructed). An earlier version of this document said "Jae Pak, 80.72%"; that came from a wrongly sorted verification query, not from Cortex Analyst |

The segment counts (3,977 + 6,710 + 8,146 = 18,833) equal the row count of `AGG_CUSTOMER_SALES_SUMMARY`.

---

## 6. Steps performed

1. **Checked the current `CREATE SEMANTIC VIEW` syntax** in the Snowflake docs: TABLES (with PRIMARY KEY / UNIQUE / SYNONYMS / COMMENT), FACTS, DIMENSIONS, METRICS, COMMENT and AI_SQL_GENERATION. Clause order matters (facts before dimensions before metrics).
2. **Designed one view per reporting table**, using each table's grain as the primary key, business-friendly names and synonyms, ratio metrics recomputed from sums, and AI instructions for each table's pitfalls (synthetic 2026 data, point-in-time balances, sum-based attainment, lifetime customer values).
3. **Wrote `create_reporting_semantic_views.sql`**, which creates the `SEMANTIC` schema and the six `CREATE OR REPLACE SEMANTIC VIEW` statements. All six views were created successfully on the first run.
4. **Wrote `test_reporting_semantic_views.py`** with 6 structure tests and 14 result-equivalence tests (semantic view vs direct SQL). **20 / 20 passed.**
5. **Tested with Cortex Analyst** using three natural-language questions. Each generated query used the right dimension, metric and filter, and returned the correct answer.

---

## 7. How to rebuild and re-test

```powershell
cd <PROJECT_ROOT>
# 1. (if the reporting tables changed) rebuild tables + DMFs
.\venv\Scripts\python.exe run_reporting_dq.py
# 2. create / replace the semantic views (or run the .sql file in VS Code / Snowsight)
.\venv\Scripts\python.exe -c "from snowflake.snowpark import Session; s=Session.builder.config('connection_name','<SNOWFLAKE_CONNECTION_NAME>').create(); s.connection.execute_string(open('create_reporting_semantic_views.sql',encoding='utf-8').read(), remove_comments=True)"
# 3. run the tests
.\venv\Scripts\python.exe test_reporting_semantic_views.py
```

- **Rebuild order:** the semantic views reference the reporting tables by name. If the tables are rebuilt with `CREATE OR REPLACE`, recreate the views too (step 2) to be safe.
- **Changing a view:** if you add or remove a dimension, metric or fact, update the expected counts in `STRUCTURE` in the test script.

---

## 8. Notes and limitations

- **Single-table views:** each view covers one reporting table, so a view cannot combine, for example, customer demographics with monthly trends. For cross-grain questions, query the DW star schema or build a multi-table semantic view on `ADVENTUREWORKS_DW`.
- **Synthetic 2026 data** appears in every view (for example the "Unknown" product category, synthetic customers `SYN26…` and the negative 2026 reseller margin). Filter `calendar_year <> 2026` for real-only analysis.
- **Inventory closing metrics** are only meaningful within one month (see the view's AI instructions). Balances can be negative; this is a known data finding.
- **`order_line_orders` in SV_PRODUCT_SALES** double-counts orders that contain several categories. Use SV_SALES_TREND for true order counts.
- **No verified queries (AI_VERIFIED_QUERIES)** have been added yet. The questions in section 5.3 are good candidates for adding.

---

## 9. Related files

| File | Purpose |
| --- | --- |
| `create_reporting_semantic_views.sql` | Creates the `SEMANTIC` schema and the 6 semantic views |
| `test_reporting_semantic_views.py` | 20 automated tests (structure + semantic view vs SQL equivalence) |
| `create_adventureworks_reporting.sql` | Builds the 6 reporting tables the views sit on |
| `reporting_data_quality_dmfs.sql` / `run_reporting_dq.py` | Data quality checks and DMFs on the reporting tables |
| `ADVENTUREWORKS_REPORTING_Aggregations_Table.MD` | Documentation of the reporting tables |
