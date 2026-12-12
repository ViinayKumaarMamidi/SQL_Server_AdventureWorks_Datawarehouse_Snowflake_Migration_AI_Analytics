-- SEMANTIC VIEW ADVENTUREWORKS_REPORTING.SEMANTIC.SV_INVENTORY
-- Exported from ADVENTUREWORKS_REPORTING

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
