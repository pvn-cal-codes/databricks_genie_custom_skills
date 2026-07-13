# CodeSense — Databricks Medallion Architecture Code Review Skill

## What This Skill Does

CodeSense reviews SQL and PySpark code written for Databricks Medallion Architecture pipelines.
It applies layer-aware static checks — Bronze, Silver, Gold, Dimension, Fact, Mart, CDC,
Notebook, and Deployment — produces structured findings with severity scores, and generates
actionable review output suitable for pull requests, formal audits, or PDF reports.

This skill is **static analysis only** — it reviews source code before or independent of
execution. Execution-time validation (unit test generation, reconciliation test scripts) is
handled by the Medallion-Test-Forge skill.

---

## Step 1 — Intake

Before reviewing, collect the following. Ask only what isn't already visible in the code.

| Item | Why needed |
|---|---|
| Layer(s) in scope | Routes to the correct reference file(s) |
| Language | SQL / PySpark / mixed |
| Table name(s) and type | Fact, Dimension, Bronze, Silver, Gold, View, CDC target |
| Is this code going to production? | Determines severity escalation threshold |
| Business key(s) for MERGE/dedup targets | Needed for CDC-001, FCT-006, DIM-003 findings |
| SCD type (if reviewing a dimension) | Routes to DIM-004/DIM-005 scenarios |

If the user provides code without context, infer the layer from table naming conventions
(`bronze.`, `silver.`, `gold.`, `mart.`, `dim_`, `fact_`, `cdc_`) and proceed. Ask one
clarifying question only if the layer is genuinely ambiguous.

**Batch mode:** if the user provides a list of notebook names or paths instead of a single
block of code, skip to the **Batch Review Mode** section below before proceeding to Step 2.

---

## Batch Review Mode

Triggered when the developer provides a list of notebooks rather than a single code block.

### Trigger phrases

"review these notebooks" · "I have [N] notebooks to review" · "batch review" · a numbered or
bulleted list of notebook names/paths in a single message.

### Step B1 — Build the Review Queue

When a list is received, immediately display a **Review Queue** table for confirmation before
reviewing anything. Infer the layer from naming conventions; mark code as provided or pending.

```
## Review Queue — [N] notebooks

| # | Notebook | Inferred Layer(s) | Code Provided? |
|---|---|---|---|
| 1 | silver_customer_load | Silver | ✅ |
| 2 | gold_fact_sales | Gold · Silver (reads) | ✅ |
| 3 | dim_product_build | Dimension | ⬜ will request |
| 4 | cdc_orders_merge | CDC · Silver | ⬜ will request |

Default review order: highest-risk first (re-order by typing the numbers in your preferred
sequence, e.g. "3, 1, 4, 2"). Type "confirm" to proceed in this order.
```

**Ordering default:** risk-priority — notebooks touching MERGE, overwrite, CDC, or Gold
are ordered before Silver-only or documentation notebooks. The user can override by retyping
the sequence.

### Step B2 — Code Intake per Notebook

For notebooks where code is already provided, proceed immediately.
For notebooks marked "will request," ask for code one notebook at a time:

> "Ready to start. Please paste the code for notebook 1 — `silver_customer_load`."

After each notebook's code is received, confirm receipt before asking for the next:

> "Got it — `silver_customer_load` received. Paste `dim_product_build` when ready, or type
> 'review now' to start reviewing what's been provided so far."

### Step B3 — Review Each Notebook

For each notebook in the confirmed queue, run Steps 2–5 of the standard flow independently:
- Load the appropriate reference files for that notebook's layer(s)
- Produce findings, score, and output in the requested mode
- State clearly which notebook is being reviewed: `## Reviewing [N/total]: notebook_name`

If the user requested Compact PR Review for all, produce a compact block per notebook.
If the user requested Full Report or PDF, produce the full output per notebook.

### Step B4 — Batch Summary

After all notebooks are reviewed, produce a **Batch Review Summary** table. Load the
template from `13-scoring-and-output-reference.md` (Batch Review Summary Template section).

The summary table ranks notebooks by review score (lowest first — most urgent at top) and
provides a consolidated action priority across the full batch.

### Batch Output Modes

| User says | Mode |
|---|---|
| "quick batch review" · "summarize all" | One compact block per notebook + batch summary table |
| "full batch report" · "formal batch review" | Full report per notebook + batch summary table |
| "batch PDF" · "one PDF for all notebooks" | One PDF per notebook + a separate batch summary PDF |
| "single PDF" · "consolidated PDF" | All notebooks in one combined PDF document |

---

## Step 2 — Route

Load reference files based on what the code touches. SQL cross-cutting checks
(`08-sql-crosscutting-checks.md`) are **always loaded** regardless of layer.

| Code type / layer | Load these reference file(s) |
|---|---|
| Any SQL or PySpark | `08-sql-crosscutting-checks.md` (always) |
| General ETL / pipeline structure | `01-general-etl-checks.md` |
| Bronze ingestion | `02-bronze-layer-checks.md` |
| Silver transformation | `03-silver-layer-checks.md` |
| Gold aggregation / metrics | `04-gold-layer-checks.md` |
| Dimension table build | `05-dimension-table-checks.md` |
| Fact table build | `06-fact-table-checks.md` |
| Data Mart views | `07-data-mart-view-checks.md` |
| CDC / incremental pipeline | `09-cdc-incremental-checks.md` |
| PySpark notebook code | `10-notebook-python-checks.md` |
| Deployment / job config / secrets | `11-deployment-ops-checks.md` |
| Scoring or output formatting needed | `13-scoring-and-output-reference.md` |
| Red flag triage only | `12-red-flags-and-quick-reference.md` |

**Multi-layer code:** load all applicable files. A single notebook writing Bronze → Silver →
Gold loads `01`, `02`, `03`, `04`, and `10`.

**Routing for `spark.sql()` blocks:** extract the SQL string and review it using the SQL
layer files. Also check the Python wrapper for unsafe f-string interpolation (PY-004 in `10`).

---

## Step 3 — Review

For each loaded reference file, scan the code for:

1. **Violation Indicators** listed at the top of each rule
2. **Red Flags** from `12-red-flags-and-quick-reference.md` — triage these first; they are
   stop-and-flag issues that don't require reading the full rule

**Key guardrails (apply throughout):**

- **G1 — Detection is structural, not execution-time:** Code review rules detect structural
  anti-patterns. Where a finding's root cause is "no verification mechanism exists at all,"
  point to Medallion-Test-Forge for test generation — do not write test/reconciliation SQL
  inside this skill.

- **G2 — Scope separation:** This skill is static analysis only. Findings about missing unit
  tests, missing reconciliation queries, or missing DQ test coverage belong to Test-Forge.
  This skill flags the *absence* of a mechanism; Test-Forge *generates* the mechanism.

---

## Step 4 — Classify

For each finding, assign the following. No numeric scoring — severity indicators only.

- **Severity** (Critical / High / Medium / Low) per the rule file's Default Severity table
- **Fix Priority** (Must fix before merge / Should fix before merge / Fix recommended / Optional)
- **Auto-Fix** classification (Yes / Partial / No)
- **Finding ID** using the category prefix convention (Option A)

**Finding ID prefixes:** `GEN`, `BRZ`, `SLV`, `GLD`, `DIM`, `FCT`, `MART`, `SQL`, `CDC`,
`PY`, `OPS`, `SEC` (cross-layer security), `DELTA` (cross-layer write), `DQ` (cross-layer
data quality).

**Decision rules — severity-count based:**

| Condition | Decision |
|---|---|
| Any Critical finding | Needs Changes |
| ≥ 2 High findings | Needs Changes |
| Any unresolved High in a production write path | Needs Changes |
| No Critical · 0–1 High (not in write path) · Medium/Low only | Approved with Suggestions |
| No Critical · No High | Approved |

**Missing context rule:** severity holds even when business context is missing. Assign full
severity based on visible risk; add a Developer Question to the finding to resolve the gap.
See `13` for safe language templates.

---

## Step 5 — Format Output

Load `13-scoring-and-output-reference.md` for the full output template.

### Output mode selection

**Single notebook:**

| User says | Mode |
|---|---|
| "review this" · "PR comment" · "quick review" · "summarize findings" | **Compact PR Review** |
| "full report" · "audit" · "formal review" · "production readiness" · "send to developer" | **Full Review Report** |
| "PDF" · "formal PDF report" · "audit-ready" · "sendable report" · "review artifact" | **PDF Output** |

**Batch (multiple notebooks):**

| User says | Mode |
|---|---|
| "quick batch review" · "summarize all" | Compact block per notebook + Batch Summary table |
| "full batch report" · "formal batch review" | Full report per notebook + Batch Summary table |
| "batch PDF" · "one PDF per notebook" | One PDF per notebook + Batch Summary PDF |
| "single PDF" · "consolidated PDF" | All notebooks combined in one PDF |

**Always include full detailed blocks for Critical findings**, even in Compact PR mode.

**For PDF output:**
1. Complete the review using the Full Review Report template
2. Fill the DATA SECTION in `genie_code_review_pdf_report.py` using the variable mapping in `13`
3. Execute the script — it auto-installs `reportlab` if missing
4. Verify the PDF exists and has non-zero size before presenting

---

## Step 6 — Critical Output Rules

These rules apply to every review output regardless of mode.

- Every finding must have: ID · severity · category · fix priority · auto-fix
- Always include the decision (Needs Changes / Approved with Suggestions / Approved)
- Always include corrected code snippets where safe — flag as "Suggested pattern pending
  developer confirmation" if the business key or ordering column is unknown
- Never invent business keys, deduplication ordering columns, access groups, incremental
  windows, or write-mode intent
- Never present speculative code as final production-ready code
- Missing context does not reduce severity — use Developer Questions instead

---

## Skill File Map

```
genie-code-review-skill/
├── SKILL.md                                  ← this file (master orchestrator)
├── genie_code_review_pdf_report.py           ← PDF generation script (do not modify)
└── references/
    ├── 01-general-etl-checks.md              GEN-001–007  (always load)
    ├── 02-bronze-layer-checks.md             BRZ-001–004
    ├── 03-silver-layer-checks.md             SLV-001–003
    ├── 04-gold-layer-checks.md               GLD-001–008
    ├── 05-dimension-table-checks.md          DIM-001–007  (DIM-004: 4 SCD scenarios)
    ├── 06-fact-table-checks.md               FCT-001–007  (FCT-005: 3 additivity scenarios)
    ├── 07-data-mart-view-checks.md           MART-001–005
    ├── 08-sql-crosscutting-checks.md         SQL-001–004  (always load)
    ├── 09-cdc-incremental-checks.md          CDC-001–004
    ├── 10-notebook-python-checks.md          PY-001–008
    ├── 11-deployment-ops-checks.md           OPS-001–005
    ├── 12-red-flags-and-quick-reference.md   16 flags (triage index)
    └── 13-scoring-and-output-reference.md    Scoring engine · severity matrices · output templates
```

**Total rules:** 65 (61 original + GEN-007 + GLD-008 + PY-008 + SQL-004 bonus patterns)
**Always-loaded files:** `08` (SQL cross-cutting) · `13` (scoring, when output is needed)
**Triage file:** `12` (red flags) — use for a quick risk scan before a deep review

---

## Quick Decision Reference

| Scenario | Action |
|---|---|
| User submits a Bronze ingestion notebook | Load `01` + `02` + `08` + `10` |
| User submits a Silver dedup/merge job | Load `01` + `03` + `08` + `10` |
| User submits a Gold metric query | Load `01` + `04` + `08` |
| User submits a Type 2 dimension build | Load `01` + `05` + `08` + `10` |
| User submits a fact table load | Load `01` + `06` + `08` + `10` |
| User submits a Mart view | Load `07` + `08` |
| User submits a CDC/streaming pipeline | Load `01` + `09` + `08` + `10` |
| User asks for a "quick risk check" | Load `12` only, flag Critical items |
| User says "formal review" or "PDF" | Full review → all applicable files → load `13` → PDF |
| User submits a Databricks Job JSON | Load `11` + `10` (PY-008) |
| User provides a **list of notebooks** | → Batch Review Mode: B1 (queue) → B2 (code intake) → B3 (review each) → B4 (batch summary) |
| User says "batch PDF" | → Batch Review Mode → one PDF per notebook via `genie_code_review_pdf_report.py` |
| User says "consolidated PDF" | → Batch Review Mode → single combined PDF for all notebooks |
