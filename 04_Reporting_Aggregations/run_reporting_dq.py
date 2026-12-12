"""Rebuild the 6 reporting tables, apply all DQ checks / DMFs and print the results.

Runs, in order:
  1. create_adventureworks_reporting.sql   (CREATE OR REPLACE the 6 tables; this removes old DMFs)
  2. reporting_data_quality_dmfs.sql       (custom DMF + 49 DMF associations, evaluation, reconciliation)

Usage:  venv\\Scripts\\python.exe run_reporting_dq.py
"""
import os

from snowflake.snowpark import Session

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "create_adventureworks_reporting.sql")
SCRIPT = os.path.join(HERE, "reporting_data_quality_dmfs.sql")


def main():
    session = Session.builder.config("connection_name", os.getenv("SNOWFLAKE_CONNECTION_NAME", "default")).create()
    with open(BUILD, encoding="utf-8") as f:
        built = session.connection.execute_string(f.read(), remove_comments=True)
    print(f"Rebuilt reporting tables ({len(built)} statements)")
    with open(SCRIPT, encoding="utf-8") as f:
        sql_text = f.read()
    # execute_string runs every statement in order and understands $$ ... $$ bodies
    cursors = session.connection.execute_string(sql_text, remove_comments=True)
    alters = sum(1 for c in cursors if c.query.strip().upper().startswith("ALTER TABLE") and "ADD DATA METRIC" in c.query.upper())
    print(f"Executed {len(cursors)} statements ({alters} DMF associations)")

    for c in cursors:
        q = c.query.upper()
        if "SYSTEM$EVALUATE_DATA_QUALITY_EXPECTATIONS" in q and q.lstrip().startswith("SELECT"):
            rows = c.fetchall()
            violated = [r for r in rows if str(r[4]).upper() == "TRUE"]
            print(f"\n[Expectations] {len(rows) - len(violated)}/{len(rows)} met")
            for r in violated:
                print(f"  VIOLATED {r[0]}.{r[1]}: {r[2]} = {r[3]}")
        elif q.lstrip().startswith("WITH DW_SALES"):
            rows = c.fetchall()
            print(f"\n[Reconciliation] {sum(r[4] == 'PASS' for r in rows)}/{len(rows)} passed")
            for r in rows:
                print(f"  {r[4]}  {r[0]}: reporting={r[1]} dw={r[2]} diff={r[3]}")
    session.close()


if __name__ == "__main__":
    main()
