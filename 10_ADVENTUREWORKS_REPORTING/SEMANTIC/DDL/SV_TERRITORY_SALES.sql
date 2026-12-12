-- SEMANTIC VIEW ADVENTUREWORKS_REPORTING.SEMANTIC.SV_TERRITORY_SALES
-- Exported from ADVENTUREWORKS_REPORTING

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
