"""Export the ADVENTUREWORKS_REPORTING database into this folder (DDL + data + DQ + semantic + search).

Folder layout written next to this script:
  00_Database_Schemas.sql                     CREATE DATABASE / SCHEMA statements
  DBO/DDL/<TABLE>.sql, DBO/DATA/<TABLE>.csv   6 aggregate tables
  DQ/DMF_DDL/<DMF>.sql                        custom data metric functions (DQ schema)
  DQ/Data_Quality_DMF_Checks.sql              all DMF associations + expectations + reconciliation checks
  DQ/DMF_Associations_Live.csv                DMFs currently attached to each table (from Snowflake)
  DQ/DMF_Associations_Live.sql                same, as runnable ALTER TABLE ... ADD DATA METRIC FUNCTION
  DQ/DQ_Expectation_Results.csv               current expectation results (EXPECTATION_VIOLATED per check)
  ONTOLOGY/DDL/<TABLE|VIEW>.sql, ONTOLOGY/DATA/<TABLE|VIEW>.csv
  SEMANTIC/DDL/<SV>.sql                       CREATE SEMANTIC VIEW DDL
  SEMANTIC/YAML/<SV>.yaml                     semantic model YAML (SYSTEM$READ_YAML_FROM_SEMANTIC_VIEW)
  CORTEX_SEARCH/<SERVICE>.sql                 CREATE CORTEX SEARCH SERVICE DDL
  CORTEX_SEARCH/<SERVICE>_describe.json       service properties (columns, model, state, row count)
  CORTEX_SEARCH/<SERVICE>_source_documents.csv the documents the service indexes
  00_ALL_DDL.sql                              every DDL above in dependency order (runnable)
  00_EXPORT_MANIFEST.csv                      object, type, file, row count

Usage (from the project root):
  $env:SNOWFLAKE_CONNECTION_NAME = "<SNOWFLAKE_CONNECTION_NAME>"
  .\\venv\\Scripts\\python.exe ADVENTUREWORKS_REPORTING\\export_adventureworks_reporting.py
"""
import csv
import json
import os
import shutil

from snowflake.snowpark import Session

DB = "ADVENTUREWORKS_REPORTING"
HERE = os.path.dirname(os.path.abspath(__file__))
DQ_SOURCE = os.path.join(HERE, "..", "04_Reporting_Aggregations", "reporting_data_quality_dmfs.sql")

s = Session.builder.config("connection_name", os.getenv("SNOWFLAKE_CONNECTION_NAME", "default")).create()
s.sql("USE ROLE ACCOUNTADMIN").collect()
s.sql("USE WAREHOUSE COMPUTE_WH").collect()

manifest = []   # (object, type, file, rows)
all_ddl = {"schemas": [], "functions": [], "tables": [], "views": [], "semantic": [], "search": []}


def path(*parts):
    p = os.path.join(HERE, *parts)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def write(rel, text):
    with open(path(*rel), "w", encoding="utf-8", newline="\n") as f:
        f.write(text.rstrip() + "\n")
    return "/".join(rel)


def rows(sql):
    return s.sql(sql).collect()


def ddl(kind, name):
    return rows(f"SELECT GET_DDL('{kind}', '{name}', TRUE)")[0][0]   # TRUE = fully qualified names


def to_csv(rel, sql):
    """Write a query result to CSV with a header row; returns the row count."""
    df = s.sql(sql)
    cols = [c.name for c in df.schema.fields]
    data = df.collect()
    with open(path(*rel), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in data:
            w.writerow(["" if v is None else (json.dumps(v) if isinstance(v, (dict, list)) else v) for v in r])
    return len(data)


def header(title):
    return f"-- {title}\n-- Exported from {DB}\n\n"


# ---- 1. Database and schemas --------------------------------------------------------------
schemas = [r["name"] for r in rows(f"SHOW SCHEMAS IN DATABASE {DB}") if r["name"] not in ("INFORMATION_SCHEMA", "PUBLIC")]
stmts = [f"CREATE DATABASE IF NOT EXISTS {DB};"] + [f"CREATE SCHEMA IF NOT EXISTS {DB}.{sc};" for sc in schemas]
all_ddl["schemas"] = stmts
manifest.append((DB, "DATABASE/SCHEMAS", write(["00_Database_Schemas.sql"], header("Database and schemas") + "\n".join(stmts)), ""))
print("schemas:", schemas)

# ---- 2. Tables and views (DBO, ONTOLOGY, any other schema) --------------------------------
objs = rows(f"""SELECT TABLE_SCHEMA, TABLE_NAME, TABLE_TYPE FROM {DB}.INFORMATION_SCHEMA.TABLES
               WHERE TABLE_SCHEMA NOT IN ('INFORMATION_SCHEMA') ORDER BY TABLE_SCHEMA, TABLE_TYPE, TABLE_NAME""")
for o in objs:
    sc, name, typ = o["TABLE_SCHEMA"], o["TABLE_NAME"], o["TABLE_TYPE"]
    fqn = f"{DB}.{sc}.{name}"
    kind = "VIEW" if typ == "VIEW" else "TABLE"
    d = ddl(kind, fqn)
    all_ddl["views" if kind == "VIEW" else "tables"].append(d)
    f = write([sc, "DDL", f"{name}.sql"], header(f"{kind} {fqn}") + d)
    n = to_csv([sc, "DATA", f"{name}.csv"], f"SELECT * FROM {fqn}")
    manifest += [(fqn, f"{kind} DDL", f, ""), (fqn, f"{kind} DATA", f"{sc}/DATA/{name}.csv", n)]
    print(f"  {kind:5s} {fqn}: {n} rows")

# ---- 3. Data metric functions (DQ schema) --------------------------------------------------
for fn in rows(f"SHOW DATA METRIC FUNCTIONS IN DATABASE {DB}"):
    sc, name = fn["schema_name"], fn["name"]
    # arguments look like 'SUM_DIFFERENCE(TABLE(NUMBER), TABLE(NUMBER)) RETURN NUMBER'
    sig = fn["arguments"].split(" RETURN ")[0]
    d = ddl("FUNCTION", f"{DB}.{sc}.{sig}")
    all_ddl["functions"].append(d)
    manifest.append((f"{DB}.{sc}.{name}", "DMF DDL", write(["DQ", "DMF_DDL", f"{name}.sql"], header(f"DMF {sig}") + d), ""))
    print("  DMF  ", sig)

# ---- 4. Data quality checks ------------------------------------------------------------------
if os.path.exists(DQ_SOURCE):
    shutil.copyfile(DQ_SOURCE, path("DQ", "Data_Quality_DMF_Checks.sql"))
    manifest.append((DB, "DQ CHECKS (source script)", "DQ/Data_Quality_DMF_Checks.sql", ""))

tables = [f"{DB}.{o['TABLE_SCHEMA']}.{o['TABLE_NAME']}" for o in objs if o["TABLE_TYPE"] != "VIEW"]
ref_sql = " UNION ALL ".join(
    f"""SELECT * FROM TABLE({DB}.INFORMATION_SCHEMA.DATA_METRIC_FUNCTION_REFERENCES(
          REF_ENTITY_NAME => '{t}', REF_ENTITY_DOMAIN => 'table'))""" for t in tables)
n_refs = to_csv(["DQ", "DMF_Associations_Live.csv"], ref_sql + " ORDER BY REF_ENTITY_SCHEMA_NAME, REF_ENTITY_NAME, METRIC_NAME")
manifest.append((DB, "DMF ASSOCIATIONS (live)", "DQ/DMF_Associations_Live.csv", n_refs))

# Rebuild runnable ALTER statements from the live references (expectations are in Data_Quality_DMF_Checks.sql)
alter, schedules = [], set()
for r in s.sql(ref_sql).collect():
    t = f"{r['REF_ENTITY_DATABASE_NAME']}.{r['REF_ENTITY_SCHEMA_NAME']}.{r['REF_ENTITY_NAME']}"
    schedules.add((t, r["SCHEDULE"]))
    args, cols = json.loads(r["REF_ARGUMENTS"]), []
    for a in args:
        if a["domain"] == "COLUMN":
            cols.append(a["name"])
        elif a["domain"] == "VALUES":
            cols.append(f"{cols[-1]} -> {a['name']}")
        elif a["domain"] == "TABLE":
            cols.append(f"TABLE({a['name']}({', '.join(c['name'] for c in a['columns'])}))")
    alter.append(f"ALTER TABLE {t} ADD DATA METRIC FUNCTION "
                 f"{r['METRIC_DATABASE_NAME']}.{r['METRIC_SCHEMA_NAME']}.{r['METRIC_NAME']} ON ({', '.join(cols)});")
sched = [f"ALTER TABLE {t} SET DATA_METRIC_SCHEDULE = '{sc}';" for t, sc in sorted(schedules)]
write(["DQ", "DMF_Associations_Live.sql"],
      header("DMF associations as currently attached in Snowflake (no expectations - see Data_Quality_DMF_Checks.sql)")
      + "\n".join(sched) + "\n\n" + "\n".join(alter))
manifest.append((DB, "DMF ASSOCIATIONS (live SQL)", "DQ/DMF_Associations_Live.sql", len(alter)))

res_sql = " UNION ALL ".join(
    f"SELECT '{t}' AS TABLE_NAME, * FROM TABLE(SYSTEM$EVALUATE_DATA_QUALITY_EXPECTATIONS(REF_ENTITY_NAME => '{t}'))"
    for t in tables if t.split(".")[1] == "DBO")
n_res = to_csv(["DQ", "DQ_Expectation_Results.csv"], res_sql)
violated = rows(f"SELECT COUNT_IF(EXPECTATION_VIOLATED::STRING = 'TRUE') FROM ({res_sql})")[0][0]
manifest.append((DB, "DQ EXPECTATION RESULTS", "DQ/DQ_Expectation_Results.csv", n_res))
print(f"  DQ: {n_refs} DMF associations, {n_res} expectations evaluated, {violated} violated")

# ---- 5. Semantic views -----------------------------------------------------------------------
for sv in rows(f"SHOW SEMANTIC VIEWS IN DATABASE {DB}"):
    fqn = f"{DB}.{sv['schema_name']}.{sv['name']}"
    d = ddl("SEMANTIC_VIEW", fqn)
    all_ddl["semantic"].append(d)
    f = write(["SEMANTIC", "DDL", f"{sv['name']}.sql"], header(f"SEMANTIC VIEW {fqn}") + d.rstrip().rstrip(";") + ";")
    y = rows(f"SELECT SYSTEM$READ_YAML_FROM_SEMANTIC_VIEW('{fqn}')")[0][0]
    fy = write(["SEMANTIC", "YAML", f"{sv['name']}.yaml"], y)
    manifest += [(fqn, "SEMANTIC VIEW DDL", f, ""), (fqn, "SEMANTIC VIEW YAML", fy, "")]
    print("  SV   ", fqn)

# ---- 6. Cortex Search services ---------------------------------------------------------------
for cs in rows(f"SHOW CORTEX SEARCH SERVICES IN DATABASE {DB}"):
    fqn = f"{DB}.{cs['schema_name']}.{cs['name']}"
    d = ddl("CORTEX_SEARCH_SERVICE", fqn)
    all_ddl["search"].append(d)
    f = write(["CORTEX_SEARCH", f"{cs['name']}.sql"], header(f"CORTEX SEARCH SERVICE {fqn}") + d.rstrip().rstrip(";") + ";")
    desc = {k: (str(v) if v is not None else None) for k, v in rows(f"DESCRIBE CORTEX SEARCH SERVICE {fqn}")[0].as_dict().items()}
    if desc.get("service_query_url"):   # contains the account host name - mask it
        desc["service_query_url"] = "<SNOWFLAKE_ACCOUNT>.snowflakecomputing.com/" + desc["service_query_url"].split("/", 1)[1]
    fj = write(["CORTEX_SEARCH", f"{cs['name']}_describe.json"], json.dumps(desc, indent=2))
    n = to_csv(["CORTEX_SEARCH", f"{cs['name']}_source_documents.csv"], cs["definition"])
    manifest += [(fqn, "CORTEX SEARCH DDL", f, ""), (fqn, "CORTEX SEARCH DESCRIBE", fj, ""),
                 (fqn, "CORTEX SEARCH SOURCE DOCUMENTS", f"CORTEX_SEARCH/{cs['name']}_source_documents.csv", n)]
    print(f"  CSS   {fqn}: {n} documents")

# ---- 7. Combined DDL + manifest --------------------------------------------------------------
parts = ["-- ADVENTUREWORKS_REPORTING - complete DDL in dependency order",
         "-- Order: schemas, DMFs, tables, views, semantic views, Cortex Search services.",
         "-- Load table data from the DATA/*.csv files after running this script, then run DQ/Data_Quality_DMF_Checks.sql.",
         "USE ROLE ACCOUNTADMIN;", ""]
for section in ("schemas", "functions", "tables", "views", "semantic", "search"):
    parts.append(f"\n-- ===== {section.upper()} =====")
    parts += [x.rstrip().rstrip(";") + ";" for x in all_ddl[section]]
manifest.append((DB, "ALL DDL", write(["00_ALL_DDL.sql"], "\n".join(parts)), ""))

with open(path("00_EXPORT_MANIFEST.csv"), "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(["OBJECT", "TYPE", "FILE", "ROWS"])
    w.writerows(manifest)
print(f"Done: {len(manifest)} files listed in 00_EXPORT_MANIFEST.csv")
s.close()
