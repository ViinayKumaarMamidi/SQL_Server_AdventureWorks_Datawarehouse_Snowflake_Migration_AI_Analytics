"""Build the ADVENTUREWORKS_DW star schema (facts + dimensions) from the ADVENTUREWORKS Snowflake database using Snowpark.

Source is ONLY the Snowflake database ADVENTUREWORKS (loaded earlier by migrate_adventureworks.py) - SQL Server is not used.

Steps:
  1. Source data quality gate  - system DMFs called ad hoc on source keys; abort if critical checks fail
  2. Build dimensions          - Snowpark DataFrames, surrogate keys via ROW_NUMBER, saved to ADVENTUREWORKS_DW.DBO
  3. Build facts               - surrogate keys looked up from the saved dimensions
  4. Drop empty tables         - any table that ends up with 0 rows is removed
  5. Attach DMFs + expectations (NULL/duplicate keys, referential integrity, negative measures, row count)
  6. Evaluate expectations and reconcile fact totals against source

Usage:  venv\\Scripts\\python.exe build_adventureworks_dw.py

Key concepts for new readers
----------------------------
* Star schema: FACT tables hold measurable events (sales lines, quotas, inventory movements) and point to
  DIMENSION tables (who / what / when / where) through integer surrogate keys.
* Surrogate key: a meaningless integer (1, 2, 3, ...) generated in the warehouse, e.g. CUSTOMERKEY.
  Alternate (business) key: the ID from the source system, e.g. CUSTOMERALTERNATEKEY = 'AW00011000'.
  Facts are built by looking up the surrogate key from the dimension using the business key.
* Snowpark DataFrames are LAZY: building a DataFrame only builds a SQL query. Nothing runs in Snowflake until an
  action such as save_as_table(), count() or collect() is called. All the heavy lifting runs inside Snowflake,
  not on this machine.
* DMF (Data Metric Function): a Snowflake data quality check (e.g. NULL_COUNT) attached to a table. An
  EXPECTATION is the pass/fail rule for that check (e.g. VALUE = 0).
* Re-runnable: every table is rebuilt with mode="overwrite", so running the script again gives the same result.
"""
import os
from snowflake.snowpark import Session, Window
from snowflake.snowpark import functions as F
from snowflake.snowpark.functions import col, lit

# ---- Configuration -------------------------------------------------------------------------
SNOWFLAKE_CONNECTION = os.getenv("SNOWFLAKE_CONNECTION_NAME", "default")  # connection profile name in ~/.snowflake/connections.toml (no passwords in code)
WAREHOUSE = "COMPUTE_WH"                   # compute used for every query this script runs
SRC_DB = "ADVENTUREWORKS"                  # source: OLTP copy loaded by migrate_adventureworks.py
TGT_DB = "ADVENTUREWORKS_DW"               # target: star schema created by this script
TGT_SCHEMA = "DBO"
DATE_START, DATE_DAYS = "2010-01-01", 1826  # 2010-01-01 .. 2014-12-31 covers all order/due/ship dates

# Global Snowpark session, created in main(). Helper functions below use it so they don't need it passed in.
session: Session = None


# ---- Small helpers used throughout ---------------------------------------------------------
def src(schema, table):
    """DataFrame over a SOURCE table, e.g. src("SALES", "CUSTOMER") -> ADVENTUREWORKS.SALES.CUSTOMER."""
    return session.table(f"{SRC_DB}.{schema}.{table}")


def tgt_name(table):
    """Fully qualified name of a TARGET table, e.g. 'ADVENTUREWORKS_DW.DBO.DIMDATE'."""
    return f"{TGT_DB}.{TGT_SCHEMA}.{table}"


def tgt(table):
    """DataFrame over an already-built TARGET table (used to look up surrogate keys from saved dimensions)."""
    return session.table(tgt_name(table))


def save(df, table):
    """Run the DataFrame's query and write the result to the target table, replacing it if it exists.

    Returns the row count so main() can drop empty tables.
    """
    df.write.save_as_table(tgt_name(table), mode="overwrite")
    n = tgt(table).count()
    print(f"  built {table}: {n} rows", flush=True)
    return n


def surrogate(*order_cols):
    """Generate a surrogate key 1..N with ROW_NUMBER().

    Ordering by the business key makes the numbering deterministic, so the same source data
    always produces the same keys on every run.
    """
    return F.row_number().over(Window.order_by(*[col(c) for c in order_cols]))


def date_key(c):
    """Convert a date/timestamp to the integer DATEKEY used by DimDate, e.g. 2013-07-01 -> 20130701."""
    return F.to_char(F.to_date(c), "YYYYMMDD").cast("int")


def xml_value(xml_col, tag):
    """Read one element's text from an XML column.

    Some source columns (Person.Demographics, Store.Demographics) were XML in SQL Server and are stored as
    text in Snowflake. PARSE_XML turns the text into XML, XMLGET finds the element, and :"$" takes its value.
    Example: <BirthDate>1961-02-23Z</BirthDate> -> '1961-02-23Z'.
    """
    return F.sql_expr(f"""XMLGET(PARSE_XML({xml_col}), '{tag}'):"$"::STRING""")


def first_per(df, partition_col, *order_cols):
    """Keep one row per partition_col (deterministic by order_cols).

    Used when the source has several rows per entity (e.g. a person with 2 phone numbers) but the
    dimension needs exactly one. Joining without this would duplicate dimension rows.
    """
    w = Window.partition_by(col(partition_col)).order_by(*order_cols)
    return df.with_column("_RN", F.row_number().over(w)).filter(col("_RN") == 1).drop("_RN")


# --------------------------------------------------------------------------------------------
# 1. Source data quality gate
#    Before building anything, check the source data with Snowflake's system DMFs called "ad hoc"
#    (SELECT SNOWFLAKE.CORE.<DMF>(<query>)). If a critical rule fails, stop the load rather than
#    building a warehouse on bad data (for example, duplicate order lines would double-count sales).
# --------------------------------------------------------------------------------------------
SOURCE_CHECKS = [
    # (description, system DMF, query, expected value)
    ("SalesOrderDetail key duplicates", "DUPLICATE_COUNT", f"SELECT SALESORDERDETAILID FROM {SRC_DB}.SALES.SALESORDERDETAIL", 0),
    ("SalesOrderHeader key duplicates", "DUPLICATE_COUNT", f"SELECT SALESORDERID FROM {SRC_DB}.SALES.SALESORDERHEADER", 0),
    ("SalesOrderHeader null OrderDate", "NULL_COUNT", f"SELECT ORDERDATE FROM {SRC_DB}.SALES.SALESORDERHEADER", 0),
    ("SalesOrderDetail null ProductID", "NULL_COUNT", f"SELECT PRODUCTID FROM {SRC_DB}.SALES.SALESORDERDETAIL", 0),
    ("SalesOrderDetail negative LineTotal", "NEGATIVE_COUNT", f"SELECT LINETOTAL FROM {SRC_DB}.SALES.SALESORDERDETAIL", 0),
    ("Customer account number duplicates", "DUPLICATE_COUNT", f"SELECT ACCOUNTNUMBER FROM {SRC_DB}.SALES.CUSTOMER", 0),
    ("Product number duplicates", "DUPLICATE_COUNT", f"SELECT PRODUCTNUMBER FROM {SRC_DB}.PRODUCTION.PRODUCT", 0),
    ("Employee national ID duplicates", "DUPLICATE_COUNT", f"SELECT NATIONALIDNUMBER FROM {SRC_DB}.HUMANRESOURCES.EMPLOYEE", 0),
    ("CurrencyRate zero average rate", "ZERO_COUNT", f"SELECT AVERAGERATE FROM {SRC_DB}.SALES.CURRENCYRATE", 0),
]


def source_quality_gate():
    """Run every SOURCE_CHECKS rule; exit the script if any rule does not return its expected value."""
    print("\n[1] Source data quality gate (system DMFs, ad hoc)")
    failed = 0
    for desc, dmf, query, expected in SOURCE_CHECKS:
        # e.g. SELECT SNOWFLAKE.CORE.DUPLICATE_COUNT(SELECT SALESORDERID FROM ...) -> number of duplicated values
        value = session.sql(f"SELECT SNOWFLAKE.CORE.{dmf}({query})").collect()[0][0]
        ok = value == expected
        failed += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  {desc}: {dmf} = {value} (expected {expected})")
    if failed:
        raise SystemExit(f"Source quality gate failed ({failed} checks) - DW load aborted")


# --------------------------------------------------------------------------------------------
# 2. Dimensions
#    Each dim_*() function returns a Snowpark DataFrame (a query, not data). main() saves it with save().
#    Common pattern in every function:
#      a) read source tables with src() and select only the needed columns, renaming them with
#         .alias() so column names are unique before joining (avoids "ambiguous column" errors)
#      b) join the pieces together - mostly LEFT joins so a missing lookup never drops a row
#      c) add a surrogate key with surrogate() and keep the source ID as the *ALTERNATEKEY column
# --------------------------------------------------------------------------------------------

# DAYNAME() returns 'Mon', 'Tue', ...; DECODE maps it to the full English day name.
DAY_NAMES = "DECODE(DAYNAME(FULLDATEALTERNATEKEY),'Mon','Monday','Tue','Tuesday','Wed','Wednesday'," \
            "'Thu','Thursday','Fri','Friday','Sat','Saturday','Sun','Sunday')"


def dim_date():
    """Calendar dimension: one row per day from DATE_START for DATE_DAYS days.

    There is no source table for dates, so rows are generated: session.generator() produces numbers
    0..N-1 (SEQ4) and DATEADD turns each number into a date.
    """
    d = session.generator(F.seq4().alias("N"), rowcount=DATE_DAYS).select(
        F.dateadd("day", col("N"), F.to_date(lit(DATE_START))).alias("FULLDATEALTERNATEKEY"))
    m = F.month(col("FULLDATEALTERNATEKEY"))
    y = F.year(col("FULLDATEALTERNATEKEY"))
    return d.select(
        date_key(col("FULLDATEALTERNATEKEY")).alias("DATEKEY"),
        col("FULLDATEALTERNATEKEY"),
        (F.dayofweek(col("FULLDATEALTERNATEKEY")) + 1).alias("DAYNUMBEROFWEEK"),  # Snowflake: Sunday=0, so +1 gives Sunday=1
        F.sql_expr(DAY_NAMES).alias("ENGLISHDAYNAMEOFWEEK"),
        F.dayofmonth(col("FULLDATEALTERNATEKEY")).alias("DAYNUMBEROFMONTH"),
        F.dayofyear(col("FULLDATEALTERNATEKEY")).alias("DAYNUMBEROFYEAR"),
        F.weekofyear(col("FULLDATEALTERNATEKEY")).alias("WEEKNUMBEROFYEAR"),
        F.to_char(col("FULLDATEALTERNATEKEY"), "MMMM").alias("ENGLISHMONTHNAME"),
        m.alias("MONTHNUMBEROFYEAR"),
        F.quarter(col("FULLDATEALTERNATEKEY")).alias("CALENDARQUARTER"),
        y.alias("CALENDARYEAR"),
        F.iff(m <= 6, lit(1), lit(2)).alias("CALENDARSEMESTER"),
        # AdventureWorks fiscal year starts 1 July: July-Sep = FQ1, ..., Apr-Jun = FQ4,
        # and July 2013 belongs to fiscal year 2014.
        (F.floor(((m + 5) % 12) / 3) + 1).cast("int").alias("FISCALQUARTER"),
        F.iff(m >= 7, y + 1, y).alias("FISCALYEAR"),
        F.iff(m >= 7, lit(1), lit(2)).alias("FISCALSEMESTER"),
    )


def dim_currency():
    """One row per currency (USD, EUR, ...). Business key = 3-letter currency code."""
    return src("SALES", "CURRENCY").select(
        surrogate("CURRENCYCODE").alias("CURRENCYKEY"),
        col("CURRENCYCODE").alias("CURRENCYALTERNATEKEY"),
        col("NAME").alias("CURRENCYNAME"))


def dim_sales_territory():
    """One row per sales territory, with its country name."""
    # GROUP is a reserved SQL word, so the source column must be referenced in double quotes
    t = src("SALES", "SALESTERRITORY").select("TERRITORYID", "NAME", "COUNTRYREGIONCODE", col('"GROUP"').alias("TGROUP"))
    cr = src("PERSON", "COUNTRYREGION").select(col("COUNTRYREGIONCODE").alias("CR_CODE"), col("NAME").alias("COUNTRY"))
    j = t.join(cr, t["COUNTRYREGIONCODE"] == cr["CR_CODE"], "left")
    return j.select(
        surrogate("TERRITORYID").alias("SALESTERRITORYKEY"),
        col("TERRITORYID").alias("SALESTERRITORYALTERNATEKEY"),
        col("NAME").alias("SALESTERRITORYREGION"),
        col("COUNTRY").alias("SALESTERRITORYCOUNTRY"),
        col("TGROUP").alias("SALESTERRITORYGROUP"))


def dim_geography():
    """One row per distinct location (country + state + city + postal code) found in the address table.

    Must be built after DIMSALESTERRITORY, because it looks up SALESTERRITORYKEY from it.
    """
    a = src("PERSON", "ADDRESS").select("CITY", "STATEPROVINCEID", "POSTALCODE")
    sp = src("PERSON", "STATEPROVINCE").select(
        col("STATEPROVINCEID").alias("SP_ID"), "STATEPROVINCECODE", col("NAME").alias("STATEPROVINCENAME"),
        col("COUNTRYREGIONCODE"), col("TERRITORYID"))
    cr = src("PERSON", "COUNTRYREGION").select(col("COUNTRYREGIONCODE").alias("CR_CODE"), col("NAME").alias("ENGLISHCOUNTRYREGIONNAME"))
    ter = tgt("DIMSALESTERRITORY").select("SALESTERRITORYKEY", "SALESTERRITORYALTERNATEKEY")
    j = (a.join(sp, a["STATEPROVINCEID"] == sp["SP_ID"])
          .join(cr, col("COUNTRYREGIONCODE") == cr["CR_CODE"])
          .join(ter, col("TERRITORYID") == ter["SALESTERRITORYALTERNATEKEY"], "left"))
    g = j.select("CITY", "STATEPROVINCECODE", "STATEPROVINCENAME", col("COUNTRYREGIONCODE"),
                 "ENGLISHCOUNTRYREGIONNAME", "POSTALCODE", "SALESTERRITORYKEY").distinct()  # many addresses share a location
    return g.select(
        surrogate("COUNTRYREGIONCODE", "STATEPROVINCECODE", "CITY", "POSTALCODE").alias("GEOGRAPHYKEY"),
        "CITY", "STATEPROVINCECODE", "STATEPROVINCENAME", "COUNTRYREGIONCODE", "ENGLISHCOUNTRYREGIONNAME",
        "POSTALCODE", "SALESTERRITORYKEY")


def address_geography():
    """ADDRESSID -> GEOGRAPHYKEY + address lines (used by DimCustomer / DimReseller).

    Finds each address's row in the saved DIMGEOGRAPHY by matching all four location columns.
    """
    a = src("PERSON", "ADDRESS").select(col("ADDRESSID").alias("A_ID"), "ADDRESSLINE1", "ADDRESSLINE2",
                                        col("CITY").alias("A_CITY"), col("STATEPROVINCEID").alias("A_SPID"),
                                        col("POSTALCODE").alias("A_POSTAL"))
    sp = src("PERSON", "STATEPROVINCE").select(col("STATEPROVINCEID").alias("SP_ID"),
                                               col("STATEPROVINCECODE").alias("A_SPCODE"),
                                               col("COUNTRYREGIONCODE").alias("A_CRCODE"))
    g = tgt("DIMGEOGRAPHY").select("GEOGRAPHYKEY", "CITY", "STATEPROVINCECODE", "COUNTRYREGIONCODE", "POSTALCODE")
    j = a.join(sp, a["A_SPID"] == sp["SP_ID"]).join(
        g, (col("A_CITY") == g["CITY"]) & (col("A_SPCODE") == g["STATEPROVINCECODE"])
        & (col("A_CRCODE") == g["COUNTRYREGIONCODE"]) & (col("A_POSTAL") == g["POSTALCODE"]), "left")
    return j.select("A_ID", "GEOGRAPHYKEY", "ADDRESSLINE1", "ADDRESSLINE2")


def entity_address(preferred_type_id):
    """One address per business entity, preferring the given address type.

    A person or store can have several addresses (Home, Billing, Shipping...). Sorting by
    "is it the preferred type?" (0 = yes, 1 = no) and keeping the first row picks the preferred
    address when it exists, and otherwise falls back to the lowest ADDRESSID.
    Address type IDs: 1=Billing, 2=Home, 3=Main Office, 4=Primary, 5=Shipping, 6=Archive.
    """
    bea = src("PERSON", "BUSINESSENTITYADDRESS").select(col("BUSINESSENTITYID").alias("BEA_ID"), "ADDRESSID", "ADDRESSTYPEID")
    bea = first_per(bea, "BEA_ID", F.iff(col("ADDRESSTYPEID") == preferred_type_id, lit(0), lit(1)), col("ADDRESSID"))
    ag = address_geography()
    return bea.join(ag, bea["ADDRESSID"] == ag["A_ID"], "left").select("BEA_ID", "GEOGRAPHYKEY", "ADDRESSLINE1", "ADDRESSLINE2")


def person_contact():
    """Return two DataFrames: one email per person and one phone per person (first by ID)."""
    email = first_per(src("PERSON", "EMAILADDRESS").select(col("BUSINESSENTITYID").alias("E_ID"), "EMAILADDRESS", "EMAILADDRESSID"),
                      "E_ID", col("EMAILADDRESSID"))
    phone = first_per(src("PERSON", "PERSONPHONE").select(col("BUSINESSENTITYID").alias("PH_ID"), col("PHONENUMBER").alias("PHONE"),
                                                          "PHONENUMBERTYPEID"), "PH_ID", col("PHONENUMBERTYPEID"))
    return email.select("E_ID", "EMAILADDRESS"), phone.select("PH_ID", "PHONE")


def dim_customer():
    """One row per INDIVIDUAL (internet) customer.

    In the source, Sales.Customer holds both individuals and stores:
      PERSONID set and STOREID empty -> individual customer (kept here)
      STOREID set                    -> reseller / store contact (handled by dim_reseller)
    Customer attributes such as income and education live in the Person.Demographics XML column.
    """
    c = src("SALES", "CUSTOMER").filter(col("PERSONID").is_not_null() & col("STOREID").is_null()) \
        .select("PERSONID", col("ACCOUNTNUMBER").alias("CUSTOMERALTERNATEKEY"))
    p = src("PERSON", "PERSON").select(
        col("BUSINESSENTITYID").alias("P_ID"), "TITLE", "FIRSTNAME", "MIDDLENAME", "LASTNAME", "NAMESTYLE", "SUFFIX",
        # XML dates look like '1961-02-23Z': keep the first 10 characters, TRY_TO_DATE returns NULL instead of failing
        # TRY_TO_NUMBER is used the same way for numeric XML values
        F.try_to_date(F.left(xml_value("DEMOGRAPHICS", "BirthDate"), lit(10))).alias("BIRTHDATE"),
        xml_value("DEMOGRAPHICS", "MaritalStatus").alias("MARITALSTATUS"),
        xml_value("DEMOGRAPHICS", "Gender").alias("GENDER"),
        xml_value("DEMOGRAPHICS", "YearlyIncome").alias("YEARLYINCOME"),
        F.sql_expr("TRY_TO_NUMBER(XMLGET(PARSE_XML(DEMOGRAPHICS),'TotalChildren'):\"$\"::STRING)").alias("TOTALCHILDREN"),
        F.sql_expr("TRY_TO_NUMBER(XMLGET(PARSE_XML(DEMOGRAPHICS),'NumberChildrenAtHome'):\"$\"::STRING)").alias("NUMBERCHILDRENATHOME"),
        xml_value("DEMOGRAPHICS", "Education").alias("ENGLISHEDUCATION"),
        xml_value("DEMOGRAPHICS", "Occupation").alias("ENGLISHOCCUPATION"),
        xml_value("DEMOGRAPHICS", "HomeOwnerFlag").alias("HOUSEOWNERFLAG"),
        F.sql_expr("TRY_TO_NUMBER(XMLGET(PARSE_XML(DEMOGRAPHICS),'NumberCarsOwned'):\"$\"::STRING)").alias("NUMBERCARSOWNED"),
        F.try_to_date(F.left(xml_value("DEMOGRAPHICS", "DateFirstPurchase"), lit(10))).alias("DATEFIRSTPURCHASE"),
        xml_value("DEMOGRAPHICS", "CommuteDistance").alias("COMMUTEDISTANCE"))
    email, phone = person_contact()
    addr = entity_address(2)  # 2 = Home
    # inner join to Person (every customer must be a person); LEFT joins for optional contact details
    j = (c.join(p, c["PERSONID"] == p["P_ID"])
          .join(email, col("PERSONID") == email["E_ID"], "left")
          .join(phone, col("PERSONID") == phone["PH_ID"], "left")
          .join(addr, col("PERSONID") == addr["BEA_ID"], "left"))
    return j.select(
        surrogate("CUSTOMERALTERNATEKEY").alias("CUSTOMERKEY"), "GEOGRAPHYKEY", "CUSTOMERALTERNATEKEY",
        "TITLE", "FIRSTNAME", "MIDDLENAME", "LASTNAME", "NAMESTYLE", "BIRTHDATE", "MARITALSTATUS", "SUFFIX", "GENDER",
        "EMAILADDRESS", "YEARLYINCOME", "TOTALCHILDREN", "NUMBERCHILDRENATHOME", "ENGLISHEDUCATION", "ENGLISHOCCUPATION",
        "HOUSEOWNERFLAG", "NUMBERCARSOWNED", "ADDRESSLINE1", "ADDRESSLINE2", "PHONE", "DATEFIRSTPURCHASE", "COMMUTEDISTANCE")


def dim_reseller():
    """One row per store (reseller). Business key = store's BusinessEntityID.

    Store details (annual sales, bank, specialty...) come from the Store.Demographics XML column.
    """
    s = src("SALES", "STORE").select(
        col("BUSINESSENTITYID").alias("S_ID"), col("NAME").alias("RESELLERNAME"),
        xml_value("DEMOGRAPHICS", "BusinessType").alias("BUSINESSTYPE"),
        F.sql_expr("TRY_TO_NUMBER(XMLGET(PARSE_XML(DEMOGRAPHICS),'NumberEmployees'):\"$\"::STRING)").alias("NUMBEREMPLOYEES"),
        xml_value("DEMOGRAPHICS", "Specialty").alias("PRODUCTLINE"),
        F.sql_expr("TRY_TO_NUMBER(XMLGET(PARSE_XML(DEMOGRAPHICS),'AnnualSales'):\"$\"::STRING, 19, 4)").alias("ANNUALSALES"),
        F.sql_expr("TRY_TO_NUMBER(XMLGET(PARSE_XML(DEMOGRAPHICS),'AnnualRevenue'):\"$\"::STRING, 19, 4)").alias("ANNUALREVENUE"),
        xml_value("DEMOGRAPHICS", "BankName").alias("BANKNAME"),
        F.sql_expr("TRY_TO_NUMBER(XMLGET(PARSE_XML(DEMOGRAPHICS),'YearOpened'):\"$\"::STRING)").alias("YEAROPENED"))
    addr = entity_address(3)  # 3 = Main Office
    j = s.join(addr, s["S_ID"] == addr["BEA_ID"], "left")
    return j.select(
        surrogate("S_ID").alias("RESELLERKEY"), "GEOGRAPHYKEY", col("S_ID").alias("RESELLERALTERNATEKEY"),
        "BUSINESSTYPE", "RESELLERNAME", "NUMBEREMPLOYEES", "PRODUCTLINE", "ADDRESSLINE1", "ADDRESSLINE2",
        "ANNUALSALES", "BANKNAME", "ANNUALREVENUE", "YEAROPENED")


def dim_employee():
    """One row per employee, with manager link, current pay rate, current department and sales territory.

    Manager (PARENTEMPLOYEEKEY): the source stores the org chart as a path, e.g. '/1/2/' means
    "2nd report of the 1st report of the CEO". Removing the last step ('/1/2/' -> '/1/') gives the
    manager's path, which is then matched back to an employee to get the manager's surrogate key.
    """
    e = src("HUMANRESOURCES", "EMPLOYEE").select(
        col("BUSINESSENTITYID").alias("EMP_ID"), col("NATIONALIDNUMBER").alias("EMPLOYEENATIONALIDALTERNATEKEY"),
        "LOGINID", col("JOBTITLE").alias("TITLE"), "HIREDATE", "BIRTHDATE", "MARITALSTATUS", "GENDER", "SALARIEDFLAG",
        "VACATIONHOURS", "SICKLEAVEHOURS", "CURRENTFLAG",
        # hierarchyid path of the manager: '/1/2/' -> '/1/'; the CEO (NULL node) is treated as '/'
        F.iff(col("ORGANIZATIONNODE").is_null(), lit(None),
              F.regexp_replace(col("ORGANIZATIONNODE"), lit("[0-9]+/$"), lit(""))).alias("PARENTNODE"))
    # path -> employee key lookup. Uses the same surrogate() ordering as EMPLOYEEKEY below, so the keys line up.
    # A separate session.table() call is used so Snowpark treats this as a new DataFrame (not a self-join).
    keys = src("HUMANRESOURCES", "EMPLOYEE").select(
        F.coalesce(col("ORGANIZATIONNODE"), lit("/")).alias("P_NODE"),
        surrogate("BUSINESSENTITYID").alias("PARENTEMPLOYEEKEY"))
    p = src("PERSON", "PERSON").select(col("BUSINESSENTITYID").alias("P_ID"), "FIRSTNAME", "LASTNAME", "MIDDLENAME", "NAMESTYLE")
    email, phone = person_contact()
    # latest pay rate: newest RATECHANGEDATE first
    pay = first_per(src("HUMANRESOURCES", "EMPLOYEEPAYHISTORY").select(
        col("BUSINESSENTITYID").alias("PAY_ID"), "RATECHANGEDATE", col("RATE").alias("BASERATE"), "PAYFREQUENCY"),
        "PAY_ID", col("RATECHANGEDATE").desc())
    edh = src("HUMANRESOURCES", "EMPLOYEEDEPARTMENTHISTORY").select(
        col("BUSINESSENTITYID").alias("D_EMP"), "DEPARTMENTID", "STARTDATE", "ENDDATE")
    # current department: the open-ended assignment (ENDDATE is NULL) wins, otherwise the most recent one
    edh = first_per(edh, "D_EMP", F.iff(col("ENDDATE").is_null(), lit(0), lit(1)), col("STARTDATE").desc())
    dept = src("HUMANRESOURCES", "DEPARTMENT").select(col("DEPARTMENTID").alias("DEPT_ID"), col("NAME").alias("DEPARTMENTNAME"))
    sp = src("SALES", "SALESPERSON").select(col("BUSINESSENTITYID").alias("SP_ID"), col("TERRITORYID").alias("SP_TERR"))
    ter = tgt("DIMSALESTERRITORY").select("SALESTERRITORYKEY", "SALESTERRITORYALTERNATEKEY")
    j = (e.join(p, e["EMP_ID"] == p["P_ID"])
          .join(keys, col("PARENTNODE") == keys["P_NODE"], "left")
          .join(email, col("EMP_ID") == email["E_ID"], "left")
          .join(phone, col("EMP_ID") == phone["PH_ID"], "left")
          .join(pay, col("EMP_ID") == pay["PAY_ID"], "left")
          .join(edh, col("EMP_ID") == edh["D_EMP"], "left")
          .join(dept, col("DEPARTMENTID") == dept["DEPT_ID"], "left")
          .join(sp, col("EMP_ID") == sp["SP_ID"], "left")
          .join(ter, col("SP_TERR") == ter["SALESTERRITORYALTERNATEKEY"], "left"))
    return j.select(
        surrogate("EMP_ID").alias("EMPLOYEEKEY"), "PARENTEMPLOYEEKEY", "EMPLOYEENATIONALIDALTERNATEKEY", "SALESTERRITORYKEY",
        "FIRSTNAME", "LASTNAME", "MIDDLENAME", "NAMESTYLE", "TITLE", "HIREDATE", "BIRTHDATE", "LOGINID", "EMAILADDRESS", "PHONE",
        "MARITALSTATUS", "SALARIEDFLAG", "GENDER", "PAYFREQUENCY", "BASERATE", "VACATIONHOURS", "SICKLEAVEHOURS", "CURRENTFLAG",
        # SALESPERSONFLAG is TRUE when the employee also exists in Sales.SalesPerson
        col("SP_ID").is_not_null().alias("SALESPERSONFLAG"), "DEPARTMENTNAME", "STARTDATE", "ENDDATE",
        F.iff(col("CURRENTFLAG"), lit("Current"), lit(None)).alias("STATUS"))


def dim_product_category():
    """Top level of the product hierarchy: Bikes, Components, Clothing, Accessories."""
    return src("PRODUCTION", "PRODUCTCATEGORY").select(
        surrogate("PRODUCTCATEGORYID").alias("PRODUCTCATEGORYKEY"),
        col("PRODUCTCATEGORYID").alias("PRODUCTCATEGORYALTERNATEKEY"),
        col("NAME").alias("ENGLISHPRODUCTCATEGORYNAME"))


def dim_product_subcategory():
    """Middle level of the product hierarchy (e.g. Mountain Bikes), linked to its category's surrogate key."""
    s = src("PRODUCTION", "PRODUCTSUBCATEGORY").select("PRODUCTSUBCATEGORYID", "PRODUCTCATEGORYID", "NAME")
    c = tgt("DIMPRODUCTCATEGORY").select("PRODUCTCATEGORYKEY", "PRODUCTCATEGORYALTERNATEKEY")
    j = s.join(c, s["PRODUCTCATEGORYID"] == c["PRODUCTCATEGORYALTERNATEKEY"], "left")
    return j.select(
        surrogate("PRODUCTSUBCATEGORYID").alias("PRODUCTSUBCATEGORYKEY"),
        col("PRODUCTSUBCATEGORYID").alias("PRODUCTSUBCATEGORYALTERNATEKEY"),
        col("NAME").alias("ENGLISHPRODUCTSUBCATEGORYNAME"), "PRODUCTCATEGORYKEY")


def dim_product():
    """One row per product (current values only - price/cost history is not kept as extra rows).

    Business key = PRODUCTNUMBER (e.g. 'BK-M82B-38'). Also adds the model name and the English
    description, which is found through ProductModel -> ProductModelProductDescriptionCulture.
    """
    p = src("PRODUCTION", "PRODUCT").select(
        "PRODUCTID", col("PRODUCTNUMBER").alias("PRODUCTALTERNATEKEY"), col("PRODUCTSUBCATEGORYID").alias("P_SUBCAT"),
        col("PRODUCTMODELID").alias("P_MODEL"), "WEIGHTUNITMEASURECODE", "SIZEUNITMEASURECODE",
        col("NAME").alias("ENGLISHPRODUCTNAME"), "STANDARDCOST", "FINISHEDGOODSFLAG", "COLOR", "SAFETYSTOCKLEVEL",
        "REORDERPOINT", "LISTPRICE", "SIZE", "WEIGHT", "DAYSTOMANUFACTURE", "PRODUCTLINE", "CLASS", "STYLE",
        col("SELLSTARTDATE").alias("STARTDATE"), col("SELLENDDATE").alias("ENDDATE"))
    sub = tgt("DIMPRODUCTSUBCATEGORY").select("PRODUCTSUBCATEGORYKEY", "PRODUCTSUBCATEGORYALTERNATEKEY")
    model = src("PRODUCTION", "PRODUCTMODEL").select(col("PRODUCTMODELID").alias("M_ID"), col("NAME").alias("MODELNAME"))
    # CULTUREID is a fixed-width code padded with spaces ('en    '), so TRIM before comparing
    pmc = src("PRODUCTION", "PRODUCTMODELPRODUCTDESCRIPTIONCULTURE").filter(F.trim(col("CULTUREID")) == "en") \
        .select(col("PRODUCTMODELID").alias("PMC_MODEL"), "PRODUCTDESCRIPTIONID")
    desc = src("PRODUCTION", "PRODUCTDESCRIPTION").select(col("PRODUCTDESCRIPTIONID").alias("D_ID"),
                                                          col("DESCRIPTION").alias("ENGLISHDESCRIPTION"))
    en_desc = pmc.join(desc, pmc["PRODUCTDESCRIPTIONID"] == desc["D_ID"]).select("PMC_MODEL", "ENGLISHDESCRIPTION")
    j = (p.join(sub, p["P_SUBCAT"] == sub["PRODUCTSUBCATEGORYALTERNATEKEY"], "left")
          .join(model, col("P_MODEL") == model["M_ID"], "left")
          .join(en_desc, col("P_MODEL") == en_desc["PMC_MODEL"], "left"))
    return j.select(
        surrogate("PRODUCTID").alias("PRODUCTKEY"), "PRODUCTALTERNATEKEY", "PRODUCTSUBCATEGORYKEY",
        "WEIGHTUNITMEASURECODE", "SIZEUNITMEASURECODE", "ENGLISHPRODUCTNAME", "STANDARDCOST", "FINISHEDGOODSFLAG",
        "COLOR", "SAFETYSTOCKLEVEL", "REORDERPOINT", "LISTPRICE", "SIZE", "WEIGHT", "DAYSTOMANUFACTURE", "PRODUCTLINE",
        "CLASS", "STYLE", "MODELNAME", "ENGLISHDESCRIPTION", "STARTDATE", "ENDDATE",
        F.iff(col("ENDDATE").is_null(), lit("Current"), lit(None)).alias("STATUS"))  # still on sale -> 'Current'


def dim_promotion():
    """One row per special offer / discount (source: Sales.SpecialOffer)."""
    return src("SALES", "SPECIALOFFER").select(
        surrogate("SPECIALOFFERID").alias("PROMOTIONKEY"), col("SPECIALOFFERID").alias("PROMOTIONALTERNATEKEY"),
        col("DESCRIPTION").alias("ENGLISHPROMOTIONNAME"), "DISCOUNTPCT", col("TYPE").alias("ENGLISHPROMOTIONTYPE"),
        col("CATEGORY").alias("ENGLISHPROMOTIONCATEGORY"), "STARTDATE", "ENDDATE", "MINQTY", "MAXQTY")


def dim_sales_reason():
    """Why customers bought (Price, Review, Promotion...). Used by FactInternetSalesReason."""
    return src("SALES", "SALESREASON").select(
        surrogate("SALESREASONID").alias("SALESREASONKEY"), col("SALESREASONID").alias("SALESREASONALTERNATEKEY"),
        col("NAME").alias("SALESREASONNAME"), col("REASONTYPE").alias("SALESREASONREASONTYPE"))


# --------------------------------------------------------------------------------------------
# 3. Facts
#    Facts are built AFTER all dimensions are saved, because every fact row needs surrogate keys
#    looked up from the saved dimension tables (tgt(...)).
#    Lookup pattern: source ID -> business key -> dimension row -> surrogate key.
#    LEFT joins are used so a missing lookup gives a NULL key instead of silently dropping the row;
#    the NULL_COUNT / REFERENTIAL_INTEGRITY_COUNT DMFs in step 5 then report any such problem.
# --------------------------------------------------------------------------------------------
def product_key_map():
    """Source PRODUCTID -> PRODUCTKEY (via PRODUCTNUMBER), plus current standard cost as a fallback cost."""
    p = src("PRODUCTION", "PRODUCT").select(col("PRODUCTID").alias("MAP_PID"), col("PRODUCTNUMBER").alias("MAP_PNUM"),
                                            col("STANDARDCOST").alias("MAP_STDCOST"))
    d = tgt("DIMPRODUCT").select("PRODUCTKEY", "PRODUCTALTERNATEKEY")
    return p.join(d, p["MAP_PNUM"] == d["PRODUCTALTERNATEKEY"]).select("MAP_PID", "MAP_STDCOST", "PRODUCTKEY")


def employee_key_map():
    """Source BUSINESSENTITYID (employee / sales person ID) -> EMPLOYEEKEY (via national ID number)."""
    e = src("HUMANRESOURCES", "EMPLOYEE").select(col("BUSINESSENTITYID").alias("MAP_EID"), col("NATIONALIDNUMBER").alias("MAP_NID"))
    d = tgt("DIMEMPLOYEE").select("EMPLOYEEKEY", "EMPLOYEENATIONALIDALTERNATEKEY")
    return e.join(d, e["MAP_NID"] == d["EMPLOYEENATIONALIDALTERNATEKEY"]).select("MAP_EID", "EMPLOYEEKEY")


def sales_lines(online):
    """Order lines (internet or reseller) with all shared dimension keys and measures.

    online=True  -> orders placed on the website  (ONLINEORDERFLAG = TRUE)  -> FactInternetSales
    online=False -> orders placed by resellers    (ONLINEORDERFLAG = FALSE) -> FactResellerSales
    Grain (one row =) one order line from Sales.SalesOrderDetail. Header values such as order date,
    territory and currency are copied onto each line.
    """
    h = src("SALES", "SALESORDERHEADER").filter(col("ONLINEORDERFLAG") == online).select(
        col("SALESORDERID").alias("H_SOID"), "REVISIONNUMBER", "ORDERDATE", "DUEDATE", "SHIPDATE", "SALESORDERNUMBER",
        col("PURCHASEORDERNUMBER").alias("CUSTOMERPONUMBER"), col("CUSTOMERID").alias("H_CUST"),
        col("SALESPERSONID").alias("H_SP"), col("TERRITORYID").alias("H_TERR"), col("CURRENCYRATEID").alias("H_CRID"),
        col("SUBTOTAL").alias("H_SUBTOTAL"), col("TAXAMT").alias("H_TAX"), col("FREIGHT").alias("H_FREIGHT"))
    d = src("SALES", "SALESORDERDETAIL").select(
        "SALESORDERID", "SALESORDERDETAILID", "CARRIERTRACKINGNUMBER", "ORDERQTY", col("PRODUCTID").alias("D_PID"),
        col("SPECIALOFFERID").alias("D_OFFER"), "UNITPRICE", "UNITPRICEDISCOUNT", "LINETOTAL")
    rate = src("SALES", "CURRENCYRATE").select(col("CURRENCYRATEID").alias("R_ID"), col("TOCURRENCYCODE").alias("R_CODE"))
    cur = tgt("DIMCURRENCY").select("CURRENCYKEY", "CURRENCYALTERNATEKEY")
    prod = product_key_map()
    promo = tgt("DIMPROMOTION").select("PROMOTIONKEY", "PROMOTIONALTERNATEKEY")
    ter = tgt("DIMSALESTERRITORY").select("SALESTERRITORYKEY", "SALESTERRITORYALTERNATEKEY")
    # Product cost history: each row is valid from STARTDATE to ENDDATE; an open-ended row (ENDDATE NULL)
    # is given a far-future end date so the BETWEEN-style join below works for current costs too.
    cost = src("PRODUCTION", "PRODUCTCOSTHISTORY").select(
        col("PRODUCTID").alias("C_PID"), col("STARTDATE").alias("C_START"),
        F.coalesce(col("ENDDATE"), F.to_timestamp(lit("9999-12-31"))).alias("C_END"), col("STANDARDCOST").alias("C_COST"))

    j = (d.join(h, d["SALESORDERID"] == h["H_SOID"])
          .join(rate, col("H_CRID") == rate["R_ID"], "left")
          # orders without a currency rate were billed in US dollars
          .join(cur, F.coalesce(col("R_CODE"), lit("USD")) == cur["CURRENCYALTERNATEKEY"], "left")
          .join(prod, col("D_PID") == prod["MAP_PID"], "left")
          .join(promo, col("D_OFFER") == promo["PROMOTIONALTERNATEKEY"], "left")
          .join(ter, col("H_TERR") == ter["SALESTERRITORYALTERNATEKEY"], "left")
          # standard cost that was effective on the order date (falls back to current product cost)
          .join(cost, (col("D_PID") == cost["C_PID"]) & (col("ORDERDATE") >= cost["C_START"]) & (col("ORDERDATE") <= cost["C_END"]), "left"))

    std_cost = F.coalesce(col("C_COST"), col("MAP_STDCOST"))
    extended = col("ORDERQTY") * col("UNITPRICE")  # price before discount
    # Tax and freight are stored once per ORDER in the header. Each line gets its share in proportion
    # to its value (line total / order subtotal), so the lines of one order add back up to the header amounts.
    share = F.iff(col("H_SUBTOTAL") == 0, lit(0), col("LINETOTAL") / col("H_SUBTOTAL"))
    # SALESORDERLINENUMBER = 1, 2, 3... within each order
    line_no = F.row_number().over(Window.partition_by(col("SALESORDERID")).order_by(col("SALESORDERDETAILID")))
    return j.select(
        "PRODUCTKEY", date_key(col("ORDERDATE")).alias("ORDERDATEKEY"), date_key(col("DUEDATE")).alias("DUEDATEKEY"),
        # H_CUST / H_SP are source IDs passed through so the internet / reseller functions can add their own keys
        date_key(col("SHIPDATE")).alias("SHIPDATEKEY"), "H_CUST", "H_SP", "PROMOTIONKEY", "CURRENCYKEY", "SALESTERRITORYKEY",
        "SALESORDERNUMBER", line_no.alias("SALESORDERLINENUMBER"), "REVISIONNUMBER",
        col("ORDERQTY").alias("ORDERQUANTITY"), "UNITPRICE", F.round(extended, 4).alias("EXTENDEDAMOUNT"),
        col("UNITPRICEDISCOUNT").alias("UNITPRICEDISCOUNTPCT"),
        F.round(extended * col("UNITPRICEDISCOUNT"), 4).alias("DISCOUNTAMOUNT"),
        std_cost.alias("PRODUCTSTANDARDCOST"), F.round(std_cost * col("ORDERQTY"), 4).alias("TOTALPRODUCTCOST"),
        col("LINETOTAL").alias("SALESAMOUNT"),  # keep full source precision (6 dp) so totals reconcile exactly
        F.round(col("H_TAX") * share, 4).alias("TAXAMT"), F.round(col("H_FREIGHT") * share, 4).alias("FREIGHT"),
        "CARRIERTRACKINGNUMBER", "CUSTOMERPONUMBER",
        F.to_date(col("ORDERDATE")).alias("ORDERDATE"), F.to_date(col("DUEDATE")).alias("DUEDATE"),
        F.to_date(col("SHIPDATE")).alias("SHIPDATE"))


# Column lists shared by both sales facts, so FactInternetSales and FactResellerSales keep the same layout
MEASURES = ["ORDERQUANTITY", "UNITPRICE", "EXTENDEDAMOUNT", "UNITPRICEDISCOUNTPCT", "DISCOUNTAMOUNT", "PRODUCTSTANDARDCOST",
            "TOTALPRODUCTCOST", "SALESAMOUNT", "TAXAMT", "FREIGHT", "CARRIERTRACKINGNUMBER", "CUSTOMERPONUMBER",
            "ORDERDATE", "DUEDATE", "SHIPDATE"]
LINE_KEYS = ["PRODUCTKEY", "ORDERDATEKEY", "DUEDATEKEY", "SHIPDATEKEY"]
ORDER_COLS = ["PROMOTIONKEY", "CURRENCYKEY", "SALESTERRITORYKEY", "SALESORDERNUMBER", "SALESORDERLINENUMBER", "REVISIONNUMBER"]


def fact_internet_sales():
    """Internet order lines + CUSTOMERKEY (source CustomerID -> account number -> DimCustomer)."""
    lines = sales_lines(True)
    cust = src("SALES", "CUSTOMER").select(col("CUSTOMERID").alias("C_ID"), col("ACCOUNTNUMBER").alias("C_ACCT"))
    dc = tgt("DIMCUSTOMER").select("CUSTOMERKEY", "CUSTOMERALTERNATEKEY")
    cmap = cust.join(dc, cust["C_ACCT"] == dc["CUSTOMERALTERNATEKEY"]).select("C_ID", "CUSTOMERKEY")
    j = lines.join(cmap, lines["H_CUST"] == cmap["C_ID"], "left")
    return j.select(*LINE_KEYS, "CUSTOMERKEY", *ORDER_COLS, *MEASURES)


def fact_reseller_sales():
    """Reseller order lines + RESELLERKEY (customer's store -> DimReseller) + EMPLOYEEKEY (sales person)."""
    lines = sales_lines(False)
    cust = src("SALES", "CUSTOMER").select(col("CUSTOMERID").alias("C_ID"), col("STOREID").alias("C_STORE"))
    dr = tgt("DIMRESELLER").select("RESELLERKEY", "RESELLERALTERNATEKEY")
    rmap = cust.join(dr, cust["C_STORE"] == dr["RESELLERALTERNATEKEY"]).select("C_ID", "RESELLERKEY")
    emap = employee_key_map()
    j = lines.join(rmap, lines["H_CUST"] == rmap["C_ID"], "left").join(emap, col("H_SP") == emap["MAP_EID"], "left")
    return j.select(*LINE_KEYS, "RESELLERKEY", "EMPLOYEEKEY", *ORDER_COLS, *MEASURES)


def fact_internet_sales_reason():
    """One row per internet order LINE per sales reason.

    The source records reasons per ORDER; joining to the saved FACTINTERNETSALES copies each reason
    onto every line of that order (same grain as the original AdventureWorksDW).
    Must be built after FACTINTERNETSALES.
    """
    hsr = src("SALES", "SALESORDERHEADERSALESREASON").select(col("SALESORDERID").alias("R_SOID"), col("SALESREASONID").alias("R_REASON"))
    h = src("SALES", "SALESORDERHEADER").select(col("SALESORDERID").alias("H_SOID"), col("SALESORDERNUMBER").alias("H_SONUM"))
    reason = tgt("DIMSALESREASON").select("SALESREASONKEY", "SALESREASONALTERNATEKEY")
    fis = tgt("FACTINTERNETSALES").select("SALESORDERNUMBER", "SALESORDERLINENUMBER")
    j = (hsr.join(h, hsr["R_SOID"] == h["H_SOID"])
            .join(reason, col("R_REASON") == reason["SALESREASONALTERNATEKEY"], "left")
            .join(fis, col("H_SONUM") == fis["SALESORDERNUMBER"]))
    return j.select("SALESORDERNUMBER", "SALESORDERLINENUMBER", "SALESREASONKEY")


def fact_currency_rate():
    """Daily USD -> other-currency exchange rates (average and end-of-day)."""
    r = src("SALES", "CURRENCYRATE").select("TOCURRENCYCODE", "CURRENCYRATEDATE", "AVERAGERATE", "ENDOFDAYRATE")
    cur = tgt("DIMCURRENCY").select("CURRENCYKEY", "CURRENCYALTERNATEKEY")
    j = r.join(cur, r["TOCURRENCYCODE"] == cur["CURRENCYALTERNATEKEY"], "left")
    return j.select("CURRENCYKEY", date_key(col("CURRENCYRATEDATE")).alias("DATEKEY"), "AVERAGERATE", "ENDOFDAYRATE",
                    F.to_date(col("CURRENCYRATEDATE")).alias("DATE"))


def fact_sales_quota():
    """Quarterly sales targets per sales person (source: Sales.SalesPersonQuotaHistory)."""
    q = src("SALES", "SALESPERSONQUOTAHISTORY").select(col("BUSINESSENTITYID").alias("Q_EID"), "QUOTADATE", "SALESQUOTA")
    emap = employee_key_map()
    j = q.join(emap, q["Q_EID"] == emap["MAP_EID"], "left")
    return j.select(
        surrogate("Q_EID", "QUOTADATE").alias("SALESQUOTAKEY"), "EMPLOYEEKEY", date_key(col("QUOTADATE")).alias("DATEKEY"),
        F.year(col("QUOTADATE")).alias("CALENDARYEAR"), F.quarter(col("QUOTADATE")).alias("CALENDARQUARTER"),
        col("SALESQUOTA").alias("SALESAMOUNTQUOTA"), F.to_date(col("QUOTADATE")).alias("DATE"))


def fact_product_inventory():
    """Daily stock movements per product with a running stock balance.

    The source has no daily stock snapshots, so this is derived from inventory transactions
    (current + archive tables). Grain: one row per product per day that had at least one movement.
    """
    cols = ["PRODUCTID", "TRANSACTIONDATE", "TRANSACTIONTYPE", "QUANTITY", "ACTUALCOST"]
    # union_all stacks the two tables on top of each other (they have the same columns)
    tx = src("PRODUCTION", "TRANSACTIONHISTORY").select(*cols).union_all(src("PRODUCTION", "TRANSACTIONHISTORYARCHIVE").select(*cols))
    # W = work order (produced), P = purchase order (received) -> units in; S = sales order -> units out
    daily = tx.group_by(col("PRODUCTID"), F.to_date(col("TRANSACTIONDATE")).alias("MOVEMENTDATE")).agg(
        F.sum(F.iff(col("TRANSACTIONTYPE").isin("W", "P"), col("QUANTITY"), lit(0))).alias("UNITSIN"),
        F.sum(F.iff(col("TRANSACTIONTYPE") == "S", col("QUANTITY"), lit(0))).alias("UNITSOUT"),
        F.round(F.avg(col("ACTUALCOST")), 4).alias("UNITCOST"))
    # Running total window: for each product, add up (in - out) from its first day up to the current row
    running = Window.partition_by(col("PRODUCTID")).order_by(col("MOVEMENTDATE")) \
        .rows_between(Window.UNBOUNDED_PRECEDING, Window.CURRENT_ROW)
    pmap = product_key_map()
    j = daily.join(pmap, daily["PRODUCTID"] == pmap["MAP_PID"], "left")
    return j.select(
        "PRODUCTKEY", date_key(col("MOVEMENTDATE")).alias("DATEKEY"), "MOVEMENTDATE", "UNITCOST", "UNITSIN", "UNITSOUT",
        F.sum(col("UNITSIN") - col("UNITSOUT")).over(running).alias("UNITSBALANCE"))


def fact_additional_international_product_description():
    """Product descriptions in languages other than English (Arabic, French, Hebrew, Thai, Chinese).

    Descriptions are stored per product MODEL, so every product of that model gets the description.
    """
    pmc = src("PRODUCTION", "PRODUCTMODELPRODUCTDESCRIPTIONCULTURE").filter(F.trim(col("CULTUREID")) != "en") \
        .select(col("PRODUCTMODELID").alias("PMC_MODEL"), col("PRODUCTDESCRIPTIONID").alias("PMC_DESC"),
                F.trim(col("CULTUREID")).alias("CULTURENAME"))
    desc = src("PRODUCTION", "PRODUCTDESCRIPTION").select(col("PRODUCTDESCRIPTIONID").alias("D_ID"),
                                                          col("DESCRIPTION").alias("PRODUCTDESCRIPTION"))
    p = src("PRODUCTION", "PRODUCT").select(col("PRODUCTID").alias("P_ID"), col("PRODUCTMODELID").alias("P_MODEL"))
    pmap = product_key_map()
    j = (p.join(pmc, p["P_MODEL"] == pmc["PMC_MODEL"])
          .join(desc, col("PMC_DESC") == desc["D_ID"])
          .join(pmap, col("P_ID") == pmap["MAP_PID"]))
    return j.select("PRODUCTKEY", "CULTURENAME", "PRODUCTDESCRIPTION")


# Build order matters: dimensions referenced by later builds must be saved first.
# Each entry is (target table name, function that returns its DataFrame). main() walks this list in order.
# To add a new table: write a builder function and add it here after the tables it depends on.
BUILD_STEPS = [
    ("DIMDATE", dim_date), ("DIMCURRENCY", dim_currency), ("DIMSALESTERRITORY", dim_sales_territory),
    ("DIMGEOGRAPHY", dim_geography), ("DIMCUSTOMER", dim_customer), ("DIMRESELLER", dim_reseller),
    ("DIMEMPLOYEE", dim_employee), ("DIMPRODUCTCATEGORY", dim_product_category),
    ("DIMPRODUCTSUBCATEGORY", dim_product_subcategory), ("DIMPRODUCT", dim_product), ("DIMPROMOTION", dim_promotion),
    ("DIMSALESREASON", dim_sales_reason),
    ("FACTINTERNETSALES", fact_internet_sales), ("FACTRESELLERSALES", fact_reseller_sales),
    ("FACTINTERNETSALESREASON", fact_internet_sales_reason), ("FACTCURRENCYRATE", fact_currency_rate),
    ("FACTSALESQUOTA", fact_sales_quota), ("FACTPRODUCTINVENTORY", fact_product_inventory),
    ("FACTADDITIONALINTERNATIONALPRODUCTDESCRIPTION", fact_additional_international_product_description),
]

# --------------------------------------------------------------------------------------------
# 5. Data metric functions
#    The checks are defined as data (the dictionaries below) and turned into ALTER TABLE statements by
#    dmf_bindings(). Every check uses a Snowflake system DMF (SNOWFLAKE.CORE.*) plus an EXPECTATION:
#      ROW_COUNT                   -> table is not empty
#      NULL_COUNT                  -> key column has no blanks
#      DUPLICATE_COUNT             -> key / grain columns are unique
#      REFERENTIAL_INTEGRITY_COUNT -> every fact key exists in its dimension (no "orphan" rows)
#      NEGATIVE_COUNT / ZERO_COUNT -> amounts and rates are sensible
#      INVALID_EMAIL_COUNT         -> email addresses are well formed
#    To add a check, add it to EXTRA_DMFS (or the rule dictionaries) - no other code changes needed.
# --------------------------------------------------------------------------------------------
DIM_KEYS = {  # table: (surrogate key, alternate/business key)
    "DIMDATE": ("DATEKEY", "FULLDATEALTERNATEKEY"),
    "DIMCURRENCY": ("CURRENCYKEY", "CURRENCYALTERNATEKEY"),
    "DIMSALESTERRITORY": ("SALESTERRITORYKEY", "SALESTERRITORYALTERNATEKEY"),
    "DIMGEOGRAPHY": ("GEOGRAPHYKEY", None),
    "DIMCUSTOMER": ("CUSTOMERKEY", "CUSTOMERALTERNATEKEY"),
    "DIMRESELLER": ("RESELLERKEY", "RESELLERALTERNATEKEY"),
    "DIMEMPLOYEE": ("EMPLOYEEKEY", "EMPLOYEENATIONALIDALTERNATEKEY"),
    "DIMPRODUCTCATEGORY": ("PRODUCTCATEGORYKEY", "PRODUCTCATEGORYALTERNATEKEY"),
    "DIMPRODUCTSUBCATEGORY": ("PRODUCTSUBCATEGORYKEY", "PRODUCTSUBCATEGORYALTERNATEKEY"),
    "DIMPRODUCT": ("PRODUCTKEY", "PRODUCTALTERNATEKEY"),
    "DIMPROMOTION": ("PROMOTIONKEY", "PROMOTIONALTERNATEKEY"),
    "DIMSALESREASON": ("SALESREASONKEY", "SALESREASONALTERNATEKEY"),
}

# Foreign keys shared by both sales facts: (fact column, dimension table it must exist in)
SALES_FKS = [("PRODUCTKEY", "DIMPRODUCT"), ("ORDERDATEKEY", "DIMDATE"), ("DUEDATEKEY", "DIMDATE"),
             ("SHIPDATEKEY", "DIMDATE"), ("PROMOTIONKEY", "DIMPROMOTION"), ("CURRENCYKEY", "DIMCURRENCY"),
             ("SALESTERRITORYKEY", "DIMSALESTERRITORY")]
SALES_MEASURES = ["ORDERQUANTITY", "UNITPRICE", "EXTENDEDAMOUNT", "SALESAMOUNT", "TAXAMT", "FREIGHT", "TOTALPRODUCTCOST"]

FACT_RULES = {  # table: (foreign keys -> dimension, non-negative measures, unique grain columns)
    "FACTINTERNETSALES": (SALES_FKS + [("CUSTOMERKEY", "DIMCUSTOMER")], SALES_MEASURES,
                          ["SALESORDERNUMBER", "SALESORDERLINENUMBER"]),
    "FACTRESELLERSALES": (SALES_FKS + [("RESELLERKEY", "DIMRESELLER"), ("EMPLOYEEKEY", "DIMEMPLOYEE")], SALES_MEASURES,
                          ["SALESORDERNUMBER", "SALESORDERLINENUMBER"]),
    "FACTINTERNETSALESREASON": ([("SALESREASONKEY", "DIMSALESREASON")], [],
                                ["SALESORDERNUMBER", "SALESORDERLINENUMBER", "SALESREASONKEY"]),
    "FACTCURRENCYRATE": ([("CURRENCYKEY", "DIMCURRENCY"), ("DATEKEY", "DIMDATE")], ["AVERAGERATE", "ENDOFDAYRATE"],
                         ["CURRENCYKEY", "DATEKEY"]),
    "FACTSALESQUOTA": ([("EMPLOYEEKEY", "DIMEMPLOYEE"), ("DATEKEY", "DIMDATE")], ["SALESAMOUNTQUOTA"], ["SALESQUOTAKEY"]),
    "FACTPRODUCTINVENTORY": ([("PRODUCTKEY", "DIMPRODUCT"), ("DATEKEY", "DIMDATE")], ["UNITSIN", "UNITSOUT", "UNITCOST"],
                             ["PRODUCTKEY", "DATEKEY"]),
    "FACTADDITIONALINTERNATIONALPRODUCTDESCRIPTION": ([("PRODUCTKEY", "DIMPRODUCT")], [], ["PRODUCTKEY", "CULTURENAME"]),
}

# Table-specific checks that don't fit the generic rules above
EXTRA_DMFS = {
    "DIMCUSTOMER": ["SNOWFLAKE.CORE.INVALID_EMAIL_COUNT ON (EMAILADDRESS) EXPECTATION valid_emails (VALUE = 0)",
                    "SNOWFLAKE.CORE.NULL_COUNT ON (GEOGRAPHYKEY) EXPECTATION customer_has_geography (VALUE = 0)"],
    "DIMEMPLOYEE": ["SNOWFLAKE.CORE.INVALID_EMAIL_COUNT ON (EMAILADDRESS) EXPECTATION valid_emails (VALUE = 0)"],
    "DIMRESELLER": ["SNOWFLAKE.CORE.NULL_COUNT ON (GEOGRAPHYKEY) EXPECTATION reseller_has_geography (VALUE = 0)"],
    "DIMPRODUCT": ["SNOWFLAKE.CORE.NEGATIVE_COUNT ON (LISTPRICE) EXPECTATION non_negative_list_price (VALUE = 0)"],
    "FACTCURRENCYRATE": ["SNOWFLAKE.CORE.ZERO_COUNT ON (AVERAGERATE) EXPECTATION no_zero_rates (VALUE = 0)"],
}


def dmf_bindings(table):
    """Return the list of '<DMF> ON (<columns>) EXPECTATION <name> (<rule>)' clauses for one table.

    Each clause is later run as: ALTER TABLE <table> ADD DATA METRIC FUNCTION <clause>
    """
    b = ["SNOWFLAKE.CORE.ROW_COUNT ON () EXPECTATION not_empty (VALUE > 0)"]
    if table in DIM_KEYS:
        sk, ak = DIM_KEYS[table]
        b += [f"SNOWFLAKE.CORE.NULL_COUNT ON ({sk}) EXPECTATION no_null_key (VALUE = 0)",
              f"SNOWFLAKE.CORE.DUPLICATE_COUNT ON ({sk}) EXPECTATION unique_key (VALUE = 0)"]
        if ak:
            b.append(f"SNOWFLAKE.CORE.DUPLICATE_COUNT ON ({ak}) EXPECTATION unique_business_key (VALUE = 0)")
    if table in FACT_RULES:
        fks, measures, grain = FACT_RULES[table]
        for fk, dim in fks:
            dim_key = DIM_KEYS[dim][0]
            # TABLE(<dimension>(<key>)) tells REFERENTIAL_INTEGRITY_COUNT which table/column to check against
            b += [f"SNOWFLAKE.CORE.NULL_COUNT ON ({fk}) EXPECTATION no_null_{fk.lower()} (VALUE = 0)",
                  f"SNOWFLAKE.CORE.REFERENTIAL_INTEGRITY_COUNT ON ({fk}, TABLE({tgt_name(dim)}({dim_key}))) "
                  f"EXPECTATION no_orphan_{fk.lower()} (VALUE = 0)"]
        b += [f"SNOWFLAKE.CORE.NEGATIVE_COUNT ON ({m}) EXPECTATION non_negative_{m.lower()} (VALUE = 0)" for m in measures]
        b.append(f"SNOWFLAKE.CORE.DUPLICATE_COUNT ON ({', '.join(grain)}) EXPECTATION unique_grain (VALUE = 0)")
    return b + EXTRA_DMFS.get(table, [])


def attach_dmfs(tables):
    """Attach all DMFs to the built tables.

    The tables were just re-created by save(), which removes any DMFs from a previous run,
    so the DMFs are always attached fresh here.
    """
    print("\n[5] Attaching data metric functions")
    for table in tables:
        name = tgt_name(table)
        # The schedule must be set before DMFs can be added. TRIGGER_ON_CHANGES = Snowflake re-runs the checks
        # automatically whenever the table's data changes (e.g. the next time this script reloads it).
        session.sql(f"ALTER TABLE {name} SET DATA_METRIC_SCHEDULE = 'TRIGGER_ON_CHANGES'").collect()
        bindings = dmf_bindings(table)
        for b in bindings:
            session.sql(f"ALTER TABLE {name} ADD DATA METRIC FUNCTION {b}").collect()
        print(f"  {table}: {len(bindings)} DMFs", flush=True)


# --------------------------------------------------------------------------------------------
# 6. Evaluate + reconcile
#    Scheduled DMF results arrive asynchronously, so the script also evaluates every expectation
#    immediately and prints the result. It then compares fact totals with the source (reconciliation).
# --------------------------------------------------------------------------------------------
def evaluate_expectations(tables):
    """Run every expectation now with SYSTEM$EVALUATE_DATA_QUALITY_EXPECTATIONS and print the violations."""
    print("\n[6] Expectation evaluation (SYSTEM$EVALUATE_DATA_QUALITY_EXPECTATIONS)")
    total = violated = 0
    for table in tables:
        rows = session.sql(
            f"SELECT * FROM TABLE(SYSTEM$EVALUATE_DATA_QUALITY_EXPECTATIONS(REF_ENTITY_NAME => '{tgt_name(table)}'))").collect()
        for r in rows:
            d = r.as_dict()
            total += 1
            # returned as a string ('TRUE'/'FALSE'), not a boolean
            if str(d.get("EXPECTATION_VIOLATED")).upper() == "TRUE":
                violated += 1
                print(f"  VIOLATED {table}.{d.get('EXPECTATION_NAME')}: {d.get('METRIC_NAME')} value={d.get('VALUE')}")
    print(f"  {total - violated}/{total} expectations met")
    return violated


def reconcile():
    """Check that no sales were lost or duplicated: row count and total sales must equal the source."""
    print("\n[6b] Reconciliation against source")
    h = src("SALES", "SALESORDERHEADER").select(col("SALESORDERID").alias("H_ID"), "ONLINEORDERFLAG")
    d = src("SALES", "SALESORDERDETAIL").select("SALESORDERID", "LINETOTAL")
    lines = d.join(h, d["SALESORDERID"] == h["H_ID"])
    ok = True
    for table, online in (("FACTINTERNETSALES", True), ("FACTRESELLERSALES", False)):
        s = lines.filter(col("ONLINEORDERFLAG") == online).agg(F.count(lit(1)), F.round(F.sum(col("LINETOTAL")), 2)).collect()[0]
        t = tgt(table).agg(F.count(lit(1)), F.round(F.sum(col("SALESAMOUNT")), 2)).collect()[0]
        match = s[0] == t[0] and s[1] == t[1]
        ok &= match
        print(f"  {'OK' if match else 'MISMATCH'}  {table}: rows source={s[0]} dw={t[0]}, sales source={s[1]} dw={t[1]}")
    return ok


def main():
    """Run all steps in order. Each step prints its progress so a failed run shows where it stopped."""
    global session
    # Credentials come from the saved connection profile; ACCOUNTADMIN is needed to create the database
    session = Session.builder.config("connection_name", SNOWFLAKE_CONNECTION).create()
    session.use_role("ACCOUNTADMIN")
    session.use_warehouse(WAREHOUSE)

    source_quality_gate()

    session.sql(f"CREATE DATABASE IF NOT EXISTS {TGT_DB}").collect()
    session.sql(f"CREATE SCHEMA IF NOT EXISTS {TGT_DB}.{TGT_SCHEMA}").collect()

    print("\n[2-3] Building dimensions and facts")
    built = []
    for table, builder in BUILD_STEPS:
        # builder() only builds the query; save() runs it in Snowflake and writes the table
        if save(builder(), table) == 0:
            # 4. exclude tables with no records
            session.sql(f"DROP TABLE IF EXISTS {tgt_name(table)}").collect()
            print(f"  dropped {table}: no records")
        else:
            built.append(table)

    attach_dmfs(built)
    violated = evaluate_expectations(built)
    reconciled = reconcile()
    print(f"\nDone: {len(built)} tables in {TGT_DB}.{TGT_SCHEMA}, "
          f"{'all expectations met' if not violated else f'{violated} expectation violations'}, "
          f"reconciliation {'OK' if reconciled else 'FAILED'}")
    session.close()


if __name__ == "__main__":
    main()
