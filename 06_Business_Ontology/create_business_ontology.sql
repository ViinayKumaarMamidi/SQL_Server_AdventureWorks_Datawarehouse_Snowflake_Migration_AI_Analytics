-- =====================================================================================
-- AdventureWorks_Snowflake_Business_Ontology
-- Governed business-meaning layer over the 6 semantic views in ADVENTUREWORKS_REPORTING.SEMANTIC.
-- Modelled on Snowflake Business Ontology: CONCEPTS (term / metric / entity / dimension / policy),
-- typed RELATIONSHIPS (standard types) and REPRESENTATIONS (bindings to semantic view elements).
-- Exposed to Cortex through the Cortex Search service ADVENTUREWORKS_SNOWFLAKE_BUSINESS_ONTOLOGY.
-- Re-runnable.
-- =====================================================================================
USE ROLE ACCOUNTADMIN;
USE WAREHOUSE COMPUTE_WH;
CREATE SCHEMA IF NOT EXISTS ADVENTUREWORKS_REPORTING.ONTOLOGY;
USE SCHEMA ADVENTUREWORKS_REPORTING.ONTOLOGY;

-- 1. Concepts (nodes) -------------------------------------------------------------------
CREATE OR REPLACE TABLE ONTOLOGY_CONCEPTS (
    CONCEPT_ID   VARCHAR NOT NULL PRIMARY KEY,
    CONCEPT_NAME VARCHAR NOT NULL,
    KIND         VARCHAR NOT NULL,      -- TERM | METRIC | ENTITY | DIMENSION | POLICY
    DOMAIN       VARCHAR NOT NULL,      -- Sales | Customer | Workforce | Inventory | Governance
    DEFINITION   VARCHAR NOT NULL,
    FORMULA      VARCHAR,               -- for metrics
    SYNONYMS     ARRAY,
    STATUS       VARCHAR NOT NULL DEFAULT 'APPROVED',
    OWNER        VARCHAR DEFAULT 'AdventureWorks Data Stewards'
);

INSERT INTO ONTOLOGY_CONCEPTS (CONCEPT_ID, CONCEPT_NAME, KIND, DOMAIN, DEFINITION, FORMULA, SYNONYMS)
SELECT column1, column2, column3, column4, column5, column6, SPLIT(column7, '|') FROM VALUES
-- entities
('ENT_SALES_ORDER','Sales Order','ENTITY','Sales','A customer or reseller order identified by a sales order number. One order has one or more order lines.',NULL,'order|purchase'),
('ENT_ORDER_LINE','Order Line','ENTITY','Sales','One product line on a sales order, with quantity, unit price, discount and line total.',NULL,'line item|order detail'),
('ENT_CUSTOMER','Customer','ENTITY','Customer','An individual who buys through the AdventureWorks website (Internet channel). Resellers are not customers in this ontology.',NULL,'buyer|internet customer|shopper'),
('ENT_RESELLER','Reseller','ENTITY','Sales','A store that buys AdventureWorks products to resell (Reseller channel).',NULL,'store|dealer|retailer'),
('ENT_PRODUCT','Product','ENTITY','Inventory','A product sold or stocked by AdventureWorks, identified by its product number (SKU).',NULL,'item|SKU'),
('ENT_SALES_PERSON','Sales Person','ENTITY','Workforce','An employee who sells to resellers and carries a quarterly sales quota.',NULL,'sales rep|salesperson|account manager'),
('ENT_SALES_TERRITORY','Sales Territory','ENTITY','Sales','A geographic sales region (e.g. Northwest, France) grouped into North America, Europe and Pacific.',NULL,'territory|sales region'),
-- dimensions
('DIM_SALES_CHANNEL','Sales Channel','DIMENSION','Sales','How an order was placed: Internet (online customers) or Reseller (stores).',NULL,'channel'),
('DIM_CALENDAR','Calendar Period','DIMENSION','Sales','Calendar year, quarter and month of the order or movement date. AdventureWorks fiscal year starts 1 July but reporting uses calendar periods.',NULL,'year|quarter|month|period'),
('DIM_PRODUCT_CATEGORY','Product Category','DIMENSION','Inventory','Top level of the product hierarchy: Bikes, Components, Clothing, Accessories. Unknown = product without a subcategory.',NULL,'category'),
('DIM_PRODUCT_SUBCATEGORY','Product Subcategory','DIMENSION','Inventory','Second level of the product hierarchy, e.g. Mountain Bikes, Road Bikes, Helmets.',NULL,'subcategory'),
('DIM_CUSTOMER_SEGMENT','Customer Segment','DIMENSION','Customer','Value tier of a customer by lifetime internet sales: High >= 5,000; Medium >= 1,000; Low otherwise.',NULL,'segment|value tier'),
('DIM_CUSTOMER_GEOGRAPHY','Customer Geography','DIMENSION','Customer','Country, state/province and city of a customer.',NULL,'country|location|region of customer'),
('DIM_INCOME_BAND','Income Band','DIMENSION','Customer','Self-reported yearly income band of a customer, e.g. 25001-50000.',NULL,'yearly income|income'),
('DIM_ACQUISITION_COHORT','Acquisition Cohort','DIMENSION','Customer','Calendar year of a customer''s first order.',NULL,'cohort|first purchase year'),
-- identifiers
('TRM_SALES_ORDER_NUMBER','Sales Order Number','TERM','Sales','Business identifier of a sales order, e.g. SO43697. SO26... = synthetic 2026 order.',NULL,'order number'),
('TRM_CUSTOMER_NUMBER','Customer Number','TERM','Customer','Business identifier of a customer, e.g. AW00011000. SYN26... = synthetic 2026 customer.',NULL,'account number|customer id'),
('TRM_PRODUCT_NUMBER','Product Number','TERM','Inventory','Business identifier of a product, e.g. BK-M82B-38.',NULL,'SKU|product code'),
-- metrics
('MET_SALES_AMOUNT','Sales Amount','METRIC','Sales','Revenue after discount: quantity x unit price minus discount, summed over order lines. Excludes tax and freight.','SUM(order quantity * unit price - discount)','revenue|sales|net sales|turnover'),
('MET_PRODUCT_COST','Product Cost','METRIC','Sales','Standard cost of the units sold, using the cost effective on the order date.','SUM(standard cost * quantity)','cost|COGS|cost of goods sold'),
('MET_GROSS_PROFIT','Gross Profit','METRIC','Sales','Sales Amount minus Product Cost.','Sales Amount - Product Cost','profit|margin amount'),
('MET_GROSS_MARGIN_PCT','Gross Margin %','METRIC','Sales','Gross Profit as a percentage of Sales Amount, always computed from totals (never averaged).','SUM(Gross Profit) / SUM(Sales Amount) x 100','margin|margin %|GM%'),
('MET_ORDER_COUNT','Order Count','METRIC','Sales','Number of distinct sales orders.','COUNT(DISTINCT sales order number)','orders|number of orders'),
('MET_UNITS_SOLD','Units Sold','METRIC','Sales','Number of product units on order lines.','SUM(order quantity)','quantity|units'),
('MET_AVG_ORDER_VALUE','Average Order Value','METRIC','Sales','Sales Amount per order.','SUM(Sales Amount) / SUM(Order Count)','AOV|basket size'),
('MET_DISCOUNT','Discount Amount','METRIC','Sales','Discount given on order lines.','SUM(extended amount * discount %)','discounts|promotion discount'),
('MET_CUSTOMER_COUNT','Customer Count','METRIC','Customer','Number of distinct internet customers with at least one order.','COUNT(customer)','number of customers|customers'),
('MET_CUSTOMER_LIFETIME_VALUE','Customer Lifetime Value','METRIC','Customer','Total internet Sales Amount of a customer across all orders.','SUM(Sales Amount) per customer','lifetime value|CLV|LTV'),
('MET_SALES_QUOTA','Sales Quota','METRIC','Workforce','Quarterly sales target assigned to a sales person.','SUM(quota amount)','quota|target'),
('MET_QUOTA_ATTAINMENT_PCT','Quota Attainment %','METRIC','Workforce','Reseller Sales Amount of a sales person as a percentage of their quota, computed from totals.','SUM(Sales Amount) / SUM(Sales Quota) x 100','attainment|percent of quota'),
('MET_UNITS_IN','Units In','METRIC','Inventory','Units received (purchase orders) or produced (work orders).','SUM(units in)','received|produced'),
('MET_UNITS_OUT','Units Out','METRIC','Inventory','Units shipped to sales orders.','SUM(units out)','shipped'),
('MET_CLOSING_BALANCE','Closing Stock Balance','METRIC','Inventory','Running stock balance on the last movement day of a month. Point-in-time: never add across months.','running SUM(units in - units out)','stock on hand|month end balance'),
('MET_CLOSING_STOCK_VALUE','Closing Stock Value','METRIC','Inventory','Closing Stock Balance x average unit cost of the month (an estimate, not an accounting valuation).','Closing Balance x avg unit cost','inventory value|stock value'),
-- policies
('POL_SYNTHETIC_2026','Synthetic 2026 Data Policy','POLICY','Governance','Data for calendar year 2026 is synthetic test data generated for development. It must be labelled as synthetic in every answer and must not be presented as real business results. Real data covers 2011-2014.',NULL,'2026 data|test data'),
('POL_POINT_IN_TIME','Point-in-Time Metric Policy','POLICY','Governance','Stock balances and stock values describe one moment. Report them for a single month; do not sum them across months.',NULL,'snapshot rule'),
('POL_RATIO_FROM_TOTALS','Ratio-from-Totals Policy','POLICY','Governance','Percentages and averages (margin %, attainment %, average order value) are computed from summed numerators and denominators, never by averaging row-level percentages.',NULL,'ratio rule'),
('POL_NEGATIVE_BALANCE','Negative Balance Data Finding','POLICY','Governance','Closing stock balances can be negative because they are derived from transactions without opening stock. Treat them as movement indicators, not physical stock counts.',NULL,'negative stock');

-- 2. Relationships (typed, directed edges source -> target) ------------------------------
CREATE OR REPLACE TABLE ONTOLOGY_RELATIONSHIPS (
    SOURCE_CONCEPT_ID VARCHAR NOT NULL,
    RELATIONSHIP_TYPE VARCHAR NOT NULL,  -- has part | identified by | classifies | measures | derives | applies to | scopes | related to
    TARGET_CONCEPT_ID VARCHAR NOT NULL,
    STATUS            VARCHAR NOT NULL DEFAULT 'APPROVED',
    PRIMARY KEY (SOURCE_CONCEPT_ID, RELATIONSHIP_TYPE, TARGET_CONCEPT_ID)
);

INSERT INTO ONTOLOGY_RELATIONSHIPS (SOURCE_CONCEPT_ID, RELATIONSHIP_TYPE, TARGET_CONCEPT_ID) VALUES
('ENT_SALES_ORDER','has part','ENT_ORDER_LINE'),
('ENT_SALES_ORDER','identified by','TRM_SALES_ORDER_NUMBER'),
('ENT_CUSTOMER','identified by','TRM_CUSTOMER_NUMBER'),
('ENT_PRODUCT','identified by','TRM_PRODUCT_NUMBER'),
('DIM_SALES_CHANNEL','classifies','ENT_SALES_ORDER'),
('DIM_CALENDAR','classifies','ENT_SALES_ORDER'),
('DIM_PRODUCT_CATEGORY','has part','DIM_PRODUCT_SUBCATEGORY'),
('DIM_PRODUCT_SUBCATEGORY','classifies','ENT_PRODUCT'),
('DIM_PRODUCT_CATEGORY','classifies','ENT_PRODUCT'),
('DIM_CUSTOMER_SEGMENT','classifies','ENT_CUSTOMER'),
('DIM_CUSTOMER_GEOGRAPHY','classifies','ENT_CUSTOMER'),
('DIM_INCOME_BAND','classifies','ENT_CUSTOMER'),
('DIM_ACQUISITION_COHORT','classifies','ENT_CUSTOMER'),
('ENT_SALES_TERRITORY','classifies','ENT_SALES_ORDER'),
('MET_SALES_AMOUNT','measures','ENT_ORDER_LINE'),
('MET_UNITS_SOLD','measures','ENT_ORDER_LINE'),
('MET_ORDER_COUNT','measures','ENT_SALES_ORDER'),
('MET_SALES_AMOUNT','derives','MET_GROSS_PROFIT'),
('MET_DISCOUNT','derives','MET_SALES_AMOUNT'),
('MET_PRODUCT_COST','derives','MET_GROSS_PROFIT'),
('MET_GROSS_PROFIT','derives','MET_GROSS_MARGIN_PCT'),
('MET_SALES_AMOUNT','derives','MET_GROSS_MARGIN_PCT'),
('MET_SALES_AMOUNT','derives','MET_AVG_ORDER_VALUE'),
('MET_ORDER_COUNT','derives','MET_AVG_ORDER_VALUE'),
('MET_SALES_AMOUNT','derives','MET_CUSTOMER_LIFETIME_VALUE'),
('MET_CUSTOMER_LIFETIME_VALUE','derives','DIM_CUSTOMER_SEGMENT'),
('MET_CUSTOMER_COUNT','measures','ENT_CUSTOMER'),
('MET_CUSTOMER_LIFETIME_VALUE','measures','ENT_CUSTOMER'),
('MET_SALES_QUOTA','measures','ENT_SALES_PERSON'),
('MET_SALES_AMOUNT','derives','MET_QUOTA_ATTAINMENT_PCT'),
('MET_SALES_QUOTA','derives','MET_QUOTA_ATTAINMENT_PCT'),
('MET_QUOTA_ATTAINMENT_PCT','measures','ENT_SALES_PERSON'),
('ENT_SALES_TERRITORY','classifies','ENT_SALES_PERSON'),
('ENT_RESELLER','related to','DIM_SALES_CHANNEL'),
('ENT_CUSTOMER','related to','DIM_SALES_CHANNEL'),
('MET_UNITS_IN','derives','MET_CLOSING_BALANCE'),
('MET_UNITS_OUT','derives','MET_CLOSING_BALANCE'),
('MET_CLOSING_BALANCE','derives','MET_CLOSING_STOCK_VALUE'),
('MET_CLOSING_BALANCE','measures','ENT_PRODUCT'),
('POL_SYNTHETIC_2026','applies to','DIM_CALENDAR'),
('POL_POINT_IN_TIME','applies to','MET_CLOSING_BALANCE'),
('POL_POINT_IN_TIME','applies to','MET_CLOSING_STOCK_VALUE'),
('POL_RATIO_FROM_TOTALS','applies to','MET_GROSS_MARGIN_PCT'),
('POL_RATIO_FROM_TOTALS','applies to','MET_QUOTA_ATTAINMENT_PCT'),
('POL_RATIO_FROM_TOTALS','applies to','MET_AVG_ORDER_VALUE'),
('POL_NEGATIVE_BALANCE','applies to','MET_CLOSING_BALANCE');

-- 3. Representations (bindings concept -> semantic view element) -------------------------
CREATE OR REPLACE TABLE ONTOLOGY_REPRESENTATIONS (
    CONCEPT_ID    VARCHAR NOT NULL,
    SEMANTIC_VIEW VARCHAR NOT NULL,
    ELEMENT_TYPE  VARCHAR NOT NULL,  -- METRIC | DIMENSION | FACT | VIEW
    ELEMENT_NAME  VARCHAR NOT NULL,
    PRIMARY KEY (CONCEPT_ID, SEMANTIC_VIEW, ELEMENT_NAME)
);

INSERT INTO ONTOLOGY_REPRESENTATIONS VALUES
('MET_SALES_AMOUNT','SV_SALES_TREND','METRIC','monthly.total_sales'),
('MET_SALES_AMOUNT','SV_PRODUCT_SALES','METRIC','product_sales.total_sales'),
('MET_SALES_AMOUNT','SV_TERRITORY_SALES','METRIC','territory_sales.total_sales'),
('MET_SALES_AMOUNT','SV_CUSTOMER_ANALYTICS','METRIC','customers.total_sales'),
('MET_SALES_AMOUNT','SV_SALES_QUOTA','METRIC','quota.total_sales'),
('MET_PRODUCT_COST','SV_SALES_TREND','METRIC','monthly.total_product_cost'),
('MET_PRODUCT_COST','SV_PRODUCT_SALES','METRIC','product_sales.total_product_cost'),
('MET_GROSS_PROFIT','SV_SALES_TREND','METRIC','monthly.total_gross_profit'),
('MET_GROSS_PROFIT','SV_PRODUCT_SALES','METRIC','product_sales.total_gross_profit'),
('MET_GROSS_PROFIT','SV_TERRITORY_SALES','METRIC','territory_sales.total_gross_profit'),
('MET_GROSS_PROFIT','SV_CUSTOMER_ANALYTICS','METRIC','customers.total_gross_profit'),
('MET_GROSS_MARGIN_PCT','SV_SALES_TREND','METRIC','monthly.gross_margin_pct'),
('MET_GROSS_MARGIN_PCT','SV_PRODUCT_SALES','METRIC','product_sales.gross_margin_pct'),
('MET_GROSS_MARGIN_PCT','SV_TERRITORY_SALES','METRIC','territory_sales.gross_margin_pct'),
('MET_ORDER_COUNT','SV_SALES_TREND','METRIC','monthly.total_orders'),
('MET_ORDER_COUNT','SV_TERRITORY_SALES','METRIC','territory_sales.total_orders'),
('MET_ORDER_COUNT','SV_CUSTOMER_ANALYTICS','METRIC','customers.total_orders'),
('MET_ORDER_COUNT','SV_SALES_QUOTA','METRIC','quota.total_orders'),
('MET_UNITS_SOLD','SV_SALES_TREND','METRIC','monthly.total_units_sold'),
('MET_UNITS_SOLD','SV_PRODUCT_SALES','METRIC','product_sales.total_units_sold'),
('MET_UNITS_SOLD','SV_TERRITORY_SALES','METRIC','territory_sales.total_units_sold'),
('MET_AVG_ORDER_VALUE','SV_SALES_TREND','METRIC','monthly.avg_order_value'),
('MET_AVG_ORDER_VALUE','SV_TERRITORY_SALES','METRIC','territory_sales.avg_order_value'),
('MET_AVG_ORDER_VALUE','SV_CUSTOMER_ANALYTICS','METRIC','customers.avg_order_value'),
('MET_DISCOUNT','SV_SALES_TREND','METRIC','monthly.total_discount'),
('MET_CUSTOMER_COUNT','SV_CUSTOMER_ANALYTICS','METRIC','customers.customer_count'),
('MET_CUSTOMER_LIFETIME_VALUE','SV_CUSTOMER_ANALYTICS','METRIC','customers.avg_sales_per_customer'),
('MET_CUSTOMER_LIFETIME_VALUE','SV_CUSTOMER_ANALYTICS','FACT','customers.customer_sales'),
('MET_SALES_QUOTA','SV_SALES_QUOTA','METRIC','quota.total_quota'),
('MET_QUOTA_ATTAINMENT_PCT','SV_SALES_QUOTA','METRIC','quota.quota_attainment_pct'),
('MET_UNITS_IN','SV_INVENTORY','METRIC','inventory.total_units_in'),
('MET_UNITS_OUT','SV_INVENTORY','METRIC','inventory.total_units_out'),
('MET_CLOSING_BALANCE','SV_INVENTORY','METRIC','inventory.closing_balance'),
('MET_CLOSING_STOCK_VALUE','SV_INVENTORY','METRIC','inventory.closing_stock_value'),
('DIM_SALES_CHANNEL','SV_SALES_TREND','DIMENSION','monthly.channel'),
('DIM_SALES_CHANNEL','SV_PRODUCT_SALES','DIMENSION','product_sales.channel'),
('DIM_SALES_CHANNEL','SV_TERRITORY_SALES','DIMENSION','territory_sales.channel'),
('DIM_CALENDAR','SV_SALES_TREND','DIMENSION','monthly.calendar_year'),
('DIM_CALENDAR','SV_TERRITORY_SALES','DIMENSION','territory_sales.calendar_quarter'),
('DIM_CALENDAR','SV_SALES_QUOTA','DIMENSION','quota.calendar_quarter'),
('DIM_CALENDAR','SV_INVENTORY','DIMENSION','inventory.month_number'),
('DIM_PRODUCT_CATEGORY','SV_PRODUCT_SALES','DIMENSION','product_sales.product_category'),
('DIM_PRODUCT_CATEGORY','SV_INVENTORY','DIMENSION','inventory.product_category'),
('DIM_PRODUCT_SUBCATEGORY','SV_PRODUCT_SALES','DIMENSION','product_sales.product_subcategory'),
('DIM_PRODUCT_SUBCATEGORY','SV_INVENTORY','DIMENSION','inventory.product_subcategory'),
('DIM_CUSTOMER_SEGMENT','SV_CUSTOMER_ANALYTICS','DIMENSION','customers.customer_segment'),
('DIM_CUSTOMER_GEOGRAPHY','SV_CUSTOMER_ANALYTICS','DIMENSION','customers.country'),
('DIM_INCOME_BAND','SV_CUSTOMER_ANALYTICS','DIMENSION','customers.yearly_income'),
('DIM_ACQUISITION_COHORT','SV_CUSTOMER_ANALYTICS','DIMENSION','customers.first_order_year'),
('ENT_SALES_TERRITORY','SV_TERRITORY_SALES','DIMENSION','territory_sales.region'),
('ENT_SALES_TERRITORY','SV_SALES_QUOTA','DIMENSION','quota.territory'),
('ENT_CUSTOMER','SV_CUSTOMER_ANALYTICS','VIEW','SV_CUSTOMER_ANALYTICS'),
('ENT_SALES_PERSON','SV_SALES_QUOTA','DIMENSION','quota.sales_person'),
('ENT_PRODUCT','SV_INVENTORY','DIMENSION','inventory.product_name'),
('TRM_CUSTOMER_NUMBER','SV_CUSTOMER_ANALYTICS','DIMENSION','customers.customer_number'),
('TRM_PRODUCT_NUMBER','SV_INVENTORY','DIMENSION','inventory.product_number');

-- 4. Searchable document per concept (definition + relationships + representations) ------
CREATE OR REPLACE VIEW ONTOLOGY_SEARCH_DOCUMENTS AS
SELECT c.CONCEPT_ID, c.CONCEPT_NAME, c.KIND, c.DOMAIN, c.STATUS,
       c.CONCEPT_NAME || ' (' || c.KIND || ', ' || c.DOMAIN || ' domain). Definition: ' || c.DEFINITION
       || COALESCE(' Formula: ' || c.FORMULA || '.', '')
       || COALESCE(' Synonyms: ' || ARRAY_TO_STRING(c.SYNONYMS, ', ') || '.', '')
       || COALESCE(' Relationships: ' || r.REL_TEXT || '.', '')
       || COALESCE(' Implemented in semantic views: ' || p.REP_TEXT || '.', '') AS DOCUMENT
FROM ONTOLOGY_CONCEPTS c
LEFT JOIN (
    SELECT x.CONCEPT_ID, LISTAGG(x.TXT, '; ') AS REL_TEXT FROM (
        SELECT r.SOURCE_CONCEPT_ID AS CONCEPT_ID, s.CONCEPT_NAME || ' ' || r.RELATIONSHIP_TYPE || ' ' || t.CONCEPT_NAME AS TXT
        FROM ONTOLOGY_RELATIONSHIPS r JOIN ONTOLOGY_CONCEPTS s ON s.CONCEPT_ID = r.SOURCE_CONCEPT_ID
        JOIN ONTOLOGY_CONCEPTS t ON t.CONCEPT_ID = r.TARGET_CONCEPT_ID WHERE r.STATUS = 'APPROVED'
        UNION ALL
        SELECT r.TARGET_CONCEPT_ID, s.CONCEPT_NAME || ' ' || r.RELATIONSHIP_TYPE || ' ' || t.CONCEPT_NAME
        FROM ONTOLOGY_RELATIONSHIPS r JOIN ONTOLOGY_CONCEPTS s ON s.CONCEPT_ID = r.SOURCE_CONCEPT_ID
        JOIN ONTOLOGY_CONCEPTS t ON t.CONCEPT_ID = r.TARGET_CONCEPT_ID WHERE r.STATUS = 'APPROVED'
    ) x GROUP BY x.CONCEPT_ID
) r ON r.CONCEPT_ID = c.CONCEPT_ID
LEFT JOIN (
    SELECT CONCEPT_ID, LISTAGG(SEMANTIC_VIEW || '.' || ELEMENT_NAME || ' (' || ELEMENT_TYPE || ')', '; ') AS REP_TEXT
    FROM ONTOLOGY_REPRESENTATIONS GROUP BY CONCEPT_ID
) p ON p.CONCEPT_ID = c.CONCEPT_ID
WHERE c.STATUS = 'APPROVED';

-- 5. Cortex Search service = the ontology endpoint used by the agent ---------------------
CREATE OR REPLACE CORTEX SEARCH SERVICE ADVENTUREWORKS_REPORTING.ONTOLOGY.ADVENTUREWORKS_SNOWFLAKE_BUSINESS_ONTOLOGY
  ON DOCUMENT
  ATTRIBUTES KIND, DOMAIN
  WAREHOUSE = COMPUTE_WH
  TARGET_LAG = '1 day'
  COMMENT = 'AdventureWorks_Snowflake_Business_Ontology: governed definitions, relationships and semantic-view bindings'
  AS SELECT CONCEPT_ID, CONCEPT_NAME, KIND, DOMAIN, DOCUMENT FROM ADVENTUREWORKS_REPORTING.ONTOLOGY.ONTOLOGY_SEARCH_DOCUMENTS;
