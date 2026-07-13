# Scoring & Output Reference

This file is loaded by SKILL.md when a review needs to be classified or formatted. It contains
severity definitions, decision rules, severity matrices, output templates, and developer-question
patterns. Numeric scoring (points × multipliers) is suppressed — severity indicators only.

## Table of Contents

- [Severity Tiers](#severity-tiers)
- [Decision Rules](#decision-rules)
- [Fix Priority](#fix-priority)
- [Auto-Fix Classification](#auto-fix-classification)
- [Finding ID Prefix Convention (Option A)](#finding-id-prefix-convention-option-a)
- [SQL Severity Matrix](#sql-severity-matrix)
- [PySpark Severity Matrix](#pyspark-severity-matrix)
- [Output Mode Selection](#output-mode-selection)
- [Output Mode A — Compact PR Review Template](#output-mode-a--compact-pr-review-template)
- [Output Mode B — Full Review Report Template](#output-mode-b--full-review-report-template)
- [Developer Action Checklist Template](#developer-action-checklist-template)
- [Merge Decision Template](#merge-decision-template)
- [Common Developer Question Bank](#common-developer-question-bank)
- [Missing Context Rules](#missing-context-rules)
- [PDF Output Trigger](#pdf-output-trigger)
- [Batch Review Summary Template](#batch-review-summary-template)

---

## Severity Tiers

| Severity | Meaning | Typical outcome if left unaddressed |
|---|---|---|
| **Critical** | Silent data corruption, permanent data loss, PII/credential exposure, non-idempotent write, production job failure | Wrong totals, missing rows, security incident — undetectable without external reconciliation |
| **High** | Incorrect results, major performance degradation, operational failure risk | Surfaces during QA, downstream failures, or on-call incidents |
| **Medium** | Maintainability, performance, or clarity gap — no direct correctness impact | Compounds over time; rarely causes immediate visible failures |
| **Low** | Style or convention only | No correctness impact; affects code readability and handover quality |

---

## Decision Rules

Decisions are severity-count based — no numeric threshold.

| Condition | Decision |
|---|---|
| Any Critical finding | **Needs Changes** |
| ≥ 2 High findings | **Needs Changes** |
| Any unresolved High finding in a production write path | **Needs Changes** |
| No Critical · 0–1 High (not in write path) · remaining findings are Medium/Low | **Approved with Suggestions** |
| No Critical · No High | **Approved** |

---

## Fix Priority

| Value | Meaning |
|---|---|
| Must fix before merge | Blocking — Critical or production-write High |
| Should fix before merge | Important — High or impactful Medium |
| Fix recommended | Non-blocking — Medium |
| Optional improvement | Style/readability — Low |

---

## Auto-Fix Classification

| Value | Meaning |
|---|---|
| Yes | Safe to suggest and apply without business context |
| Partial | Pattern can be suggested; developer must confirm business columns/logic |
| No | Fix requires business, domain, security, or architecture decision |

---

## Finding ID Prefix Convention (Option A)

Finding IDs use our rule category prefix + `-F` + sequential number within the review.
This keeps findings traceable to the specific reference file and rule category.

| Category | Prefix | Example |
|---|---|---|
| General ETL (GEN) | `GEN` | GEN-F001 |
| Bronze Layer (BRZ) | `BRZ` | BRZ-F001 |
| Silver Layer (SLV) | `SLV` | SLV-F001 |
| Gold Layer (GLD) | `GLD` | GLD-F001 |
| Dimension Tables (DIM) | `DIM` | DIM-F001 |
| Fact Tables (FCT) | `FCT` | FCT-F001 |
| Data Mart Views (MART) | `MART` | MART-F001 |
| SQL Cross-Cutting (SQL) | `SQL` | SQL-F001 |
| CDC / Incremental (CDC) | `CDC` | CDC-F001 |
| Notebook & Python (PY) | `PY` | PY-F001 |
| Deployment & Ops (OPS) | `OPS` | OPS-F001 |
| Security / PII cross-layer | `SEC` | SEC-F001 |
| Delta Lake writes cross-layer | `DELTA` | DELTA-F001 |
| Data Quality cross-layer | `DQ` | DQ-F001 |

For mixed SQL + PySpark reviews, prefix findings by the domain of the code being reviewed.

---

## SQL Severity Matrix

Column 3 states when a default High escalates to Critical, or a default Medium escalates to High.

| SQL Review Category | Default Severity | Escalate When |
|---|---|---|
| Raw PII exposure | Critical | Any PII in shared/BI/analytics tables without masking |
| Missing column masking or row filtering | High | Sensitive data accessible to broad groups |
| Hard-coded credentials in SQL | Critical | Any credential, token, or secret in code |
| Unsafe MERGE (no source dedup) | Critical | Multiple source rows can match one target key |
| DELETE without restrictive predicate | Critical | Table can be broadly deleted |
| UPDATE without restrictive predicate | Critical | Table can be broadly modified |
| Full table overwrite / replace | Critical | No explicit intent, approval, or partition-scoped guard |
| UPDATE SET * or INSERT * in MERGE | High | Schema drift can corrupt production data |
| MERGE without freshness/change condition | High | Older records can overwrite newer target records |
| Unsafe VACUUM retention | Critical | Breaks audit, rollback, or compliance |
| Accidental cross join | Critical | No join condition or always-true condition |
| Incorrect or missing join key | High | Duplicate multiplication or wrong grain |
| Potential many-to-many join | High | No deduplication or grain explanation |
| Join key type mismatch | High | Wrong results or poor performance |
| Non-deterministic deduplication | High | Latest-record logic depends on unstable ordering |
| DISTINCT masking join fan-out | Medium | Escalate to High after joins — masks multiplication |
| Missing date/filter on large fact table | High | Full scan of large production table |
| Functions on partition/filter columns | Medium | Escalate to High on large partitioned tables |
| SELECT * | Medium | Escalate to High for sensitive/very wide/very large tables |
| Repeated scans of same large table | Medium | Escalate to High when scans are expensive and avoidable |
| Global ORDER BY without need | Medium | Escalate to High on very large result sets |
| UNION where UNION ALL sufficient | Medium | Escalate to High when causing large avoidable shuffle |
| Missing incremental filter in pipeline | High | Full source scanned for scheduled incremental job |
| Non-idempotent insert/append logic | High | Reruns can duplicate production records |
| No late-arriving data handling | Medium | Escalate to High for critical facts with known late arrival |
| Hard-coded dates | Medium | Escalate to High for scheduled jobs or dashboards |
| Missing query parameters | Medium | Query intended for reuse or dashboarding |
| Z-ORDER on Liquid Clustered table | Medium | Table maintenance strategy is inconsistent |
| New large table without layout strategy | Medium | Escalate to High for high-volume Gold/Fact tables |
| Missing EXPLAIN for complex query | Medium | Production-critical or performance-sensitive query |
| GROUP BY 1,2 / ORDER BY 1 positional | Medium | Fragile SQL; behaviour changes when SELECT order changes |
| Poor CTE names | Low | Escalate to Medium in complex, hard-to-review queries |
| Missing comments for complex business logic | Medium | Escalate to High for financial/regulatory outputs |

---

## PySpark Severity Matrix

| PySpark / Notebook Review Category | Default Severity | Escalate When |
|---|---|---|
| Hard-coded secrets / tokens / passwords | Critical | Any credential in notebook, source, or committed code |
| Raw PII exposed in DataFrame output | Critical | PII written to shared/BI/analytics tables without masking |
| `collect()` on large/unknown production DF | Critical | Can overwhelm driver or destabilise production job |
| `toPandas()` on large/unknown production DF | Critical | Bypasses distributed processing; driver OOM risk |
| Python loop over Spark rows | High | Escalate to Critical with large production data collection |
| Full overwrite of production Delta table | Critical | No explicit approval, guardrail, or partition-scoped write |
| MERGE without source deduplication | Critical | Multiple source rows may match the same target row |
| MERGE without freshness/change condition | High | Older records may overwrite newer target records |
| Uncontrolled schema evolution / mergeSchema | High | Production schema can drift unexpectedly |
| Non-idempotent append in scheduled pipeline | High | Escalate to Critical when reruns duplicate production records |
| Full source scan in incremental job | High | High-volume scheduled pipeline scans all history |
| Missing late-arriving data strategy | Medium | Escalate to High for critical facts with known late arrival |
| Join before filtering large DataFrames | High | Large avoidable shuffle or cost impact |
| Broadcast on large/unknown DataFrame | High | Executor memory pressure or job failure |
| Potential many-to-many join | High | No deduplication or grain explanation |
| Join key type mismatch | High | Incorrect results or poor performance |
| `dropDuplicates()` for latest-record logic | High | Business state depends on deterministic latest record |
| Non-deterministic `row_number()` ordering | High | Ordering lacks deterministic tie-breakers |
| Window over raw unfiltered large DataFrame | High | Large avoidable shuffle and high runtime risk |
| Python UDF where built-in function exists | High | Applied to large production DF or before filters/joins |
| `repartition(1)` in production | High | Escalate to Critical for high-volume production write |
| Arbitrary `repartition(n)` without reason | Medium | Escalate to High if causing shuffle/cost problems |
| Cache without reuse | Medium | Wastes executor memory |
| Cache without `unpersist()` | Medium | Memory pressure in long-running jobs |
| `select("*")` in production | Medium | Escalate to High for wide/sensitive/high-volume tables |
| Missing DQ checks before production write | High | Bad records can enter trusted tables |
| Null business keys not validated | High | Production joins/upserts may become incorrect |
| Invalid records silently dropped | High | Data loss without audit or quarantine |
| `spark.sql()` with unsafe f-string / concat | High | Escalate to Critical if user input reaches the SQL string |
| Production notebook in user folder | High | Inaccessible; not governed or source-controlled |
| Manual notebook execution dependency | High | Job not reproducible or automatable |
| Notebook not in source control | High | No review, traceability, or deployment control |
| Hard-coded dates, tables, paths | Medium | Escalate to High for scheduled/reusable notebooks |
| Missing widget/parameter validation | Medium | Escalate to High when bad params can corrupt production |
| Giant multipurpose notebook cell | Medium | Hard to review, debug, rerun, and test |
| Hidden cell dependency | High | Notebook fails on every top-to-bottom job run |
| `display()`/`show()` in production path | Medium | Escalate to High when it triggers full scans at scale |
| No notebook header / markdown | Low | Escalate to Medium for production notebooks with unclear ownership |
| Missing markdown for business logic | Medium | Escalate to High for financial/regulatory rules |
| Poor DataFrame names (`df`, `df2`) | Low | Escalate to Medium in complex pipelines |
| Duplicated helper functions across notebooks | Medium | Escalate to High when business logic diverges |

---

## Output Mode Selection

### Single notebook

| User says | Mode |
|---|---|
| "review this" · "PR comment" · "quick review" · "summarize findings" | **Compact PR Review** |
| "full report" · "audit" · "formal review" · "production readiness" · "send to developer" | **Full Review Report** |
| "PDF" · "formal PDF" · "audit-ready" · "sendable report" · "review artifact" | **PDF Output** |

### Batch (multiple notebooks)

| User says | Mode |
|---|---|
| "quick batch review" · "summarize all" | Compact block per notebook + Batch Summary table |
| "full batch report" · "formal batch review" | Full report per notebook + Batch Summary table |
| "batch PDF" · "one PDF per notebook" | One PDF per notebook + Batch Summary PDF |
| "single PDF" · "consolidated PDF" | All notebooks combined in one PDF |

**Always include full detailed blocks for Critical findings**, even in Compact PR mode.

---

## Output Mode A — Compact PR Review Template

```md
# Genie Code Review — [Notebook/File Name]

## Overall Assessment
Status: <Approved / Approved with Suggestions / Needs Changes>
Risk Level: <Critical / High / Medium / Low>
Review Scope: <SQL / PySpark / Notebook / Delta / Mixed>

Summary:
- Total findings: N  |  Critical: N  |  High: N  |  Medium: N  |  Low: N

Decision: <one-sentence merge/deployment decision>

Primary Concerns:
- <Concern 1>
- <Concern 2>

---

## Findings Summary

| ID | Severity | Category | Finding | Fix Priority |
|---|---|---|---|---|
| DELTA-F001 | Critical | Production Writes / MERGE | MERGE source not deduplicated | Must fix before merge |

---

## Detailed Findings — Critical & High

### [ID] — [Finding Title]
Severity: Critical  |  Category: [Category]
Fix Priority: Must fix before merge  |  Auto-Fix: Partial
Location: [Cell N / function / query section]

**Issue:** [What is wrong.]

**Why It Matters:** [The risk — correctness, security, performance, cost.]

**Current Code:**
```[sql/python]
[problematic snippet]
```

**Recommended Code:**
```[sql/python]
[corrected pattern — or "Suggested pattern pending developer confirmation:"]
```

**Rule Applied:** [Rule ID] — [Rule name]

**Developer Action:** [Exact what to change.]

**Developer Question:** *(if context is missing)*
[Targeted question about business key / ordering / access group / etc.]

---

## Blocking Questions
- [ID]: [Question that blocks merge]

## Merge Decision
Decision: Needs Changes
Reason: [1-3 bullet reasons]
Required Before Merge: [list of finding IDs]
```

---

## Output Mode B — Full Review Report Template

```md
# Genie Code Review Report — [Notebook/File Name]

## 1. Overall Assessment
Status: <Approved / Approved with Suggestions / Needs Changes>
Risk Level: <Critical / High / Medium / Low>
Review Scope: <SQL / PySpark / Notebook / Delta / Mixed>
Output Mode: Full Review Report

Summary:
- Total findings: N  |  Critical: N  |  High: N  |  Medium: N  |  Low: N

Decision: <one-sentence merge/deployment decision>

Primary Concerns:
- <Concern 1>
- <Concern 2>
- <Concern 3>

---

## 2. Findings Summary

| ID | Severity | Category | Finding | Fix Priority | Developer Action |
|---|---|---|---|---|---|
| DELTA-F001 | Critical | Production Writes / MERGE | MERGE not deduplicated | Must fix before merge | Deduplicate source |

---

## 3. Detailed Findings (all findings, every severity)

### [ID] — [Finding Title]
Severity: [severity]  |  Category: [category]
Fix Priority: [priority]  |  Auto-Fix: [Yes/Partial/No]
Location: [Cell N / function / query section]

**Issue:** ...
**Why It Matters:** ...
**Current Code:** ...
**Recommended Code:** ...
**Rule Applied:** ...
**Developer Action:** ...
**Developer Question:** *(if applicable)*

---

## 4. Open Questions for Developer

| ID | Question | Why It Matters | Blocks Merge? |
|---|---|---|---|
| DELTA-F001 | Is `order_id` the correct MERGE key? | Determines safe dedup and upsert logic | Yes |

---

## 5. Developer Action Checklist
[See Developer Action Checklist Template]

---

## 6. Merge / Deployment Decision
[See Merge Decision Template]

---

## 7. Assumptions and Limitations
- Review based on submitted code only — runtime table sizes and cluster config not available.
- Business keys and latest-record ordering must be confirmed by the developer/data owner.
- Security access groups must be confirmed by the data governance owner.
```

---

## Developer Action Checklist Template

```md
## Developer Action Checklist

**Blocking (must resolve before merge):**
- [ ] [ID]: [Exact action]
- [ ] [ID]: [Exact action]

**Recommended (should resolve before merge):**
- [ ] [ID]: [Exact action]

**Before Re-Review:**
- [ ] Run on representative data volume
- [ ] Validate target row counts match source counts
- [ ] Confirm no duplicate business keys in MERGE source
- [ ] Confirm notebook parameters are supplied by job config
- [ ] Attach validation output or job run link
```

---

## Merge Decision Template

```md
## Merge / Deployment Decision

Decision: <Needs Changes / Approved with Suggestions / Approved>

Reason:
- [e.g., One Critical finding — DELTA-F001 must be resolved]
- [e.g., Two High findings in production write path]

Required Before Merge:
- Resolve [ID]: [brief description]
- Resolve [ID]: [brief description]

Completed by: ________________________  Date: ____________
Reviewer sign-off: ____________________  Date: ____________
```

---

## Common Developer Question Bank

Use these when context is missing. Insert in the finding's Developer Question field and
add to the Open Questions table in Full Review Report mode.

**Business key unknown:**
> Is `[column_name]` the correct unique business key for this MERGE/dedup? Should the key
> include additional columns such as `source_system`, `region`, or `[line_item_column]`?

**Deduplication ordering unknown:**
> Which column determines the latest record: `updated_at`, `ingestion_timestamp`,
> `_commit_version`, or another source-system sequence column?

**Join grain uncertain:**
> Is `[lookup_table]` expected to have one row per `[key_column]`? If not, should it be
> deduplicated or aggregated before the join to prevent fan-out?

**PII access group unknown:**
> Which Unity Catalog group or role is authorized to view raw `[email / phone / ssn]`
> values? Should this column be masked for general analyst access?

**Incremental window unknown:**
> What is the expected late-arrival window for `[entity]`: 1 day, 2 days, 7 days, or based
> on the source SLA? This determines the reprocessing lookback in GEN-003.

**Write mode intent unknown:**
> Is this `mode("overwrite")` intended as a full table rebuild, a partition-scoped reload,
> or an incremental upsert? The correct approach depends on the confirmed intent.

**CDC delete strategy unknown:**
> Should source deletes be hard-deleted from the target, or soft-deleted with an
> `is_deleted` flag? This determines which MERGE branch pattern applies in CDC-002.

---

## Missing Context Rules

**Missing context does not reduce severity.** If the visible code poses a risk, assign the
full severity based on potential impact. Use a Developer Question to resolve the gap.

**Examples:**

| Scenario | Correct Severity |
|---|---|
| MERGE without source dedup, business key unknown | Critical |
| Raw PII exposed, access group unknown | Critical |
| Full overwrite, rebuild intent unknown | Critical |
| Hard-coded date, job context unknown | Medium |
| Missing notebook markdown, business logic unclear | Medium |

**Safe language for partial fixes:**

- *"Suggested pattern pending developer confirmation:"*
- *"Developer must confirm the correct business columns before applying this fix."*
- *"Use deterministic ordering such as `updated_at DESC, ingestion_timestamp DESC` if these
  are the approved ordering columns."*
- *"Apply masking or restrict access using the approved Unity Catalog group."*

**Unsafe language (never use):**

- ~~"Use `updated_at` as the correct ordering column."~~
- ~~"Grant `data_analysts` access to raw PII."~~
- ~~"Use a 2-day reprocessing window."~~

---

## PDF Output Trigger

When the user requests a PDF, fill the DATA SECTION of `genie_code_review_pdf_report.py`
and execute the script.

**Note — scoring suppressed:** The PDF template expects `FINAL_SCORE` and `TOTAL_PENALTY`.
Since numeric scoring is not used in this skill, set `FINAL_SCORE = 0` and `TOTAL_PENALTY = 0`.
The decision is driven by the `STATUS` field, not the score value.

**DATA SECTION variable mapping:**

| CodeSense finding field | PDF script variable |
|---|---|
| Notebook/file name | `PROJECT_NAME` |
| Layer(s) reviewed | `REVIEW_SCOPE` |
| Reviewer name | `REVIEWER` |
| Review date | `REVIEW_DATE` |
| Repository / workspace path | `REPOSITORY` |
| Branch / Git ref | `BRANCH` |
| Decision (Needs Changes / etc.) | `STATUS` |
| Highest severity found | `RISK_LEVEL` |
| Set to 0 (scoring suppressed) | `FINAL_SCORE` |
| Set to 0 (scoring suppressed) | `TOTAL_PENALTY` |
| Count per severity tier | `SEVERITY_COUNTS` |
| Top 2-3 issues in plain language | `PRIMARY_CONCERNS` |
| One-sentence decision | `DECISION_SUMMARY` |
| List of finding dicts | `FINDINGS` |
| Open questions list | `OPEN_QUESTIONS` |
| Blocking/recommended/pre-review items | `ACTION_CHECKLIST` |
| Bullet reasons for decision | `DECISION_REASONS` |
| Finding IDs that block merge | `REQUIRED_BEFORE_MERGE` |

**Required finding dict keys:**

```python
{
    "id":                "[PREFIX]-F001",
    "title":             "MERGE source not deduplicated",
    "severity":          "Critical",
    "category":          "Production Writes / MERGE",
    "multiplier":        1.0,          # set to 1.0 — scoring suppressed
    "score":             0,            # set to 0 — scoring suppressed
    "fix_priority":      "Must fix before merge",
    "auto_fix":          "Partial",
    "location":          "Cell 8",
    "issue":             "The source DataFrame is merged without deduplication.",
    "why_it_matters":    "Multiple source rows can match one target row and corrupt the table.",
    "current_code":      "target_table.alias(...).merge(...).execute()",
    "recommended_code":  "source_deduped_df = ...",
    "rule_applied":      "CDC-001 / DELTA: MERGE source must be deduplicated.",
    "developer_action":  "Deduplicate source before MERGE.",
    "developer_question":"Is order_id the correct business key?"  # optional
}
```

---

## Batch Review Summary Template

Produced after all notebooks in a batch are reviewed. Ranked by severity — Critical first,
then High count, then alphabetical.

```md
# CodeSense — Batch Review Summary
Reviewed by: <Reviewer>  |  Date: <YYYY-MM-DD>  |  Notebooks reviewed: N

## Overall Batch Status

| # | Notebook | Layer(s) | Critical | High | Medium | Low | Decision |
|---|---|---|---:|---:|---:|---:|---|
| 1 | silver_customer_load | Silver | 2 | 1 | 1 | 0 | 🔴 Needs Changes |
| 2 | cdc_orders_merge | CDC · Silver | 1 | 2 | 0 | 1 | 🔴 Needs Changes |
| 3 | dim_product_build | Dimension | 0 | 1 | 3 | 1 | 🟡 Approved with Suggestions |
| 4 | gold_fact_sales | Gold | 0 | 0 | 1 | 2 | 🟢 Approved |

**Batch Decision:** Needs Changes — 2 of 4 notebooks have blocking findings.

## Consolidated Action Priority

**Must Fix Before Any Merge (Critical findings):**
- [ ] silver_customer_load — [DELTA-F001]: MERGE source not deduplicated
- [ ] silver_customer_load — [SEC-F002]: Raw PII exposed in output table
- [ ] cdc_orders_merge — [CDC-F001]: No delete branch in CDC MERGE

**Should Fix Before Merge (High findings):**
- [ ] cdc_orders_merge — [GEN-F002]: No rerun idempotency protection
- [ ] cdc_orders_merge — [PY-F003]: repartition(1) in production write
- [ ] dim_product_build — [DIM-F001]: No post-load uniqueness check

## Individual Review Reports

[Links or inline blocks for each notebook's full findings — see per-notebook output above]
```

### Batch Status Icons

| Decision | Icon |
|---|---|
| Needs Changes | 🔴 |
| Approved with Suggestions | 🟡 |
| Approved | 🟢 |

### Batch PDF Variants

**One PDF per notebook** (`"batch PDF"` trigger):
- Run `genie_code_review_pdf_report.py` once per notebook with that notebook's findings
- Name each PDF: `[NotebookName]_[YYYYMMDD_HHMMSS]_CodeReview.pdf`

**Single consolidated PDF** (`"consolidated PDF"` / `"single PDF"` trigger):
- One PDF with batch summary table as Page 1, followed by each notebook's standard pages
- Name: `[BatchName]_[N]Notebooks_[YYYYMMDD_HHMMSS]_BatchCodeReview.pdf`
