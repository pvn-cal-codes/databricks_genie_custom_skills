# Fact Table Checks

Fact tables record business events at a defined grain. These checks verify that grain is
maintained, dimension keys resolve correctly (including for late-arriving records), measures
are calculated correctly per their additivity type, and duplicates are prevented — the full
stack a fact table needs before Gold can safely aggregate over it.

## Table of Contents

- [FCT-001 — Grain Definition & Maintenance](#fct-001--grain-definition--maintenance)
- [FCT-002 — Dimension Key Resolution & Join Correctness](#fct-002--dimension-key-resolution--join-correctness)
- [FCT-003 — SCD Type 2 Date-Effective Joins](#fct-003--scd-type-2-date-effective-joins)
- [FCT-004 — Unknown / Late-Arriving Dimension Handling](#fct-004--unknown--late-arriving-dimension-handling)
- [FCT-005 — Measure Calculation Correctness & Additivity](#fct-005--measure-calculation-correctness--additivity)
- [FCT-006 — Duplicate Fact Prevention](#fct-006--duplicate-fact-prevention)
- [FCT-007 — Aggregation Logic & Fan-Out Prevention](#fct-007--aggregation-logic--fan-out-prevention)
- [Quick Reviewer Self-Check](#quick-reviewer-self-check)
- [Rule Recap](#rule-recap)

---

## FCT-001 — Grain Definition & Maintenance

**What This Rule Checks:** Grain documented; code maintains it; awareness that joins can
multiply rows and aggregations must sit at the right level.

**Why It Matters:** A fact table whose grain isn't documented becomes ambiguous as it grows —
and a grain that's accidentally violated (by a row-multiplying join) is invisible until
aggregations produce wrong totals.

**How to Detect — Primary:** Check whether the table carries a DDL-level COMMENT stating its
grain. Check whether any join in the build path could return more than one row per fact event
(a potential grain violation). Check whether any aggregation is applied at a level that matches
the stated grain.

**How to Detect — Optional Confirmation:** `COUNT(*) vs COUNT(DISTINCT [transaction_key])` on
the live table confirms whether the grain is actually enforced.

**Compliant Pattern:** Grain stated in DDL COMMENT. Joins verified as non-multiplying before
the fact is written. Aggregations match the stated grain.

**Violation Indicators:** No DDL-level grain documentation · a join to a dimension with no
cardinality guard. *(Maps to Red Flag #10.)*

### ✅ Compliant Patterns

**1. Grain stated at DDL level**

```sql
CREATE TABLE silver.fact_sales
COMMENT 'Grain: one row per sale transaction (sale_id). Each row represents one line item.'
AS SELECT ...;
```

```python
spark.sql("ALTER TABLE silver.fact_sales SET TBLPROPERTIES "
          "('comment' = 'Grain: one row per sale_id. One line item per row.')")
```

*Why good:* The grain is part of the table's contract — any consumer who runs `DESCRIBE EXTENDED`
sees it without needing to find the build notebook. **Transferable pattern:** grain stated at
DDL level travels with the table; a comment in the build notebook doesn't.

**2. Row count verified post-join to confirm grain isn't violated**

```sql
-- verify: row count after joining dims equals row count before
SELECT COUNT(*) FROM (
  SELECT f.sale_id FROM silver.fact_sales f
  LEFT JOIN gold.dim_customer d ON f.customer_key = d.customer_key AND d.is_current = 1
  LEFT JOIN gold.dim_product p ON f.product_key = p.product_key
) = (SELECT COUNT(*) FROM silver.fact_sales);
```

```python
pre_join_count = fact_df.count()
post_join_count = fact_df.join(dim_customer_df.filter("is_current = 1"), "customer_key", "left") \
                          .join(dim_product_df, "product_key", "left").count()
assert pre_join_count == post_join_count, "Dimension joins multiplied rows — grain violated"
```

*Why good:* A count check after joining dimensions catches a fan-out before the fact table is
written. **Transferable pattern:** comparing pre-join to post-join row count is the cheapest way
to confirm no join multiplied the fact's grain.

**3. Aggregation applied only at the stated grain**

```sql
-- Grain: one row per customer per month.
INSERT INTO gold.fact_customer_monthly
SELECT customer_id, DATE_TRUNC('MONTH', sale_date) AS sale_month, SUM(sale_amount) AS monthly_total
FROM silver.fact_sales GROUP BY customer_id, DATE_TRUNC('MONTH', sale_date);
-- GROUP BY exactly matches declared grain
```

```python
result = (fact_df
    .withColumn("sale_month", F.date_trunc("MONTH", "sale_date"))
    .groupBy("customer_id", "sale_month")
    .agg(F.sum("sale_amount").alias("monthly_total")))
```

*Why good:* The `GROUP BY` matches the declared grain exactly — nothing extra, nothing missing.
**Transferable pattern:** this is GLD-002's "GROUP BY matches stated grain" principle applied
during the fact build step, not just consumption.

### ❌ Violation Patterns

**1. No grain documentation**

```sql
CREATE OR REPLACE TABLE silver.fact_sales AS
SELECT sale_id, customer_key, product_key, sale_date, sale_amount FROM staging.sales;
-- no COMMENT, no grain statement anywhere in the build path
```

```python
df.write.saveAsTable("silver.fact_sales")  # no tblproperties, no comment notebook
```

*Why bad:* Is this one row per invoice? One per line item? Per customer per day? Every consumer
has to answer this by inspection. **Transferable pattern:** an undocumented grain makes every
subsequent aggregation a gamble on an untested assumption.

**2. Join multiplies rows without a guard**

```sql
INSERT INTO silver.fact_sales
SELECT f.*, d.customer_name
FROM staging.sales f
JOIN gold.dim_customer d ON f.customer_id = d.customer_id;
-- dim_customer is Type 2; no is_current filter — one fact row becomes N rows (N = history records)
```

```python
result = fact_df.join(dim_customer_df, "customer_id")  # no is_current, no date band, no guard
```

*Why bad:* The join inflates every fact row by the number of history records for each customer —
grain is silently violated on every rerun after the first history record is generated.
**Transferable pattern:** any join to a non-unique lookup has the potential to multiply the
grain; the check must happen before the write.

**3. Aggregation at wrong grain collapses detail needed downstream**

```sql
-- Grain should be: one row per sale transaction
INSERT INTO silver.fact_sales
SELECT customer_id, sale_date, SUM(sale_amount) AS daily_total
FROM staging.sales GROUP BY customer_id, sale_date;
-- collapsed to customer+day — individual transaction detail is gone
```

```python
result = staging_df.groupBy("customer_id", "sale_date").agg(F.sum("sale_amount").alias("daily_total"))
result.write.saveAsTable("silver.fact_sales")  # transaction grain collapsed before it needed to be
```

*Why bad:* Collapsing transaction-level detail at Silver prevents any downstream consumer from
re-disaggregating — return analysis, fraud detection, or line-item reconciliation all require
what was discarded here. **Transferable pattern:** aggregating too early in the pipeline destroys
information irreversibly — the same root cause as BRZ-004's transformation-at-Bronze violation.

**Recommendation Templates:**
- No grain documentation → "Add a DDL-level COMMENT stating the grain of this table."
- Row-multiplying join → "Add a post-join row-count check, or add a cardinality guard to the
  join condition, before writing the fact."
- Wrong-grain aggregation → "Verify the grain before aggregating — collapsing [transaction_id]
  to [customer+day] permanently discards detail that may be needed downstream."

**Default Severity:** High, uniform — a violated grain causes incorrect aggregations but the
cause isn't immediately obvious.

**See Also:** GLD-002 (grain documentation and aggregation correctness at Gold consumption) ·
FCT-007 (fan-out/aggregation violations)

---

## FCT-002 — Dimension Key Resolution & Join Correctness

**What This Rule Checks:** Fact table joins to dimension surrogate keys correctly, using the
correct business key in the join condition.

**Why It Matters:** Joining to the wrong key in a fact build puts the wrong dimension surrogate
on every affected row — every downstream Gold report will attribute those facts to the wrong
entity.

**How to Detect — Primary:** Check whether the join uses the dimension's surrogate key (output
column) as the SELECT target, with the business key used only in the join predicate. Check
whether composite business keys are used with all components. Check whether the join is a LEFT
JOIN where late-arriving dimension records are possible.

**How to Detect — Optional Confirmation:** None — key resolution is visible from the SQL/code.

**Compliant Pattern:** Business key used in the ON clause; surrogate key selected into the fact.
Full composite key used where applicable. LEFT JOIN where not all dimension records are
guaranteed to exist at load time.

**Violation Indicators:** Dimension natural key carried into the fact instead of the surrogate ·
INNER JOIN where late-arriving records are possible.

### ✅ Compliant Patterns

**1. Business key in join predicate, surrogate key in SELECT target**

```sql
SELECT f.sale_id, f.sale_date, f.sale_amount,
  d.customer_key,  -- surrogate into the fact
  f.customer_id    -- natural key optionally retained for auditability
FROM staging.sales f
LEFT JOIN gold.dim_customer d ON f.customer_id = d.customer_id AND d.is_current = 1;
```

```python
result = (staging_df.alias("f")
    .join(dim_customer_df.filter("is_current = 1").alias("d"),
          F.col("f.customer_id") == F.col("d.customer_id"), "left")
    .select("f.sale_id", "f.sale_date", "f.sale_amount", "d.customer_key"))
```

*Why good:* The surrogate key (`customer_key`) lands in the fact — not the natural key that could
change or be reused. **Transferable pattern:** dimension keys in fact tables should always be
surrogates, resolved via the business key join — the natural key is the lookup, the surrogate is
the result.

**2. Full composite business key used in the join predicate**

```sql
SELECT f.*, d.customer_key
FROM staging.sales f
LEFT JOIN gold.dim_customer d
  ON f.customer_id = d.customer_id AND f.source_system = d.source_system AND d.is_current = 1;
-- both components of the composite key used in the ON clause
```

```python
result = (staging_df.alias("f")
    .join(dim_df.filter("is_current = 1").alias("d"),
          (F.col("f.customer_id") == F.col("d.customer_id")) &
          (F.col("f.source_system") == F.col("d.source_system")), "left")
    .select("f.*", "d.customer_key"))
```

*Why good:* The full composite key is used — CRM's `CUST_001` doesn't accidentally resolve to
ERP's `CUST_001`'s surrogate. **Transferable pattern:** same composite-key discipline as
DIM-003, applied here at the fact-build join step.

**3. Verified key lookup with post-join null count**

```sql
SELECT COUNT(*) AS unresolved
FROM silver.fact_sales WHERE customer_key IS NULL;
-- a non-zero result is logged for investigation (late-arriving dimension records)
```

```python
unresolved = result_df.filter(F.col("customer_key").isNull()).count()
if unresolved > 0:
    log_warning(f"{unresolved} fact rows have unresolved customer_key — may be late-arriving")
```

*Why good:* Unresolved keys are flagged for investigation after load — they'll resolve to
`customer_key = -1` (unknown member) but the count tells someone this needs attention.
**Transferable pattern:** a non-zero unresolved count after load is an operational signal, not
a failure — but only if someone's looking at it.

### ❌ Violation Patterns

**1. Natural key carried into fact instead of surrogate**

```sql
SELECT sale_id, customer_id, product_id, sale_date, sale_amount
FROM staging.sales;
-- customer_id and product_id (natural keys) stored in fact instead of surrogates
```

```python
result = staging_df.select("sale_id", "customer_id", "product_id", "sale_date", "sale_amount")
result.write.saveAsTable("silver.fact_sales")  # no dimension join performed at all
```

*Why bad:* A fact table with only natural keys can't join correctly to a Type 2 dimension — the
natural key isn't unique across history periods. **Transferable pattern:** a fact table that
bypasses dimension key resolution stores natural keys instead of surrogates, making every future
point-in-time join either impossible or wrong.

**2. Partial composite key in join — resolves to wrong entity**

```sql
SELECT f.*, d.customer_key
FROM staging.sales f
LEFT JOIN gold.dim_customer d ON f.customer_id = d.customer_id AND d.is_current = 1;
-- source_system omitted from join — CRM CUST_001 resolves to ERP CUST_001's surrogate
```

*Why bad:* Two different customers from two systems share the same `customer_id` — the partial
join resolves the wrong surrogate. **Transferable pattern:** partial composite join is the same
failure as partial composite dedup key — silently conflates distinct entities.

**3. INNER JOIN drops facts for late-arriving customers**

```sql
SELECT f.*, d.customer_key
FROM staging.sales f
JOIN gold.dim_customer d ON f.customer_id = d.customer_id AND d.is_current = 1;
-- INNER JOIN — any sale from a new customer not yet in the dimension is dropped silently
```

```python
result = staging_df.join(dim_df.filter("is_current = 1"), "customer_id")
# INNER — new customer sales disappear until the dimension is loaded
```

*Why bad:* Facts from customers whose dimension records aren't loaded yet are silently dropped —
the same failure DIM-002 documents from the fact side. **Transferable pattern:** INNER JOIN in a
fact build is only safe when it's guaranteed every fact will have a matching dimension record —
which is rarely true in an incremental pipeline.

**Recommendation Templates:**
- Natural key in fact → "Join to [dim table] on [natural key] and select the surrogate key
  into the fact."
- Partial composite key → "Add [source_system] to the join condition."
- INNER JOIN on dimension → "Change to LEFT JOIN so late-arriving dimension records don't drop
  fact rows."

**Default Severity:** Critical, uniform — wrong dimension keys in a fact table corrupt every
downstream report built on it.

**See Also:** DIM-002 (unknown member handling — the dimension-side complement) · FCT-003 (SCD
Type 2 date-effective join — the temporal-accuracy companion to this rule)

---

## FCT-003 — SCD Type 2 Date-Effective Joins

**What This Rule Checks:** When joining a fact to a Type 2 dimension, the date-effective band
(`>= effective_start_date AND < effective_end_date`) is used where historical accuracy is
required.

**Why It Matters:** A fact-build step that always joins to `is_current = 1` permanently bakes
today's dimension attributes into historical facts — once the fact is written, the historical
accuracy can't be recovered without a full rebuild.

**How to Detect — Primary:** Check whether the fact joins to a Type 2 dimension at all. If yes,
check whether historical accuracy is required. If yes, check whether a date-effective band is
used in the join condition rather than `is_current = 1`.

**How to Detect — Optional Confirmation:** None — the join pattern is directly visible in code.

**Compliant Pattern:** Date-effective band join used when historical attribute accuracy is
required. `is_current = 1` used only where "current attribute at time of query" is the
documented requirement.

**Violation Indicators:** `is_current = 1` in a join for a historical fact load with no comment
confirming this is intentional.

### ✅ Compliant Patterns

**1. Date-effective band preserves historical attribute accuracy**

```sql
SELECT f.sale_id, f.sale_date, f.sale_amount,
  d.customer_key, d.region AS region_at_sale_time
FROM staging.sales f
LEFT JOIN gold.dim_customer d
  ON f.customer_id = d.customer_id
  AND f.sale_date >= d.effective_start_date
  AND f.sale_date < COALESCE(d.effective_end_date, '9999-12-31');
```

```python
result = (staging_df.alias("f")
    .join(dim_customer_df.alias("d"),
          (F.col("f.customer_id") == F.col("d.customer_id")) &
          (F.col("f.sale_date") >= F.col("d.effective_start_date")) &
          (F.col("f.sale_date") < F.coalesce(F.col("d.effective_end_date"), F.lit("9999-12-31"))),
          "left"))
```

*Why good:* The region stored on the fact reflects the customer's region at the time of the
sale — not today's region. **Transferable pattern:** date-effective band joins bake historical
accuracy into the fact at write time; this is the only way to preserve it permanently.

**2. `is_current = 1` join documented as intentionally current**

```sql
-- This fact table is designed for current-state analysis only.
-- Region reflects the customer's current region, not their region at time of sale.
-- Historical analysis is served by the full type-2 join in gold.fact_sales_history.
SELECT f.sale_id, d.customer_key, d.region AS current_region
FROM staging.sales f
LEFT JOIN gold.dim_customer d ON f.customer_id = d.customer_id AND d.is_current = 1;
```

*Why good:* The `is_current = 1` join is deliberate and documented — another table exists for
historical analysis. **Transferable pattern:** `is_current = 1` in a fact build isn't always
wrong, but it needs a comment confirming the intent and a pointer to where historical analysis
is handled.

**3. `COALESCE(effective_end_date, '9999-12-31')` handles still-active records**

```sql
f.sale_date >= d.effective_start_date AND f.sale_date < COALESCE(d.effective_end_date, '9999-12-31')
```

```python
F.col("f.sale_date") < F.coalesce(F.col("d.effective_end_date"), F.lit("9999-12-31"))
```

*Why good:* The still-active record (`effective_end_date = NULL`) is handled by the COALESCE —
`NULL < date` would otherwise be NULL (i.e., false), making the current record invisible to the
band join. **Transferable pattern:** a date-effective band join with a nullable end-date column
must COALESCE the null to a sentinel value; without it, the most current record is silently
excluded.

### ❌ Violation Patterns

**1. `is_current = 1` on a historical fact load with no comment**

```sql
SELECT f.sale_id, d.customer_key, d.region
FROM staging.sales f
LEFT JOIN gold.dim_customer d ON f.customer_id = d.customer_id AND d.is_current = 1;
-- is this intentional? no comment says so
```

```python
result = staging_df.join(dim_df.filter("is_current = 1"), "customer_id", "left")
# no comment confirming current-only is the intended design
```

*Why bad:* Once this fact is written with today's region, past sales will always show the
current region, even after customers move. **Transferable pattern:** `is_current = 1` in a fact
build without a comment is the single most common way historical accuracy is permanently
destroyed.

**2. No temporal condition — multiple dimension rows returned per fact**

```sql
SELECT f.sale_id, d.customer_key, d.region
FROM staging.sales f
LEFT JOIN gold.dim_customer d ON f.customer_id = d.customer_id;
-- Type 2 dimension, no is_current or date band — multiple rows per fact
```

```python
result = staging_df.join(dim_df, "customer_id", "left")  # multiplies rows for Type 2
```

*Why bad:* A Type 2 dimension without a temporal filter returns one row per history record per
fact — grain is violated. **Transferable pattern:** joining a fact to a Type 2 dimension with no
temporal filter is always wrong; the question is only which temporal filter is appropriate.

**3. Date-effective band uses wrong fact date column**

```sql
-- Sale date is the correct alignment column; payment date is used instead
f.payment_date >= d.effective_start_date AND f.payment_date < COALESCE(d.effective_end_date, '9999-12-31')
```

```python
F.col("f.payment_date") >= F.col("d.effective_start_date")  # payment_date, not sale_date
```

*Why bad:* A customer who moved between sale date and payment date gets the wrong region on the
sale fact — same misalignment GLD-004 Violation Pattern 3 documents, here at the fact build
step. **Transferable pattern:** the alignment date column in a date-effective join encodes a
business decision — the wrong column produces the wrong history, silently.

**Recommendation Templates:**
- `is_current = 1` without comment → "Add a comment confirming whether current-only is
  intentional, or switch to a date-effective band for historical accuracy."
- No temporal condition → "Add either `is_current = 1` or a date-effective band to the Type 2
  dimension join."
- Wrong alignment date → "Confirm [payment_date vs. sale_date] as the correct alignment point
  per the agreed business definition."

**Default Severity:** Critical, uniform — wrong point-in-time attributes in a fact are permanent
once written.

**See Also:** GLD-004 (same date-effective join at Gold consumption — fact build correctness is
a prerequisite) · DIM-004/DIM-005 (the dimension structure this depends on)

---

## FCT-004 — Unknown / Late-Arriving Dimension Handling

**What This Rule Checks:** Unknown-key handling exists; late-arriving dimensions don't drop fact
rows; `COALESCE(d.surrogate_key, -1)` pattern is paired with a `LEFT JOIN` (not `INNER JOIN`).

**Critical precision note:** `COALESCE(d.key, -1)` only protects a fact row if the join is
`LEFT JOIN`. With `INNER JOIN`, unmatched rows are already dropped before `COALESCE` can run.
Detecting COALESCE's presence alone is insufficient — the join type must also be confirmed.

**Why It Matters:** A fact for a customer who hasn't loaded into the dimension yet silently
disappears with an INNER JOIN — the total is understated by exactly those facts.

**How to Detect — Primary:** Check the join type AND the presence of COALESCE together. Check
whether the unknown member (`customer_key = -1`) exists in the dimension. Check whether
unresolved keys are logged for later re-reconciliation.

**How to Detect — Optional Confirmation:** `SELECT COUNT(*) FROM fact WHERE customer_key IS NULL`
after load confirms whether orphaned rows exist.

**Compliant Pattern:** LEFT JOIN + COALESCE to the unknown member key. Unknown member row exists
in the dimension. Unresolved key count logged for re-reconciliation.

**Violation Indicators:** INNER JOIN to a dimension where late-arriving records are possible ·
COALESCE on an INNER JOIN result.

### ✅ Compliant Patterns

**1. LEFT JOIN + COALESCE to unknown member**

```sql
SELECT f.sale_id, COALESCE(d.customer_key, -1) AS customer_key
FROM staging.sales f
LEFT JOIN gold.dim_customer d ON f.customer_id = d.customer_id AND d.is_current = 1;
-- LEFT JOIN: unmatched rows survive; COALESCE: they resolve to -1 (unknown member)
```

```python
result = (staging_df.alias("f")
    .join(dim_customer_df.filter("is_current = 1").alias("d"),
          F.col("f.customer_id") == F.col("d.customer_id"), "left")
    .withColumn("customer_key", F.coalesce(F.col("d.customer_key"), F.lit(-1))))
```

*Why good:* Late-arriving customers map to `-1` instead of being dropped — every fact is
preserved, and the `-1` count is queryable for investigation. **Transferable pattern:** LEFT JOIN
is the prerequisite; COALESCE is the assignment. Both are required together — neither alone is
sufficient.

**2. Unresolved key count logged for re-reconciliation**

```sql
SELECT COUNT(*) AS unresolved_keys FROM silver.fact_sales WHERE customer_key = -1;
-- logged to ops table; a nightly re-reconciliation job resolves -1 rows as dimension records arrive
```

```python
unresolved = result_df.filter(F.col("customer_key") == -1).count()
log_metric("fact_sales_unresolved_customer_keys", batch_date, unresolved)
```

*Why good:* The unknown-member pattern is a placeholder, not a final answer — logging the count
makes the re-reconciliation work visible and measurable. **Transferable pattern:** logging `-1`
counts per dimension per load is how "late-arriving" transforms from a silent gap into a
trackable operational metric.

**3. Re-reconciliation job resolves previously-unknown keys**

```sql
-- Nightly job: resolve -1 customer_key rows as dimension records catch up
MERGE INTO silver.fact_sales f
USING (SELECT s.sale_id, d.customer_key
  FROM silver.fact_sales s JOIN gold.dim_customer d ON s.customer_id = d.customer_id AND d.is_current = 1
  WHERE s.customer_key = -1) r
ON f.sale_id = r.sale_id
WHEN MATCHED THEN UPDATE SET f.customer_key = r.customer_key;
```

```python
unresolved_df = fact_df.filter(F.col("customer_key") == -1)
resolved = unresolved_df.join(dim_customer_df.filter("is_current = 1"), "customer_id")
(fact_table.alias("f").merge(resolved.alias("r"), "f.sale_id = r.sale_id")
    .whenMatchedUpdate(set={"customer_key": "r.customer_key"}).execute())
```

*Why good:* Facts that loaded with `customer_key = -1` are corrected when the dimension record
arrives — the unknown member is temporary, not permanent. **Transferable pattern:** the unknown-
member pattern only fully works with a re-reconciliation step; without it, `-1` facts
accumulate and are never corrected.

### ❌ Violation Patterns

**1. INNER JOIN drops late-arriving facts silently**

```sql
SELECT f.sale_id, d.customer_key
FROM staging.sales f
JOIN gold.dim_customer d ON f.customer_id = d.customer_id AND d.is_current = 1;
-- any sale from a new customer not yet in dim_customer is dropped silently
```

```python
result = staging_df.join(dim_df.filter("is_current = 1"), "customer_id")
# INNER — new customer facts disappear until dim_customer catches up
```

*Why bad:* Facts disappear silently — the total is understated by exactly as many facts as there
are late-arriving customers. **Transferable pattern:** INNER JOIN on dimension lookup is the
most common source of silent fact loss in incremental pipelines.

**2. COALESCE applied after INNER JOIN — has no effect**

```sql
SELECT f.sale_id, COALESCE(d.customer_key, -1) AS customer_key
FROM staging.sales f
JOIN gold.dim_customer d ON f.customer_id = d.customer_id AND d.is_current = 1;
-- INNER JOIN drops unmatched rows before COALESCE can run
```

```python
result = staging_df.join(dim_df.filter("is_current = 1"), "customer_id")  # INNER
result = result.withColumn("customer_key", F.coalesce(F.col("customer_key"), F.lit(-1)))
# COALESCE never fires for the rows that were already dropped
```

*Why bad:* The COALESCE looks like protection but provides none — the rows it was meant to
protect were already dropped by the INNER JOIN. **Transferable pattern:** this is the precision
catch this rule was specifically designed for — COALESCE's presence does not guarantee it works,
the join type must also be LEFT.

**3. No re-reconciliation — `-1` facts never resolved**

```sql
-- Unknown member row exists, LEFT JOIN + COALESCE implemented correctly.
-- But there is no nightly re-reconciliation job.
-- customer_key = -1 facts accumulate and are never corrected.
```

*Why bad:* `-1` facts that loaded when the customer wasn't in the dimension yet will stay `-1`
forever, even after the dimension record arrives. **Transferable pattern:** the unknown member
pattern creates a temporary placeholder — without a re-reconciliation mechanism, the placeholder
becomes permanent.

**Recommendation Templates:**
- INNER JOIN on dimension → "Change to LEFT JOIN — INNER JOIN silently drops facts for late-
  arriving dimension records."
- COALESCE after INNER JOIN → "Change the JOIN to LEFT JOIN so COALESCE can reach the unmatched
  rows."
- No re-reconciliation → "Add a re-reconciliation job that updates `customer_key = -1` rows as
  dimension records arrive."

**Default Severity:** Critical, uniform — silent fact loss from INNER JOIN is permanent once the
load window has passed; COALESCE-after-INNER is equally critical because it provides false
assurance.

**See Also:** DIM-002 (unknown member row — must exist in the dimension for this pattern to work) ·
GLD-003 (same join-type risk at Gold consumption)

---

## FCT-005 — Measure Calculation Correctness & Additivity

**What This Rule Checks:** Calculations match business definitions; currency/unit conversion
and rounding correct; additive/semi-additive/non-additive measures handled per their type;
calculation logic is commented, not just correct.

*This rule has three scenarios — one per additivity type. The additivity type determines which
aggregations are valid across which dimensions.*

---

### Scenario A — Additive Measures

An additive measure can be meaningfully summed across any dimension — time, product, customer,
region. Example: `sale_amount`.

#### ✅ Compliant Patterns

**1. Additive measure calculated correctly and documented**

```sql
-- Sale amount in reporting currency: converted from transaction currency at daily FX rate.
-- Rounded to 2 decimal places per finance rounding policy.
SELECT sale_id, sale_amount_local * fx_rate_to_usd AS sale_amount_usd
FROM staging.sales;
```

```python
# Additive: sale_amount_usd sums across any dimension.
# Converted at daily FX rate; rounded per finance policy.
df = df.withColumn("sale_amount_usd",
    F.round(F.col("sale_amount_local") * F.col("fx_rate_to_usd"), 2))
```

*Why good:* The measure is additive, its formula is documented, and the rounding convention is
named. **Transferable pattern:** every formula involving currency conversion needs to document
which rate, which rounding convention, and whether the result is additive across all dimensions.

**2. Additive measure confirmed as summable with a comment**

```sql
-- Units sold: additive across all dimensions (product, region, time, customer).
-- SUM(units_sold) is always valid.
units_sold INT COMMENT 'Additive — SUM valid across any dimension'
```

```python
df = df.withColumn("units_sold", F.col("quantity").cast("integer"))
spark.sql("ALTER TABLE fact_sales ALTER COLUMN units_sold COMMENT 'Additive — SUM valid across any dimension'")
```

*Why good:* The comment makes the additivity property explicit — a future engineer building an
aggregation knows they can SUM this column without restriction. **Transferable pattern:**
documenting additivity on the measure column itself travels with the table and guides every
consumer.

**3. Rounding applied at the final calculation step, not intermediate**

```sql
SELECT sale_id, ROUND(ROUND(sale_amount_local, 4) * fx_rate, 2) AS sale_amount_usd
```

```python
# Rounding at intermediate step loses precision; rounding at final step is correct
df = df.withColumn("sale_amount_usd",
    F.round(F.col("sale_amount_local") * F.col("fx_rate"), 2))  # one round at the end
```

*Why good:* Rounding intermediate values before the final multiplication loses precision.
**Transferable pattern:** round at the last possible step — rounding at intermediate steps
compounds the error.

#### ❌ Violation Patterns

**1. Additive formula undocumented — consumption risk**

```sql
sale_amount_usd DECIMAL(18,2)
-- no comment on currency, FX rate, or rounding applied
```

*Why bad:* A consumer who aggregates this across regions doesn't know if the FX conversion used
a daily rate, a monthly rate, or a constant — the same column could mean three different things.
**Transferable pattern:** additive measures that involve any calculation need the formula and
its assumptions documented — not just the result.

**2. Rounding applied too early — precision lost**

```sql
SELECT ROUND(sale_amount_local, 0) * fx_rate AS sale_amount_usd
-- rounds to whole dollars before multiplying by FX rate, losing cents-level precision
```

```python
df = df.withColumn("sale_amount_usd",
    F.round(F.col("sale_amount_local"), 0) * F.col("fx_rate"))  # rounds before multiply
```

*Why bad:* A $99.97 sale rounds to $100 before FX conversion — a $0.03 error per transaction
that compounds at scale. **Transferable pattern:** intermediate rounding isn't just imprecise,
it's systematically wrong in one direction — always rounding up or down before the final step.

**3. Currency not normalized — additive SUM across currencies gives a meaningless total**

```sql
SELECT region, SUM(sale_amount) AS total_sales
FROM fact_sales
GROUP BY region;
-- sale_amount contains values in USD, EUR, and GBP — SUM produces a nonsense total
```

```python
result = fact_df.groupBy("region").agg(F.sum("sale_amount").alias("total_sales"))
# sale_amount is in mixed currencies — this total is arithmetically meaningless
```

*Why bad:* Adding 100 USD + 100 EUR + 100 GBP produces 300 "currency units" that don't
correspond to any real amount. **Transferable pattern:** any additive SUM across transactions
requires all values in the same currency — normalization must happen before the measure lands in
the fact.

---

### Scenario B — Semi-Additive Measures

A semi-additive measure can be summed across some dimensions (e.g., customer, product) but NOT
across time — summing account balances across time periods double-counts. Example: `account_balance`.

#### ✅ Compliant Patterns

**1. Semi-additive measure documented with its constraint**

```sql
account_balance DECIMAL(18,2)
  COMMENT 'Semi-additive: SUM valid across customers, NOT across time. Use last-period-end balance for time aggregation.'
```

```python
spark.sql("ALTER TABLE fact_account ALTER COLUMN account_balance "
          "COMMENT 'Semi-additive: SUM across customers OK; SUM across time periods is invalid. "
          "Use period-end balance for time aggregation.'")
```

*Why good:* The constraint is documented on the column — a BI engineer building a report knows
they can't SUM this across months and must use period-end logic instead. **Transferable pattern:**
semi-additive column comments should explicitly state which aggregations are valid AND what to
use instead for invalid aggregations.

**2. Time aggregation uses last-period-end balance, not SUM**

```sql
-- Correct: account balance as of the last day of the period (semi-additive — don't SUM across months)
SELECT account_id, LAST_DAY(balance_date) AS period_end,
  LAST_VALUE(account_balance) OVER (PARTITION BY account_id, MONTH(balance_date) ORDER BY balance_date) AS period_end_balance
FROM fact_account;
```

```python
w = Window.partitionBy("account_id", F.month("balance_date")).orderBy("balance_date")
df = df.withColumn("period_end_balance", F.last("account_balance").over(w))
```

*Why good:* Period-end balance uses the last recorded value within the period, not the sum —
correctly answering "what was the balance at end of month?" **Transferable pattern:** any time
aggregation of a semi-additive measure requires a "last value" or "snapshot" pattern, not a
SUM.

**3. Cross-customer SUM documented as valid for this measure**

```sql
-- Total deposits under management: SUM of account balances across customers IS valid.
-- Only time-axis aggregation is invalid.
SELECT portfolio_id, SUM(account_balance) AS total_deposits
FROM fact_account WHERE balance_date = '2024-01-31'  -- single point in time
GROUP BY portfolio_id;
```

*Why good:* The query sums across customers (valid for semi-additive) at a single point in time
(avoids the time-double-count). **Transferable pattern:** semi-additive measures can be SUMmed
across the non-time dimensions at a single time point — the constraint is time aggregation only.

#### ❌ Violation Patterns

**1. Semi-additive measure SUMmed across time periods**

```sql
SELECT account_id, SUM(account_balance) AS total_balance
FROM fact_account
GROUP BY account_id;
-- sums daily balances across all days in history — meaningless for a balance column
```

```python
result = fact_df.groupBy("account_id").agg(F.sum("account_balance").alias("total_balance"))
# summing daily snapshots = every day's balance added together
```

*Why bad:* An account that holds $1,000 every day for a year sums to $365,000 — a number that
has no business meaning. **Transferable pattern:** SUM of a balance column across time is always
wrong — it counts every snapshot, not the current or period-end value.

**2. No documentation — consumer doesn't know the constraint**

```sql
account_balance DECIMAL(18,2)
-- no comment on additivity; consumers will SUM across time
```

*Why bad:* Without documentation, the first consumer to build a monthly trend report will
naturally write `SUM(account_balance) GROUP BY month` — and the result will be 30x the correct
value. **Transferable pattern:** undocumented semi-additive measures will be treated as additive
by default — documentation is the only defense against this.

**3. Period-end balance implemented as SUM of daily snapshots**

```sql
-- "Monthly balance" computed as average of daily snapshots — approximation used instead of true end-of-period
SELECT account_id, MONTH(balance_date), AVG(account_balance) AS monthly_balance
FROM fact_account GROUP BY account_id, MONTH(balance_date);
```

*Why bad:* Average of daily snapshots isn't the period-end balance — it's an approximation that
changes in value depending on when the balance changes within the month. **Transferable
pattern:** period-end balance should use `LAST_VALUE` or filter to the last calendar day, not AVG.

---

### Scenario C — Non-Additive Measures

A non-additive measure cannot be meaningfully summed or averaged across any dimension — it must
be recalculated from its component parts at each aggregation level. Examples: ratios,
percentages, unit prices.

#### ✅ Compliant Patterns

**1. Non-additive measure documented and kept as component parts**

```sql
-- Profit margin % is non-additive: cannot be averaged or summed.
-- Store component parts (revenue, cost) so consumers can recalculate at any grain.
profit_margin_pct DECIMAL(5,2) COMMENT 'Non-additive: do not SUM or AVG. Recalculate as (revenue - cost) / revenue at desired grain.',
revenue DECIMAL(18,2) COMMENT 'Additive component for profit margin recalculation',
cost DECIMAL(18,2) COMMENT 'Additive component for profit margin recalculation'
```

*Why good:* The component parts are stored alongside the pre-calculated ratio — any consumer can
recalculate at a different grain. **Transferable pattern:** non-additive measures stored without
their components force every consumer to either trust an incorrect aggregation or go back to
Silver to recalculate.

**2. Aggregated ratio calculated correctly at the aggregation grain**

```sql
-- Recalculate profit margin at region level — do NOT average the per-transaction margin
SELECT region_id, SUM(revenue) AS total_revenue, SUM(cost) AS total_cost,
  (SUM(revenue) - SUM(cost)) / NULLIF(SUM(revenue), 0) AS region_profit_margin_pct
FROM fact_sales GROUP BY region_id;
```

```python
result = (fact_df.groupBy("region_id")
    .agg(F.sum("revenue").alias("total_revenue"), F.sum("cost").alias("total_cost"))
    .withColumn("region_profit_margin_pct",
                (F.col("total_revenue") - F.col("total_cost")) / F.nullif(F.col("total_revenue"), 0)))
```

*Why good:* Margin is recalculated from additive components at the region grain — the only
correct approach. **Transferable pattern:** a ratio must always be recalculated at the target
grain, never averaged or summed from pre-calculated lower-grain ratios.

**3. Division by zero guarded explicitly**

```sql
(revenue - cost) / NULLIF(revenue, 0) AS profit_margin_pct
```

```python
F.when(F.col("revenue") != 0, (F.col("revenue") - F.col("cost")) / F.col("revenue")).otherwise(None)
```

*Why good:* A zero-revenue transaction doesn't produce a divide-by-zero error or a NULL that
silently propagates. **Transferable pattern:** any ratio or percentage measure must guard the
denominator for zero.

#### ❌ Violation Patterns

**1. Non-additive measure averaged at a higher grain**

```sql
SELECT region_id, AVG(profit_margin_pct) AS region_margin
FROM fact_sales GROUP BY region_id;
-- averages per-transaction margins — not the same as recalculating from totals
```

```python
result = fact_df.groupBy("region_id").agg(F.avg("profit_margin_pct").alias("region_margin"))
```

*Why bad:* A 10% margin on $10 and a 50% margin on $10,000 average to 30% — but the real region
margin is close to 50% (dominated by the larger transaction). **Transferable pattern:** AVG of
a ratio is always wrong when transaction sizes vary — this is the non-additive equivalent of
SUM-across-time for semi-additive measures.

**2. Non-additive measure summed**

```sql
SELECT region_id, SUM(profit_margin_pct) AS total_margin FROM fact_sales GROUP BY region_id;
```

*Why bad:* SUM of percentages is always meaningless — the result has no interpretable unit.
**Transferable pattern:** SUM of a ratio is always wrong, period — unlike additive measures
where SUM is the natural aggregation.

**3. Component parts not stored — can't recalculate at a different grain**

```sql
CREATE TABLE fact_sales (..., profit_margin_pct DECIMAL(5,2));
-- revenue and cost columns are not in the fact — margin can't be recalculated correctly
```

*Why bad:* A consumer who needs margin at a different grain (e.g., product category instead of
individual transaction) has no additive components to recalculate from — they either use the
wrong AVG(margin) or they can't answer the question. **Transferable pattern:** non-additive
measures should always be stored alongside their additive source components.

---

**Recommendation Templates (all scenarios):**
- Additive undocumented → "Add a COMMENT confirming [measure] is additive and stating its
  formula, FX basis, and rounding convention."
- Semi-additive SUMmed across time → "Replace `SUM([balance])` with a period-end balance query
  using `LAST_VALUE` or a point-in-time filter."
- Non-additive averaged/summed → "Recalculate [ratio] from additive components `(SUM(revenue)
  - SUM(cost)) / SUM(revenue)` at the aggregation grain — do not AVG or SUM the pre-calculated ratio."

**Default Severity:** Critical for semi-additive SUMmed across time and non-additive summed/
averaged (systematically wrong totals) · High for missing documentation (creates risk of
wrong aggregation by future consumers).

**See Also:** GLD-002 (aggregation correctness at Gold) · GLD-007 (double-counting prevention,
closely related to semi-additive misuse)

---

## FCT-006 — Duplicate Fact Prevention

**What This Rule Checks:** Natural transaction keys identified; merge/upsert avoids duplicates;
reprocessing-safe; composite keys correct.

**Why It Matters:** A duplicated fact row doesn't announce itself — it just adds the same event
twice to every downstream total, forever.

**How to Detect — Primary:** Check whether the fact has a defined natural transaction key. Check
whether the write is a MERGE keyed on that natural key, not an append. Check whether the key is
composite where a single column isn't unique.

**How to Detect — Optional Confirmation:** `SELECT [nat_key], COUNT(*) ... HAVING COUNT(*) > 1`
on the live table confirms whether duplicates currently exist.

**Compliant Pattern:** MERGE keyed on the natural transaction key. Post-load uniqueness check.
Composite key where the business event isn't unique on a single column.

**Violation Indicators:** Append write to a fact table that can be rerun · no natural key
defined. *(Maps to Red Flag #7 and #3.)*

### ✅ Compliant Patterns

**1. MERGE keyed on natural transaction key**

```sql
MERGE INTO silver.fact_sales t
USING staging.sales_extract s ON t.sale_id = s.sale_id
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;
```

```python
(fact_table.alias("t").merge(staging_df.alias("s"), "t.sale_id = s.sale_id")
    .whenMatchedUpdateAll().whenNotMatchedInsertAll().execute())
```

*Why good:* Re-running with the same `sale_id` values overwrites instead of duplicating.
**Transferable pattern:** MERGE on a natural transaction key is idempotent — the same fact can
be processed multiple times without duplication.

**2. Composite natural key where single column isn't unique**

```sql
MERGE INTO silver.fact_order_line t
USING staging.order_lines s ON t.order_id = s.order_id AND t.line_number = s.line_number
WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *;
```

```python
(fact_table.alias("t").merge(staging_df.alias("s"),
    "(t.order_id = s.order_id) AND (t.line_number = s.line_number)")
    .whenMatchedUpdateAll().whenNotMatchedInsertAll().execute())
```

*Why good:* The composite `(order_id, line_number)` key correctly identifies individual line
items — `order_id` alone would merge every line of the same order into one row.
**Transferable pattern:** fact natural keys are often composite — a single-column key that looks
unique may not be unique at the fact's actual grain.

**3. Post-load duplicate check with enforced consequence**

```sql
SELECT sale_id, COUNT(*) AS cnt FROM silver.fact_sales GROUP BY sale_id HAVING COUNT(*) > 1;
-- a non-zero result halts downstream processing
```

```python
dup_count = fact_df.groupBy("sale_id").count().filter("count > 1").count()
assert dup_count == 0, f"{dup_count} duplicate sale_id rows found in fact_sales"
```

*Why good:* Catches any duplicate that slipped through before it propagates to Gold.
**Transferable pattern:** same pattern as DIM-003's post-load uniqueness check, applied to the
fact table's natural key.

### ❌ Violation Patterns

**1. Append write to a rerunnable fact**

```sql
INSERT INTO silver.fact_sales SELECT * FROM staging.sales_extract;
-- every rerun inserts the same rows again
```

```python
staging_df.write.format("delta").mode("append").saveAsTable("silver.fact_sales")
# every retry duplicates the batch
```

*Why bad:* Same failure mode as GEN-002 Violation Pattern 1 — an append without a match
condition duplicates on every rerun. **Transferable pattern:** append is never safe on a fact
table that can be rerun.

**2. Only part of the composite key used in the MERGE**

```sql
MERGE INTO silver.fact_order_line t USING staging.order_lines s ON t.order_id = s.order_id
WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *;
-- line_number omitted — all lines of the same order overwrite each other
```

*Why bad:* Every re-merge of order `ORD-001` collapses all its line items into one row —
multiple events are silently merged into one. **Transferable pattern:** same root cause as
DIM-003's partial merge key — wrong grain silently conflates distinct events.

**3. No natural key defined — no way to detect duplicates**

```sql
INSERT INTO silver.fact_sales SELECT *, CURRENT_TIMESTAMP() AS inserted_at FROM staging.sales;
-- no natural key column; every row looks unique due to inserted_at
```

*Why bad:* When a source system sends the same sale twice (common in at-least-once delivery
systems), there's no key to merge on — both rows are inserted and both count in every downstream
total. **Transferable pattern:** a fact without a natural key has no defense against duplicate
events — the first question when reviewing any fact build should be "what is the natural
transaction key?"

**Recommendation Templates:**
- Append → "Replace `INSERT`/`append` with a MERGE keyed on [natural key]."
- Partial composite key → "Add [line_number] to the merge condition."
- No natural key → "Define the natural transaction key for this fact — without it, duplicate
  events from at-least-once source delivery can't be detected or prevented."

**Default Severity:** Critical, uniform — duplicated fact rows silently double downstream totals.

**See Also:** GEN-002 (idempotency generally) · DIM-003 (the dimension equivalent)

---

## FCT-007 — Aggregation Logic & Fan-Out Prevention

**What This Rule Checks:** Aggregation happens at the correct grain post-join; many-to-many
joins don't inflate metrics; distinct counts used carefully; filters don't exclude valid business
events.

**Why It Matters:** A fan-out from a dimension join inflates every SUM silently — and a filter
that accidentally excludes valid events understates every COUNT.

**How to Detect — Primary:** Check whether any join in the aggregation path could return more
than one row per fact event. Check whether `COUNT(DISTINCT)` is still counting the right thing
after any join was added or changed. Check whether all `WHERE` clauses on the aggregation are
documented as business-scope decisions rather than implicit cleanups.

**How to Detect — Optional Confirmation:** Computing the aggregate at a grain above the potential
fan-out join, then comparing, is a reliable secondary check.

**Compliant Pattern:** Aggregation applied after dimension joins with verified cardinality.
`COUNT(DISTINCT)` used with the key being counted confirmed at each join change. Filters
documented as business scope.

**Violation Indicators:** SUM after a join whose cardinality hasn't been checked · `COUNT(*)`
where `COUNT(DISTINCT key)` is needed. *(Maps to GLD-007 for the Gold consumption view.)*

### ✅ Compliant Patterns

**1. Aggregation applied after grain-safe joins**

```sql
SELECT f.customer_key, d.region_name, SUM(f.sale_amount) AS total_sales
FROM silver.fact_sales f
JOIN gold.dim_region d ON f.region_key = d.region_key  -- confirmed 1:1 (dim_region has one row per key)
GROUP BY f.customer_key, d.region_name;
```

```python
# dim_region confirmed to be 1:1 with fact (verified in DIM-003 post-load check)
result = (fact_df.join(dim_region_df, "region_key")
    .groupBy("customer_key", "region_name")
    .agg(F.sum("sale_amount").alias("total_sales")))
```

*Why good:* The join is confirmed 1:1 before the SUM runs — no fan-out risk.
**Transferable pattern:** "confirmed cardinality before aggregation" is the principle GLD-007
Compliant Pattern 1 applies at Gold; this is its counterpart at the fact build step.

**2. `COUNT(DISTINCT)` used deliberately, with explanation**

```sql
-- COUNT(DISTINCT sale_id) guards against dim join inflating row count for multi-product sales
SELECT customer_key, COUNT(DISTINCT sale_id) AS unique_sales, SUM(sale_amount) AS total_sales
FROM silver.fact_sales f JOIN gold.dim_product p ON f.product_key = p.product_key
GROUP BY customer_key;
```

```python
result = (fact_df.join(dim_product_df, "product_key")
    .groupBy("customer_key")
    .agg(F.countDistinct("sale_id").alias("unique_sales"),
         F.sum("sale_amount").alias("total_sales")))
```

*Why good:* `COUNT(DISTINCT sale_id)` is a deliberate guard — commented as such.
**Transferable pattern:** wherever a join could multiply rows, `COUNT(DISTINCT event_key)` is
the correct counter; `COUNT(*)` would include the multiplied rows.

**3. Filters documented as business scope decisions**

```sql
-- Exclude internal test orders (order_type = 'TEST'): confirmed with Finance, not in revenue.
SELECT customer_key, SUM(sale_amount) AS total_sales
FROM silver.fact_sales
WHERE order_type != 'TEST'  -- documented: test orders excluded from revenue reporting by business rule
GROUP BY customer_key;
```

*Why good:* The filter is documented with its business justification — a reviewer can confirm
it's intentional scope, not a forgotten exclusion. **Transferable pattern:** any filter on an
aggregation's input dataset silently affects the result — undocumented filters are GEN-001's
"undocumented business rule" applied to aggregation inputs.

### ❌ Violation Patterns

**1. SUM after an unverified join that could multiply rows**

```sql
SELECT customer_key, SUM(sale_amount) AS total_sales
FROM silver.fact_sales f JOIN gold.dim_product p ON f.product_key = p.product_key
GROUP BY customer_key;
-- if dim_product has >1 row per product_key (e.g., SCD2 history), sale_amount inflates
```

```python
result = (fact_df.join(dim_product_df, "product_key")
    .groupBy("customer_key")
    .agg(F.sum("sale_amount").alias("total_sales")))
# no cardinality guard — if product_key isn't 1:1, total_sales is wrong
```

*Why bad:* A product dimension with Type 2 history returns one row per history record — every
sale for a product that changed attributes is counted multiple times.
**Transferable pattern:** this is GLD-007 Violation Pattern 1's root cause, occurring at the
fact build step before reaching Gold.

**2. `COUNT(*)` inflated by a join, when `COUNT(DISTINCT)` was needed**

```sql
SELECT customer_key, COUNT(*) AS order_count
FROM silver.fact_orders f JOIN gold.dim_product p ON f.product_key = p.product_key
GROUP BY customer_key;
-- if product join returns multiple rows per order, order_count is inflated
```

*Why bad:* `COUNT(*)` counts rows — if the join multiplied rows, `COUNT(*)` multiplies with it.
**Transferable pattern:** after any join, the correct counter is `COUNT(DISTINCT [event_key])`,
not `COUNT(*)`, unless the join is verified 1:1.

**3. Filter silently excludes valid business events**

```sql
SELECT customer_key, SUM(sale_amount) AS total_sales
FROM silver.fact_sales WHERE sale_amount > 0  -- no comment; zero-amount transactions may be valid
GROUP BY customer_key;
```

*Why bad:* A zero-amount promotional sale is a valid business event — excluding it silently
understates `unique_sales` count and may affect SLA reporting. **Transferable pattern:** a filter
with no documented justification on an aggregation dataset is indistinguishable from an
accidental exclusion — it needs a comment or it should be removed.

**Recommendation Templates:**
- SUM after unverified join → "Add a cardinality check confirming [dimension] is 1:1 with the
  fact before this SUM."
- `COUNT(*)` after a multiplying join → "Replace `COUNT(*)` with `COUNT(DISTINCT [event_key])`."
- Undocumented filter → "Add a comment explaining the business justification for excluding
  [condition] from this aggregation."

**Default Severity:** Critical for fan-out SUM (silently wrong totals) · High for undocumented
filter (understated counts, but usually surfaces in reconciliation).

**See Also:** GLD-007 (double-counting prevention at Gold — the consumption view of this rule) ·
FCT-005 (measure additivity — the correct aggregation depends on understanding the measure type)

---

## Quick Reviewer Self-Check

Before a deeper read, these should have quick answers:

- Is the grain documented?
- Do dimension joins use surrogate keys?
- Are late-arriving dimension records handled (LEFT JOIN + COALESCE, not INNER)?
- Does the Type 2 dimension join use a date-effective band for historical accuracy?
- Are additive/semi-additive/non-additive measures treated correctly?
- Does the fact use MERGE on a natural key, not append?

---

## Rule Recap

- **FCT-001** — Grain Definition & Maintenance
- **FCT-002** — Dimension Key Resolution & Join Correctness
- **FCT-003** — SCD Type 2 Date-Effective Joins
- **FCT-004** — Unknown / Late-Arriving Dimension Handling
- **FCT-005** — Measure Calculation Correctness & Additivity *(3 scenarios: Additive / Semi-Additive / Non-Additive)*
- **FCT-006** — Duplicate Fact Prevention
- **FCT-007** — Aggregation Logic & Fan-Out Prevention

