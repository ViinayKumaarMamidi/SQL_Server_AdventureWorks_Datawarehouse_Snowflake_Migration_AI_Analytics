# Skill: Snowflake ADVENTUREWORKS (OLTP) to Snowflake ADVENTUREWORKS_DW (Star Schema) with Snowpark and Data Quality

This skill records how the **ADVENTUREWORKS_DW** star schema (dimensions and facts) was built inside Snowflake from the **ADVENTUREWORKS** Snowflake database with Snowpark Python. It also covers the Snowflake data quality checks applied: Data Metric Functions (DMFs) with expectations. It explains how to re-run, monitor, extend and troubleshoot the build.

> **Scope rule:** the source is **only** the Snowflake database `ADVENTUREWORKS`. SQL Server is **not** used in this skill. `ADVENTUREWORKS` itself was loaded earlier from SQL Server by `migrate_adventureworks.py`; see `SQL_Server_to_Snowflake_Migration_Data_Load_Skill.MD`.

---

## 1. Summary

| Item | Value |
| --- | --- |
| Source database | `ADVENTUREWORKS` (Snowflake, 71 OLTP tables, schemas `PERSON`, `SALES`, `PRODUCTION`, `HUMANRESOURCES`, `PURCHASING`, `DBO`) |
| Target database / schema | `ADVENTUREWORKS_DW.DBO` |
| Tables built | **19**: 12 dimensions and 7 facts |
| Build script | `build_adventureworks_dw.py` (Snowpark Python, fully commented) |
| Snowflake account / role / warehouse | `<SNOWFLAKE_ACCOUNT>` / `ACCOUNTADMIN` / `COMPUTE_WH` |
| Authentication | Connection profile `<SNOWFLAKE_CONNECTION_NAME>` in `~/.snowflake/connections.toml` (browser SSO, no passwords in code) |
| Python | Project venv `.\venv` (Python 3.11.9), `snowflake-snowpark-python[pandas]==1.60.0` |
| Data quality | 9 source checks run before the build (all pass), plus **137 DMF expectations** on the DW tables |
| Final result | 135 of 137 expectations met (2 are real source-data findings); internet and reseller sales reconcile exactly |
| Run time | About 3–4 minutes for a full rebuild |

---

## 2. Final table inventory

### Dimensions (12)

| DW table | Rows | Grain (one row =) | Main source tables in ADVENTUREWORKS | Business (alternate) key |
| --- | --- | --- | --- | --- |
| DIMDATE | 1,826 | one calendar day, 2010-01-01 to 2014-12-31 | *(generated, no source)* | FULLDATEALTERNATEKEY |
| DIMCURRENCY | 105 | currency | SALES.CURRENCY | CURRENCYCODE |
| DIMSALESTERRITORY | 10 | sales territory | SALES.SALESTERRITORY, PERSON.COUNTRYREGION | TERRITORYID |
| DIMGEOGRAPHY | 683 | distinct country/state/city/postal code | PERSON.ADDRESS, STATEPROVINCE, COUNTRYREGION | *(combination of the 4 location columns)* |
| DIMCUSTOMER | 18,484 | individual (internet) customer | SALES.CUSTOMER, PERSON.PERSON (Demographics XML), EMAILADDRESS, PERSONPHONE, BUSINESSENTITYADDRESS | ACCOUNTNUMBER |
| DIMRESELLER | 701 | store | SALES.STORE (Demographics XML), BUSINESSENTITYADDRESS | store BUSINESSENTITYID |
| DIMEMPLOYEE | 290 | employee | HUMANRESOURCES.EMPLOYEE, EMPLOYEEPAYHISTORY, EMPLOYEEDEPARTMENTHISTORY, DEPARTMENT, PERSON.PERSON, SALES.SALESPERSON | NATIONALIDNUMBER |
| DIMPRODUCTCATEGORY | 4 | product category | PRODUCTION.PRODUCTCATEGORY | PRODUCTCATEGORYID |
| DIMPRODUCTSUBCATEGORY | 37 | product subcategory | PRODUCTION.PRODUCTSUBCATEGORY | PRODUCTSUBCATEGORYID |
| DIMPRODUCT | 504 | product (current values) | PRODUCTION.PRODUCT, PRODUCTMODEL, PRODUCTMODELPRODUCTDESCRIPTIONCULTURE, PRODUCTDESCRIPTION | PRODUCTNUMBER |
| DIMPROMOTION | 16 | special offer | SALES.SPECIALOFFER | SPECIALOFFERID |
| DIMSALESREASON | 10 | sales reason | SALES.SALESREASON | SALESREASONID |

### Facts (7)

| DW table | Rows | Grain (one row =) | Main source tables | Foreign keys |
| --- | --- | --- | --- | --- |
| FACTINTERNETSALES | 60,398 | internet order line (`ONLINEORDERFLAG = TRUE`) | SALES.SALESORDERHEADER, SALESORDERDETAIL, CURRENCYRATE, PRODUCTION.PRODUCTCOSTHISTORY | Product, Order/Due/Ship Date, Customer, Promotion, Currency, SalesTerritory |
| FACTRESELLERSALES | 60,919 | reseller order line (`ONLINEORDERFLAG = FALSE`) | same as above | Product, Order/Due/Ship Date, Reseller, Employee, Promotion, Currency, SalesTerritory |
| FACTINTERNETSALESREASON | 64,515 | internet order line × sales reason | SALES.SALESORDERHEADERSALESREASON + FACTINTERNETSALES | SalesReason |
| FACTCURRENCYRATE | 13,532 | currency × day | SALES.CURRENCYRATE | Currency, Date |
| FACTSALESQUOTA | 163 | sales person × quota date | SALES.SALESPERSONQUOTAHISTORY | Employee, Date |
| FACTPRODUCTINVENTORY | 100,831 | product × day with stock movement | PRODUCTION.TRANSACTIONHISTORY + TRANSACTIONHISTORYARCHIVE | Product, Date |
| FACTADDITIONALINTERNATIONALPRODUCTDESCRIPTION | 1,470 | product × non-English language | PRODUCTMODELPRODUCTDESCRIPTIONCULTURE, PRODUCTDESCRIPTION, PRODUCT | Product |

### Excluded tables (no source data, per the "exclude tables with no records" instruction)

`DimAccount`, `DimOrganization`, `DimDepartmentGroup`, `DimScenario`, `FactFinance`, `FactCallCenter`, `FactSurveyResponse` and `ProspectiveBuyer` exist in SQL Server's AdventureWorksDW2022. AdventureWorks2022 (and therefore `ADVENTUREWORKS`) contains no data to build them from. They were not created. The script also drops any table that comes out with 0 rows; none did.

---

## 3. Steps performed (in order)

### Step 1: Research the Snowflake data quality features
- Searched the Snowflake docs for DMF association syntax, expectations, schedules and the system DMF reference.
- Confirmed that DMFs exist in the account: `SHOW FUNCTIONS LIKE 'NULL_COUNT' IN SCHEMA SNOWFLAKE.CORE` returned the data-metric overloads. Data Quality Monitoring is an Enterprise Edition feature.
- Listed every system DMF available:
  ```sql
  SELECT LISTAGG(DISTINCT FUNCTION_NAME, ', ')
  FROM SNOWFLAKE.INFORMATION_SCHEMA.FUNCTIONS
  WHERE FUNCTION_SCHEMA = 'CORE' AND IS_DATA_METRIC = 'YES';
  ```
- Key syntax confirmed from the docs:
  ```sql
  ALTER TABLE t SET DATA_METRIC_SCHEDULE = 'TRIGGER_ON_CHANGES';   -- schedule must exist before adding DMFs
  ALTER TABLE t ADD DATA METRIC FUNCTION SNOWFLAKE.CORE.NULL_COUNT ON (c1)
    EXPECTATION no_nulls (VALUE = 0);
  ALTER TABLE fact ADD DATA METRIC FUNCTION SNOWFLAKE.CORE.REFERENTIAL_INTEGRITY_COUNT
    ON (fk_col, TABLE(db.sch.dim(pk_col))) EXPECTATION no_orphans (VALUE = 0);
  SELECT * FROM TABLE(SYSTEM$EVALUATE_DATA_QUALITY_EXPECTATIONS(REF_ENTITY_NAME => 'db.sch.t'));
  SELECT SNOWFLAKE.CORE.DUPLICATE_COUNT(SELECT col FROM t);         -- ad hoc call
  ```

### Step 2: Profile the source (ADVENTUREWORKS)
- Pulled all column names and types for the ~33 tables needed, from `ADVENTUREWORKS.INFORMATION_SCHEMA.COLUMNS`.
- Tested parsing of the XML demographics columns, which were XML in SQL Server and are VARCHAR in Snowflake:
  ```sql
  SELECT XMLGET(PARSE_XML(DEMOGRAPHICS),'YearlyIncome'):"$"::STRING
  FROM ADVENTUREWORKS.PERSON.PERSON WHERE PERSONTYPE = 'IN' LIMIT 2;   -- '25001-50000'
  ```
- Profiled the business rules that drive the design:

| Check | Result | Design impact |
| --- | --- | --- |
| Internet order lines | 60,398 | Matches AdventureWorksDW `FactInternetSales` exactly |
| Reseller order lines | 60,919 | Basis of `FactResellerSales` |
| Online orders whose customer is not an individual | 0 | Internet sales map cleanly to `DimCustomer` |
| Individual customers (`PERSONID` set, `STOREID` empty) | 18,484 | Matches DW `DimCustomer` exactly |
| Reseller orders without a sales person | 0 | Every reseller line gets an `EMPLOYEEKEY` |
| Order date range | 2011-05-31 to 2014-07-12 | `DimDate` covers 2010–2014 |
| Org chart (`ORGANIZATIONNODE`) | `NULL` (CEO), `/1/`, `/2/`, ... | Manager = path with last step removed |
| Culture IDs | `'en    '`, `'fr    '`, ... (space padded) | `TRIM` before comparing |
| Transaction types | W, S, P | W/P = units in, S = units out |
| Address types | 1 Billing, 2 Home, 3 Main Office, 4 Primary, 5 Shipping, 6 Archive | Customers prefer Home, stores prefer Main Office |
| Duplicate currency rate per day/currency | 0 | FactCurrencyRate grain is safe |

### Step 3: Design decisions
- **Surrogate keys:** `ROW_NUMBER()` ordered by the business key, so keys are deterministic across runs.
- **Key lookups:** facts look up surrogate keys from the **saved** dimension tables via the business key (source ID → business key → dimension → surrogate key).
- **LEFT joins** for lookups: a missing match gives a NULL key instead of silently dropping the row. The DMFs (`NULL_COUNT`, `REFERENTIAL_INTEGRITY_COUNT`) then surface any gap.
- **One row per entity, current values only:** no history rows are kept for products or employees, which is why there are 504 products rather than 606.
- **Business rules:**
  - Currency: orders without a `CURRENCYRATEID` are USD.
  - Product standard cost: the cost effective on the order date (from `PRODUCTCOSTHISTORY`), falling back to the current cost.
  - Tax and freight: header amounts allocated to lines by `LINETOTAL / SUBTOTAL`.
  - Line number: `ROW_NUMBER()` within each order by `SALESORDERDETAILID`.
  - Fiscal year starts 1 July (July 2013 belongs to FY2014).
  - Inventory: daily movements with a running `UNITSBALANCE` (the source has no daily snapshots).
- **Rebuild strategy:** `save_as_table(mode="overwrite")` on every run. This drops existing DMF associations, so DMFs are re-attached on every run.

### Step 4: Write `build_adventureworks_dw.py`
The script has six steps; see section 4 for details.

### Step 5: First full run, and the issues found
1. **The build itself succeeded:** all 19 tables were built and all source checks passed.
2. **Expectation reporting showed 0/137 met.** Values were 0 where 0 was expected, so the data was fine. Root cause:
   ```sql
   SELECT * FROM TABLE(SYSTEM$EVALUATE_DATA_QUALITY_EXPECTATIONS(REF_ENTITY_NAME => 'ADVENTUREWORKS_DW.DBO.DIMCUSTOMER'));
   ```
   `EXPECTATION_VIOLATED` comes back as the **string** `'FALSE'`, and Python treats a non-empty string as true.
   **Fix:** `if str(d.get("EXPECTATION_VIOLATED")).upper() == "TRUE":`
3. **Reseller sales were off by $0.02** (80,487,704.18 in source vs 80,487,704.20 in the DW). Root cause: source `LINETOTAL` has scale 6, and the script rounded each line to 4 decimal places.
   **Fix:** keep `LINETOTAL` at full precision for `SALESAMOUNT`.
4. **Real data quality finding:** `INVALID_EMAIL_COUNT` reported 39 customers and 2 employees. The flagged rows were inspected with:
   ```sql
   SELECT EMAILADDRESS FROM TABLE(SYSTEM$DATA_METRIC_SCAN(
     REF_ENTITY_NAME => 'ADVENTUREWORKS_DW.DBO.DIMCUSTOMER',
     METRIC_NAME     => 'SNOWFLAKE.CORE.INVALID_EMAIL_COUNT',
     ARGUMENT_NAME   => 'EMAILADDRESS')) LIMIT 8;
   ```
   They are source addresses with accented characters (`jésus14@adventure-works.com`, `josé60@...`, `desirée2@...`). The expectation was **kept** because it is a genuine source finding, not a load bug.

### Step 6: Second run (after fixes)
```
135/137 expectations met
OK  FACTINTERNETSALES: rows source=60398 dw=60398, sales source=29358677.22 dw=29358677.22
OK  FACTRESELLERSALES: rows source=60919 dw=60919, sales source=80487704.18 dw=80487704.18
Done: 19 tables in ADVENTUREWORKS_DW.DBO, 2 expectation violations, reconciliation OK
```

### Step 7: Star-join sanity check
```sql
SELECT d.CALENDARYEAR, c.ENGLISHPRODUCTCATEGORYNAME, ROUND(SUM(f.SALESAMOUNT),2) AS internet_sales
FROM ADVENTUREWORKS_DW.DBO.FACTINTERNETSALES f
JOIN ADVENTUREWORKS_DW.DBO.DIMDATE d               ON d.DATEKEY = f.ORDERDATEKEY
JOIN ADVENTUREWORKS_DW.DBO.DIMPRODUCT p            ON p.PRODUCTKEY = f.PRODUCTKEY
JOIN ADVENTUREWORKS_DW.DBO.DIMPRODUCTSUBCATEGORY s ON s.PRODUCTSUBCATEGORYKEY = p.PRODUCTSUBCATEGORYKEY
JOIN ADVENTUREWORKS_DW.DBO.DIMPRODUCTCATEGORY c    ON c.PRODUCTCATEGORYKEY = s.PRODUCTCATEGORYKEY
GROUP BY 1,2 ORDER BY 1,2;
```
Result: 2011 Bikes 3,863,120.21 … 2014 Clothing 171,428.63. Exactly 1 employee (the CEO) has no manager, as expected.

### Step 8: Add junior-friendly comments
- Added a "Key concepts" section, comments on settings, docstrings on every function (grain, business key, dependencies), and inline comments on non-obvious logic.
- One comment edit accidentally commented out 3 column names on the `SALESPERSONFLAG` line. It was caught on review and fixed.
- **Verified:** `py_compile` passes, and a full re-run produced identical results: the same 19 row counts, 135/137, and reconciliation OK.

---

## 4. Script details: `build_adventureworks_dw.py`

### 4.1 Configuration

| Constant | Value | Purpose |
| --- | --- | --- |
| `SNOWFLAKE_CONNECTION` | `<SNOWFLAKE_CONNECTION_NAME>` | Connection profile name |
| `WAREHOUSE` | `COMPUTE_WH` | Compute for all queries |
| `SRC_DB` | `ADVENTUREWORKS` | Source database |
| `TGT_DB` / `TGT_SCHEMA` | `ADVENTUREWORKS_DW` / `DBO` | Target |
| `DATE_START`, `DATE_DAYS` | `2010-01-01`, `1826` | DimDate range (2010–2014) |

### 4.2 Helpers

| Function | What it does |
| --- | --- |
| `src(schema, table)` | DataFrame over `ADVENTUREWORKS.<schema>.<table>` |
| `tgt_name(table)` / `tgt(table)` | Target table name / DataFrame over an already-built target table |
| `save(df, table)` | `save_as_table(mode="overwrite")`, then returns the row count |
| `surrogate(*cols)` | `ROW_NUMBER() OVER (ORDER BY cols)`, giving a deterministic surrogate key |
| `date_key(c)` | Date → integer `YYYYMMDD` |
| `xml_value(col, tag)` | `XMLGET(PARSE_XML(col), tag):"$"::STRING` |
| `first_per(df, key, *order)` | Keeps one row per key (for example, one phone per person) |
| `entity_address(type_id)` | One address per person/store, preferring the given address type |
| `person_contact()` | One email and one phone per person |
| `product_key_map()` / `employee_key_map()` | Source ID → surrogate key lookups used by the facts |

### 4.3 Execution flow (`main()`)
```
[1] source_quality_gate()   -> 9 ad hoc system-DMF checks on ADVENTUREWORKS; abort (SystemExit) on any failure
    CREATE DATABASE / SCHEMA IF NOT EXISTS ADVENTUREWORKS_DW.DBO
[2-3] for (table, builder) in BUILD_STEPS:  save(builder(), table)
                                            -> if 0 rows: DROP TABLE (exclude empty tables)
[5] attach_dmfs(built)      -> SET DATA_METRIC_SCHEDULE='TRIGGER_ON_CHANGES' + ADD DATA METRIC FUNCTION ...
[6] evaluate_expectations() -> SYSTEM$EVALUATE_DATA_QUALITY_EXPECTATIONS per table, print violations
[6b] reconcile()            -> fact row counts and SUM(SALESAMOUNT) vs source SUM(LINETOTAL)
```

**Build order (`BUILD_STEPS`).** Dependencies matter:
`DIMDATE → DIMCURRENCY → DIMSALESTERRITORY → DIMGEOGRAPHY → DIMCUSTOMER → DIMRESELLER → DIMEMPLOYEE → DIMPRODUCTCATEGORY → DIMPRODUCTSUBCATEGORY → DIMPRODUCT → DIMPROMOTION → DIMSALESREASON → FACTINTERNETSALES → FACTRESELLERSALES → FACTINTERNETSALESREASON → FACTCURRENCYRATE → FACTSALESQUOTA → FACTPRODUCTINVENTORY → FACTADDITIONALINTERNATIONALPRODUCTDESCRIPTION`

- `DIMGEOGRAPHY` and `DIMEMPLOYEE` need `DIMSALESTERRITORY`.
- `DIMCUSTOMER` and `DIMRESELLER` need `DIMGEOGRAPHY`.
- `DIMPRODUCTSUBCATEGORY` needs `DIMPRODUCTCATEGORY`, and `DIMPRODUCT` needs `DIMPRODUCTSUBCATEGORY`.
- All facts need their dimensions; `FACTINTERNETSALESREASON` also needs `FACTINTERNETSALES`.

### 4.4 Notable transformation logic

| Area | Logic |
| --- | --- |
| DimDate | `session.generator(SEQ4)` + `DATEADD`. `DAYNUMBEROFWEEK = DAYOFWEEK + 1` (Sunday = 1). Fiscal quarter `FLOOR(((month+5)%12)/3)+1`; fiscal year = year + 1 when month ≥ 7 |
| DimCustomer | Filter `PERSONID IS NOT NULL AND STOREID IS NULL`. Demographics XML → BirthDate, MaritalStatus, Gender, YearlyIncome (range text), TotalChildren, Education, Occupation, HomeOwnerFlag, NumberCarsOwned, DateFirstPurchase, CommuteDistance. Dates parsed with `TRY_TO_DATE(LEFT(x,10))` (values look like `1961-02-23Z`) |
| DimReseller | Store Demographics XML → BusinessType, NumberEmployees, Specialty (`PRODUCTLINE`), AnnualSales, AnnualRevenue, BankName, YearOpened |
| DimEmployee | `PARENTNODE = REGEXP_REPLACE(ORGANIZATIONNODE, '[0-9]+/$', '')`, matched to `COALESCE(ORGANIZATIONNODE,'/')` of the manager. Latest pay rate. Current department (open-ended `ENDDATE` first). `SALESPERSONFLAG` from `SALES.SALESPERSON` |
| DimSalesTerritory | Source column `"GROUP"` must be double-quoted (reserved word) |
| Sales facts | `EXTENDEDAMOUNT = qty × unit price`; `DISCOUNTAMOUNT = extended × discount %`; `SALESAMOUNT = LINETOTAL` (full precision); `TAXAMT` / `FREIGHT` = header × line share; date keys from order, due and ship dates |
| FactProductInventory | Union of current and archive transactions, grouped by product and day. `UNITSIN` = W+P, `UNITSOUT` = S, `UNITCOST` = average actual cost. `UNITSBALANCE` = running `SUM(in − out)` per product |
| FactAdditionalInternationalProductDescription | Non-English cultures (`TRIM(CULTUREID) != 'en'`), joined model → product |

---

## 5. Data quality design

### 5.1 Source quality gate (ad hoc system DMFs, before the build)

| Check | DMF | Expected |
| --- | --- | --- |
| SalesOrderDetail key duplicates | `DUPLICATE_COUNT(SALESORDERDETAILID)` | 0 |
| SalesOrderHeader key duplicates | `DUPLICATE_COUNT(SALESORDERID)` | 0 |
| SalesOrderHeader null OrderDate | `NULL_COUNT(ORDERDATE)` | 0 |
| SalesOrderDetail null ProductID | `NULL_COUNT(PRODUCTID)` | 0 |
| SalesOrderDetail negative LineTotal | `NEGATIVE_COUNT(LINETOTAL)` | 0 |
| Customer account number duplicates | `DUPLICATE_COUNT(ACCOUNTNUMBER)` | 0 |
| Product number duplicates | `DUPLICATE_COUNT(PRODUCTNUMBER)` | 0 |
| Employee national ID duplicates | `DUPLICATE_COUNT(NATIONALIDNUMBER)` | 0 |
| CurrencyRate zero average rate | `ZERO_COUNT(AVERAGERATE)` | 0 |

Any failure stops the script **before** anything is written to `ADVENTUREWORKS_DW`.

### 5.2 DMFs attached to the DW tables (137 expectations)
Schedule: `TRIGGER_ON_CHANGES`, so the checks re-run automatically whenever a table's data changes.

| Rule | Applied to | DMF and expectation |
| --- | --- | --- |
| Table not empty | every table | `ROW_COUNT ON ()` → `not_empty (VALUE > 0)` |
| Surrogate key not null | every dimension | `NULL_COUNT(<key>)` → `no_null_key (VALUE = 0)` |
| Surrogate key unique | every dimension | `DUPLICATE_COUNT(<key>)` → `unique_key (VALUE = 0)` |
| Business key unique | every dimension except Geography | `DUPLICATE_COUNT(<alt key>)` → `unique_business_key (VALUE = 0)` |
| Fact key not null | every fact foreign key | `NULL_COUNT(<fk>)` → `no_null_<fk> (VALUE = 0)` |
| No orphan rows | every fact foreign key | `REFERENTIAL_INTEGRITY_COUNT(<fk>, TABLE(<dim>(<key>)))` → `no_orphan_<fk> (VALUE = 0)` |
| Non-negative measures | sales amounts, quotas, rates, inventory units | `NEGATIVE_COUNT(<measure>)` → `non_negative_<m> (VALUE = 0)` |
| Unique grain | every fact | `DUPLICATE_COUNT(<grain cols>)` → `unique_grain (VALUE = 0)` |
| Valid emails | DimCustomer, DimEmployee | `INVALID_EMAIL_COUNT(EMAILADDRESS)` → `valid_emails (VALUE = 0)` |
| Has geography | DimCustomer, DimReseller | `NULL_COUNT(GEOGRAPHYKEY)` → `*_has_geography (VALUE = 0)` |
| Non-negative list price | DimProduct | `NEGATIVE_COUNT(LISTPRICE)` |
| No zero rates | FactCurrencyRate | `ZERO_COUNT(AVERAGERATE)` |

Fact grains checked by `unique_grain`:

| Fact table | Grain columns |
| --- | --- |
| FactInternetSales, FactResellerSales | `SALESORDERNUMBER, SALESORDERLINENUMBER` |
| FactInternetSalesReason | `SALESORDERNUMBER, SALESORDERLINENUMBER, SALESREASONKEY` |
| FactCurrencyRate | `CURRENCYKEY, DATEKEY` |
| FactSalesQuota | `SALESQUOTAKEY` |
| FactProductInventory | `PRODUCTKEY, DATEKEY` |
| FactAdditionalInternationalProductDescription | `PRODUCTKEY, CULTURENAME` |

DMF count per table: DimDate 4, DimCurrency 4, DimSalesTerritory 4, DimGeography 3, DimCustomer 6, DimReseller 5, DimEmployee 5, DimProductCategory 4, DimProductSubcategory 4, DimProduct 5, DimPromotion 4, DimSalesReason 4, FactInternetSales 25, FactResellerSales 27, FactInternetSalesReason 4, FactCurrencyRate 9, FactSalesQuota 7, FactProductInventory 9, FactAdditionalInternationalProductDescription 4.

### 5.3 Reconciliation

| Fact | Source rows | DW rows | Source sales | DW sales | Status |
| --- | --- | --- | --- | --- | --- |
| FactInternetSales | 60,398 | 60,398 | 29,358,677.22 | 29,358,677.22 | OK |
| FactResellerSales | 60,919 | 60,919 | 80,487,704.18 | 80,487,704.18 | OK |

### 5.4 Known violations (accepted source findings)

| Expectation | Value | Reason |
| --- | --- | --- |
| DIMCUSTOMER.VALID_EMAILS | 39 | Source emails contain accented characters, e.g. `jésus14@adventure-works.com` |
| DIMEMPLOYEE.VALID_EMAILS | 2 | Same cause |

---

## 6. How to re-run

### 6.1 Prerequisites
- [ ] `ADVENTUREWORKS` exists and is populated (run `migrate_adventureworks.py` first if not).
- [ ] The connection profile `<SNOWFLAKE_CONNECTION_NAME>` exists in `%USERPROFILE%\.snowflake\connections.toml`.
- [ ] Your user can use `ACCOUNTADMIN` and `COMPUTE_WH`.
- [ ] The account is Enterprise Edition or higher (required for DMFs).
- [ ] The venv has its packages installed: `.\venv\Scripts\python.exe -m pip install -r requirements.txt`.

### 6.2 Run
```powershell
cd <PROJECT_ROOT>
.\venv\Scripts\python.exe build_adventureworks_dw.py
```
- A browser window may open for SSO login.
- The run is **idempotent**: every table is replaced and the DMFs are re-attached.
- **Expected ending:** `Done: 19 tables in ADVENTUREWORKS_DW.DBO, 2 expectation violations, reconciliation OK`.
- PowerShell may report exit code 1 because of Python warnings on stderr. Trust the printed `Done:` line.

### 6.3 Check results afterwards (SQL)
```sql
-- Evaluate all expectations on one table right now
SELECT EXPECTATION_NAME, METRIC_NAME, VALUE, EXPECTATION_VIOLATED
FROM TABLE(SYSTEM$EVALUATE_DATA_QUALITY_EXPECTATIONS(REF_ENTITY_NAME => 'ADVENTUREWORKS_DW.DBO.FACTINTERNETSALES'));

-- List the DMFs attached to a table
SELECT METRIC_NAME, REF_ARGUMENTS, SCHEDULE, SCHEDULE_STATUS
FROM TABLE(ADVENTUREWORKS_DW.INFORMATION_SCHEMA.DATA_METRIC_FUNCTION_REFERENCES(
     REF_ENTITY_NAME => 'ADVENTUREWORKS_DW.DBO.FACTINTERNETSALES', REF_ENTITY_DOMAIN => 'table'));

-- Scheduled DMF results history
SELECT * FROM TABLE(SNOWFLAKE.LOCAL.DATA_QUALITY_MONITORING_RESULTS(
     REF_ENTITY_NAME => 'ADVENTUREWORKS_DW.DBO.DIMCUSTOMER', REF_ENTITY_DOMAIN => 'table'))
ORDER BY MEASUREMENT_TIME DESC;

-- Rows behind a failing system DMF
SELECT * FROM TABLE(SYSTEM$DATA_METRIC_SCAN(
     REF_ENTITY_NAME => 'ADVENTUREWORKS_DW.DBO.DIMCUSTOMER',
     METRIC_NAME     => 'SNOWFLAKE.CORE.INVALID_EMAIL_COUNT',
     ARGUMENT_NAME   => 'EMAILADDRESS'));

-- Row counts of all DW tables
SELECT TABLE_NAME, ROW_COUNT FROM ADVENTUREWORKS_DW.INFORMATION_SCHEMA.TABLES
WHERE TABLE_SCHEMA = 'DBO' ORDER BY TABLE_NAME;
```

---

## 7. How to extend
- **New dimension or fact:** write a `dim_xxx()` / `fact_xxx()` function that returns a DataFrame, and add `("TABLENAME", function)` to `BUILD_STEPS` after the tables it depends on.
- **Data quality rules for it:**
  - Dimension: add its keys to `DIM_KEYS`.
  - Fact: add its foreign keys, measures and grain to `FACT_RULES`.
  - Anything else: add a clause to `EXTRA_DMFS`.
- **New source check:** add a tuple to `SOURCE_CHECKS`.
- **Different schedule:** change `TRIGGER_ON_CHANGES` in `attach_dmfs()`, for example to `'USING CRON 0 6 * * * UTC'`.
- **Different target:** change `TGT_DB` / `TGT_SCHEMA`.

---

## 8. Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| `Source quality gate failed` | A source check failed; the DW was not touched. Investigate the failing source table before re-running |
| All expectations show as violated with value 0 | `EXPECTATION_VIOLATED` is a string. Compare `str(...).upper() == "TRUE"` (already fixed in the script) |
| Sales total differs by cents | Rounding of line amounts. Keep `SALESAMOUNT = LINETOTAL` unrounded |
| `invalid identifier 'GROUP'` | Reserved word. Reference it as `col('"GROUP"')` |
| `ambiguous column name` in joins | Alias source columns to unique names before joining (pattern used throughout the script) |
| Cannot add DMF: schedule not set | Run `SET DATA_METRIC_SCHEDULE` before `ADD DATA METRIC FUNCTION` |
| DMF feature not available | Requires Enterprise Edition |
| `REFERENTIAL_INTEGRITY_COUNT` reports orphans | A fact key has no matching dimension row. Check the business-key mapping in `product_key_map` / `employee_key_map` and the LEFT joins |
| `ModuleNotFoundError: snowflake` | Run with `.\venv\Scripts\python.exe`, not the global Python |

---

## 9. Differences from SQL Server AdventureWorksDW2022

| Area | SQL Server DW | This build | Reason |
| --- | --- | --- | --- |
| DimProduct rows | 606 (with history rows) | 504 (current values) | No history kept (by design) |
| DimEmployee rows | 296 (with history rows) | 290 | Same |
| FactProductInventory | 776,286 daily snapshots | 100,831 daily movements + running balance | Source has transactions, not snapshots |
| FactAdditionalInternationalProductDescription | 15,168 | 1,470 | Only the non-English descriptions present in the source |
| DimCustomer.YEARLYINCOME | money | range text, e.g. `25001-50000` | Stored as a range in the source XML |
| DimReseller alternate key | `AW000000xx` | store BusinessEntityID | Simpler, unique mapping |
| DimDate range | 2005–2014 | 2010–2014 | Covers all source dates |
| Finance / call center / survey / prospect tables | present | excluded | No source data |
| PK/FK constraints | enforced | none; integrity checked by DMFs | Snowflake does not enforce FKs; DMFs monitor them instead |

---

## 10. Related files (Project_1)

| File | Purpose |
| --- | --- |
| `build_adventureworks_dw.py` | This skill's build script (ADVENTUREWORKS → ADVENTUREWORKS_DW) |
| `migrate_adventureworks.py` | Earlier step: SQL Server AdventureWorks2022 → Snowflake ADVENTUREWORKS |
| `SQL_Server_to_Snowflake_Migration_Data_Load_Skill.MD` | Documentation for the earlier step |
| `validation_snowflake.sql` / `source_discovery_sqlserver.sql` | Validation and discovery queries for the earlier step |
| `requirements.txt` | Pinned Python dependencies |
