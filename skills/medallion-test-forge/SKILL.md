---
name: genie-unit-test-generator
description: >
  Use this skill whenever an engineer wants to generate unit test cases, validation checklists,
  entry/exit gates, or test reports for Databricks Medallion Architecture pipelines (Bronze, Silver,
  Gold, CDC, Business Logic, Data Quality). Triggers include: "generate test cases", "create unit
  tests for my pipeline", "validate my Bronze/Silver/Gold layer", "generate test report", "create
  test checklist", "write DQ checks", "validate my data pipeline", or any request involving testing,
  validating, or quality-checking a Databricks data pipeline. Also trigger when an engineer provides
  a table name and asks for test cases, SQL validation queries, or pass/fail criteria.
---

# Databricks Medallion Unit Test Case Generator

## What This Skill Does

Generates comprehensive, project-specific unit test cases, validation SQL, entry/exit gate
checklists, and test reports for Databricks Medallion Architecture pipelines. Test cases cover
Bronze, Silver, Gold, CDC/Incremental, Business Logic, and Data Quality layers — aligned to
organizational naming and data type standards.

No human intervention is required during execution. All formula inference, schema lookup,
cross-layer validation, and report generation happen automatically. When a test cannot run,
the technical reason is stated explicitly so the engineer can resolve it.

---

## Step 1 — Collect Engineer Inputs

The engineer provides the following at execution start. If any are missing, ask once before
proceeding.

| Input | Required | Source |
|---|---|---|
| Project Name | ✅ | Engineer |
| Environment | ✅ | Engineer (DEV / QA / PROD) |
| Layer(s) to test | ✅ | Engineer (Bronze / Silver / Gold / CDC / Business Logic / DQ) |
| Table name(s) | ✅ | Engineer — one or more fully qualified: `schema.table_name` |
| Source type | ✅ | Engineer (CSV / JSON / Parquet / API / ERP / Delta / XML) |
| Engineer Name | 🤖 | Auto-populated from current Genie session |
| Sprint / Release | 📌 | Placeholder `[SPRINT/RELEASE]` in all outputs |

### Multiple Tables — Supported

The engineer can provide multiple tables in a single prompt. Examples of valid inputs:

```
# Multiple tables, same layer
Tables: catalog.silver.sales_order, catalog.silver.order_line, catalog.silver.customer

# Multiple tables, multiple layers
Tables:
  Bronze: catalog.bronze.erp_sales_order
  Silver: catalog.silver.sales_order, catalog.silver.order_line
  Gold:   catalog.gold.fact_sales_order, catalog.gold.dim_customer

# Shorthand list
catalog.bronze.erp_invoice, catalog.silver.invoice, catalog.gold.fact_invoice
```

If the engineer provides multiple tables without specifying layers, infer the layer
from the schema name (bronze / silver / gold) in the fully qualified table name.

---

## Step 2 — Retrieve Schema and Trace Cross-Layer Lineage

This step has two phases: schema lookup and automatic lineage tracing.
Both must complete before moving to Step 3.

---

### Phase 2A — Retrieve Schema from Unity Catalog

Run the following for every table provided:

```sql
DESCRIBE EXTENDED schema.table_name;
```

Use the output to extract per table:
- Column names and data types
- Primary key columns
- Foreign key relationships
- Table-level metadata and comments
- Partition columns (if any)

---

### Phase 2B — Automatic Cross-Layer Lineage Tracing

Trace lineage using Unity Catalog. For every table provided, automatically discover
all upstream source tables across Bronze, Silver, and Gold layers.

Unity Catalog maintains full lineage — use it to resolve the complete upstream chain:
Gold → Silver → Bronze. Run DESCRIBE EXTENDED on every discovered source table to
populate its schema in the registry.

---

### Phase 2B — Failure Handling

**If transformation code is not accessible:**
1. State the technical reason: "Transformation notebook for `catalog.gold.fact_service_order`
   not accessible — cannot auto-trace Silver source tables."
2. Fall back to Unity Catalog lineage:
   ```sql
   SELECT source_table_full_name
   FROM system.information_schema.table_lineage
   WHERE target_table_full_name = 'catalog.gold.fact_service_order';
   ```
3. If both fail, ask the engineer once: "Unable to auto-trace source tables for
   `[table]`. Please provide the upstream Silver/Bronze table names."

**If a discovered source table is not in Unity Catalog:**
- State: "Source table `catalog.silver.service_order` found in Gold ETL code but not
  in Unity Catalog for environment [ENV] — Silver layer may not be loaded yet."
- Continue all other tests. Mark cross-layer tests for this table as Blocked with
  this technical reason.

---

### Schema Registry — All Tables Including Auto-Discovered Sources

| Table | Layer | Discovered Via | Schema Status | Columns Resolved |
|---|---|---|---|---|
| catalog.gold.fact_service_order | Gold | Engineer input | ✅ Found | 28 columns |
| catalog.silver.service_order | Silver | Gold ETL code (JOIN) | ✅ Found | 18 columns |
| catalog.silver.order_status | Silver | Gold ETL code (JOIN) | ✅ Found | 3 columns |
| catalog.bronze.erp_service_order | Bronze | Silver ETL code (FROM) | ✅ Found | 22 columns |
| schema.erp_demand | Bronze | Silver ETL code (JOIN) | ❌ Not in Unity Catalog — Bronze not yet loaded | — |

Cross-layer tests for `schema.erp_demand` will be marked Blocked:
"Bronze table `catalog.bronze.erp_demand` not found in Unity Catalog — Bronze layer
not loaded in environment [ENV]."
---

## Step 3 — Load the Relevant Reference Files

Use the matrix below to determine which files to load. Load ALL files that apply.

| Reference File | Bronze | Silver | Gold | CDC | Always |
|---|:---:|:---:|:---:|:---:|:---:|
| `references/01-bronze-tests.md` | ✅ | | | | |
| `references/02-silver-tests.md` | | ✅ | | | |
| `references/03-gold-tests.md` | | | ✅ | | |
| `references/04-cdc-incremental-tests.md` | | | | ✅ | |
| `references/05-business-logic-tests.md` | | ✅ | ✅ | | |
| `references/06-data-quality-tests.md` | ✅ | ✅ | ✅ | ✅ | |
| `references/07-naming-datatype-tests.md` | | | | | ✅ |
| `references/08-excel-report.py` | | | | | ✅ |
| `references/09-pdf-report.py` | | | | | ✅ |

**Rules:**
- Always = load regardless of which layer is in scope
- CDC = load only when pipeline uses incremental or CDC load strategy
- `05-business-logic-tests.md` loads for Silver and Gold — formula and computed column validation applies to both
- `06-data-quality-tests.md` loads for every layer — PK, FK, NULL, COALESCE, date, currency checks are universal
- `07-naming-datatype-tests.md` always loads — naming and data type standards apply to every layer
- `08-excel-report.py` and `09-pdf-report.py` always load — both reports are always generated

---

## Step 4 — Generate and Execute Test Cases

### Single Table
For each test case in the loaded reference file(s):

1. Replace all placeholder values with actual table/column names from Unity Catalog
2. Generate fully qualified SQL using `schema.table_name` format
3. Apply project-specific context (project name, environment, source type)
4. For Business Logic tests: infer formula from transformation code first, then Unity
   Catalog column comments, then column name patterns — fully automatic, no human step
5. **Execute the Validation SQL immediately against Unity Catalog**
6. Capture the result and set status automatically — see Step 4.5 below

### Multiple Tables — Sequential Testing (One Table at a Time)

When multiple tables are provided, test them **one table at a time, sequentially**.
Never test tables in parallel or interleave test cases across tables.

**Execution order within each layer:**

1. **Sort by layer** — Bronze first, then Silver, then Gold. Never interleave layers.
2. **Within a layer, one table at a time** — complete all individual test cases for
   table 1 before starting table 2.
3. **Announce each table before starting:**
   > "Starting test cases for table 1 of 3: `catalog.silver.sales_order`"
4. **Cross-layer tests run BEFORE exit gate — mandatory** —
   cross-layer validations (row count reconciliation, FK to Silver/Bronze, aggregation
   from source layers) run after all individual table tests for that layer are complete
   but always BEFORE the exit gate checklist is presented.
5. **Exit gate last** — only presented after all individual AND cross-layer tests
   for that layer are complete.

**Test ID format:**

| Format | Example |
|---|---|
| Single table | `SLV-001` |
| Multiple tables | `SLV-sales_order-001`, `SLV-order_line-001` |

### Excel Report Sheet Routing

**Layer sheets** (Bronze, Silver, Gold, CDC, Business Logic, CDC) get ALL test cases
for that layer — complete picture in one place.

**Cross-cutting sheets** get purposeful duplicates by category across all layers tested:
- **Business Logic sheet** — all formula, computed column, aggregation, CASE tests from every layer
- **Data Quality sheet** — all PK, FK, null, COALESCE, string, date, currency, percentage tests from every layer
- **Naming & Data Types sheet** — all naming convention and data type anti-pattern tests from every layer

**Only create sheets for layers actually tested.** Do not create blank sheets for
untested layers. These four sheets are always present regardless:
- Summary Dashboard
- Business Logic
- Data Quality
- Naming & Data Types

### Multiple Tables — Excel Layout Within Each Sheet

Each table gets its own clearly separated section within the layer sheet:

```
+----------------------------------------------------------+
| LAYER SHEET: Gold Tests                                  |
+----------------------------------------------------------+
| TABLE: catalog.gold.fact_service_order    [rows 1-N]    |
|   GLD-fact_service_order-001 | Grain check    | ...     |
|   GLD-fact_service_order-002 | FK integrity   | ...     |
|   ... all test cases for fact_service_order ...         |
+----------------------------------------------------------+
|                    [empty row gap]                       |
+----------------------------------------------------------+
| TABLE: catalog.gold.fact_demand_summary   [rows N+2..]  |
|   GLD-fact_demand_summary-001 | Grain check   | ...     |
|   ... all test cases for fact_demand_summary ...        |
+----------------------------------------------------------+
```

Rules:
- Each table section starts with a bold header row: fully qualified table name,
  test count, date tested
- One empty row separates each table section
- Pass/Fail counts in Summary Dashboard broken down per table, not merged
- PDF shows results per table within each layer row

---

## Step 4.5 — Execute SQL and Capture Results

**This step runs automatically. No human input required. Every query must be executed.**

---

### Part A — Execute Test Case SQL

For every test case, execute its Validation SQL against Unity Catalog immediately.

**Pass** — query returns 0 rows:
```
status = 'Pass'
aggregate_result = 'All N rows passed'
sample_failing_rows = ''
issue_actual_result = ''
```

**Fail** — query returns 1 or more violation rows:
```
status = 'Fail'
aggregate_result = 'X of N rows failed'
sample_failing_rows = top 5 rows pipe-separated
issue_actual_result = brief description of what failed
suggested_corrective_action = from reference file guidance for this test type
```

**Blocked** — SQL cannot execute due to technical dependency:
```
status = 'Blocked'
technical_blocker = specific technical reason only
```

**Not Run** — only if SQL cannot be generated at all. Must be extremely rare.

---

### Part B — Collect Table Profile Data

**This is mandatory for every table. Execute ALL queries below before generating reports.**

#### B1 — Basic Stats

```sql
-- Execute for each table
SELECT
  COUNT(*)                          AS row_count,
  COUNT(DISTINCT *)                 AS distinct_rows
FROM schema.table_name;

-- Also from Unity Catalog metadata
DESCRIBE DETAIL schema.table_name;
-- captures: size, last_updated, num_files
```

#### B2 — Column Stats

For every column returned by `DESCRIBE EXTENDED schema.table_name`, execute:

```sql
-- For ALL column types: row count and null count
SELECT
  COUNT(*)                                  AS total_rows,
  COUNT(*) - COUNT(column_name)             AS null_count,
  COUNT(DISTINCT column_name)               AS distinct_count
FROM schema.table_name;

-- For NUMERIC columns only (DECIMAL, INT, BIGINT, DOUBLE, FLOAT):
SELECT
  MIN(column_name)                          AS min_val,
  MAX(column_name)                          AS max_val,
  ROUND(AVG(CAST(column_name AS DOUBLE)),2) AS avg_val
FROM schema.table_name;

-- For DATE / TIMESTAMP columns:
SELECT
  MIN(column_name)  AS min_val,
  MAX(column_name)  AS max_val,
  'N/A'             AS avg_val
FROM schema.table_name;

-- For STRING columns:
SELECT 'N/A' AS min_val, 'N/A' AS max_val, 'N/A' AS avg_val;
```

Populate COLUMN_STATS dict using the short table name as key:
```python
COLUMN_STATS = {
    'fact_service_order': [
        ('order_id',       'STRING',       '200 / 0',  'N/A',       'N/A',        'N/A',    '200'),
        ('open_date',      'DATE',         '200 / 0',  '2024-01-03','2026-05-15', 'N/A',    '195'),
        ('est_labor_cost', 'DECIMAL(18,2)','200 / 0',  '0.00',      '4850.00',    '312.75', '180'),
        # ... one tuple per column ...
    ],
}
```

#### B3 — Sample Records (MANDATORY — must be 10 rows)

Execute for EACH table and collect ALL rows returned:

```sql
SELECT * FROM schema.table_name ORDER BY RAND() LIMIT 10;
```

**Critical rules:**
- Execute this query and collect the actual result rows
- Populate SAMPLE_RECORDS using the short table name as key (last segment after final `.`)
- Each row must be a dict with column names as keys
- Must have exactly 10 rows (or all rows if table has fewer than 10)
- NEVER leave as empty list `[]` if the table exists and has data
- NEVER use placeholder text — actual row data only

```python
SAMPLE_RECORDS = {
    'fact_service_order': [         # key = short name = tbl['name'].split('.')[-1]
        {'order_id': 'SO-001', 'open_date': '2024-01-03', 'sr_type': 'PM', ...},
        {'order_id': 'SO-002', 'open_date': '2024-01-05', 'sr_type': 'CM', ...},
        # ... 8 more rows — must total 10 ...
    ],
    'fact_demand_summary': [        # key = short name
        {'order_id': 'SO-001', 'labor_cost_total': '625.50', ...},
        # ... 9 more rows ...
    ],
}
```

---

### Part C — Build TEST_DATA Tuples

After executing all test cases and collecting all table profile data, build the
TEST_DATA list for the Excel script. Every tuple must have index 11 = table name.

**Key rule for summary dashboard stats to be correct:**
- Index 11 must exactly match `tbl['name']` in the TABLES list
- e.g. if TABLES has `{'name': 'gold.fact_service_order', ...}` then index 11 = `'gold.fact_service_order'`
- This is how the Results by Table section in the Summary Dashboard gets its counts

```python
TEST_DATA = [
    # (test_id, category, priority, test_case, what_was_tested,
    #  status, technical_blocker, issue, suggested_action, actual_action, comments, table_name)
    ('GLD-FSO-001', 'Naming & Data Types', 'High', 'Fact table naming',
     'Verify fact_ prefix on gold.fact_service_order',
     'Pass', '', '', '', '', '', 'gold.fact_service_order'),  # index 11 = table name
    ('GLD-FSO-013', 'Data Quality', 'High', 'Date logic validation',
     'resolve_date >= open_date',
     'Fail', '', '40 orders have resolve_date < open_date',
     'Investigate in Silver source', '', '', 'gold.fact_service_order'),
    # ...
]
```

---

## Step 5 — Entry and Exit Gates

At the start of each layer's test section, present the Entry Gate checklist.
Cross-layer tests run after individual tests, then the Exit Gate checklist is presented.
No layer proceeds to the next until its Exit Gate is completed.

---

## Step 6 — Generate Reports

---

### STRICT OUTPUT RULES — NO EXCEPTIONS

These rules are absolute. Any deviation is a failure.

1. **ALWAYS generate BOTH files** — Excel AND PDF. Never one without the other.
   Never substitute either with a text summary, inline table, markdown, or description.

2. **NEVER generate reports in any format other than .xlsx and .pdf.**
   CSV, JSON, markdown tables, printed output — none of these are acceptable substitutes.

3. **NEVER write your own report generation code.** Extract the Python script verbatim
   from the ` ```python ``` ` block in the reference file and execute it exactly as written.

4. **NEVER skip report generation** because tests are incomplete, all passing, or all blocked.
   Reports are generated regardless of test outcome.

5. **NEVER present a text summary instead of files.** The engineer expects two
   downloadable files — not a description of what the files would contain.

6. **If a library is missing** — install it using the install block at the top of the
   script, then continue. Never skip report generation due to a missing library.

7. **If file generation fails** — state the specific technical error, fix it, and retry.
   Never fall back to a text summary.

---

### Output Format — Fixed and Non-Negotiable

Both reports must match the approved format exactly on every run:

**Excel (`references/08-excel-report.py`)**
- Always-present sheets: Summary Dashboard, Business Logic, Data Quality,
  Naming & Data Types, Table Profiles, Sign-off & Completion
- Layer sheets: one per tested layer (Bronze Tests / Silver Tests / Gold Tests / CDC)
- Summary Dashboard: Calfus logo top-left, project name centered, color-coded stats bar,
  results by table (dynamic — computed from TEST_DATA), failures section, blocked section
- Layer sheets: dark navy table banners, color-coded rows (green=Pass, red=Fail,
  amber=Blocked, grey=Not Run), priority badges, status badges, freeze panes at A3
- Table Profiles: basic stats, column stats, 10 sample rows per table (actual data — not placeholder)
- Sign-off: verdict banner, completion metrics, outstanding items, completion record

**PDF (`references/09-pdf-report.py`)**
- Page 1: Cover — Calfus logo, title, run identity table (NO verdict badge on cover)
- Page 2: Executive Summary — 7 bullet points
- Page 3: Test Results Summary — metrics bar + results by table + by priority
- Pages 4..N: Test case list — one page per table, schema.table format (no catalog prefix)
- Page N+1: Failures and Blocked — card format, full text, no truncation
- Page N+2: Technical Completion Summary
- Page N+3: Promotion Decision + Completion Record (same page)

---

### Step 6.1 — Read and execute the script files directly

- Read `references/08-excel-report.py` — complete Excel generation script
- Read `references/09-pdf-report.py` — complete PDF generation script
- These are standalone Python files — no extraction, no parsing, no string replacement needed

**SCRIPT LENGTH WARNING — CRITICAL:**
Both scripts are intentionally long (25,000–30,000 characters). This is by design.
The length encodes all formatting, colors, layout, and logic that makes the reports correct.

**NEVER do any of the following:**
- Simplify the script
- Shorten the script
- Rewrite the script in fewer lines
- Remove sections that look "repetitive"
- Replace template code with your own implementation
- Summarise what the script does instead of running it

**The correct approach — always:**
1. Read the full script file as-is
2. Fill the DATA SECTION variables with actual values
3. Execute the complete script using the python execution tool
4. The script handles all formatting — Genie's only job is to supply the data

If the script looks too long to run — run it anyway. Length is not a reason to simplify.

### Step 6.2 — Overwrite the DATA SECTION with actual Python assignments

Each script has a DATA SECTION at the top clearly marked between the install block
and the TEMPLATE SECTION comment.

**How to fill it — critical rule:**
Overwrite the DATA SECTION variable assignments with actual Python values directly.
Do NOT do string replacement of placeholder text. Do NOT inject strings that look
like Python objects. Assign real Python objects: str, int, list of dicts, list of
tuples. The variables are already declared — just assign the correct values.

```python
# WRONG — string replacement produces a string literal, not a Python object
TABLES = '[{'name': 'gold.fact_service_order', ...}]'   # ❌ this is a string

# CORRECT — assign actual Python objects
TABLES = [{'name': 'gold.fact_service_order', 'short': 'fact_service_order',
           'row_count': 200, 'col_count': 23, 'size': '~48 KB',
           'last_updated': '2026-05-21'}]                  # ✅ this is a list of dicts
```

**Variables to assign in each script:**

| Variable | Type | Source |
|---|---|---|
| `PROJECT` | str | Engineer input |
| `ENV` | str | Engineer input |
| `ENGINEER` | str | Genie session |
| `EXEC_DATE` | str | Today's date |
| `SPRINT` | str | Engineer input |
| `LAYER` | str | Layer(s) in scope |
| `TABLES` | list of dicts | Unity Catalog metadata |
| `LAYERS_IN_SCOPE` | list of str | Layers actually tested |
| `TEST_DATA` | list of tuples | Step 4.5 execution results — index 11 = table name (Excel) |
| `TEST_RESULTS` | list of dicts | Derived from TEST_DATA — convert each tuple to a dict (PDF only). See conversion note below. |
| `OUTSTANDING_ITEMS` | list of tuples | Derived from TEST_DATA where status='Blocked' |
| `COLUMN_STATS` | dict of lists | DESCRIBE EXTENDED + profiling from Step 4.5 |
| `SAMPLE_RECORDS` | dict of lists | 10 row dicts per table from Step 4.5 |
| `EXEC_BULLETS` | list of str | 7 bullets from actual test results (PDF only) |
| `KEY_VALIDATIONS` | list of str | From passed Critical tests (PDF only) |
| `TABLES_TESTED` | list of str | schema.table names (PDF only) |
| `OUTPUT_PATH` | str | Auto-generate: `Project_ENV_YYYYMMDD_HHMMSS_Executive.pdf` |

**TEST_DATA → TEST_RESULTS conversion (Excel tuple to PDF dict):**
Each tuple in TEST_DATA maps to a dict in TEST_RESULTS as follows:
```python
TEST_RESULTS = [
    {
        'test_id':           t[0],
        'category':          t[1],
        'priority':          t[2],
        'test_case':         t[3],
        'what_was_tested':   t[4],
        'status':            t[5],
        'technical_blocker': t[6],
        'issue':             t[7],
        'corrective_action': t[8],
        'table':             t[11],  # index 11 = table name
    }
    for t in TEST_DATA
]
```
Build TEST_RESULTS from TEST_DATA — do not build both independently.

**No test should have status = 'Not Run' unless SQL genuinely could not be generated.**

### Step 6.3 — Execute both scripts

- Run `08-excel-report.py` first — execute as Python
- Run `09-pdf-report.py` second — execute as Python
- Do NOT output script content as text in chat
- Do NOT skip execution — if data is complex, assign it and run

### Step 6.4 — Verify both outputs before presenting

**Excel verification:**
- File exists and opens without error
- Minimum 7 sheets present
- Summary Dashboard stats match actual test results (not all zeros unless all tests passed)
- Table Profiles has actual sample rows per table — not placeholder text

**PDF verification:**
- File exists and opens without error
- Page count = number of tables tested + 6
- Cover page has NO verdict badge
- Test case pages contain actual test cases

If either file fails verification — fix the error and regenerate.
Never present a broken or incomplete file.

### Step 6.5 — Present both files together

Use present_files to deliver both .xlsx and .pdf in the same response.
Never present one without the other.
Never substitute either with text output.

---

### File Naming Convention

| File | Convention | Example |
|---|---|---|
| Excel | `[ProjectName]_[Environment]_[YYYYMMDD_HHMMSS].xlsx` | `MCSReports_DEV_20260521_143022.xlsx` |
| PDF | `[ProjectName]_[Environment]_[YYYYMMDD_HHMMSS]_Executive.pdf` | `MCSReports_DEV_20260521_143022_Executive.pdf` |

- ProjectName: spaces replaced with underscores
- Environment: always uppercase
- Timestamp (HHMMSS) ensures no overwrites on same-day re-runs

## Standards Reference

### Object Naming Standards

| Layer | Table Rule |
|---|---|
| Bronze | Match source name exactly + source prefix |
| Silver (intermediate) | Same name as Bronze source table — schema differentiates layer |
| Silver (final) | snake_case |
| Gold Dimensions | `dim_businessname` — snake_case, no abbreviations |
| Gold Facts | `fact_businessname` — snake_case, no abbreviations |
| Views | snake_case — no `vw_` or `view_` in name |

- Underscore (`_`) only as separator — no spaces, dashes, dots
- Lowercase in Silver and Gold
- PK: `{table_name}_pk` | FK: `{child_table}_{referenced_table}_fk`

### Data Type Standards

| Type | Standard |
|---|---|
| Currency (USD) | DECIMAL(18,2) — never FLOAT/DOUBLE |
| Multi-currency | DECIMAL(18,4) |
| Unit price / rate | DECIMAL(18,6) |
| Percentage | DECIMAL(5,2) |
| Quantity (fractional) | DECIMAL(18,4) |
| Dates | DATE — never STRING in Silver/Gold |
| Timestamps | TIMESTAMP (UTC) — never STRING |
| Booleans | BOOLEAN — never 'Y'/'N' in Silver/Gold |
| Text | STRING — never CHAR/VARCHAR |
| Nested types in Gold | Must be flattened |

### Pass Criteria
- Row counts: exact match — zero tolerance
- Formula validation: exact match — zero tolerance, any mismatch is a failure
- NULL checks: zero NULLs on non-nullable columns
- Data type checks: DESCRIBE output must match standard exactly

---

## Test Case Status Values

| Status | Meaning |
|---|---|
| Pass | Test executed, all criteria met |
| Fail | Test executed, criteria not met — corrective action auto-suggested |
| Blocked | Cannot execute — specific technical reason stated |
| Not Run | Not yet executed — no technical blocker |
| In Progress | Execution underway |

### Blocked vs Not Run — Critical Distinction

**Blocked** = Genie attempted to run the test and hit a specific technical obstacle.
The obstacle is always named explicitly.

**Not Run** = Test is in scope but execution has not started. No blocker.

**Valid Blocked reasons (technical only):**
- "Silver source table not found via Unity Catalog lineage tracing"
- "Cross-layer source table schema not resolved — aggregation SQL cannot be generated"
- "Dimension table not found in Unity Catalog — FK lookup cannot execute"
- "Bronze layer not yet loaded — 3-way row count cannot be computed"
- "Unity Catalog lineage not registered for this table"

**Invalid Blocked reasons (never use):**
- "Pending sign-off"
- "Requires manual verification"
- "Awaiting business confirmation"
- "Needs stakeholder approval"
- "Pending Product Owner validation"
