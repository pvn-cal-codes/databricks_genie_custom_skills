# Dimension Table Checks

Dimension tables provide descriptive context for facts. These checks verify that surrogate
keys are stable, business keys are unique, SCD logic is correctly implemented, change detection
is sound, and attributes are clean — the full stack of correctness a dimension needs before any
fact table can safely rely on it.

## Table of Contents

- [DIM-001 — Surrogate Key Generation & Stability](#dim-001--surrogate-key-generation--stability)
- [DIM-002 — Unknown / Default Member Handling](#dim-002--unknown--default-member-handling)
- [DIM-003 — Business Key Uniqueness](#dim-003--business-key-uniqueness)
- [DIM-004 — SCD Type Classification & Type 2 Structure](#dim-004--scd-type-classification--type-2-structure)
- [DIM-005 — SCD Type 2 Behavioral & Data Integrity](#dim-005--scd-type-2-behavioral--data-integrity)
- [DIM-006 — Hash-Based Change Detection Mechanics](#dim-006--hash-based-change-detection-mechanics)
- [DIM-007 — Attribute Quality & Standardization](#dim-007--attribute-quality--standardization)
- [Quick Reviewer Self-Check](#quick-reviewer-self-check)
- [Rule Recap](#rule-recap)

---

## DIM-001 — Surrogate Key Generation & Stability

**What This Rule Checks:** Surrogate keys are generated consistently; keys are stable and never
reused; the business/natural key is preserved alongside the surrogate.

**Why It Matters:** A surrogate key that changes on rerun, or that gets reused after a record is
deleted, breaks every fact table that joined on the old value — silently and without any error.

**How to Detect — Primary:** Check whether surrogate key generation uses a deterministic,
collision-resistant method (hash of business key, or a sequence that doesn't reset). Check
whether the natural/business key is preserved in a dedicated column, not discarded after the
surrogate is generated. Check whether deletes are handled by deactivation rather than physical
removal of the row.

**How to Detect — Optional Confirmation:** None — generation method and key-preservation choices
are visible directly in the DDL and transformation code.

**Compliant Pattern:** Deterministic hash-based surrogate, or a sequence with explicit continuity
guarantees. Natural key preserved in a named column. Deletes cause deactivation, not row removal.

**Violation Indicators:** A surrogate generated from `ROW_NUMBER()` or `MONOTONICALLY_INCREASING_ID()`
that resets on rerun · no natural key column retained · physical row deletion that could cause a
future surrogate collision.

### ✅ Compliant Patterns

**1. Deterministic hash-based surrogate key**

```sql
SELECT SHA2(CONCAT_WS('|', source_system, customer_id), 256) AS customer_key,
  customer_id, source_system, name
FROM silver.customer;
```

```python
df = df.withColumn("customer_key", F.sha2(F.concat_ws("|", "source_system", "customer_id"), 256))
```

*Why good:* The same input always produces the same key — a rerun of the exact same data
produces the exact same surrogate, so nothing downstream breaks. **Transferable pattern:**
deterministic key generation is the foundational requirement for surrogate key stability; hash-
based approaches satisfy it by construction, regardless of which API computes the hash.

**2. Natural key preserved alongside the surrogate**

```sql
CREATE TABLE gold.dim_customer (
  customer_key STRING COMMENT 'Surrogate key — hash of source_system + customer_id, stable',
  customer_id STRING COMMENT 'Natural/business key from source system',
  source_system STRING COMMENT 'Source system the customer_id belongs to',
  name STRING
);
```

```python
df = df.withColumn("customer_key", F.sha2(F.concat_ws("|", "source_system", "customer_id"), 256))
# customer_id and source_system retained — not dropped after surrogate is generated
```

*Why good:* The original business key is available for reconciliation, reloading, and
investigation — the surrogate doesn't replace it, it augments it. **Transferable pattern:**
keeping the natural key is cheap insurance — once it's dropped, tracing a surrogate back to the
source record requires going to Bronze or the source system directly.

**3. Deletes handled by deactivation, not row removal**

```sql
-- When a source record is deleted, mark it as inactive rather than removing the row
MERGE INTO gold.dim_customer t USING (SELECT customer_id, 'INACTIVE' AS status FROM deleted_records) s
ON t.customer_id = s.customer_id
WHEN MATCHED THEN UPDATE SET t.is_active = FALSE, t.deleted_at = CURRENT_TIMESTAMP();
```

```python
(dim_table.alias("t")
    .merge(deleted_df.alias("s"), "t.customer_id = s.customer_id")
    .whenMatchedUpdate(set={"is_active": "false", "deleted_at": "current_timestamp()"})
    .execute())
```

*Why good:* The surrogate key row is preserved — if a fact was joined to this customer's key,
that fact still resolves correctly. **Transferable pattern:** physical row deletion in a dimension
table breaks every fact that joined on the deleted row's surrogate — deactivation preserves
referential integrity while marking the business event correctly.

### ❌ Violation Patterns

**1. Surrogate generated with `ROW_NUMBER()` — resets on rerun**

```sql
SELECT ROW_NUMBER() OVER (ORDER BY customer_id) AS customer_key, customer_id, name
FROM silver.customer;
```

```python
w = Window.orderBy("customer_id")
df = df.withColumn("customer_key", F.row_number().over(w))
```

*Why bad:* Adding one new customer before an existing one shifts every subsequent key by one —
every fact table joins break silently. **Transferable pattern:** any sequential-number scheme
that reorders when data changes (ROW_NUMBER, MONOTONICALLY_INCREASING_ID on a batch) is unstable
by design — the key isn't a function of the business entity, it's a function of the batch order.

**2. Natural key discarded after surrogate is generated**

```sql
CREATE TABLE gold.dim_customer AS
SELECT SHA2(customer_id, 256) AS customer_key, name, email
FROM silver.customer;
-- customer_id dropped — no way to trace customer_key back to source
```

```python
df = (silver_df
    .withColumn("customer_key", F.sha2("customer_id", 256))
    .drop("customer_id"))  # source key dropped
```

*Why bad:* The surrogate is now opaque — investigation of any fact row requires hashing a
candidate business key and hoping it matches. **Transferable pattern:** dropping the natural key
saves one column at the cost of all future traceability.

**3. Dimension rows physically deleted**

```sql
DELETE FROM gold.dim_customer WHERE customer_id = 'CUST_999';
-- any fact row with customer_key = SHA2('CUST_999', 256) now has a dangling reference
```

```python
spark.sql("DELETE FROM gold.dim_customer WHERE customer_id = 'CUST_999'")
# any fact row referencing this customer_key is now orphaned
```

*Why bad:* Historical fact rows that joined on this surrogate now resolve to nothing —
`LEFT JOIN` returns NULL for all attributes, `INNER JOIN` drops the fact row entirely.
**Transferable pattern:** physical deletion is always wrong in a dimension table unless every
referencing fact row is also addressed — deactivation (Compliant Pattern 3) is always the safer
alternative.

**Recommendation Templates:**
- Unstable key generation → "Replace `ROW_NUMBER()` with a deterministic hash of the business
  key so keys are stable across reruns."
- Natural key dropped → "Retain [natural key column] alongside the surrogate for traceability."
- Physical deletion → "Replace DELETE with a deactivation flag update — physical deletion breaks
  referential integrity for historical fact rows."

**Default Severity:** Critical, uniform — an unstable or deleted surrogate key breaks fact table
joins silently.

**See Also:** DIM-002 (unknown member handling, which depends on surrogate stability) · DIM-003
(business key uniqueness, a prerequisite for reliable hash computation)

---

## DIM-002 — Unknown / Default Member Handling

**What This Rule Checks:** Unknown/default records exist for orphaned fact lookups; what happens
when a fact arrives before its dimension record is addressed deliberately.

**Why It Matters:** A fact that joins to a missing dimension silently disappears (INNER JOIN) or
returns NULLs everywhere (LEFT JOIN) — neither outcome is identifiable as "dimension record not
found" without an explicit unknown member.

**How to Detect — Primary:** Check whether an explicit `-1` / `UNKNOWN` record exists in the
dimension table for use as a default when a fact's dimension key doesn't resolve. Check whether
the fact table's join strategy (`LEFT JOIN ... COALESCE(d.key, -1)`) correctly uses this record
rather than an INNER JOIN that would drop the fact row. Note: COALESCE to -1 only works if the
join is `LEFT JOIN` — an `INNER JOIN` drops the row before COALESCE can run.

**How to Detect — Optional Confirmation:** A `LEFT JOIN ... WHERE d.key IS NULL` query against
the live tables confirms whether orphaned fact rows currently exist — useful secondary check.

**Compliant Pattern:** A dedicated unknown/default row exists in the dimension. Fact table joins
use `LEFT JOIN` + `COALESCE(d.surrogate_key, -1)` — not `INNER JOIN`.

**Violation Indicators:** No unknown member row · fact table using `INNER JOIN` to a dimension
where late-arriving records are possible · `COALESCE` applied on top of an `INNER JOIN` (does
nothing).

### ✅ Compliant Patterns

**1. Unknown member record inserted explicitly**

```sql
-- Standard unknown member row seeded during dimension initialization
INSERT INTO gold.dim_customer (customer_key, customer_id, name, is_active)
VALUES (-1, 'UNKNOWN', 'Unknown Customer', FALSE);
```

```python
unknown_row = spark.createDataFrame([(-1, "UNKNOWN", "Unknown Customer", False)],
    ["customer_key", "customer_id", "name", "is_active"])
unknown_row.write.format("delta").mode("append").saveAsTable("gold.dim_customer")
```

*Why good:* Any fact row that can't resolve its dimension key gets a named, traceable default
rather than a NULL — reports can filter on `customer_key = -1` to identify them specifically.
**Transferable pattern:** an unknown member row turns an invisible problem (fact joins resolve to
NULL) into a visible one (fact joins resolve to a named default that can be counted and
investigated).

**2. Fact join uses `LEFT JOIN` + `COALESCE`, not `INNER JOIN`**

```sql
SELECT f.sale_id, COALESCE(d.customer_key, -1) AS customer_key
FROM silver.fact_sales f
LEFT JOIN gold.dim_customer d ON f.customer_id = d.customer_id AND d.is_current = 1;
```

```python
result = (fact_df.join(dim_customer_df.filter("is_current = 1"), "customer_id", "left")
    .withColumn("customer_key", F.coalesce(F.col("customer_key"), F.lit(-1))))
```

*Why good:* A fact row with no matching dimension record maps to `-1` (the unknown member)
rather than being dropped or returning NULLs. **Transferable pattern:** COALESCE to the unknown
member key is only effective when the join is LEFT — applying COALESCE after an INNER JOIN has
no effect because the unmatched row was already dropped.

**3. Unknown member handling documented in design**

```sql
-- Unknown member design: customer_key = -1 reserved for facts arriving before the dimension.
-- Any fact with customer_key = -1 after daily re-reconciliation indicates a persistent late-
-- arriving record that needs source investigation.
```

```python
# Comment in notebook: customer_key = -1 = unknown at load time.
# Re-reconciliation job runs nightly to resolve as dimension records catch up.
```

*Why good:* The unknown member pattern is only half a solution — the other half is a process for
resolving -1 records as dimension records arrive later. Documenting this closes the loop.
**Transferable pattern:** an unknown member row isn't a permanent answer, it's a holding place
— the pattern needs both the row and a plan to resolve it.

### ❌ Violation Patterns

**1. No unknown member — INNER JOIN drops orphaned fact rows**

```sql
SELECT f.sale_id, d.customer_key
FROM silver.fact_sales f
JOIN gold.dim_customer d ON f.customer_id = d.customer_id;
-- any fact with a customer_id not yet in gold.dim_customer simply vanishes
```

```python
result = fact_df.join(dim_customer_df, "customer_id")  # INNER — unmatched facts dropped
```

*Why bad:* A sale from a brand-new customer whose dimension record hasn't loaded yet is silently
excluded from every report that queries Gold. **Transferable pattern:** a default INNER JOIN is
the "right" join for most lookups but the wrong join where late-arriving dimension records are
possible — this is the same root cause FCT-004 documents at the fact table build step.

**2. COALESCE applied on top of an INNER JOIN (does nothing)**

```sql
SELECT f.sale_id, COALESCE(d.customer_key, -1) AS customer_key
FROM silver.fact_sales f
JOIN gold.dim_customer d ON f.customer_id = d.customer_id;
-- INNER JOIN drops unmatched rows before COALESCE runs; COALESCE is never applied to NULLs
```

```python
result = (fact_df.join(dim_customer_df, "customer_id")  # INNER — already dropped the NULLs
    .withColumn("customer_key", F.coalesce(F.col("customer_key"), F.lit(-1))))
# COALESCE never fires; the rows it would have protected are already gone
```

*Why bad:* The COALESCE looks like it handles unresolved keys but it runs after the INNER JOIN
has already discarded every row it would have needed to protect. **Transferable pattern:** this
is the FCT-004 precision catch stated as a concrete negative example — COALESCE's presence
doesn't guarantee it does anything useful.

**3. Unknown member present but not used — fact still uses INNER JOIN**

```sql
-- gold.dim_customer has a -1 unknown member row, but the join ignores it:
SELECT f.sale_id, d.customer_key
FROM silver.fact_sales f
JOIN gold.dim_customer d ON f.customer_id = d.customer_id;
```

```python
result = fact_df.join(dim_customer_df, "customer_id")  # INNER — ignores the -1 row
```

*Why bad:* The unknown member row exists in the dimension but serves no purpose because the join
type drops unresolved rows before they can resolve to it. **Transferable pattern:** an unknown
member row is only effective when paired with a LEFT JOIN that lets unresolved rows survive long
enough to be assigned to it.

**Recommendation Templates:**
- No unknown member → "Add an explicit unknown member row (`customer_key = -1`) to the dimension
  and use `LEFT JOIN + COALESCE(d.customer_key, -1)` in the fact load."
- COALESCE on INNER JOIN → "Change the JOIN to LEFT JOIN — COALESCE has no effect after an
  INNER JOIN discards the unmatched rows."
- Unknown member unused → "Pair the existing unknown member row with a LEFT JOIN."

**Default Severity:** High, uniform — orphaned facts silently drop from reports, and
the gap only surfaces when totals don't reconcile.

**See Also:** FCT-002/FCT-004 (the fact-table build side of this pattern) · GLD-003 (Gold
consumption — same join-type risk when aggregating over facts)

---

## DIM-003 — Business Key Uniqueness

**What This Rule Checks:** Only one active/current record exists per business key; duplicate
natural keys are prevented; source system is included in the key where natural key alone isn't
globally unique.

**Why It Matters:** A dimension with duplicate current records silently returns multiple rows per
key on every join — every downstream SUM doubles for the affected entities, invisibly.

**How to Detect — Primary:** Check whether the business key definition is complete — does
`customer_id` alone uniquely identify a customer across all source systems, or is
`source_system + customer_id` the real key? Check whether the merge/upsert logic enforces
exactly-one-current constraint, or assumes it.

**How to Detect — Optional Confirmation:** The checklist's own uniqueness query
(`SELECT business_key, COUNT(*) ... HAVING COUNT(*) > 1`) is a reasonable secondary check
against the live table.

**Compliant Pattern:** Merge uses the complete composite business key. A duplicate-current-record
check is run after each load cycle before downstream processes consume it.

**Violation Indicators:** A `customer_id`-only merge key when source system isn't included · no
post-load uniqueness verification step. *(Maps to Red Flag — no surrogate keys, plus GLD-007's
fan-out pattern.)*

### ✅ Compliant Patterns

**1. Composite key used where natural key isn't globally unique**

```sql
MERGE INTO gold.dim_customer t
USING staging.customer_updates s
ON t.customer_id = s.customer_id AND t.source_system = s.source_system
WHEN MATCHED AND t.is_current = 1 THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;
```

```python
(dim_table.alias("t")
    .merge(staging_df.alias("s"),
           "(t.customer_id = s.customer_id) AND (t.source_system = s.source_system)")
    .whenMatchedUpdate(condition="t.is_current = 1", set={"*": "*"})
    .whenNotMatchedInsert(values={"*": "*"})
    .execute())
```

*Why good:* The merge includes both components of the real business key — a customer ID shared
between two source systems won't accidentally merge two different customers into one record.
**Transferable pattern:** a merge key narrower than the real composite key merges the wrong
records — same root cause as SLV-002's "partition key narrower than the actual business key."

**2. Post-load uniqueness check run as an exit gate**

```sql
-- Run after each dimension load; a non-zero result blocks downstream processes
SELECT customer_id, source_system, COUNT(*) AS cnt
FROM gold.dim_customer WHERE is_current = 1
GROUP BY customer_id, source_system
HAVING COUNT(*) > 1;
```

```python
dup_count = (dim_df.filter("is_current = 1")
    .groupBy("customer_id", "source_system")
    .count().filter("count > 1").count())
assert dup_count == 0, f"{dup_count} duplicate current records — dimension load failed"
```

*Why good:* Duplicate current records are caught before downstream jobs consume them.
**Transferable pattern:** a uniqueness check that runs after load but before downstream
consumption turns what would be a silent data corruption into a pipeline halt — the same
"enforced consequence" principle GEN-004 establishes for all DQ checks.

**3. Source-system column documented as part of the business key**

```sql
CREATE TABLE gold.dim_customer (
  customer_key STRING COMMENT 'Surrogate — hash of source_system + customer_id',
  customer_id STRING COMMENT 'Natural key, unique per source_system only',
  source_system STRING COMMENT 'Part of composite business key with customer_id',
  name STRING
) COMMENT 'Grain: one current record per source_system + customer_id combination';
```

```python
spark.sql("ALTER TABLE gold.dim_customer SET TBLPROPERTIES "
          "('comment' = 'Grain: one current record per source_system + customer_id combination')")
```

*Why good:* The composite nature of the business key is part of the table's documented contract,
not an implicit assumption. **Transferable pattern:** documenting key composition at DDL level
prevents a future engineer from "simplifying" the merge to `customer_id`-only, thinking the
`source_system` column is redundant.

### ❌ Violation Patterns

**1. Merge key narrower than the real composite key**

```sql
MERGE INTO gold.dim_customer t
USING staging.customer_updates s
ON t.customer_id = s.customer_id  -- source_system omitted
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;
```

```python
(dim_table.alias("t")
    .merge(staging_df.alias("s"), "t.customer_id = s.customer_id")  # source_system missing
    .whenMatchedUpdateAll().whenNotMatchedInsertAll().execute())
```

*Why bad:* CRM system's `CUST_001` and ERP system's `CUST_001` are two different customers — but
this merge treats them as the same entity and overwrites one with the other. **Transferable
pattern:** same root cause as SLV-002 Violation Pattern 2 — a dedup or merge operation on a
key narrower than the real grain silently conflates distinct entities.

**2. No post-load uniqueness check**

```sql
MERGE INTO gold.dim_customer t USING staging.customer_updates s ON t.customer_id = s.customer_id
WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *;
-- load completes; no verification that exactly one current record exists per key
```

```python
(dim_table.merge(...).execute())
# no count check after the merge — duplicate current records could exist without detection
```

*Why bad:* A logic bug in the merge condition could produce duplicate current records that
persist until someone notices downstream joins are doubling. **Transferable pattern:** a merge
that assumes it produced uniqueness without checking is an unverified assumption at the exact
layer where every downstream fact table's join depends on that uniqueness.

**3. Uniqueness verified with a query that's never acted on**

```sql
SELECT customer_id, COUNT(*) FROM gold.dim_customer WHERE is_current = 1
GROUP BY customer_id HAVING COUNT(*) > 1;
-- this query runs in a notebook cell; its output is never read by the pipeline
```

```python
dup_check = dim_df.filter("is_current = 1").groupBy("customer_id").count().filter("count > 1").count()
print(f"Duplicate current records: {dup_check}")  # printed, never asserted, never halts anything
```

*Why bad:* Same as GEN-004's "detection without enforcement" — a check that produces a number
nobody acts on isn't a control. **Transferable pattern:** any post-load uniqueness check needs
an enforced consequence, not just a printed count.

**Recommendation Templates:**
- Narrow merge key → "Add [source_system] to the merge/match condition — [natural key] alone
  doesn't uniquely identify a [customer] across systems."
- No post-load check → "Add a post-load uniqueness check on [business key] with an enforced
  consequence if duplicates are found."
- Check without consequence → "Add an assertion or pipeline halt when the uniqueness check
  returns non-zero."

**Default Severity:** Critical, uniform — duplicate current dimension records silently double
every downstream SUM.

**See Also:** SLV-002 (deduplication at Silver — the upstream fix that prevents duplicates from
reaching Gold) · GLD-007 (fan-out/double-counting at Gold, caused by dimension duplicates)

---

## DIM-004 — SCD Type Classification & Type 2 Structure

**What This Rule Checks:** Which SCD type is implemented (1/2/3/Hybrid); for Type 2, the
required structural columns are present and correctly typed.

*This rule has four scenarios — one per SCD type. Each scenario uses 3 compliant + 3 violation
patterns. Detection logic for behavioral correctness (history actually populating, dates closing
correctly) is in DIM-005.*

---

### Scenario A — Type 1 (Overwrite Changes)

Type 1 simply overwrites old values with new ones — no history is kept.

**Required structural indicators:** No history columns needed; only the current value columns
exist. A comment or table-level documentation should state "Type 1 — no history retained."

#### ✅ Compliant Patterns

**1. Type 1 documented and implemented with a full overwrite**

```sql
-- SCD Type 1: overwrites previous values. No history retained by design.
MERGE INTO gold.dim_region t USING staging.region_updates s ON t.region_id = s.region_id
WHEN MATCHED THEN UPDATE SET t.region_name = s.region_name, t.manager = s.manager
WHEN NOT MATCHED THEN INSERT *;
```

```python
# SCD Type 1: overwrites. No history retained.
(dim_table.alias("t").merge(updates_df.alias("s"), "t.region_id = s.region_id")
    .whenMatchedUpdateAll().whenNotMatchedInsertAll().execute())
```

*Why good:* The merge overwrites with no history columns in sight, and the comment confirms this
is intentional. **Transferable pattern:** Type 1 is correct for attributes where only the
current value matters (region name, postal code corrections) — the documentation prevents someone
from "fixing" it by adding Type 2 columns later.

**2. All update-able attributes covered in the WHEN MATCHED clause**

```sql
MERGE INTO gold.dim_product t USING staging.product_updates s ON t.product_id = s.product_id
WHEN MATCHED THEN UPDATE SET
  t.product_name = s.product_name, t.category = s.category, t.subcategory = s.subcategory,
  t.list_price = s.list_price, t.updated_at = CURRENT_TIMESTAMP()
WHEN NOT MATCHED THEN INSERT *;
```

```python
update_set = {col: f"s.{col}" for col in updatable_cols}
update_set["updated_at"] = "current_timestamp()"
(dim_table.alias("t").merge(updates_df.alias("s"), "t.product_id = s.product_id")
    .whenMatchedUpdate(set=update_set).whenNotMatchedInsertAll().execute())
```

*Why good:* Every update-able column is explicitly listed in the WHEN MATCHED clause —
no attribute can be silently left at its old value when the source changes.
**Transferable pattern:** a partial WHEN MATCHED clause that only updates some columns leaves
the rest frozen at their old values, silently.

**3. Type 1 dimension has no orphaned history columns from a prior design**

```sql
-- No effective_start_date, effective_end_date, or is_current columns present
CREATE TABLE gold.dim_region (
  region_key STRING, region_id STRING, region_name STRING, manager STRING, updated_at TIMESTAMP
);
```

```python
schema = StructType([StructField("region_key", StringType()), StructField("region_id", StringType()),
    StructField("region_name", StringType()), StructField("manager", StringType()),
    StructField("updated_at", TimestampType())])
# no SCD Type 2 structural columns present
```

*Why good:* The absence of history columns confirms the Type 1 design is complete and clean.
**Transferable pattern:** a Type 1 dimension with vestigial `effective_start_date` columns from
a prior design is ambiguous — consumers may use those columns and get unexpected results.

#### ❌ Violation Patterns

**1. Type 1 attempted with INSERT instead of MERGE/overwrite — creates duplicates**

```sql
INSERT INTO gold.dim_region (region_id, region_name, manager)
VALUES (:region_id, :region_name, :manager);
-- inserts a second row instead of overwriting the existing one
```

```python
updates_df.write.format("delta").mode("append").saveAsTable("gold.dim_region")
# append instead of merge — duplicates every updated record
```

*Why bad:* An INSERT without a MERGE creates a second current row rather than overwriting the
first — Type 1 semantics require exactly one row per business key, which only MERGE or
overwrite guarantees. **Transferable pattern:** Type 1 "just overwrite" is only actually
achieved by a MERGE or a delete-and-reload — an INSERT is always an append, not an overwrite.

**2. WHEN MATCHED clause updates only some columns — others silently frozen**

```sql
MERGE INTO gold.dim_product t USING staging.product_updates s ON t.product_id = s.product_id
WHEN MATCHED THEN UPDATE SET t.product_name = s.product_name
-- list_price and category never updated, even if they changed in the source
WHEN NOT MATCHED THEN INSERT *;
```

```python
(dim_table.alias("t").merge(updates_df.alias("s"), "t.product_id = s.product_id")
    .whenMatchedUpdate(set={"product_name": "s.product_name"})  # only name updated
    .whenNotMatchedInsertAll().execute())
```

*Why bad:* `list_price` and `category` will never reflect source changes — they're frozen at
their initial load values forever. **Transferable pattern:** a partial WHEN MATCHED clause in a
Type 1 dimension is effectively "Type 1 for some columns, frozen for others" — ambiguous and
likely wrong.

**3. Type 1 dimension has orphaned Type 2 history columns that mislead consumers**

```sql
-- Dimension was converted from Type 2 to Type 1, but old columns remain
CREATE TABLE gold.dim_region (
  region_key STRING, region_id STRING, region_name STRING,
  effective_start_date DATE,  -- never populated since conversion to Type 1
  effective_end_date DATE,    -- never populated
  is_current BOOLEAN          -- always TRUE now, misleading
);
```

*Why bad:* `effective_start_date` and `effective_end_date` are never populated — any consumer
who tries to use them for point-in-time analysis gets unexpected results. **Transferable pattern:**
orphaned structural columns from a prior design are misleading; they should be dropped or
nulled-and-documented when the SCD type changes.

---

### Scenario B — Type 2 (Preserve Full History)

Type 2 adds a new row on every meaningful change, preserving the full attribute history.

**Required structural columns:** `effective_start_date`, `effective_end_date`, `is_current`,
`created_timestamp`, `updated_timestamp`. All five must be present and correctly typed.

#### ✅ Compliant Patterns

**1. All 5 required structural columns present and typed**

```sql
CREATE TABLE gold.dim_customer (
  customer_key STRING COMMENT 'Surrogate key',
  customer_id STRING COMMENT 'Business key',
  source_system STRING,
  name STRING, email STRING, address STRING,
  effective_start_date DATE NOT NULL COMMENT 'Date this record version became active',
  effective_end_date DATE COMMENT 'Date this version was superseded; NULL = still active',
  is_current BOOLEAN NOT NULL COMMENT 'TRUE for the currently active version',
  created_timestamp TIMESTAMP NOT NULL,
  updated_timestamp TIMESTAMP NOT NULL
);
```

```python
schema = StructType([..., StructField("effective_start_date", DateType(), nullable=False),
    StructField("effective_end_date", DateType(), nullable=True),
    StructField("is_current", BooleanType(), nullable=False),
    StructField("created_timestamp", TimestampType(), nullable=False),
    StructField("updated_timestamp", TimestampType(), nullable=False)])
```

*Why good:* All five structural columns are present, nullable constraints are correct
(`effective_end_date` is nullable — `NULL` means "still active"), and column comments state
the meaning. **Transferable pattern:** `effective_end_date = NULL` means "currently active"
in a well-formed Type 2 dimension — a non-nullable `effective_end_date` forces a dummy far-future
date, which is workable but less clean.

**2. New record inserted with correct start date; old record closed with correct end date**

```sql
-- Step 1: close the current record
UPDATE gold.dim_customer SET effective_end_date = :change_date - INTERVAL 1 DAY, is_current = FALSE
WHERE customer_id = :customer_id AND is_current = TRUE;
-- Step 2: insert new current record
INSERT INTO gold.dim_customer VALUES (:customer_key, :customer_id, ..., :change_date, NULL, TRUE, ...);
```

```python
# Close old record
spark.sql(f"UPDATE gold.dim_customer SET effective_end_date = date('{change_date}') - INTERVAL 1 DAY, "
          f"is_current = false WHERE customer_id = '{customer_id}' AND is_current = true")
# Insert new record
new_row_df.write.format("delta").mode("append").saveAsTable("gold.dim_customer")
```

*Why good:* Old record closes on `change_date - 1 day`; new record opens on `change_date` —
no gap, no overlap. **Transferable pattern:** the close-then-insert sequence is Type 2's atomic
unit; both steps are required and must be ordered: close first, then insert the new current row.

**3. `is_current = 1` filter returns exactly one row per business key**

```sql
-- Post-load check: one current record per customer
SELECT customer_id, source_system, COUNT(*) AS cnt
FROM gold.dim_customer WHERE is_current = TRUE
GROUP BY customer_id, source_system HAVING COUNT(*) > 1;
-- must return zero rows
```

```python
dup_count = (dim_df.filter("is_current = true")
    .groupBy("customer_id", "source_system").count().filter("count > 1").count())
assert dup_count == 0, "Multiple current records for same business key"
```

*Why good:* Guarantees the post-update invariant is maintained — exactly one current record per
business key. **Transferable pattern:** this post-load check is DIM-003's uniqueness pattern
applied specifically to the Type 2 `is_current` flag.

#### ❌ Violation Patterns

**1. Missing one or more required structural columns**

```sql
CREATE TABLE gold.dim_customer (
  customer_key STRING, customer_id STRING, name STRING, email STRING,
  effective_start_date DATE, is_current BOOLEAN
  -- effective_end_date, created_timestamp, updated_timestamp all absent
);
```

*Why bad:* Without `effective_end_date`, a date-effective band join (`>= start AND < end`) can't
be constructed — historical accuracy is impossible. **Transferable pattern:** partial Type 2
columns break the date-band join pattern entirely; all five are needed together.

**2. Old record not closed when new record is inserted**

```sql
INSERT INTO gold.dim_customer VALUES (:customer_key, :customer_id, ..., :change_date, NULL, TRUE, ...);
-- the previous record with is_current = TRUE was never updated to FALSE
```

```python
new_row_df.write.format("delta").mode("append").saveAsTable("gold.dim_customer")
# the old is_current = TRUE record is still there
```

*Why bad:* Now two records have `is_current = TRUE` for the same customer — every `is_current = 1`
join returns two rows and every downstream SUM doubles. **Transferable pattern:** inserting a
new current record without closing the old one is the most common Type 2 implementation error —
and the one Red Flag #12 (SCD2 overlapping date ranges) is specifically about.

**3. Far-future sentinel date used instead of NULL for still-active records**

```sql
INSERT INTO gold.dim_customer VALUES (..., '9999-12-31' AS effective_end_date, TRUE AS is_current);
-- uses far-future date instead of NULL
```

```python
df = df.withColumn("effective_end_date", F.when(F.col("is_current"), F.lit("9999-12-31")).otherwise(F.col("effective_end_date")))
```

*Why bad:* Not inherently wrong, but `9999-12-31` is an arbitrary convention that creates
inconsistency when anyone writes a date-band join without knowing to exclude `9999-12-31` as a
sentinel. **Transferable pattern:** if far-future dates are used, the convention must be
documented and the date-band join template must explicitly handle it.

---

### Scenario C — Type 3 (Limited History)

Type 3 tracks only one prior value — a "previous" column alongside the "current" column.

**Required structural columns:** At minimum, `previous_[attribute]` and `current_[attribute]` for
each tracked attribute, plus `attribute_change_date`.

#### ✅ Compliant Patterns

**1. Current + previous columns explicitly named and documented**

```sql
CREATE TABLE gold.dim_customer (
  customer_key STRING,
  current_address STRING COMMENT 'Most recent address',
  previous_address STRING COMMENT 'Address prior to last change; NULL if unchanged since load',
  address_change_date DATE COMMENT 'Date of most recent address change'
);
```

```python
schema = StructType([StructField("current_address", StringType()),
    StructField("previous_address", StringType()),  # nullable — NULL if never changed
    StructField("address_change_date", DateType())])  # nullable
```

*Why good:* Column names and comments make clear which is current, which is prior, and when the
change happened. **Transferable pattern:** Type 3's value comes from the `previous_` column
being explicitly typed and named — not just "old value stored somewhere."

**2. Type 3 limited-history intent explicitly documented**

```sql
-- SCD Type 3: tracks one prior address only. For full address history, use dim_customer_history (Type 2).
-- This table is optimized for "what was their previous address" queries, not full history traversal.
```

*Why good:* Documents both what this table offers and what it doesn't — a consumer needing more
than one prior value knows to use the Type 2 table. **Transferable pattern:** Type 3 is a
deliberate trade-off; documenting the trade-off prevents its limitations from being discovered
accidentally by a consumer who needed more.

**3. Previous value correctly captured on change**

```sql
MERGE INTO gold.dim_customer t USING staging.address_updates s ON t.customer_id = s.customer_id
WHEN MATCHED AND t.current_address != s.address THEN UPDATE SET
  t.previous_address = t.current_address,
  t.current_address = s.address,
  t.address_change_date = CURRENT_DATE();
```

```python
(dim_table.alias("t").merge(updates_df.alias("s"), "t.customer_id = s.customer_id")
    .whenMatchedUpdate(
        condition="t.current_address != s.address",
        set={"previous_address": "t.current_address",
             "current_address": "s.address",
             "address_change_date": "current_date()"})
    .execute())
```

*Why good:* The current value is explicitly captured into `previous_address` before being
overwritten — not just the new value assigned directly. **Transferable pattern:** the move
`previous = current; current = new` must be a single atomic merge operation; two separate
updates risk losing the current value if anything fails between them.

#### ❌ Violation Patterns

**1. `previous_` columns present but never populated**

```sql
CREATE TABLE gold.dim_customer (
  customer_key STRING, current_address STRING, previous_address STRING, address_change_date DATE
);
MERGE INTO gold.dim_customer t USING s ON t.customer_id = s.customer_id
WHEN MATCHED THEN UPDATE SET t.current_address = s.address;
-- previous_address is never assigned; always NULL
```

*Why bad:* The structural columns exist but the MERGE never writes to `previous_address` — the
table looks like Type 3 but behaves like Type 1. **Transferable pattern:** structural column
presence without a matching assignment in the merge logic is the DDL-says-one-thing-code-does-
another class of bug.

**2. Previous value lost — new value overwrites before capture**

```sql
MERGE INTO gold.dim_customer t USING staging.address_updates s ON t.customer_id = s.customer_id
WHEN MATCHED THEN UPDATE SET
  t.current_address = s.address,         -- overwrites current first
  t.previous_address = t.current_address; -- tries to read current, but it's already changed
```

*Why bad:* In SQL, `SET` assignments in a MERGE see the new values after the overwrite has
begun — `t.current_address` in the `previous_address` assignment may already be the new value.
**Transferable pattern:** the "save current before overwrite" assignment must be ordered
correctly or atomic — the wrong ordering silently stores the new value in both columns.

**3. Type 3 used where full history is actually needed**

```sql
-- Requirement: "show all addresses this customer has ever had"
-- Implementation: Type 3 (only one prior address retained)
-- third address change will silently overwrite previous_address with the second, losing the first
```

*Why bad:* Type 3 is the wrong tool for unlimited history requirements — after the third change,
the first address is gone. **Transferable pattern:** Type 3 satisfies "what was the previous
value?" but not "what are all prior values?" — picking the right SCD type is a requirements
match, not just an implementation choice.

---

### Scenario D — Hybrid

A Hybrid SCD applies different strategies to different columns of the same dimension — some
columns overwrite (Type 1), others preserve history (Type 2).

**Required structural indicators:** All Type 2 structural columns present (because at least some
columns are tracked). A column-level comment or table design doc identifying which columns are
Type 1 and which are Type 2.

#### ✅ Compliant Patterns

**1. Column-level documentation distinguishes Type 1 from Type 2 columns**

```sql
CREATE TABLE gold.dim_customer (
  customer_key STRING,
  -- Type 1 columns (overwrite, no history needed):
  email STRING COMMENT 'Type 1 — overwrites; only current email retained',
  -- Type 2 columns (history tracked):
  address STRING COMMENT 'Type 2 — address changes are historized',
  effective_start_date DATE NOT NULL, effective_end_date DATE, is_current BOOLEAN NOT NULL,
  created_timestamp TIMESTAMP NOT NULL, updated_timestamp TIMESTAMP NOT NULL
);
```

*Why good:* Any reviewer can immediately tell which columns overwrite and which are tracked —
the hybrid design is explicit, not implied. **Transferable pattern:** column-level comments
documenting SCD behavior are the minimum documentation for a hybrid dimension; without them,
every consumer has to guess which columns are reliable for point-in-time analysis.

**2. MERGE correctly handles Type 1 and Type 2 columns separately**

```sql
MERGE INTO gold.dim_customer t USING staging.customer_updates s ON t.customer_key = s.customer_key
  AND t.is_current = TRUE
-- Type 1: overwrite email directly
WHEN MATCHED AND s.email != t.email THEN UPDATE SET t.email = s.email, t.updated_timestamp = CURRENT_TIMESTAMP()
-- Type 2: only fire a new history record when address changes
WHEN MATCHED AND s.address != t.address THEN UPDATE SET
  t.effective_end_date = CURRENT_DATE() - INTERVAL 1 DAY, t.is_current = FALSE;
-- A separate INSERT step then adds the new current record with the new address
```

*Why good:* Email overwrites in-place; address triggers a history record — the two strategies
are separate, parallel branches of the same merge. **Transferable pattern:** hybrid SCD requires
separate logic paths per-column, not a single unified merge branch that tries to do both.

**3. Change-detection distinguishes Type 1 from Type 2 attribute changes**

```sql
-- Hash includes ONLY Type 2 columns (address); excludes Type 1 (email) — so a new history
-- record fires only when a tracked attribute changes, not every time email changes.
SHA2(CONCAT_WS('|', address, city, state), 256) AS type2_hash
```

*Why good:* The change-detection hash is scoped to Type 2 columns only — an email-only change
doesn't incorrectly trigger a new Type 2 history record. **Transferable pattern:** DIM-006's
hash-based change detection needs to be column-scoped per SCD type in a hybrid dimension.

#### ❌ Violation Patterns

**1. Type 1 and Type 2 columns not documented — hybrid is implicit**

```sql
CREATE TABLE gold.dim_customer (
  customer_key STRING, email STRING, address STRING,
  effective_start_date DATE, effective_end_date DATE, is_current BOOLEAN,
  created_timestamp TIMESTAMP, updated_timestamp TIMESTAMP
);
-- no comment distinguishing which columns are Type 1 and which are Type 2
```

*Why bad:* A consumer can't tell whether `email` is tracked historically or not — and the
answer matters for any point-in-time analysis. **Transferable pattern:** undocumented hybrid
design forces every consumer to reverse-engineer the SCD strategy by reading the merge code.

**2. Type 2 history record triggered by a Type 1 attribute change**

```sql
WHEN MATCHED AND (s.address != t.address OR s.email != t.email) THEN
  UPDATE SET t.effective_end_date = CURRENT_DATE() - 1, t.is_current = FALSE;
-- email change (Type 1) incorrectly fires a new Type 2 history record
```

*Why bad:* An email update generates a history record that records no address change —
`dim_customer` gains a meaningless extra row, and any point-in-time address query now returns
an extra record. **Transferable pattern:** mixing Type 1 and Type 2 change conditions in one
branch is the exact failure the separate-logic-paths pattern above prevents.

**3. Change-detection hash includes both Type 1 and Type 2 columns**

```sql
SHA2(CONCAT_WS('|', address, city, email, phone), 256) AS change_hash
-- email and phone are Type 1; their changes should NOT trigger Type 2 records
```

*Why bad:* A phone number change (Type 1) fires a new history record — the dimension accumulates
rows for changes that were never meant to be historized. **Transferable pattern:** same as
Compliant Pattern 3's inverse — the change-detection hash must be scoped to Type 2 columns only.

---

**Recommendation Templates (all scenarios):**
- Type 1 without MERGE → "Replace INSERT/append with MERGE or overwrite for a Type 1 dimension."
- Type 2 missing columns → "Add [missing structural columns] — all five Type 2 columns are
  required for date-effective joins to work."
- Type 2 close step missing → "Add the close step (set `is_current = FALSE`, populate
  `effective_end_date`) before inserting the new current record."
- Hybrid undocumented → "Add column-level comments distinguishing Type 1 from Type 2 columns."

**Default Severity:** High for structural gaps (columns missing, wrong types) — the behavioral
failures that structural gaps cause are Critical, but those are DIM-005's territory.

**See Also:** DIM-005 (behavioral & integrity — this rule is structural; DIM-005 checks that the
structure actually works) · DIM-006 (hash-based change detection — used to trigger new records
for Type 2/Hybrid)

---

## DIM-005 — SCD Type 2 Behavioral & Data Integrity

**What This Rule Checks:** Change-detection logic actually triggers new records; old records are
properly closed on change; no duplicate current records; no invalid or overlapping effective date
ranges.

**Important note on the overlapping-date-range check:** The source checklist provides a single-
row predicate (`WHERE effective_start_date > effective_end_date`) which detects a malformed
single row. The more serious real-world failure is two separate rows for the same business key
whose date ranges *overlap each other* — this requires a cross-row check (self-join or window
function), not a single-row predicate. Both checks are covered below.

**Why It Matters:** Correct Type 2 structure (DIM-004) is a necessary but not sufficient
condition — the transformation logic must also behave correctly, or the structure is just
scaffolding around wrong data.

**How to Detect — Primary:** Check the change-detection condition — does it actually fire when a
relevant attribute changes? Check that both the close step and the insert step happen together,
atomically. Check whether a post-load validation confirms no duplicate current records and no
cross-row date overlaps.

**How to Detect — Optional Confirmation:** Both the single-row date-validity check and the
cross-row overlap check are useful against the live table as secondary confirmation. Cross-row
check specifically: self-join or `LAG()` over business key + `effective_start_date`.

**Compliant Pattern:** Change detection fires when tracked attributes change and not otherwise.
Close step and insert step happen atomically. Post-load confirms no duplicate current records
and no cross-row date overlaps.

**Violation Indicators:** A change-detection condition that never fires or fires too broadly ·
new record inserted without closing the old one · a date overlap confirmed by cross-row query.
*(Maps to Red Flag #12.)*

### ✅ Compliant Patterns

**1. Change detection fires only when tracked attributes actually change**

```sql
-- Hash of tracked columns: fires a new record only when address, city, or region changes
SELECT SHA2(CONCAT_WS('|', address, city, region), 256) AS type2_hash
FROM staging.customer_updates s
WHERE s.type2_hash != (SELECT type2_hash FROM gold.dim_customer WHERE customer_id = s.customer_id AND is_current = TRUE);
```

```python
tracked_cols = ["address", "city", "region"]
hash_expr = F.sha2(F.concat_ws("|", *tracked_cols), 256)
staging_df = staging_df.withColumn("type2_hash", hash_expr)
current_hashes = dim_df.filter("is_current = true").select("customer_id", F.col("type2_hash").alias("existing_hash"))
changes = staging_df.join(current_hashes, "customer_id").filter("type2_hash != existing_hash")
```

*Why good:* New history records only generate when tracked attributes change — non-tracked
attribute changes (Type 1 or just metadata) don't inflate the history. **Transferable pattern:**
change detection that's too broad (fires on every row every time) generates meaningless history;
one that's too narrow (never fires) is a Type 2 dimension that never actually tracks changes.

**2. Close and insert steps are atomic — both succeed or neither does**

```sql
BEGIN TRANSACTION;
  UPDATE gold.dim_customer SET effective_end_date = :end_date, is_current = FALSE
  WHERE customer_id = :customer_id AND is_current = TRUE;
  INSERT INTO gold.dim_customer VALUES (:new_row...);
COMMIT;
```

```python
# Delta Lake MERGE handles both close and insert in one atomic operation
(dim_table.alias("t").merge(new_records_df.alias("s"), condition)
    .whenMatchedUpdate(set={"effective_end_date": "s.change_date - 1", "is_current": "false"})
    .whenNotMatchedInsert(values={"*": "*"})
    .execute())
```

*Why good:* Either both operations succeed or neither does — no partial state where the old
record is closed but the new one doesn't exist yet, or vice versa. **Transferable pattern:**
Delta MERGE is the natural atomic container for Type 2 close-and-insert; plain UPDATE + INSERT
without a transaction can leave the dimension in a broken intermediate state.

**3. Cross-row date overlap check — the check the single-row predicate misses**

```sql
-- Cross-row overlap check: finds two records for the same customer whose date ranges overlap
SELECT a.customer_id, a.effective_start_date AS a_start, a.effective_end_date AS a_end,
  b.effective_start_date AS b_start, b.effective_end_date AS b_end
FROM gold.dim_customer a JOIN gold.dim_customer b
  ON a.customer_id = b.customer_id AND a.customer_key != b.customer_key
WHERE a.effective_start_date < COALESCE(b.effective_end_date, '9999-12-31')
  AND COALESCE(a.effective_end_date, '9999-12-31') > b.effective_start_date;
-- must return zero rows
```

```python
from pyspark.sql import Window
w = Window.partitionBy("customer_id").orderBy("effective_start_date")
dim_df = dim_df.withColumn("prev_end", F.lag("effective_end_date").over(w))
overlap = dim_df.filter(F.col("effective_start_date") < F.coalesce(F.col("prev_end"), F.lit("9999-12-31")))
assert overlap.count() == 0, "Cross-row date range overlaps found"
```

*Why good:* This is the check that catches Red Flag #12's actual failure mode — two records for
the same customer whose periods overlap. The single-row predicate (start > end) doesn't catch
this. **Transferable pattern:** a post-load Type 2 validation suite needs both checks: single-
row validity AND cross-row non-overlap.

### ❌ Violation Patterns

**1. Change detection condition never fires — dimension never adds history**

```sql
WHEN MATCHED AND s.type2_hash != t.type2_hash THEN UPDATE SET ...
-- but t.type2_hash was never populated on prior loads; always NULL; condition is always FALSE
```

```python
# Change detection condition references a column that's always NULL
dim_df = dim_df.filter(F.col("type2_hash") != staging_df["type2_hash"])
# if type2_hash is NULL in dim, this filter is always FALSE — no changes detected
```

*Why bad:* The dimension hasn't tracked a single change since it was loaded — it has Type 2
structure but Type 1 behavior. **Transferable pattern:** a change detection condition referencing
a NULL column is silently always-false; test the detection logic with a known change to confirm
it actually fires.

**2. New record inserted without closing the old one**

```sql
-- Close step is absent; only the insert happens
INSERT INTO gold.dim_customer VALUES (:new_key, :customer_id, ..., :start_date, NULL, TRUE, ...);
-- old record with is_current = TRUE is still present
```

```python
# Insert runs; close step was accidentally commented out or removed
new_row_df.write.format("delta").mode("append").saveAsTable("gold.dim_customer")
```

*Why bad:* Two records now have `is_current = TRUE` for the same customer — every `is_current = 1`
join returns two rows and doubles all downstream SUMs. **Transferable pattern:** the most common
and most consequential Type 2 failure — the insert half of close-then-insert running without
the close half.

**3. Single-row date predicate used, cross-row overlap missed**

```sql
-- Only check: WHERE effective_start_date > effective_end_date
-- This detects a malformed single row, but NOT the real Type 2 failure: two rows for the same
-- customer with overlapping (not individually malformed) date ranges.
SELECT customer_id FROM gold.dim_customer WHERE effective_start_date > effective_end_date;
```

*Why bad:* A closed record with `effective_end_date = 2024-01-14` and a new record with
`effective_start_date = 2024-01-13` (one-day overlap) passes the single-row check, but causes
every date-band join for 2024-01-13 to return two rows. **Transferable pattern:** validating a
Type 2 dimension requires both the single-row predicate AND the cross-row overlap check — one
checks internal consistency of each row, the other checks consistency across rows.

**Recommendation Templates:**
- Change detection never fires → "Verify that [hash column] is populated before the change
  detection comparison runs."
- Close step missing → "Add the close step (set `is_current = FALSE`, `effective_end_date`) in
  the same atomic operation as the new-record insert."
- Cross-row overlap → "Add a cross-row date overlap check after each Type 2 load — the single-
  row predicate doesn't catch overlapping ranges across separate records."

**Default Severity:** Critical, uniform — behavioral failures in Type 2 silently produce
duplicate current records or broken history that corrupt every downstream join.

**See Also:** DIM-004 (structural requirements — behavioral correctness depends on correct
structure being present) · DIM-006 (hash-based change detection mechanics, which DIM-005
depends on working correctly)

---

## DIM-006 — Hash-Based Change Detection Mechanics

**What This Rule Checks:** Which attributes go into the hash, audit columns excluded, null
handling consistent, column ordering fixed, trim/case applied before hashing.

**Why It Matters:** A hash that includes the wrong columns, or that handles NULLs or case
inconsistently, will fire change records when nothing tracked actually changed, or miss real
changes — either way producing wrong history.

**How to Detect — Primary:** Check whether the hash's column list matches exactly the set of
Type 2 tracked attributes (not more, not less). Check whether `ingestion_timestamp`,
`batch_id`, or any other audit/pipeline column is in the hash (it shouldn't be — these change
every run). Check whether the column ordering in the hash is fixed (not SELECT *, which could
change column order on schema evolution).

**How to Detect — Optional Confirmation:** None — hash construction is directly visible in code.

**Compliant Pattern:** Hash includes only business-attribute columns, in a fixed explicit order,
with consistent NULL handling and trimming applied before the hash computation.

**Violation Indicators:** Audit columns (`ingestion_timestamp`, `batch_id`) in the hash ·
`concat_ws` over `SELECT *` instead of an explicit column list · no NULL normalization before
hashing.

### ✅ Compliant Patterns

**1. Explicit column list, fixed ordering, audit columns excluded**

```sql
SHA2(CONCAT_WS('|', address, city, state, postal_code, country), 256) AS type2_hash
-- ingestion_timestamp, batch_id, created_timestamp DELIBERATELY excluded
```

```python
tracked_cols = ["address", "city", "state", "postal_code", "country"]  # explicit list, fixed order
hash_expr = F.sha2(F.concat_ws("|", *[F.col(c) for c in tracked_cols]), 256)
```

*Why good:* An explicit, ordered list ensures the hash is stable regardless of what other columns
exist or what order they appear in. **Transferable pattern:** hash inputs that depend on column
order derived from the table schema (e.g., `SELECT *`) will silently break if a column is added
or reordered.

**2. Nulls normalized before hashing**

```sql
SHA2(CONCAT_WS('|', COALESCE(address,''), COALESCE(city,''), COALESCE(state,'')), 256) AS type2_hash
```

```python
hash_expr = F.sha2(F.concat_ws("|",
    F.coalesce(F.col("address"), F.lit("")),
    F.coalesce(F.col("city"), F.lit("")),
    F.coalesce(F.col("state"), F.lit(""))), 256)
```

*Why good:* A NULL and an empty string hash the same way — a column that goes NULL→"" or ""→NULL
doesn't trigger a false change record. **Transferable pattern:** `CONCAT_WS` with a NULL value
produces the same hash as that column being absent from the result — normalizing first removes
this ambiguity.

**3. Case and trim standardized before hashing**

```sql
SHA2(CONCAT_WS('|', TRIM(UPPER(address)), TRIM(UPPER(city))), 256) AS type2_hash
```

```python
hash_expr = F.sha2(F.concat_ws("|",
    F.trim(F.upper(F.col("address"))),
    F.trim(F.upper(F.col("city")))), 256)
```

*Why good:* `"123 Main St"` and `" 123 MAIN ST "` produce the same hash — a whitespace or case
change at the source doesn't trigger a false new history record. **Transferable pattern:**
applying trim+upper (or trim+lower) before hashing collapses superficial formatting differences
into the same hash, preventing phantom history records from non-data changes.

### ❌ Violation Patterns

**1. Audit columns in the hash — fires new records on every run**

```sql
SHA2(CONCAT_WS('|', address, city, ingestion_timestamp, batch_id), 256) AS type2_hash
-- ingestion_timestamp changes every run; hash is different every run
```

```python
hash_expr = F.sha2(F.concat_ws("|", "address", "city", "ingestion_timestamp", "batch_id"), 256)
# every run produces a different hash; every customer gets a new Type 2 record every day
```

*Why bad:* `ingestion_timestamp` changes on every load — so the hash changes on every load —
so a new history record fires for every customer on every run, producing infinite history rows
with no actual attribute changes. **Transferable pattern:** any column that changes every run is
the same as a random seed in a hash — the hash loses all meaning as a change indicator.

**2. Hash over `SELECT *` — breaks on schema change**

```sql
SHA2(CONCAT_WS('|', *), 256) AS type2_hash  -- not valid syntax, but the intent is to hash all columns
```

```python
all_cols = staging_df.columns  # derived from current schema — could change
hash_expr = F.sha2(F.concat_ws("|", *[F.col(c) for c in all_cols]), 256)
```

*Why bad:* Adding a new column to the staging table changes the hash, even if none of the
tracked business attributes changed — every existing customer looks different, triggering mass
history records. **Transferable pattern:** column ordering and inclusion in a hash must be
explicit and fixed — any dynamic derivation from the table schema is an unstable foundation.

**3. No NULL normalization — NULL → value causes false positive**

```sql
SHA2(CONCAT_WS('|', address, city), 256) AS type2_hash
-- if address was NULL last run and is '' this run (or vice versa), CONCAT_WS produces different strings
```

```python
hash_expr = F.sha2(F.concat_ws("|", F.col("address"), F.col("city")), 256)
# NULL vs empty string in CONCAT_WS can produce different hashes even if the "real" value didn't change
```

*Why bad:* A source that sometimes sends `NULL` and sometimes sends `""` for an unchanged field
triggers phantom history records every time the NULL/empty representation flips.
**Transferable pattern:** NULL normalization before hashing is not optional — it's the minimum
required to prevent source-representation noise from generating false change records.

**Recommendation Templates:**
- Audit columns in hash → "Remove [ingestion_timestamp/batch_id] from the hash — these change
  every run and will fire a new history record for every entity every load."
- Dynamic column list → "Replace the dynamic column derivation with an explicit, fixed list of
  tracked business attributes."
- No NULL normalization → "Apply `COALESCE([col], '')` before hashing all nullable tracked
  columns."

**Default Severity:** High, uniform — bad hash mechanics produce phantom history (silent bloat)
or miss real changes (silent data gaps); both are wrong but not data-corrupting at the fact level.

**See Also:** DIM-005 (behavioral correctness — the hash fires the change-detection logic that
DIM-005 validates) · DIM-004 Scenario D (hybrid dimensions where hash column scope must be
restricted to Type 2 columns only)

---

## DIM-007 — Attribute Quality & Standardization

**What This Rule Checks:** Nulls in mandatory fields, invalid codes, inconsistent casing,
leading/trailing spaces, bad defaults, non-standard descriptions.

**Why It Matters:** Attribute quality in a dimension table affects every join and every filter
built on it — an inconsistent `customer_status` value like `Active` vs `ACTIVE` causes filters
that silently under-count.

**How to Detect — Primary:** Check whether the dimension build path applies the same
standardization discipline as SLV-001 to its non-key attributes. Check whether mandatory
dimension attributes (not just keys) have null checks. Check whether code/status columns are
mapped against a maintained reference list.

**How to Detect — Optional Confirmation:** Null counts and `DISTINCT` value queries against
the live table are useful secondary checks.

**Compliant Pattern:** Non-key mandatory attributes checked for nulls. String attributes
consistently cased and trimmed. Code/status mapped against a reference list with a visible
fallback.

**Violation Indicators:** Null values in non-key mandatory attributes flowing through to Gold ·
mixed-case status values in the same column · no trim applied to string attributes.

### ✅ Compliant Patterns

**1. Non-key mandatory attributes validated and quarantined**

```sql
CREATE OR REPLACE TABLE gold.dim_customer AS
SELECT * FROM silver.customer WHERE name IS NOT NULL AND region IS NOT NULL;
INSERT INTO quarantine.dim_customer_missing_attrs
SELECT * FROM silver.customer WHERE name IS NULL OR region IS NULL;
```

```python
valid_df = silver_df.filter(F.col("name").isNotNull() & F.col("region").isNotNull())
invalid_df = silver_df.filter(F.col("name").isNull() | F.col("region").isNull())
invalid_df.write.format("delta").mode("append").saveAsTable("quarantine.dim_customer_missing_attrs")
```

*Why good:* Mandatory attributes are enforced at the dimension boundary, with quarantine for
violations. **Transferable pattern:** the same quarantine-not-drop discipline SLV-003 requires
for keys applies equally to non-key mandatory attributes in dimensions.

**2. String attributes trimmed and case-standardized consistently**

```sql
SELECT customer_key, TRIM(UPPER(name)) AS name, TRIM(UPPER(city)) AS city,
  TRIM(UPPER(customer_status)) AS customer_status
FROM silver.customer;
```

```python
string_cols = ["name", "city", "customer_status"]
for c in string_cols:
    df = df.withColumn(c, F.trim(F.upper(F.col(c))))
```

*Why good:* `Active`, `ACTIVE`, and `active` all standardize to `ACTIVE` — a filter on
`customer_status = 'ACTIVE'` returns the correct count. **Transferable pattern:** dimensional
attributes used in filters must be case- and whitespace-standardized before they reach Gold —
the point at which consumers build and trust their filters.

**3. Code/status values mapped against a maintained reference list**

```sql
SELECT d.*, COALESCE(r.status_description, 'UNKNOWN: ' || d.customer_status) AS status_description
FROM silver.customer d LEFT JOIN ref.customer_status_codes r ON d.customer_status = r.status_code;
```

```python
ref_df = spark.table("ref.customer_status_codes")
df = df.join(ref_df, df.customer_status == ref_df.status_code, "left") \
       .withColumn("status_description", F.coalesce(F.col("status_description"),
                   F.concat(F.lit("UNKNOWN: "), F.col("customer_status"))))
```

*Why good:* Unrecognized codes surface as `UNKNOWN: [code]` rather than silently becoming NULL
or being dropped. **Transferable pattern:** same pattern as SLV-001's code-mapping with LEFT JOIN
+ visible fallback — just applied to dimension attributes instead of Silver columns.

### ❌ Violation Patterns

**1. Null in a non-key mandatory attribute silently flows to Gold**

```sql
CREATE OR REPLACE TABLE gold.dim_customer AS
SELECT customer_key, customer_id, name, region FROM silver.customer;
-- some rows have NULL region; no check, no quarantine
```

```python
df = silver_df.select("customer_key", "customer_id", "name", "region")
df.write.saveAsTable("gold.dim_customer")  # NULL region rows pass through unchallenged
```

*Why bad:* Reports grouped by `region` will have a silent NULL bucket that most BI tools either
silently exclude or aggregate as "Unknown" without flagging it. **Transferable pattern:** null
mandatory non-key attributes in a dimension are the same category of gap as null keys — they
affect every downstream grouping and filter built on them.

**2. Mixed case in a status column breaks filters**

```sql
-- Source data has 'Active', 'ACTIVE', 'active' all representing the same status
CREATE OR REPLACE TABLE gold.dim_customer AS SELECT * FROM silver.customer;
-- no trim/upper applied; all three variations persist in Gold
```

```python
df = silver_df  # no .withColumn(col, F.upper/F.trim) anywhere
df.write.saveAsTable("gold.dim_customer")
```

*Why bad:* `WHERE customer_status = 'ACTIVE'` returns only the rows with exactly `ACTIVE` —
`Active` and `active` are silently excluded. **Transferable pattern:** mixed case in an attribute
used for filtering is invisible until a report produces a suspiciously low count.

**3. Attributes not trimmed — trailing spaces cause silent filter mismatches**

```sql
SELECT * FROM gold.dim_customer WHERE name = 'Smith';
-- returns 0 rows because the stored value is 'Smith ' (trailing space)
```

```python
df = silver_df.select("customer_key", "name")  # name never trimmed
df.write.saveAsTable("gold.dim_customer")
```

*Why bad:* A trailing space is invisible in most BI tools but causes filter/join mismatches that
are extremely hard to diagnose. **Transferable pattern:** untrimmed string attributes in
dimension tables cause silent join failures that look like missing data — the trim cost is
negligible compared to the debugging cost.

**Recommendation Templates:**
- Null mandatory attribute → "Add a null check and quarantine step for [attribute] — NULL values
  here silently affect every downstream grouping on this column."
- Mixed case → "Apply `TRIM(UPPER([column]))` to [status column] before loading to Gold."
- Trailing spaces → "Apply `TRIM([column])` to all string attributes before loading to Gold."

**Default Severity:** Medium, uniform — attribute quality issues affect filter correctness but
typically surface in report counts rather than causing silent totals inflation.

**See Also:** SLV-001 (standardization at Silver, which dimension tables should also enforce) ·
GEN-004 (data quality generally)

---

## Quick Reviewer Self-Check

Before a deeper read, these should have quick answers:

- Is there exactly one current record per business key?
- Are surrogate keys stable and deterministic (not ROW_NUMBER)?
- Does the Type 2 dimension have all 5 required structural columns?
- Is there an unknown/default member for orphaned fact lookups?
- Does the Type 2 change detection actually fire on tracked attribute changes?
- Are hash inputs limited to business attributes (no audit columns)?

---

## Rule Recap

- **DIM-001** — Surrogate Key Generation & Stability
- **DIM-002** — Unknown / Default Member Handling
- **DIM-003** — Business Key Uniqueness
- **DIM-004** — SCD Type Classification & Type 2 Structure *(4 scenarios: Type 1 / Type 2 / Type 3 / Hybrid)*
- **DIM-005** — SCD Type 2 Behavioral & Data Integrity
- **DIM-006** — Hash-Based Change Detection Mechanics
- **DIM-007** — Attribute Quality & Standardization

