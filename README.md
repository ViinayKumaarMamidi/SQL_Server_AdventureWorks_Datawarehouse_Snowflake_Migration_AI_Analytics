# AdventureWorks on Snowflake – End-to-End AI Analytics Platform

An end-to-end, Snowflake project that takes the Microsoft **AdventureWorks2022** Operational Data Store (ODS) Database tables from a
local SQL Server, migrates it to Snowflake with **Snowpark (Python)**, and builds a complete Snowflake **AdventureWorks_DW** with Facts and Dimensions tables and Snowflake **AdventureWorks_Reporting**  with aggregated tables on the top of facts and dimensions which contains governed analytics stack on top with Semantic Views, Business Ontology, Cortex Search Service and Snowflake AI Agent:

1. **Migration** – 71 SQL Server tables → Snowflake database `ADVENTUREWORKS ODS`
2. **Data Warehouse** – Kimball star schema `ADVENTUREWORKS_DW.DBO` (12 dimensions + 7 facts) built *only* from Snowflake data
3. **Data Quality** – 137 Data Metric Functions (DMFs) with expectations on the warehouse, 49 more on the reporting layer
4. **Synthetic 2026 data** – reproducible test data for every DW table, plus DDL / DQ / CSV export
5. **Reporting layer** – 6 pre-aggregated tables in `ADVENTUREWORKS_REPORTING.DBO`
6. **Semantic layer** – 6 Snowflake **Semantic Views**
7. **Business Ontology** – concepts, relationships and bindings + a Cortex Search service
8. **Cortex AI Agent** – natural-language Q&A over the semantic views and the ontology
9. **Testing** – automated + visual tests (23/23 passing)
10. **Dashboard & Report** – executive dashboard and business report in **PDF** and **HTML**

> **Note on masked values.** Machine names, SQL Server instance names, Snowflake account identifiers, user names and
> local paths are replaced by placeholders such as `<SQL_SERVER_INSTANCE>` or `<SNOWFLAKE_CONNECTION_NAME>`.
> Replace them with your own values (see [Configuration](#4-configuration--placeholders)).

---

## Table of Contents

1. [Architecture](#1-architecture)
2. [Repository Structure](#2-repository-structure)
3. [Prerequisites](#3-prerequisites)
4. [Configuration & Placeholders](#4-configuration--placeholders)
5. [Implementation Steps (Step 0 – Step 9)](#5-implementation-steps)
6. [Data Model Diagrams](#6-data-model-diagrams)
7. [Data Quality Strategy](#7-data-quality-strategy)
8. [Testing Summary](#8-testing-summary)
9. [Troubleshooting / Lessons Learned](#9-troubleshooting--lessons-learned)
10. [Security Checklist](#10-security-checklist)
11. [Detailed Documentation Index](#11-detailed-documentation-index)

---

## 1. Architecture

### 1.1 High-level architecture

```mermaid
flowchart LR
    subgraph ONPREM["On-premises / Laptop"]
        SQL[("SQL Server<br/>&lt;SQL_SERVER_INSTANCE&gt;<br/>AdventureWorks2022<br/>71 tables")]
        PY["Python 3.11 + venv<br/>pyodbc + Snowpark"]
    end

    subgraph SF["Snowflake Account &lt;SNOWFLAKE_ACCOUNT&gt;"]
        direction LR
        RAW[("ADVENTUREWORKS<br/>raw replica<br/>6 schemas / 71 tables")]
        DW[("ADVENTUREWORKS_DW.DBO<br/>Star schema<br/>12 dims + 7 facts<br/>137 DMFs")]
        REP[("ADVENTUREWORKS_REPORTING.DBO<br/>6 aggregate tables<br/>49 DMFs")]
        SEM["SEMANTIC schema<br/>6 Semantic Views"]
        ONT["ONTOLOGY schema<br/>Concepts / Relationships /<br/>Representations +<br/>Cortex Search service"]
        AGT["AGENTS schema<br/>Snowflake AdventureWorks<br/>AI Agent (Cortex)"]
    end

    subgraph OUT["Consumers"]
        USER["Business user<br/>(natural language)"]
        DASH["Dashboard & Report<br/>PDF + HTML"]
        TEST["Automated & visual tests"]
    end

    SQL -- "pyodbc read" --> PY
    PY -- "Snowpark write_pandas /<br/>save_as_table" --> RAW
    RAW -- "Snowpark transforms<br/>(build_adventureworks_dw.py)" --> DW
    DW -- "CTAS aggregates" --> REP
    REP --> SEM
    SEM -. "bound by" .- ONT
    SEM -- "Cortex Analyst tools (x6)" --> AGT
    ONT -- "Cortex Search tool" --> AGT
    AGT --> USER
    SEM --> DASH
    ONT --> DASH
    SEM --> TEST
    ONT --> TEST
    AGT --> TEST
```

### 1.2 Layered (medallion-style) view

| Layer | Snowflake object | Purpose | Built by |
|---|---|---|---|
| Source | SQL Server `AdventureWorks2022` | OLTP system of record | – |
| Raw / Bronze | `ADVENTUREWORKS.<schema>.<table>` | 1:1 copy of 71 source tables | `migrate_adventureworks.py` |
| Warehouse / Silver | `ADVENTUREWORKS_DW.DBO` | Conformed star schema + DMFs | `build_adventureworks_dw.py` |
| Reporting / Gold | `ADVENTUREWORKS_REPORTING.DBO` | 6 business aggregates + DMFs | `create_adventureworks_reporting.sql` |
| Semantic | `ADVENTUREWORKS_REPORTING.SEMANTIC` | Metric & dimension definitions | `create_reporting_semantic_views.sql` |
| Knowledge | `ADVENTUREWORKS_REPORTING.ONTOLOGY` | Business meaning, lineage, policies | `create_business_ontology.sql` |
| AI | `ADVENTUREWORKS_REPORTING.AGENTS` | Cortex Agent | `snowflake_adventureworks_ai_agent.agent.yaml` |
| Presentation | `09_Dashboard_and_Report/Dashboard_Report` | PDF + HTML outputs | `build_dashboard_and_report.py` |

### 1.3 How the AI Agent answers a question

```mermaid
sequenceDiagram
    actor U as Business user
    participant A as Cortex Agent<br/>(orchestration LLM)
    participant O as Business_Ontology<br/>(Cortex Search)
    participant C as Cortex Analyst<br/>(1 of 6 semantic views)
    participant W as Warehouse<br/>COMPUTE_WH

    U->>A: "What was the gross margin % for Bikes in 2013?"
    A->>O: (optional) look up definition / policy of "gross margin %"
    O-->>A: "SUM(Gross Profit)/SUM(Sales) x 100, never averaged"
    A->>C: route to SV_PRODUCT_SALES
    C->>W: generated SQL on SEMANTIC_VIEW(...)
    W-->>C: 9.07
    C-->>A: result + SQL
    A-->>U: "Bikes gross margin in 2013 was 9.07%" (+ SQL & source)
```

### 1.4 End-to-end data lineage

```mermaid
flowchart TB
    subgraph S["ADVENTUREWORKS (raw)"]
        S1[Sales.SalesOrderHeader / Detail]
        S2[Production.Product / Category / Subcategory]
        S3[Person.Person / Address / StateProvince]
        S4[Sales.Customer / Store / SalesPerson / Territory]
        S5[Production.TransactionHistory / WorkOrder<br/>Purchasing.PurchaseOrder*]
        S6[Sales.SalesPersonQuotaHistory / CurrencyRate]
    end
    subgraph D["ADVENTUREWORKS_DW.DBO"]
        FIS[FACTINTERNETSALES]
        FRS[FACTRESELLERSALES]
        FSQ[FACTSALESQUOTA]
        FPI[FACTPRODUCTINVENTORY]
        DIMS[12 DIM tables]
    end
    subgraph R["ADVENTUREWORKS_REPORTING.DBO"]
        R1[AGG_SALES_MONTHLY_BY_CHANNEL]
        R2[AGG_SALES_BY_PRODUCT_CATEGORY_YEAR]
        R3[AGG_SALES_BY_TERRITORY_QUARTER]
        R4[AGG_CUSTOMER_SALES_SUMMARY]
        R5[AGG_SALES_QUOTA_ATTAINMENT]
        R6[AGG_INVENTORY_MONTHLY]
    end
    subgraph V["SEMANTIC"]
        V1[SV_SALES_TREND]
        V2[SV_PRODUCT_SALES]
        V3[SV_TERRITORY_SALES]
        V4[SV_CUSTOMER_ANALYTICS]
        V5[SV_SALES_QUOTA]
        V6[SV_INVENTORY]
    end
    S1 --> FIS & FRS
    S2 --> DIMS
    S3 --> DIMS
    S4 --> DIMS
    S5 --> FPI
    S6 --> FSQ
    FIS & FRS --> R1 & R2 & R3
    FIS --> R4
    FRS & FSQ --> R5
    FPI --> R6
    DIMS --> R1 & R2 & R3 & R4 & R5 & R6
    R1 --> V1
    R2 --> V2
    R3 --> V3
    R4 --> V4
    R5 --> V5
    R6 --> V6
```

---

## 2. Repository Structure

```text
Project_1/
├── README.MD                                   <- you are here
├── requirements.txt                            <- Python dependencies
├── cortex_project/                             <- MUST stay at root (agent-deploy looks here)
│   ├── cortex-project.yaml
│   └── snowflake_adventureworks_ai_agent.agent.yaml
├── 00_Connection_Details/                      <- LOCAL ONLY – never commit (see .gitignore)
├── 01_SQLServer_to_Snowflake_Migration/
│   ├── source_discovery_sqlserver.sql          <- inventory of source tables / row counts
│   ├── migrate_adventureworks.py               <- Snowpark migration of 71 tables
│   ├── validation_snowflake.sql                <- row-count validation in Snowflake
│   └── SQL_Server_to_Snowflake_Migration_Data_Load_Skill.MD
├── 02_Data_Warehouse_Star_Schema/
│   ├── build_adventureworks_dw.py              <- 19 DW tables + 137 DMFs (heavily commented)
│   └── Snowflake Adventureworks_to_SnowflakeAdventureWorks_DWH.md
├── 03_Synthetic_2026_Data_Load/
│   ├── load_synthetic_2026.py                  <- synthetic 2026 rows + DQ checks
│   ├── export_2026_datasets.py                 <- exports DDL, DQ SQL and CSVs
│   ├── 2026_Data_Load.MD
│   └── 2026_Tables_Datasets/ (DDL/, CSV_2026/, Data_Quality_DMF_Checks.sql)
├── 04_Reporting_Aggregations/
│   ├── create_adventureworks_reporting.sql     <- 6 aggregate tables
│   ├── reporting_data_quality_dmfs.sql         <- 49 DMFs + 12 reconciliation checks
│   ├── run_reporting_dq.py                     <- rebuild + run all reporting DQ
│   └── ADVENTUREWORKS_REPORTING_Aggregations_Table.MD
├── 05_Semantic_Views/
│   ├── create_reporting_semantic_views.sql     <- 6 semantic views
│   ├── test_reporting_semantic_views.py        <- 20 tests
│   └── ADVENTUREWORKS_REPORTING_Semantic_View_Overview.MD
├── 06_Business_Ontology/
│   ├── create_business_ontology.sql            <- 38 concepts, 46 relationships, 56 bindings, search service
│   ├── test_business_ontology.py               <- 19 tests
│   └── AdventureWorks_Snowflake_Business_Ontology.MD
├── 07_Cortex_AI_Agent/
│   ├── snowflake_adventureworks_ai_agent.agent.yaml
│   ├── Snowflake_AdventureWorks_AI_Agent.MD
│   └── *.PNG                                   <- agent monitoring screenshots
├── 08_Visual_Tests_SV_Ontology_Agent/
│   ├── test_visual_semantic_ontology_agent.py  <- 23 visual tests
│   └── TEST_*.png                              <- 10 result images
└── 09_Dashboard_and_Report/
    ├── build_dashboard_and_report.py
    └── Dashboard_Report/                       <- Dashboard + Report (PDF & HTML)
```

Each numbered folder = one implementation step. Every folder has its own detailed `.MD` guide.

---

## 3. Prerequisites

| Item | Version / note |
|---|---|
| Windows 10/11 (PowerShell) | Commands below are PowerShell; Linux/macOS work with `source venv/bin/activate` |
| SQL Server (Express is fine) | With **AdventureWorks2022** restored ([Microsoft sample DBs](https://learn.microsoft.com/sql/samples/adventureworks-install-configure)) |
| ODBC Driver 17 for SQL Server | Used by `pyodbc` |
| Python | 3.11 |
| Snowflake account | Role with `CREATE DATABASE` (project used `ACCOUNTADMIN`), a warehouse (`COMPUTE_WH`), Cortex enabled in your region |
| Snowflake CLI / Cortex Code CLI | For the agent deploy (`cortex agent-studio agent-deploy`) and `cortex agents run` |

### 3.1 Python environment

```powershell
cd <PROJECT_ROOT>
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install matplotlib networkx reportlab      # needed for steps 8 and 9
```

### 3.2 Snowflake connection profile

The scripts connect with a **named connection** – no passwords in code. Create `~/.snowflake/connections.toml`:

```toml
[<SNOWFLAKE_CONNECTION_NAME>]
account       = "<ORG>-<ACCOUNT>"
user          = "<SNOWFLAKE_USER>"
authenticator = "externalbrowser"   # SSO; or use key-pair auth
role          = "ACCOUNTADMIN"
warehouse     = "COMPUTE_WH"
```

Test it:

```powershell
.\venv\Scripts\python.exe -c "from snowflake.snowpark import Session; s=Session.builder.config('connection_name','<SNOWFLAKE_CONNECTION_NAME>').create(); print(s.sql('select current_version()').collect())"
```

---

## 4. Configuration & Placeholders

| Placeholder | Meaning | Where to change |
|---|---|---|
| `<SQL_SERVER_INSTANCE>` | e.g. `localhost\<INSTANCE_NAME>` or `<HOST_NAME>\<INSTANCE_NAME>` | Environment variable `SQL_SERVER_INSTANCE` (default `localhost`) |
| `<MACHINE_NAME>\<WINDOWS_USER>` | Windows login used by Trusted Connection | Nothing to change (Windows auth) |
| `<SNOWFLAKE_ACCOUNT>` | `<ORG>-<ACCOUNT>` identifier | `connections.toml` only |
| `<SNOWFLAKE_CONNECTION_NAME>` | Name of your connection profile | Environment variable `SNOWFLAKE_CONNECTION_NAME` (default `default`) |
| `<SNOWFLAKE_USER>` | Your Snowflake login | `connections.toml` only |
| `<PROJECT_ROOT>` | Folder where you cloned this repo | – |

No script contains a host, account or user name. All Python scripts read their connection settings from environment
variables. Set them once per PowerShell session (or permanently with `setx`):

```powershell
$env:SNOWFLAKE_CONNECTION_NAME = "<SNOWFLAKE_CONNECTION_NAME>"   # profile name in connections.toml
$env:SQL_SERVER_INSTANCE       = "localhost\<INSTANCE_NAME>"     # only needed for Step 1
```

If `SNOWFLAKE_CONNECTION_NAME` is not set, the scripts use the profile named `default` in `connections.toml`.

---

## 5. Implementation Steps

Run every step from `<PROJECT_ROOT>` unless stated otherwise. Each step ends with a **✔ Verify** block — do not
continue until it passes.

```mermaid
flowchart LR
    S0[0 Setup] --> S1[1 Migrate] --> S2[2 Star schema + DMFs] --> S3[3 Synthetic 2026]
    S3 --> S4[4 Reporting aggregates] --> S5[5 Semantic views] --> S6[6 Ontology]
    S6 --> S7[7 Cortex Agent] --> S8[8 Visual tests] --> S9[9 Dashboard & Report]
```

### Step 0 – Set up the environment
1. Install the prerequisites in [section 3](#3-prerequisites).
2. Restore AdventureWorks2022 into SQL Server (SSMS → *Restore Database* → `.bak` file).
3. Create the venv and the Snowflake connection profile.
4. Replace placeholders ([section 4](#4-configuration--placeholders)).

**✔ Verify:** the Snowflake test command above prints a version; `sqlcmd -S <SQL_SERVER_INSTANCE> -E -Q "SELECT COUNT(*) FROM AdventureWorks2022.sys.tables"` returns **71**.

---

### Step 1 – Migrate SQL Server → Snowflake (`01_SQLServer_to_Snowflake_Migration`)

**What it does**
- Reads the table list from `sys.tables` (6 schemas: `dbo, HumanResources, Person, Production, Purchasing, Sales`).
- Maps every SQL Server type to a Snowflake type (`sf_type()`), e.g. `nvarchar → VARCHAR`, `money → NUMBER(19,4)`,
  `uniqueidentifier → VARCHAR(36)`, `hierarchyid / geography → VARCHAR`, `varbinary → BINARY`.
- Reads each table in chunks with `pyodbc`, writes it with Snowpark into `ADVENTUREWORKS.<SCHEMA>.<TABLE>`.
- **Binary columns** are sent as hex strings to a staging table, then converted with `TO_BINARY(col, 'HEX')`.

**Run**
```powershell
# 1. (optional) inspect the source in SSMS
#    01_SQLServer_to_Snowflake_Migration\source_discovery_sqlserver.sql
# 2. migrate
.\venv\Scripts\python.exe 01_SQLServer_to_Snowflake_Migration\migrate_adventureworks.py
```

**✔ Verify** – run `validation_snowflake.sql` in Snowflake: 71 tables exist and the row counts match the SQL Server counts
from `source_discovery_sqlserver.sql`.

📘 Details: `SQL_Server_to_Snowflake_Migration_Data_Load_Skill.MD`

---

### Step 2 – Build the star schema + data quality (`02_Data_Warehouse_Star_Schema`)

**What it does** – builds `ADVENTUREWORKS_DW.DBO` **only from Snowflake data** (no SQL Server connection), reproducing the
AdventureWorksDW2022 design:

| Dimensions (12) | Facts (7) |
|---|---|
| DIMDATE, DIMCURRENCY, DIMSALESTERRITORY, DIMGEOGRAPHY, DIMCUSTOMER, DIMRESELLER, DIMEMPLOYEE, DIMPRODUCTCATEGORY, DIMPRODUCTSUBCATEGORY, DIMPRODUCT, DIMPROMOTION, DIMSALESREASON | FACTINTERNETSALES, FACTRESELLERSALES, FACTINTERNETSALESREASON, FACTCURRENCYRATE, FACTSALESQUOTA, FACTPRODUCTINVENTORY, FACTADDITIONALINTERNATIONALPRODUCTDESCRIPTION |

- Tables without source data in the OLTP database (e.g. call-center, survey, finance, account) are **intentionally excluded**.
- Tables are built in **dependency order** (`BUILD_STEPS`: dimensions first, then facts) using Snowpark DataFrames and
  `save_as_table(mode="overwrite")`.
- Attaches **137 DMFs** (`NULL_COUNT`, `DUPLICATE_COUNT`, `REFERENTIAL_INTEGRITY_COUNT`, `ACCEPTED_VALUES`,
  `NEGATIVE_COUNT`, `ROW_COUNT`, and the custom `DQ.SUM_DIFFERENCE`) with **expectations**, scheduled
  `TRIGGER_ON_CHANGES`.

**Run**
```powershell
.\venv\Scripts\python.exe 02_Data_Warehouse_Star_Schema\build_adventureworks_dw.py
```

**✔ Verify** – the script prints a DQ summary with **0 violated expectations**. Manually:
```sql
SELECT * FROM TABLE(SYSTEM$EVALUATE_DATA_QUALITY_EXPECTATIONS(
    REF_ENTITY_NAME => 'ADVENTUREWORKS_DW.DBO.FACTINTERNETSALES'))
WHERE EXPECTATION_VIOLATED = 'TRUE';   -- must return 0 rows (note: value is a STRING)
```

📘 Details: `Snowflake Adventureworks_to_SnowflakeAdventureWorks_DWH.md`

---

### Step 3 – Synthetic 2026 data (`03_Synthetic_2026_Data_Load`) *(optional but recommended)*

**What it does**
- Generates a full synthetic **calendar year 2026** inside Snowflake (GENERATOR + seeded random) for **all 19 DW tables**.
- Synthetic members are identified by **reserved keys, not names** (e.g. codes `SYN26…`, keys ≥ 9000, `SXA`/`SXB`) so real
  rows are never touched.
- Re-runs the data quality checks for 2026 rows (via temporary views, because ad-hoc DMF calls do not accept `WHERE`).
- `export_2026_datasets.py` writes DDL, the DQ/DMF SQL and one CSV per table into `2026_Tables_Datasets/`.

**Run**
```powershell
.\venv\Scripts\python.exe 03_Synthetic_2026_Data_Load\load_synthetic_2026.py
.\venv\Scripts\python.exe 03_Synthetic_2026_Data_Load\export_2026_datasets.py
```

> ⚠ Re-running Step 2 overwrites the DW and **removes** the 2026 rows — re-run Step 3 afterwards.

**✔ Verify** – all 2026 DQ checks pass; filter queries in `2026_Data_Load.MD` §6 return rows for 2026 only.

📘 Details: `2026_Data_Load.MD`

---

### Step 4 – Reporting aggregates (`04_Reporting_Aggregations`)

**What it does** – creates database `ADVENTUREWORKS_REPORTING` (schemas `DBO`, `DQ`) with 6 aggregate tables:

| Table | Grain | Feeds |
|---|---|---|
| AGG_SALES_MONTHLY_BY_CHANNEL | year × month × channel | SV_SALES_TREND |
| AGG_SALES_BY_PRODUCT_CATEGORY_YEAR | year × channel × category × subcategory | SV_PRODUCT_SALES |
| AGG_SALES_BY_TERRITORY_QUARTER | year × quarter × channel × territory | SV_TERRITORY_SALES |
| AGG_CUSTOMER_SALES_SUMMARY | one row per internet customer | SV_CUSTOMER_ANALYTICS |
| AGG_SALES_QUOTA_ATTAINMENT | sales person × year × quarter | SV_SALES_QUOTA |
| AGG_INVENTORY_MONTHLY | product × year × month | SV_INVENTORY |

Then applies **49 DMFs** and **12 reconciliation checks** (aggregate totals = DW fact totals).

**Run**
```powershell
.\venv\Scripts\python.exe 04_Reporting_Aggregations\run_reporting_dq.py   # rebuilds tables + runs all DQ
```

**✔ Verify** – the script reports all DMF expectations and all 12 reconciliations as PASS.

📘 Details: `ADVENTUREWORKS_REPORTING_Aggregations_Table.MD`

---

### Step 5 – Semantic views (`05_Semantic_Views`)

**What it does** – creates 6 semantic views in `ADVENTUREWORKS_REPORTING.SEMANTIC` that define dimensions, facts and
metrics (e.g. `total_sales`, `gross_margin_pct = SUM(gross profit)/SUM(sales)*100`, `quota_attainment_pct`,
`closing_stock_value`), with synonyms and comments for Cortex Analyst.

**Run**
```powershell
cd 05_Semantic_Views
..\venv\Scripts\python.exe -c "from snowflake.snowpark import Session; s=Session.builder.config('connection_name','<SNOWFLAKE_CONNECTION_NAME>').create(); s.sql('USE ROLE ACCOUNTADMIN').collect(); s.connection.execute_string(open('create_reporting_semantic_views.sql',encoding='utf-8').read(), remove_comments=True)"
..\venv\Scripts\python.exe test_reporting_semantic_views.py
cd ..
```

Example query:
```sql
SELECT * FROM SEMANTIC_VIEW(ADVENTUREWORKS_REPORTING.SEMANTIC.SV_PRODUCT_SALES
    DIMENSIONS product_sales.product_category
    METRICS product_sales.total_sales, product_sales.gross_margin_pct
    WHERE product_sales.calendar_year = 2013);
```

**✔ Verify** – test script prints **20/20 passed** (each semantic-view result equals direct SQL on the base table).

📘 Details: `ADVENTUREWORKS_REPORTING_Semantic_View_Overview.MD`

---

### Step 6 – Business Ontology (`06_Business_Ontology`)

**What it does** – builds `AdventureWorks_Snowflake_Business_Ontology` in schema `ONTOLOGY`:

```mermaid
erDiagram
    ONTOLOGY_CONCEPTS ||--o{ ONTOLOGY_RELATIONSHIPS : "source / target"
    ONTOLOGY_CONCEPTS ||--o{ ONTOLOGY_REPRESENTATIONS : "bound to"
    ONTOLOGY_CONCEPTS {
        string CONCEPT_ID PK
        string CONCEPT_NAME
        string KIND "ENTITY | DIMENSION | METRIC | POLICY | TERM"
        string DOMAIN
        string DEFINITION
        string FORMULA
        string SYNONYMS
    }
    ONTOLOGY_RELATIONSHIPS {
        string SOURCE_CONCEPT_ID FK
        string RELATIONSHIP_TYPE "derives | belongs_to | ..."
        string TARGET_CONCEPT_ID FK
    }
    ONTOLOGY_REPRESENTATIONS {
        string CONCEPT_ID FK
        string SEMANTIC_VIEW
        string SV_OBJECT "metric / dimension name"
    }
```

- **38 concepts** (7 entities, 8 dimensions, 16 metrics, 4 policies, 3 terms), **46 relationships**, **56 representations**
  (bindings to semantic-view objects).
- A **Cortex Search service** `ONTOLOGY.ADVENTUREWORKS_SNOWFLAKE_BUSINESS_ONTOLOGY` over the concepts, used by the agent
  for definitions and policies (e.g. *“2026 data is synthetic”*, *“never sum stock balances across months”*).

> Native Snowflake business-ontology objects were not available on the account used, so the ontology is implemented
> as governed tables + Cortex Search. The design maps 1:1 to concepts / relationships / representations.

**Run**
```powershell
cd 06_Business_Ontology
..\venv\Scripts\python.exe -c "from snowflake.snowpark import Session; s=Session.builder.config('connection_name','<SNOWFLAKE_CONNECTION_NAME>').create(); s.sql('USE ROLE ACCOUNTADMIN').collect(); s.connection.execute_string(open('create_business_ontology.sql',encoding='utf-8').read(), remove_comments=True)"
..\venv\Scripts\python.exe test_business_ontology.py
cd ..
```

**✔ Verify** – **19/19 passed**; every metric concept has at least one relationship and binding.

📘 Details: `AdventureWorks_Snowflake_Business_Ontology.MD`

---

### Step 7 – Cortex AI Agent (`07_Cortex_AI_Agent` + `cortex_project/`)

**What it does** – deploys `ADVENTUREWORKS_REPORTING.AGENTS.SNOWFLAKE_ADVENTUREWORKS_AI_AGENT`
(display name **“Snowflake AdventureWorks AI Agent”**) with 7 tools:

| Tool | Type | Backed by |
|---|---|---|
| Sales_Trend | Cortex Analyst | SV_SALES_TREND |
| Product_Sales | Cortex Analyst | SV_PRODUCT_SALES |
| Territory_Sales | Cortex Analyst | SV_TERRITORY_SALES |
| Customer_Analytics | Cortex Analyst | SV_CUSTOMER_ANALYTICS |
| Sales_Quota | Cortex Analyst | SV_SALES_QUOTA |
| Inventory | Cortex Analyst | SV_INVENTORY |
| Business_Ontology | Cortex Search | ontology search service |

Instructions tell the agent to: use the ontology for definitions, label 2026 data as synthetic, compute ratios from totals,
and always show the source.

**Run**
```powershell
# the spec must live in cortex_project/ for agent-deploy
Copy-Item 07_Cortex_AI_Agent\snowflake_adventureworks_ai_agent.agent.yaml cortex_project\ -Force
cd cortex_project
cortex agent-studio agent-deploy --file-path snowflake_adventureworks_ai_agent.agent.yaml `
       --fqn ADVENTUREWORKS_REPORTING.AGENTS.SNOWFLAKE_ADVENTUREWORKS_AI_AGENT
cd ..
# ask a question
cortex agents run ADVENTUREWORKS_REPORTING.AGENTS.SNOWFLAKE_ADVENTUREWORKS_AI_AGENT "What were total reseller sales in 2013?"
```

**✔ Verify** – answer is **$32,890,351.74**; the agent also appears in Snowsight → *AI & ML → Agents*.

📘 Details: `Snowflake_AdventureWorks_AI_Agent.MD`

---

### Step 8 – Visual tests (`08_Visual_Tests_SV_Ontology_Agent`)

**What it does** – one script that tests all three AI layers and saves PNG evidence:
- 6 semantic-view metrics compared with direct SQL → `TEST_SV1..SV6_*.png`
- Ontology lineage graph + 10 search-ranking tests → `TEST_ONT1/ONT2_*.png`
- 6 agent questions; numbers extracted from answers and compared with SQL → `TEST_AGENT1_answers_vs_sql.png`
- Scorecard → `TEST_SUMMARY_scorecard.png`

**Run** (takes a few minutes because of the agent calls)
```powershell
.\venv\Scripts\python.exe 08_Visual_Tests_SV_Ontology_Agent\test_visual_semantic_ontology_agent.py
```

**✔ Verify** – `Done: 23 passed, 0 failed`.

---

### Step 9 – Dashboard & Report (`09_Dashboard_and_Report`)

**What it does** – queries the semantic views with `SEMANTIC_VIEW()` and the ontology glossary, then produces:

| Output | Content |
|---|---|
| `AdventureWorks_Executive_Dashboard.pdf/.html` | 6 KPI cards + 8 charts on one page |
| `AdventureWorks_Business_Report.pdf/.html` | 9 sections: executive summary, sales, product, territory, customers, quota, inventory, ontology glossary, data notes |

HTML files are fully self-contained (charts embedded as images, no internet needed); PDFs are print-ready.
All commentary numbers are **computed from the data**, never hard-coded.

**Run**
```powershell
.\venv\Scripts\python.exe 09_Dashboard_and_Report\build_dashboard_and_report.py
```

**✔ Verify** – 4 files appear in `09_Dashboard_and_Report/Dashboard_Report/`; headline KPI *Total Sales 2011-2014* = **$109.85M**.

---

## 6. Data Model Diagrams

### 6.1 Star schema – sales (simplified)

```mermaid
erDiagram
    DIMDATE ||--o{ FACTINTERNETSALES : "ORDERDATEKEY"
    DIMDATE ||--o{ FACTRESELLERSALES : "ORDERDATEKEY"
    DIMCUSTOMER ||--o{ FACTINTERNETSALES : "CUSTOMERKEY"
    DIMRESELLER ||--o{ FACTRESELLERSALES : "RESELLERKEY"
    DIMEMPLOYEE ||--o{ FACTRESELLERSALES : "EMPLOYEEKEY"
    DIMPRODUCT ||--o{ FACTINTERNETSALES : "PRODUCTKEY"
    DIMPRODUCT ||--o{ FACTRESELLERSALES : "PRODUCTKEY"
    DIMPROMOTION ||--o{ FACTINTERNETSALES : "PROMOTIONKEY"
    DIMCURRENCY ||--o{ FACTINTERNETSALES : "CURRENCYKEY"
    DIMSALESTERRITORY ||--o{ FACTINTERNETSALES : "SALESTERRITORYKEY"
    DIMSALESTERRITORY ||--o{ FACTRESELLERSALES : "SALESTERRITORYKEY"
    DIMPRODUCTSUBCATEGORY ||--o{ DIMPRODUCT : "PRODUCTSUBCATEGORYKEY"
    DIMPRODUCTCATEGORY ||--o{ DIMPRODUCTSUBCATEGORY : "PRODUCTCATEGORYKEY"
    DIMGEOGRAPHY ||--o{ DIMCUSTOMER : "GEOGRAPHYKEY"
    DIMGEOGRAPHY ||--o{ DIMRESELLER : "GEOGRAPHYKEY"
    FACTINTERNETSALES ||--o{ FACTINTERNETSALESREASON : "SALESORDERNUMBER+LINE"
    DIMSALESREASON ||--o{ FACTINTERNETSALESREASON : "SALESREASONKEY"
```

### 6.2 Star schema – quota, inventory, currency

```mermaid
erDiagram
    DIMEMPLOYEE ||--o{ FACTSALESQUOTA : "EMPLOYEEKEY"
    DIMDATE ||--o{ FACTSALESQUOTA : "DATEKEY"
    DIMPRODUCT ||--o{ FACTPRODUCTINVENTORY : "PRODUCTKEY"
    DIMDATE ||--o{ FACTPRODUCTINVENTORY : "DATEKEY"
    DIMCURRENCY ||--o{ FACTCURRENCYRATE : "CURRENCYKEY"
    DIMDATE ||--o{ FACTCURRENCYRATE : "DATEKEY"
    DIMPRODUCT ||--o{ FACTADDITIONALINTERNATIONALPRODUCTDESCRIPTION : "PRODUCTKEY"
```

### 6.3 Ontology metric lineage (`derives` relationships)

```mermaid
flowchart LR
    SA[Sales Amount] --> GP[Gross Profit]
    PC[Product Cost] --> GP
    DA[Discount Amount] --> SA
    GP --> GM[Gross Margin %]
    SA --> GM
    SA --> AOV[Average Order Value]
    OC[Order Count] --> AOV
    SA --> CLV[Customer Lifetime Value]
    CLV --> CS[Customer Segment]
    SA --> QA[Quota Attainment %]
    SQ[Sales Quota] --> QA
    UI[Units In] --> CSB[Closing Stock Balance]
    UO[Units Out] --> CSB
    CSB --> CSV[Closing Stock Value]
```

---

## 7. Data Quality Strategy

```mermaid
flowchart LR
    A[Table built / changed] -->|TRIGGER_ON_CHANGES| B[System & custom DMFs run]
    B --> C[Results in<br/>SNOWFLAKE.LOCAL.DATA_QUALITY_MONITORING_RESULTS]
    B --> D[Expectations evaluated<br/>SYSTEM$EVALUATE_DATA_QUALITY_EXPECTATIONS]
    D -->|violated = 'TRUE'| E[Script fails / report shows FAIL]
    D -->|all 'FALSE'| F[Layer certified]
```

| Check type | DMF / method | Example |
|---|---|---|
| Completeness | `NULL_COUNT` = 0 | business keys, amounts |
| Uniqueness | `DUPLICATE_COUNT` = 0 | surrogate keys |
| Referential integrity | `REFERENTIAL_INTEGRITY_COUNT` = 0 | fact FK → dimension PK |
| Validity | `ACCEPTED_VALUES`, `NEGATIVE_COUNT` | gender ∈ {M,F}, sales ≥ 0 |
| Volume | `ROW_COUNT` > 0 | every table |
| Reconciliation | custom `DQ.SUM_DIFFERENCE` + SQL | aggregate total = fact total |

---

## 8. Testing Summary

| Layer | Script | Result |
|---|---|---|
| Migration | `validation_snowflake.sql` | 71/71 tables, row counts match |
| Data warehouse | `build_adventureworks_dw.py` | 137 DMFs, 0 violations |
| Synthetic 2026 | `load_synthetic_2026.py` | all checks pass |
| Reporting | `run_reporting_dq.py` | 49 DMFs + 12 reconciliations pass |
| Semantic views | `test_reporting_semantic_views.py` | 20/20 |
| Ontology | `test_business_ontology.py` | 19/19 |
| Agent | `Snowflake_AdventureWorks_AI_Agent.MD` tests | 7/7 |
| Visual end-to-end | `test_visual_semantic_ontology_agent.py` | 23/23 |

Reference values (useful for checking your own build):

| Question | Expected |
|---|---|
| Reseller sales 2013 | 32,890,351.74 |
| Bikes gross margin % 2013 | 9.07 |
| Europe sales 2013 | 10,005,149.74 |
| Customers in High segment | 3,977 |
| Top sales-person quota attainment 2013 | 88.85 % |
| Closing stock value Dec 2013 | 19,106,025.17 |

---

## 9. Troubleshooting / Lessons Learned

| Symptom | Cause | Fix |
|---|---|---|
| Binary columns fail to load | pandas/Arrow cannot carry `varbinary` | Send as hex, convert with `TO_BINARY(col,'HEX')` |
| DQ says "passed" but data is wrong | `EXPECTATION_VIOLATED` is the **string** `'TRUE'/'FALSE'` | Compare with `= 'TRUE'`, not as boolean |
| 2-cent difference between fact and source | rounding `LINETOTAL` | Keep full precision; round only for display |
| Real reseller deleted by synthetic clean-up | marker based on *name* (`Synthetic…`) | Use reserved **keys/codes** as markers |
| `Cannot perform SELECT. This session does not have a current database` | Snowpark session without context | `session.use_database()` / `use_schema()` |
| Ad-hoc DMF call with `WHERE` fails | not supported | Wrap the filter in a temporary view |
| Multi-column `DUPLICATE_COUNT` ad hoc fails | single column only ad hoc | Use `COUNT(*) - COUNT(DISTINCT …)` |
| `Insufficient privileges` on reporting DB | default role `PUBLIC` | `USE ROLE ACCOUNTADMIN` (or a dedicated role) |
| `agent-deploy` cannot find file | path resolved relative to `cortex_project/` | Copy YAML into `cortex_project/` first |
| `ALTER AGENT ... SET PROFILE ..., COMMENT ...` fails | not combinable | Run two separate `ALTER AGENT` statements |
| PowerShell breaks inline Python with `{}` | quoting | Put code in a `.py` file |

---

## 10. Security Checklist

- [ ] **Never commit `00_Connection_Details/`** – it may contain host names and passwords.
- [ ] Use a `connections.toml` profile with SSO (`externalbrowser`) or key-pair auth – no passwords in code.
- [ ] Replace the hard-coded connection name in scripts with your own profile name before publishing.
- [ ] Prefer a least-privilege custom role over `ACCOUNTADMIN` for day-to-day runs.
- [ ] Synthetic 2026 data must never be presented as real results (enforced by the ontology policy and agent instructions).

Suggested `.gitignore`:

```gitignore
venv/
__pycache__/
*.pyc
00_Connection_Details/
*.env
connections.toml
.vscode/
```

---

## 11. Detailed Documentation Index

| Step | Document |
|---|---|
| 1 | `01_SQLServer_to_Snowflake_Migration/SQL_Server_to_Snowflake_Migration_Data_Load_Skill.MD` |
| 2 | `02_Data_Warehouse_Star_Schema/Snowflake Adventureworks_to_SnowflakeAdventureWorks_DWH.md` |
| 3 | `03_Synthetic_2026_Data_Load/2026_Data_Load.MD` |
| 4 | `04_Reporting_Aggregations/ADVENTUREWORKS_REPORTING_Aggregations_Table.MD` |
| 5 | `05_Semantic_Views/ADVENTUREWORKS_REPORTING_Semantic_View_Overview.MD` |
| 6 | `06_Business_Ontology/AdventureWorks_Snowflake_Business_Ontology.MD` |
| 7 | `07_Cortex_AI_Agent/Snowflake_AdventureWorks_AI_Agent.MD` |
| 8 | `08_Visual_Tests_SV_Ontology_Agent/TEST_*.png` |
| 9 | `09_Dashboard_and_Report/Dashboard_Report/` |

---

**Tech stack:** Snowflake · Snowpark Python · Data Metric Functions · Semantic Views · Cortex Analyst · Cortex Search ·
Cortex Agents · SQL Server · pyodbc · matplotlib · networkx · reportlab
