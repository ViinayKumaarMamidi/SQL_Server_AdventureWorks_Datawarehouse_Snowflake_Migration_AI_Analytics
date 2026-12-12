"""Load SYNTHETIC data for calendar year 2026 into every table of ADVENTUREWORKS_DW.DBO, then run data quality checks.

What it does
------------
  0. Clean-up        - removes synthetic 2026 rows from a previous run, so the script can be re-run safely
  1. Dimensions      - DimDate gets all 365 days of 2026. Every other dimension gets a small set of new members
                       clearly marked as synthetic (names start with 'Synthetic', business keys start with 'SYN26'
                       or use the 9000+ range). Existing rows are never changed.
  2. Facts           - 2026 rows for all 7 fact tables. They point at both existing and new dimension members,
                       so every dimension row added in step 1 is used.
  3. Data quality    - a) every DMF expectation already attached by build_adventureworks_dw.py is evaluated
                       b) extra checks on the 2026 slice only (row counts, NULL keys, orphans, date range,
                          amount arithmetic, valid emails)

Data is generated INSIDE Snowflake with Snowpark (GENERATOR + UNIFORM/RANDOM), so nothing large is
created on this machine. Small dimension member lists are generated in Python with a fixed seed.

Important: build_adventureworks_dw.py rebuilds every table from ADVENTUREWORKS with mode="overwrite",
which REMOVES these synthetic rows. Run this script again after any rebuild if 2026 data is needed.

Usage:  venv\\Scripts\\python.exe load_synthetic_2026.py
"""
import os
import random
import sys

from snowflake.snowpark import Session, Window
from snowflake.snowpark import functions as F
from snowflake.snowpark.functions import col, lit

# build_adventureworks_dw.py lives in the sibling folder 02_Data_Warehouse_Star_Schema
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "02_Data_Warehouse_Star_Schema"))
import build_adventureworks_dw as bdw  # reuse its configuration, helpers and DimDate logic

# ---- Configuration -------------------------------------------------------------------------
YEAR = 2026
YEAR_START, YEAR_END = f"{YEAR}-01-01", f"{YEAR}-12-31"
DK_START, DK_END = YEAR * 10000 + 101, YEAR * 10000 + 1231   # DATEKEY range 20260101..20261231
SEED = 2026                                                   # Python-side seed for dimension members

# Synthetic volumes (change these to make the year bigger or smaller)
N_GEOGRAPHIES = 10
N_CUSTOMERS = 1000
N_RESELLERS = 50
N_EMPLOYEES = 5
N_PRODUCTS = 20
N_INTERNET_ORDERS = 8000      # each with 1-3 lines
N_RESELLER_ORDERS = 3000      # each with 1-5 lines
INVENTORY_DAY_PCT = 8         # % of product-days that get a stock movement row
CULTURES = ["ar", "fr", "he", "th", "zh-cht"]

# Marker used to find synthetic dimension rows: (table, SQL condition that is TRUE only for synthetic rows).
# Markers use RESERVED BUSINESS-KEY values that real data can never have (9000+ IDs, 'SYN26' prefixes,
# made-up codes), never names: a real AdventureWorks store is called "Synthetic Materials Manufacturing".
SYNTHETIC_DIM_MARKERS = [
    ("DIMCURRENCY", "CURRENCYALTERNATEKEY IN ('SXA', 'SXB')"),
    ("DIMSALESTERRITORY", "SALESTERRITORYALTERNATEKEY >= 9000"),
    ("DIMGEOGRAPHY", "STATEPROVINCECODE = 'SY' AND CITY LIKE 'Synthetic City %'"),
    ("DIMCUSTOMER", "CUSTOMERALTERNATEKEY LIKE 'SYN26%'"),
    ("DIMRESELLER", "RESELLERALTERNATEKEY >= 9000000"),
    ("DIMEMPLOYEE", "EMPLOYEENATIONALIDALTERNATEKEY LIKE 'SYN26%'"),
    ("DIMPRODUCTCATEGORY", "PRODUCTCATEGORYALTERNATEKEY >= 9000"),
    ("DIMPRODUCTSUBCATEGORY", "PRODUCTSUBCATEGORYALTERNATEKEY >= 9000"),
    ("DIMPRODUCT", "PRODUCTALTERNATEKEY LIKE 'SYN26-%'"),
    ("DIMPROMOTION", "PROMOTIONALTERNATEKEY >= 9000"),
    ("DIMSALESREASON", "SALESREASONALTERNATEKEY >= 9000"),
    ("DIMDATE", f"DATEKEY BETWEEN {DK_START} AND {DK_END}"),
]

# Expectations that already fail on the real (non-synthetic) data and are accepted findings
KNOWN_VIOLATIONS = {"DIMCUSTOMER.VALID_EMAILS", "DIMEMPLOYEE.VALID_EMAILS"}

session: Session = None
tgt, tgt_name, date_key = bdw.tgt, bdw.tgt_name, bdw.date_key


# ---- Helpers -------------------------------------------------------------------------------
def sql(statement):
    return session.sql(statement).collect()


def scalar(statement):
    return session.sql(statement).collect()[0][0]


def max_key(table, key):
    """Largest existing surrogate key; new synthetic rows are numbered after it."""
    return scalar(f"SELECT COALESCE(MAX({key}), 0) FROM {tgt_name(table)}")


def append(df, table):
    """Insert df into an existing DW table.

    Columns are matched by NAME and cast to the target column's data type, and any target column
    the DataFrame doesn't provide is filled with NULL. This keeps the insert safe even when Python
    infers a slightly different type (e.g. a column that is all None).
    """
    target = tgt(table).schema.fields
    projected = [(col(f.name) if f.name in df.columns else lit(None)).cast(f.datatype).alias(f.name) for f in target]
    out = df.select(projected)
    out.write.save_as_table(tgt_name(table), mode="append", column_order="name")
    n = out.count()
    print(f"  +{n:>6} rows  {table}", flush=True)
    return n


def rows_df(rows, columns):
    """Small DataFrame from a list of Python tuples (used for hand-made dimension members)."""
    return session.create_dataframe(rows, schema=columns)


def rand(lo, hi, seed):
    """Random integer between lo and hi (inclusive), evaluated per row inside Snowflake."""
    return F.uniform(lo, hi, F.random(seed))


def pick(df, choices, seed, tag):
    """Attach one RANDOM row of `choices` to every row of `df`.

    How: number the choices 1..N, give every df row a random number 1..N, then join on that number.
    cache_result() stores the random numbers in a temp table first, so they are generated exactly
    once (otherwise Snowflake could re-evaluate RANDOM during the join).
    """
    idx = f"_IDX_{tag}"
    n = choices.count()
    numbered = choices.with_column(idx, F.row_number().over(Window.order_by(col(choices.columns[0]))))
    with_idx = df.with_column(idx, rand(1, n, seed)).cache_result()
    return with_idx.join(numbered, on=idx).drop(idx)


def in_2026(column):
    return col(column).between(DK_START, DK_END)


# --------------------------------------------------------------------------------------------
# 0. Clean-up of a previous synthetic run
#    Facts first (they reference dimension keys), then dimensions.
# --------------------------------------------------------------------------------------------
def cleanup():
    print("\n[0] Removing synthetic 2026 rows from any previous run")
    synthetic_products = f"SELECT PRODUCTKEY FROM {tgt_name('DIMPRODUCT')} WHERE PRODUCTALTERNATEKEY LIKE 'SYN26-%'"
    fact_deletes = [
        ("FACTINTERNETSALESREASON", "SALESORDERNUMBER LIKE 'SO26I%'"),
        ("FACTINTERNETSALES", f"ORDERDATEKEY BETWEEN {DK_START} AND {DK_END}"),
        ("FACTRESELLERSALES", f"ORDERDATEKEY BETWEEN {DK_START} AND {DK_END}"),
        ("FACTCURRENCYRATE", f"DATEKEY BETWEEN {DK_START} AND {DK_END}"),
        ("FACTSALESQUOTA", f"DATEKEY BETWEEN {DK_START} AND {DK_END}"),
        ("FACTPRODUCTINVENTORY", f"DATEKEY BETWEEN {DK_START} AND {DK_END}"),
        ("FACTADDITIONALINTERNATIONALPRODUCTDESCRIPTION", f"PRODUCTKEY IN ({synthetic_products})"),
    ]
    for table, condition in fact_deletes + SYNTHETIC_DIM_MARKERS:
        deleted = sql(f"DELETE FROM {tgt_name(table)} WHERE {condition}")[0][0]
        if deleted:
            print(f"  -{deleted:>6} rows  {table}")


# --------------------------------------------------------------------------------------------
# 1. Dimensions
#    Every new member gets surrogate key = current max key + 1, 2, 3...
# --------------------------------------------------------------------------------------------
def load_dimensions():
    print(f"\n[1] Loading synthetic {YEAR} dimension members")
    rng = random.Random(SEED)

    # DimDate: reuse the exact calendar/fiscal logic of the main build, just for 2026
    bdw.DATE_START, bdw.DATE_DAYS = YEAR_START, 365
    append(bdw.dim_date(), "DIMDATE")

    k = max_key("DIMCURRENCY", "CURRENCYKEY")
    append(rows_df([(k + 1, "SXA", "Synthetic Dollar A"), (k + 2, "SXB", "Synthetic Dollar B")],
                   ["CURRENCYKEY", "CURRENCYALTERNATEKEY", "CURRENCYNAME"]), "DIMCURRENCY")

    ter_key = max_key("DIMSALESTERRITORY", "SALESTERRITORYKEY") + 1
    append(rows_df([(ter_key, 9001, "Synthetic Region", "United States", "North America")],
                   ["SALESTERRITORYKEY", "SALESTERRITORYALTERNATEKEY", "SALESTERRITORYREGION",
                    "SALESTERRITORYCOUNTRY", "SALESTERRITORYGROUP"]), "DIMSALESTERRITORY")

    k = max_key("DIMGEOGRAPHY", "GEOGRAPHYKEY")
    append(rows_df([(k + i, f"Synthetic City {i}", "SY", "Synthetic State", "US", "United States", f"S{i:04d}", ter_key)
                    for i in range(1, N_GEOGRAPHIES + 1)],
                   ["GEOGRAPHYKEY", "CITY", "STATEPROVINCECODE", "STATEPROVINCENAME", "COUNTRYREGIONCODE",
                    "ENGLISHCOUNTRYREGIONNAME", "POSTALCODE", "SALESTERRITORYKEY"]), "DIMGEOGRAPHY")
    geo_keys = [r[0] for r in tgt("DIMGEOGRAPHY").select("GEOGRAPHYKEY").collect()]  # existing + synthetic

    # DimCustomer: plausible values from small lists; emails are valid so they pass INVALID_EMAIL_COUNT
    k = max_key("DIMCUSTOMER", "CUSTOMERKEY")
    incomes = ["0-25000", "25001-50000", "50001-75000", "75001-100000", "greater than 100000"]
    education = ["Bachelors", "Partial College", "High School", "Graduate Degree", "Partial High School"]
    occupation = ["Professional", "Skilled Manual", "Management", "Clerical", "Manual"]
    commute = ["0-1 Miles", "1-2 Miles", "2-5 Miles", "5-10 Miles", "10+ Miles"]
    customers = []
    for i in range(1, N_CUSTOMERS + 1):
        customers.append((
            k + i, rng.choice(geo_keys), f"SYN26{i:06d}", None, f"Customer{i}", None, "Synthetic", False,
            f"{rng.randint(1950, 2005)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
            rng.choice("MS"), None, rng.choice("MF"), f"syn.customer{i}@adventure-works.com",
            rng.choice(incomes), rng.randint(0, 5), rng.randint(0, 3), rng.choice(education), rng.choice(occupation),
            rng.choice("01"), rng.randint(0, 4), f"{i} Synthetic Street", None, f"555-{rng.randint(100, 999)}-{rng.randint(1000, 9999)}",
            f"{YEAR}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}", rng.choice(commute)))
    append(rows_df(customers, [
        "CUSTOMERKEY", "GEOGRAPHYKEY", "CUSTOMERALTERNATEKEY", "TITLE", "FIRSTNAME", "MIDDLENAME", "LASTNAME", "NAMESTYLE",
        "BIRTHDATE", "MARITALSTATUS", "SUFFIX", "GENDER", "EMAILADDRESS", "YEARLYINCOME", "TOTALCHILDREN",
        "NUMBERCHILDRENATHOME", "ENGLISHEDUCATION", "ENGLISHOCCUPATION", "HOUSEOWNERFLAG", "NUMBERCARSOWNED",
        "ADDRESSLINE1", "ADDRESSLINE2", "PHONE", "DATEFIRSTPURCHASE", "COMMUTEDISTANCE"]), "DIMCUSTOMER")

    k = max_key("DIMRESELLER", "RESELLERKEY")
    resellers = []
    for i in range(1, N_RESELLERS + 1):
        annual = rng.randint(3, 30) * 100000
        resellers.append((k + i, rng.choice(geo_keys), 9000000 + i,
                          rng.choice(["Value Added Reseller", "Specialty Bike Shop", "Warehouse"]),
                          f"Synthetic Bike Store {i}", rng.randint(2, 100), rng.choice(["Mountain", "Road", "Touring"]),
                          f"{i} Synthetic Avenue", None, annual, rng.choice(["Primary Bank & Reserve", "United Security", "International Bank"]),
                          annual // 10, rng.randint(1990, 2025)))
    append(rows_df(resellers, ["RESELLERKEY", "GEOGRAPHYKEY", "RESELLERALTERNATEKEY", "BUSINESSTYPE", "RESELLERNAME",
                               "NUMBEREMPLOYEES", "PRODUCTLINE", "ADDRESSLINE1", "ADDRESSLINE2", "ANNUALSALES",
                               "BANKNAME", "ANNUALREVENUE", "YEAROPENED"]), "DIMRESELLER")

    # DimEmployee: new sales people reporting to the same manager as the existing sales people
    k = max_key("DIMEMPLOYEE", "EMPLOYEEKEY")
    manager = scalar(f"SELECT MODE(PARENTEMPLOYEEKEY) FROM {tgt_name('DIMEMPLOYEE')} WHERE SALESPERSONFLAG")
    ter_keys = [r[0] for r in tgt("DIMSALESTERRITORY").select("SALESTERRITORYKEY").collect()]
    employees = [(k + i, manager, f"SYN26{i:04d}", rng.choice(ter_keys), f"Salesperson{i}", "Synthetic", None, False,
                  "Sales Representative", f"{YEAR}-01-05", f"{rng.randint(1970, 2000)}-06-15",
                  f"adventure-works\\syn.salesperson{i}", f"syn.salesperson{i}@adventure-works.com",
                  f"555-{rng.randint(100, 999)}-{rng.randint(1000, 9999)}", rng.choice("MS"), True, rng.choice("MF"),
                  2, 23.0769, rng.randint(0, 40), rng.randint(20, 40), True, True, "Sales", f"{YEAR}-01-05", None, "Current")
                 for i in range(1, N_EMPLOYEES + 1)]
    append(rows_df(employees, [
        "EMPLOYEEKEY", "PARENTEMPLOYEEKEY", "EMPLOYEENATIONALIDALTERNATEKEY", "SALESTERRITORYKEY", "FIRSTNAME", "LASTNAME",
        "MIDDLENAME", "NAMESTYLE", "TITLE", "HIREDATE", "BIRTHDATE", "LOGINID", "EMAILADDRESS", "PHONE", "MARITALSTATUS",
        "SALARIEDFLAG", "GENDER", "PAYFREQUENCY", "BASERATE", "VACATIONHOURS", "SICKLEAVEHOURS", "CURRENTFLAG",
        "SALESPERSONFLAG", "DEPARTMENTNAME", "STARTDATE", "ENDDATE", "STATUS"]), "DIMEMPLOYEE")

    # Product hierarchy: 1 new category -> 2 new subcategories -> N new products
    cat_key = max_key("DIMPRODUCTCATEGORY", "PRODUCTCATEGORYKEY") + 1
    append(rows_df([(cat_key, 9001, "Synthetic Gear")],
                   ["PRODUCTCATEGORYKEY", "PRODUCTCATEGORYALTERNATEKEY", "ENGLISHPRODUCTCATEGORYNAME"]), "DIMPRODUCTCATEGORY")
    k = max_key("DIMPRODUCTSUBCATEGORY", "PRODUCTSUBCATEGORYKEY")
    sub_keys = [k + 1, k + 2]
    append(rows_df([(k + 1, 9001, "Synthetic E-Bikes", cat_key), (k + 2, 9002, "Synthetic Smart Accessories", cat_key)],
                   ["PRODUCTSUBCATEGORYKEY", "PRODUCTSUBCATEGORYALTERNATEKEY", "ENGLISHPRODUCTSUBCATEGORYNAME",
                    "PRODUCTCATEGORYKEY"]), "DIMPRODUCTSUBCATEGORY")
    k = max_key("DIMPRODUCT", "PRODUCTKEY")
    products = []
    for i in range(1, N_PRODUCTS + 1):
        cost = round(rng.uniform(50, 1500), 4)
        products.append((k + i, f"SYN26-{i:03d}", sub_keys[i % 2], None, None, f"Synthetic Product {i}", cost, True,
                         rng.choice(["Black", "Silver", "Red", "Blue"]), 100, 75, round(cost * 1.6, 2), None, None, 1,
                         "R", "M", "U", f"Synthetic Model {i}", f"Synthetic {YEAR} product number {i}",
                         f"{YEAR_START} 00:00:00", None, "Current"))
    append(rows_df(products, [
        "PRODUCTKEY", "PRODUCTALTERNATEKEY", "PRODUCTSUBCATEGORYKEY", "WEIGHTUNITMEASURECODE", "SIZEUNITMEASURECODE",
        "ENGLISHPRODUCTNAME", "STANDARDCOST", "FINISHEDGOODSFLAG", "COLOR", "SAFETYSTOCKLEVEL", "REORDERPOINT", "LISTPRICE",
        "SIZE", "WEIGHT", "DAYSTOMANUFACTURE", "PRODUCTLINE", "CLASS", "STYLE", "MODELNAME", "ENGLISHDESCRIPTION",
        "STARTDATE", "ENDDATE", "STATUS"]), "DIMPRODUCT")

    k = max_key("DIMPROMOTION", "PROMOTIONKEY")
    append(rows_df([(k + 1, 9001, f"Synthetic Spring Sale {YEAR}", 0.10, "Seasonal Discount", "Customer",
                     f"{YEAR}-03-01 00:00:00", f"{YEAR}-05-31 00:00:00", 0, None),
                    (k + 2, 9002, f"Synthetic Black Friday {YEAR}", 0.20, "Seasonal Discount", "Customer",
                     f"{YEAR}-11-20 00:00:00", f"{YEAR}-11-30 00:00:00", 0, None)],
                   ["PROMOTIONKEY", "PROMOTIONALTERNATEKEY", "ENGLISHPROMOTIONNAME", "DISCOUNTPCT", "ENGLISHPROMOTIONTYPE",
                    "ENGLISHPROMOTIONCATEGORY", "STARTDATE", "ENDDATE", "MINQTY", "MAXQTY"]), "DIMPROMOTION")

    k = max_key("DIMSALESREASON", "SALESREASONKEY")
    append(rows_df([(k + 1, 9001, "Synthetic Social Media", "Marketing")],
                   ["SALESREASONKEY", "SALESREASONALTERNATEKEY", "SALESREASONNAME", "SALESREASONREASONTYPE"]), "DIMSALESREASON")


# --------------------------------------------------------------------------------------------
# 2. Facts
#    Rows are generated in Snowflake: GENERATOR creates N rows, UNIFORM/RANDOM fills random values,
#    and pick() attaches random dimension members.
# --------------------------------------------------------------------------------------------
def sales_orders(n_orders, max_lines, prefix, seed):
    """Random 2026 orders exploded into 1..max_lines order lines, with product, promotion and amounts.

    All dates stay inside 2026: order date is Jan 1 + 0..349 days, ship = +7 days, due = +12 days.
    """
    orders = (session.generator(F.seq4().alias("ORDERNO"), rowcount=n_orders)
              .with_column("DAYOFF", rand(0, 349, seed + 1))
              .with_column("NLINES", rand(1, max_lines, seed + 2))
              .cache_result())
    line_numbers = session.generator((F.seq4() + 1).alias("SALESORDERLINENUMBER"), rowcount=max_lines)
    lines = orders.cross_join(line_numbers).filter(col("SALESORDERLINENUMBER") <= col("NLINES"))

    # only products with a list price can be sold
    products = tgt("DIMPRODUCT").filter(col("LISTPRICE") > 0).select(
        "PRODUCTKEY", col("LISTPRICE").alias("P_PRICE"), col("STANDARDCOST").alias("P_COST"))
    lines = pick(lines, products, seed + 3, "PROD")

    # 80% of lines have no discount ('No Discount' promotion = alternate key 1); the rest get a random promotion
    no_discount = scalar(f"SELECT PROMOTIONKEY FROM {tgt_name('DIMPROMOTION')} WHERE PROMOTIONALTERNATEKEY = 1")
    promos = tgt("DIMPROMOTION").select(col("PROMOTIONKEY").alias("RAND_PROMO"), col("DISCOUNTPCT").alias("RAND_PCT"))
    lines = pick(lines, promos, seed + 4, "PROMO").with_column("NO_DISC", rand(1, 100, seed + 5) <= 80).cache_result()
    lines = (lines.with_column("PROMOTIONKEY", F.iff(col("NO_DISC"), lit(no_discount), col("RAND_PROMO")))
                  .with_column("UNITPRICEDISCOUNTPCT", F.iff(col("NO_DISC"), lit(0), col("RAND_PCT"))))

    order_date = F.dateadd("day", col("DAYOFF"), F.to_date(lit(YEAR_START)))
    return lines.with_column("ORDERDATE", order_date) \
                .with_column("SHIPDATE", F.dateadd("day", lit(7), order_date)) \
                .with_column("DUEDATE", F.dateadd("day", lit(12), order_date)) \
                .with_column("SALESORDERNUMBER", F.concat(lit(prefix), F.lpad((col("ORDERNO") + 1).cast("string"), 6, lit("0"))))


def sales_measures(df, qty_col, price_col):
    """Same arithmetic as the real facts: extended = qty x price, sales = extended - discount, tax 8%, freight 2.5%."""
    extended = col(qty_col) * col(price_col)
    discount = extended * col("UNITPRICEDISCOUNTPCT")
    sales = extended - discount
    return df.select(
        "PRODUCTKEY", date_key(col("ORDERDATE")).alias("ORDERDATEKEY"), date_key(col("DUEDATE")).alias("DUEDATEKEY"),
        date_key(col("SHIPDATE")).alias("SHIPDATEKEY"), *[c for c in ("CUSTOMERKEY", "RESELLERKEY", "EMPLOYEEKEY") if c in df.columns],
        "PROMOTIONKEY", "CURRENCYKEY", "SALESTERRITORYKEY", "SALESORDERNUMBER", "SALESORDERLINENUMBER",
        lit(8).alias("REVISIONNUMBER"), col(qty_col).alias("ORDERQUANTITY"), F.round(col(price_col), 4).alias("UNITPRICE"),
        F.round(extended, 4).alias("EXTENDEDAMOUNT"), "UNITPRICEDISCOUNTPCT", F.round(discount, 4).alias("DISCOUNTAMOUNT"),
        col("P_COST").alias("PRODUCTSTANDARDCOST"), F.round(col("P_COST") * col(qty_col), 4).alias("TOTALPRODUCTCOST"),
        F.round(sales, 4).alias("SALESAMOUNT"), F.round(sales * 0.08, 4).alias("TAXAMT"), F.round(sales * 0.025, 4).alias("FREIGHT"),
        *[c for c in ("CARRIERTRACKINGNUMBER", "CUSTOMERPONUMBER") if c in df.columns],
        "ORDERDATE", "DUEDATE", "SHIPDATE")


def fact_internet_sales():
    lines = sales_orders(N_INTERNET_ORDERS, 3, f"SO{YEAR % 100}I", 100)
    # customer + the sales territory of the customer's geography
    customers = tgt("DIMCUSTOMER").select("CUSTOMERKEY", col("GEOGRAPHYKEY").alias("C_GEO")) \
        .join(tgt("DIMGEOGRAPHY").select(col("GEOGRAPHYKEY").alias("G_KEY"), "SALESTERRITORYKEY"), col("C_GEO") == col("G_KEY")) \
        .select("CUSTOMERKEY", "SALESTERRITORYKEY")
    # pick customer per ORDER (not per line): pick on orders, then attach to lines
    order_cust = pick(lines.select("SALESORDERNUMBER").distinct(), customers, 110, "CUST")
    lines = lines.join(order_cust, on="SALESORDERNUMBER")
    # 70% USD, otherwise a random currency that has exchange rates
    usd = scalar(f"SELECT CURRENCYKEY FROM {tgt_name('DIMCURRENCY')} WHERE CURRENCYALTERNATEKEY = 'USD'")
    rated = tgt("FACTCURRENCYRATE").select(col("CURRENCYKEY").alias("RAND_CUR")).distinct()
    lines = pick(lines, rated, 120, "CUR").with_column("IS_USD", rand(1, 100, 121) <= 70).cache_result()
    lines = lines.with_column("CURRENCYKEY", F.iff(col("IS_USD"), lit(usd), col("RAND_CUR"))) \
                 .with_column("QTY", rand(1, 3, 122)).cache_result()
    return sales_measures(lines, "QTY", "P_PRICE")


def fact_reseller_sales():
    lines = sales_orders(N_RESELLER_ORDERS, 5, f"SO{YEAR % 100}R", 200)
    resellers = tgt("DIMRESELLER").select("RESELLERKEY", col("GEOGRAPHYKEY").alias("R_GEO")) \
        .join(tgt("DIMGEOGRAPHY").select(col("GEOGRAPHYKEY").alias("G_KEY"), "SALESTERRITORYKEY"), col("R_GEO") == col("G_KEY")) \
        .select("RESELLERKEY", "SALESTERRITORYKEY")
    salespeople = tgt("DIMEMPLOYEE").filter(col("SALESPERSONFLAG")).select("EMPLOYEEKEY")
    orders = pick(lines.select("SALESORDERNUMBER").distinct(), resellers, 210, "RES")
    orders = pick(orders, salespeople, 220, "EMP")
    usd = scalar(f"SELECT CURRENCYKEY FROM {tgt_name('DIMCURRENCY')} WHERE CURRENCYALTERNATEKEY = 'USD'")
    lines = lines.join(orders, on="SALESORDERNUMBER") \
        .with_column("CURRENCYKEY", lit(usd)) \
        .with_column("QTY", rand(1, 20, 230)) \
        .with_column("DEALER_PRICE", col("P_PRICE") * 0.6) \
        .with_column("CARRIERTRACKINGNUMBER", F.concat(lit("SYN-"), col("SALESORDERNUMBER"))) \
        .with_column("CUSTOMERPONUMBER", F.concat(lit("PO"), col("SALESORDERNUMBER"))).cache_result()
    return sales_measures(lines, "QTY", "DEALER_PRICE")


def fact_internet_sales_reason():
    """Every 2026 internet line gets 1 reason; 30% get a second, different reason (grain stays unique)."""
    lines = tgt("FACTINTERNETSALES").filter(in_2026("ORDERDATEKEY")).select("SALESORDERNUMBER", "SALESORDERLINENUMBER")
    reasons = tgt("DIMSALESREASON").select("SALESREASONKEY") \
        .with_column("R_IDX", F.row_number().over(Window.order_by(col("SALESREASONKEY"))))
    n = reasons.count()
    lines = lines.with_column("R1", rand(1, n, 300)).with_column("SECOND", rand(1, 100, 301) <= 30).cache_result()
    first = lines.join(reasons, col("R1") == col("R_IDX"))
    second = lines.filter(col("SECOND")).join(reasons, (col("R1") % n + 1) == col("R_IDX"))  # next reason, never the same
    cols = ["SALESORDERNUMBER", "SALESORDERLINENUMBER", "SALESREASONKEY"]
    return first.select(cols).union_all(second.select(cols))


def days_2026():
    return tgt("DIMDATE").filter(in_2026("DATEKEY")).select("DATEKEY", col("FULLDATEALTERNATEKEY").alias("D"))


def fact_currency_rate():
    """Daily rates for every currency already in FactCurrencyRate plus the synthetic ones.

    Each day's rate = the currency's last known rate (1.25 for new currencies) +/- 2% random noise.
    """
    last = bdw.first_per(tgt("FACTCURRENCYRATE").select("CURRENCYKEY", "DATEKEY", col("AVERAGERATE").alias("BASE")),
                         "CURRENCYKEY", col("DATEKEY").desc()).select("CURRENCYKEY", "BASE")
    synthetic = tgt("DIMCURRENCY").filter(col("CURRENCYALTERNATEKEY").isin("SXA", "SXB")).select("CURRENCYKEY", lit(1.25).alias("BASE"))
    currencies = last.union_all(synthetic)
    grid = currencies.cross_join(days_2026()) \
        .with_column("NOISE", rand(-200, 200, 400)).with_column("EOD_NOISE", rand(-50, 50, 401)).cache_result()
    avg = col("BASE") * (1 + col("NOISE") / 10000)
    return grid.select("CURRENCYKEY", "DATEKEY", F.round(avg, 4).alias("AVERAGERATE"),
                       F.round(avg * (1 + col("EOD_NOISE") / 10000), 4).alias("ENDOFDAYRATE"), col("D").alias("DATE"))


def fact_sales_quota():
    """One quota per sales person per quarter (quarter start dates)."""
    k = max_key("FACTSALESQUOTA", "SALESQUOTAKEY")
    quarters = tgt("DIMDATE").filter(in_2026("DATEKEY") & (col("DAYNUMBEROFMONTH") == 1) & col("MONTHNUMBEROFYEAR").isin(1, 4, 7, 10)) \
        .select("DATEKEY", "CALENDARYEAR", "CALENDARQUARTER", col("FULLDATEALTERNATEKEY").alias("DATE"))
    people = tgt("DIMEMPLOYEE").filter(col("SALESPERSONFLAG")).select("EMPLOYEEKEY")
    grid = people.cross_join(quarters).with_column("Q", rand(100, 1000, 500)).cache_result()
    return grid.select((lit(k) + F.row_number().over(Window.order_by(col("EMPLOYEEKEY"), col("DATEKEY")))).alias("SALESQUOTAKEY"),
                       "EMPLOYEEKEY", "DATEKEY", "CALENDARYEAR", "CALENDARQUARTER",
                       (col("Q") * 1000).alias("SALESAMOUNTQUOTA"), "DATE")


def fact_product_inventory():
    """Random stock movements on ~INVENTORY_DAY_PCT% of product-days; balance continues from the last real balance."""
    products = tgt("DIMPRODUCT").select("PRODUCTKEY", col("STANDARDCOST").alias("UNITCOST"))
    grid = products.cross_join(days_2026()).with_column("KEEP", rand(1, 100, 600)).cache_result() \
        .filter(col("KEEP") <= INVENTORY_DAY_PCT) \
        .with_column("UNITSIN", rand(10, 60, 601)).with_column("UNITSOUT", rand(0, 40, 602)).cache_result()
    start = bdw.first_per(tgt("FACTPRODUCTINVENTORY").select(col("PRODUCTKEY").alias("S_KEY"), "DATEKEY", col("UNITSBALANCE").alias("START")),
                          "S_KEY", col("DATEKEY").desc()).select("S_KEY", "START")
    running = Window.partition_by(col("PRODUCTKEY")).order_by(col("DATEKEY")).rows_between(Window.UNBOUNDED_PRECEDING, Window.CURRENT_ROW)
    j = grid.join(start, col("PRODUCTKEY") == col("S_KEY"), "left")
    return j.select("PRODUCTKEY", "DATEKEY", col("D").alias("MOVEMENTDATE"), "UNITCOST", "UNITSIN", "UNITSOUT",
                    (F.coalesce(col("START"), lit(0)) + F.sum(col("UNITSIN") - col("UNITSOUT")).over(running)).alias("UNITSBALANCE"))


def fact_additional_international_product_description():
    """Descriptions in the 5 non-English cultures for every synthetic product."""
    products = tgt("DIMPRODUCT").filter(col("PRODUCTALTERNATEKEY").like("SYN26-%")).select("PRODUCTKEY", "ENGLISHPRODUCTNAME")
    cultures = rows_df([(c,) for c in CULTURES], ["CULTURENAME"])
    return products.cross_join(cultures).select(
        "PRODUCTKEY", "CULTURENAME",
        F.concat(lit("Synthetic "), col("CULTURENAME"), lit(" description: "), col("ENGLISHPRODUCTNAME")).alias("PRODUCTDESCRIPTION"))


FACT_STEPS = [  # order matters: FactInternetSalesReason reads the 2026 FactInternetSales rows
    ("FACTINTERNETSALES", fact_internet_sales), ("FACTRESELLERSALES", fact_reseller_sales),
    ("FACTINTERNETSALESREASON", fact_internet_sales_reason), ("FACTCURRENCYRATE", fact_currency_rate),
    ("FACTSALESQUOTA", fact_sales_quota), ("FACTPRODUCTINVENTORY", fact_product_inventory),
    ("FACTADDITIONALINTERNATIONALPRODUCTDESCRIPTION", fact_additional_international_product_description),
]


def load_facts():
    print(f"\n[2] Loading synthetic {YEAR} facts")
    for table, builder in FACT_STEPS:
        append(builder(), table)


# --------------------------------------------------------------------------------------------
# 3. Data quality checks
# --------------------------------------------------------------------------------------------
def evaluate_all_expectations():
    """3a. Evaluate every DMF expectation on every DW table (whole table, real + synthetic rows)."""
    print("\n[3a] DMF expectations on all ADVENTUREWORKS_DW.DBO tables")
    tables = [r[0] for r in session.sql(
        f"SELECT TABLE_NAME FROM {bdw.TGT_DB}.INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = '{bdw.TGT_SCHEMA}' "
        f"AND TABLE_TYPE = 'BASE TABLE' ORDER BY 1").collect()]
    total, new_violations = 0, []
    for table in tables:
        for r in session.sql(f"SELECT * FROM TABLE(SYSTEM$EVALUATE_DATA_QUALITY_EXPECTATIONS("
                             f"REF_ENTITY_NAME => '{tgt_name(table)}'))").collect():
            d = r.as_dict()
            total += 1
            if str(d["EXPECTATION_VIOLATED"]).upper() == "TRUE":  # returned as text, not boolean
                name = f"{table}.{d['EXPECTATION_NAME']}"
                status = "KNOWN   " if name in KNOWN_VIOLATIONS else "VIOLATED"
                print(f"  {status} {name}: {d['METRIC_NAME']} = {d['VALUE']}")
                if name not in KNOWN_VIOLATIONS:
                    new_violations.append(name)
    print(f"  {total - len(new_violations)}/{total} expectations met or known; {len(new_violations)} new violation(s)")
    return new_violations


def build_checks_2026():
    """Return (views, checks) for the 2026 slice without running anything.

    views:  {view name: SELECT} - temporary views the checks read from
    checks: [(description, SQL returning a number, rule)]
    Also used by export_2026_datasets.py to write the checks into a SQL script.

    System DMFs called ad hoc only accept a plain column projection (adding WHERE gives "Invalid argument
    types"), so each 2026 slice is first exposed as a TEMPORARY VIEW and the DMFs are called on the view.
    Temporary views live only in this session and disappear when it closes.
    """
    t = tgt_name
    fis, frs = t("FACTINTERNETSALES"), t("FACTRESELLERSALES")
    w = f"ORDERDATEKEY BETWEEN {DK_START} AND {DK_END}"
    views = {
        "V_FIS_2026": f"SELECT * FROM {fis} WHERE {w}",
        "V_FRS_2026": f"SELECT * FROM {frs} WHERE {w}",
        "V_DATE_2026": f"SELECT * FROM {t('DIMDATE')} WHERE CALENDARYEAR = {YEAR}",
        "V_CUST_SYN": f"SELECT * FROM {t('DIMCUSTOMER')} WHERE CUSTOMERALTERNATEKEY LIKE 'SYN26%'",
        "V_EMP_SYN": f"SELECT * FROM {t('DIMEMPLOYEE')} WHERE EMPLOYEENATIONALIDALTERNATEKEY LIKE 'SYN26%'",
    }
    v_fis, v_frs = t("V_FIS_2026"), t("V_FRS_2026")
    checks = [
        ("DimDate has all 365 days of 2026", f"SELECT COUNT(*) FROM {t('V_DATE_2026')}", lambda v: v == 365),
        ("DimDate 2026 keys unique", f"SELECT SNOWFLAKE.CORE.DUPLICATE_COUNT(SELECT DATEKEY FROM {t('V_DATE_2026')})", lambda v: v == 0),
        ("Synthetic customers: valid emails", f"SELECT SNOWFLAKE.CORE.INVALID_EMAIL_COUNT(SELECT EMAILADDRESS FROM {t('V_CUST_SYN')})", lambda v: v == 0),
        ("Synthetic employees: valid emails", f"SELECT SNOWFLAKE.CORE.INVALID_EMAIL_COUNT(SELECT EMAILADDRESS FROM {t('V_EMP_SYN')})", lambda v: v == 0),
    ]
    # every table has 2026 / synthetic rows
    for table, condition in SYNTHETIC_DIM_MARKERS:
        checks.append((f"{table} has synthetic rows", f"SELECT COUNT(*) FROM {t(table)} WHERE {condition}", lambda v: v > 0))
    slices = {"FACTINTERNETSALES": w, "FACTRESELLERSALES": w, "FACTINTERNETSALESREASON": "SALESORDERNUMBER LIKE 'SO26I%'",
              "FACTCURRENCYRATE": f"DATEKEY BETWEEN {DK_START} AND {DK_END}", "FACTSALESQUOTA": f"DATEKEY BETWEEN {DK_START} AND {DK_END}",
              "FACTPRODUCTINVENTORY": f"DATEKEY BETWEEN {DK_START} AND {DK_END}",
              "FACTADDITIONALINTERNATIONALPRODUCTDESCRIPTION": f"PRODUCTKEY IN (SELECT PRODUCTKEY FROM {t('DIMPRODUCT')} WHERE PRODUCTALTERNATEKEY LIKE 'SYN26-%')"}
    for table, condition in slices.items():
        checks.append((f"{table} has {YEAR} rows", f"SELECT COUNT(*) FROM {t(table)} WHERE {condition}", lambda v: v > 0))
    # no NULL keys in the 2026 sales slices (system DMF called ad hoc on the 2026 views)
    for view, keys in ((v_fis, ["PRODUCTKEY", "CUSTOMERKEY", "PROMOTIONKEY", "CURRENCYKEY", "SALESTERRITORYKEY"]),
                       (v_frs, ["PRODUCTKEY", "RESELLERKEY", "EMPLOYEEKEY", "PROMOTIONKEY", "CURRENCYKEY", "SALESTERRITORYKEY"])):
        for k in keys:
            checks.append((f"{view.split('.')[-1]} NULL {k}", f"SELECT SNOWFLAKE.CORE.NULL_COUNT(SELECT {k} FROM {view})", lambda v: v == 0))
    checks += [
        ("FactInternetSales 2026 dates inside 2026",
         f"SELECT COUNT(*) FROM {fis} WHERE {w} AND (YEAR(DUEDATE) <> {YEAR} OR YEAR(SHIPDATE) <> {YEAR})", lambda v: v == 0),
        ("FactResellerSales 2026 dates inside 2026",
         f"SELECT COUNT(*) FROM {frs} WHERE {w} AND (YEAR(DUEDATE) <> {YEAR} OR YEAR(SHIPDATE) <> {YEAR})", lambda v: v == 0),
        ("FactInternetSales 2026 orphan customers",
         f"SELECT COUNT(*) FROM {fis} f LEFT JOIN {t('DIMCUSTOMER')} c ON c.CUSTOMERKEY = f.CUSTOMERKEY WHERE {w} AND c.CUSTOMERKEY IS NULL", lambda v: v == 0),
        ("FactResellerSales 2026 orphan resellers",
         f"SELECT COUNT(*) FROM {frs} f LEFT JOIN {t('DIMRESELLER')} r ON r.RESELLERKEY = f.RESELLERKEY WHERE {w} AND r.RESELLERKEY IS NULL", lambda v: v == 0),
        ("Sales 2026: SALESAMOUNT = EXTENDED - DISCOUNT",
         f"SELECT COUNT(*) FROM (SELECT SALESAMOUNT, EXTENDEDAMOUNT, DISCOUNTAMOUNT FROM {fis} WHERE {w} "
         f"UNION ALL SELECT SALESAMOUNT, EXTENDEDAMOUNT, DISCOUNTAMOUNT FROM {frs} WHERE {w}) "
         f"WHERE ABS(SALESAMOUNT - (EXTENDEDAMOUNT - DISCOUNTAMOUNT)) > 0.01", lambda v: v == 0),
        ("Sales 2026: no negative SALESAMOUNT",
         f"SELECT SNOWFLAKE.CORE.NEGATIVE_COUNT(SELECT SALESAMOUNT FROM {v_fis})", lambda v: v == 0),
        # ad hoc DUPLICATE_COUNT accepts a single column only, so the 2-column grain is checked with plain SQL
        ("FactInternetSales 2026 unique order lines",
         f"SELECT COUNT(*) - COUNT(DISTINCT SALESORDERNUMBER, SALESORDERLINENUMBER) FROM {v_fis}", lambda v: v == 0),
        ("Every synthetic product sold in 2026 or stocked",
         f"SELECT COUNT(*) FROM {t('DIMPRODUCT')} p WHERE PRODUCTALTERNATEKEY LIKE 'SYN26-%' AND NOT EXISTS "
         f"(SELECT 1 FROM {t('FACTPRODUCTINVENTORY')} i WHERE i.PRODUCTKEY = p.PRODUCTKEY)", lambda v: v == 0),
    ]
    return views, checks


def checks_2026():
    """3b. Create the temporary 2026 views, run every check and print PASS/FAIL. Returns the failed checks."""
    views, checks = build_checks_2026()
    for name, query in views.items():
        sql(f"CREATE OR REPLACE TEMPORARY VIEW {tgt_name(name)} AS {query}")

    print(f"\n[3b] Checks on the {YEAR} synthetic slice")
    failed = []
    for desc, query, rule in checks:
        value = scalar(query)
        ok = rule(value)
        print(f"  {'PASS' if ok else 'FAIL'}  {desc}: {value}")
        if not ok:
            failed.append(desc)
    print(f"  {len(checks) - len(failed)}/{len(checks)} checks passed")
    return failed


def main():
    global session
    session = Session.builder.config("connection_name", bdw.SNOWFLAKE_CONNECTION).create()
    session.use_role("ACCOUNTADMIN")
    session.use_warehouse(bdw.WAREHOUSE)
    # cache_result() creates temporary tables, which need a current database/schema
    session.use_database(bdw.TGT_DB)
    session.use_schema(bdw.TGT_SCHEMA)
    bdw.session = session  # the reused helpers in build_adventureworks_dw use its module-level session

    cleanup()
    load_dimensions()
    load_facts()
    new_violations = evaluate_all_expectations()
    failed = checks_2026()

    ok = not new_violations and not failed
    print(f"\nDone: synthetic {YEAR} data loaded into {bdw.TGT_DB}.{bdw.TGT_SCHEMA}; "
          f"data quality {'PASSED' if ok else 'FAILED'} "
          f"({len(new_violations)} new expectation violation(s), {len(failed)} failed {YEAR} check(s))")
    session.close()
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
