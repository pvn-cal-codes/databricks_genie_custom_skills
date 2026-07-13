# Red Flags & Quick Reference

This file is a pointer index, not a rule file. Each entry names the red flag, states its
severity, describes what it signals in one or two sentences, and points to the rule file(s)
where full detection logic, examples, and recommendation templates live.

Use this file to quickly triage a code review and identify the highest-risk issues first.
Follow the rule references for full context before raising a finding.

---

## Severity Rubric

| Tier | Meaning | Typical outcome if left unaddressed |
|---|---|---|
| **Critical** | Silent data corruption or permanent data loss | Wrong totals, missing rows, undetectable without reconciliation |
| **High** | Incorrect results or significant operational risk | Surfaces during QA, downstream failures, or on-call incidents |
| **Medium** | Maintainability or performance gap | Compounds over time; rarely causes immediate visible failures |
| **Low** | Style or convention only | No correctness impact; affects code readability and handover quality |

---

## Flags by Severity

### Critical

| Flag | Name |
|---|---|
| #3 | No dedup logic for merge targets |
| #7 | No rerun / idempotency protection |
| #12 | SCD Type 2 overlapping date ranges |
| #13 | PII / sensitive data exposed without masking |
| #15 | No reconciliation against trusted source |

### High

| Flag | Name |
|---|---|
| #4 | Missing audit / metadata columns |
| #5 | No error handling or logging |
| #6 | DQ checks detected but not enforced |
| #9 | Missing surrogate keys in dimensions |
| #11 | Multiple marts computing the same metric differently |

### Medium

| Flag | Name |
|---|---|
| #1 | SELECT * in production pipelines |
| #2 | Hardcoded values (paths / dates / env names / secrets) |
| #8 | Full refresh when incremental load is possible |
| #10 | No grain documentation on fact tables |
| #14 | No change detection for SCD Type 2 logic |
| #16 | CDC pipeline without delete handling |

---

## Full Flag Index

---

### 🔴 Red Flag #1 — SELECT * in Production Pipelines

**Severity:** Medium

**Signals:** Every column from a wide table is carried through the pipeline, including columns
nothing downstream uses — wasted I/O and storage that compounds with data volume. An unselected
`SELECT *` can also silently absorb new PII columns added at source.

**Rules to read:** GEN-006 (performance) · BRZ-004 (raw fidelity — `SELECT *` is correct at
Bronze for raw capture) · MART-003 (column contract — `SELECT *` in a Mart view gives up
column interface control)

---

### 🔴 Red Flag #2 — Hardcoded Values

**Severity:** Medium

**Signals:** File paths, dates, catalog names, environment tags, or secrets appear as string
literals in code instead of being resolved from parameters, widgets, or a secret store. The
pipeline cannot run unmodified in any environment other than the one it was written for, and
any hardcoded credential is a current security exposure.

**Rules to read:** GEN-001 (readability — hardcoding is the primary violation) ·
OPS-001 (secrets management — the security-specific depth, including `dbutils.secrets.get()`)

---

### 🔴 Red Flag #3 — No Dedup Logic for Merge Targets

**Severity:** Critical

**Signals:** A table that receives a MERGE or upsert has no deduplication step — either the
source can deliver multiple events per key in one batch (causing a MERGE non-determinism error
or a duplicate insert), or the target table itself has no uniqueness enforcement. Silent
duplicate rows will appear in every downstream aggregation.

**Rules to read:** SLV-002 (Silver dedup) · DIM-003 (dimension business key uniqueness) ·
FCT-006 (duplicate fact prevention) · CDC-001 (intra-batch dedup before MERGE)

---

### 🔴 Red Flag #4 — Missing Audit / Metadata Columns

**Severity:** High

**Signals:** Rows in Bronze or Silver carry no provenance — no `source_file_name`,
`ingestion_timestamp`, `batch_id`, or `pipeline_run_id`. Tracing a bad row back to its
source requires going to the source system directly.

**Rules to read:** BRZ-002 (Bronze metadata capture) · GEN-005 (audit columns at any layer) ·
GEN-007 (column-level documentation at table definition)

---

### 🔴 Red Flag #5 — No Error Handling or Logging

**Severity:** High

**Signals:** The pipeline exits with a raw stack trace and no structured record of which step
failed, which batch was affected, or how many rows were processed. Every investigation starts
from zero. Combines two concerns: missing `try/except` structure in code and missing run-level
log entries in an ops control table.

**Rules to read:** GEN-005 (error handling & observability) · PY-004 (Python-specific error
handling patterns — bare `except`, swallowed exceptions) · OPS-004 (monitoring — the
operational side of ensuring someone sees the failure)

---

### 🔴 Red Flag #6 — DQ Checks Detected but Not Enforced

**Severity:** High

**Signals:** A data quality check exists (null count query, duplicate check, domain
validation) but its result is only printed or logged — no halt, no alert, no quarantine. Bad
data flows through as if the check never ran. Detection without enforcement is the same as no
check in practice.

**Rules to read:** GEN-004 (data quality checks — enforced consequence required) ·
SLV-003 (Silver-level DQ — stricter enforcement at the reuse layer) ·
GLD-006 (reconciliation — same detection-without-enforcement pattern at Gold)

---

### 🔴 Red Flag #7 — No Rerun / Idempotency Protection

**Severity:** Critical

**Signals:** A pipeline that's retried after a failure — or deliberately rerun to reprocess a
date range — appends duplicate rows or silently loses data depending on the write mode. The
pipeline is not safe to operate in production where retries and reruns are normal events.

**Rules to read:** GEN-002 (idempotency / rerun safety) · PY-002 (Python write modes —
`mode("append")` without MERGE) · CDC-003 (replay safety at the individual-event level)

---

### 🔴 Red Flag #8 — Full Refresh When Incremental Load Is Possible

**Severity:** Medium

**Signals:** A pipeline recomputes the entire table history on every run even though only the
most recent window of data changed. Job runtime grows linearly with table size indefinitely;
compute cost grows with it.

**Rules to read:** GEN-003 (incremental load logic) · GEN-006 (performance — full refresh vs.
incremental as a performance choice)

---

### 🔴 Red Flag #9 — Missing Surrogate Keys in Dimensions

**Severity:** High

**Signals:** A dimension table uses only its natural / business key as the join key. For
Type 2 dimensions, the natural key is not unique across history periods — joins on it return
multiple rows per fact, silently inflating every downstream SUM. For Type 1 dimensions, a
natural key that changes at source breaks every historical fact join silently.

**Rules to read:** DIM-001 (surrogate key generation & stability) ·
DIM-003 (business key uniqueness — prerequisite for a safe surrogate) ·
GLD-003 (Gold consumption — joins must use surrogate keys)

---

### 🔴 Red Flag #10 — No Grain Documentation on Fact Tables

**Severity:** Medium

**Signals:** A fact table has no DDL-level comment or design note stating its grain — every
consumer has to reverse-engineer the level of detail by inspection. Aggregations applied to
a table with an ambiguous grain may silently operate at the wrong level.

**Rules to read:** FCT-001 (grain definition & maintenance) ·
GLD-002 (grain documentation at Gold — same principle at the consumption layer)

---

### 🔴 Red Flag #11 — Multiple Marts Computing the Same Metric Differently

**Severity:** High

**Signals:** The same named metric (e.g., `net_premium`, `revenue`, `active_customers`)
appears in two or more Mart views with different formulas or different source tables.
Stakeholders comparing reports from different teams see different numbers for the same
period, with no way to tell which one is correct.

**Rules to read:** MART-005 (cross-mart data consistency) ·
GLD-001 (Gold-layer canonical definition — the single source of truth that prevents
this divergence)

---

### 🔴 Red Flag #12 — SCD Type 2 Overlapping Date Ranges

**Severity:** Critical

**Signals:** Two records exist for the same business key in a Type 2 dimension whose
`effective_start_date` / `effective_end_date` ranges overlap. Every date-effective band join
against this dimension returns two rows per fact for any date in the overlap period, silently
doubling every downstream SUM.

**Rules to read:** DIM-005 (SCD Type 2 behavioral & integrity — the cross-row overlap check
is the specific pattern that catches this) · DIM-004 Scenario B (Type 2 structural requirements
— the close step that prevents the overlap from occurring)

---

### 🔴 Red Flag #13 — PII / Sensitive Data Exposed Without Masking

**Severity:** Critical

**Signals:** Name, email, phone, address, government ID, bank account, health data, or salary
columns appear in plain unmasked form in a Gold table or Mart view accessible to analysts and
BI tools. No Unity Catalog column masking policy or access restriction compensates.

**Sensitive column types:** `name`, `email`, `phone`, `address`, `ssn`, `tax_id`, `passport`,
`bank_account`, `health_data`, `salary`, `compensation`

**Rules to read:** GLD-008 (Gold-layer PII exposure — the upstream enforcement point) ·
MART-004 (Mart-layer security & privacy — the consumer-facing enforcement point)

---

### 🔴 Red Flag #14 — No Change Detection for SCD Type 2 Logic

**Severity:** Medium

**Signals:** A Type 2 dimension has the correct structural columns (`effective_start_date`,
`effective_end_date`, `is_current`) but the transformation never fires a new history record
because the change-detection condition is absent, broken, or always-false. The dimension has
Type 2 structure but Type 1 behaviour — history never accumulates.

**Rules to read:** DIM-006 (hash-based change detection mechanics — the most common
implementation) · DIM-005 (SCD Type 2 behavioral integrity — verifying the detection actually
fires)

---

### 🔴 Red Flag #15 — No Reconciliation Against Trusted Source

**Severity:** Critical

**Signals:** Gold metrics are never compared against a trusted external control total —
no source-extract count, no expected-total from the source system, no comparison that would
surface a systematic over- or under-count. Pipeline drift can go undetected for months.

**Rules to read:** GLD-006 (reconciliation against trusted sources — includes G2 guardrail:
when no mechanism exists at all, invoke Medallion-Test-Forge rather than writing ad hoc SQL
in this skill)

---

### 🔴 Red Flag #16 — CDC Pipeline Without Delete Handling

**Severity:** Medium

**Signals:** A CDC pipeline processes INSERT and UPDATE events but has no branch for DELETE
events. Source deletes accumulate silently in the target — the target row count diverges from
the source permanently with every delete event. The divergence is only visible via
reconciliation.

**Rules to read:** CDC-002 (merge branch & delete-strategy completeness — hard vs. soft delete,
and the MERGE branch structure required for all three operation types)

---

## Quick Severity Reference Card

For rapid triage during a review — read the rule file before raising any finding.

| Severity | Stop-and-flag immediately? | Examples |
|---|---|---|
| Critical | Yes — block deployment | Dedup missing, SCD2 overlapping dates, PII exposed, no reconciliation, no idempotency |
| High | Yes — require fix before sign-off | Missing audit columns, DQ not enforced, no surrogate keys, no error handling |
| Medium | Raise as required fix with acceptable timeline | SELECT *, hardcoded values, full refresh, no grain doc |
| Low | Raise as recommended improvement | Comment quality, naming conventions, cell documentation |
