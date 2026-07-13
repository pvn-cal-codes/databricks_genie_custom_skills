# SQL Cross-Cutting Checks

These four checks apply to any SQL in any Medallion layer — Bronze, Silver, Gold, or Mart.
They are always loaded by the skill regardless of the layer being reviewed, because join
correctness, null safety, explicit null handling, and date/time correctness are universal
concerns that any SQL block can violate.

## Table of Contents

- [SQL-001 — Join Correctness & Row-Count Control](#sql-001--join-correctness--row-count-control)
- [SQL-002 — Filter Correctness & Null-Safe Predicates](#sql-002--filter-correctness--null-safe-predicates)
- [SQL-003 — Explicit Null Handling](#sql-003--explicit-null-handling)
- [SQL-004 — Date/Time Correctness](#sql-004--datetime-correctness)
- [Rule Recap](#rule-recap)

---

## SQL-001 — Join Correctness & Row-Count Control

**What This Rule Checks:** All joins are intentional and documented; no accidental cross joins;
INNER vs LEFT choice is deliberate and matches the business requirement; joins that could
multiply rows carry a cardinality guard.

**Why It Matters:** An unintended cross join between two 1M-row tables produces 1 trillion rows
— and because no error is thrown, the job may run to completion before anyone realizes the
result is wrong.

**How to Detect — Primary:** Check whether every join has an ON clause. Check whether the join
type (INNER / LEFT / RIGHT / FULL) is consistent with the business rule about which rows should
survive. Check whether any dimension join could return more than one row per fact row.

**How to Detect — Optional Confirmation:** Comparing row count before and after the join is the
most reliable secondary check.

**Compliant Pattern:** Every join has an explicit ON clause. Join type matches the business
requirement. Joins to non-unique lookups carry a cardinality filter or dedup step.

**Violation Indicators:** Missing ON clause · default INNER where LEFT was needed · join to a
non-unique lookup without a cardinality guard.

### ✅ Compliant Patterns

**1. JOIN type explicitly matched to the business rule**

```sql
-- LEFT JOIN: preserve all fact rows even when customer dimension has no record yet
SELECT f.sale_id, d.customer_name
FROM silver.fact_sales f
LEFT JOIN gold.dim_customer d ON f.customer_key = d.customer_key AND d.is_current = 1;
```

```python
result = (fact_df.join(
    dim_customer_df.filter("is_current = 1"),
    "customer_key", "left"))
```

*Why good:* The LEFT JOIN is explicitly chosen to preserve facts for late-arriving customers —
not the default. **Transferable pattern:** documenting or commenting the join type's business
rationale ("preserve all facts / require match / full audit") makes the intent verifiable, not
just the syntax.

**2. Cardinality guard before a join to a non-unique lookup**

```sql
-- Confirm: one row per region_key in dim_region before joining to avoid fan-out
SELECT f.sale_id, r.region_name, f.sale_amount
FROM silver.fact_sales f
JOIN gold.dim_region r ON f.region_key = r.region_key;
-- (preceded by: assert COUNT(*) = COUNT(DISTINCT region_key) in gold.dim_region)
```

```python
# Guard: verify dim_region is 1:1 before joining
dup = dim_region_df.groupBy("region_key").count().filter("count > 1").count()
assert dup == 0, "dim_region has non-unique region_key — join would multiply rows"
result = fact_df.join(dim_region_df, "region_key")
```

*Why good:* The cardinality is verified before the join runs — a fan-out is caught at the
validation step rather than silently inflating every subsequent SUM.
**Transferable pattern:** any join to a lookup table should start with a cardinality assertion;
the cost of the assertion is negligible, the cost of a silent fan-out is not.

**3. Cross join made explicit and scoped with a filter**

```sql
-- Intentional cross join: one row per customer per currency for FX table setup
-- Scoped by WHERE to prevent full cartesian product
SELECT c.customer_id, fx.currency_code
FROM gold.dim_customer c CROSS JOIN ref.currency_codes fx
WHERE c.primary_currency != fx.currency_code;  -- explicit, scoped
```

```python
from pyspark.sql.functions import lit
# cross join is explicit: both DataFrames named, result immediately filtered
result = customer_df.crossJoin(currency_df).filter(
    F.col("primary_currency") != F.col("currency_code"))
```

*Why good:* A cross join that's intentional is made visible by `CROSS JOIN` syntax and scoped
by an immediate filter. **Transferable pattern:** when a cross join is genuinely needed, using
`CROSS JOIN` explicitly (rather than a `WHERE`-less join) plus a mandatory filter documents
the intent and bounds the output.

### ❌ Violation Patterns

**1. Accidental cross join — ON clause omitted**

```sql
SELECT f.sale_id, d.region_name
FROM silver.fact_sales f, gold.dim_region d;
-- comma-join with no WHERE/ON condition = full cartesian product
```

```python
result = fact_df.crossJoin(dim_region_df)  # explicit but accidental — no ON condition applied
```

*Why bad:* 1M sales × 200 regions = 200M rows. The job may complete and the totals will be
200x the correct value. **Transferable pattern:** any query that produces more rows than the
largest input table is almost certainly a missed join condition — a row-count check after
any join is cheap insurance.

**2. INNER JOIN where LEFT was needed — drops valid rows**

```sql
SELECT f.sale_id, d.customer_name
FROM silver.fact_sales f
JOIN gold.dim_customer d ON f.customer_key = d.customer_key;
-- any fact without a matching customer is silently dropped
```

```python
result = fact_df.join(dim_customer_df, "customer_key")  # default INNER
```

*Why bad:* Facts for late-arriving customers disappear — same failure FCT-002 and DIM-002 each
document from their respective layer perspectives. **Transferable pattern:** INNER JOIN is the
safe default only when "both sides must match" is the verified business rule — which it rarely
is in a fact-to-dimension join.

**3. Join to non-unique lookup without any guard**

```sql
SELECT f.sale_id, SUM(f.sale_amount) AS total
FROM silver.fact_sales f
JOIN gold.dim_product p ON f.product_key = p.product_key
GROUP BY f.sale_id;
-- if dim_product has >1 row per product_key, sale_amount multiplies before GROUP BY
```

```python
result = (fact_df.join(dim_product_df, "product_key")
    .groupBy("sale_id")
    .agg(F.sum("sale_amount").alias("total")))
# no guard: if dim_product multiplies rows, each SUM is inflated
```

*Why bad:* The GROUP BY collapses the multiplied rows back to one per `sale_id` — but the SUM
has already inflated. **Transferable pattern:** GROUP BY doesn't undo a SUM that was computed
on a multiplied join result — the inflation happened before the aggregation.

**4. `UNION` used where `UNION ALL` is sufficient — unnecessary deduplication**

```sql
SELECT customer_id, sale_date FROM silver.fact_sales_region_a
UNION
SELECT customer_id, sale_date FROM silver.fact_sales_region_b;
-- UNION deduplicates across both sets — expensive full sort/hash pass
-- if rows are already distinct by design, this deduplication is pure wasted compute
```

```python
result = region_a_df.union(region_b_df)          # PySpark .union() = SQL UNION ALL
# but if spark.sql() is used inside the notebook:
spark.sql("SELECT ... UNION SELECT ...")          # SQL UNION deduplicates; UNION ALL does not
```

*Why bad:* `UNION` triggers a full deduplication pass (sort or hash) across both result sets —
identical in cost to a `DISTINCT` on the combined output. If the sets are already logically
distinct (partitioned by region, date, or system), this is wasted compute that silently doubles
the job's shuffle. **Transferable pattern:** default to `UNION ALL` and add an explicit
`DISTINCT` only if deduplication is genuinely required — being explicit about intent is cheaper
and clearer than relying on `UNION`'s implicit dedup behaviour.

**Recommendation Templates:**
- Accidental cross join → "Add an ON clause to this join — the current comma-join produces a
  full cartesian product."
- INNER where LEFT needed → "Change to LEFT JOIN unless you've confirmed every [fact/source]
  row will have a matching [dimension/lookup] record."
- Non-unique lookup → "Add a cardinality check confirming [lookup table] is 1:1 with [key]
  before this join."
- `UNION` instead of `UNION ALL` → "Replace `UNION` with `UNION ALL` if rows are already
  distinct across the two sets — add an explicit `DISTINCT` only if deduplication is genuinely
  needed."

**Default Severity:** Critical for accidental cross join and INNER-drops-valid-rows ·
High for non-unique join without guard.

**See Also:** FCT-001/FCT-002/FCT-007 (fact-layer join rules) · GLD-003/GLD-007 (Gold-layer
join correctness)

---

## SQL-002 — Filter Correctness & Null-Safe Predicates

**What This Rule Checks:** NULL-safe comparisons used (`IS NULL` / `IS NOT NULL`, not `= NULL`);
`NOT IN` with NULLs handled correctly; implicit type coercion in predicates prevented.

**Why It Matters:** `WHERE col = NULL` always evaluates to UNKNOWN (not TRUE) — it silently
matches nothing. `NOT IN (subquery)` with NULLs in the subquery silently matches nothing. Both
look like valid SQL but quietly return wrong results.

**How to Detect — Primary:** Check for `col = NULL` or `col != NULL` anywhere (always wrong —
use `IS NULL` / `IS NOT NULL`). Check `NOT IN` clauses where the right-side set could contain
NULLs. Check whether string/date comparisons could trigger implicit type coercion.

**How to Detect — Optional Confirmation:** None — these are syntactically visible issues.

**Compliant Pattern:** `IS NULL` / `IS NOT NULL` used for null checks. `NOT EXISTS` or `LEFT
JOIN ... WHERE rhs IS NULL` used instead of `NOT IN` where NULLs are possible. Explicit casts
before comparisons.

**Violation Indicators:** `WHERE col = NULL` · `NOT IN (SELECT ...)` where the subquery could
return NULLs · string/integer compared without explicit cast.

### ✅ Compliant Patterns

**1. NULL check uses IS NULL / IS NOT NULL**

```sql
SELECT * FROM silver.orders WHERE cancelled_date IS NULL;
SELECT * FROM silver.orders WHERE cancelled_date IS NOT NULL;
```

```python
df = df.filter(F.col("cancelled_date").isNull())
df = df.filter(F.col("cancelled_date").isNotNull())
```

*Why good:* `IS NULL` / `IS NOT NULL` are the only correct operators for null comparison — they
return TRUE or FALSE, never UNKNOWN. **Transferable pattern:** anywhere a null check appears,
`=` and `!=` are always wrong; `IS NULL` and `IS NOT NULL` are always correct, regardless of
SQL dialect.

**2. `NOT EXISTS` used instead of `NOT IN` where subquery could have NULLs**

```sql
SELECT * FROM silver.orders o
WHERE NOT EXISTS (
  SELECT 1 FROM silver.cancelled_orders c WHERE c.order_id = o.order_id
);
```

```python
# left_anti join is the PySpark equivalent of NOT EXISTS
result = orders_df.join(cancelled_df, "order_id", "left_anti")
```

*Why good:* `NOT EXISTS` short-circuits correctly when the subquery returns NULLs — unlike
`NOT IN`, which silently returns no rows. **Transferable pattern:** `NOT IN (SELECT ...)` is safe
only if the subquery is guaranteed null-free; for any nullable subquery, `NOT EXISTS` or
`left_anti` join is the correct form.

**3. Explicit cast before a type-mixed comparison**

```sql
WHERE CAST(order_id AS STRING) = incoming_order_ref
-- prevents implicit coercion ambiguity
```

```python
df = df.filter(F.col("order_id").cast("string") == F.col("incoming_order_ref"))
```

*Why good:* The cast is explicit — there's no ambiguity about which side is coerced.
**Transferable pattern:** comparing values of different types always involves an implicit rule
about which side gets coerced — making the cast explicit removes the ambiguity and ensures
the correct value range is used.

### ❌ Violation Patterns

**1. `col = NULL` — always evaluates to UNKNOWN, never matches**

```sql
SELECT * FROM silver.orders WHERE cancelled_date = NULL;
-- returns zero rows regardless of data
```

```python
df = df.filter(F.col("cancelled_date") == None)  # always False in PySpark
```

*Why bad:* `NULL = NULL` evaluates to UNKNOWN in SQL three-valued logic — it silently returns
zero rows. **Transferable pattern:** this is the most common silent-filter bug in SQL — it looks
like a valid filter but matches nothing and throws no error.

**2. `NOT IN` with a nullable subquery — silently matches nothing**

```sql
SELECT * FROM silver.orders WHERE order_id NOT IN (
  SELECT order_id FROM silver.excluded_orders
);
-- if silver.excluded_orders has even one NULL order_id, this returns zero rows
```

```python
excluded = excluded_df.select("order_id")  # may contain NULLs
result = orders_df.filter(~F.col("order_id").isin(excluded.collect()))
# if excluded contains NULL, isin comparison with NULL propagates UNKNOWN — no rows pass
```

*Why bad:* One NULL in the exclusion set makes `NOT IN` return nothing — silently excluding
every row in the main table. **Transferable pattern:** `NOT IN` with any NULLable subquery is a
time bomb — the one NULL that appears weeks later breaks the query completely.

**3. Implicit type coercion causes wrong comparison range**

```sql
WHERE order_date > '2024-01-01'  -- order_date is TIMESTAMP; string '2024-01-01' coerced
-- may compare TIMESTAMP to DATE coercion with timezone effects
```

```python
df = df.filter(F.col("order_date") > "2024-01-01")  # implicit string-to-date coercion
```

*Why bad:* The coercion rule isn't always predictable — a TIMESTAMP compared to a DATE-style
string may apply timezone offset implicitly, causing records at midnight to be
misclassified. **Transferable pattern:** any time a date/timestamp is compared to a string
literal, cast explicitly to avoid relying on implicit coercion rules that differ between engines.

**Recommendation Templates:**
- `= NULL` → "Replace `col = NULL` with `col IS NULL` — `= NULL` always evaluates to UNKNOWN."
- `NOT IN` with nullable subquery → "Replace `NOT IN (SELECT ...)` with `NOT EXISTS` or a
  `left_anti` join — `NOT IN` silently returns no rows when the subquery contains a NULL."
- Implicit coercion → "Add an explicit `CAST` before comparing [column] to [literal type]."

**Default Severity:** Critical for `= NULL` and `NOT IN` with nullable subquery (both silently
return wrong results) · Medium for implicit coercion (behavior is usually correct but
engine-dependent).

**See Also:** SQL-003 (explicit null handling in aggregations and expressions — a different
class of null issue than the predicate correctness problems covered here)

---

## SQL-003 — Explicit Null Handling

**What This Rule Checks:** Nulls in expressions and aggregations handled intentionally —
specifically, `COALESCE` / `NVL` / `IFNULL` / `NVL2` used for the right reasons and not used
to mask genuine data quality issues.

**Critical dual-nature note — this rule requires context-dependent detection:**

`COALESCE` has two legitimate uses that are indistinguishable from syntax alone:

- **Good use (FK safety net):** `COALESCE(d.customer_key, -1)` in a LEFT JOIN substitutes the
  unknown-member key for a NULL from a genuinely unresolved dimension lookup — this is correct,
  expected behavior as documented in DIM-002 and FCT-004.

- **Bad use (DQ masking):** `COALESCE(revenue, 0)` substituting zero for a NULL that should
  never be NULL on a fact row — this hides a genuine data quality issue by converting it to a
  value that silently enters aggregations.

Detection approach: check **why** the COALESCE exists, not just that it does. A COALESCE on a
column that should always have a value in a complete record is a DQ masker; a COALESCE on a
nullable JOIN result is a FK safety net.

**Why It Matters:** A `COALESCE(revenue, 0)` that hides a missing revenue value contributes
that zero to every downstream SUM — a real business event is counted as if it had zero value,
silently understating or distorting aggregates.

**How to Detect — Primary:** For each `COALESCE` / `NVL` / `IFNULL`, identify what the NULL
represents. Is it a nullable join result (FK safety net — expected)? Or a column that should
always have a value on a complete record (DQ masker — investigate)? Check whether the
substituted value is meaningful for the business event it represents.

**How to Detect — Optional Confirmation:** A null count on the column being COALESCE'd confirms
whether NULLs are actually occurring and at what frequency.

**Compliant Pattern:** COALESCE used on JOIN results (FK safety net), not on mandatory measure
columns. Mandatory measure NULLs are caught as DQ violations before COALESCE can substitute.

**Violation Indicators:** `COALESCE(mandatory_measure, 0)` on a column that should never be
NULL on a complete fact row · `COALESCE` applied without understanding what the NULL represents.

### ✅ Compliant Patterns

**1. COALESCE as FK safety net on a LEFT JOIN result (correct use)**

```sql
SELECT f.sale_id, COALESCE(d.customer_key, -1) AS customer_key
FROM silver.fact_sales f
LEFT JOIN gold.dim_customer d ON f.customer_id = d.customer_id AND d.is_current = 1;
-- NULL here = "no matching dimension record yet"; substituting -1 (unknown member) is correct
```

```python
result = (fact_df.join(dim_customer_df.filter("is_current = 1"), "customer_id", "left")
    .withColumn("customer_key", F.coalesce(F.col("customer_key"), F.lit(-1))))
```

*Why good:* The NULL is a known, expected outcome of a LEFT JOIN to a dimension — substituting
the unknown-member key is the documented pattern for this case. **Transferable pattern:** COALESCE
on a LEFT JOIN's nullable result is the FK safety net use — appropriate because the NULL has a
defined meaning (unresolved dimension reference), not because the data is missing or bad.

**2. NULL in a mandatory measure surfaced as DQ violation, not substituted**

```sql
-- Check BEFORE COALESCE: is NULL here a DQ issue?
SELECT COUNT(*) FROM staging.sales WHERE sale_amount IS NULL;
-- If non-zero: quarantine, don't substitute 0
```

```python
null_amounts = staging_df.filter(F.col("sale_amount").isNull()).count()
if null_amounts > 0:
    raise DataQualityError(f"{null_amounts} rows have NULL sale_amount — cannot substitute 0")
```

*Why good:* A NULL in `sale_amount` on a sales fact row is investigated as a data quality issue,
not substituted with zero and counted as a $0 sale. **Transferable pattern:** before applying
COALESCE to a mandatory measure, check whether a NULL there represents a real business event
with a zero value or a missing/unknown value — only the former should get a `0` substitution.

**3. COALESCE for safe display of optional attributes (non-measure columns)**

```sql
SELECT order_id, COALESCE(coupon_code, 'NO_COUPON') AS coupon_code
FROM silver.orders;
-- coupon_code IS nullable by design: not every order has a coupon
```

```python
df = df.withColumn("coupon_code", F.coalesce(F.col("coupon_code"), F.lit("NO_COUPON")))
```

*Why good:* `coupon_code` is genuinely optional — its NULL means "no coupon applied", and
substituting `'NO_COUPON'` is a valid, non-masking use. **Transferable pattern:** COALESCE on
a column that's explicitly designed to be nullable (optional attribute, not a mandatory measure)
is always appropriate — the NULL is meaningful and the substitution is descriptive.

### ❌ Violation Patterns

**1. COALESCE on a mandatory measure masks DQ issues**

```sql
SELECT sale_id, COALESCE(sale_amount, 0) AS sale_amount FROM silver.fact_sales;
-- sale_amount should never be NULL on a sales fact row; 0 substitution hides the gap
```

```python
df = df.withColumn("sale_amount", F.coalesce(F.col("sale_amount"), F.lit(0)))
# NULL sale_amount now contributes 0 to every SUM — a real event counted as $0
```

*Why bad:* A sale with NULL amount is a DQ issue — it means a transaction happened with no
recorded value. Substituting 0 makes it invisible in QA while silently distorting averages and
counts. **Transferable pattern:** `COALESCE(measure, 0)` is the DQ-masking anti-pattern —
measures that should never be NULL should have DQ checks, not COALESCE.

**2. COALESCE applied without understanding what the NULL represents**

```sql
SELECT claim_id, COALESCE(settlement_amount, 0) AS settlement_amount FROM silver.fact_claims;
-- Is NULL settlement a $0 settlement, or a not-yet-settled claim? Treated the same here.
```

```python
df = df.withColumn("settlement_amount", F.coalesce(F.col("settlement_amount"), F.lit(0)))
# an open claim and a $0 settlement are now indistinguishable
```

*Why bad:* `NULL` might mean "claim is open, not yet settled" — very different from a $0
settlement. Substituting 0 collapses two distinct states into one. **Transferable pattern:**
before any COALESCE, the reviewer must answer "what does NULL mean here?" — if the answer is
"I'm not sure," that's the gap to resolve, not the COALESCE to apply.

**3. Chain of COALESCEs that mask a sequence of potential DQ issues**

```sql
SELECT claim_id,
  COALESCE(COALESCE(settlement_amount, estimated_amount), 0) AS settlement_amount
-- chained: if settlement is NULL, use estimate; if estimate is NULL, use 0
```

*Why bad:* A chain of fallbacks hides which source the value actually came from — is this a real
settlement, an estimate, or a substituted zero? Downstream aggregations treat all three as the
same. **Transferable pattern:** a COALESCE chain is often a sign that multiple potential sources
or states should be handled with explicit CASE logic and clearly named output columns rather than
silently collapsed into one.

**Recommendation Templates:**
- COALESCE on mandatory measure → "Investigate why [measure] has NULLs — if it's a DQ issue,
  add a null check and quarantine, not a 0 substitution."
- Unknown NULL meaning → "Clarify what NULL means for [column] before substituting — 'not
  applicable', 'not yet known', and 'zero' are three different business states."
- COALESCE chain → "Replace the COALESCE chain with an explicit CASE that names which fallback
  is being used."

**Default Severity:**

| Facet | Severity | Basis |
|---|---|---|
| COALESCE on mandatory measure (DQ masker) | High | Silently distorts aggregations, likely surfaces in reconciliation |
| COALESCE on FK/JOIN result (correct use) | Not a violation | The FK safety net pattern is expected and correct |
| Unknown NULL semantics | Medium | Risk of misinterpretation that may be caught or may not |

**See Also:** SQL-002 (null-safe predicates — filter correctness for NULLs in WHERE clauses) ·
GEN-004 (data quality checks — where DQ issues should surface before COALESCE can hide them)

---

## SQL-004 — Date/Time Correctness

**What This Rule Checks:** Date arithmetic correct; boundary conditions handled (BETWEEN
inclusive on both ends); date truncation for aggregation; timezone applied consistently;
fiscal vs. calendar year alignment.

**Why It Matters:** An off-by-one-day boundary condition in a date filter silently excludes
every record on the boundary date — and because the records are missing (not wrong), the error
is invisible until a manual reconciliation reveals the gap.

**How to Detect — Primary:** Check whether `BETWEEN` is used on a datetime column (it includes
both endpoints, which produces double-counting at midnight boundaries). Check whether date
filters use `>= start AND < end` (the correct exclusive-end pattern) or `>= start AND <=
end_inclusive`. Check whether fiscal year alignment is handled explicitly or assumed to match
calendar year.

**How to Detect — Optional Confirmation:** For suspected boundary issues, comparing the total
against a trusted control total that was computed with a known-correct boundary is a reliable
secondary check.

**Compliant Pattern:** Date ranges use `>= start AND < end_exclusive`. `BETWEEN` is used only on
date (not datetime) columns, knowingly. Timezone conversion explicit. Fiscal/calendar year
alignment documented.

**Violation Indicators:** `BETWEEN` on a TIMESTAMP column · `<=` on a period-end boundary where
`<` was needed · no timezone conversion before comparison.

### ✅ Compliant Patterns

**1. Exclusive end boundary for date range filters**

```sql
WHERE sale_date >= '2024-01-01' AND sale_date < '2024-02-01'
-- correct: Jan 2024 only, no ambiguity at midnight boundary
```

```python
df = df.filter((F.col("sale_date") >= "2024-01-01") & (F.col("sale_date") < "2024-02-01"))
```

*Why good:* `< 2024-02-01` cleanly excludes all of February regardless of whether `sale_date`
is a DATE or TIMESTAMP — there's no midnight ambiguity. **Transferable pattern:** the exclusive
end pattern (`< next_period_start`) is the universally safe form for date range filters because
it works correctly for both DATE and TIMESTAMP columns.

**2. BETWEEN avoided on TIMESTAMP columns — used only on DATE**

```sql
-- DATE column: BETWEEN is safe (no time component)
WHERE order_date BETWEEN '2024-01-01' AND '2024-01-31'
-- TIMESTAMP column: BETWEEN used only when midnight-inclusive is explicitly intended
-- Otherwise: use >= start AND < end
```

```python
# Safe on DATE: filter("order_date BETWEEN '2024-01-01' AND '2024-01-31'")
# For TIMESTAMP: explicit exclusive end avoids midnight ambiguity
df = df.filter((F.col("created_at") >= "2024-01-01") & (F.col("created_at") < "2024-02-01"))
```

*Why good:* `BETWEEN` on a TIMESTAMP including `23:59:59.999` on the end-date is fine; `BETWEEN`
on a TIMESTAMP that could include midnight of the end date is ambiguous. **Transferable pattern:**
`BETWEEN` is intuitive for DATE ranges, risky for TIMESTAMP ranges — consistent use of the
exclusive-end pattern eliminates the ambiguity entirely.

**3. Fiscal year alignment handled explicitly**

```sql
-- Fiscal year runs April 1 – March 31.
-- FY2024 = 2024-04-01 to 2025-03-31 (not calendar 2024).
WHERE sale_date >= '2024-04-01' AND sale_date < '2025-04-01'
-- fiscal_year column derived explicitly, not assumed from YEAR(sale_date)
```

```python
# Fiscal year: April–March. FY2024 starts 2024-04-01.
df = df.withColumn("fiscal_year",
    F.when(F.month("sale_date") >= 4, F.year("sale_date"))
    .otherwise(F.year("sale_date") - 1))
```

*Why good:* The fiscal year calculation is explicit and commented — no assumption that
`YEAR(date)` equals the fiscal year. **Transferable pattern:** any business that doesn't use a
January–December fiscal year needs an explicit fiscal year derivation; `YEAR(date)` is always
calendar year, never fiscal year by default.

### ❌ Violation Patterns

**1. BETWEEN on TIMESTAMP column — boundary ambiguity**

```sql
WHERE created_at BETWEEN '2024-01-01' AND '2024-01-31'
-- '2024-01-31' is implicitly '2024-01-31 00:00:00' — excludes the entire day of Jan 31
```

```python
df = df.filter(F.col("created_at").between("2024-01-01", "2024-01-31"))
# TIMESTAMP: '2024-01-31' = midnight only; records at 09:00 on Jan 31 are excluded
```

*Why bad:* `BETWEEN '2024-01-01' AND '2024-01-31'` on a TIMESTAMP only includes records up to
midnight of Jan 31 — a full day of January 31 records is silently excluded. **Transferable
pattern:** BETWEEN-on-TIMESTAMP is nearly always wrong for period filters — use the exclusive
end pattern instead.

**2. Off-by-one inclusive end boundary double-counts the boundary date**

```sql
WHERE sale_date >= '2024-01-01' AND sale_date <= '2024-01-31'
-- and then next period starts: sale_date >= '2024-01-31' AND sale_date <= '2024-02-29'
-- 2024-01-31 is counted in both periods
```

```python
# Period 1: col >= jan1 AND col <= jan31
# Period 2: col >= jan31 AND col <= feb29
# jan31 midnight records appear in both
df_jan = df.filter((F.col("sale_date") >= "2024-01-01") & (F.col("sale_date") <= "2024-01-31"))
df_feb = df.filter((F.col("sale_date") >= "2024-01-31") & (F.col("sale_date") <= "2024-02-29"))
```

*Why bad:* The boundary date is counted in both adjacent periods — every month's total is
slightly overstated by exactly the boundary date's records. **Transferable pattern:** inclusive-
end boundaries for adjacent periods always produce a one-day overlap at the join; exclusive-end
boundaries eliminate this entirely.

**3. Fiscal year assumed to equal calendar year — silently wrong for non-Jan fiscal starts**

```sql
-- Intended: FY2024 totals; actual: calendar year 2024 totals
WHERE YEAR(sale_date) = 2024
-- for a company with April fiscal year start, this is wrong by 3 months on each side
```

```python
df = df.filter(F.year("sale_date") == 2024)  # calendar year, not fiscal year
```

*Why bad:* For an April–March fiscal year, Q4-FY2024 (Jan–Mar 2025) is excluded and Q4-CY2023
(Oct–Dec 2023) is included — the filter mixes two fiscal years' data. **Transferable pattern:**
`YEAR()` always returns the calendar year; any business that uses a non-January fiscal start
must never use `YEAR()` alone to filter for a fiscal period.

**Recommendation Templates:**
- BETWEEN on TIMESTAMP → "Replace `BETWEEN` with `>= start AND < exclusive_end` for TIMESTAMP
  columns."
- Inclusive end boundary overlapping adjacent periods → "Use `< [next_period_start]` instead of
  `<= [period_end]` to eliminate the boundary-date double-count."
- Calendar vs fiscal year → "Replace `YEAR([date]) = [year]` with an explicit fiscal year
  derivation — `YEAR()` is always calendar year, never fiscal."

**Default Severity:** Critical for off-by-one inclusive boundaries that double-count across
adjacent periods · High for BETWEEN on TIMESTAMP (silent exclusion) · Medium for missing fiscal
alignment (usually catches at business review if the business uses a non-Jan fiscal year, but
not always).

**See Also:** GEN-003 (incremental load watermark boundary conditions — the same `>` vs `>=`
issue applied to watermark filters) · SQL-002 (null-safe filter correctness)

---

## Rule Recap

- **SQL-001** — Join Correctness & Row-Count Control
- **SQL-002** — Filter Correctness & Null-Safe Predicates
- **SQL-003** — Explicit Null Handling
- **SQL-004** — Date/Time Correctness
