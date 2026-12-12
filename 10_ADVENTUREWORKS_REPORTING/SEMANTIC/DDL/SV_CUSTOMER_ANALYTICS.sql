-- SEMANTIC VIEW ADVENTUREWORKS_REPORTING.SEMANTIC.SV_CUSTOMER_ANALYTICS
-- Exported from ADVENTUREWORKS_REPORTING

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
