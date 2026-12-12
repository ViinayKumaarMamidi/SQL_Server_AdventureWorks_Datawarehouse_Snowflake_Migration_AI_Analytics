# 2026 Synthetic Data Load: ADVENTUREWORKS_DW.DBO

This document explains how to load **synthetic data for calendar year 2026** into all 19 tables of the Snowflake star schema `ADVENTUREWORKS_DW.DBO` with the Python script `load_synthetic_2026.py`, and how to run its data quality checks. It also records every step performed while building and running the script, including the problems found and how they were fixed.

---

## 1. Summary

| Item | Value |
| --- | --- |
| Script | `load_synthetic_2026.py` (Snowpark Python) |
| Target | `ADVENTUREWORKS_DW.DBO`: 12 dimensions and 7 facts |
| Year loaded | 2026 only (DATEKEY 20260101–20261231) |
| Snowflake account / role / warehouse | `<SNOWFLAKE_ACCOUNT>` / `ACCOUNTADMIN` / `COMPUTE_WH` |
| Authentication | Connection profile `<SNOWFLAKE_CONNECTION_NAME>` in `~/.snowflake/connections.toml` (browser SSO, no passwords in code) |
| Python | Project venv `.\venv` (Python 3.11), `snowflake-snowpark-python[pandas]==1.60.0` |
| Depends on | `build_adventureworks_dw.py`: the DW must already exist; the script reuses its configuration, helpers and DimDate logic |
| Run time | About 3–5 minutes |
| Final result | 137/137 DMF expectations met or known, **42/42** checks on the 2026 data passed, exit code 0 |
| Real data | Untouched: 60,398 real internet lines, reseller sales of $80,487,704.18 and 701 real resellers, all unchanged |

---

## 2. What gets loaded

### 2.1 Rows added per table (final run)

| Table | 2026 rows | What the rows are |
| --- | --- | --- |
| DIMDATE | 365 | Every day of 2026, using the same calendar and fiscal rules as the main build (fiscal year starts 1 July) |
| DIMCURRENCY | 2 | `SXA` "Synthetic Dollar A", `SXB` "Synthetic Dollar B" |
| DIMSALESTERRITORY | 1 | "Synthetic Region" (alternate key 9001) |
| DIMGEOGRAPHY | 10 | "Synthetic City 1–10", state code `SY`, postal codes `S0001`… |
| DIMCUSTOMER | 1,000 | Alternate keys `SYN26000001`…, valid emails `syn.customerN@adventure-works.com` |
| DIMRESELLER | 50 | "Synthetic Bike Store N", alternate keys 9000001… |
| DIMEMPLOYEE | 5 | Sales representatives (`SALESPERSONFLAG = TRUE`), national IDs `SYN260001`…, reporting to the existing sales manager |
| DIMPRODUCTCATEGORY | 1 | "Synthetic Gear" (alternate key 9001) |
| DIMPRODUCTSUBCATEGORY | 2 | "Synthetic E-Bikes", "Synthetic Smart Accessories" (alternate keys 9001–9002) |
| DIMPRODUCT | 20 | Product numbers `SYN26-001`…`SYN26-020`, list price = 1.6 × cost |
| DIMPROMOTION | 2 | "Synthetic Spring Sale 2026" (10%), "Synthetic Black Friday 2026" (20%) |
| DIMSALESREASON | 1 | "Synthetic Social Media" (alternate key 9001) |
| FACTINTERNETSALES | 16,108 | 8,000 orders × 1–3 lines, order numbers `SO26I000001`… |
| FACTRESELLERSALES | 8,864 | 3,000 orders × 1–5 lines, order numbers `SO26R000001`… |
| FACTINTERNETSALESREASON | 20,839 | 1 reason per internet line, plus a second, different reason on about 30% of lines |
| FACTCURRENCYRATE | 5,840 | 16 currencies × 365 days |
| FACTSALESQUOTA | 88 | 22 sales people × 4 quarters |
| FACTPRODUCTINVENTORY | ~15,000 | Stock movements on about 8% of product-days, with a running balance (varies slightly per run) |
| FACTADDITIONALINTERNATIONALPRODUCTDESCRIPTION | 100 | 20 synthetic products × 5 languages (ar, fr, he, th, zh-cht) |

2026 internet sales total about **$24.2M**.

### 2.2 How each synthetic row is identified

The script uses these markers to find and delete the previous run's rows. They are **reserved key values that real data never uses**; names are never used as markers (see step 9 in section 5).

| Table | Marker |
| --- | --- |
| DIMDATE, all facts | `DATEKEY` / `ORDERDATEKEY BETWEEN 20260101 AND 20261231` |
| FACTINTERNETSALESREASON | `SALESORDERNUMBER LIKE 'SO26I%'` |
| FACTADDITIONALINTERNATIONALPRODUCTDESCRIPTION | `PRODUCTKEY` of a synthetic product |
| DIMCURRENCY | `CURRENCYALTERNATEKEY IN ('SXA','SXB')` |
| DIMSALESTERRITORY / PRODUCTCATEGORY / PRODUCTSUBCATEGORY / PROMOTION / SALESREASON | alternate key `>= 9000` |
| DIMRESELLER | `RESELLERALTERNATEKEY >= 9000000` |
| DIMGEOGRAPHY | `STATEPROVINCECODE = 'SY' AND CITY LIKE 'Synthetic City %'` |
| DIMCUSTOMER / DIMEMPLOYEE | alternate key `LIKE 'SYN26%'` |
| DIMPRODUCT | `PRODUCTALTERNATEKEY LIKE 'SYN26-%'` |

Before choosing these markers, I checked that the source has no real stores, cities, products or accounts that match them. The highest real IDs are 2,051 for stores, 16 for special offers and 10 for territories.

---

## 3. How to run the load

### 3.1 Prerequisites
- [ ] `ADVENTUREWORKS_DW.DBO` exists with its 19 tables and DMFs. If not, run `build_adventureworks_dw.py` first.
- [ ] `build_adventureworks_dw.py` is in the same folder; the script imports it.
- [ ] The connection profile `<SNOWFLAKE_CONNECTION_NAME>` exists in `%USERPROFILE%\.snowflake\connections.toml`.
- [ ] Your user can use the `ACCOUNTADMIN` role and the `COMPUTE_WH` warehouse.
- [ ] The venv has its packages installed: `.\venv\Scripts\python.exe -m pip install -r requirements.txt`.

### 3.2 Run
```powershell
cd <PROJECT_ROOT>
.\venv\Scripts\python.exe load_synthetic_2026.py
```
- A browser window may open for SSO login.
- **Exit code 0** means data quality passed; **exit code 1** means at least one new violation or failed 2026 check (details are printed).
- Safe to re-run: step 0 removes the previous run's synthetic rows first.

### 3.3 Expected output (abridged)
```
[0] Removing synthetic 2026 rows from any previous run
  - 16108 rows  FACTINTERNETSALES ...            (empty on the very first run)
[1] Loading synthetic 2026 dimension members
  +   365 rows  DIMDATE
  +  1000 rows  DIMCUSTOMER ...
[2] Loading synthetic 2026 facts
  + 16108 rows  FACTINTERNETSALES ...
[3a] DMF expectations on all ADVENTUREWORKS_DW.DBO tables
  KNOWN    DIMCUSTOMER.VALID_EMAILS: INVALID_EMAIL_COUNT = 39
  KNOWN    DIMEMPLOYEE.VALID_EMAILS: INVALID_EMAIL_COUNT = 2
  137/137 expectations met or known; 0 new violation(s)
[3b] Checks on the 2026 synthetic slice
  PASS  DimDate has all 365 days of 2026: 365 ...
  42/42 checks passed
Done: synthetic 2026 data loaded into ADVENTUREWORKS_DW.DBO; data quality PASSED (...)
```

### 3.4 Changing the volume
Edit the constants at the top of `load_synthetic_2026.py`:

| Constant | Default | Meaning |
| --- | --- | --- |
| `N_GEOGRAPHIES` | 10 | New geography rows |
| `N_CUSTOMERS` | 1000 | New customers |
| `N_RESELLERS` | 50 | New resellers |
| `N_EMPLOYEES` | 5 | New sales people |
| `N_PRODUCTS` | 20 | New products |
| `N_INTERNET_ORDERS` | 8000 | Internet orders (1–3 lines each) |
| `N_RESELLER_ORDERS` | 3000 | Reseller orders (1–5 lines each) |
| `INVENTORY_DAY_PCT` | 8 | % of product-days with a stock movement |
| `SEED` | 2026 | Python seed for dimension members |

> To load a different year, change `YEAR`. Note that the `SYN26` / `SO26` prefixes and the `SXA`/`SXB` codes are fixed, so a second year would need its own prefixes.

### 3.5 Important interaction with the main build
`build_adventureworks_dw.py` rebuilds every table from `ADVENTUREWORKS` with `mode="overwrite"`, which **removes all 2026 synthetic rows**. Run `load_synthetic_2026.py` again after any rebuild.

---

## 4. How the script works

### 4.1 Flow
```
main()
 ├─ connect (connection profile) → USE ROLE ACCOUNTADMIN, WAREHOUSE COMPUTE_WH,
 │                                   DATABASE ADVENTUREWORKS_DW, SCHEMA DBO
 ├─ [0] cleanup()                  → DELETE previous synthetic rows (facts first, then dimensions)
 ├─ [1] load_dimensions()          → append new dimension members
 ├─ [2] load_facts()               → append 2026 fact rows (FACT_STEPS order)
 ├─ [3a] evaluate_all_expectations() → SYSTEM$EVALUATE_DATA_QUALITY_EXPECTATIONS on every table
 └─ [3b] checks_2026()             → 42 checks on the 2026 slice → exit code 0 / 1
```

### 4.2 Key helpers

| Function | Purpose |
| --- | --- |
| `append(df, table)` | Casts every column to the target table's type, fills missing columns with NULL, then `save_as_table(mode="append", column_order="name")` |
| `max_key(table, key)` | New surrogate keys = current max + 1, 2, 3… |
| `rows_df(rows, cols)` | Small DataFrame from Python tuples (dimension members) |
| `rand(lo, hi, seed)` | `UNIFORM(lo, hi, RANDOM(seed))`: a random integer per row, generated inside Snowflake |
| `pick(df, choices, seed, tag)` | Attaches a random dimension member to each row (number the choices 1..N, give each row a random index, join). Uses `cache_result()` so the random values are generated only once |
| `sales_orders()` / `sales_measures()` | Generate orders and lines, then compute the measures with the same arithmetic as the real facts |

### 4.3 Generation rules
- **Dimensions** are generated in Python with `random.Random(2026)`, so names and attributes repeat on every run. Facts are generated in Snowflake (`GENERATOR` + `UNIFORM`/`RANDOM`), so nothing large is created on your machine.
- **Dates:**
  - Order date = 1 Jan 2026 + 0–349 days; ship date = order + 7 days; due date = order + 12 days. All dates stay inside 2026.
- **Products:** only products with `LISTPRICE > 0` are sold.
  - Internet price = list price.
  - Reseller price = 60% of list price (dealer price).
- **Promotions:** 80% of lines use "No Discount" (promotion alternate key 1); the rest use a random promotion and its discount.
- **Customers and resellers** are chosen per **order**, not per line. `SALESTERRITORYKEY` comes from the customer's or reseller's geography.
- **Currency:**
  - Internet orders: 70% USD, otherwise a random currency that has exchange rates.
  - Reseller orders: always USD.
- **Measures:**
  - `EXTENDEDAMOUNT` = qty × price, and `DISCOUNTAMOUNT` = extended × discount %.
  - `SALESAMOUNT` = extended − discount.
  - `TAXAMT` = 8% of sales, and `FREIGHT` = 2.5% of sales.
  - `TOTALPRODUCTCOST` = standard cost × qty.
- **FactInternetSalesReason:** the second reason is always the "next" reason, so the line × reason grain stays unique.
- **FactCurrencyRate:** each currency's last real rate ± 2% noise per day (new currencies start at 1.25). The end-of-day rate is ± 0.5% around the average.
- **FactSalesQuota:** 1 Jan, 1 Apr, 1 Jul and 1 Oct for every sales person, 100k–1M each.
- **FactProductInventory:**
  - Units in are 10–60 and units out are 0–40 per movement.
  - `UNITSBALANCE` continues from the product's last real balance, as a running total.

### 4.4 Data quality checks

**3a. Existing DMF expectations (137).** Evaluated on every table with `SYSTEM$EVALUATE_DATA_QUALITY_EXPECTATIONS`. Because the rows are appended, the DMFs attached by the main build stay in place. Their `TRIGGER_ON_CHANGES` schedule also re-runs them automatically after the load. Two expectations are listed in `KNOWN_VIOLATIONS` because they already fail on the real data: 39 customer and 2 employee emails with accented characters.

**3b. Checks on the 2026 data (42).**

| Group | Checks |
| --- | --- |
| Completeness | DimDate has exactly 365 days of 2026; every one of the 19 tables has synthetic/2026 rows |
| Uniqueness | DimDate 2026 keys unique (`DUPLICATE_COUNT`); internet 2026 order lines unique |
| Validity | Synthetic customer and employee emails valid (`INVALID_EMAIL_COUNT`) |
| Not null | All 5 internet and 6 reseller foreign keys have no NULLs in 2026 (`NULL_COUNT`) |
| Referential integrity | No orphan customers or resellers in 2026 sales |
| Business rules | Due and ship dates inside 2026; `SALESAMOUNT = EXTENDED − DISCOUNT`; no negative sales (`NEGATIVE_COUNT`); every synthetic product has inventory |

---

## 5. Steps performed while building the script

1. **Inspected the target schema.** Listed every column and data type of the 19 tables in `ADVENTUREWORKS_DW.INFORMATION_SCHEMA.COLUMNS`, so the synthetic rows match exactly.
2. **Checked the current state of the data:**
   - DimDate covered 20100101–20141231, and there were no 2026 rows yet.
   - There were 14 currencies with rates, 17 sales people and 304 products with a list price.
   - The international descriptions used 5 cultures.
3. **Designed the approach:**
   - Append only; never update real rows.
   - New surrogate keys continue after the current maximum.
   - Each synthetic row gets an identifying marker.
   - Clean up first, so the script is safe to re-run.
   - Reuse `build_adventureworks_dw.py` for configuration and DimDate.
   - Generate the facts inside Snowflake.
4. **Wrote `load_synthetic_2026.py`** with clean-up, dimension and fact loaders, and two layers of data quality checks.
5. **Fixed a column-mismatch bug before the first run.** The reconciliation query combined the internet and reseller tables with different column lists, so it was changed to select only the 3 amount columns from each.
6. **First run failed:** `Cannot perform DROP. This session does not have a current database`. Snowpark needs a current database for the temporary tables it creates for `create_dataframe` and `cache_result`.
   **Fix:** `session.use_database("ADVENTUREWORKS_DW")` and `session.use_schema("DBO")`.
7. **The first run also deleted a real row.** The original clean-up used name markers (`RESELLERNAME LIKE 'Synthetic%'`) and removed 1 real reseller. The cause, confirmed against the source:
   ```sql
   SELECT NAME FROM ADVENTUREWORKS.SALES.STORE WHERE NAME ILIKE 'Synthetic%';
   -- Synthetic Materials Manufacturing   <- a real AdventureWorks store
   ```
   **Fixes:**
   - All markers were switched to reserved key values (section 2.2), after confirming no real rows match them.
   - The DW was rebuilt with `build_adventureworks_dw.py` to restore the reseller (701 rows, reconciliation OK).
8. **Second run:** all dimensions and facts loaded, and 137/137 DMF expectations were met or known. The 2026 checks then failed with `Invalid argument types for function 'DUPLICATE_COUNT$V1'`.
   - **Finding:** a system DMF called ad hoc only accepts a plain column projection. Adding a `WHERE` clause breaks it.
   - **Fix:** the script creates **temporary views** of each 2026 slice (`V_FIS_2026`, `V_FRS_2026`, `V_DATE_2026`, `V_CUST_SYN`, `V_EMP_SYN`) and calls the DMFs on those. Temporary views exist only in the session that creates them, which is why a test from a separate session reported "does not exist".
9. **Third run:** 41 checks passed, then `DUPLICATE_COUNT` failed with `ROW(VARCHAR, NUMBER)`.
   - **Finding:** ad hoc `DUPLICATE_COUNT` accepts a single column only.
   - **Fix:** the two-column grain check uses `COUNT(*) - COUNT(DISTINCT SALESORDERNUMBER, SALESORDERLINENUMBER)`.
10. **Final run:** clean-up removed the previous run's rows, everything was reloaded, **137/137 expectations met or known, 42/42 checks passed, exit code 0**.
11. **Verified the real data is untouched:**
    ```sql
    SELECT (SELECT COUNT(*) FROM ADVENTUREWORKS_DW.DBO.FACTINTERNETSALES WHERE ORDERDATEKEY < 20260101),          -- 60398
           (SELECT ROUND(SUM(SALESAMOUNT),2) FROM ADVENTUREWORKS_DW.DBO.FACTRESELLERSALES WHERE ORDERDATEKEY < 20260101), -- 80487704.18
           (SELECT COUNT(*) FROM ADVENTUREWORKS_DW.DBO.DIMRESELLER WHERE RESELLERALTERNATEKEY < 9000000),         -- 701
           (SELECT COUNT(*) FROM ADVENTUREWORKS_DW.DBO.DIMRESELLER WHERE RESELLERNAME = 'Synthetic Materials Manufacturing'), -- 1
           (SELECT ROUND(SUM(SALESAMOUNT),2) FROM ADVENTUREWORKS_DW.DBO.FACTINTERNETSALES WHERE ORDERDATEKEY >= 20260101); -- 24234361.32
    ```

---

## 6. Useful queries after a load

```sql
-- 2026 rows per fact table
SELECT 'FACTINTERNETSALES' t, COUNT(*) FROM ADVENTUREWORKS_DW.DBO.FACTINTERNETSALES WHERE ORDERDATEKEY BETWEEN 20260101 AND 20261231
UNION ALL SELECT 'FACTRESELLERSALES', COUNT(*) FROM ADVENTUREWORKS_DW.DBO.FACTRESELLERSALES WHERE ORDERDATEKEY BETWEEN 20260101 AND 20261231
UNION ALL SELECT 'FACTCURRENCYRATE', COUNT(*) FROM ADVENTUREWORKS_DW.DBO.FACTCURRENCYRATE WHERE DATEKEY BETWEEN 20260101 AND 20261231
UNION ALL SELECT 'FACTPRODUCTINVENTORY', COUNT(*) FROM ADVENTUREWORKS_DW.DBO.FACTPRODUCTINVENTORY WHERE DATEKEY BETWEEN 20260101 AND 20261231;

-- 2026 internet sales by month and category
SELECT d.MONTHNUMBEROFYEAR, c.ENGLISHPRODUCTCATEGORYNAME, ROUND(SUM(f.SALESAMOUNT),2) sales
FROM ADVENTUREWORKS_DW.DBO.FACTINTERNETSALES f
JOIN ADVENTUREWORKS_DW.DBO.DIMDATE d ON d.DATEKEY = f.ORDERDATEKEY
JOIN ADVENTUREWORKS_DW.DBO.DIMPRODUCT p ON p.PRODUCTKEY = f.PRODUCTKEY
JOIN ADVENTUREWORKS_DW.DBO.DIMPRODUCTSUBCATEGORY s ON s.PRODUCTSUBCATEGORYKEY = p.PRODUCTSUBCATEGORYKEY
JOIN ADVENTUREWORKS_DW.DBO.DIMPRODUCTCATEGORY c ON c.PRODUCTCATEGORYKEY = s.PRODUCTCATEGORYKEY
WHERE d.CALENDARYEAR = 2026 GROUP BY 1,2 ORDER BY 1,2;

-- Current DMF expectation status for one table
SELECT EXPECTATION_NAME, METRIC_NAME, VALUE, EXPECTATION_VIOLATED
FROM TABLE(SYSTEM$EVALUATE_DATA_QUALITY_EXPECTATIONS(REF_ENTITY_NAME => 'ADVENTUREWORKS_DW.DBO.FACTRESELLERSALES'));

-- Remove ALL 2026 synthetic data without reloading: run the clean-up step only, or rebuild with
--   .\venv\Scripts\python.exe build_adventureworks_dw.py
```

### 6.1 Queries to filter only 2026 data, per table

Dimension tables have no year column of their own (except `DimDate`). In a dimension, "2026 data" means the rows added by the synthetic 2026 load, identified by the reserved business-key values in section 2.2.

**Dimensions: rows added for 2026**

```sql
-- DimDate: all 365 days of 2026
SELECT * FROM ADVENTUREWORKS_DW.DBO.DIMDATE
WHERE DATEKEY BETWEEN 20260101 AND 20261231;

SELECT * FROM ADVENTUREWORKS_DW.DBO.DIMCURRENCY
WHERE CURRENCYALTERNATEKEY IN ('SXA', 'SXB');

SELECT * FROM ADVENTUREWORKS_DW.DBO.DIMSALESTERRITORY
WHERE SALESTERRITORYALTERNATEKEY >= 9000;

SELECT * FROM ADVENTUREWORKS_DW.DBO.DIMGEOGRAPHY
WHERE STATEPROVINCECODE = 'SY' AND CITY LIKE 'Synthetic City %';

SELECT * FROM ADVENTUREWORKS_DW.DBO.DIMCUSTOMER
WHERE CUSTOMERALTERNATEKEY LIKE 'SYN26%';

SELECT * FROM ADVENTUREWORKS_DW.DBO.DIMRESELLER
WHERE RESELLERALTERNATEKEY >= 9000000;

SELECT * FROM ADVENTUREWORKS_DW.DBO.DIMEMPLOYEE
WHERE EMPLOYEENATIONALIDALTERNATEKEY LIKE 'SYN26%';

SELECT * FROM ADVENTUREWORKS_DW.DBO.DIMPRODUCTCATEGORY
WHERE PRODUCTCATEGORYALTERNATEKEY >= 9000;

SELECT * FROM ADVENTUREWORKS_DW.DBO.DIMPRODUCTSUBCATEGORY
WHERE PRODUCTSUBCATEGORYALTERNATEKEY >= 9000;

SELECT * FROM ADVENTUREWORKS_DW.DBO.DIMPRODUCT
WHERE PRODUCTALTERNATEKEY LIKE 'SYN26-%';

SELECT * FROM ADVENTUREWORKS_DW.DBO.DIMPROMOTION
WHERE PROMOTIONALTERNATEKEY >= 9000;

SELECT * FROM ADVENTUREWORKS_DW.DBO.DIMSALESREASON
WHERE SALESREASONALTERNATEKEY >= 9000;
```

**Facts: 2026 rows**

```sql
SELECT * FROM ADVENTUREWORKS_DW.DBO.FACTINTERNETSALES
WHERE ORDERDATEKEY BETWEEN 20260101 AND 20261231;

SELECT * FROM ADVENTUREWORKS_DW.DBO.FACTRESELLERSALES
WHERE ORDERDATEKEY BETWEEN 20260101 AND 20261231;

-- No date column: 2026 internet orders are numbered SO26I...
SELECT * FROM ADVENTUREWORKS_DW.DBO.FACTINTERNETSALESREASON
WHERE SALESORDERNUMBER LIKE 'SO26I%';

SELECT * FROM ADVENTUREWORKS_DW.DBO.FACTCURRENCYRATE
WHERE DATEKEY BETWEEN 20260101 AND 20261231;

SELECT * FROM ADVENTUREWORKS_DW.DBO.FACTSALESQUOTA
WHERE DATEKEY BETWEEN 20260101 AND 20261231;

SELECT * FROM ADVENTUREWORKS_DW.DBO.FACTPRODUCTINVENTORY
WHERE DATEKEY BETWEEN 20260101 AND 20261231;

-- No date column: descriptions of the 2026 synthetic products
SELECT f.*
FROM ADVENTUREWORKS_DW.DBO.FACTADDITIONALINTERNATIONALPRODUCTDESCRIPTION f
JOIN ADVENTUREWORKS_DW.DBO.DIMPRODUCT p ON p.PRODUCTKEY = f.PRODUCTKEY
WHERE p.PRODUCTALTERNATEKEY LIKE 'SYN26-%';
```

**Expected row counts (final run)**

| Table | Rows | Table | Rows |
| --- | --- | --- | --- |
| DimDate | 365 | FactInternetSales | 16,108 |
| DimCurrency | 2 | FactResellerSales | 8,864 |
| DimSalesTerritory | 1 | FactInternetSalesReason | 20,839 |
| DimGeography | 10 | FactCurrencyRate | 5,840 |
| DimCustomer | 1,000 | FactSalesQuota | 88 |
| DimReseller | 50 | FactProductInventory | 15,473 (varies slightly per run) |
| DimEmployee | 5 | FactAdditionalInternationalProductDescription | 100 |
| DimProductCategory | 1 | | |
| DimProductSubcategory | 2 | | |
| DimProduct | 20 | | |
| DimPromotion | 2 | | |
| DimSalesReason | 1 | | |

**Dimension rows actually used in 2026.** The 2026 facts also point at existing dimension rows, such as real 2011–2014 customers and products. To get every dimension row used in 2026, filter through the fact table instead. For example, all customers who bought online in 2026:

```sql
SELECT c.*
FROM ADVENTUREWORKS_DW.DBO.DIMCUSTOMER c
WHERE c.CUSTOMERKEY IN (
    SELECT CUSTOMERKEY FROM ADVENTUREWORKS_DW.DBO.FACTINTERNETSALES
    WHERE ORDERDATEKEY BETWEEN 20260101 AND 20261231);
```

The same pattern works for products, resellers, employees and the other dimensions; swap in the matching key and fact table.

---

## 7. Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| `This session does not have a current database` | The session needs `use_database` / `use_schema` (already in `main()`) |
| Real rows deleted during clean-up | Never mark synthetic rows by name. Use reserved key values; rebuild the DW to restore |
| `Invalid argument types for function 'NULL_COUNT$V1'` / `DUPLICATE_COUNT$V1` | Ad hoc DMF calls can't take a `WHERE` and accept a single column only. Use a temporary view, or plain SQL for multi-column checks |
| Temp view "does not exist or not authorized" | Temporary views are visible only in the session that created them |
| `EXPECTATION_VIOLATED` always looks true | It is returned as the string `'TRUE'`/`'FALSE'`; compare as text |
| Exit code 1 | A new expectation violation or a failed 2026 check. See the `VIOLATED` / `FAIL` lines |
| 2026 data disappeared | `build_adventureworks_dw.py` was run (it overwrites the tables). Re-run `load_synthetic_2026.py` |
| `ModuleNotFoundError: snowflake` or `build_adventureworks_dw` | Run with `.\venv\Scripts\python.exe` from the Project_1 folder |
| Row counts differ slightly between runs (e.g. inventory) | Expected. Row order going into the random functions isn't guaranteed, so random assignments vary; all checks still apply |

---

## 8. Related files

| File | Purpose |
| --- | --- |
| `load_synthetic_2026.py` | The 2026 synthetic load and data quality script described here |
| `build_adventureworks_dw.py` | Builds `ADVENTUREWORKS_DW` from `ADVENTUREWORKS` and attaches the DMFs (required first) |
| `Snowflake Adventureworks_to_SnowflakeAdventureWorks_DWH.md` | Documentation of the DW build |
| `migrate_adventureworks.py` / `SQL_Server_to_Snowflake_Migration_Data_Load_Skill.MD` | Earlier step: SQL Server → Snowflake `ADVENTUREWORKS` |
| `requirements.txt` | Python dependencies |
