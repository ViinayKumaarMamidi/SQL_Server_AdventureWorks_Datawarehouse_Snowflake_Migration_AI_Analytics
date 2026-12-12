"""Tests for the ADVENTUREWORKS_REPORTING semantic views.

Each test runs a query through a semantic view (SELECT ... FROM SEMANTIC_VIEW(...)) and the same question as
plain SQL on the underlying reporting table. The two result sets must be identical (values rounded to 2 decimals).
Structural tests check that every view exists and exposes the expected number of dimensions/metrics.

Usage:  venv\\Scripts\\python.exe test_reporting_semantic_views.py
"""
import os
from decimal import Decimal

from snowflake.snowpark import Session

SV = "ADVENTUREWORKS_REPORTING.SEMANTIC"
DBO = "ADVENTUREWORKS_REPORTING.DBO"

# view: (expected dimensions, expected metrics, expected facts)
STRUCTURE = {
    "SV_SALES_TREND": (4, 11, 0),
    "SV_PRODUCT_SALES": (4, 6, 0),
    "SV_TERRITORY_SALES": (6, 6, 0),
    "SV_CUSTOMER_ANALYTICS": (15, 8, 2),
    "SV_SALES_QUOTA": (6, 6, 0),
    "SV_INVENTORY": (8, 8, 0),
}

# (test name, semantic view query, reference SQL on the reporting table)
TESTS = [
    ("SV_SALES_TREND: sales, profit, margin by channel and year",
     f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_SALES_TREND
           DIMENSIONS monthly.calendar_year, monthly.channel
           METRICS monthly.total_sales, monthly.total_gross_profit, monthly.gross_margin_pct)""",
     f"""SELECT CALENDARYEAR, CHANNEL, SUM(SALES_AMOUNT), SUM(GROSS_PROFIT),
               ROUND(DIV0(SUM(GROSS_PROFIT), SUM(SALES_AMOUNT)) * 100, 2)
        FROM {DBO}.AGG_SALES_MONTHLY_BY_CHANNEL GROUP BY 1, 2"""),
    ("SV_SALES_TREND: 2013 monthly orders and AOV (filtered)",
     f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_SALES_TREND
           DIMENSIONS monthly.month_number
           METRICS monthly.total_orders, monthly.avg_order_value
           WHERE monthly.calendar_year = 2013)""",
     f"""SELECT MONTHNUMBEROFYEAR, SUM(ORDER_COUNT), ROUND(DIV0(SUM(SALES_AMOUNT), SUM(ORDER_COUNT)), 2)
        FROM {DBO}.AGG_SALES_MONTHLY_BY_CHANNEL WHERE CALENDARYEAR = 2013 GROUP BY 1"""),
    ("SV_SALES_TREND: grand totals (no dimensions)",
     f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_SALES_TREND
           METRICS monthly.total_sales, monthly.total_units_sold, monthly.total_tax, monthly.total_freight, monthly.total_discount)""",
     f"""SELECT SUM(SALES_AMOUNT), SUM(UNITS_SOLD), SUM(TAX_AMOUNT), SUM(FREIGHT_AMOUNT), SUM(DISCOUNT_AMOUNT)
        FROM {DBO}.AGG_SALES_MONTHLY_BY_CHANNEL"""),
    ("SV_PRODUCT_SALES: sales and margin by category",
     f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_PRODUCT_SALES
           DIMENSIONS product_sales.product_category
           METRICS product_sales.total_sales, product_sales.gross_margin_pct)""",
     f"""SELECT PRODUCT_CATEGORY, SUM(SALES_AMOUNT), ROUND(DIV0(SUM(GROSS_PROFIT), SUM(SALES_AMOUNT)) * 100, 2)
        FROM {DBO}.AGG_SALES_BY_PRODUCT_CATEGORY_YEAR GROUP BY 1"""),
    ("SV_PRODUCT_SALES: 2013 Bikes subcategories by channel",
     f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_PRODUCT_SALES
           DIMENSIONS product_sales.product_subcategory, product_sales.channel
           METRICS product_sales.total_units_sold, product_sales.total_sales
           WHERE product_sales.calendar_year = 2013 AND product_sales.product_category = 'Bikes')""",
     f"""SELECT PRODUCT_SUBCATEGORY, CHANNEL, SUM(UNITS_SOLD), SUM(SALES_AMOUNT)
        FROM {DBO}.AGG_SALES_BY_PRODUCT_CATEGORY_YEAR
        WHERE CALENDARYEAR = 2013 AND PRODUCT_CATEGORY = 'Bikes' GROUP BY 1, 2"""),
    ("SV_TERRITORY_SALES: sales by territory group and year",
     f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_TERRITORY_SALES
           DIMENSIONS territory_sales.territory_group, territory_sales.calendar_year
           METRICS territory_sales.total_sales, territory_sales.total_orders)""",
     f"""SELECT SALESTERRITORYGROUP, CALENDARYEAR, SUM(SALES_AMOUNT), SUM(ORDER_COUNT)
        FROM {DBO}.AGG_SALES_BY_TERRITORY_QUARTER GROUP BY 1, 2"""),
    ("SV_TERRITORY_SALES: 2013 Q4 regions, margin and AOV",
     f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_TERRITORY_SALES
           DIMENSIONS territory_sales.region
           METRICS territory_sales.gross_margin_pct, territory_sales.avg_order_value
           WHERE territory_sales.calendar_year = 2013 AND territory_sales.calendar_quarter = 4)""",
     f"""SELECT SALESTERRITORYREGION, ROUND(DIV0(SUM(GROSS_PROFIT), SUM(SALES_AMOUNT)) * 100, 2),
               ROUND(DIV0(SUM(SALES_AMOUNT), SUM(ORDER_COUNT)), 2)
        FROM {DBO}.AGG_SALES_BY_TERRITORY_QUARTER WHERE CALENDARYEAR = 2013 AND CALENDARQUARTER = 4 GROUP BY 1"""),
    ("SV_CUSTOMER_ANALYTICS: customers and value by segment",
     f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_CUSTOMER_ANALYTICS
           DIMENSIONS customers.customer_segment
           METRICS customers.customer_count, customers.total_sales, customers.avg_sales_per_customer)""",
     f"""SELECT CUSTOMER_SEGMENT, COUNT(CUSTOMERKEY), SUM(SALES_AMOUNT), ROUND(AVG(SALES_AMOUNT), 2)
        FROM {DBO}.AGG_CUSTOMER_SALES_SUMMARY GROUP BY 1"""),
    ("SV_CUSTOMER_ANALYTICS: country x income band, orders per customer",
     f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_CUSTOMER_ANALYTICS
           DIMENSIONS customers.country, customers.yearly_income
           METRICS customers.customer_count, customers.avg_orders_per_customer)""",
     f"""SELECT COUNTRY, YEARLYINCOME, COUNT(CUSTOMERKEY), ROUND(AVG(ORDER_COUNT), 2)
        FROM {DBO}.AGG_CUSTOMER_SALES_SUMMARY GROUP BY 1, 2"""),
    ("SV_CUSTOMER_ANALYTICS: acquisition cohort (derived dimension)",
     f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_CUSTOMER_ANALYTICS
           DIMENSIONS customers.first_order_year
           METRICS customers.customer_count, customers.total_sales)""",
     f"""SELECT YEAR(FIRST_ORDER_DATE), COUNT(CUSTOMERKEY), SUM(SALES_AMOUNT)
        FROM {DBO}.AGG_CUSTOMER_SALES_SUMMARY GROUP BY 1"""),
    ("SV_SALES_QUOTA: yearly quota attainment (sum-based)",
     f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_SALES_QUOTA
           DIMENSIONS quota.calendar_year
           METRICS quota.total_quota, quota.total_sales, quota.variance_to_quota, quota.quota_attainment_pct)""",
     f"""SELECT CALENDARYEAR, SUM(QUOTA_AMOUNT), SUM(SALES_AMOUNT), SUM(SALES_AMOUNT) - SUM(QUOTA_AMOUNT),
               ROUND(DIV0(SUM(SALES_AMOUNT), SUM(QUOTA_AMOUNT)) * 100, 2)
        FROM {DBO}.AGG_SALES_QUOTA_ATTAINMENT GROUP BY 1"""),
    ("SV_SALES_QUOTA: 2013 attainment per sales person",
     f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_SALES_QUOTA
           DIMENSIONS quota.sales_person
           METRICS quota.quota_attainment_pct, quota.total_orders
           WHERE quota.calendar_year = 2013)""",
     f"""SELECT SALES_PERSON, ROUND(DIV0(SUM(SALES_AMOUNT), SUM(QUOTA_AMOUNT)) * 100, 2), SUM(ORDER_COUNT)
        FROM {DBO}.AGG_SALES_QUOTA_ATTAINMENT WHERE CALENDARYEAR = 2013 GROUP BY 1"""),
    ("SV_INVENTORY: units in/out by category and year",
     f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_INVENTORY
           DIMENSIONS inventory.product_category, inventory.calendar_year
           METRICS inventory.total_units_in, inventory.total_units_out, inventory.net_change)""",
     f"""SELECT PRODUCT_CATEGORY, CALENDARYEAR, SUM(UNITS_IN), SUM(UNITS_OUT), SUM(NET_CHANGE)
        FROM {DBO}.AGG_INVENTORY_MONTHLY GROUP BY 1, 2"""),
    ("SV_INVENTORY: Dec 2013 closing stock by category",
     f"""SELECT * FROM SEMANTIC_VIEW({SV}.SV_INVENTORY
           DIMENSIONS inventory.product_category
           METRICS inventory.closing_balance, inventory.closing_stock_value, inventory.products_with_movements
           WHERE inventory.calendar_year = 2013 AND inventory.month_number = 12)""",
     f"""SELECT PRODUCT_CATEGORY, SUM(CLOSING_BALANCE), SUM(CLOSING_STOCK_VALUE), COUNT(DISTINCT PRODUCTKEY)
        FROM {DBO}.AGG_INVENTORY_MONTHLY WHERE CALENDARYEAR = 2013 AND MONTHNUMBEROFYEAR = 12 GROUP BY 1"""),
]


def normalise(rows):
    """Round numbers to 2 decimals and sort, so two result sets can be compared regardless of order/scale."""
    def cell(v):
        if isinstance(v, (int, float, Decimal)):
            return round(float(v), 2)
        return v
    return sorted((tuple(cell(v) for v in r) for r in rows), key=lambda r: tuple(str(x) for x in r))


def main():
    session = Session.builder.config("connection_name", os.getenv("SNOWFLAKE_CONNECTION_NAME", "default")).create()
    session.use_role("ACCOUNTADMIN")
    session.use_warehouse("COMPUTE_WH")
    passed = failed = 0

    print("[1] Structure tests (SHOW SEMANTIC VIEWS / DIMENSIONS / METRICS / FACTS)")
    existing = {r["name"] for r in session.sql(f"SHOW SEMANTIC VIEWS IN SCHEMA {SV}").collect()}
    for view, (n_dim, n_met, n_fact) in STRUCTURE.items():
        if view not in existing:
            print(f"  FAIL  {view}: does not exist")
            failed += 1
            continue
        dims = len(session.sql(f"SHOW SEMANTIC DIMENSIONS IN {SV}.{view}").collect())
        mets = len(session.sql(f"SHOW SEMANTIC METRICS IN {SV}.{view}").collect())
        facts = len(session.sql(f"SHOW SEMANTIC FACTS IN {SV}.{view}").collect())
        ok = (dims, mets, facts) == (n_dim, n_met, n_fact)
        passed += ok
        failed += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  {view}: {dims} dimensions, {mets} metrics, {facts} facts"
              f"{'' if ok else f' (expected {n_dim}/{n_met}/{n_fact})'}")

    print("\n[2] Result tests (semantic view vs direct SQL on the reporting table)")
    for name, sv_sql, ref_sql in TESTS:
        try:
            sv_rows = normalise(session.sql(sv_sql).collect())
            ref_rows = normalise(session.sql(ref_sql).collect())
            ok = sv_rows == ref_rows and len(sv_rows) > 0
            detail = f"{len(sv_rows)} rows" if ok else f"semantic={len(sv_rows)} rows, reference={len(ref_rows)} rows, first diff: " + \
                str(next(((a, b) for a, b in zip(sv_rows, ref_rows) if a != b), None))
        except Exception as e:  # report and continue
            ok, detail = False, str(e).splitlines()[0][:200]
        passed += ok
        failed += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")

    print(f"\nDone: {passed} passed, {failed} failed")
    session.close()
    raise SystemExit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
