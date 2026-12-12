-- =====================================================================================
-- Semantic views on ADVENTUREWORKS_REPORTING.DBO (one per aggregated reporting table)
-- Schema: ADVENTUREWORKS_REPORTING.SEMANTIC
-- Re-runnable: CREATE OR REPLACE. Run after create_adventureworks_reporting.sql.
-- Note: 2026 rows are SYNTHETIC test data (see 2026_Data_Load.MD).
-- =====================================================================================
USE ROLE ACCOUNTADMIN;
USE WAREHOUSE COMPUTE_WH;
CREATE SCHEMA IF NOT EXISTS ADVENTUREWORKS_REPORTING.SEMANTIC;

-- -------------------------------------------------------------------------------------
-- 1. SV_SALES_TREND: monthly sales by channel
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE SEMANTIC VIEW ADVENTUREWORKS_REPORTING.SEMANTIC.SV_SALES_TREND
  TABLES (
    monthly AS ADVENTUREWORKS_REPORTING.DBO.AGG_SALES_MONTHLY_BY_CHANNEL
      PRIMARY KEY (CALENDARYEAR, MONTHNUMBEROFYEAR, CHANNEL)
      WITH SYNONYMS ('monthly sales', 'sales trend')
      COMMENT = 'Monthly sales, cost, profit, discount, tax and freight by sales channel'
  )
  DIMENSIONS (
    monthly.calendar_year AS CALENDARYEAR WITH SYNONYMS ('year') COMMENT = 'Calendar year of the order date',
    monthly.month_number AS MONTHNUMBEROFYEAR WITH SYNONYMS ('month number') COMMENT = 'Month 1-12',
    monthly.month_name AS ENGLISHMONTHNAME WITH SYNONYMS ('month') COMMENT = 'Month name, e.g. January',
    monthly.channel AS CHANNEL WITH SYNONYMS ('sales channel') COMMENT = 'Internet (online customers) or Reseller (stores)'
  )
  METRICS (
    monthly.total_sales AS SUM(SALES_AMOUNT) WITH SYNONYMS ('revenue', 'sales', 'sales amount') COMMENT = 'Sales amount after discount',
    monthly.total_product_cost AS SUM(PRODUCT_COST) WITH SYNONYMS ('cost', 'COGS') COMMENT = 'Standard product cost of the units sold',
    monthly.total_gross_profit AS SUM(GROSS_PROFIT) WITH SYNONYMS ('profit', 'gross profit') COMMENT = 'Sales minus product cost',
    monthly.gross_margin_pct AS ROUND(DIV0(SUM(GROSS_PROFIT), SUM(SALES_AMOUNT)) * 100, 2) WITH SYNONYMS ('margin', 'margin %') COMMENT = 'Gross profit / sales x 100',
    monthly.total_orders AS SUM(ORDER_COUNT) WITH SYNONYMS ('orders', 'number of orders') COMMENT = 'Distinct sales orders',
    monthly.total_order_lines AS SUM(ORDER_LINES) COMMENT = 'Order lines',
    monthly.total_units_sold AS SUM(UNITS_SOLD) WITH SYNONYMS ('quantity', 'units') COMMENT = 'Units sold',
    monthly.total_discount AS SUM(DISCOUNT_AMOUNT) WITH SYNONYMS ('discounts') COMMENT = 'Discount given',
    monthly.total_tax AS SUM(TAX_AMOUNT) WITH SYNONYMS ('tax') COMMENT = 'Tax amount',
    monthly.total_freight AS SUM(FREIGHT_AMOUNT) WITH SYNONYMS ('shipping', 'freight') COMMENT = 'Freight amount',
    monthly.avg_order_value AS ROUND(DIV0(SUM(SALES_AMOUNT), SUM(ORDER_COUNT)), 2) WITH SYNONYMS ('AOV', 'average order value') COMMENT = 'Sales / orders'
  )
  COMMENT = 'AdventureWorks monthly sales trend by channel (Internet vs Reseller), 2011-2014 plus synthetic 2026'
  AI_SQL_GENERATION 'Years 2011-2014 are real AdventureWorks data; 2026 is synthetic test data - mention this when 2026 is included. Sort time series by calendar_year then month_number. Round money to 2 decimals.';

-- -------------------------------------------------------------------------------------
-- 2. SV_PRODUCT_SALES: yearly sales by product category / subcategory
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE SEMANTIC VIEW ADVENTUREWORKS_REPORTING.SEMANTIC.SV_PRODUCT_SALES
  TABLES (
    product_sales AS ADVENTUREWORKS_REPORTING.DBO.AGG_SALES_BY_PRODUCT_CATEGORY_YEAR
      PRIMARY KEY (CALENDARYEAR, PRODUCT_CATEGORY, PRODUCT_SUBCATEGORY, CHANNEL)
      WITH SYNONYMS ('product mix', 'category sales')
      COMMENT = 'Yearly sales and profit by product category, subcategory and channel'
  )
  DIMENSIONS (
    product_sales.calendar_year AS CALENDARYEAR WITH SYNONYMS ('year'),
    product_sales.product_category AS PRODUCT_CATEGORY WITH SYNONYMS ('category') COMMENT = 'Bikes, Components, Clothing, Accessories (Unknown = product without subcategory)',
    product_sales.product_subcategory AS PRODUCT_SUBCATEGORY WITH SYNONYMS ('subcategory') COMMENT = 'e.g. Mountain Bikes, Road Bikes, Helmets',
    product_sales.channel AS CHANNEL WITH SYNONYMS ('sales channel') COMMENT = 'Internet or Reseller'
  )
  METRICS (
    product_sales.total_sales AS SUM(SALES_AMOUNT) WITH SYNONYMS ('revenue', 'sales'),
    product_sales.total_product_cost AS SUM(PRODUCT_COST) WITH SYNONYMS ('cost'),
    product_sales.total_gross_profit AS SUM(GROSS_PROFIT) WITH SYNONYMS ('profit'),
    product_sales.gross_margin_pct AS ROUND(DIV0(SUM(GROSS_PROFIT), SUM(SALES_AMOUNT)) * 100, 2) WITH SYNONYMS ('margin'),
    product_sales.total_units_sold AS SUM(UNITS_SOLD) WITH SYNONYMS ('units', 'quantity'),
    product_sales.order_line_orders AS SUM(ORDER_COUNT) COMMENT = 'Orders per category row; an order with several categories is counted once per category'
  )
  COMMENT = 'AdventureWorks product category performance by year and channel'
  AI_SQL_GENERATION 'Years 2011-2014 are real data; 2026 is synthetic. order_line_orders double-counts orders that span categories - prefer total_sales and total_units_sold for comparisons.';

-- -------------------------------------------------------------------------------------
-- 3. SV_TERRITORY_SALES: quarterly sales by sales territory
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE SEMANTIC VIEW ADVENTUREWORKS_REPORTING.SEMANTIC.SV_TERRITORY_SALES
  TABLES (
    territory_sales AS ADVENTUREWORKS_REPORTING.DBO.AGG_SALES_BY_TERRITORY_QUARTER
      PRIMARY KEY (CALENDARYEAR, CALENDARQUARTER, SALESTERRITORYGROUP, SALESTERRITORYCOUNTRY, SALESTERRITORYREGION, CHANNEL)
      WITH SYNONYMS ('regional sales', 'territory performance')
      COMMENT = 'Quarterly sales by territory group, country, region and channel'
  )
  DIMENSIONS (
    territory_sales.calendar_year AS CALENDARYEAR WITH SYNONYMS ('year'),
    territory_sales.calendar_quarter AS CALENDARQUARTER WITH SYNONYMS ('quarter', 'qtr') COMMENT = 'Quarter 1-4',
    territory_sales.territory_group AS SALESTERRITORYGROUP WITH SYNONYMS ('continent', 'group') COMMENT = 'North America, Europe, Pacific',
    territory_sales.country AS SALESTERRITORYCOUNTRY WITH SYNONYMS ('nation'),
    territory_sales.region AS SALESTERRITORYREGION WITH SYNONYMS ('territory', 'sales territory') COMMENT = 'e.g. Northwest, Canada, France',
    territory_sales.channel AS CHANNEL WITH SYNONYMS ('sales channel')
  )
  METRICS (
    territory_sales.total_sales AS SUM(SALES_AMOUNT) WITH SYNONYMS ('revenue', 'sales'),
    territory_sales.total_gross_profit AS SUM(GROSS_PROFIT) WITH SYNONYMS ('profit'),
    territory_sales.gross_margin_pct AS ROUND(DIV0(SUM(GROSS_PROFIT), SUM(SALES_AMOUNT)) * 100, 2) WITH SYNONYMS ('margin'),
    territory_sales.total_orders AS SUM(ORDER_COUNT) WITH SYNONYMS ('orders'),
    territory_sales.total_units_sold AS SUM(UNITS_SOLD) WITH SYNONYMS ('units'),
    territory_sales.avg_order_value AS ROUND(DIV0(SUM(SALES_AMOUNT), SUM(ORDER_COUNT)), 2) WITH SYNONYMS ('AOV')
  )
  COMMENT = 'AdventureWorks sales by territory and quarter'
  AI_SQL_GENERATION 'Years 2011-2014 are real data; 2026 is synthetic. Sort by calendar_year, calendar_quarter.';

-- -------------------------------------------------------------------------------------
-- 4. SV_CUSTOMER_ANALYTICS: one row per internet customer
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE SEMANTIC VIEW ADVENTUREWORKS_REPORTING.SEMANTIC.SV_CUSTOMER_ANALYTICS
  TABLES (
    customers AS ADVENTUREWORKS_REPORTING.DBO.AGG_CUSTOMER_SALES_SUMMARY
      PRIMARY KEY (CUSTOMERKEY)
      UNIQUE (CUSTOMERALTERNATEKEY)
      WITH SYNONYMS ('customer summary', 'customer lifetime value')
      COMMENT = 'Lifetime internet sales, demographics and segment per customer'
  )
  FACTS (
    customers.customer_sales AS SALES_AMOUNT COMMENT = 'Lifetime sales of one customer',
    customers.customer_orders AS ORDER_COUNT COMMENT = 'Lifetime orders of one customer'
  )
  DIMENSIONS (
    customers.customer_key AS CUSTOMERKEY,
    customers.customer_number AS CUSTOMERALTERNATEKEY WITH SYNONYMS ('account number') COMMENT = 'e.g. AW00011000; SYN26... = synthetic 2026 customer',
    customers.customer_name AS CUSTOMER_NAME WITH SYNONYMS ('name', 'customer'),
    customers.gender AS GENDER COMMENT = 'M or F',
    customers.marital_status AS MARITALSTATUS COMMENT = 'M = married, S = single',
    customers.yearly_income AS YEARLYINCOME WITH SYNONYMS ('income', 'income band') COMMENT = 'Income band, e.g. 25001-50000',
    customers.education AS ENGLISHEDUCATION,
    customers.occupation AS ENGLISHOCCUPATION,
    customers.city AS CITY,
    customers.state_province AS STATEPROVINCENAME WITH SYNONYMS ('state'),
    customers.country AS COUNTRY,
    customers.customer_segment AS CUSTOMER_SEGMENT WITH SYNONYMS ('segment', 'value tier') COMMENT = 'High (>= 5,000 lifetime sales), Medium (>= 1,000), Low',
    customers.first_order_date AS FIRST_ORDER_DATE WITH SYNONYMS ('first purchase'),
    customers.last_order_date AS LAST_ORDER_DATE WITH SYNONYMS ('last purchase', 'most recent order'),
    customers.first_order_year AS YEAR(FIRST_ORDER_DATE) WITH SYNONYMS ('acquisition year', 'cohort')
  )
  METRICS (
    customers.customer_count AS COUNT(CUSTOMERKEY) WITH SYNONYMS ('number of customers', 'customers'),
    customers.total_sales AS SUM(SALES_AMOUNT) WITH SYNONYMS ('revenue', 'sales', 'lifetime value'),
    customers.total_gross_profit AS SUM(GROSS_PROFIT) WITH SYNONYMS ('profit'),
    customers.total_orders AS SUM(ORDER_COUNT) WITH SYNONYMS ('orders'),
    customers.total_units_bought AS SUM(UNITS_BOUGHT) WITH SYNONYMS ('units'),
    customers.avg_sales_per_customer AS ROUND(AVG(SALES_AMOUNT), 2) WITH SYNONYMS ('average customer value', 'average lifetime value'),
    customers.avg_order_value AS ROUND(DIV0(SUM(SALES_AMOUNT), SUM(ORDER_COUNT)), 2) WITH SYNONYMS ('AOV'),
    customers.avg_orders_per_customer AS ROUND(AVG(ORDER_COUNT), 2) WITH SYNONYMS ('purchase frequency')
  )
  COMMENT = 'AdventureWorks internet customer analytics: demographics, value and segments'
  AI_SQL_GENERATION 'Only internet customers who bought at least once are included. Values are lifetime totals, not per year - for yearly trends use SV_SALES_TREND. Customer numbers starting with SYN26 are synthetic 2026 customers.';

-- -------------------------------------------------------------------------------------
-- 5. SV_SALES_QUOTA: sales person quota attainment by quarter
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE SEMANTIC VIEW ADVENTUREWORKS_REPORTING.SEMANTIC.SV_SALES_QUOTA
  TABLES (
    quota AS ADVENTUREWORKS_REPORTING.DBO.AGG_SALES_QUOTA_ATTAINMENT
      PRIMARY KEY (EMPLOYEEKEY, CALENDARYEAR, CALENDARQUARTER)
      WITH SYNONYMS ('quota attainment', 'sales targets')
      COMMENT = 'Reseller sales vs quota per sales person and quarter'
  )
  DIMENSIONS (
    quota.employee_key AS EMPLOYEEKEY,
    quota.sales_person AS SALES_PERSON WITH SYNONYMS ('sales rep', 'salesperson', 'employee'),
    quota.job_title AS TITLE WITH SYNONYMS ('title'),
    quota.territory AS TERRITORY WITH SYNONYMS ('region') COMMENT = 'Sales person territory; NULL for managers without a territory',
    quota.calendar_year AS CALENDARYEAR WITH SYNONYMS ('year'),
    quota.calendar_quarter AS CALENDARQUARTER WITH SYNONYMS ('quarter')
  )
  METRICS (
    quota.total_quota AS SUM(QUOTA_AMOUNT) WITH SYNONYMS ('quota', 'target'),
    quota.total_sales AS SUM(SALES_AMOUNT) WITH SYNONYMS ('actual sales', 'sales'),
    quota.variance_to_quota AS SUM(SALES_AMOUNT) - SUM(QUOTA_AMOUNT) WITH SYNONYMS ('variance', 'gap to quota') COMMENT = 'Positive = above quota',
    quota.quota_attainment_pct AS ROUND(DIV0(SUM(SALES_AMOUNT), SUM(QUOTA_AMOUNT)) * 100, 2) WITH SYNONYMS ('attainment', 'percent of quota') COMMENT = 'Sales / quota x 100 (0 when there is no quota)',
    quota.total_orders AS SUM(ORDER_COUNT) WITH SYNONYMS ('orders'),
    quota.sales_people_count AS COUNT(DISTINCT EMPLOYEEKEY) WITH SYNONYMS ('number of sales people')
  )
  COMMENT = 'AdventureWorks sales person quota attainment (reseller channel)'
  AI_SQL_GENERATION 'Attainment must be computed from summed sales and summed quota (quota_attainment_pct), never by averaging row percentages. Some quarters have sales but no quota. 2026 is synthetic.';

-- -------------------------------------------------------------------------------------
-- 6. SV_INVENTORY: monthly stock movements per product
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE SEMANTIC VIEW ADVENTUREWORKS_REPORTING.SEMANTIC.SV_INVENTORY
  TABLES (
    inventory AS ADVENTUREWORKS_REPORTING.DBO.AGG_INVENTORY_MONTHLY
      PRIMARY KEY (PRODUCTKEY, CALENDARYEAR, MONTHNUMBEROFYEAR)
      WITH SYNONYMS ('stock', 'inventory movements')
      COMMENT = 'Monthly units in/out and month-end balance per product'
  )
  DIMENSIONS (
    inventory.calendar_year AS CALENDARYEAR WITH SYNONYMS ('year'),
    inventory.month_number AS MONTHNUMBEROFYEAR WITH SYNONYMS ('month number'),
    inventory.month_name AS ENGLISHMONTHNAME WITH SYNONYMS ('month'),
    inventory.product_key AS PRODUCTKEY,
    inventory.product_number AS PRODUCTALTERNATEKEY WITH SYNONYMS ('SKU', 'product code'),
    inventory.product_name AS ENGLISHPRODUCTNAME WITH SYNONYMS ('product'),
    inventory.product_category AS PRODUCT_CATEGORY WITH SYNONYMS ('category'),
    inventory.product_subcategory AS PRODUCT_SUBCATEGORY WITH SYNONYMS ('subcategory')
  )
  METRICS (
    inventory.total_units_in AS SUM(UNITS_IN) WITH SYNONYMS ('received', 'produced', 'units in'),
    inventory.total_units_out AS SUM(UNITS_OUT) WITH SYNONYMS ('shipped', 'units out'),
    inventory.net_change AS SUM(NET_CHANGE) WITH SYNONYMS ('net movement'),
    inventory.closing_balance AS SUM(CLOSING_BALANCE) WITH SYNONYMS ('stock on hand', 'month end balance') COMMENT = 'Month-end running balance; only meaningful within a single month',
    inventory.closing_stock_value AS SUM(CLOSING_STOCK_VALUE) WITH SYNONYMS ('stock value', 'inventory value'),
    inventory.avg_unit_cost AS ROUND(AVG(AVG_UNIT_COST), 4) WITH SYNONYMS ('unit cost'),
    inventory.movement_days AS SUM(MOVEMENT_DAYS) COMMENT = 'Days with at least one movement',
    inventory.products_with_movements AS COUNT(DISTINCT PRODUCTKEY) WITH SYNONYMS ('number of products')
  )
  COMMENT = 'AdventureWorks monthly inventory movements and month-end stock'
  AI_SQL_GENERATION 'closing_balance and closing_stock_value are point-in-time: always filter or group by a single calendar_year AND month_number before summing them; never add them across months. Balances are derived from transactions and can be negative (known data finding). 2026 is synthetic.';
