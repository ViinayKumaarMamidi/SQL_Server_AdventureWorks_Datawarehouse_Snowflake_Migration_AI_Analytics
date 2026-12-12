"""Tests for AdventureWorks_Snowflake_Business_Ontology (ADVENTUREWORKS_REPORTING.ONTOLOGY).

Checks:
  1. Integrity   - no orphan / self relationships, no orphan representations, valid kinds and relationship types
  2. Bindings    - every representation points at a dimension / metric / fact that exists in its semantic view
  3. Coverage    - every METRIC concept is bound to at least one semantic view element
  4. Search      - the Cortex Search service returns the expected concept for business questions

Usage:  venv\\Scripts\\python.exe test_business_ontology.py
"""
import os
import json

from snowflake.snowpark import Session

O = "ADVENTUREWORKS_REPORTING.ONTOLOGY"
SVS = ["SV_SALES_TREND", "SV_PRODUCT_SALES", "SV_TERRITORY_SALES", "SV_CUSTOMER_ANALYTICS", "SV_SALES_QUOTA", "SV_INVENTORY"]
KINDS = ("TERM", "METRIC", "ENTITY", "DIMENSION", "POLICY")
REL_TYPES = ("has part", "identified by", "classifies", "measures", "derives", "applies to", "scopes", "related to",
             "is a", "has variant", "equivalent to")

# (question, concept that must be in the top 3 search results)
SEARCH_TESTS = [
    ("what does gross margin mean", "Gross Margin %"),
    ("how is quota attainment calculated", "Quota Attainment %"),
    ("is the 2026 data real", "Synthetic 2026 Data Policy"),
    ("can I add stock on hand across months", "Point-in-Time Metric Policy"),
    ("what is customer lifetime value", "Customer Lifetime Value"),
    ("what is a reseller", "Reseller"),
    ("how are customer segments defined", "Customer Segment"),
    ("why is stock balance negative", "Negative Balance Data Finding"),
]


def main():
    s = Session.builder.config("connection_name", os.getenv("SNOWFLAKE_CONNECTION_NAME", "default")).create()
    s.use_role("ACCOUNTADMIN")
    s.use_warehouse("COMPUTE_WH")
    scalar = lambda q: s.sql(q).collect()[0][0]
    passed = failed = 0

    def check(name, ok, detail=""):
        nonlocal passed, failed
        passed += ok
        failed += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  {name}{': ' + str(detail) if detail != '' else ''}")

    print("[1] Integrity")
    check("concepts", True, scalar(f"SELECT COUNT(*) FROM {O}.ONTOLOGY_CONCEPTS"))
    check("no orphan relationships", scalar(
        f"SELECT COUNT(*) FROM {O}.ONTOLOGY_RELATIONSHIPS r WHERE r.SOURCE_CONCEPT_ID NOT IN (SELECT CONCEPT_ID FROM {O}.ONTOLOGY_CONCEPTS) "
        f"OR r.TARGET_CONCEPT_ID NOT IN (SELECT CONCEPT_ID FROM {O}.ONTOLOGY_CONCEPTS)") == 0)
    check("no self relationships", scalar(f"SELECT COUNT(*) FROM {O}.ONTOLOGY_RELATIONSHIPS WHERE SOURCE_CONCEPT_ID = TARGET_CONCEPT_ID") == 0)
    check("no orphan representations", scalar(
        f"SELECT COUNT(*) FROM {O}.ONTOLOGY_REPRESENTATIONS WHERE CONCEPT_ID NOT IN (SELECT CONCEPT_ID FROM {O}.ONTOLOGY_CONCEPTS)") == 0)
    kinds = ", ".join(f"'{k}'" for k in KINDS)
    check("valid concept kinds", scalar(f"SELECT COUNT(*) FROM {O}.ONTOLOGY_CONCEPTS WHERE KIND NOT IN ({kinds})") == 0)
    types = ", ".join(f"'{t}'" for t in REL_TYPES)
    check("standard relationship types only", scalar(
        f"SELECT COUNT(*) FROM {O}.ONTOLOGY_RELATIONSHIPS WHERE RELATIONSHIP_TYPE NOT IN ({types})") == 0)
    check("unique concept names", scalar(
        f"SELECT COUNT(*) - COUNT(DISTINCT CONCEPT_NAME) FROM {O}.ONTOLOGY_CONCEPTS") == 0)

    print("\n[2] Bindings to semantic view elements")
    elements = set()
    for v in SVS:
        elements.add((v, "VIEW", v.lower()))
        for kind, cmd in (("METRIC", "METRICS"), ("DIMENSION", "DIMENSIONS"), ("FACT", "FACTS")):
            for r in s.sql(f"SHOW SEMANTIC {cmd} IN ADVENTUREWORKS_REPORTING.SEMANTIC.{v}").collect():
                d = r.as_dict()
                elements.add((v, kind, f"{d['table_name']}.{d['name']}".lower()))
    reps = s.sql(f"SELECT SEMANTIC_VIEW, ELEMENT_TYPE, ELEMENT_NAME FROM {O}.ONTOLOGY_REPRESENTATIONS").collect()
    invalid = [tuple(r) for r in reps if (r[0], r[1], r[2].lower()) not in elements]
    check(f"all {len(reps)} representations resolve to an existing element", not invalid, invalid or "")
    bound_views = {r[0] for r in reps}
    check("every semantic view is bound", bound_views == set(SVS), sorted(set(SVS) - bound_views) or "6/6")

    print("\n[3] Coverage")
    unbound = scalar(f"SELECT LISTAGG(CONCEPT_NAME, ', ') FROM {O}.ONTOLOGY_CONCEPTS c WHERE KIND = 'METRIC' "
                     f"AND CONCEPT_ID NOT IN (SELECT CONCEPT_ID FROM {O}.ONTOLOGY_REPRESENTATIONS)")
    check("every metric concept has a representation", not unbound, unbound or "")
    unrelated = scalar(f"SELECT LISTAGG(CONCEPT_NAME, ', ') FROM {O}.ONTOLOGY_CONCEPTS WHERE CONCEPT_ID NOT IN "
                       f"(SELECT SOURCE_CONCEPT_ID FROM {O}.ONTOLOGY_RELATIONSHIPS UNION SELECT TARGET_CONCEPT_ID FROM {O}.ONTOLOGY_RELATIONSHIPS)")
    check("every concept has at least one relationship", not unrelated, unrelated or "")

    print("\n[4] Cortex Search (ADVENTUREWORKS_SNOWFLAKE_BUSINESS_ONTOLOGY)")
    for question, expected in SEARCH_TESTS:
        payload = json.dumps({"query": question, "columns": ["CONCEPT_NAME", "KIND"], "limit": 3})
        res = json.loads(scalar(f"SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('{O}.ADVENTUREWORKS_SNOWFLAKE_BUSINESS_ONTOLOGY', $${payload}$$)"))
        top = [r["CONCEPT_NAME"] for r in res["results"]]
        check(f"'{question}' -> {expected}", expected in top, top)

    print(f"\nDone: {passed} passed, {failed} failed")
    s.close()
    raise SystemExit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
