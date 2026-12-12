-- ADVENTUREWORKS_REPORTING - complete DDL in dependency order
-- Order: schemas, DMFs, tables, views, semantic views, Cortex Search services.
-- Load table data from the DATA/*.csv files after running this script, then run DQ/Data_Quality_DMF_Checks.sql.
USE ROLE ACCOUNTADMIN;


-- ===== SCHEMAS =====
CREATE DATABASE IF NOT EXISTS ADVENTUREWORKS_REPORTING;
CREATE SCHEMA IF NOT EXISTS ADVENTUREWORKS_REPORTING.AGENTS;
CREATE SCHEMA IF NOT EXISTS ADVENTUREWORKS_REPORTING.DBO;
CREATE SCHEMA IF NOT EXISTS ADVENTUREWORKS_REPORTING.DQ;
CREATE SCHEMA IF NOT EXISTS ADVENTUREWORKS_REPORTING.ONTOLOGY;
CREATE SCHEMA IF NOT EXISTS ADVENTUREWORKS_REPORTING.SEMANTIC;

-- ===== FUNCTIONS =====
CREATE OR REPLACE DATA METRIC FUNCTION ADVENTUREWORKS_REPORTING.DQ.SUM_DIFFERENCE("ARG_T1" TABLE(NUMBER(38,6)), "ARG_T2" TABLE(NUMBER(38,6)))
RETURNS NUMBER(38,0)
LANGUAGE SQL
COMMENT='ABS(ROUND(SUM(column in table 1) - SUM(column in table 2))): 0 = totals reconcile'
AS '
    SELECT ABS(ROUND(COALESCE((SELECT SUM(ARG_C1) FROM ARG_T1), 0)
                   - COALESCE((SELECT SUM(ARG_C2) FROM ARG_T2), 0), 0))
';

-- ===== TABLES =====
create or replace TABLE ADVENTUREWORKS_REPORTING.DBO.AGG_CUSTOMER_SALES_SUMMARY (
	CUSTOMERKEY NUMBER(38,0),
	CUSTOMERALTERNATEKEY VARCHAR(16777216),
	CUSTOMER_NAME VARCHAR(16777216),
	GENDER VARCHAR(16777216),
	MARITALSTATUS VARCHAR(16777216),
	YEARLYINCOME VARCHAR(16777216),
	ENGLISHEDUCATION VARCHAR(16777216),
	ENGLISHOCCUPATION VARCHAR(16777216),
	CITY VARCHAR(16777216),
	STATEPROVINCENAME VARCHAR(16777216),
	COUNTRY VARCHAR(16777216),
	FIRST_ORDER_DATE DATE,
	LAST_ORDER_DATE DATE,
	ORDER_COUNT NUMBER(18,0),
	UNITS_BOUGHT NUMBER(38,0),
	SALES_AMOUNT NUMBER(38,2),
	GROSS_PROFIT NUMBER(38,2),
	AVG_ORDER_VALUE NUMBER(38,2),
	CUSTOMER_SEGMENT VARCHAR(6)
);
create or replace TABLE ADVENTUREWORKS_REPORTING.DBO.AGG_INVENTORY_MONTHLY (
	CALENDARYEAR NUMBER(38,0),
	MONTHNUMBEROFYEAR NUMBER(38,0),
	ENGLISHMONTHNAME VARCHAR(16777216),
	PRODUCTKEY NUMBER(38,0),
	PRODUCTALTERNATEKEY VARCHAR(16777216),
	ENGLISHPRODUCTNAME VARCHAR(16777216),
	PRODUCT_CATEGORY VARCHAR(16777216),
	PRODUCT_SUBCATEGORY VARCHAR(16777216),
	MOVEMENT_DAYS NUMBER(18,0),
	UNITS_IN NUMBER(38,0),
	UNITS_OUT NUMBER(38,0),
	NET_CHANGE NUMBER(38,0),
	CLOSING_BALANCE NUMBER(38,0),
	AVG_UNIT_COST NUMBER(38,4),
	CLOSING_STOCK_VALUE NUMBER(38,2)
);
create or replace TABLE ADVENTUREWORKS_REPORTING.DBO.AGG_SALES_BY_PRODUCT_CATEGORY_YEAR (
	CALENDARYEAR NUMBER(38,0),
	PRODUCT_CATEGORY VARCHAR(16777216),
	PRODUCT_SUBCATEGORY VARCHAR(16777216),
	CHANNEL VARCHAR(8),
	PRODUCTS_SOLD NUMBER(18,0),
	ORDER_COUNT NUMBER(18,0),
	UNITS_SOLD NUMBER(38,0),
	SALES_AMOUNT NUMBER(38,2),
	PRODUCT_COST NUMBER(38,2),
	GROSS_PROFIT NUMBER(38,2),
	GROSS_MARGIN_PCT NUMBER(38,2)
);
create or replace TABLE ADVENTUREWORKS_REPORTING.DBO.AGG_SALES_BY_TERRITORY_QUARTER (
	CALENDARYEAR NUMBER(38,0),
	CALENDARQUARTER NUMBER(38,0),
	SALESTERRITORYGROUP VARCHAR(16777216),
	SALESTERRITORYCOUNTRY VARCHAR(16777216),
	SALESTERRITORYREGION VARCHAR(16777216),
	CHANNEL VARCHAR(8),
	ORDER_COUNT NUMBER(18,0),
	UNITS_SOLD NUMBER(38,0),
	SALES_AMOUNT NUMBER(38,2),
	GROSS_PROFIT NUMBER(38,2),
	AVG_ORDER_VALUE NUMBER(38,2)
);
create or replace TABLE ADVENTUREWORKS_REPORTING.DBO.AGG_SALES_MONTHLY_BY_CHANNEL (
	CALENDARYEAR NUMBER(38,0),
	MONTHNUMBEROFYEAR NUMBER(38,0),
	ENGLISHMONTHNAME VARCHAR(16777216),
	CHANNEL VARCHAR(8),
	ORDER_COUNT NUMBER(18,0),
	ORDER_LINES NUMBER(18,0),
	UNITS_SOLD NUMBER(38,0),
	SALES_AMOUNT NUMBER(38,2),
	PRODUCT_COST NUMBER(38,2),
	GROSS_PROFIT NUMBER(38,2),
	GROSS_MARGIN_PCT NUMBER(38,2),
	DISCOUNT_AMOUNT NUMBER(38,2),
	TAX_AMOUNT NUMBER(38,2),
	FREIGHT_AMOUNT NUMBER(38,2),
	AVG_ORDER_VALUE NUMBER(38,2)
);
create or replace TABLE ADVENTUREWORKS_REPORTING.DBO.AGG_SALES_QUOTA_ATTAINMENT (
	EMPLOYEEKEY NUMBER(38,0),
	SALES_PERSON VARCHAR(16777216),
	TITLE VARCHAR(16777216),
	TERRITORY VARCHAR(16777216),
	CALENDARYEAR NUMBER(38,0),
	CALENDARQUARTER NUMBER(38,0),
	QUOTA_AMOUNT NUMBER(32,2),
	SALES_AMOUNT NUMBER(38,2),
	ORDER_COUNT NUMBER(18,0),
	VARIANCE_TO_QUOTA NUMBER(38,2),
	QUOTA_ATTAINMENT_PCT NUMBER(38,2)
);
create or replace TABLE ADVENTUREWORKS_REPORTING.ONTOLOGY.ONTOLOGY_CONCEPTS (
	CONCEPT_ID VARCHAR(16777216) NOT NULL,
	CONCEPT_NAME VARCHAR(16777216) NOT NULL,
	KIND VARCHAR(16777216) NOT NULL,
	DOMAIN VARCHAR(16777216) NOT NULL,
	DEFINITION VARCHAR(16777216) NOT NULL,
	FORMULA VARCHAR(16777216),
	SYNONYMS ARRAY,
	STATUS VARCHAR(16777216) NOT NULL DEFAULT 'APPROVED',
	OWNER VARCHAR(16777216) DEFAULT 'AdventureWorks Data Stewards',
	primary key (CONCEPT_ID)
)COMMENT='The table contains records defining ontology concepts used in a knowledge model. Each entry represents a single concept and covers its identity and naming, classification and domain information, descriptive definition and optional calculation logic, alternative terms, and lifecycle ownership and status details.'
;
create or replace TABLE ADVENTUREWORKS_REPORTING.ONTOLOGY.ONTOLOGY_RELATIONSHIPS (
	SOURCE_CONCEPT_ID VARCHAR(16777216) NOT NULL,
	RELATIONSHIP_TYPE VARCHAR(16777216) NOT NULL,
	TARGET_CONCEPT_ID VARCHAR(16777216) NOT NULL,
	STATUS VARCHAR(16777216) NOT NULL DEFAULT 'APPROVED',
	primary key (SOURCE_CONCEPT_ID, RELATIONSHIP_TYPE, TARGET_CONCEPT_ID)
)COMMENT='The table contains records of relationships between standardized concepts within an ontology. Each record captures a relationship type connecting a source concept to a target concept, along with the current relationship status.'
;
create or replace TABLE ADVENTUREWORKS_REPORTING.ONTOLOGY.ONTOLOGY_REPRESENTATIONS (
	CONCEPT_ID VARCHAR(16777216) NOT NULL,
	SEMANTIC_VIEW VARCHAR(16777216) NOT NULL,
	ELEMENT_TYPE VARCHAR(16777216) NOT NULL,
	ELEMENT_NAME VARCHAR(16777216) NOT NULL,
	primary key (CONCEPT_ID, SEMANTIC_VIEW, ELEMENT_NAME)
);

-- ===== VIEWS =====
create or replace view ADVENTUREWORKS_REPORTING.ONTOLOGY.ONTOLOGY_SEARCH_DOCUMENTS(
	CONCEPT_ID,
	CONCEPT_NAME,
	KIND,
	DOMAIN,
	STATUS,
	DOCUMENT
) as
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

-- ===== SEMANTIC =====
create or replace semantic view ADVENTUREWORKS_REPORTING.SEMANTIC.SV_CUSTOMER_ANALYTICS
	tables (
		CUSTOMERS as ADVENTUREWORKS_REPORTING.DBO.AGG_CUSTOMER_SALES_SUMMARY primary key (CUSTOMERKEY) unique (CUSTOMERALTERNATEKEY) with synonyms=('customer summary','customer lifetime value') comment='Lifetime internet sales, demographics and segment per customer'
	)
	facts (
		CUSTOMERS.CUSTOMER_SALES as SALES_AMOUNT comment='Lifetime sales of one customer',
		CUSTOMERS.CUSTOMER_ORDERS as ORDER_COUNT comment='Lifetime orders of one customer'
	)
	dimensions (
		CUSTOMERS.CUSTOMER_KEY as CUSTOMERKEY,
		CUSTOMERS.CUSTOMER_NUMBER as CUSTOMERALTERNATEKEY with synonyms=('account number') comment='e.g. AW00011000; SYN26... = synthetic 2026 customer',
		CUSTOMERS.CUSTOMER_NAME as CUSTOMER_NAME with synonyms=('name','customer'),
		CUSTOMERS.GENDER as GENDER comment='M or F',
		CUSTOMERS.MARITAL_STATUS as MARITALSTATUS comment='M = married, S = single',
		CUSTOMERS.YEARLY_INCOME as YEARLYINCOME with synonyms=('income','income band') comment='Income band, e.g. 25001-50000',
		CUSTOMERS.EDUCATION as ENGLISHEDUCATION,
		CUSTOMERS.OCCUPATION as ENGLISHOCCUPATION,
		CUSTOMERS.CITY as CITY,
		CUSTOMERS.STATE_PROVINCE as STATEPROVINCENAME with synonyms=('state'),
		CUSTOMERS.COUNTRY as COUNTRY,
		CUSTOMERS.CUSTOMER_SEGMENT as CUSTOMER_SEGMENT with synonyms=('segment','value tier') comment='High (>= 5,000 lifetime sales), Medium (>= 1,000), Low',
		CUSTOMERS.FIRST_ORDER_DATE as FIRST_ORDER_DATE with synonyms=('first purchase'),
		CUSTOMERS.LAST_ORDER_DATE as LAST_ORDER_DATE with synonyms=('last purchase','most recent order'),
		CUSTOMERS.FIRST_ORDER_YEAR as YEAR(FIRST_ORDER_DATE) with synonyms=('acquisition year','cohort')
	)
	metrics (
		CUSTOMERS.CUSTOMER_COUNT as COUNT(CUSTOMERKEY) with synonyms=('number of customers','customers'),
		CUSTOMERS.TOTAL_SALES as SUM(SALES_AMOUNT) with synonyms=('revenue','sales','lifetime value'),
		CUSTOMERS.TOTAL_GROSS_PROFIT as SUM(GROSS_PROFIT) with synonyms=('profit'),
		CUSTOMERS.TOTAL_ORDERS as SUM(ORDER_COUNT) with synonyms=('orders'),
		CUSTOMERS.TOTAL_UNITS_BOUGHT as SUM(UNITS_BOUGHT) with synonyms=('units'),
		CUSTOMERS.AVG_SALES_PER_CUSTOMER as ROUND(AVG(SALES_AMOUNT), 2) with synonyms=('average customer value','average lifetime value'),
		CUSTOMERS.AVG_ORDER_VALUE as ROUND(DIV0(SUM(SALES_AMOUNT), SUM(ORDER_COUNT)), 2) with synonyms=('AOV'),
		CUSTOMERS.AVG_ORDERS_PER_CUSTOMER as ROUND(AVG(ORDER_COUNT), 2) with synonyms=('purchase frequency')
	)
	comment='AdventureWorks internet customer analytics: demographics, value and segments'
	ai_sql_generation 'Only internet customers who bought at least once are included. Values are lifetime totals, not per year - for yearly trends use SV_SALES_TREND. Customer numbers starting with SYN26 are synthetic 2026 customers.';
create or replace semantic view ADVENTUREWORKS_REPORTING.SEMANTIC.SV_INVENTORY
	tables (
		INVENTORY as ADVENTUREWORKS_REPORTING.DBO.AGG_INVENTORY_MONTHLY primary key (PRODUCTKEY,CALENDARYEAR,MONTHNUMBEROFYEAR) with synonyms=('stock','inventory movements') comment='Monthly units in/out and month-end balance per product'
	)
	dimensions (
		INVENTORY.CALENDAR_YEAR as CALENDARYEAR with synonyms=('year'),
		INVENTORY.MONTH_NUMBER as MONTHNUMBEROFYEAR with synonyms=('month number'),
		INVENTORY.MONTH_NAME as ENGLISHMONTHNAME with synonyms=('month'),
		INVENTORY.PRODUCT_KEY as PRODUCTKEY,
		INVENTORY.PRODUCT_NUMBER as PRODUCTALTERNATEKEY with synonyms=('SKU','product code'),
		INVENTORY.PRODUCT_NAME as ENGLISHPRODUCTNAME with synonyms=('product'),
		INVENTORY.PRODUCT_CATEGORY as PRODUCT_CATEGORY with synonyms=('category'),
		INVENTORY.PRODUCT_SUBCATEGORY as PRODUCT_SUBCATEGORY with synonyms=('subcategory')
	)
	metrics (
		INVENTORY.TOTAL_UNITS_IN as SUM(UNITS_IN) with synonyms=('received','produced','units in'),
		INVENTORY.TOTAL_UNITS_OUT as SUM(UNITS_OUT) with synonyms=('shipped','units out'),
		INVENTORY.NET_CHANGE as SUM(NET_CHANGE) with synonyms=('net movement'),
		INVENTORY.CLOSING_BALANCE as SUM(CLOSING_BALANCE) with synonyms=('stock on hand','month end balance') comment='Month-end running balance; only meaningful within a single month',
		INVENTORY.CLOSING_STOCK_VALUE as SUM(CLOSING_STOCK_VALUE) with synonyms=('stock value','inventory value'),
		INVENTORY.AVG_UNIT_COST as ROUND(AVG(AVG_UNIT_COST), 4) with synonyms=('unit cost'),
		INVENTORY.MOVEMENT_DAYS as SUM(MOVEMENT_DAYS) comment='Days with at least one movement',
		INVENTORY.PRODUCTS_WITH_MOVEMENTS as COUNT(DISTINCT PRODUCTKEY) with synonyms=('number of products')
	)
	comment='AdventureWorks monthly inventory movements and month-end stock'
	ai_sql_generation 'closing_balance and closing_stock_value are point-in-time: always filter or group by a single calendar_year AND month_number before summing them; never add them across months. Balances are derived from transactions and can be negative (known data finding). 2026 is synthetic.';
create or replace semantic view ADVENTUREWORKS_REPORTING.SEMANTIC.SV_PRODUCT_SALES
	tables (
		PRODUCT_SALES as ADVENTUREWORKS_REPORTING.DBO.AGG_SALES_BY_PRODUCT_CATEGORY_YEAR primary key (CALENDARYEAR,PRODUCT_CATEGORY,PRODUCT_SUBCATEGORY,CHANNEL) with synonyms=('product mix','category sales') comment='Yearly sales and profit by product category, subcategory and channel'
	)
	dimensions (
		PRODUCT_SALES.CALENDAR_YEAR as CALENDARYEAR with synonyms=('year'),
		PRODUCT_SALES.PRODUCT_CATEGORY as PRODUCT_CATEGORY with synonyms=('category') comment='Bikes, Components, Clothing, Accessories (Unknown = product without subcategory)',
		PRODUCT_SALES.PRODUCT_SUBCATEGORY as PRODUCT_SUBCATEGORY with synonyms=('subcategory') comment='e.g. Mountain Bikes, Road Bikes, Helmets',
		PRODUCT_SALES.CHANNEL as CHANNEL with synonyms=('sales channel') comment='Internet or Reseller'
	)
	metrics (
		PRODUCT_SALES.TOTAL_SALES as SUM(SALES_AMOUNT) with synonyms=('revenue','sales'),
		PRODUCT_SALES.TOTAL_PRODUCT_COST as SUM(PRODUCT_COST) with synonyms=('cost'),
		PRODUCT_SALES.TOTAL_GROSS_PROFIT as SUM(GROSS_PROFIT) with synonyms=('profit'),
		PRODUCT_SALES.GROSS_MARGIN_PCT as ROUND(DIV0(SUM(GROSS_PROFIT), SUM(SALES_AMOUNT)) * 100, 2) with synonyms=('margin'),
		PRODUCT_SALES.TOTAL_UNITS_SOLD as SUM(UNITS_SOLD) with synonyms=('units','quantity'),
		PRODUCT_SALES.ORDER_LINE_ORDERS as SUM(ORDER_COUNT) comment='Orders per category row; an order with several categories is counted once per category'
	)
	comment='AdventureWorks product category performance by year and channel'
	ai_sql_generation 'Years 2011-2014 are real data; 2026 is synthetic. order_line_orders double-counts orders that span categories - prefer total_sales and total_units_sold for comparisons.';
create or replace semantic view ADVENTUREWORKS_REPORTING.SEMANTIC.SV_SALES_QUOTA
	tables (
		QUOTA as ADVENTUREWORKS_REPORTING.DBO.AGG_SALES_QUOTA_ATTAINMENT primary key (EMPLOYEEKEY,CALENDARYEAR,CALENDARQUARTER) with synonyms=('quota attainment','sales targets') comment='Reseller sales vs quota per sales person and quarter'
	)
	dimensions (
		QUOTA.EMPLOYEE_KEY as EMPLOYEEKEY,
		QUOTA.SALES_PERSON as SALES_PERSON with synonyms=('sales rep','salesperson','employee'),
		QUOTA.JOB_TITLE as TITLE with synonyms=('title'),
		QUOTA.TERRITORY as TERRITORY with synonyms=('region') comment='Sales person territory; NULL for managers without a territory',
		QUOTA.CALENDAR_YEAR as CALENDARYEAR with synonyms=('year'),
		QUOTA.CALENDAR_QUARTER as CALENDARQUARTER with synonyms=('quarter')
	)
	metrics (
		QUOTA.TOTAL_QUOTA as SUM(QUOTA_AMOUNT) with synonyms=('quota','target'),
		QUOTA.TOTAL_SALES as SUM(SALES_AMOUNT) with synonyms=('actual sales','sales'),
		QUOTA.VARIANCE_TO_QUOTA as SUM(SALES_AMOUNT) - SUM(QUOTA_AMOUNT) with synonyms=('variance','gap to quota') comment='Positive = above quota',
		QUOTA.QUOTA_ATTAINMENT_PCT as ROUND(DIV0(SUM(SALES_AMOUNT), SUM(QUOTA_AMOUNT)) * 100, 2) with synonyms=('attainment','percent of quota') comment='Sales / quota x 100 (0 when there is no quota)',
		QUOTA.TOTAL_ORDERS as SUM(ORDER_COUNT) with synonyms=('orders'),
		QUOTA.SALES_PEOPLE_COUNT as COUNT(DISTINCT EMPLOYEEKEY) with synonyms=('number of sales people')
	)
	comment='AdventureWorks sales person quota attainment (reseller channel)'
	ai_sql_generation 'Attainment must be computed from summed sales and summed quota (quota_attainment_pct), never by averaging row percentages. Some quarters have sales but no quota. 2026 is synthetic.';
create or replace semantic view ADVENTUREWORKS_REPORTING.SEMANTIC.SV_SALES_TREND
	tables (
		MONTHLY as ADVENTUREWORKS_REPORTING.DBO.AGG_SALES_MONTHLY_BY_CHANNEL primary key (CALENDARYEAR,MONTHNUMBEROFYEAR,CHANNEL) with synonyms=('monthly sales','sales trend') comment='Monthly sales, cost, profit, discount, tax and freight by sales channel'
	)
	dimensions (
		MONTHLY.CALENDAR_YEAR as CALENDARYEAR with synonyms=('year') comment='Calendar year of the order date',
		MONTHLY.MONTH_NUMBER as MONTHNUMBEROFYEAR with synonyms=('month number') comment='Month 1-12',
		MONTHLY.MONTH_NAME as ENGLISHMONTHNAME with synonyms=('month') comment='Month name, e.g. January',
		MONTHLY.CHANNEL as CHANNEL with synonyms=('sales channel') comment='Internet (online customers) or Reseller (stores)'
	)
	metrics (
		MONTHLY.TOTAL_SALES as SUM(SALES_AMOUNT) with synonyms=('revenue','sales','sales amount') comment='Sales amount after discount',
		MONTHLY.TOTAL_PRODUCT_COST as SUM(PRODUCT_COST) with synonyms=('cost','COGS') comment='Standard product cost of the units sold',
		MONTHLY.TOTAL_GROSS_PROFIT as SUM(GROSS_PROFIT) with synonyms=('profit','gross profit') comment='Sales minus product cost',
		MONTHLY.GROSS_MARGIN_PCT as ROUND(DIV0(SUM(GROSS_PROFIT), SUM(SALES_AMOUNT)) * 100, 2) with synonyms=('margin','margin %') comment='Gross profit / sales x 100',
		MONTHLY.TOTAL_ORDERS as SUM(ORDER_COUNT) with synonyms=('orders','number of orders') comment='Distinct sales orders',
		MONTHLY.TOTAL_ORDER_LINES as SUM(ORDER_LINES) comment='Order lines',
		MONTHLY.TOTAL_UNITS_SOLD as SUM(UNITS_SOLD) with synonyms=('quantity','units') comment='Units sold',
		MONTHLY.TOTAL_DISCOUNT as SUM(DISCOUNT_AMOUNT) with synonyms=('discounts') comment='Discount given',
		MONTHLY.TOTAL_TAX as SUM(TAX_AMOUNT) with synonyms=('tax') comment='Tax amount',
		MONTHLY.TOTAL_FREIGHT as SUM(FREIGHT_AMOUNT) with synonyms=('shipping','freight') comment='Freight amount',
		MONTHLY.AVG_ORDER_VALUE as ROUND(DIV0(SUM(SALES_AMOUNT), SUM(ORDER_COUNT)), 2) with synonyms=('AOV','average order value') comment='Sales / orders'
	)
	comment='AdventureWorks monthly sales trend by channel (Internet vs Reseller), 2011-2014 plus synthetic 2026'
	ai_sql_generation 'Years 2011-2014 are real AdventureWorks data; 2026 is synthetic test data - mention this when 2026 is included. Sort time series by calendar_year then month_number. Round money to 2 decimals.';
create or replace semantic view ADVENTUREWORKS_REPORTING.SEMANTIC.SV_TERRITORY_SALES
	tables (
		TERRITORY_SALES as ADVENTUREWORKS_REPORTING.DBO.AGG_SALES_BY_TERRITORY_QUARTER primary key (CALENDARYEAR,CALENDARQUARTER,SALESTERRITORYGROUP,SALESTERRITORYCOUNTRY,SALESTERRITORYREGION,CHANNEL) with synonyms=('regional sales','territory performance') comment='Quarterly sales by territory group, country, region and channel'
	)
	dimensions (
		TERRITORY_SALES.CALENDAR_YEAR as CALENDARYEAR with synonyms=('year'),
		TERRITORY_SALES.CALENDAR_QUARTER as CALENDARQUARTER with synonyms=('quarter','qtr') comment='Quarter 1-4',
		TERRITORY_SALES.TERRITORY_GROUP as SALESTERRITORYGROUP with synonyms=('continent','group') comment='North America, Europe, Pacific',
		TERRITORY_SALES.COUNTRY as SALESTERRITORYCOUNTRY with synonyms=('nation'),
		TERRITORY_SALES.REGION as SALESTERRITORYREGION with synonyms=('territory','sales territory') comment='e.g. Northwest, Canada, France',
		TERRITORY_SALES.CHANNEL as CHANNEL with synonyms=('sales channel')
	)
	metrics (
		TERRITORY_SALES.TOTAL_SALES as SUM(SALES_AMOUNT) with synonyms=('revenue','sales'),
		TERRITORY_SALES.TOTAL_GROSS_PROFIT as SUM(GROSS_PROFIT) with synonyms=('profit'),
		TERRITORY_SALES.GROSS_MARGIN_PCT as ROUND(DIV0(SUM(GROSS_PROFIT), SUM(SALES_AMOUNT)) * 100, 2) with synonyms=('margin'),
		TERRITORY_SALES.TOTAL_ORDERS as SUM(ORDER_COUNT) with synonyms=('orders'),
		TERRITORY_SALES.TOTAL_UNITS_SOLD as SUM(UNITS_SOLD) with synonyms=('units'),
		TERRITORY_SALES.AVG_ORDER_VALUE as ROUND(DIV0(SUM(SALES_AMOUNT), SUM(ORDER_COUNT)), 2) with synonyms=('AOV')
	)
	comment='AdventureWorks sales by territory and quarter'
	ai_sql_generation 'Years 2011-2014 are real data; 2026 is synthetic. Sort by calendar_year, calendar_quarter.';

-- ===== SEARCH =====
create or replace cortex search service ADVENTUREWORKS_REPORTING.ONTOLOGY.ADVENTUREWORKS_SNOWFLAKE_BUSINESS_ONTOLOGY
	ON DOCUMENT
	attributes KIND,DOMAIN
	warehouse='COMPUTE_WH'
	target_lag='1 day'
	comment='AdventureWorks_Snowflake_Business_Ontology: governed definitions, relationships and semantic-view bindings'
	refresh_mode=INCREMENTAL
	as SELECT CONCEPT_ID, CONCEPT_NAME, KIND, DOMAIN, DOCUMENT FROM ADVENTUREWORKS_REPORTING.ONTOLOGY.ONTOLOGY_SEARCH_DOCUMENTS;
