# General ETL Pipeline Checks

These checks apply to ETL pipeline code across any medallion layer, before any layer-specific
concerns — readability, rerun safety, incremental logic, data quality, observability,
performance, and table-level documentation that any pipeline should satisfy regardless of
whether it's writing to Bronze, Silver, or Gold.

## Table of Contents

- [Quick Reviewer Self-Check](#quick-reviewer-self-check)
- [GEN-001 — Code Readability & Maintainability](#gen-001--code-readability--maintainability)
- [GEN-002 — Idempotency / Rerun Safety](#gen-002--idempotency--rerun-safety)
- [GEN-003 — Incremental Load Logic](#gen-003--incremental-load-logic)
- [GEN-004 — Data Quality Checks](#gen-004--data-quality-checks)
- [GEN-005 — Error Handling & Observability](#gen-005--error-handling--observability)
- [GEN-006 — Performance & Scalability](#gen-006--performance--scalability)
- [GEN-007 — Column-Level Documentation at Table Definition](#gen-007--column-level-documentation-at-table-definition)
- [Rule Recap](#rule-recap)

---

## Quick Reviewer Self-Check

Before a deeper read, these should have quick answers:

- Is the pipeline idempotent?
- Can the pipeline handle reruns?
- Can the pipeline handle late-arriving data?
- Are bad records logged or quarantined?
- Are counts reconciled?
- Is the transformation appropriate for the current medallion layer?

---

## GEN-001 — Code Readability & Maintainability

**What This Rule Checks:** Modularity, reusable logic placement, naming consistency, hardcoding
avoidance (paths/dates/env/schema/secrets), config-driven design, comments explaining business
logic.

**Why It Matters:** Monolithic or hardcoded pipeline code doesn't survive contact with a second
environment or a second engineer — a hardcoded date or path silently breaks the moment the job
runs anywhere other than where it was written, and an undocumented business-rule filter looks
arbitrary to whoever maintains it next, who may remove it without realizing what it encodes.

**How to Detect — Primary:** Scan for literal file paths, dates, environment names, schema
names, or credential values embedded in transformation logic rather than passed as parameters.
Check whether one script/notebook performs ingestion, transformation, and load with no
functional decomposition. Check whether the same concept is named inconsistently across the
file. Check whether comments on non-obvious filters/calculations explain the business rule, or
just restate the syntax.

**How to Detect — Optional Confirmation:** None — pure code-structure rule, nothing to confirm
against live data.

**Compliant Pattern:** Environment- and time-dependent values are parameterized, not literal.
Repeated logic lives in a function or shared module. The same concept is named the same way
everywhere. Comments on non-obvious logic explain *why*, not *what*.

**Violation Indicators:** Hardcoded literals where a parameter belongs · one undifferentiated
script doing everything · inconsistent naming for the same object · comments that are redundant
with the code or absent on non-obvious logic. *(Maps to Red Flag #2.)*

### ✅ Compliant Patterns

**1. Environment values resolved from parameters, not hardcoded**

```sql
CREATE OR REPLACE TABLE IDENTIFIER(:catalog || '.' || :schema || '.customer') AS
SELECT * FROM staging.customer;
```

```python
catalog, schema = config["catalog_name"], config["target_schema"]
df.write.format("delta").mode("overwrite").saveAsTable(f"{catalog}.{schema}.customer")
```

*Why good:* Identical code runs in DEV, QA, PROD — nothing here changes between environments
except the parameter values. **Transferable pattern:** any value that changes between
environments or runs — paths, dates, connection strings, schema names — is a parameter, full
stop, regardless of which syntax is doing the parameterizing.

**2. Comment explains the business reason, not the mechanism**

```sql
-- Exclude cancelled policies because downstream premium reporting only considers active/in-force policies.
WHERE policy_status NOT IN ('CANCELLED')
```

```python
# Exclude cancelled policies because downstream premium reporting only considers active/in-force policies.
df = df.filter(F.col("policy_status") != "CANCELLED")
```

*Why good:* Tells the next reader *why* this filter exists, not just what it does — same logic,
same comment, two syntaxes. **Transferable pattern:** any filter/branch/threshold encoding a
business decision needs a comment naming that decision, independent of language.

**3. Repeated logic centralized once, called everywhere**

```sql
CREATE OR REPLACE FUNCTION clean_phone(raw_phone STRING)
RETURNS STRING
RETURN regexp_replace(trim(raw_phone), '[^0-9]', '');

SELECT clean_phone(phone_raw) AS phone_clean FROM silver.customer;
```

```python
def standardize_phone(col):
    return F.regexp_replace(F.trim(col), r'[^0-9]', '')
df = df.withColumn("phone_clean", standardize_phone(F.col("phone_raw")))
```

*Why good:* Defined once, used everywhere phone data needs cleaning — a fix or rule change
happens in one place. **Transferable pattern:** any transformation applied to the same kind of
data more than once belongs in a function/UDF, whether that's a SQL function or a Python one.

### ❌ Violation Patterns

**1. Environment and time baked into the object itself**

```sql
CREATE OR REPLACE TABLE prod_catalog.bronze.sales_2024 AS
SELECT * FROM raw.sales_2024_export;
```

```python
df = spark.read.csv("/mnt/prod/raw/sales_2024.csv")
```

*Why bad:* Can't run against DEV/QA unmodified, and breaks again next year regardless.
**Transferable pattern:** any literal encoding "where" or "when" this runs is the same failure —
a path, a catalog name, or a literal year in a filter, all the same mistake.

**2. Comment restates the line instead of explaining it**

```sql
-- select all columns
SELECT * FROM silver.policy;
```

```python
# select all columns
df = spark.table("silver.policy").select("*")
```

*Why bad:* Adds no information beyond what the code already says. **Transferable pattern:** a
comment narrating mechanism instead of reason isn't documentation, in any language — the
inverse failure of Compliant Pattern 2 above.

**3. Same logic re-typed instead of reused**

```sql
CREATE OR REPLACE TABLE gold.customer_summary AS
SELECT customer_id,
  regexp_replace(trim(phone_raw), '[^0-9]', '') AS phone_clean,
  -- ... 40 lines later, the identical regexp_replace(trim(...)) expression appears again
  -- for a second column
  regexp_replace(trim(alt_phone_raw), '[^0-9]', '') AS alt_phone_clean
FROM silver.customer c JOIN silver.orders o ON c.customer_id = o.customer_id;
```

```python
raw_sales = spark.read.csv("/mnt/raw/sales.csv")
df = raw_sales.withColumn("phone_clean", F.regexp_replace(F.trim(F.col("phone_raw")), r'[^0-9]', ''))
# ... 80 lines later, the same regexp_replace(trim(...)) pattern is re-typed for a different column
df = df.withColumn("alt_phone_clean", F.regexp_replace(F.trim(F.col("alt_phone_raw")), r'[^0-9]', ''))
```

*Why bad:* A fix to the cleaning rule now has to happen in two (or more) places, and they will
eventually drift apart. **Transferable pattern:** logic that's copy-pasted instead of centralized
is the inverse of Compliant Pattern 3 — the failure mode is identical whether it's duplicated
SQL expressions or duplicated PySpark transformations.

**Recommendation Templates:**
- Hardcoding → "Parameterize [value] via config/widget/environment variable so this runs
  unmodified across environments."
- Comment quality → "Add a comment explaining the business reason behind [filter/rule], not a
  restatement of the syntax."
- Modularity → "Extract [repeated/isolable logic] into a reusable function or shared module."

**Default Severity:**

| Facet | Severity | Basis |
|---|---|---|
| Hardcoding | Medium | Red Flag #2 anchor |
| Comment quality | Low | Maintainability only — doesn't affect correctness |
| Modularity | Low | Indirect risk (harder to debug/test), not direct incorrectness |

**See Also:** OPS-001 (secrets-specific hardcoding/retrieval depth) · PY-004/PY-005 (same
principles specialized for Python/notebook code)

---

## GEN-002 — Idempotency / Rerun Safety

**What This Rule Checks:** Reruns don't duplicate data, merge/upsert correctness,
delete-and-reload scoping, watermark reliability, staging cleanup, retry safety.

**Why It Matters:** A pipeline that isn't safely rerunnable turns every operational hiccup into a
data-integrity incident — a job retried after a transient failure, or rerun to reprocess one bad
day, can silently double-count or corrupt the target table instead of just catching up.

**How to Detect — Primary:** Check whether the write to the target uses a merge/upsert keyed on
a business identifier, or a plain insert/append with no match condition. Check whether any
delete-and-reload step is scoped to exactly the partition/window being reprocessed, not the
whole table. Check whether watermark or checkpoint state advances only after the corresponding
write is confirmed to have succeeded, not before. Check whether staging/temp objects are cleared
or scoped per-run rather than accumulating across runs.

**How to Detect — Optional Confirmation:** None — every facet here is verifiable by reading the
write logic and state-management order; nothing requires live data to confirm.

**Compliant Pattern:** Writes are keyed merges with explicit matched/not-matched handling.
Delete-and-reload is scoped to the specific partition being reprocessed. State that tracks
progress (watermark, checkpoint) only advances after a successful write. Staging objects are
truncated or uniquely scoped per run.

**Violation Indicators:** Plain `INSERT`/`append` into a target that can be rerun · an
unscoped delete-and-reload · watermark advanced before the write it depends on is confirmed ·
staging tables that accumulate rows across multiple runs. *(Maps to Red Flag #7.)*

### ✅ Compliant Patterns

**1. Merge keyed on business identifier, not a plain insert**

```sql
MERGE INTO silver.customer t
USING staging.customer_updates s
ON t.customer_id = s.customer_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;
```

```python
from delta.tables import DeltaTable
target = DeltaTable.forName(spark, "silver.customer")
(target.alias("t")
    .merge(updates_df.alias("s"), "t.customer_id = s.customer_id")
    .whenMatchedUpdateAll()
    .whenNotMatchedInsertAll()
    .execute())
```

*Why good:* Rerunning this with the same batch produces the same end state — no duplicate rows,
regardless of how many times it executes. **Transferable pattern:** any write keyed on a business
identifier with explicit match/no-match branches is rerun-safe, independent of which API
expresses the merge.

**2. Delete-and-reload scoped to exactly the partition being reprocessed**

```sql
INSERT OVERWRITE TABLE silver.daily_sales PARTITION (load_date = '2024-01-15')
SELECT * FROM staging.daily_sales WHERE load_date = '2024-01-15';
```

```python
(df.filter(F.col("load_date") == "2024-01-15")
   .write.format("delta")
   .mode("overwrite")
   .option("replaceWhere", "load_date = '2024-01-15'")
   .saveAsTable("silver.daily_sales"))
```

*Why good:* Re-running this for the same date replaces exactly that partition's data with
itself — no accumulation, no effect on any other date's data. **Transferable pattern:** a
delete-and-reload strategy is safe precisely when its scope is bounded and matches what's
actually being reprocessed — true whether that boundary is a partition clause or a
`replaceWhere` option.

**3. Watermark advanced only after the write it depends on succeeds**

```sql
-- Step 1: load using last committed watermark
SELECT * FROM source.orders WHERE updated_at >= :last_watermark;
-- Step 2: only after the above load succeeds, advance the watermark
UPDATE pipeline_control SET last_watermark = :new_max_updated_at WHERE pipeline_name = 'orders_load';
```

```python
try:
    df = spark.sql("SELECT * FROM source.orders WHERE updated_at >= :wm", args={"wm": last_watermark})
    df.write.format("delta").mode("append").saveAsTable("bronze.orders")
    update_watermark("orders_load", new_max_updated_at)  # only runs after the write succeeds
except Exception as e:
    log_failure("orders_load", e)  # watermark NOT advanced
```

*Why good:* If the write fails partway, the watermark stays where it was, so the next run safely
reprocesses the same window instead of skipping it. **Transferable pattern:** any state that
"remembers where we left off" must only update after the corresponding write is durably
committed — true for a watermark column, a checkpoint file, or an offset, regardless of
language.

### ❌ Violation Patterns

**1. Plain insert into a rerunnable target**

```sql
INSERT INTO silver.customer
SELECT * FROM staging.customer_updates;
```

```python
updates_df.write.format("delta").mode("append").saveAsTable("silver.customer")
```

*Why bad:* Every rerun of this job for the same batch adds the rows again — row count doubles,
triples, with each retry. **Transferable pattern:** `INSERT`/`append` with no match condition is
never safe for a target that might be rerun, regardless of which API issues the write — this is
the literal "re-run doubles records" failure mode, caught here before it ever runs once.

**2. Watermark advanced before the write it depends on is confirmed**

```sql
UPDATE pipeline_control SET last_watermark = CURRENT_TIMESTAMP();
INSERT INTO bronze.orders SELECT * FROM source.orders WHERE updated_at >= last_watermark;
-- if this insert fails, the watermark already moved
```

```python
update_watermark("orders_load", current_timestamp)  # advanced first
df = spark.sql("SELECT * FROM source.orders WHERE updated_at >= :wm", args={"wm": current_timestamp})
df.write.format("delta").mode("append").saveAsTable("bronze.orders")  # if THIS fails, the window is gone
```

*Why bad:* If the write fails after the watermark already moved, that batch's data is silently
skipped on every future run — not duplicated, but permanently lost, the inverse failure of
Compliant Pattern 3. **Transferable pattern:** state-advancement ordered before the write it
depends on is always a silent-loss risk, the mirror image of doing it correctly.

**3. Staging table reused without being cleared across runs**

```sql
-- staging.customer_updates is never truncated between runs
INSERT INTO staging.customer_updates SELECT * FROM raw_extract;
MERGE INTO silver.customer t USING staging.customer_updates s ON t.customer_id = s.customer_id
WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *;
```

```python
raw_df.write.format("delta").mode("append").saveAsTable("staging.customer_updates")  # never truncated
# the merge then reads staging.customer_updates, which now contains every prior run's rows too
```

*Why bad:* Staging accumulates every previous run's rows alongside the new ones, so the merge
re-processes old data every time — at best wasted compute, at worst stale rows overwriting newer
ones if ordering isn't handled. **Transferable pattern:** any intermediate/staging object that
isn't cleared, truncated, or scoped per-run becomes a second, hidden source of the same
duplication risk Violation Pattern 1 has at the target — the leak just moves one layer upstream.

**Recommendation Templates:**
- Plain insert/append → "Replace INSERT/append with a MERGE keyed on [business key] so reruns
  don't duplicate data."
- Unscoped delete-and-reload → "Scope the delete/overwrite to exactly [partition/window] being
  reprocessed, not the full table."
- Watermark ordering → "Advance the watermark/checkpoint only after the write it depends on is
  confirmed to have succeeded."
- Staging accumulation → "Truncate or uniquely scope [staging object] at the start of each run."

**Default Severity:** Critical, uniformly across every facet — unlike GEN-001, there's no
lower-risk facet here: every violation path above leads to the same core failure (silently wrong
row counts on rerun), which is exactly what Red Flag #7 anchors at Critical.

**Note — pending precision-catch, not yet incorporated above:** where `mergeSchema`/
`overwriteSchema` options appear on a write, confirm they're a deliberate choice tied to a
documented schema-evolution policy, not a default left on that could silently absorb an
unintended structural change as if it were expected. Also: Delta `MERGE INTO` can fail or behave
unexpectedly under concurrent writes — two jobs merging into the same table simultaneously
trigger a concurrent-modification conflict — detection should check whether the
code/orchestration accounts for this (single-writer discipline, retry-on-conflict logic), not
just the merge branch logic in isolation.

**See Also:** CDC-002 (the delete-handling and concurrent-write depth of MERGE specifically) ·
CDC-003 (replay safety for individual redelivered events, vs. this rule's whole-job-rerun safety)

---

## GEN-003 — Incremental Load Logic

**What This Rule Checks:** Watermark column correctness, late-arriving data, time zone
consistency, boundary condition handling (`>` vs `>=`).

**Why It Matters:** An incremental pull that's off by one comparison operator, or that assumes
data always arrives in timestamp order, doesn't fail loudly — it just quietly omits rows forever,
and nobody notices until a downstream total doesn't reconcile months later.

**How to Detect — Primary:** Check the comparison operator used against the watermark column —
strict `>` versus inclusive `>=`. Check whether the pull includes any lookback/overlap margin to
catch records that are written later than their own timestamp suggests. Check whether timestamp
comparisons are performed in a single, explicitly stated time zone.

**How to Detect — Optional Confirmation:** Where a suspected boundary issue exists, a one-time
query comparing `MAX(updated_at)` from the prior run's extract against the next run's `MIN`
would confirm a gap — useful as a spot-check, not the primary detection method.

**Compliant Pattern:** Watermark comparisons use `>=`, paired with downstream deduplication.
Pulls include a deliberate lookback window for late-arriving data. All timestamp comparisons are
normalized to one explicit time zone before filtering.

**Violation Indicators:** Strict `>` on a watermark with no dedup downstream · no lookback
margin on a source known to receive late updates · timestamp comparisons performed without
normalizing time zone first.

### ✅ Compliant Patterns

**1. Inclusive boundary, paired with downstream dedup**

```sql
SELECT * FROM source.orders
WHERE updated_at >= :last_watermark;
-- paired with a ROW_NUMBER() dedup keyed on order_id, ordered by updated_at DESC, before merge
```

```python
df = spark.sql("SELECT * FROM source.orders WHERE updated_at >= :wm", args={"wm": last_watermark})
# paired with a window-function dedup keyed on order_id before the merge step
```

*Why good:* Catches every record at or after the watermark, including any sharing the exact
last-seen timestamp — the inevitable overlap this creates is resolved downstream by dedup, not
silently dropped. **Transferable pattern:** an inclusive boundary paired with downstream dedup is
the only combination that's both complete and non-duplicating, regardless of which language
expresses the comparison.

**2. Late-arriving data handled via a lookback window, not a single cutoff**

```sql
SELECT * FROM source.claims
WHERE updated_at >= :last_watermark - INTERVAL 3 DAYS;
```

```python
lookback_start = last_watermark - timedelta(days=3)
df = spark.sql("SELECT * FROM source.claims WHERE updated_at >= :start", args={"start": lookback_start})
```

*Why good:* Re-pulling a few days behind the watermark catches records that were updated late
but stamped with an earlier timestamp than when they actually arrived. **Transferable pattern:**
any incremental pull that assumes "updated_at always arrives in order" needs an explicit
overlap/lookback margin — the size varies by source, but the principle doesn't.

**3. Time zone explicitly normalized before comparison**

```sql
WHERE updated_at_utc >= CONVERT_TIMEZONE('UTC', :last_watermark);
```

```python
df = df.withColumn("updated_at_utc", F.to_utc_timestamp(F.col("updated_at_local"), "America/Chicago"))
```

*Why good:* Comparisons happen in one consistent zone, so a record near midnight doesn't get
classified into the wrong day depending on which zone its timestamp was written in.
**Transferable pattern:** any timestamp comparison across systems needs an explicit, stated time
zone — implicit "whatever zone this happened to be written in" is the failure mode.

### ❌ Violation Patterns

**1. Strict boundary excludes same-timestamp records**

```sql
WHERE updated_at > last_watermark
```

```python
df = spark.sql("SELECT * FROM source.orders WHERE updated_at > :wm", args={"wm": last_watermark})
```

*Why bad:* Any record sharing the exact same timestamp as the previous run's maximum watermark
value is permanently skipped — not duplicated, lost. **Transferable pattern:** a strict
inequality on a watermark boundary is a silent-loss bug whenever more than one record can share a
timestamp, regardless of the language doing the comparison.

**2. No lookback — trusts `updated_at` to equal true arrival order**

```sql
WHERE updated_at >= last_watermark
-- watermark advances to MAX(updated_at) every run, with no overlap margin
```

```python
new_watermark = df.agg(F.max("updated_at")).collect()[0][0]
# advances the watermark with no lookback margin applied anywhere
```

*Why bad:* A record stamped two days ago but only written to the source today (a common
late-arriving pattern) falls before the watermark and is never picked up. **Transferable
pattern:** trusting a timestamp column to also represent arrival order is an assumption, not a
guarantee — the inverse failure of Compliant Pattern 2, missing data in the other direction.

**3. Comparison performed on raw local timestamps, no normalization**

```sql
WHERE updated_at >= '2024-01-15 00:00:00'
-- source writes in US Central time; pipeline implicitly assumes UTC
```

```python
df = df.filter(F.col("updated_at") >= "2024-01-15")  # no timezone conversion applied anywhere
```

*Why bad:* Records near a day boundary get misclassified depending on which system's clock wrote
the timestamp — the same instant can look like two different calendar days. **Transferable
pattern:** any date/time filter applied without an explicit, stated time zone is implicitly
trusting the source's local clock to match the pipeline's assumption, which usually isn't true.

**Recommendation Templates:**
- Strict boundary → "Change `>` to `>=` on [watermark column], and add deduplication downstream
  to handle the resulting overlap."
- No lookback → "Add a lookback window of [N days] to catch records that arrive later than their
  own timestamp suggests."
- Time zone → "Normalize [timestamp column] to a single explicit time zone (e.g., UTC) before
  any comparison."

**Default Severity:**

| Facet | Severity | Basis |
|---|---|---|
| Boundary condition (`>` vs `>=`) | Critical | Silent, permanent data loss |
| Late-arriving data / no lookback | Critical | Same — silent, permanent data loss |
| Time zone consistency | High | Causes incorrect classification, but more likely to surface during reconciliation than to stay silent forever |

**See Also:** SQL-004 (the same boundary-condition family generalized — applies to any date
filter, not just watermarks) · GEN-002 (idempotency — incremental loads should be paired with
dedup/merge, not run alone)

---

## GEN-004 — Data Quality Checks

**What This Rule Checks:** Null checks, duplicate detection, PK/business key uniqueness,
referential integrity, domain values, date/numeric ranges, schema drift, count reconciliation,
and whether a failure-handling strategy actually exists for each.

**Why It Matters:** A data quality check that exists but has no enforced consequence is
indistinguishable, in practice, from having no check at all — bad data passes through either
way, the only difference is whether anyone could have known.

**How to Detect — Primary:** For each DQ dimension present in the code, check not just whether a
detection query exists, but whether its result triggers an actual consequence — halt, alert,
quarantine, or logged exception. Check whether duplicate/null/domain-violation counts are
captured *before* being filtered or dropped, not just silently removed.

**How to Detect — Optional Confirmation:** The checklist's own duplicate-check pattern
(`GROUP BY ... HAVING COUNT(*) > 1`) is a reasonable spot-check to run against a suspect table —
secondary confirmation only, not the primary review method.

**Compliant Pattern:** Every DQ check has an enforced consequence appropriate to its severity.
Violating rows are captured somewhere inspectable (quarantine, alert payload, log) before being
excluded from the main flow. Schema is compared against an expected baseline before write, not
assumed.

**Violation Indicators:** A check whose result is only printed or logged with nothing reading
it · duplicates or invalid rows silently dropped with no count captured · no schema comparison
before write. *(Maps to Red Flag #6.)*

### ✅ Compliant Patterns

**1. Null check on mandatory fields halts the pipeline on violation**

```sql
SELECT COUNT(*) AS null_violations
FROM silver.customer
WHERE customer_id IS NULL OR email IS NULL;
-- pipeline orchestration halts and alerts if null_violations > 0
```

```python
null_count = df.filter(F.col("customer_id").isNull() | F.col("email").isNull()).count()
if null_count > 0:
    raise PipelineDataQualityError(f"{null_count} rows missing mandatory fields")
```

*Why good:* A violation stops the pipeline before bad data reaches downstream consumers, rather
than letting it flow through silently. **Transferable pattern:** a mandatory-field check needs
an enforced consequence, not just a query that produces a number nobody acts on.

**2. Duplicates quarantined, not silently dropped**

```sql
WITH dupes AS (
  SELECT customer_id, COUNT(*) AS cnt FROM silver.customer GROUP BY customer_id HAVING COUNT(*) > 1
)
INSERT INTO quarantine.customer_duplicates
SELECT c.* FROM silver.customer c JOIN dupes d ON c.customer_id = d.customer_id;
```

```python
dupe_ids = df.groupBy("customer_id").count().filter("count > 1").select("customer_id")
quarantined = df.join(dupe_ids, "customer_id")
quarantined.write.format("delta").mode("append").saveAsTable("quarantine.customer_duplicates")
```

*Why good:* Duplicates are captured and visible for investigation, not silently filtered out and
lost. **Transferable pattern:** a quarantine target makes a DQ failure inspectable after the
fact — true whether the detection query is written in SQL or as a DataFrame groupBy.

**3. Domain values validated against a maintained reference set, with an alert path**

```sql
SELECT order_status, COUNT(*)
FROM silver.orders
WHERE order_status NOT IN (SELECT status_code FROM ref.valid_order_statuses)
GROUP BY order_status;
-- a non-empty result triggers an alert, not a silent pass-through
```

```python
valid_statuses = [row.status_code for row in spark.table("ref.valid_order_statuses").collect()]
invalid = df.filter(~F.col("order_status").isin(valid_statuses))
if invalid.count() > 0:
    alert_team("Unrecognized order_status values found", invalid)
```

*Why good:* New or malformed codes get surfaced immediately instead of silently passing through
as an unrecognized value nobody notices. **Transferable pattern:** domain validation against a
maintained reference set, with an explicit alert path, catches drift early.

### ❌ Violation Patterns

**1. Check exists but its result is never acted on**

```sql
SELECT COUNT(*) FROM silver.customer WHERE customer_id IS NULL;
-- this query lives in a notebook cell, but nothing reads its output or acts on it
```

```python
null_count = df.filter(F.col("customer_id").isNull()).count()
print(f"Null count: {null_count}")  # printed, never checked, never halts anything
```

*Why bad:* A check that only produces a printed number with no enforced consequence is
indistinguishable from having no check at all in practice. **Transferable pattern:** detection
without enforcement isn't a data quality control — it's documentation the team has to remember
to look at.

**2. Duplicates silently dropped with no count captured**

```sql
INSERT INTO silver.customer
SELECT DISTINCT * FROM staging.customer_raw;
-- duplicate volume is never measured before they're dropped
```

```python
df.dropDuplicates(["customer_id"]).write.saveAsTable("silver.customer")
# how many rows were actually dropped is never logged anywhere
```

*Why bad:* If the duplicate volume is unexpectedly high, that's a signal something upstream
broke — but it's invisible because the count was never captured before the drop.
**Transferable pattern:** deduplication without measuring what was removed turns a potential
early-warning signal into a silent no-op, the inverse of Compliant Pattern 2's quarantine trail.

**3. Schema drift passes through unnoticed**

```sql
INSERT INTO silver.orders
SELECT * FROM staging.orders;
-- staging.orders gained a new column last week; it's now silently included with no review
```

```python
df = spark.table("staging.orders")
df.write.mode("append").saveAsTable("silver.orders")
# no schema comparison against the expected/prior schema anywhere in the pipeline
```

*Why bad:* A structural change at the source flows straight through to Silver with nobody aware
it happened — by the time it's noticed, it may have been silently shaping output for weeks.
**Transferable pattern:** any pipeline that writes without comparing incoming schema against an
expected baseline will absorb drift invisibly, regardless of which API performs the write.

**Recommendation Templates:**
- Detection without enforcement → "Add an enforced consequence (halt/alert/quarantine) when
  [check] fails — a result nobody reads isn't a control."
- Silent drop → "Capture and log the count of rows removed by [dedup/filter] before they're
  excluded, so volume spikes are visible."
- Schema drift → "Add a schema comparison against the expected baseline before [write step]."

**Default Severity:** High, uniformly — matches Red Flag #6's anchor directly; no facet here
stood out as clearly lower-risk the way GEN-001's comment-quality facet did, so this one stays
uniform rather than being split.

**Note — pending precision-catch, not yet incorporated above:** where null/domain-value rules
are currently enforced only at the query level, consider whether a DDL-level `NOT NULL`/`CHECK`
constraint on the table itself would enforce the same rule more durably — a consideration for the
reviewer to raise, not a required fix in every case.

**See Also:** SLV-003 (the Silver-specific, stronger version of these same checks) · BRZ-003
(schema drift specifically, at the point of ingestion)

---

## GEN-005 — Error Handling & Observability

**What This Rule Checks:** Standard logging (start/end time, source/target/insert/update/delete/
rejected counts, batch or run ID, error message, failed step name) and the presence of required
operational metadata columns.

**Why It Matters:** Without structured run-level logging, every failure investigation starts
from zero — someone has to reconstruct what happened, when, and with what volumes, instead of
just querying a log table that already has the answer.

**How to Detect — Primary:** Check whether run metadata is written to a durable, queryable
location (a control table), not just printed to console or left as an ephemeral job-status flag.
Check whether failure handling captures the specific error message and which step failed, not
just a generic failure signal. Check whether audit columns (pipeline_run_id, batch_id,
source_system, ingestion_timestamp, processed_timestamp, created_by, updated_by) are populated
on write.

**How to Detect — Optional Confirmation:** None — log presence and audit-column population are
both verifiable directly from the code.

**Compliant Pattern:** Run metadata lands in a control table with volumes and timing. Failures
are caught with the specific error and failed step captured before the job exits. Every write
carries the standard audit columns.

**Violation Indicators:** Generic job-failure notification with no detail · a logged status
with no volume counts · writes with no audit columns at all. *(Maps to Red Flag #5.)*

### ✅ Compliant Patterns

**1. Structured run-level logging to a control table**

```sql
INSERT INTO ops.pipeline_run_log (pipeline_name, batch_id, start_time, end_time, source_count, target_count, status)
VALUES ('orders_load', :batch_id, :start_ts, CURRENT_TIMESTAMP(), :src_cnt, :tgt_cnt, 'SUCCESS');
```

```python
log_run(pipeline_name="orders_load", batch_id=batch_id, start_time=start_ts,
        end_time=datetime.now(), source_count=src_cnt, target_count=tgt_cnt, status="SUCCESS")
```

*Why good:* Every run leaves a queryable record of what happened, when, and with what volumes —
debugging a bad run doesn't depend on someone having been watching the console at the time.
**Transferable pattern:** run metadata belongs in a durable, queryable store, not just transient
console output, regardless of which language produced it.

**2. Failure handling captures the specific error and step**

```text
-- Databricks Job task with an "on failure" alert configured to capture task_name and error_message
```

```python
try:
    process_batch(batch_id)
except Exception as e:
    log_failure(pipeline_name="orders_load", batch_id=batch_id, error_message=str(e), failed_step="process_batch")
    raise
```

*Why good:* The specific failure and which step it happened in are captured before the job dies,
so the next person doesn't have to reconstruct what happened from a generic stack trace alone.
**Transferable pattern:** capturing *what* failed and *where*, not just *that* something failed,
is the difference between a fast fix and a long investigation — true whether failure handling is
expressed in PySpark's `try/except` or a job orchestrator's failure hooks around a SQL task.

**3. Audit columns populated consistently on every write**

```sql
INSERT INTO silver.customer (customer_id, name, ingestion_timestamp, batch_id, created_by)
SELECT customer_id, name, CURRENT_TIMESTAMP(), :batch_id, CURRENT_USER()
FROM staging.customer;
```

```python
df = (df.withColumn("ingestion_timestamp", F.current_timestamp())
        .withColumn("batch_id", F.lit(batch_id))
        .withColumn("created_by", F.lit(current_user)))
```

*Why good:* Every row carries enough context to trace exactly which run produced it, without
needing the run log at all for row-level investigation. **Transferable pattern:** audit columns
populated at write time, in every layer, give row-level lineage for free.

### ❌ Violation Patterns

**1. Generic failure notification with no detail**

```text
Job "orders_load" failed.
-- that's the entire notification; no step name, no error message, no row counts
```

```python
process_batch(batch_id)  # no try/except at all — an exception here just kills the job with a raw stack trace
```

*Why bad:* Someone has to open logs and reconstruct what failed and where from scratch, every
single time. **Transferable pattern:** an unhandled exception, or a job orchestrator with no
custom failure detail, gives a true/false signal — failed or not — when what, where, and why is
actually needed.

**2. Logging exists but captures status only, not volumes**

```sql
INSERT INTO ops.pipeline_run_log (pipeline_name, status) VALUES ('orders_load', 'SUCCESS');
-- no source_count, target_count, or rejected_count anywhere
```

```python
log_run(pipeline_name="orders_load", status="SUCCESS")  # same gap
```

*Why bad:* A run can report "SUCCESS" while having silently processed zero rows or a fraction of
the expected volume — the log can't tell the difference. **Transferable pattern:** a status flag
without volume counts can't distinguish "worked correctly" from "ran without crashing while doing
far less than expected."

**3. No audit columns — row-level lineage doesn't exist**

```sql
INSERT INTO silver.customer (customer_id, name)
SELECT customer_id, name FROM staging.customer;
```

```python
df.select("customer_id", "name").write.saveAsTable("silver.customer")
```

*Why bad:* If a bad row turns up downstream, there's no way to tell which run produced it, when,
or from what batch — investigation has to start from nothing. **Transferable pattern:** omitting
audit columns at write time isn't a missing nice-to-have, it's the permanent loss of row-level
traceability — the inverse of Compliant Pattern 3.

**Recommendation Templates:**
- No structured logging → "Add run-level logging to a control table capturing start/end time and
  source/target counts, not just console output."
- Generic failure handling → "Capture the specific error message and failed step name before the
  job exits, not just a pass/fail signal."
- Missing audit columns → "Add [pipeline_run_id/batch_id/ingestion_timestamp/etc.] to every
  write in this pipeline."

**Default Severity:** High, uniformly — matches Red Flag #5's anchor; observability gaps
consistently delay detection and diagnosis of a real problem rather than directly causing one,
which is the High tier's definition.

**See Also:** BRZ-002 (the Bronze-specific version of audit-column capture) · OPS-004
(whether anyone is actually notified based on these logs, vs. this rule's "does the code produce
the right signals")

---

## GEN-006 — Performance & Scalability

**What This Rule Checks:** Full table scan avoidance, filter pushdown, partition pruning, join
optimization including skewed-join identification, `SELECT *` avoidance, deliberate
repartition/coalesce use, caching only on reused intermediates, window functions not overused on
large unpartitioned data, incremental preferred over full refresh; for Spark/Databricks
specifically — small-file avoidance, sensible partitioning, Z-order/clustering, efficient merge
conditions, and intentional (not accidental) broadcast joins.

**Why It Matters:** None of these issues break correctness today — the output is still right —
but each one makes the job slower and more expensive as data volume grows, until eventually one
of them turns "this runs in 10 minutes" into "this times out."

**How to Detect — Primary:** Check whether filters are applied before joins, not after. Check
whether a small lookup table joined against a large table uses an explicit broadcast hint rather
than hoping the optimizer infers it. Check whether the load is incremental where it could be,
versus recomputing full history every run. Check whether window functions on large datasets
specify a partition column.

**How to Detect — Optional Confirmation:** Where a performance concern is suspected, comparing
job runtime/row-count trends over recent runs is a reasonable secondary confirmation — not the
primary review method.

**Compliant Pattern:** Filters pushed down before joins. Broadcast hints used deliberately on
genuinely small dimensions. Incremental processing paired with deliberate file layout
(Z-order/clustering). Window functions partitioned appropriately for dataset size.

**Violation Indicators:** `SELECT *` carried through multiple pipeline stages · full
recomputation every run with no incremental logic · an unpartitioned window function over a
large table. *(Maps to Red Flags #1 and #8.)*

### ✅ Compliant Patterns

**1. Filter pushed down before the join**

```sql
SELECT o.order_id, c.customer_name
FROM (SELECT * FROM orders WHERE order_date >= '2024-01-01') o
JOIN customers c ON o.customer_id = c.customer_id;
```

```python
filtered_orders = orders_df.filter(F.col("order_date") >= "2024-01-01")
result = filtered_orders.join(customers_df, "customer_id")
```

*Why good:* Filtering before the join means the join only ever processes the rows that matter,
not the entire table. **Transferable pattern:** apply restrictive filters as early as possible
in the query/transformation chain — every engine's optimizer benefits, but an explicit early
filter doesn't depend on the optimizer catching it.

**2. Deliberate broadcast on a genuinely small dimension**

```sql
SELECT /*+ BROADCAST(d) */ f.*, d.region_name
FROM fact_sales f JOIN dim_region d ON f.region_id = d.region_id;
```

```python
from pyspark.sql.functions import broadcast
result = fact_sales_df.join(broadcast(dim_region_df), "region_id")
```

*Why good:* A small lookup table broadcast to every executor avoids an expensive shuffle join
entirely. **Transferable pattern:** when one side of a join is small enough to fit in memory on
every node, making that explicit rather than hoping the optimizer infers it is a deliberate,
predictable performance choice.

**3. Incremental processing paired with deliberate file layout**

```sql
MERGE INTO gold.daily_summary t USING staging.daily_delta s ON t.summary_date = s.summary_date
WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *;
OPTIMIZE gold.daily_summary ZORDER BY (summary_date);
```

```python
delta_table.alias("t").merge(staging_delta_df.alias("s"), "t.summary_date = s.summary_date") \
    .whenMatchedUpdateAll().whenNotMatchedInsertAll().execute()
spark.sql("OPTIMIZE gold.daily_summary ZORDER BY (summary_date)")
```

*Why good:* Only the changed dates are processed each run, and Z-ordering keeps the most
commonly filtered column physically co-located for faster reads. **Transferable pattern:**
incremental processing paired with deliberate file layout compounds — neither alone is as
effective as both together, regardless of which API triggers the optimize.

### ❌ Violation Patterns

**1. `SELECT *` carried through a multi-stage pipeline**

```sql
CREATE OR REPLACE TABLE gold.customer_360 AS
SELECT * FROM silver.customer c JOIN silver.orders o ON c.customer_id = o.customer_id;
```

```python
result = customer_df.join(orders_df, "customer_id")  # no .select() narrowing columns anywhere
```

*Why bad:* Every column from both wide tables gets carried through the join and persisted, even
columns nothing downstream ever uses — wasted I/O and storage that compounds at scale.
**Transferable pattern:** an unbounded column projection is the same waste whether it's written
as `SELECT *` or simply omitting a `.select()` call after a join.

**2. Full table refresh on every run with no incremental logic**

```sql
CREATE OR REPLACE TABLE gold.daily_summary AS
SELECT summary_date, SUM(amount) FROM silver.transactions GROUP BY summary_date;
-- recomputes every historical date, every single run, regardless of what actually changed
```

```python
result = spark.table("silver.transactions").groupBy("summary_date").agg(F.sum("amount"))
result.write.mode("overwrite").saveAsTable("gold.daily_summary")
```

*Why bad:* As the source table grows, this job's runtime grows with it indefinitely, even though
only the most recent date's data actually changed since yesterday. **Transferable pattern:**
recomputing the entire history every run when only a bounded recent window has changed is the
inverse of Compliant Pattern 3's incremental approach — and the gap only gets more expensive over
time.

**3. Unpartitioned window function over a large dataset**

```sql
SELECT *, ROW_NUMBER() OVER (ORDER BY updated_at DESC) AS rn
FROM silver.transactions;  -- billions of rows, single unpartitioned window
```

```python
w = Window.orderBy(F.col("updated_at").desc())  # no partitionBy at all
df.withColumn("rn", F.row_number().over(w))
```

*Why bad:* An unpartitioned window function over a large dataset forces all the data into a
single partition for ordering, which can stall or exhaust memory on a large enough table.
**Transferable pattern:** any window function on a sizeable dataset needs a partition clause that
actually divides the work — without it, "ranking within a table" silently becomes "ranking the
entire table as one block."

**4. Z-ORDER applied to a table using Liquid Clustering — strategy conflict**

```sql
OPTIMIZE gold.fact_sales ZORDER BY (sale_date, region_id);
-- fact_sales was created with CLUSTER BY (sale_date, region_id)
-- Z-ORDER and Liquid Clustering are mutually exclusive maintenance strategies
```

```python
spark.sql("OPTIMIZE gold.fact_sales ZORDER BY (sale_date, region_id)")
# same conflict in PySpark — OPTIMIZE ZORDER on a Liquid Clustered table
# may partially work but produces inconsistent file layout and wasted compute
```

*Why bad:* Liquid Clustering and Z-ORDER are competing maintenance strategies — running
`OPTIMIZE ZORDER` on a Liquid Clustered table produces a mixed, inconsistent file layout and
wastes compute without achieving either strategy's optimization goals.
**Transferable pattern:** check the table's DDL (`DESCRIBE EXTENDED`) before writing any
`OPTIMIZE` statement — tables with `CLUSTER BY` should use `OPTIMIZE` without `ZORDER`;
tables with `ZORDER` should not have a `CLUSTER BY` clause.

**5. No layout strategy on a new large Gold or Fact table**

```sql
CREATE TABLE gold.fact_sales (
  sale_id STRING, customer_key STRING, sale_date DATE, sale_amount DECIMAL(18,2)
) USING DELTA;
-- no CLUSTER BY, no PARTITIONED BY, no planned ZORDER — left to defaults
```

```python
df.write.format("delta").saveAsTable("gold.fact_sales")
# no partition strategy, no clustering — full scans on every filter
```

*Why bad:* A Gold or Fact table without any layout strategy will full-scan on every filter
as it grows, and retroactively adding clustering or partitioning requires a full table rewrite.
**Transferable pattern:** the time to decide partitioning or clustering strategy is at table
creation, not after 100M rows have landed — for any table expected to grow beyond a few GBs,
a documented layout strategy is a required design decision.

**6. Missing `EXPLAIN` review before a complex or expensive production query**

```sql
-- Complex multi-join aggregation pushed to production without EXPLAIN review
-- actual query plan unknown: broadcast join assumption may be wrong, causing OOM
INSERT INTO gold.customer_summary
SELECT c.region, p.product_category, SUM(f.sale_amount)
FROM silver.fact_sales f
JOIN gold.dim_customer c ON f.customer_key = c.customer_key
JOIN gold.dim_product p ON f.product_key = p.product_key
GROUP BY c.region, p.product_category;
```

```python
# EXPLAIN check — run this before the INSERT in a review or staging run
spark.sql("""EXPLAIN FORMATTED
    SELECT c.region, p.product_category, SUM(f.sale_amount)
    FROM silver.fact_sales f
    JOIN gold.dim_customer c ON f.customer_key = c.customer_key
    JOIN gold.dim_product p ON f.product_key = p.product_key
    GROUP BY c.region, p.product_category""").show(truncate=False)
```

*Why bad:* A complex join plan that assumes broadcast for a dimension table may actually
trigger a sort-merge join on the full fact table if the optimizer misjudges sizes — the
query runs to completion but takes 10× longer than expected with no warning.
**Transferable pattern:** any multi-table join that's either production-critical or joining
tables over 1GB should have an `EXPLAIN` reviewed in staging before first production
execution — the plan reveals optimizer assumptions that can be corrected cheaply before
they become an incident.

**Recommendation Templates:**
- `SELECT *` → "Replace `SELECT *`/unfiltered `.select()` with only the columns this stage
  actually needs downstream."
- Full refresh → "Convert [table] to an incremental load keyed on [date/business key], rather
  than recomputing full history every run."
- Unpartitioned window → "Add a `PARTITION BY`/`partitionBy` clause to [window function] scoped
  to [logical grouping] before this runs against full volume."
- Z-ORDER on Liquid Clustered table → "Remove `ZORDER BY` — this table uses Liquid Clustering
  (`CLUSTER BY`); run `OPTIMIZE` without `ZORDER` instead."
- No layout strategy → "Define a partitioning or clustering strategy for [table] at creation —
  use `CLUSTER BY` for Liquid Clustering or `PARTITIONED BY` for range-based partitioning."
- Missing EXPLAIN → "Run `EXPLAIN FORMATTED` on this query in staging before production
  promotion — confirm join strategies and broadcast assumptions are correct."

**Default Severity:** Medium, uniformly — matches Red Flags #1 and #8's anchors; this category
is about efficiency and scalability headroom, not correctness, which is the Medium tier's
definition even where a specific instance (e.g., a job that now times out) could feel more
urgent in practice.

**See Also:** GEN-003 (incremental load logic itself, vs. this rule's "is incremental preferred
over full refresh as a performance choice") · MART-002 (the same performance principles applied
specifically to mart views)

---

## GEN-007 — Column-Level Documentation at Table Definition

**What This Rule Checks:** Column comments present at `CREATE TABLE`/Unity Catalog level —
`DESCRIBE EXTENDED` shows non-null, meaningful comments on business-relevant columns.

*This rule is not sourced from the checklist — it's a confirmed gap found during this skill's
own design, extending GEN-001's "explain why, not what" principle from code comments to
persistent table metadata.*

**Why It Matters:** A column comment is the only documentation visible to someone querying the
table directly, who may never see — or need to see — the code that built it. Without it,
understanding a derived column means finding and reading that code from scratch every time.

**How to Detect — Primary:** Check whether `CREATE TABLE`/`ALTER TABLE ... COMMENT` statements
exist for business-relevant and derived columns. Check whether existing comments restate the
column name versus adding information not already obvious from it. Check whether comments are
updated as part of the same change that altered the underlying logic, not left stale.

**How to Detect — Optional Confirmation:** A direct `DESCRIBE EXTENDED` or
`information_schema.columns` query against the live table confirms current comment state — a
reasonable secondary check, since comment presence is also fully visible from the DDL itself.

**Compliant Pattern:** Business-relevant and derived columns carry comments explaining
construction logic or business meaning not obvious from the name. Comments are part of the same
change process as the logic they describe.

**Violation Indicators:** `DESCRIBE EXTENDED` returns no comments at all · a comment that just
restates the column name · a comment describing logic that no longer matches the current
transformation.

### ✅ Compliant Patterns

**1. Comment present and informative on a straightforward column**

```sql
CREATE TABLE gold.dim_customer (
  customer_key BIGINT COMMENT 'Surrogate key, stable, never reused',
  customer_id STRING COMMENT 'Natural/business key from source system',
  lifetime_value DECIMAL(18,2) COMMENT 'Sum of all paid invoices, excluding refunds'
);
```

```python
spark.sql("""
  ALTER TABLE gold.dim_customer
  ALTER COLUMN lifetime_value COMMENT 'Sum of all paid invoices, excluding refunds'
""")
```

*Why good:* Anyone running `DESCRIBE EXTENDED` immediately sees what `lifetime_value` actually
means without having to find and read the transformation code that built it. **Transferable
pattern:** comments belong on the table object itself, not only in code — that's the only place
they're visible to someone querying the table directly, regardless of which tool wrote the
column.

**2. Comment captures non-obvious business rules, not just a restated name**

```sql
days_since_resolve INT COMMENT 'NULL until resolved; DATEDIFF(today, resolve_date) once
resolved; counted as 0 in aggregates'
```

```python
spark.sql("ALTER TABLE gold.fact_claim ALTER COLUMN days_since_resolve COMMENT "
          "'NULL until resolved; DATEDIFF(today, resolve_date) once resolved; "
          "counted as 0 in aggregates'")
```

*Why good:* The comment captures the NULL-handling rule and the zero-substitution-in-aggregates
rule — both things a column name alone could never convey. **Transferable pattern:** column
comments earn their value most on derived/computed columns whose name doesn't fully describe
their construction logic — the same discipline as GEN-001's "explain why, not what."

**3. Comments updated as part of the same change that alters the logic**

```sql
ALTER TABLE gold.fact_claim ALTER COLUMN claim_status
COMMENT 'Updated 2024-03: now includes "PENDING_REVIEW" status';
```

```python
# same ALTER statement executed from within a version-controlled migration notebook,
# alongside the logic change it documents
spark.sql("ALTER TABLE gold.fact_claim ALTER COLUMN claim_status COMMENT "
          "'Updated 2024-03: now includes \"PENDING_REVIEW\" status'")
```

*Why good:* The comment stays accurate as the column's meaning evolves, rather than describing a
definition that was true a year ago. **Transferable pattern:** a comment is only trustworthy if
it's part of the same change process as the logic it describes.

### ❌ Violation Patterns

**1. No comments at all**

```sql
CREATE TABLE gold.dim_customer (
  customer_key BIGINT,
  customer_id STRING,
  lifetime_value DECIMAL(18,2)
);
```

```python
df.write.format("delta").saveAsTable("gold.dim_customer")  # no comments ever applied
```

*Why bad:* Anyone exploring this table cold has to go find and read the build code to understand
what `lifetime_value` actually includes or excludes. **Transferable pattern:** a table with zero
column documentation pushes the entire burden of understanding onto whoever finds the code — the
same cost GEN-001 flags for undocumented business-rule filters, at the table-metadata layer
instead.

**2. Comment restates the column name, adds nothing**

```sql
lifetime_value DECIMAL(18,2) COMMENT 'lifetime value'
```

```python
spark.sql("ALTER TABLE gold.dim_customer ALTER COLUMN lifetime_value COMMENT 'lifetime value'")
```

*Why bad:* This comment is present but tells the reader nothing they couldn't already guess from
the column name itself — it satisfies a "has a comment?" check while providing zero actual
documentation. **Transferable pattern:** a present-but-empty comment is the metadata-layer
version of GEN-001's "select all columns" comment — passes a naive presence check, fails the
actual purpose.

**3. Comment goes stale after a logic change**

```sql
-- comment still says "active customers only" months after the filter logic changed to
-- include pending customers too
status STRING COMMENT 'Active customers only'
```

```python
# the ALTER COMMENT step was simply forgotten when the underlying transformation logic changed
```

*Why bad:* A stale comment is worse than no comment — it actively misleads whoever trusts it,
rather than just leaving a gap. **Transferable pattern:** documentation that isn't updated
alongside the logic it describes becomes a liability, not a neutral absence — the inverse of
Compliant Pattern 3's maintained-comment discipline.

**Recommendation Templates:**
- No comments → "Add `COMMENT` to [column] explaining its business meaning or construction
  logic, not just its name."
- Restated name → "Replace this comment with one that adds information beyond the column name
  itself."
- Stale comment → "Update the comment on [column] to reflect the current logic — it currently
  describes a prior version."

**Default Severity:** Low — missing or stale column documentation doesn't cause incorrect
output or data loss; it's a pure maintainability/discoverability gap, which is exactly what the
Low tier is for.

**See Also:** GEN-001 (the same "why, not what" discipline applied to code comments instead of
table metadata) · GLD-001 (business-definition documentation specifically for Gold-layer metrics)

---

## Rule Recap

- **GEN-001** — Code Readability & Maintainability
- **GEN-002** — Idempotency / Rerun Safety
- **GEN-003** — Incremental Load Logic
- **GEN-004** — Data Quality Checks
- **GEN-005** — Error Handling & Observability
- **GEN-006** — Performance & Scalability
- **GEN-007** — Column-Level Documentation at Table Definition
