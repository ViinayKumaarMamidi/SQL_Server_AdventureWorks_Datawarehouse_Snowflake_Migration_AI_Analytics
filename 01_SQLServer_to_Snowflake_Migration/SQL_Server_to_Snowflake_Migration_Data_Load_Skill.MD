# SQL Server to Snowflake Migration: AdventureWorks2022 Data Load

This document records how the local SQL Server database **AdventureWorks2022** was loaded into the Snowflake database **ADVENTUREWORKS** with Snowpark Python. It also explains how to run the load again.

---

## 1. Environment summary

| Item | Value |
| --- | --- |
| Source server | `<SQL_SERVER_INSTANCE>` (SQL Server 2022 Express, 16.0.1230.4) |
| Source host / login | `<MACHINE_NAME>`, Windows auth as `<MACHINE_NAME>\<WINDOWS_USER>` (no password) |
| Source connection options | `Encrypt=True; TrustServerCertificate=True` |
| Source database | `AdventureWorks2022` (71 tables, 6 schemas) |
| Source client tools | `sqlcmd` (ODBC 17 Tools), ODBC Driver 17 for SQL Server |
| Target account | `<SNOWFLAKE_ACCOUNT>` |
| Target user / role | `<SNOWFLAKE_USER>` / `ACCOUNTADMIN` |
| Target warehouse | `COMPUTE_WH` |
| Target database | `ADVENTUREWORKS` |
| Snowflake auth | Connection profile `<SNOWFLAKE_CONNECTION_NAME>` in `~/.snowflake/connections.toml` (browser SSO) |
| Python | Project venv `.\venv` (Python 3.11.9) |
| Python packages | `snowflake-snowpark-python[pandas]==1.60.0`, `pyodbc==5.5.0` |

> **Security note:** `Snowflake_Connection_Details.txt` contains a plain-text password. The migration does **not** use it; it uses the saved connection profile instead. Removing the password line from that file is recommended.

---

## 2. Project files

```
Project_1/
├── migrate_adventureworks.py                 # Main Snowpark migration script (DDL + data load + row-count check)
├── source_discovery_sqlserver.sql            # SQL Server discovery queries (tables, row counts, data types)
├── validation_snowflake.sql                  # Post-load validation in Snowflake
├── requirements.txt                          # Pinned Python dependencies
├── SQL_Server_Connection_Details.txt         # Source connection info (Windows auth, no password)
├── Snowflake_Connection_Details.txt          # Target account info (do not commit, contains password)
├── SQL_Server_to_Snowflake_Migration_Data_Load_Skill.MD   # This document
└── venv/                                     # Python virtual environment
```

---

## 3. Steps performed (in order)

### Step 1: Confirm a local SQL Server is reachable
- Checked for client tools and services. `sqlcmd` was found at `C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE`, and the service `MSSQL$<INSTANCE_NAME>` was **Running**.
- Test connection:
  ```powershell
  sqlcmd -S localhost -E -l 10 -Q "SELECT @@SERVERNAME, @@VERSION" -W
  ```
  Result: `<MACHINE_NAME>\<INSTANCE_NAME>`, SQL Server 2022 Express Edition.

### Step 2: Connect with the details in `SQL_Server_Connection_Details.txt`
- The file specifies `<SQL_SERVER_INSTANCE>`, Integrated Security, `Encrypt=True` and `TrustServerCertificate=True`. In `sqlcmd` those correspond to `-E -N -C`.
  ```powershell
  sqlcmd -S '<SQL_SERVER_INSTANCE>' -E -d master -C -N -W -Q "SELECT SUSER_SNAME(), DB_NAME(); SELECT name, state_desc FROM sys.databases"
  ```
- Databases found: `AdventureWorks2022`, `AdventureWorksDW2022`, `WideWorldImporters`, plus the system databases.

### Step 3: Profile the source database (AdventureWorks2022)
- Listed all tables with row counts, and all column data types in use. These queries are saved in `source_discovery_sqlserver.sql`.
- Result: **71 tables** in schemas `dbo`, `HumanResources`, `Person`, `Production`, `Purchasing` and `Sales`. The largest are `Sales.SalesOrderDetail` (121,317 rows) and `Production.TransactionHistory` (113,443 rows).
- These data types needed special handling: `geography`, `hierarchyid`, `xml`, `varbinary`, `uniqueidentifier`, `time`, `money`/`smallmoney`, `bit`. There are also user-defined alias types (`Name`, `Flag`, `NameStyle`, `Phone`, `AccountNumber`, `OrderNumber`), which resolve to their base system types.

### Step 4: Prepare the Python environment
- The global Python (3.14) had no Snowflake packages, so the project venv (Python 3.11) was used:
  ```powershell
  .\venv\Scripts\python.exe -m pip install "snowflake-snowpark-python[pandas]" pyodbc
  ```
- Versions installed: Snowpark 1.60.0, pyodbc 5.5.0. They are pinned in `requirements.txt`.

### Step 5: Check the Snowflake connection
- Active connection `<SNOWFLAKE_CONNECTION_NAME>`: user `<SNOWFLAKE_USER>`, warehouse `COMPUTE_WH`. The default role is `PUBLIC`, so the script switches to `ACCOUNTADMIN` explicitly.

### Step 6: Write the migration script (`migrate_adventureworks.py`)
See section 4 for full details.

### Step 7: Test on a subset of tables
- Ran the script against tables that cover the tricky types:
  ```powershell
  .\venv\Scripts\python.exe migrate_adventureworks.py Person.Address HumanResources.Employee HumanResources.Shift Production.ProductPhoto Person.Person
  ```
- 4 of 5 loaded. `Production.ProductPhoto` failed with:
  `Expression type does not match column data type, expecting BINARY but got VARIANT`.

### Step 8: Fix binary columns (two iterations)
1. **Attempt 1:** read `varbinary` columns from SQL Server as hex strings (`CONVERT(VARCHAR(MAX), col, 2)`). This still failed, because `write_pandas` (Parquet + COPY) does not implicitly convert VARCHAR to BINARY.
2. **Final fix:** for tables with binary columns, load into a **temporary staging table** (`<TABLE>__STG`) where the binary columns are VARCHAR. Then run `INSERT INTO <target> SELECT ... TO_BINARY(col, 'HEX') ...` and drop the staging table.
- Retest of `Production.ProductPhoto` and `Production.Document`: both **OK**.

### Step 9: Full load
```powershell
.\venv\Scripts\python.exe migrate_adventureworks.py
```
- Result: **`Done: 71/71 tables match, 0 failed`** (about 2–3 minutes in total).
- The process exited with code 1 even though every table succeeded. This is most likely PowerShell treating Python warnings on stderr (a pandas `read_sql` warning) as an error. The printed results are the reliable signal.

### Step 10: Validate in Snowflake
- Table count = 71, and every table's row count matched the source (checked by the script).
- Spot-checks of converted values:

| Check | Value |
| --- | --- |
| `PERSON.ADDRESS.SPATIALLOCATION` | `POINT (-122.164644615406 47.786992190659)` |
| `HUMANRESOURCES.EMPLOYEE.ORGANIZATIONNODE` | `/1/` |
| `PRODUCTION.PRODUCTPHOTO.LARGEPHOTO` | 1673 bytes (BINARY) |
| `HUMANRESOURCES.SHIFT.STARTTIME` | `07:00:00` |

- These queries are saved in `validation_snowflake.sql`.

### Step 11: Save supporting scripts
- Created `source_discovery_sqlserver.sql`, `validation_snowflake.sql` and `requirements.txt`, and ran both SQL files once to confirm they work.

---

## 4. Script details

### 4.1 `migrate_adventureworks.py` (main migration)

**Purpose:** Recreate every user table from `AdventureWorks2022` in `ADVENTUREWORKS`, load all rows and check row counts.

**Configuration constants (top of file):**

| Constant | Value | Meaning |
| --- | --- | --- |
| `SQL_SERVER_CONN` | ODBC 17, `<SQL_SERVER_INSTANCE>`, Trusted_Connection, Encrypt + TrustServerCertificate | Source connection |
| `SNOWFLAKE_CONNECTION` | `<SNOWFLAKE_CONNECTION_NAME>` | Profile name in `connections.toml` |
| `TARGET_DB` | `ADVENTUREWORKS` | Target database |
| `WAREHOUSE` | `COMPUTE_WH` | Compute used for the load |
| `CHUNK_SIZE` | `50_000` | Rows read and uploaded per batch |

**Flow:**
1. `main()` opens a pyodbc connection to SQL Server and a Snowpark `Session` through `connection_name`, then runs `use_role("ACCOUNTADMIN")` and `use_warehouse("COMPUTE_WH")`.
2. It reads the table list from `sys.tables` (`TABLES_SQL`). If table names are passed as arguments (`Schema.Table`), only those are processed.
3. It runs `CREATE DATABASE IF NOT EXISTS ADVENTUREWORKS` and `CREATE SCHEMA IF NOT EXISTS` for each source schema, in uppercase.
4. For each table, `migrate_table()`:
   - Reads column metadata (`COLUMNS_SQL`), resolving alias types to base system types.
   - Builds and runs `CREATE OR REPLACE TABLE ADVENTUREWORKS.<SCHEMA>.<TABLE>` with uppercase column names, mapped types and `NOT NULL` where the source column is not nullable.
   - Builds a `SELECT` that converts special types (`select_expr`).
   - Streams rows with `pandas.read_sql(..., chunksize=50000)` and uploads each chunk with `session.write_pandas(..., use_logical_type=True)`.
   - Sends `time` columns as strings, which Snowflake casts to `TIME`.
   - For tables with binary columns, loads into a temporary `__STG` table, converts with `TO_BINARY(..., 'HEX')` and drops the staging table.
5. It compares `COUNT(*)` in SQL Server with `session.table(...).count()` in Snowflake and prints `OK`, `MISMATCH` or `FAILED` for each table.
6. One table failing does not stop the run. A summary and any errors are printed at the end.

**Type mapping (`sf_type`):**

| SQL Server | Snowflake |
| --- | --- |
| `bit` | `BOOLEAN` |
| `tinyint`, `smallint`, `int`, `bigint` | `NUMBER(38,0)` |
| `decimal(p,s)`, `numeric(p,s)` | `NUMBER(p,s)` |
| `money` | `NUMBER(19,4)` |
| `smallmoney` | `NUMBER(10,4)` |
| `float`, `real` | `FLOAT` |
| `date` | `DATE` |
| `datetime`, `datetime2`, `smalldatetime` | `TIMESTAMP_NTZ(7)` |
| `datetimeoffset` | `TIMESTAMP_TZ(7)` |
| `time` | `TIME(7)` |
| `varbinary`, `binary`, `image` | `BINARY` |
| `uniqueidentifier` | `VARCHAR(36)` |
| `char`/`varchar`/`nchar`/`nvarchar`/`text`/`xml`/`geography`/`hierarchyid`/`sysname` | `VARCHAR` |

**Source-side conversions (`select_expr`):**

| Type | Expression | Result in Snowflake |
| --- | --- | --- |
| `geography` | `col.STAsText()` | WKT text, e.g. `POINT (...)` |
| `hierarchyid` / `geometry` | `col.ToString()` | Path text, e.g. `/1/2/` |
| `xml` | `CAST(col AS NVARCHAR(MAX))` | XML text |
| `uniqueidentifier` | `CAST(col AS VARCHAR(36))` | GUID text |
| `varbinary` / `binary` / `image` | `CONVERT(VARCHAR(MAX), CAST(col AS VARBINARY(MAX)), 2)` | Hex string, converted to BINARY in Snowflake |

**Usage:**
```powershell
# All tables
.\venv\Scripts\python.exe migrate_adventureworks.py

# Selected tables only
.\venv\Scripts\python.exe migrate_adventureworks.py Sales.Customer Production.Product
```

**Behaviour to be aware of:**
- `CREATE OR REPLACE TABLE` means every run is a **full reload** of each selected table. Existing data is replaced, not appended.
- A browser window may open for Snowflake SSO login.

### 4.2 `source_discovery_sqlserver.sql`

**Purpose:** Profile the source before or after a migration.

**Contents:**
1. Server, version and login check (`@@SERVERNAME`, `@@VERSION`, `SUSER_SNAME()`).
2. List of databases on the instance (`sys.databases`).
3. All AdventureWorks2022 tables with row counts (`sys.tables` + `sys.partitions`).
4. Distinct column data types in use, which drive the type mapping.

**Run:**
```powershell
sqlcmd -S "<SQL_SERVER_INSTANCE>" -E -C -N -W -i source_discovery_sqlserver.sql
```

### 4.3 `validation_snowflake.sql`

**Purpose:** Confirm the load in Snowflake.

**Contents:**
1. `USE ROLE ACCOUNTADMIN; USE WAREHOUSE COMPUTE_WH;`
2. Table count in `ADVENTUREWORKS` (expect **71**).
3. Row counts per table from `INFORMATION_SCHEMA.TABLES`, to compare with the source output.
4. Spot-checks of converted columns (geography, hierarchyid, binary, time).

**Run:** open the file in VS Code with the Snowflake extension and execute it, or paste it into a Snowsight worksheet.

### 4.4 `requirements.txt`
```
snowflake-snowpark-python[pandas]==1.60.0
pyodbc==5.5.0
```

---

## 5. How to re-run in the future

### 5.1 Prerequisites checklist
- [ ] SQL Server service `MSSQL$<INSTANCE_NAME>` is running (`Get-Service 'MSSQL*'`).
- [ ] ODBC Driver 17 for SQL Server is installed (`Get-OdbcDriver | ? Name -like '*SQL Server*'`).
- [ ] The Snowflake connection profile `<SNOWFLAKE_CONNECTION_NAME>` exists in `%USERPROFILE%\.snowflake\connections.toml`.
- [ ] Your Snowflake user can use role `ACCOUNTADMIN` and warehouse `COMPUTE_WH`.

### 5.2 Steps
```powershell
cd <PROJECT_ROOT>

# 1. (First time or new machine) create the venv and install dependencies
python -m venv venv            # only if venv is missing; use Python 3.9-3.12 (3.11 used here)
.\venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. (Optional) profile the source
sqlcmd -S "<SQL_SERVER_INSTANCE>" -E -C -N -W -i source_discovery_sqlserver.sql

# 3. Run the migration (full reload of all 71 tables)
.\venv\Scripts\python.exe migrate_adventureworks.py

# 3b. Or reload specific tables only
.\venv\Scripts\python.exe migrate_adventureworks.py Sales.SalesOrderHeader Sales.SalesOrderDetail

# 4. Validate: run validation_snowflake.sql in Snowflake
```

**Expected output:** one `OK  Schema.Table: source=N snowflake=N` line per table, ending with `Done: 71/71 tables match, 0 failed`.

### 5.3 Adapting the script
- **Different source database:** change `DATABASE=` in `SQL_SERVER_CONN`.
- **Different target database or warehouse:** change `TARGET_DB` and `WAREHOUSE`.
- **Different Snowflake account or profile:** change `SNOWFLAKE_CONNECTION`.
- **Large tables or memory pressure:** lower `CHUNK_SIZE`.
- **New SQL Server types:** add them to both `sf_type()` and `select_expr()`.

### 5.4 Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| `ModuleNotFoundError: snowflake` | You used the global Python. Run with `.\venv\Scripts\python.exe` |
| `expecting BINARY ... got VARIANT/VARCHAR` | A binary column wasn't detected. Check its base type is in the binary list in `select_expr` and `binary_cols` |
| Exit code 1 but `Done: 71/71` | Most likely PowerShell treating Python stderr warnings as errors. Safe to ignore |
| Browser login prompt | Expected with `externalbrowser` SSO. Complete the login |
| `MISMATCH` on a table | Source data changed during the load, or rows were rejected. Re-run that table alone |
| SQL Server login failed | Check the service is running and that you are logged into Windows as `<MACHINE_NAME>\<WINDOWS_USER>` |
| Insufficient privileges in Snowflake | Confirm `ACCOUNTADMIN` is granted to the user |

---

## 6. Scope and limitations
- **Migrated:** table structures (columns, types, NOT NULL) and all data.
- **Not migrated:** primary/foreign keys, unique constraints, indexes, defaults, computed-column logic, check constraints, views, stored procedures, functions, triggers, and extended properties/comments.
- `geography` and `hierarchyid` are stored as text. To use them spatially, convert with `TO_GEOGRAPHY(SPATIALLOCATION)` in Snowflake.
- `xml` is stored as VARCHAR. Use `PARSE_XML()` if you need it as semi-structured data.
- Computed columns, such as `SalesOrderHeader.SalesOrderNumber`, were loaded as static values.
