"""Migrate all tables from local SQL Server AdventureWorks2022 into Snowflake database ADVENTUREWORKS using Snowpark.

Usage:  venv\\Scripts\\python.exe migrate_adventureworks.py [Schema.Table ...]
"""
import os
import sys
import time

import pandas as pd
import pyodbc
from snowflake.snowpark import Session

SQL_SERVER_CONN = (
    "DRIVER={ODBC Driver 17 for SQL Server};SERVER=" + os.getenv("SQL_SERVER_INSTANCE", "localhost") + ";"
    "DATABASE=AdventureWorks2022;Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes"
)
SNOWFLAKE_CONNECTION = os.getenv("SNOWFLAKE_CONNECTION_NAME", "default")  # profile in ~/.snowflake/connections.toml
TARGET_DB = "ADVENTUREWORKS"
WAREHOUSE = "COMPUTE_WH"
CHUNK_SIZE = 50_000

# Column metadata, resolving alias types (Name, Flag, Phone, ...) to their base system type
COLUMNS_SQL = """
SELECT c.name AS col, bt.name AS base_type, c.max_length, c.precision, c.scale, c.is_nullable
FROM sys.columns c
JOIN sys.types t  ON t.user_type_id = c.user_type_id
JOIN sys.types bt ON bt.user_type_id = CASE WHEN t.is_user_defined = 1 THEN t.system_type_id ELSE t.user_type_id END
WHERE c.object_id = OBJECT_ID(?)
ORDER BY c.column_id
"""

TABLES_SQL = """
SELECT s.name, t.name FROM sys.tables t JOIN sys.schemas s ON s.schema_id = t.schema_id
WHERE t.is_ms_shipped = 0 ORDER BY s.name, t.name
"""


def sf_type(base_type, max_length, precision, scale):
    """Map a SQL Server base type to a Snowflake type."""
    if base_type == "bit":
        return "BOOLEAN"
    if base_type in ("tinyint", "smallint", "int", "bigint"):
        return "NUMBER(38,0)"
    if base_type in ("decimal", "numeric"):
        return f"NUMBER({precision},{scale})"
    if base_type == "money":
        return "NUMBER(19,4)"
    if base_type == "smallmoney":
        return "NUMBER(10,4)"
    if base_type in ("float", "real"):
        return "FLOAT"
    if base_type == "date":
        return "DATE"
    if base_type in ("datetime", "datetime2", "smalldatetime"):
        return "TIMESTAMP_NTZ(7)"
    if base_type == "datetimeoffset":
        return "TIMESTAMP_TZ(7)"
    if base_type == "time":
        return "TIME(7)"
    if base_type in ("varbinary", "binary", "image"):
        return "BINARY"
    if base_type == "uniqueidentifier":
        return "VARCHAR(36)"
    # char/varchar/nchar/nvarchar/text/xml/geography(WKT)/hierarchyid(path string)/sysname
    return "VARCHAR"


def select_expr(col, base_type):
    """SQL Server expression that returns a value pyodbc/pandas can carry to Snowflake."""
    q = f"[{col}]"
    if base_type == "geography":
        return f"{q}.STAsText() AS {q}"
    if base_type in ("hierarchyid", "geometry"):
        return f"{q}.ToString() AS {q}"
    if base_type == "xml":
        return f"CAST({q} AS NVARCHAR(MAX)) AS {q}"
    if base_type == "uniqueidentifier":
        return f"CAST({q} AS VARCHAR(36)) AS {q}"
    if base_type in ("varbinary", "binary", "image"):
        # hex string; Snowflake's default BINARY_INPUT_FORMAT (HEX) converts it on load
        return f"CONVERT(VARCHAR(MAX), CAST({q} AS VARBINARY(MAX)), 2) AS {q}"
    return q


def migrate_table(session, src, schema, table):
    cur = src.cursor()
    cols = cur.execute(COLUMNS_SQL, f"[{schema}].[{table}]").fetchall()

    target = f'{TARGET_DB}.{schema.upper()}.{table.upper()}'
    ddl_cols = ",\n  ".join(
        f'"{c.col.upper()}" {sf_type(c.base_type, c.max_length, c.precision, c.scale)}'
        + ("" if c.is_nullable else " NOT NULL")
        for c in cols
    )
    session.sql(f"CREATE OR REPLACE TABLE {target} (\n  {ddl_cols}\n)").collect()

    time_cols = [c.col.upper() for c in cols if c.base_type == "time"]
    binary_cols = {c.col.upper() for c in cols if c.base_type in ("varbinary", "binary", "image")}
    query = f"SELECT {', '.join(select_expr(c.col, c.base_type) for c in cols)} FROM [{schema}].[{table}]"

    # Binary columns arrive as hex text, so stage them in an all-VARCHAR table and convert with TO_BINARY
    load_table = f"{table.upper()}__STG" if binary_cols else table.upper()
    if binary_cols:
        stg_cols = ", ".join(
            f'"{c.col.upper()}" ' + ("VARCHAR" if c.col.upper() in binary_cols
                                     else sf_type(c.base_type, c.max_length, c.precision, c.scale))
            for c in cols
        )
        session.sql(f"CREATE OR REPLACE TEMPORARY TABLE {TARGET_DB}.{schema.upper()}.{load_table} ({stg_cols})").collect()

    loaded = 0
    for chunk in pd.read_sql(query, src, chunksize=CHUNK_SIZE):
        chunk.columns = [c.upper() for c in chunk.columns]
        # pyarrow can't infer datetime.time inside object columns reliably; send as string, Snowflake casts to TIME
        for tc in time_cols:
            chunk[tc] = chunk[tc].astype("string")
        session.write_pandas(
            chunk, load_table, database=TARGET_DB, schema=schema.upper(),
            auto_create_table=False, overwrite=False, use_logical_type=True,
        )
        loaded += len(chunk)

    if binary_cols:
        select_list = ", ".join(
            f'TO_BINARY("{c.col.upper()}", \'HEX\')' if c.col.upper() in binary_cols else f'"{c.col.upper()}"'
            for c in cols
        )
        session.sql(f"INSERT INTO {target} SELECT {select_list} FROM {TARGET_DB}.{schema.upper()}.{load_table}").collect()
        session.sql(f"DROP TABLE IF EXISTS {TARGET_DB}.{schema.upper()}.{load_table}").collect()
    return loaded


def main():
    src = pyodbc.connect(SQL_SERVER_CONN)
    session = Session.builder.config("connection_name", SNOWFLAKE_CONNECTION).create()
    session.use_role("ACCOUNTADMIN")
    session.use_warehouse(WAREHOUSE)

    tables = [tuple(r) for r in src.cursor().execute(TABLES_SQL).fetchall()]
    if len(sys.argv) > 1:
        wanted = {a.lower() for a in sys.argv[1:]}
        tables = [t for t in tables if f"{t[0]}.{t[1]}".lower() in wanted]

    session.sql(f"CREATE DATABASE IF NOT EXISTS {TARGET_DB}").collect()
    for schema in sorted({s for s, _ in tables}):
        session.sql(f"CREATE SCHEMA IF NOT EXISTS {TARGET_DB}.{schema.upper()}").collect()

    results, failures = [], []
    for schema, table in tables:
        start = time.time()
        try:
            src_rows = src.cursor().execute(f"SELECT COUNT(*) FROM [{schema}].[{table}]").fetchval()
            migrate_table(session, src, schema, table)
            sf_rows = session.table(f"{TARGET_DB}.{schema.upper()}.{table.upper()}").count()
            status = "OK" if src_rows == sf_rows else "MISMATCH"
            results.append((f"{schema}.{table}", src_rows, sf_rows, status))
            print(f"{status:8} {schema}.{table}: source={src_rows} snowflake={sf_rows} ({time.time() - start:.1f}s)", flush=True)
        except Exception as e:  # keep going, report at the end
            failures.append((f"{schema}.{table}", str(e)))
            print(f"FAILED   {schema}.{table}: {e}", flush=True)

    ok = sum(1 for r in results if r[3] == "OK")
    print(f"\nDone: {ok}/{len(tables)} tables match, {len(failures)} failed")
    for name, err in failures:
        print(f"  {name}: {err[:300]}")
    session.close()
    src.close()


if __name__ == "__main__":
    main()
