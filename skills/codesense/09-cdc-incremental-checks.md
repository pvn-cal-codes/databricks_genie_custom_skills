# CDC / Incremental Pipeline Checks

CDC and incremental pipelines keep downstream tables in sync with source systems as they
change. These checks verify that change events are captured in the right order, MERGE branches
handle every event type (including deletes), batches are safe to replay, and schema drift
mid-stream is detected and managed — not silently absorbed or silently broken.

## Table of Contents

- [CDC-001 — Change Capture Mechanism & Sequencing Reliability](#cdc-001--change-capture-mechanism--sequencing-reliability)
- [CDC-002 — Merge Branch & Delete-Strategy Completeness](#cdc-002--merge-branch--delete-strategy-completeness)
- [CDC-003 — Ordering and Replay Safety](#cdc-003--ordering-and-replay-safety)
- [CDC-004 — Schema Drift Mid-Stream](#cdc-004--schema-drift-mid-stream)
- [Rule Recap](#rule-recap)

---

## CDC-001 — Change Capture Mechanism & Sequencing Reliability

**What This Rule Checks:** The change capture source is reliable and ordered; sequence/LSN
columns are used to determine order; late-arriving events are handled; deduplication within a
batch is present before any merge step.

**Why It Matters:** A CDC pipeline that applies events out of order, or applies the same event
twice, produces a target state that may never match the source — silently, and without an
error.

**How to Detect — Primary:** Check whether event ordering uses a source-provided sequence
column (LSN, CDC sequence, monotonic timestamp) rather than ingestion timestamp. Check whether
the pipeline deduplicates within the current batch before the merge — multiple events for the
same key in one batch must be collapsed to the last state before a MERGE runs.

**How to Detect — Optional Confirmation:** None — sequencing logic is directly visible in code.

**Compliant Pattern:** Events ordered by source sequence column, not ingestion time. Intra-batch
dedup applied before MERGE. Sequence column selected into the target for auditing.

**Violation Indicators:** Events ordered by `ingestion_timestamp` (which reflects arrival, not
event order) · no dedup step before a MERGE where the source can deliver multiple events per
key per batch.

### ✅ Compliant Patterns

**1. Events ordered by source sequence column, not ingestion time**

```sql
SELECT * FROM (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY record_key ORDER BY lsn DESC) AS rn
  FROM bronze.cdc_events_raw
  WHERE batch_id = :current_batch
) WHERE rn = 1;
-- LSN (Log Sequence Number) is the source's definitive event order
```

```python
w = Window.partitionBy("record_key").orderBy(F.col("lsn").desc())
latest_per_key = (raw_cdc_df
    .withColumn("rn", F.row_number().over(w))
    .filter(F.col("rn") == 1))
```

*Why good:* LSN is assigned by the source database and is monotonically increasing by event
time — it's the authoritative sequence, independent of when the event arrived or when it was
ingested. **Transferable pattern:** ingestion timestamp reflects arrival order at the CDC
collector, not the order the events happened at the source — any sequence-based logic must use
the source's native ordering column.

**2. Intra-batch dedup before MERGE — collapses multiple events per key**

```sql
-- Multiple UPDATE events for the same customer_id in one batch?
-- Take only the latest (by LSN) before MERGE runs.
WITH latest_per_key AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY lsn DESC) AS rn
  FROM staging.cdc_customer WHERE batch_id = :batch
)
SELECT * FROM latest_per_key WHERE rn = 1;
-- then MERGE this result into silver.customer
```

```python
w = Window.partitionBy("customer_id").orderBy(F.col("lsn").desc())
deduped_df = (batch_df
    .withColumn("rn", F.row_number().over(w))
    .filter(F.col("rn") == 1)
    .drop("rn"))
# MERGE deduped_df into silver.customer
```

*Why good:* If a customer was updated three times in the same batch, the MERGE sees only the
final state — no intermediate states are applied, and the MERGE can't fail due to multiple
source rows matching one target key. **Transferable pattern:** intra-batch dedup is a required
step before any CDC MERGE — Delta MERGE with multiple source rows per key is either an error or
produces a non-deterministic result depending on execution order.

**3. Source sequence column retained in target for auditability**

```sql
MERGE INTO silver.customer t USING (
  SELECT customer_id, name, email, lsn AS source_lsn, 'UPDATE' AS cdc_op
  FROM staging.cdc_customer_deduped
) s ON t.customer_id = s.customer_id
WHEN MATCHED THEN UPDATE SET t.name = s.name, t.email = s.email,
  t.source_lsn = s.source_lsn, t.cdc_processed_at = CURRENT_TIMESTAMP();
```

```python
(silver_table.alias("t")
    .merge(deduped_df.alias("s"), "t.customer_id = s.customer_id")
    .whenMatchedUpdate(set={
        "name": "s.name", "email": "s.email",
        "source_lsn": "s.source_lsn",
        "cdc_processed_at": "current_timestamp()"
    }).execute())
```

*Why good:* `source_lsn` travels with the record to the target — any reprocessing scenario can
determine whether a given event has already been applied or not. **Transferable pattern:**
retaining the source sequence column on the target record is cheap and provides the ability to
verify or replay without re-reading the full source history.

### ❌ Violation Patterns

**1. Events ordered by ingestion timestamp — reflects arrival, not event time**

```sql
SELECT *, ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY ingestion_timestamp DESC) AS rn
FROM bronze.cdc_events WHERE batch_id = :batch;
-- ingestion_timestamp is when the event arrived at Bronze, not when it happened at source
```

```python
w = Window.partitionBy("customer_id").orderBy(F.col("ingestion_timestamp").desc())
# ingestion_timestamp can differ from event time — late-arriving events get wrong ordering
```

*Why bad:* An event that arrived 10 minutes late but happened first gets ordered as "most recent"
because its ingestion timestamp is higher. **Transferable pattern:** ingestion timestamp is an
audit column, not a sequence column — using it for CDC ordering conflates "when we processed it"
with "when it happened."

**2. MERGE run without intra-batch dedup — multiple source rows per key**

```sql
MERGE INTO silver.customer t USING staging.cdc_customer_batch s ON t.customer_id = s.customer_id
WHEN MATCHED THEN UPDATE SET *;
-- if staging.cdc_customer_batch has two UPDATE events for the same customer_id,
-- Delta MERGE will either fail with a non-determinism error or apply both
```

```python
(silver_table.alias("t")
    .merge(raw_batch_df.alias("s"), "t.customer_id = s.customer_id")
    .whenMatchedUpdateAll().execute())
# raw_batch_df may have multiple rows per customer_id — undefined which one wins
```

*Why bad:* Delta MERGE with multiple source rows matching one target key raises a
`UnsupportedOperationException` or applies in non-deterministic order.
**Transferable pattern:** dedup before MERGE is not optional in CDC — it's the required step that
makes the source-set uniquely keyed before the MERGE runs.

**3. No LSN or sequence column in the pipeline — no way to determine event order**

```sql
CREATE TABLE bronze.cdc_events AS
SELECT customer_id, name, email, cdc_operation, CURRENT_TIMESTAMP() AS arrival_time
FROM source_cdc_stream;
-- source LSN or sequence column never captured
```

*Why bad:* Without a source-provided sequence column, there's no way to establish which event
happened first — late-arriving events can silently overwrite more recent ones.
**Transferable pattern:** any CDC pipeline that doesn't capture the source's native sequence
column can't guarantee event ordering — especially dangerous for high-frequency update sources.

**Recommendation Templates:**
- Ordering by ingestion time → "Replace `ingestion_timestamp` ordering with the source's native
  sequence column (LSN, CDC sequence number) for correct event ordering."
- No pre-MERGE dedup → "Add an intra-batch dedup step (ROW_NUMBER by source key, ORDER BY LSN
  DESC) before the MERGE — multiple source rows per key cause non-deterministic MERGE behavior."
- No sequence column → "Add [LSN/sequence column] to the Bronze capture schema so event order
  is recoverable."

**Default Severity:** Critical, uniform — incorrect event ordering or missing dedup produces a
target state that never matches the source.

**See Also:** CDC-002 (MERGE branch completeness — depends on a correctly deduped source) ·
CDC-003 (replay safety — depends on correct sequencing being preserved)

---

## CDC-002 — Merge Branch & Delete-Strategy Completeness

**What This Rule Checks:** All three CDC operation types handled (INSERT, UPDATE, DELETE);
soft vs. hard delete strategy is documented and consistent; hard deletes correctly implemented.

**Two precision catches incorporated into this rule:**

**Precision catch 1 — Pre-MERGE dedup required:** Multiple source rows for the same key in one
batch (common in high-frequency CDC sources) must be deduplicated to the final state before
MERGE runs. Delta's MERGE raises `UnsupportedOperationException` when multiple source rows
match one target row. This is CDC-001's dedup step, but confirmed here as a prerequisite for any
MERGE to work correctly.

**Precision catch 2 — Concurrent-write conflict handling:** Two jobs merging into the same Delta
table simultaneously trigger a concurrent-modification conflict. The pipeline's orchestration
must enforce single-writer discipline (only one job writes to this table at a time) OR handle
the `ConcurrentModificationException` with a retry-with-backoff strategy.

**Why It Matters:** A CDC pipeline that handles INSERTs and UPDATEs but silently ignores DELETEs
will retain every deleted record in the target — it drifts from the source irreversibly with
every delete event.

**How to Detect — Primary:** Check whether the MERGE statement has a WHEN NOT MATCHED BY SOURCE
(or equivalent delete handling) branch. Check whether the delete strategy is documented as
soft (flag a column) or hard (remove the row). Check orchestration for single-writer discipline
or retry logic on concurrent writes.

**How to Detect — Optional Confirmation:** `SELECT COUNT(*) FROM source WHERE status = 'DELETED'`
vs. target row count is a useful secondary check for soft-delete implementations.

**Compliant Pattern:** MERGE handles INSERT, UPDATE, and DELETE. Delete strategy documented.
Single-writer enforced at orchestration OR retry on concurrent-modification error present.

**Violation Indicators:** MERGE with only WHEN MATCHED / WHEN NOT MATCHED — no delete branch ·
no documentation of delete strategy. *(Maps to Red Flag #16.)*

### ✅ Compliant Patterns

**1. MERGE with all three operation branches — hard delete**

```sql
MERGE INTO silver.customer t USING staging.cdc_customer_deduped s
ON t.customer_id = s.customer_id
WHEN MATCHED AND s.cdc_op = 'DELETE' THEN DELETE
WHEN MATCHED AND s.cdc_op IN ('INSERT', 'UPDATE') THEN UPDATE SET *
WHEN NOT MATCHED AND s.cdc_op != 'DELETE' THEN INSERT *;
-- all three CDC operation types handled
```

```python
(silver_table.alias("t")
    .merge(deduped_df.alias("s"), "t.customer_id = s.customer_id")
    .whenMatchedDelete(condition="s.cdc_op = 'DELETE'")
    .whenMatchedUpdateAll(condition="s.cdc_op != 'DELETE'")
    .whenNotMatchedInsertAll(condition="s.cdc_op != 'DELETE'")
    .execute())
```

*Why good:* All three CDC operation types have explicit branches — a deleted source record is
actually removed from the target. **Transferable pattern:** a MERGE without a delete branch is
a one-way sync that only ever adds/updates, never removes — the target will diverge from the
source on every delete event.

**2. Soft-delete strategy — documented and consistent**

```sql
-- Soft-delete strategy: source deletes are marked with is_deleted=TRUE, not physically removed.
-- Reason: downstream consumers need access to deleted records for audit and retrospective analysis.
MERGE INTO silver.customer t USING staging.cdc_customer_deduped s
ON t.customer_id = s.customer_id
WHEN MATCHED AND s.cdc_op = 'DELETE' THEN UPDATE SET t.is_deleted = TRUE, t.deleted_at = CURRENT_TIMESTAMP()
WHEN MATCHED AND s.cdc_op IN ('INSERT', 'UPDATE') THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;
```

```python
# Soft-delete: is_deleted flag, not physical removal. Documented: audit requirements.
(silver_table.alias("t")
    .merge(deduped_df.alias("s"), "t.customer_id = s.customer_id")
    .whenMatchedUpdate(condition="s.cdc_op = 'DELETE'",
                       set={"is_deleted": "true", "deleted_at": "current_timestamp()"})
    .whenMatchedUpdateAll(condition="s.cdc_op != 'DELETE'")
    .whenNotMatchedInsertAll()
    .execute())
```

*Why good:* Soft-delete is an intentional design choice documented with a business reason —
not a missing delete branch that looks like oversight. **Transferable pattern:** soft-delete and
hard-delete are both valid strategies; what makes either correct is that it's documented,
consistent, and the business requirement it satisfies is stated.

**3. Concurrent-write protection via single-writer orchestration**

```python
# Orchestration: DAG enforces that only one CDC job writes to silver.customer at a time.
# Task dependency: cdc_customer_load cannot start until prior run is complete.
# If concurrent conflict does occur: retry with exponential backoff.
try:
    (silver_table.merge(deduped_df, condition).execute())
except Exception as e:
    if "ConcurrentModificationException" in str(e):
        time.sleep(backoff_seconds)
        retry_merge(silver_table, deduped_df, condition)  # retry once
    else:
        raise
```

*Why good:* Concurrent-write risk is addressed at two levels — orchestration prevents it by
design, and the code handles it if it occurs. **Transferable pattern:** Delta MERGE concurrent-
write conflicts are runtime errors that look like infrastructure failures — they need both an
architectural guard (single-writer) and a code-level handler (retry).

### ❌ Violation Patterns

**1. MERGE with no delete branch — silent divergence from source**

```sql
MERGE INTO silver.customer t USING staging.cdc_customer s ON t.customer_id = s.customer_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;
-- DELETE events in staging.cdc_customer are silently ignored
```

```python
(silver_table.alias("t")
    .merge(staging_df.alias("s"), "t.customer_id = s.customer_id")
    .whenMatchedUpdateAll()
    .whenNotMatchedInsertAll()
    .execute())
# no .whenMatchedDelete() — source deletes accumulate silently in the target
```

*Why bad:* Every deleted record at the source remains in the target indefinitely — by the time
someone notices the count discrepancy, thousands of "deleted" records may be in the Silver table.
**Transferable pattern:** a CDC MERGE without a delete branch is not a CDC pipeline — it's an
incremental insert/update that ignores a third of its input.

**2. Delete handling present for some record types, absent for others**

```sql
MERGE INTO silver.orders t USING staging.cdc_orders s ON t.order_id = s.order_id
WHEN MATCHED AND s.cdc_op = 'UPDATE' THEN UPDATE SET *
WHEN NOT MATCHED AND s.cdc_op = 'INSERT' THEN INSERT *;
-- DELETE events fall into no branch — silently ignored
```

*Why bad:* DELETE events match no branch — the MERGE simply processes them as "no action."
**Transferable pattern:** any MERGE that lists operation types explicitly must include all valid
types; an unlisted type is a silent no-op, which for DELETE means permanent retention of every
deleted record.

**3. No concurrent-write handling in a multi-job pipeline**

```python
# Two CDC jobs run on the same schedule, both writing to silver.customer
# Job A and Job B both try to merge simultaneously — one fails with ConcurrentModificationException
# Error is not retried; the batch is silently skipped
silver_table.merge(deduped_df, condition).execute()
# No retry logic; no orchestration dependency enforcing single-writer
```

*Why bad:* The failed job's CDC events are skipped — the target is now out of sync by exactly
one batch's changes, with no alert and no automatic recovery. **Transferable pattern:** concurrent
Delta MERGE failures don't self-heal — without a retry or a single-writer guarantee, a failed
concurrent merge produces a permanent gap.

**Recommendation Templates:**
- No delete branch → "Add a WHEN MATCHED AND cdc_op = 'DELETE' THEN DELETE (or soft-delete
  UPDATE) branch to handle source deletes."
- Missing operation type → "Add an explicit branch for DELETE events — unlisted operation types
  are silently no-op'd."
- No concurrent-write handling → "Enforce single-writer orchestration for this table, or add
  retry-on-ConcurrentModificationException logic."

**Default Severity:** Critical for missing delete branch (silent source divergence) ·
High for concurrent-write gap (batch loss, not silent corruption).

**See Also:** CDC-001 (sequencing and pre-MERGE dedup — prerequisites for this rule's MERGE
to work correctly) · GEN-002 (idempotency generally)

---

## CDC-003 — Ordering and Replay Safety

**What This Rule Checks:** Events from replayed or redelivered batches don't produce wrong
state; idempotency guaranteed at the individual event level (not just the whole-job level
GEN-002 covers).

**Why It Matters:** At-least-once delivery is the norm in CDC systems — the same event will
occasionally be delivered twice. If the second delivery of an UPDATE overwrites a more recent
UPDATE that arrived in between, the target is silently wrong.

**How to Detect — Primary:** Check whether the MERGE condition guards against applying stale
events (i.e., only applies an event if its sequence is newer than what's already in the target).
Check whether the target's `source_lsn` column is compared before updating.

**How to Detect — Optional Confirmation:** None — the LSN guard is directly visible in the MERGE
condition.

**Compliant Pattern:** MERGE WHEN MATCHED condition includes `s.source_lsn > t.source_lsn` so
a replayed older event doesn't overwrite a newer one.

**Violation Indicators:** MERGE WHEN MATCHED with no LSN guard — any replayed event overwrites
the current state regardless of whether it's older.

### ✅ Compliant Patterns

**1. MERGE guards against stale replayed events using LSN comparison**

```sql
MERGE INTO silver.customer t USING staging.cdc_deduped s ON t.customer_id = s.customer_id
WHEN MATCHED AND s.source_lsn > t.source_lsn THEN UPDATE SET *  -- only apply if newer
WHEN MATCHED AND s.cdc_op = 'DELETE' AND s.source_lsn > t.source_lsn THEN DELETE
WHEN NOT MATCHED THEN INSERT *;
```

```python
(silver_table.alias("t")
    .merge(deduped_df.alias("s"), "t.customer_id = s.customer_id")
    .whenMatchedUpdate(condition="s.source_lsn > t.source_lsn AND s.cdc_op != 'DELETE'", set={"*": "*"})
    .whenMatchedDelete(condition="s.source_lsn > t.source_lsn AND s.cdc_op = 'DELETE'")
    .whenNotMatchedInsertAll()
    .execute())
```

*Why good:* A replayed older event is ignored because its LSN is less than or equal to what's
already stored — the target retains its more-recent state. **Transferable pattern:** the LSN
guard in the WHEN MATCHED condition is the event-level idempotency check; without it, replay
safety depends entirely on external guarantees that batches are never redelivered, which is
rarely true.

**2. LSN stored on target to enable future LSN comparisons**

```sql
CREATE TABLE silver.customer (
  customer_id STRING, name STRING, email STRING,
  source_lsn BIGINT COMMENT 'Source database LSN of last applied event — enables replay safety'
);
```

*Why good:* The LSN stored on the target is the reference point for every future event's LSN
guard. **Transferable pattern:** the LSN guard in Compliant Pattern 1 requires `t.source_lsn`
to exist on the target — this schema decision must be made at table creation, not after the need
arises.

**3. Replay safety tested explicitly with a known-older event**

```sql
-- Test: send a known-older event (lower LSN) to the pipeline; verify target is unchanged
-- Expected: WHEN MATCHED condition evaluates FALSE for old LSN; no update applied
```

```python
# Test pattern: merge a row with source_lsn LOWER than what's in the target
# Assert: target row is unchanged after the merge
old_event_df = spark.createDataFrame([("CUST_001", "Old Name", lsn_lower)], ["customer_id", "name", "source_lsn"])
(silver_table.alias("t").merge(old_event_df.alias("s"), "t.customer_id = s.customer_id")
    .whenMatchedUpdate(condition="s.source_lsn > t.source_lsn", set={"name": "s.name"}).execute())
assert spark.sql("SELECT name FROM silver.customer WHERE customer_id = 'CUST_001'").collect()[0][0] != "Old Name"
```

*Why good:* Testing with a known-stale event confirms the LSN guard actually works — not just
that it's syntactically present. **Transferable pattern:** the LSN guard pattern is easy to
include and easy to accidentally break on a refactor — an explicit test for stale-event
rejection catches regressions.

### ❌ Violation Patterns

**1. MERGE with no LSN guard — any replayed event overwrites current state**

```sql
MERGE INTO silver.customer t USING staging.cdc_deduped s ON t.customer_id = s.customer_id
WHEN MATCHED THEN UPDATE SET *;
-- a replayed old event with an older state will silently overwrite the current state
```

```python
(silver_table.alias("t")
    .merge(deduped_df.alias("s"), "t.customer_id = s.customer_id")
    .whenMatchedUpdateAll().whenNotMatchedInsertAll().execute())
# no LSN guard — any replay overwrites whatever is there
```

*Why bad:* At-least-once delivery means the same batch may arrive twice. Without an LSN guard,
the second delivery of an old state overwrites the current state — silent rollback, no error.
**Transferable pattern:** this is GEN-002's idempotency concern at the individual-event level —
GEN-002 ensures a whole job rerun doesn't duplicate rows; this rule ensures a replayed event
doesn't roll back state.

**2. Target doesn't store source_lsn — LSN guard can't be implemented**

```sql
CREATE TABLE silver.customer (customer_id STRING, name STRING, email STRING);
-- source_lsn column absent — no basis for comparing against incoming events
```

*Why bad:* Without `source_lsn` in the target schema, there's no column to compare an incoming
event's LSN against — the LSN guard pattern is impossible to implement post-hoc.
**Transferable pattern:** replay safety requires storing the LSN on the target at table creation
— adding it retroactively requires a backfill of every existing row's LSN.

**3. LSN guard present in UPDATE branch, absent in DELETE branch**

```sql
MERGE INTO silver.customer t USING staging.cdc_deduped s ON t.customer_id = s.customer_id
WHEN MATCHED AND s.source_lsn > t.source_lsn AND s.cdc_op != 'DELETE' THEN UPDATE SET *
WHEN MATCHED AND s.cdc_op = 'DELETE' THEN DELETE  -- no LSN guard on the delete branch
```

*Why bad:* A replayed DELETE event with a lower LSN will delete the record that was updated
more recently — the LSN guard is incomplete. **Transferable pattern:** every MERGE branch that
can modify target rows needs the LSN guard, not just the UPDATE branch.

**Recommendation Templates:**
- No LSN guard → "Add `s.source_lsn > t.source_lsn` to the WHEN MATCHED condition so replayed
  older events don't overwrite current state."
- No `source_lsn` on target → "Add `source_lsn BIGINT` to the target schema — the LSN guard
  requires this column to exist on both sides of the comparison."
- LSN guard in UPDATE only → "Apply the LSN guard to all WHEN MATCHED branches, including the
  DELETE branch."

**Default Severity:** High, uniform — silent rollback from replayed events is rare in practice
but catastrophic when it occurs.

**See Also:** CDC-001 (sequencing — source LSN must be captured before it can be used here) ·
GEN-002 (whole-job idempotency, which this rule extends to individual-event level)

---

## CDC-004 — Schema Drift Mid-Stream

**What This Rule Checks:** New or changed source columns don't break the CDC pipeline mid-
stream; schema comparison run between batches or at stream startup; schema drift surfaced
rather than silently absorbed or silently broken.

**Why It Matters:** A column added at the source mid-stream is either silently excluded
(breaking raw fidelity) or silently absorbed (potentially introducing unexpected columns into
downstream tables) — neither outcome is controlled.

**How to Detect — Primary:** Check whether the CDC pipeline compares incoming message schema
against the current target schema between batches. Check whether `mergeSchema` or equivalent
options are used deliberately, not by default. Check whether a schema change causes an alert,
not a silent pass-through.

**How to Detect — Optional Confirmation:** Inspecting `information_schema.columns` against the
source's current schema is a useful secondary check.

**Compliant Pattern:** Schema comparison performed at batch start or stream startup. A new
column triggers an alert; `mergeSchema` used only as a deliberate policy, not a default.

**Violation Indicators:** A CDC pipeline that absorbs new columns silently · a pipeline that
breaks silently when a column is removed.

### ✅ Compliant Patterns

**1. Schema comparison before each batch — alerts on new columns**

```sql
SELECT c.column_name FROM information_schema.columns c
WHERE c.table_name = 'cdc_events_raw' AND c.table_schema = 'staging'
EXCEPT
SELECT column_name FROM information_schema.columns
WHERE table_name = 'customer' AND table_schema = 'silver';
-- any row here = new column in staging not yet in target
```

```python
incoming_cols = set(raw_cdc_df.columns)
target_cols = set(spark.table("silver.customer").columns)
new_cols = incoming_cols - target_cols
if new_cols:
    alert_team(f"CDC schema drift detected: new columns {new_cols} in source, not in target")
```

*Why good:* Schema drift is surfaced as a visible event requiring a decision — not silently
absorbed or silently broken. **Transferable pattern:** the same schema-comparison pattern BRZ-003
applies at Bronze is equally important mid-stream in a CDC pipeline where the schema can change
with any batch.

**2. `mergeSchema` used as a deliberate policy, documented**

```python
# CDC Bronze: deliberately absorbs new source columns (Bronze raw-fidelity policy).
# New columns in CDC events are added to bronze.cdc_events_raw automatically.
# Alert fires separately to notify downstream DE of schema change.
(df.write.format("delta")
   .option("mergeSchema", "true")
   .mode("append")
   .saveAsTable("bronze.cdc_events_raw"))
```

*Why good:* `mergeSchema = true` is a documented Bronze-layer policy, not an accidental default.
**Transferable pattern:** `mergeSchema` is appropriate at Bronze (absorb everything, maintain raw
fidelity); at Silver and beyond it should be an explicit per-change decision, not an always-on
default.

**3. Pipeline fails clearly on unexpected column removal**

```python
expected_cols = {"customer_id", "name", "email", "phone", "address", "updated_at"}
incoming_cols = set(raw_cdc_df.columns)
missing = expected_cols - incoming_cols
if missing:
    raise SchemaDriftError(f"Expected columns missing from source: {missing}")
```

*Why good:* A removed source column causes a clear, immediate failure rather than a pipeline
that runs to completion while silently producing NULL for the missing column.
**Transferable pattern:** both additions and removals are schema drift — the detection should
check for both, not just new columns.

### ❌ Violation Patterns

**1. `mergeSchema = true` at Silver — new columns absorbed silently**

```python
(df.write.format("delta")
   .option("mergeSchema", "true")  # set by default; never reviewed
   .mode("append")
   .saveAsTable("silver.customer"))
# a new source column now silently appears in silver.customer with no review
```

*Why bad:* A new column at the source — say, `ssn_plain` added by a source-side developer —
appears in Silver automatically. Nobody reviewed it; it might be PII in plain form.
**Transferable pattern:** `mergeSchema = true` at Silver is the CDC equivalent of BRZ-004's
"business filter applied without review" — an automatic decision that should have been a
conscious one.

**2. Column removed at source — pipeline silently NULLs the column**

```python
# Source removed 'phone' column from CDC events last week.
# Pipeline doesn't check; 'phone' now writes NULL into every silver.customer row.
raw_cdc_df.write.format("delta").mode("append").saveAsTable("silver.customer")
# 'phone' column is now being silently overwritten with NULL on every CDC event
```

*Why bad:* The source-side column removal silently propagates as NULLs into the Silver table —
every downstream consumer of `phone` now gets NULL without knowing the column was removed.
**Transferable pattern:** a missing source column doesn't produce an error — it produces a NULL
column that looks like data, not like a schema change.

**3. No schema monitoring — drift discovered only when downstream breaks**

```sql
-- CDC pipeline ran for 3 weeks after source added 'tax_id' column.
-- Nobody knew until a downstream report broke when 'tax_id' was expected but not present in Gold.
```

*Why bad:* Schema drift in a CDC pipeline can run silently for weeks or months before something
downstream notices. **Transferable pattern:** schema monitoring must be proactive, not reactive
— waiting for a downstream failure to reveal drift means the drift has already propagated through
multiple layers.

**Recommendation Templates:**
- `mergeSchema` at Silver → "Remove `mergeSchema = true` from Silver writes; add an explicit
  schema-comparison check and alert instead."
- Column removal goes undetected → "Add a check for expected-columns-not-present to the batch
  startup validation alongside the new-columns check."
- No schema monitoring → "Add a schema-comparison step at the start of each CDC batch so
  changes are surfaced before they propagate."

**Default Severity:** Critical for silent `mergeSchema` at Silver absorbing PII column ·
High for general schema drift going undetected.

**See Also:** BRZ-003 (same schema-drift concern at Bronze ingestion) · GEN-002 (pipeline
idempotency — schema drift can break rerun safety if it changes the column set mid-batch)

---

## Rule Recap

- **CDC-001** — Change Capture Mechanism & Sequencing Reliability
- **CDC-002** — Merge Branch & Delete-Strategy Completeness
- **CDC-003** — Ordering and Replay Safety
- **CDC-004** — Schema Drift Mid-Stream
