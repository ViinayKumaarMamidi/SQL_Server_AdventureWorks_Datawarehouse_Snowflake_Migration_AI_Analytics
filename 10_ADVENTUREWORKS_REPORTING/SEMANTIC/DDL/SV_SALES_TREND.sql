-- SEMANTIC VIEW ADVENTUREWORKS_REPORTING.SEMANTIC.SV_SALES_TREND
-- Exported from ADVENTUREWORKS_REPORTING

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
