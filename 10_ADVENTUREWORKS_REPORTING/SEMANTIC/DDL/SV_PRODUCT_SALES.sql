-- SEMANTIC VIEW ADVENTUREWORKS_REPORTING.SEMANTIC.SV_PRODUCT_SALES
-- Exported from ADVENTUREWORKS_REPORTING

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
