-- SEMANTIC VIEW ADVENTUREWORKS_REPORTING.SEMANTIC.SV_SALES_QUOTA
-- Exported from ADVENTUREWORKS_REPORTING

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
