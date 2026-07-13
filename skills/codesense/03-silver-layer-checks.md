# Silver Layer Checks

Silver should contain cleaned, conformed, and reusable data — the first layer multiple
downstream consumers are expected to trust without re-validating it themselves. Every check
here is stricter than the equivalent Bronze check, by design.

## Table of Contents

- [SLV-001 — Standardization](#slv-001--standardization)
- [SLV-002 — Deduplication Logic](#slv-002--deduplication-logic)
- [SLV-003 — Silver-Level Data Quality](#slv-003--silver-level-data-quality)
- [Rule Recap](#rule-recap)

---

## SLV-001 — Standardization

**What This Rule Checks:** Data type standardization, date/timestamp normalization, consistent
time zone handling, column naming standards, code mapping correctness, explicit invalid-value
handling.

**Why It Matters:** Standardization is what lets multiple downstream consumers trust the same
column to mean the same thing — if Silver doesn't do this consistently, every consumer ends up
re-deriving its own version, and those versions drift apart.

**How to Detect — Primary:** Check whether type casting is applied explicitly and consistently,
not left as whatever Bronze happened to land. Check whether timestamp columns are converted to
one explicit time zone, not just renamed to imply standardization. Check whether code-to-
description mappings use a join type that surfaces unmapped values rather than silently dropping
or nulling them.

**How to Detect — Optional Confirmation:** None — type, naming, and join-type choices are all
directly visible in the transformation code.

**Compliant Pattern:** Explicit casting to a consistent target type. Explicit time zone
conversion, not an implicit rename. Code mappings use a left join with a visible fallback for
unmapped values.

**Violation Indicators:** Columns left in source types with no casting · a column renamed to
imply standardization without actual conversion · an inner join to a reference/lookup table that
silently drops unmatched rows.

### ✅ Compliant Patterns

**1. Explicit, consistent type casting**

```sql
CREATE OR REPLACE TABLE silver.orders AS
SELECT
  order_id,
  CAST(order_date AS DATE) AS order_date,
  CAST(amount AS DECIMAL(18,2)) AS amount
FROM bronze.orders;
```

```python
df = (df.withColumn("order_date", F.to_date("order_date"))
        .withColumn("amount", F.col("amount").cast("decimal(18,2)")))
```

*Why good:* Every downstream consumer of `silver.orders` gets the same, predictable types — no
one has to guess whether `amount` is a string or a float. **Transferable pattern:** type casting
belongs exactly once, at Silver, applied consistently — not left to whichever downstream query
happens to need it first.

**2. Time zone normalized explicitly, not implied by a rename**

```sql
SELECT *, to_utc_timestamp(created_at_local, source_timezone) AS created_at_utc
FROM bronze.orders;
```

```python
df = df.withColumn("created_at_utc", F.to_utc_timestamp(F.col("created_at_local"), F.col("source_timezone")))
```

*Why good:* Every timestamp in Silver is in one consistent zone, so later comparisons or
aggregations across sources don't need to re-derive the conversion. **Transferable pattern:**
normalize time zones once, explicitly, at the layer responsible for standardization.

**3. Code mapping with an explicit, visible fallback for unmapped values**

```sql
SELECT o.*, COALESCE(s.status_description, 'UNKNOWN_CODE: ' || o.status_code) AS status_description
FROM bronze.orders o LEFT JOIN ref.status_codes s ON o.status_code = s.status_code;
```

```python
df = orders_df.join(status_codes_df, "status_code", "left") \
    .withColumn("status_description", F.coalesce(F.col("status_description"), F.concat(F.lit("UNKNOWN_CODE: "), F.col("status_code"))))
```

*Why good:* A code that doesn't match any known mapping is flagged visibly instead of silently
becoming NULL or being dropped by an inner join. **Transferable pattern:** code-to-description
mapping needs an explicit fallback for unrecognized values — silence on a mapping miss is itself
a data quality bug waiting to happen.

### ❌ Violation Patterns

**1. No casting applied — types carried forward unchanged from Bronze**

```sql
CREATE OR REPLACE TABLE silver.orders AS
SELECT order_id, order_date, amount  -- still STRING types from Bronze
FROM bronze.orders;
```

```python
df = spark.table("bronze.orders").select("order_id", "order_date", "amount")
# no .cast() or .to_date() applied anywhere
```

*Why bad:* Every downstream consumer now has to independently figure out and apply its own
casting, and different consumers may do it differently. **Transferable pattern:** deferring
standardization past Silver pushes the same casting decision onto every consumer separately,
multiplying the chance of inconsistency.

**2. Rename implies standardization that never actually happened**

```sql
SELECT *, created_at_local AS created_at  -- renamed, but never converted to a common zone
FROM bronze.orders;
```

```python
df = df.withColumnRenamed("created_at_local", "created_at")  # no timezone conversion happens
```

*Why bad:* The column name now implies a standardized timestamp, but the underlying value is
still whatever local zone the source happened to use. **Transferable pattern:** renaming a
column to look standardized without performing the standardization is worse than leaving the
original name — it actively signals something false.

**3. Inner join to a lookup table silently drops unmatched rows**

```sql
SELECT o.*, s.status_description
FROM bronze.orders o JOIN ref.status_codes s ON o.status_code = s.status_code;
-- any order with a status_code not in ref.status_codes is dropped entirely
```

```python
df = orders_df.join(status_codes_df, "status_code")  # default inner join
# orders with an unrecognized status_code simply disappear from the result
```

*Why bad:* An order with a new or malformed status code doesn't get an "UNKNOWN" description —
it vanishes from Silver entirely. **Transferable pattern:** an inner join used for code lookup
silently filters the dataset by lookup-table coverage — the inverse of Compliant Pattern 3, and
a more dangerous failure mode since it's row loss, not just a bad label.

**Recommendation Templates:**
- Missing casting → "Apply explicit casting on [column] to the standard type, at Silver, rather
  than deferring to downstream consumers."
- Implied-not-actual standardization → "Convert [timestamp column] to a single explicit time
  zone — don't just rename it to imply standardization."
- Row-dropping join → "Replace the INNER JOIN to [reference table] with a LEFT JOIN plus an
  explicit fallback, so unrecognized values don't silently disappear."

**Default Severity:**

| Facet | Severity | Basis |
|---|---|---|
| Code-mapping row loss (inner join) | Critical | Silent row loss, not just a labeling issue |
| Type/timezone standardization inconsistency | High | Incorrect results that would likely surface in reconciliation |
| Column naming convention | Low | Maintainability only, no correctness impact |

**See Also:** GEN-004 (data quality generally) · SQL-003 (null/`COALESCE` handling, directly
relevant to the fallback pattern here)

---

## SLV-002 — Deduplication Logic

**What This Rule Checks:** `ROW_NUMBER()`-style dedup correctness — correct partition key,
deterministic ordering, tie-breaker presence, documented business rules.

**Why It Matters:** Deduplication logic that looks complete but has a flaw in its ordering,
partition key, or documentation can silently produce a different result on every rerun, or
silently merge records that shouldn't be merged — either way, the bug is invisible until
something downstream doesn't reconcile.

**How to Detect — Primary:** Check whether the partition key actually matches the table's real
business-key grain. Check whether the ordering clause includes a deterministic tie-breaker, not
just a primary sort column that could tie. Check whether a comment states the business rule
("most recent wins," etc.) the dedup logic is implementing.

**How to Detect — Optional Confirmation:** The checklist's own current-record duplicate-check
pattern (`GROUP BY ... HAVING COUNT(*) > 1` on the post-dedup result) is a reasonable spot-check
to confirm dedup actually worked — secondary, not primary.

**Compliant Pattern:** Partition key matches the real business-key grain (composite if needed).
Ordering includes a deterministic tie-breaker. A comment states the business rule the dedup
implements.

**Violation Indicators:** No tie-breaker in the ordering clause · partition key narrower than the
actual business key · correct-looking SQL with no comment stating the intended rule. *(Maps to
Red Flag #3.)*

### ✅ Compliant Patterns

**1. Correct partition key, deterministic order, explicit tie-breaker**

```sql
SELECT * FROM (
  SELECT *, ROW_NUMBER() OVER (
    PARTITION BY customer_id
    ORDER BY updated_at DESC, ingestion_timestamp DESC
  ) AS rn
  FROM staging.customer_raw
) WHERE rn = 1;
```

```python
w = Window.partitionBy("customer_id").orderBy(F.col("updated_at").desc(), F.col("ingestion_timestamp").desc())
df = df.withColumn("rn", F.row_number().over(w)).filter(F.col("rn") == 1)
```

*Why good:* The partition key matches the actual business-key grain, ordering is deterministic,
and the `ingestion_timestamp` tie-breaker guarantees a single winner even when two records share
the exact same `updated_at`. **Transferable pattern:** a dedup window needs correct partition
grain, a primary deterministic order, and a tie-breaker together — missing any one reintroduces
ambiguity, regardless of the API expressing the window.

**2. Documented business rule behind the dedup choice**

```sql
-- Business rule: when a customer record is updated multiple times in one batch, the most
-- recently updated version wins; if tied, the latest-ingested version wins.
SELECT * FROM (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY updated_at DESC, ingestion_timestamp DESC) AS rn
  FROM staging.customer_raw
) WHERE rn = 1;
```

```python
# Business rule: most recently updated version wins; ties broken by latest ingestion.
w = Window.partitionBy("customer_id").orderBy(F.col("updated_at").desc(), F.col("ingestion_timestamp").desc())
df = df.withColumn("rn", F.row_number().over(w)).filter(F.col("rn") == 1)
```

*Why good:* The comment states the business rule the dedup logic implements, so a reviewer can
verify intent against implementation. **Transferable pattern:** dedup logic encodes a business
decision about which version "wins" — that decision deserves the same documentation discipline
GEN-001 requires for any other business rule in code.

**3. Composite business key used as the partition**

```sql
SELECT * FROM (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY source_system, customer_id ORDER BY updated_at DESC) AS rn
  FROM staging.customer_raw
) WHERE rn = 1;
```

```python
w = Window.partitionBy("source_system", "customer_id").orderBy(F.col("updated_at").desc())
df = df.withColumn("rn", F.row_number().over(w)).filter(F.col("rn") == 1)
```

*Why good:* `customer_id` alone isn't unique across source systems, so partitioning on the
composite key produces correct per-business-key groupings instead of accidentally merging
unrelated customers. **Transferable pattern:** a dedup partition key has to match the table's
actual business-key grain — the same principle DIM-003 applies to dimension uniqueness, here
applied to a dedup window.

### ❌ Violation Patterns

**1. No tie-breaker — result isn't actually deterministic**

```sql
SELECT * FROM (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY updated_at DESC) AS rn
  FROM staging.customer_raw
) WHERE rn = 1;
-- if two rows share the exact same updated_at, which one "wins" is undefined
```

```python
w = Window.partitionBy("customer_id").orderBy(F.col("updated_at").desc())  # no secondary sort column
df = df.withColumn("rn", F.row_number().over(w)).filter(F.col("rn") == 1)
```

*Why bad:* When two records tie on `updated_at`, which one survives can vary between runs — the
dedup result isn't actually deterministic, even though the pipeline looks complete.
**Transferable pattern:** an ordering clause with no tie-breaker is only deterministic by luck —
it will eventually produce a different "winner" on a rerun of the exact same data.

**2. Partition key narrower than the real business key**

```sql
SELECT * FROM (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY updated_at DESC) AS rn
  FROM staging.customer_raw
) WHERE rn = 1;
-- customer_id alone, even though it's only unique combined with source_system
```

```python
w = Window.partitionBy("customer_id").orderBy(F.col("updated_at").desc())
# two different customers from two different source systems, who happen to share a
# customer_id, get collapsed into one row
```

*Why bad:* Two genuinely different customers from different source systems silently merge into
one record, because the partition key doesn't match the real business-key grain.
**Transferable pattern:** a dedup window partitioned on the wrong grain doesn't fail loudly — it
silently combines records that shouldn't be combined, the inverse of Compliant Pattern 3.

**3. Correct SQL, no documented business rule**

```sql
SELECT * FROM (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY updated_at DESC, ingestion_timestamp DESC) AS rn
  FROM staging.customer_raw
) WHERE rn = 1;
-- correct, but nothing states whether "most recent" should mean updated_at or something else
```

```python
w = Window.partitionBy("customer_id").orderBy(F.col("updated_at").desc(), F.col("ingestion_timestamp").desc())
df = df.withColumn("rn", F.row_number().over(w)).filter(F.col("rn") == 1)
# same gap — no comment stating the intended business rule
```

*Why bad:* The SQL can be correct while still being unreviewable — a reviewer can't verify the
ordering matches the intended business rule if that rule was never stated. **Transferable
pattern:** correct dedup logic without a documented rule is unverifiable, not just
undocumented — the same risk GEN-001 flags for any undocumented business decision, here at its
highest-stakes application.

**Recommendation Templates:**
- No tie-breaker → "Add a deterministic tie-breaker column (e.g., `ingestion_timestamp`) to the
  ordering clause so results don't vary between runs."
- Wrong partition grain → "Verify the partition key matches the actual business-key grain —
  [column] alone may not be unique; consider [composite key]."
- Undocumented rule → "Add a comment stating the business rule this dedup logic implements."

**Default Severity:** Critical, uniform — matches Red Flag #3's anchor directly; a dedup flaw is
silent and corrupts the foundational layer every downstream consumer trusts.

**See Also:** DIM-003 (the same business-key-grain principle, applied to dimension uniqueness) ·
FCT-006 (the transactional/fact-table version of duplicate prevention)

---

## SLV-003 — Silver-Level Data Quality

**What This Rule Checks:** Stronger-than-Bronze data quality — mandatory business keys, valid
statuses, valid relationships, duplicate prevention, basic referential validations.

*This rule intensifies GEN-004's general data-quality principle specifically for Silver — a null
or unvalidated value that's correctly tolerated at Bronze (raw data, unfiltered) becomes
incorrect to carry forward unchanged once a table is meant to be reused by multiple downstream
consumers.*

**Why It Matters:** Silver is the first layer multiple consumers are expected to trust without
re-validating it themselves — a gap here doesn't just affect one pipeline, it propagates into
every join and report built on top of this table.

**How to Detect — Primary:** Check whether a rule that's correctly absent at Bronze (no
filtering of nulls/invalid values) has been deliberately added at Silver, not just carried
forward unchanged. Check whether relationships to other Silver tables (foreign-key-style
references) are validated before write, with orphaned rows routed to quarantine rather than
passed through silently.

**How to Detect — Optional Confirmation:** A `LEFT JOIN ... WHERE related.key IS NULL`-style
query against the live tables can confirm a suspected orphaned-reference issue — secondary
confirmation, not the primary check.

**Compliant Pattern:** Business keys enforced as non-null at Silver, with violations quarantined.
Referential integrity validated against related Silver tables before write. Status/domain
validation enforced, not just computed and ignored.

**Violation Indicators:** Bronze's tolerance for nulls carried forward unchanged into Silver ·
no referential check against related tables · a validity flag computed but never filtered on.

### ✅ Compliant Patterns

**1. Business key enforced as non-null, with quarantine**

```sql
CREATE OR REPLACE TABLE silver.customer AS
SELECT * FROM bronze.customer WHERE customer_id IS NOT NULL;

INSERT INTO quarantine.customer_no_key
SELECT * FROM bronze.customer WHERE customer_id IS NULL;
```

```python
valid_df = bronze_df.filter(F.col("customer_id").isNotNull())
invalid_df = bronze_df.filter(F.col("customer_id").isNull())
invalid_df.write.format("delta").mode("append").saveAsTable("quarantine.customer_no_key")
valid_df.write.saveAsTable("silver.customer")
```

*Why good:* Bronze correctly let a null business key through as valid raw data, but Silver is
where that null becomes unacceptable for reuse — and the excluded row is quarantined, not
silently dropped. **Transferable pattern:** a rule correctly absent at Bronze becomes correctly
mandatory at Silver — the same value, two different correct treatments depending on layer.

**2. Referential integrity validated before write**

```sql
SELECT COUNT(*) AS orphaned_orders
FROM silver.orders o LEFT JOIN silver.customer c ON o.customer_id = c.customer_id
WHERE c.customer_id IS NULL;
-- a non-zero result halts the load and routes orphaned rows to quarantine
```

```python
orphaned = orders_df.join(customer_df, "customer_id", "left_anti")
if orphaned.count() > 0:
    orphaned.write.format("delta").mode("append").saveAsTable("quarantine.orders_orphaned_customer")
    raise PipelineDataQualityError(f"{orphaned.count()} orders reference a non-existent customer")
```

*Why good:* An order referencing a customer that doesn't exist in Silver is caught before it can
confuse every downstream join against this table. **Transferable pattern:** validating that a
relationship actually resolves, before write, is exactly what makes a table reliable enough for
multiple downstream consumers.

**3. Valid-status enforcement framed explicitly as a Silver responsibility**

```sql
-- Bronze captures every status code as-is, including malformed ones; Silver is where only
-- recognized statuses are allowed through to protect downstream consumers.
SELECT * FROM bronze.orders WHERE order_status IN (SELECT status_code FROM ref.valid_statuses);
```

```python
valid_statuses = [r.status_code for r in spark.table("ref.valid_statuses").collect()]
df = bronze_df.filter(F.col("order_status").isin(valid_statuses))
```

*Why good:* The comment makes explicit that this enforcement is a deliberate Silver-layer
responsibility, not something that should have happened at Bronze. **Transferable pattern:**
Silver's stronger checks earn their value because they're the first layer multiple consumers
actually rely on.

### ❌ Violation Patterns

**1. Bronze's null tolerance carried forward unchanged**

```sql
CREATE OR REPLACE TABLE silver.customer AS
SELECT * FROM bronze.customer;
-- identical to the Bronze load — no null-key filtering or quarantine added
```

```python
df = spark.table("bronze.customer")
df.write.saveAsTable("silver.customer")
```

*Why bad:* A null business key that was correctly tolerated as raw data at Bronze is now
silently present in the layer every downstream consumer trusts as clean. **Transferable
pattern:** copying Bronze's tolerance forward unchanged means Silver never actually became
"stronger than Bronze" — it's the same data with a different name.

**2. No referential integrity check — orphaned keys flow through silently**

```sql
CREATE OR REPLACE TABLE silver.orders AS
SELECT * FROM bronze.orders;
-- no check anywhere that customer_id actually exists in silver.customer
```

```python
df = spark.table("bronze.orders")
df.write.saveAsTable("silver.orders")
```

*Why bad:* Every downstream join from `silver.orders` to `silver.customer` will silently drop or
null-out these orphaned rows, and nobody decided that should happen. **Transferable pattern:**
skipping referential validation at Silver pushes the consequence of a broken relationship onto
every future consumer's join, instead of catching it once, here.

**3. Validity flag computed but never enforced**

```sql
SELECT *,
  CASE WHEN order_status NOT IN (SELECT status_code FROM ref.valid_statuses) THEN TRUE ELSE FALSE END AS is_invalid_status
FROM bronze.orders;
-- the flag is stored, but invalid rows still flow into silver.orders unfiltered
```

```python
valid_statuses = [r.status_code for r in spark.table("ref.valid_statuses").collect()]
df = df.withColumn("is_invalid_status", ~F.col("order_status").isin(valid_statuses))
# is_invalid_status is computed but never filtered on
```

*Why bad:* A flag column nobody is required to check before consuming the table provides the
appearance of a control without its substance. **Transferable pattern:** a computed validity
flag is not the same thing as actually excluding or quarantining the rows it identifies — this
is GEN-004's "detection without enforcement" gap, recurring here at Silver.

**Recommendation Templates:**
- Tolerance copied from Bronze → "Add explicit non-null/quarantine enforcement on [business key]
  at Silver — Bronze's tolerance shouldn't carry forward unchanged."
- Missing referential check → "Add a referential integrity check against [related table] before
  this write, routing orphaned rows to quarantine."
- Detection without enforcement → "This validity flag isn't filtered on anywhere — either
  exclude/quarantine invalid rows, or remove the flag."

**Default Severity:**

| Facet | Severity | Basis |
|---|---|---|
| Referential integrity gap | Critical | Silently corrupts every downstream join against this table |
| Business-key nullability carried forward | Critical | Foundational — every consumer assumes this is already resolved |
| Status validation computed but not enforced | High | Visible eventually, but not as immediately corrupting |

**See Also:** GEN-004 (the general data-quality principle this rule intensifies for Silver) ·
SLV-002 (duplicate prevention, already its own rule) · BRZ-004 (the Bronze-layer counterpart,
where the same tolerance is correct rather than a violation)

---

## Rule Recap

- **SLV-001** — Standardization
- **SLV-002** — Deduplication Logic
- **SLV-003** — Silver-Level Data Quality
