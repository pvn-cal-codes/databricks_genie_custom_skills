# Gold Layer Checks

Gold should be business-ready — metrics follow approved definitions, grain is clear,
dimensions are joined correctly, and the data reconciles against trusted sources. Every check
here protects the layer consumers rely on without applying additional transformation logic
themselves.

## Table of Contents

- [GLD-001 — Business Definition Conformance & Documentation](#gld-001--business-definition-conformance--documentation)
- [GLD-002 — Grain Definition & Aggregation Correctness](#gld-002--grain-definition--aggregation-correctness)
- [GLD-003 — Dimension Join Accuracy at Gold Consumption](#gld-003--dimension-join-accuracy-at-gold-consumption)
- [GLD-004 — SCD Handling at Gold Consumption](#gld-004--scd-handling-at-gold-consumption)
- [GLD-005 — Reporting Filter Alignment](#gld-005--reporting-filter-alignment)
- [GLD-006 — Reconciliation Against Trusted Sources](#gld-006--reconciliation-against-trusted-sources)
- [GLD-007 — Double-Counting Prevention at Gold Consumption](#gld-007--double-counting-prevention-at-gold-consumption)
- [GLD-008 — Sensitive Data Exposure Awareness](#gld-008--sensitive-data-exposure-awareness)
- [Quick Reviewer Self-Check](#quick-reviewer-self-check)
- [Rule Recap](#rule-recap)

---

## GLD-001 — Business Definition Conformance & Documentation

**What This Rule Checks:** Metrics follow approved business definitions; business users can
consume without extra logic; the business rule or formula behind each metric is commented in
code, not just correct.

**Why It Matters:** A Gold metric that's numerically correct but doesn't match the approved
business definition will produce a number that disagrees with every other official report — and
nobody can tell from the output alone whether the disagreement is a code bug or a definition
difference.

**How to Detect — Primary:** Check whether metric definitions reference an approved glossary or
spec. Check whether complex calculations carry a comment explaining the business rule (not just
the formula's mechanics). Check whether a business user would need to add any filter, join, or
transformation before querying this table.

**How to Detect — Optional Confirmation:** None — business-definition alignment and formula
documentation are both visible from the code itself.

**Compliant Pattern:** Metrics reference their approved definition by name or document. Formulas
carry a comment naming the business rule and any key exclusions. The table is directly queryable
for its stated purpose.

**Violation Indicators:** A metric named "revenue" without any comment on what's included or
excluded · a formula that's numerically correct but silently implements a different logic than
the approved definition · a Gold table requiring additional joins or filters before it can
actually be used.

### ✅ Compliant Patterns

**1. Metric references an approved definition with formula documented**

```sql
-- Net Premium Written: gross written premium minus ceded premium.
-- Definition per Finance Glossary v3.2 (finance-glossary.confluence.calfus.com)
CREATE OR REPLACE TABLE gold.fact_premium AS
SELECT policy_id,
  gross_written_premium - ceded_premium AS net_premium_written
FROM silver.policy;
```

```python
# Net Premium Written = gross_written_premium - ceded_premium
# Definition: Finance Glossary v3.2 — excludes intra-group treaties per reinsurance policy
df = df.withColumn("net_premium_written", F.col("gross_written_premium") - F.col("ceded_premium"))
```

*Why good:* The comment names the business rule and where its definition lives — a reviewer can
verify the formula against the source, not just trust that it's right. **Transferable pattern:**
any derived metric needs a comment stating what it includes, what it excludes, and where the
definition came from — the same discipline GEN-001 requires for any business-rule filter.

**2. Table queryable directly, no additional logic required**

```sql
CREATE OR REPLACE TABLE gold.dim_customer_360 AS
SELECT c.customer_id, c.name, p.active_policy_count, s.lifetime_value
FROM silver.customer c
LEFT JOIN gold.customer_policy_summary p ON c.customer_id = p.customer_id
LEFT JOIN gold.customer_lifetime_value s ON c.customer_id = s.customer_id;
```

```python
customer_360 = (customer_df
    .join(policy_summary_df, "customer_id", "left")
    .join(lifetime_value_df, "customer_id", "left"))
customer_360.write.saveAsTable("gold.dim_customer_360")
```

*Why good:* A BI tool or analyst can query `gold.dim_customer_360` directly — every needed
attribute is pre-joined. **Transferable pattern:** Gold earns its "business-ready" label when
nothing needs to be added before it can actually be used.

**3. Key exclusion documented alongside the formula**

```sql
-- Active policy count: count of policies with status = 'ACTIVE' only.
-- Excludes: CANCELLED, EXPIRED, LAPSED — per standard reporting convention agreed 2023-Q3.
SELECT customer_id, COUNT(*) AS active_policy_count
FROM silver.policy WHERE policy_status = 'ACTIVE'
GROUP BY customer_id;
```

```python
# Active policy count: ACTIVE only. Excludes CANCELLED, EXPIRED, LAPSED.
# Per reporting convention agreed 2023-Q3.
active_df = policy_df.filter(F.col("policy_status") == "ACTIVE")
result = active_df.groupBy("customer_id").count().withColumnRenamed("count", "active_policy_count")
```

*Why good:* The exclusion is as important as the inclusion — documenting it here means a future
engineer won't accidentally expand the scope by "fixing" an apparent gap. **Transferable
pattern:** documenting both what's included AND what's deliberately excluded prevents scope
creep that looks like a bugfix.

### ❌ Violation Patterns

**1. Formula correct but no definition reference or comment**

```sql
CREATE OR REPLACE TABLE gold.fact_premium AS
SELECT policy_id, gross_written_premium - ceded_premium AS net_premium_written
FROM silver.policy;
```

```python
df = df.withColumn("net_premium_written", F.col("gross_written_premium") - F.col("ceded_premium"))
```

*Why bad:* The math may be right, but there's no way to verify it matches the approved
definition — two tables could each "correctly" compute net premium written using subtly different
inclusions/exclusions. **Transferable pattern:** a correct formula without a definition
reference is unverifiable — it can match or diverge from the official definition and nobody can
tell without reading external documentation.

**2. Gold table requiring additional filters before use**

```sql
-- consumers need to add WHERE year = YEAR(CURRENT_DATE()) to get current-year data
CREATE OR REPLACE TABLE gold.fact_sales AS
SELECT * FROM silver.sales;
```

```python
df = spark.table("silver.sales")
df.write.saveAsTable("gold.fact_sales")  # no filtering or scoping applied at Gold
```

*Why bad:* If every consumer has to independently add the same filter before this table is
useful, Gold isn't business-ready — it's a renamed Silver. **Transferable pattern:** any filter
a business user is expected to apply every time they query a Gold table should be pre-applied
in Gold itself.

**3. Metric name implies a standard definition that isn't implemented**

```sql
-- "Revenue" here is actually gross collected, not net recognized revenue
CREATE OR REPLACE TABLE gold.monthly_kpis AS
SELECT month, SUM(collected_amount) AS revenue FROM silver.payments GROUP BY month;
```

```python
df = payments_df.groupBy("month").agg(F.sum("collected_amount").alias("revenue"))
df.write.saveAsTable("gold.monthly_kpis")
```

*Why bad:* "Revenue" implies recognized revenue to most finance consumers — calling a collected
amount by that name causes genuine confusion in reporting. **Transferable pattern:** metric names
in Gold carry implicit contract with consumers; deviating from standard terminology without a
comment creates a silent definition disagreement.

**Recommendation Templates:**
- No definition reference → "Add a comment naming the business definition and where it's
  documented — the formula alone isn't verifiable."
- Consumer-applied filters → "Pre-apply [filter] in Gold so consumers don't need to add it
  themselves."
- Misleading name → "Either rename [metric] to reflect what it actually measures, or add a
  comment explaining how it differs from the standard definition."

**Default Severity:** High, uniform — definition misalignment in Gold propagates silently into
every downstream report, but it does eventually surface when reports disagree with each other.

**See Also:** GEN-007 (column-level comment discipline, applied specifically to Gold metrics) ·
MART-001 (same principle for Mart view calculations)

---

## GLD-002 — Grain Definition & Aggregation Correctness

**What This Rule Checks:** Granularity is clearly defined; aggregations are correct at that
grain.

**Why It Matters:** A Gold table whose grain isn't documented leaves every consumer guessing
whether a query needs a `GROUP BY` or not — and an aggregation computed at the wrong grain
produces numbers that are silently wrong at every level.

**How to Detect — Primary:** Check whether the table's grain is stated — in a DDL comment,
table-level COMMENT, or introductory SQL comment. Check whether aggregation functions are
applied at a `GROUP BY` level that matches the documented grain. Check whether any join in the
build path could be multiplying rows before the aggregation, inflating results.

**How to Detect — Optional Confirmation:** A `COUNT(*) vs COUNT(DISTINCT key)` comparison
against the live table can confirm whether the grain is actually enforced at load time — useful
secondary check.

**Compliant Pattern:** Grain stated explicitly. Aggregations applied after any row-multiplying
joins. `GROUP BY` columns match the stated grain exactly.

**Violation Indicators:** No comment or DDL attribute stating what the grain of this table is ·
`GROUP BY` that doesn't match the table's documented grain · an aggregation applied before a
join that could multiply rows.

### ✅ Compliant Patterns

**1. Grain explicitly stated in table definition**

```sql
-- Grain: one row per customer per calendar month.
CREATE OR REPLACE TABLE gold.customer_monthly_summary
COMMENT 'Grain: one row per customer_id per month_start_date'
AS SELECT customer_id, DATE_TRUNC('MONTH', order_date) AS month_start_date,
  SUM(order_amount) AS total_amount
FROM silver.orders GROUP BY customer_id, DATE_TRUNC('MONTH', order_date);
```

```python
# Grain: one row per customer per calendar month
result = (orders_df
    .withColumn("month_start_date", F.date_trunc("MONTH", F.col("order_date")))
    .groupBy("customer_id", "month_start_date")
    .agg(F.sum("order_amount").alias("total_amount")))
```

*Why good:* The grain is visible in the DDL comment so any consumer knows exactly what level of
detail to expect. **Transferable pattern:** stating grain at the DDL level makes it part of the
table's contract, not just an implicit assumption — applies whether it's written as a SQL comment
or a PySpark `.comment()` call.

**2. Aggregation applied after join, not before**

```sql
SELECT o.customer_id, SUM(o.order_amount) AS total_amount
FROM silver.orders o
JOIN silver.customer c ON o.customer_id = c.customer_id
GROUP BY o.customer_id;
```

```python
result = (orders_df
    .join(customer_df, "customer_id")
    .groupBy("customer_id")
    .agg(F.sum("order_amount").alias("total_amount")))
```

*Why good:* The join doesn't multiply rows because `customer_id` is the grain on both sides — and
the aggregation happens after the join, at the declared grain. **Transferable pattern:** an
aggregation applied before a join that multiplies rows inflates the metric; the correct order is
join first, aggregate after.

**3. `GROUP BY` columns match stated grain exactly**

```sql
-- Grain: one row per product per region per month.
SELECT product_id, region_id, DATE_TRUNC('MONTH', sale_date) AS sale_month,
  SUM(quantity) AS units_sold
FROM silver.sales
GROUP BY product_id, region_id, DATE_TRUNC('MONTH', sale_date);
```

```python
result = (sales_df
    .withColumn("sale_month", F.date_trunc("MONTH", "sale_date"))
    .groupBy("product_id", "region_id", "sale_month")
    .agg(F.sum("quantity").alias("units_sold")))
```

*Why good:* `GROUP BY` mirrors the declared grain exactly — no extra collapsing, no missing
dimension that would change the level of detail consumers expect. **Transferable pattern:** if a
column is in the stated grain, it must be in the `GROUP BY`; if it's not in the stated grain, it
must be aggregated.

### ❌ Violation Patterns

**1. No grain documentation — table structure is ambiguous**

```sql
CREATE OR REPLACE TABLE gold.customer_summary AS
SELECT customer_id, SUM(order_amount) AS total_amount FROM silver.orders GROUP BY customer_id;
```

```python
result = orders_df.groupBy("customer_id").agg(F.sum("order_amount").alias("total_amount"))
result.write.saveAsTable("gold.customer_summary")
# no comment, no DDL COMMENT, no documentation of what grain this represents
```

*Why bad:* Is this all time? This month? This year? Every consumer who queries it has to guess.
**Transferable pattern:** an undocumented grain forces every consumer to reverse-engineer the
level of detail from the data itself — same category of ambiguity GEN-001 flags for
undocumented business-rule filters.

**2. `GROUP BY` doesn't match stated grain**

```sql
-- Grain: one row per customer per month.
SELECT customer_id, SUM(order_amount) AS total_amount
FROM silver.orders
GROUP BY customer_id;  -- month is missing from GROUP BY — actually one row per customer (all time)
```

```python
# stated grain: one row per customer per month
result = orders_df.groupBy("customer_id").agg(F.sum("order_amount").alias("total_amount"))
# month_start_date missing from groupBy — aggregates all time, not per-month
```

*Why bad:* The stated grain and the actual grain disagree — a consumer relying on the comment gets
different data than the comment promises. **Transferable pattern:** a `GROUP BY` that doesn't
match its own declared grain is a silent contract violation with every downstream consumer.

**3. Aggregation applied before a row-multiplying join**

```sql
SELECT s.customer_id, s.total_amount, c.region
FROM (SELECT customer_id, SUM(order_amount) AS total_amount FROM silver.orders GROUP BY customer_id) s
JOIN silver.customer c ON s.customer_id = c.customer_id;
-- if customer has multiple rows in silver.customer (e.g., SCD Type 2), total_amount is multiplied
```

```python
agg_df = orders_df.groupBy("customer_id").agg(F.sum("order_amount").alias("total_amount"))
result = agg_df.join(customer_df, "customer_id")  # if customer_df has >1 row per customer_id, total_amount multiplies
```

*Why bad:* If the join later proves to return more than one row per customer (because `silver.customer`
has a SCD Type 2 history), every aggregated amount is silently doubled. **Transferable pattern:**
aggregating before a join whose cardinality isn't guaranteed-one-to-one is the same root cause as
GLD-007's fan-out pattern — just placed at the pre-aggregation step rather than post.

**Recommendation Templates:**
- No grain documentation → "Add a COMMENT or DDL-level annotation stating the grain of this table."
- `GROUP BY`/grain mismatch → "Reconcile the `GROUP BY` with the stated grain — either update the
  grain statement or add [missing dimension] to `GROUP BY`."
- Aggregation before row-multiplying join → "Perform the join first and verify its cardinality
  before aggregating."

**Default Severity:** High, uniform — a wrong grain is silent and corrupts every downstream
aggregation that trusts the Gold table's contract.

**See Also:** GLD-007 (double-counting from fan-out specifically) · FCT-001 (same grain principle
applied to fact tables) · FCT-007 (aggregation-level violations)

---

## GLD-003 — Dimension Join Accuracy at Gold Consumption

**What This Rule Checks:** Gold tables/views join to dimension surrogate keys correctly, using
correct business keys at the join condition.

**Why It Matters:** A Gold table that joins to a dimension on the wrong key silently produces
wrong attribute values — the numbers might look plausible, but they describe the wrong entity.

**How to Detect — Primary:** Check whether Gold joins use the dimension's surrogate key (not the
natural/business key, which may not be unique across time in Type 2 dimensions). Check whether
the join condition uses the right key columns — a composite business key joined on only one
component silently merges unrelated entities.

**How to Detect — Optional Confirmation:** None — join-key correctness is visible from the
SQL/code itself.

**Compliant Pattern:** Gold joins use the dimension's surrogate key where available. Where the
join must use a business key (e.g., Silver-to-dimension), the full composite key is used.

**Violation Indicators:** A join to a Type 2 dimension on the natural/business key (returns
multiple rows, one per history record) · a join using only part of a composite business key.

### ✅ Compliant Patterns

**1. Join uses dimension surrogate key, not natural key**

```sql
SELECT f.sale_id, d.customer_name, d.region
FROM silver.fact_sales f
JOIN gold.dim_customer d ON f.customer_key = d.customer_key;
-- surrogate key join: one fact row → one dimension row, guaranteed
```

```python
result = fact_df.join(dim_customer_df, "customer_key")  # surrogate key, clean 1:1
```

*Why good:* A surrogate key is stable, unique per row, and designed to be joined on — it's the
dimension's contract with fact tables. **Transferable pattern:** wherever a dimension surrogate
key exists, use it — joining on a natural/business key bypasses the stability the surrogate was
created to provide.

**2. Full composite business key used where no surrogate is available**

```sql
SELECT f.*, d.region_name
FROM silver.orders f
JOIN silver.region d ON f.source_system = d.source_system AND f.region_code = d.region_code;
-- both parts of the composite key used
```

```python
result = orders_df.join(region_df, ["source_system", "region_code"])  # both key components
```

*Why good:* The full composite key is used — not just one component that happens to be named the
same in both tables but isn't independently unique. **Transferable pattern:** any join on a key
that's documented as composite must include every component.

**3. Join type verified appropriate for the relationship**

```sql
SELECT f.sale_id, d.customer_name
FROM silver.fact_sales f
LEFT JOIN gold.dim_customer d ON f.customer_key = d.customer_key;
-- LEFT JOIN: fact rows without a matching customer (late-arriving or unknown) are retained
```

```python
result = fact_df.join(dim_customer_df, "customer_key", "left")  # explicit join type
```

*Why good:* The explicit LEFT JOIN preserves fact rows whose dimension key doesn't match yet,
rather than silently dropping them via an INNER JOIN. **Transferable pattern:** the join type is
a business decision — INNER vs. LEFT isn't a style preference, it's a choice about which rows
survive.

### ❌ Violation Patterns

**1. Join to Type 2 dimension on natural key returns multiple rows**

```sql
SELECT f.sale_id, d.customer_name
FROM silver.fact_sales f
JOIN gold.dim_customer d ON f.customer_id = d.customer_id;
-- dim_customer is Type 2; customer_id is not unique — multiple history records per customer
```

```python
result = fact_df.join(dim_customer_df, "customer_id")  # natural key, multiplies rows for Type 2
```

*Why bad:* A Type 2 dimension has multiple rows per natural key — one per history period. Joining
on the natural key instead of the surrogate returns one fact row per history record, silently
inflating every downstream aggregation. **Transferable pattern:** the moment a dimension is
Type 2, its natural key is no longer unique and can't be used as a join key — the surrogate is
the only safe option.

**2. Only one part of a composite key used**

```sql
SELECT f.*, d.region_name
FROM silver.orders f
JOIN silver.region d ON f.region_code = d.region_code;
-- source_system is the other half of the composite key; omitted here
```

```python
result = orders_df.join(region_df, "region_code")  # source_system silently ignored
```

*Why bad:* `region_code` alone may be the same value in two different source systems, mapping a
fact from System A to System B's region attributes. **Transferable pattern:** joining on half a
composite key is the same failure mode as partitioning a dedup window on half a composite
business key — SLV-002's "partition key narrower than the actual business key."

**3. Join type defaults to INNER where LEFT was needed**

```sql
SELECT f.sale_id, d.customer_name
FROM silver.fact_sales f
JOIN gold.dim_customer d ON f.customer_key = d.customer_key;
-- INNER JOIN silently drops facts for late-arriving or unknown customers
```

```python
result = fact_df.join(dim_customer_df, "customer_key")  # default INNER — drops unmatched fact rows
```

*Why bad:* Fact rows with an unknown or late-arriving customer key are silently excluded —
totals are understated by exactly however many such rows exist, with no indication anything was
dropped. **Transferable pattern:** same root cause as FCT-004's COALESCE/INNER-JOIN issue — the
pattern that was supposed to protect fact rows (the default join) instead silently eliminates
them.

**Recommendation Templates:**
- Natural-key join on Type 2 dimension → "Join `dim_customer` on `customer_key` (surrogate),
  not `customer_id` (natural key) — the natural key is not unique in a Type 2 dimension."
- Partial composite key → "Add [missing key component] to the join condition."
- INNER instead of LEFT → "Change to a LEFT JOIN unless you've confirmed that every fact row
  has a matching dimension record."

**Default Severity:** High, uniform — wrong join key silently produces wrong attributes on
every affected fact row.

**See Also:** FCT-002 (dimension key resolution during fact table build, vs. this rule's
Gold-layer consumption view) · FCT-004 (unknown/late-arriving dimension handling)

---

## GLD-004 — SCD Handling at Gold Consumption

**What This Rule Checks:** Gold tables/views pull correct point-in-time attribute values from
Type 2 dimensions — not just the "current" record, when historical accuracy is required.

**Why It Matters:** A Gold report that always joins to `is_current = 1` will show today's
customer attributes on a sale that happened two years ago, silently "correcting" history to
match the present — which looks correct until someone notices the address on a 2022 invoice
reflects a 2024 move.

**How to Detect — Primary:** Check whether the use case requires point-in-time accuracy. If
yes, check whether the join uses a date-effective band (`>= effective_start_date AND <
effective_end_date`) rather than `is_current = 1`. Check whether the join's temporal columns
are documented with a comment stating which event date is being aligned to.

**How to Detect — Optional Confirmation:** None — the join pattern is directly visible in the
code.

**Compliant Pattern:** Point-in-time use cases use a date-effective band join. Current-view use
cases use `is_current = 1` explicitly, with a comment confirming "current attributes intended."

**Violation Indicators:** `is_current = 1` in a query over historical fact data with no comment
confirming this is intentional · no temporal join condition at all on a Type 2 dimension.

### ✅ Compliant Patterns

**1. Point-in-time join using date-effective band**

```sql
SELECT f.sale_id, f.sale_date, d.customer_name, d.address
FROM silver.fact_sales f
JOIN gold.dim_customer d
  ON f.customer_key = d.customer_key
  AND f.sale_date >= d.effective_start_date
  AND f.sale_date < d.effective_end_date;
-- returns the customer attributes that were true on the sale date
```

```python
result = (fact_df.join(dim_customer_df,
    (fact_df.customer_key == dim_customer_df.customer_key) &
    (fact_df.sale_date >= dim_customer_df.effective_start_date) &
    (fact_df.sale_date < dim_customer_df.effective_end_date)))
```

*Why good:* Every fact row is matched to the dimension record that was valid on the day the
event happened — history is preserved accurately. **Transferable pattern:** any report that
aggregates or displays historical facts alongside dimension attributes needs the date-effective
join, regardless of which API expresses the band condition.

**2. Current-view join documented as intentionally current**

```sql
-- Current customer view: intentionally shows today's attributes on all historical orders.
-- This is correct for the Customer 360 dashboard, which only cares about current state.
SELECT f.sale_id, d.customer_name, d.region
FROM silver.fact_sales f
JOIN gold.dim_customer d ON f.customer_key = d.customer_key AND d.is_current = 1;
```

```python
# Intentionally using current record only — Customer 360 shows present-day attributes.
current_dim = dim_customer_df.filter(F.col("is_current") == 1)
result = fact_df.join(current_dim, "customer_key")
```

*Why good:* The comment confirms the `is_current = 1` join is a deliberate choice, not an
accidental assumption. **Transferable pattern:** `is_current = 1` isn't always wrong — it's
wrong specifically for historical analysis; for present-state views it's correct, but it needs a
comment so a reviewer can confirm the intent rather than treating it as a potential bug.

**3. Temporal join column documented**

```sql
-- Using sale_date (transaction date) as the alignment point, not payment_date.
-- Per finance team agreement: attributes should reflect the state at transaction time.
SELECT f.sale_id, d.region
FROM silver.fact_sales f
JOIN gold.dim_customer d
  ON f.customer_key = d.customer_key
  AND f.sale_date >= d.effective_start_date
  AND f.sale_date < d.effective_end_date;
```

```python
# sale_date is the alignment point — attributes at transaction time, not payment time.
result = fact_df.join(dim_customer_df,
    (fact_df.customer_key == dim_customer_df.customer_key) &
    (fact_df.sale_date >= dim_customer_df.effective_start_date) &
    (fact_df.sale_date < dim_customer_df.effective_end_date))
```

*Why good:* The choice of which date column to align on (transaction vs. payment vs. booking)
encodes a business decision that's worth stating explicitly. **Transferable pattern:** a
date-effective join has two parameters: the dimension's band columns AND the fact's alignment
date — both need to be deliberate and documented.

### ❌ Violation Patterns

**1. `is_current = 1` on a historical report with no comment**

```sql
SELECT f.sale_id, f.sale_date, d.customer_name, d.address
FROM silver.fact_sales f
JOIN gold.dim_customer d ON f.customer_key = d.customer_key AND d.is_current = 1;
-- shows today's address on every historical sale, silently rewriting history
```

```python
current_dim = dim_customer_df.filter(F.col("is_current") == 1)
result = fact_df.join(current_dim, "customer_key")  # no comment — historical accuracy?
```

*Why bad:* Today's address on a 2022 sale looks plausible enough that nobody notices until a
manual audit finds the inconsistency. **Transferable pattern:** `is_current = 1` without a
comment is the most common silent-history-rewrite in Gold — it looks like a correct filter when
it's actually a business decision that needs to be made consciously.

**2. No temporal condition at all — ambiguous cardinality**

```sql
SELECT f.sale_id, d.customer_name
FROM silver.fact_sales f
JOIN gold.dim_customer d ON f.customer_key = d.customer_key;
-- dim_customer is Type 2; this join returns one row per history record per fact
```

```python
result = fact_df.join(dim_customer_df, "customer_key")
# no is_current, no date band — multiplies every fact by the number of history records
```

*Why bad:* The join returns multiple dimension rows per fact row — every aggregation downstream
is multiplied by the number of history records for each customer. **Transferable pattern:** a
join to a Type 2 dimension with neither a date-band nor `is_current = 1` produces a row-
multiplication that's the same failure GLD-003 Violation 1 flags, but here caused by missing
temporal filtering rather than a wrong key column.

**3. Wrong alignment date used silently**

```sql
-- joining on payment_date, but sale_date was the agreed alignment point
SELECT f.sale_id, d.region
FROM silver.fact_sales f
JOIN gold.dim_customer d
  ON f.customer_key = d.customer_key
  AND f.payment_date >= d.effective_start_date
  AND f.payment_date < d.effective_end_date;
```

```python
result = fact_df.join(dim_customer_df,
    (fact_df.customer_key == dim_customer_df.customer_key) &
    (fact_df.payment_date >= dim_customer_df.effective_start_date) &
    (fact_df.payment_date < dim_customer_df.effective_end_date))
# payment_date used — misaligns from agreed transaction-time standard
```

*Why bad:* `payment_date` can be days or weeks after `sale_date` — a customer who moved between
those two dates gets the wrong region on every such transaction. **Transferable pattern:** all
three parts of a date-effective join (start column, end column, alignment date) are business
decisions — getting two of three right leaves the third as a silent attribution error.

**Recommendation Templates:**
- `is_current = 1` on historical data → "Replace `is_current = 1` with a date-effective band
  join on `sale_date` if historical accuracy is required — add a comment if current-only is
  intentional."
- No temporal condition → "Add either `is_current = 1` (for current-state views) or a date-
  effective band (for historical accuracy) to the dimension join."
- Wrong alignment date → "Confirm the alignment date — [payment_date vs. sale_date] was agreed
  to be [X] per [reference]."

**Default Severity:** High, uniform — wrong point-in-time attributes silently mis-report history
on every affected row.

**See Also:** DIM-004/DIM-005 (where the Type 2 structure and behavioral correctness are built —
this rule checks Gold's correct consumption of that structure) · FCT-003 (the same date-
effective join pattern applied during fact table build)

---

## GLD-005 — Reporting Filter Alignment

**What This Rule Checks:** Filters applied in Gold match the reporting requirements they serve —
deliberately chosen, documented, and not silently excluding data a consumer would expect.

**Why It Matters:** A filter that's correct for one report's definition silently breaks another
report built on the same Gold table — without documentation, nobody can tell whether a filter
was intentional or an oversight.

**How to Detect — Primary:** Check whether every `WHERE` clause or `.filter()` in the Gold build
path carries a comment explaining the business requirement it satisfies. Check whether the
filter scope matches Gold's intended audience — a filter serving one specific dashboard that
lives at Gold level prevents other consumers from accessing the excluded data.

**How to Detect — Optional Confirmation:** None — filter presence and documentation are visible
directly in code.

**Compliant Pattern:** Filters at Gold are tied to the table's stated purpose, documented with
the business requirement they satisfy. Consumer-specific filters live in Mart views or
downstream, not in the Gold layer itself.

**Violation Indicators:** A `WHERE` clause with no comment on which requirement it satisfies ·
a filter that serves only one downstream consumer embedded in a shared Gold table.

### ✅ Compliant Patterns

**1. Filter documented with the requirement it satisfies**

```sql
-- Filter: current year only. Per FP&A requirement: Gold fact_sales covers rolling 12 months
-- for performance reasons; historical data served from archive.fact_sales.
CREATE OR REPLACE TABLE gold.fact_sales AS
SELECT * FROM silver.sales
WHERE sale_date >= ADD_MONTHS(DATE_TRUNC('YEAR', CURRENT_DATE()), -12);
```

```python
# Rolling 12 months: FP&A requirement. Historical data in archive.fact_sales.
cutoff = F.add_months(F.date_trunc("YEAR", F.current_date()), -12)
df = silver_df.filter(F.col("sale_date") >= cutoff)
```

*Why good:* The filter scope and the reason for it are both visible — a future engineer who
needs to change the window knows both what it is and why it exists. **Transferable pattern:**
any filter at the Gold layer that restricts the data's scope needs a comment stating which
requirement drove that restriction.

**2. Consumer-specific filter moved to a Mart view, not embedded in Gold**

```sql
-- Gold table: unfiltered — all active and inactive customers
CREATE OR REPLACE TABLE gold.dim_customer AS
SELECT * FROM silver.customer;

-- Mart view for CRM team: only active customers
CREATE OR REPLACE VIEW mart.crm_active_customers AS
SELECT * FROM gold.dim_customer WHERE customer_status = 'ACTIVE';
```

```python
# Gold: unfiltered
gold_df.write.saveAsTable("gold.dim_customer")

# Mart-layer view for CRM: active only
spark.sql("CREATE OR REPLACE VIEW mart.crm_active_customers AS "
          "SELECT * FROM gold.dim_customer WHERE customer_status = 'ACTIVE'")
```

*Why good:* Gold stays reusable by all consumers; the CRM-specific filter lives only where it's
needed. **Transferable pattern:** a filter that serves one consumer but is applied in a shared
Gold table restricts every other consumer — consumer-specific filtering belongs in Mart views,
not Gold.

**3. Filter matches documented reporting window explicitly**

```sql
-- Approved reporting window: last 3 completed fiscal years.
-- Fiscal year runs April 1 – March 31. Approved in Finance Analytics Charter v2.
SELECT * FROM silver.policy
WHERE fiscal_year >= YEAR(CURRENT_DATE()) - 3;
```

```python
# Last 3 completed fiscal years — Finance Analytics Charter v2.
df = df.filter(F.col("fiscal_year") >= (F.year(F.current_date()) - 3))
```

*Why good:* The comment names the exact approved window and where that approval lives — enough
for any reviewer to confirm the filter matches the charter without guessing. **Transferable
pattern:** Gold filters encoding a documented policy need to reference that policy, not just
implement it silently.

### ❌ Violation Patterns

**1. Filter present with no explanation**

```sql
CREATE OR REPLACE TABLE gold.fact_sales AS
SELECT * FROM silver.sales WHERE region_code != 'TEST';
```

```python
df = silver_df.filter(F.col("region_code") != "TEST")
df.write.saveAsTable("gold.fact_sales")
```

*Why bad:* Is this a data quality cleanup? A business scope decision? A temporary workaround? The
filter looks like it might be intentional or might be a forgotten debug artifact. **Transferable
pattern:** an undocumented filter at Gold is indistinguishable from a bug without context —
same risk GEN-001 flags for any undocumented business decision in code.

**2. Consumer-specific filter embedded in a shared Gold table**

```sql
CREATE OR REPLACE TABLE gold.dim_customer AS
SELECT * FROM silver.customer WHERE customer_status = 'ACTIVE';
-- CRM team asked for this filter, but now no other consumer can access inactive customers
```

```python
df = silver_df.filter(F.col("customer_status") == "ACTIVE")
df.write.saveAsTable("gold.dim_customer")
```

*Why bad:* Inactive customers are now inaccessible from Gold entirely — any consumer who needs
them (churn analysis, audit, win-back campaigns) has to go to Silver directly or can't get
them at all. **Transferable pattern:** Gold filters are scope decisions for every current and
future consumer — a filter that seems harmless for the one consumer who asked for it may block
several others who never got a chance to object.

**3. Filter applies a condition that belongs at Silver**

```sql
CREATE OR REPLACE TABLE gold.fact_claims AS
SELECT * FROM silver.claims WHERE claim_status != 'DRAFT';
-- draft claims are a Silver-level data quality concern, not a Gold-level scope decision
```

```python
df = silver_df.filter(F.col("claim_status") != "DRAFT")
df.write.saveAsTable("gold.fact_claims")
```

*Why bad:* Excluding draft records is a Silver-layer data quality decision (Silver should only
contain "ready" records), not a Gold-layer business-scope decision — the same thing being done at
the wrong layer. **Transferable pattern:** the right layer for a filter depends on whether it's
correcting data quality (Silver) or scoping for business purpose (Gold) — applying it at Gold
when it belongs at Silver means the gap travels upstream unaddressed.

**Recommendation Templates:**
- Undocumented filter → "Add a comment explaining why [filter condition] exists and which
  requirement it satisfies."
- Consumer-specific at Gold → "Move [filter] to a Mart view so other consumers aren't silently
  restricted."
- Wrong-layer filter → "Consider whether this filter belongs at Silver (data quality) or should
  genuinely stay at Gold (business scope)."

**Default Severity:** Medium, uniform — filter misalignment produces incorrect or incomplete
results for some consumers but usually surfaces during cross-report comparison.

**See Also:** MART-001 (consumer-specific filters that belong in views, not Gold) · BRZ-004 (the
Bronze equivalent — where applying business filters at the wrong layer first occurs)

---

## GLD-006 — Reconciliation Against Trusted Sources

**What This Rule Checks:** Gold data reconciles against a trusted/source-of-truth figure — and
a reconciliation mechanism exists to confirm this on an ongoing basis, not just once.

**Why It Matters:** A Gold table that nobody is actively verifying against a trusted source can
drift silently for months — every incremental pipeline change is a potential reconciliation gap
that won't be caught until a business stakeholder notices the numbers are wrong.

**How to Detect — Primary:** Check whether a reconciliation query or comparison exists in the
pipeline, its notebooks, or its operational documentation. Check whether the comparison has an
enforced consequence (halt, alert) rather than just being logged and ignored.

**G2 NOTE — Guardrail applies here:** If no reconciliation mechanism exists at all (not just
"the existing one needs improvement"), the finding's Recommendation should point to Medallion-
Test-Forge for generating reconciliation tests — not to writing a new reconciliation query within
this code review skill.

**How to Detect — Optional Confirmation:** Running a manual `SELECT SUM(metric) FROM gold.table`
and comparing to a known control total from the source system is a reasonable secondary
confirmation — never the primary check for this rule.

**Compliant Pattern:** A reconciliation mechanism exists, compares against a trusted source
total, and has an enforced consequence when it fails.

**Violation Indicators:** No reconciliation query or comparison anywhere in the pipeline ·
a comparison that exists but is logged without consequence. *(Maps to Red Flag #15.)*

### ✅ Compliant Patterns

**1. Automated reconciliation with an enforced consequence**

```sql
SELECT
  ABS(g.total_premium - t.control_total) AS variance,
  g.total_premium AS gold_total,
  t.control_total AS trusted_total
FROM
  (SELECT SUM(net_premium_written) AS total_premium FROM gold.fact_premium WHERE load_date = :batch_date) g
  CROSS JOIN
  (SELECT control_total FROM ops.trusted_source_totals WHERE source_name = 'policy_system' AND load_date = :batch_date) t;
-- pipeline halts if variance exceeds defined tolerance
```

```python
gold_total = spark.sql(f"SELECT SUM(net_premium_written) FROM gold.fact_premium WHERE load_date = '{batch_date}'").collect()[0][0]
trusted_total = spark.sql(f"SELECT control_total FROM ops.trusted_source_totals WHERE load_date = '{batch_date}'").collect()[0][0]
variance = abs(gold_total - trusted_total)
if variance / trusted_total > 0.001:  # >0.1% tolerance triggers halt
    raise ReconciliationError(f"Gold vs. trusted source variance: {variance}")
```

*Why good:* The comparison exists, has a defined tolerance, and halts the pipeline when
exceeded. **Transferable pattern:** a reconciliation check needs the same three components as
any other DQ check (detection + threshold + enforced consequence) — computing a variance and
logging it without acting on it isn't a reconciliation control.

**2. Control totals captured from source before transformation**

```sql
INSERT INTO ops.source_control_totals (source_name, batch_date, record_count, sum_amount)
SELECT 'policy_system', :batch_date, COUNT(*), SUM(gross_written_premium)
FROM bronze.policy WHERE ingestion_date = :batch_date;
-- captured at Bronze, compared against Gold after transformation
```

```python
source_count = bronze_df.count()
source_sum = bronze_df.agg(F.sum("gross_written_premium")).collect()[0][0]
log_control_total("policy_system", batch_date, source_count, source_sum)
```

*Why good:* Source totals captured at Bronze provide a definitive reference point that exists
independently of whatever the Gold pipeline does. **Transferable pattern:** capturing control
totals at the earliest point in the pipeline (Bronze, as close to source as possible) gives
every downstream reconciliation a meaningful comparison, not just a comparison to another
derived number.

**3. Reconciliation result surfaced in operational dashboard**

```sql
INSERT INTO ops.reconciliation_log (pipeline_name, batch_date, gold_total, trusted_total, variance_pct, status)
VALUES ('fact_premium', :batch_date, :gold_total, :trusted_total, :variance_pct, :status);
```

```python
log_reconciliation(pipeline="fact_premium", batch_date=batch_date,
                   gold_total=gold_total, trusted_total=trusted_total,
                   variance_pct=variance_pct, status="PASS" if within_tolerance else "FAIL")
```

*Why good:* Every reconciliation result is durable and queryable — a trend of small, growing
variances is visible before it becomes a large one. **Transferable pattern:** reconciliation
results belong in a persistent log, not just in job output — the same principle GEN-005 applies
to run metadata.

### ❌ Violation Patterns

**1. No reconciliation mechanism at all**

```sql
CREATE OR REPLACE TABLE gold.fact_premium AS
SELECT policy_id, net_premium_written FROM silver.policy;
-- no reconciliation query, no control total comparison, nowhere
```

```python
df = silver_df.select("policy_id", "net_premium_written")
df.write.saveAsTable("gold.fact_premium")
# no reconciliation step anywhere in the notebook or pipeline
```

*Why bad:* The Gold table's totals are trusted by default, with no mechanism to detect if a
pipeline change caused a systematic over- or under-count. **Transferable pattern (G2):** when no
reconciliation mechanism exists at all, the correct response is to invoke Medallion-Test-Forge
to generate the missing reconciliation tests — not to write ad hoc SQL comparisons within this
code review skill.

**2. Reconciliation query exists but result is logged with no consequence**

```sql
SELECT SUM(net_premium_written) AS gold_total FROM gold.fact_premium WHERE load_date = :batch_date;
-- this query runs after every load, its result is printed to the job log, nobody reads it
```

```python
gold_total = spark.sql("SELECT SUM(net_premium_written) FROM gold.fact_premium").collect()[0][0]
print(f"Gold total: {gold_total}")  # printed, never compared, never acted on
```

*Why bad:* A reconciliation step that doesn't compare against a trusted number isn't a control —
it's a log entry that confirms the load ran, not that it ran correctly. **Transferable pattern:**
same as GEN-004's "detection without enforcement" — a number produced and ignored provides the
appearance of oversight, not its substance.

**3. Reconciliation compares Gold to Gold (no external reference)**

```sql
SELECT SUM(net_premium_written) FROM gold.fact_premium
COMPARED TO SUM(net_premium_written) FROM gold.fact_premium_yesterday;
```

```python
today_total = spark.sql("SELECT SUM(net_premium_written) FROM gold.fact_premium").collect()[0][0]
yesterday_total = spark.sql("SELECT SUM(net_premium_written) FROM gold.fact_premium_yesterday").collect()[0][0]
# comparing two derived numbers — neither is a trusted external source
```

*Why bad:* If the pipeline has been systematically undercounting for the past week, this
comparison would detect a variance only on the day the undercounting changed — all prior
undercounting would be invisible. **Transferable pattern:** reconciliation against yesterday's
Gold is a trend check, not a reconciliation — a true reconciliation needs an external reference
point, not just a comparison to a prior derived number.

**Recommendation Templates:**
- No mechanism → "No reconciliation mechanism found — invoke Medallion-Test-Forge to generate
  reconciliation tests for this pipeline."
- Detection without consequence → "Add an enforced consequence (halt/alert) when the
  reconciliation variance exceeds [tolerance]."
- Gold-to-Gold comparison → "Replace the Gold-to-Gold comparison with a reference to a trusted
  external control total (e.g., source system extract captured at Bronze)."

**Default Severity:** Critical, uniform — undetected drift in Gold totals propagates silently
into every downstream report.

**See Also:** GEN-004 (detection-without-enforcement pattern) · GEN-005 (operational logging
that makes reconciliation results durable)

---

## GLD-007 — Double-Counting Prevention at Gold Consumption

**What This Rule Checks:** Facts are not double-counted when Gold aggregates or reports on top
of fact tables — specifically, fan-out from dimension joins doesn't inflate SUM metrics.

**Why It Matters:** A SUM that's 2x the correct answer looks plausible — it doesn't fail with an
error, it just returns a number that's wrong in a way that's hard to detect without an external
reference.

**How to Detect — Primary:** Check whether any join in the Gold aggregation path could return
more than one row per fact row (a fan-out join). Check whether `COUNT(DISTINCT key)` is used
carefully — it can silently change meaning when a preceding join introduces duplicates.

**How to Detect — Optional Confirmation:** Running the aggregation at both the pre-join and
post-join stage and comparing totals is a reliable secondary check for a suspected fan-out.

**Compliant Pattern:** Join cardinality verified or join type chosen to guarantee one-to-one.
Aggregations applied after any potential row-multiplication steps. `COUNT(DISTINCT)` used
deliberately.

**Violation Indicators:** `SUM` applied after a join whose cardinality isn't confirmed · a
`COUNT(DISTINCT)` whose scope changed silently after a join was added. *(Resolves GLD-007's
original source, Red Flag — "SCD2 overlapping date ranges" is the most common cause of fan-out
on dimension joins.)*

### ✅ Compliant Patterns

**1. Cardinality of dimension join explicitly verified before aggregation**

```sql
-- Confirm dim_region is one row per region_id before using it in the SUM below.
-- SELECT region_id, COUNT(*) FROM gold.dim_region GROUP BY region_id HAVING COUNT(*) > 1 → should return 0 rows.
SELECT f.region_id, r.region_name, SUM(f.sale_amount) AS total_sales
FROM silver.fact_sales f
JOIN gold.dim_region r ON f.region_id = r.region_id
GROUP BY f.region_id, r.region_name;
```

```python
# Verify: dim_region has exactly one row per region_id
dup_check = dim_region_df.groupBy("region_id").count().filter("count > 1").count()
assert dup_check == 0, "dim_region has duplicate region_id rows — SUM would double-count"
result = fact_df.join(dim_region_df, "region_id").groupBy("region_id", "region_name").agg(F.sum("sale_amount"))
```

*Why good:* The cardinality assertion runs before the aggregation — a fan-out is caught at the
time it would have silently inflated the total. **Transferable pattern:** any time a SUM is
computed after a dimension join, verifying the join is 1:1 before the aggregation prevents the
fan-out pattern from silently producing 2x totals.

**2. Aggregation scoped to avoid counting the same fact twice**

```sql
SELECT customer_id, COUNT(DISTINCT sale_id) AS unique_sales, SUM(sale_amount) AS total_amount
FROM (
  SELECT f.sale_id, f.customer_id, f.sale_amount
  FROM silver.fact_sales f
  JOIN gold.dim_product p ON f.product_key = p.product_key
) GROUP BY customer_id;
-- COUNT(DISTINCT sale_id) guards against the product join multiplying rows
```

```python
result = (fact_df.join(product_dim_df, "product_key")
    .groupBy("customer_id")
    .agg(F.countDistinct("sale_id").alias("unique_sales"),
         F.sum("sale_amount").alias("total_amount")))
```

*Why good:* `COUNT(DISTINCT sale_id)` is used deliberately because the product join could return
multiple rows per sale (for multi-category products) — the comment calls this out explicitly.
**Transferable pattern:** `COUNT(DISTINCT)` after a join that could multiply rows is a deliberate
guard, not just a style choice — it needs a comment explaining why it was chosen.

**3. Intermediate fan-out explicitly deduped before aggregation**

```sql
SELECT customer_id, SUM(sale_amount) AS total_amount
FROM (
  SELECT DISTINCT f.sale_id, f.customer_id, f.sale_amount
  FROM silver.fact_sales f
  LEFT JOIN gold.dim_product p ON f.product_key = p.product_key
) GROUP BY customer_id;
```

```python
deduped = (fact_df
    .join(product_dim_df, "product_key", "left")
    .dropDuplicates(["sale_id", "customer_id", "sale_amount"]))
result = deduped.groupBy("customer_id").agg(F.sum("sale_amount").alias("total_amount"))
```

*Why good:* The intermediate result is explicitly deduplicated before the aggregation runs —
an explicit choice that the join may produce duplicates and this is how they're handled.
**Transferable pattern:** where a join is known to potentially multiply rows, deduplicating
before aggregating is the structural fix; `COUNT(DISTINCT)` (Pattern 2) is the aggregate-level
guard.

### ❌ Violation Patterns

**1. SUM after a join whose cardinality isn't verified**

```sql
SELECT f.region_id, SUM(f.sale_amount) AS total_sales
FROM silver.fact_sales f
JOIN gold.dim_region r ON f.region_id = r.region_id
GROUP BY f.region_id;
-- if dim_region has >1 row per region_id (e.g., SCD2 without a date band), total_sales doubles
```

```python
result = (fact_df.join(dim_region_df, "region_id")
    .groupBy("region_id")
    .agg(F.sum("sale_amount").alias("total_sales")))
# no cardinality check — if dim_region has duplicates, the SUM inflates silently
```

*Why bad:* A `SUM` after a join that turns out to be many-to-one doubles the totals silently —
the output is a valid number, just the wrong one. **Transferable pattern:** this is the Gold-
layer version of GEN-002's "retry doubles row count" — the mechanism is a join multiplier
instead of a rerun, but the silent inflation failure mode is the same.

**2. COUNT(DISTINCT) scope changes silently when a join is added**

```sql
-- original query (correct): SELECT customer_id, COUNT(DISTINCT sale_id) AS unique_sales FROM silver.fact_sales GROUP BY customer_id;
-- join added later, COUNT(DISTINCT) not updated:
SELECT f.customer_id, COUNT(DISTINCT p.product_key) AS unique_sales  -- scope changed accidentally
FROM silver.fact_sales f JOIN gold.dim_product p ON f.product_key = p.product_key
GROUP BY f.customer_id;
```

```python
# originally counted distinct sale_ids; a refactor accidentally changed to product_key
result = (fact_df.join(product_df, "product_key")
    .groupBy("customer_id")
    .agg(F.countDistinct("product_key").alias("unique_sales")))  # counts distinct products, not sales
```

*Why bad:* The metric was "unique sales" and is now "unique products purchased" — the column
name didn't change but the measure did. **Transferable pattern:** any time a `COUNT(DISTINCT)`
expression is modified, the key being counted should be re-confirmed against the metric's intent.

**3. Aggregation at the wrong grain introduces implicit double-counting**

```sql
SELECT customer_id, SUM(monthly_total) AS annual_total
FROM gold.customer_monthly_summary
GROUP BY customer_id;
-- if a customer appears in both a Jan and a Feb row, this is correct;
-- but if the same month is stored multiple times (DQ issue), annual_total inflates
```

```python
result = monthly_summary_df.groupBy("customer_id").agg(F.sum("monthly_total").alias("annual_total"))
# no check that each customer/month combination is unique in the source
```

*Why bad:* SUM over a summary table assumes exactly one row per grain cell — if that assumption
is violated, the aggregation inflates silently. **Transferable pattern:** summing a pre-
aggregated table requires trusting that its grain is enforced — an unverified assumption in the
same family as the join-cardinality assumption.

**Recommendation Templates:**
- SUM after unverified join → "Add a cardinality check confirming [dimension table] has exactly
  one row per [join key] before this aggregation."
- COUNT(DISTINCT) scope change → "Verify that `COUNT(DISTINCT [key])` still counts the right
  thing after the join was added."
- Pre-aggregated table grain → "Confirm the grain of [source table] is enforced before summing
  across it."

**Default Severity:** Critical, uniform — silent double-counting in a Gold metric is
indistinguishable from correct data until a reconciliation reveals the discrepancy.

**See Also:** FCT-007 (fan-out prevention during fact table build) · GLD-002 (grain correctness
as a prerequisite for correct aggregation)

---

## GLD-008 — Sensitive Data Exposure Awareness

**What This Rule Checks:** Gold-layer tables don't expose PII or sensitive columns in plain,
unmasked form without a deliberate, documented decision to defer masking to downstream.

*This rule is not sourced from the checklist — it's a confirmed gap found during skill design.
The checklist's own PII checks are scoped only to Mart views (MART-004), but a Gold table with
plain PII columns is accessible to anyone who can query Gold, before any Mart-layer masking gets
a chance to apply.*

**Why It Matters:** MART-004 is the primary enforcement point for view-level PII masking — but
it can only mask what's exposed to the view. If the Gold table itself exposes PII to direct
queryors (analysts, BI tools with Gold-level access, jobs that bypass Mart entirely), MART-004's
protection never triggers.

**Sensitive column types to check:** customer name, email address, phone number, physical
address, government IDs (SSN, passport, tax ID), bank account / payment details, health data,
salary / compensation data.

**How to Detect — Primary:** Check whether any of the sensitive column types above appear in the
Gold table's column list in plain (unmasked) form. Check whether a column-level security policy
or masking rule is applied at the table level (via Unity Catalog column masking), or whether
only Mart views provide the masking.

**How to Detect — Optional Confirmation:** `DESCRIBE EXTENDED table.column` in Unity Catalog
shows whether a column masking policy is attached — useful secondary confirmation.

**Compliant Pattern:** Sensitive columns masked at the Gold layer via Unity Catalog column
masking, or the plain-column exposure is documented as a deliberate decision (e.g., "masked at
Mart layer; Gold is restricted to DE team only via row-level security").

**Violation Indicators:** Plaintext `email`, `ssn`, `phone`, `address`, `bank_account`, or
similar columns in a Gold table with no masking policy and no documentation of why. *(Maps to
Red Flag #13.)*

### ✅ Compliant Patterns

**1. Column-level masking policy applied at Gold table definition**

```sql
-- Unity Catalog column masking: email is masked for all roles except 'de_team'
ALTER TABLE gold.dim_customer ALTER COLUMN email
SET MASK email_masking_policy USING COLUMNS (email);
```

```python
spark.sql("ALTER TABLE gold.dim_customer ALTER COLUMN email "
          "SET MASK email_masking_policy USING COLUMNS (email)")
```

*Why good:* The masking is enforced at the table level — any query against `gold.dim_customer`
gets the masked value, regardless of whether the consumer is a Mart view, a direct analyst
query, or a downstream job. **Transferable pattern:** table-level column masking protects PII
earlier and more comprehensively than view-level masking — it fires on every access path, not
just through one view.

**2. Plain PII columns at Gold, with documented access restriction compensating**

```sql
-- gold.dim_customer_pii contains plain PII columns.
-- Access restricted to 'de_team' role via Unity Catalog GRANT.
-- All consumer-facing access flows through mart views that apply masking.
-- Decision documented: Gold PII table exists for DE-internal pipeline use only.
GRANT SELECT ON gold.dim_customer_pii TO de_team;
```

```python
spark.sql("GRANT SELECT ON gold.dim_customer_pii TO de_team")
# comment in design doc: plain PII at Gold is intentional; consumer access via mart views only
```

*Why good:* The table has plain PII, but the decision to defer masking to Mart is deliberate,
documented, and compensated by an access restriction. **Transferable pattern:** plain PII at
Gold isn't automatically a violation if access controls are in place and the decision is
documented — but an undocumented plain-PII column with broad access is.

**3. Tokenization / pseudonymization applied at Gold for intermediate processing**

```sql
CREATE OR REPLACE TABLE gold.dim_customer AS
SELECT customer_key,
  sha2(email, 256) AS email_token,  -- pseudonymized for matching, not direct use
  sha2(phone, 256) AS phone_token
FROM silver.customer;
```

```python
df = df.withColumn("email_token", F.sha2(F.col("email"), 256)) \
       .withColumn("phone_token", F.sha2(F.col("phone"), 256)) \
       .drop("email", "phone")
```

*Why good:* The raw PII value is replaced at Gold by a token that supports matching without
exposing the original value. **Transferable pattern:** pseudonymization at Gold protects PII
from direct exposure while still supporting join-key or dedup use cases that would otherwise
require the plain value.

### ❌ Violation Patterns

**1. Plain PII in Gold table, no masking, no access restriction, no documentation**

```sql
CREATE OR REPLACE TABLE gold.dim_customer AS
SELECT customer_key, customer_id, name, email, phone, address
FROM silver.customer;
-- no masking policy, no GRANT restriction, no comment
```

```python
df = silver_df.select("customer_key", "customer_id", "name", "email", "phone", "address")
df.write.saveAsTable("gold.dim_customer")
```

*Why bad:* Every analyst, every BI tool, every downstream job with Gold-level access can query
`email` and `phone` in plain text. **Transferable pattern:** plain PII at Gold with no
compensating control is the highest-risk exposure point, because Gold has broader access than
Mart views typically do.

**2. Masking deferred to Mart only — Gold table directly queryable**

```sql
-- MART-004 applies masking in the Mart view. But gold.dim_customer is also queryable directly.
CREATE OR REPLACE VIEW mart.customer_profile AS
SELECT customer_key, sha2(email, 256) AS email_token FROM gold.dim_customer;
-- gold.dim_customer still has plaintext email; masking exists only in the view
```

```python
spark.sql("CREATE OR REPLACE VIEW mart.customer_profile AS "
          "SELECT customer_key, sha2(email, 256) AS email_token FROM gold.dim_customer")
# gold.dim_customer's email column is still unmasked — the view doesn't protect it
```

*Why bad:* Anyone who queries `gold.dim_customer` directly — bypassing the Mart view — gets the
plain email. **Transferable pattern:** a Mart-layer masking view only protects access that flows
through that view — it doesn't protect the underlying Gold column from direct queries.

**3. PII column name obscured to avoid detection, plain value still present**

```sql
CREATE OR REPLACE TABLE gold.dim_customer AS
SELECT customer_key, email AS contact_identifier  -- renamed to avoid obvious PII detection
FROM silver.customer;
```

```python
df = silver_df.withColumnRenamed("email", "contact_identifier")
df.write.saveAsTable("gold.dim_customer")
```

*Why bad:* Renaming `email` to `contact_identifier` doesn't change what the value is — it just
makes it harder for automated PII scanning to detect. **Transferable pattern:** PII exposure
isn't about column names — it's about the data those columns contain; obscuring the name doesn't
reduce the risk.

**Recommendation Templates:**
- Plain PII, no controls → "Apply a Unity Catalog column masking policy to [column], or
  restrict Gold-level access to [role] and document the decision."
- Mart-only masking → "The Mart view masking doesn't protect direct queries on the Gold table —
  apply masking at the Gold table level via Unity Catalog."
- Rename-only obscuring → "Renaming [column] doesn't mask the PII value — apply a masking
  policy or access restriction."

**Default Severity:** Critical, uniform — matches Red Flag #13's anchor; PII exposure at Gold
is broader and harder to detect than at the Mart level.

**See Also:** MART-004 (the Mart-layer equivalent, which is the primary enforcement point for
view-level access) · OPS-001 (secrets/access management at the operational level)

---

## Quick Reviewer Self-Check

Before a deeper read, these should have quick answers:

- Can business users consume this data without applying additional logic?
- Do metric names match approved business definitions?
- Is the grain documented?
- Are dimension joins using surrogate keys?
- Is point-in-time handling correct for historical reporting?
- Does this Gold table expose PII or sensitive columns without masking?

---

## Rule Recap

- **GLD-001** — Business Definition Conformance & Documentation
- **GLD-002** — Grain Definition & Aggregation Correctness
- **GLD-003** — Dimension Join Accuracy at Gold Consumption
- **GLD-004** — SCD Handling at Gold Consumption
- **GLD-005** — Reporting Filter Alignment
- **GLD-006** — Reconciliation Against Trusted Sources
- **GLD-007** — Double-Counting Prevention at Gold Consumption
- **GLD-008** — Sensitive Data Exposure Awareness

