"""Export ADVENTUREWORKS_DW.DBO artefacts into the 2026_Tables_Datasets folder.

Creates:
  DDL/<TABLE>.sql                     - CREATE TABLE DDL for each of the 19 tables (from GET_DDL)
  DDL/00_ALL_TABLES_DDL.sql           - all 19 DDLs in one runnable script (database + schema first)
  Data_Quality_DMF_Checks.sql         - every data quality check and DMF used on these tables
  CSV_2026/<TABLE>_2026.csv           - the 2026 rows of each table (header row, UTF-8)
  CSV_2026/00_ROW_COUNTS.csv          - row count per exported file

Usage:  venv\\Scripts\\python.exe export_2026_datasets.py
"""
import os
import sys

from snowflake.snowpark import Session

# build_adventureworks_dw.py lives in the sibling folder 02_Data_Warehouse_Star_Schema
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "02_Data_Warehouse_Star_Schema"))
import build_adventureworks_dw as bdw
import load_synthetic_2026 as syn

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "2026_Tables_Datasets")
DDL_DIR = os.path.join(OUT_DIR, "DDL")
CSV_DIR = os.path.join(OUT_DIR, "CSV_2026")
TABLES = [name for name, _ in bdw.BUILD_STEPS]   # 19 tables, in dependency order (dimensions first)
DK = f"BETWEEN {syn.DK_START} AND {syn.DK_END}"

# WHERE clause that selects the 2026 rows of each table (same filters as 2026_Data_Load.MD section 6.1)
FILTERS_2026 = dict(syn.SYNTHETIC_DIM_MARKERS)
FILTERS_2026.update({
    "FACTINTERNETSALES": f"ORDERDATEKEY {DK}",
    "FACTRESELLERSALES": f"ORDERDATEKEY {DK}",
    "FACTINTERNETSALESREASON": "SALESORDERNUMBER LIKE 'SO26I%'",
    "FACTCURRENCYRATE": f"DATEKEY {DK}",
    "FACTSALESQUOTA": f"DATEKEY {DK}",
    "FACTPRODUCTINVENTORY": f"DATEKEY {DK}",
    "FACTADDITIONALINTERNATIONALPRODUCTDESCRIPTION":
        f"PRODUCTKEY IN (SELECT PRODUCTKEY FROM {bdw.tgt_name('DIMPRODUCT')} WHERE PRODUCTALTERNATEKEY LIKE 'SYN26-%')",
})

session: Session = None


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


# ---- 1. DDL --------------------------------------------------------------------------------
def export_ddl():
    print("\n[1] Table DDL")
    os.makedirs(DDL_DIR, exist_ok=True)
    combined = [f"-- CREATE TABLE DDL for {bdw.TGT_DB}.{bdw.TGT_SCHEMA} (19 tables), exported with GET_DDL",
                "-- Note: GET_DDL does not include DMF associations; see ../Data_Quality_DMF_Checks.sql", "",
                f"CREATE DATABASE IF NOT EXISTS {bdw.TGT_DB};", f"CREATE SCHEMA IF NOT EXISTS {bdw.TGT_DB}.{bdw.TGT_SCHEMA};",
                f"USE SCHEMA {bdw.TGT_DB}.{bdw.TGT_SCHEMA};", ""]
    for table in TABLES:
        ddl = session.sql(f"SELECT GET_DDL('TABLE', '{bdw.tgt_name(table)}')").collect()[0][0].strip()
        write(os.path.join(DDL_DIR, f"{table}.sql"),
              f"USE SCHEMA {bdw.TGT_DB}.{bdw.TGT_SCHEMA};\n\n{ddl}\n")
        combined += [f"-- {table}", ddl, ""]
        print(f"  {table}.sql")
    write(os.path.join(DDL_DIR, "00_ALL_TABLES_DDL.sql"), "\n".join(combined))
    print("  00_ALL_TABLES_DDL.sql")


# ---- 2. Data quality / DMF script ----------------------------------------------------------
def expected(desc):
    """Pass rule of a 2026 check, as text (mirrors the lambdas in load_synthetic_2026.build_checks_2026)."""
    if "365 days" in desc:
        return "= 365"
    if " has " in desc:
        return "> 0"
    return "= 0"


def export_dq_script():
    print("\n[2] Data quality / DMF script")
    out = [
        "-- =====================================================================================",
        f"-- Data quality checks and Data Metric Functions (DMFs) for {bdw.TGT_DB}.{bdw.TGT_SCHEMA}",
        "-- Generated from build_adventureworks_dw.py and load_synthetic_2026.py (the scripts that apply them).",
        "-- Sections:",
        "--   1. Source quality gate   (ad hoc system DMFs on ADVENTUREWORKS, run before the DW build)",
        "--   2. DMF associations      (schedule + DMF + expectation per table; 137 expectations)",
        "--   3. Evaluate expectations (run every expectation now)",
        "--   4. 2026 data checks      (run after load_synthetic_2026.py)",
        "--   5. Monitoring queries",
        "-- Requires Enterprise Edition (Data Quality Monitoring).",
        "-- =====================================================================================",
        "USE ROLE ACCOUNTADMIN;", f"USE WAREHOUSE {bdw.WAREHOUSE};", f"USE SCHEMA {bdw.TGT_DB}.{bdw.TGT_SCHEMA};", "",
        "-- -------------------------------------------------------------------------------------",
        "-- 1. Source quality gate: every value must equal the expected value (0)",
        "-- -------------------------------------------------------------------------------------",
    ]
    for desc, dmf, query, exp in bdw.SOURCE_CHECKS:
        out.append(f"SELECT '{desc}' AS check_name, SNOWFLAKE.CORE.{dmf}({query}) AS value, {exp} AS expected;")

    out += ["", "-- -------------------------------------------------------------------------------------",
            "-- 2. DMF associations. The schedule must be set before DMFs can be added.",
            "--    TRIGGER_ON_CHANGES = Snowflake re-runs the checks whenever the table's data changes.",
            "--    (CREATE OR REPLACE / overwrite of a table removes its DMFs: re-run this section after a rebuild.)",
            "-- -------------------------------------------------------------------------------------"]
    total = 0
    for table in TABLES:
        bindings = bdw.dmf_bindings(table)
        total += len(bindings)
        out += ["", f"-- {table}: {len(bindings)} DMFs",
                f"ALTER TABLE {bdw.tgt_name(table)} SET DATA_METRIC_SCHEDULE = 'TRIGGER_ON_CHANGES';"]
        out += [f"ALTER TABLE {bdw.tgt_name(table)} ADD DATA METRIC FUNCTION {b};" for b in bindings]

    out += ["", "-- -------------------------------------------------------------------------------------",
            f"-- 3. Evaluate every expectation now (EXPECTATION_VIOLATED is returned as the text 'TRUE'/'FALSE')",
            "--    Known accepted findings: DIMCUSTOMER.VALID_EMAILS (39) and DIMEMPLOYEE.VALID_EMAILS (2) -",
            "--    real source emails with accented characters.",
            "-- -------------------------------------------------------------------------------------"]
    out += [f"SELECT '{t}' AS table_name, EXPECTATION_NAME, METRIC_NAME, VALUE, EXPECTATION_VIOLATED\n"
            f"FROM TABLE(SYSTEM$EVALUATE_DATA_QUALITY_EXPECTATIONS(REF_ENTITY_NAME => '{bdw.tgt_name(t)}'));" for t in TABLES]

    views, checks = syn.build_checks_2026()
    out += ["", "-- -------------------------------------------------------------------------------------",
            "-- 4. 2026 data checks. Ad hoc DMF calls only accept a plain column projection (no WHERE),",
            "--    so the 2026 slices are exposed as temporary views first (visible in this session only).",
            "-- -------------------------------------------------------------------------------------"]
    out += [f"CREATE OR REPLACE TEMPORARY VIEW {bdw.tgt_name(n)} AS {q};" for n, q in views.items()]
    out.append("")
    for desc, query, _ in checks:
        out.append(f"SELECT '{desc}' AS check_name, ({query}) AS value, '{expected(desc)}' AS expected;")

    out += ["", "-- -------------------------------------------------------------------------------------",
            "-- 5. Monitoring",
            "-- -------------------------------------------------------------------------------------",
            "-- DMFs attached to a table",
            f"SELECT METRIC_NAME, REF_ARGUMENTS, SCHEDULE, SCHEDULE_STATUS FROM TABLE({bdw.TGT_DB}.INFORMATION_SCHEMA.DATA_METRIC_FUNCTION_REFERENCES(",
            f"    REF_ENTITY_NAME => '{bdw.tgt_name('FACTINTERNETSALES')}', REF_ENTITY_DOMAIN => 'table'));",
            "-- Expectations defined on a table",
            f"SELECT METRIC_NAME, EXPECTATION_NAME, EXPECTATION_EXPRESSION FROM TABLE({bdw.TGT_DB}.INFORMATION_SCHEMA.DATA_METRIC_FUNCTION_EXPECTATIONS(",
            f"    REF_ENTITY_NAME => '{bdw.tgt_name('FACTINTERNETSALES')}', REF_ENTITY_DOMAIN => 'table'));",
            "-- History of scheduled DMF results",
            "SELECT * FROM TABLE(SNOWFLAKE.LOCAL.DATA_QUALITY_MONITORING_RESULTS(",
            f"    REF_ENTITY_NAME => '{bdw.tgt_name('DIMCUSTOMER')}', REF_ENTITY_DOMAIN => 'table')) ORDER BY MEASUREMENT_TIME DESC;",
            "-- Rows behind a failing system DMF",
            "SELECT * FROM TABLE(SYSTEM$DATA_METRIC_SCAN(",
            f"    REF_ENTITY_NAME => '{bdw.tgt_name('DIMCUSTOMER')}', METRIC_NAME => 'SNOWFLAKE.CORE.INVALID_EMAIL_COUNT',",
            "    ARGUMENT_NAME => 'EMAILADDRESS'));", ""]
    write(os.path.join(OUT_DIR, "Data_Quality_DMF_Checks.sql"), "\n".join(out))
    print(f"  Data_Quality_DMF_Checks.sql: {len(bdw.SOURCE_CHECKS)} source checks, {total} DMF expectations, "
          f"{len(checks)} 2026 checks")
    return total


# ---- 3. CSV of 2026 data -------------------------------------------------------------------
def export_csv():
    print("\n[3] 2026 data to CSV")
    os.makedirs(CSV_DIR, exist_ok=True)
    counts = ["TABLE_NAME,ROWS_EXPORTED,FILE"]
    for table in TABLES:
        df = session.sql(f"SELECT * FROM {bdw.tgt_name(table)} WHERE {FILTERS_2026[table]}").to_pandas()
        name = f"{table}_2026.csv"
        df.to_csv(os.path.join(CSV_DIR, name), index=False, encoding="utf-8")
        counts.append(f"{table},{len(df)},{name}")
        print(f"  {len(df):>6} rows  {name}")
    write(os.path.join(CSV_DIR, "00_ROW_COUNTS.csv"), "\n".join(counts) + "\n")


def main():
    global session
    session = Session.builder.config("connection_name", bdw.SNOWFLAKE_CONNECTION).create()
    session.use_role("ACCOUNTADMIN")
    session.use_warehouse(bdw.WAREHOUSE)
    bdw.session = syn.session = session
    os.makedirs(OUT_DIR, exist_ok=True)

    export_ddl()
    total = export_dq_script()
    export_csv()

    # cross-check: the generated script must describe exactly the DMFs attached in Snowflake
    attached = sum(session.sql(
        f"SELECT COUNT(*) FROM TABLE({bdw.TGT_DB}.INFORMATION_SCHEMA.DATA_METRIC_FUNCTION_REFERENCES("
        f"REF_ENTITY_NAME => '{bdw.tgt_name(t)}', REF_ENTITY_DOMAIN => 'table'))").collect()[0][0] for t in TABLES)
    print(f"\nDMFs in script: {total}, DMFs attached in Snowflake: {attached} -> {'MATCH' if total == attached else 'MISMATCH'}")
    print(f"Output folder: {OUT_DIR}")
    session.close()


if __name__ == "__main__":
    main()
