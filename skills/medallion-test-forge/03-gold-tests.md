# Gold Layer — Unit Test Cases

## Entry Gate Checklist
Before Gold build begins, confirm all of the following:

- [ ] Silver Exit Gate completed for all source tables
- [ ] Dimensional model design complete — grain defined per fact table
- [ ] All dim/fact relationships documented
- [ ] Business logic / metric formulas inferred from transformation code and Unity Catalog
- [ ] SCD strategy confirmed per dimension (Type 1 / 2 / 4)
- [ ] View filter logic documented
- [ ] All FK relationships mapped

---

## GLD-001 — Dimension Table Validation

### What is being tested
Dimension tables are correctly structured: surrogate key, natural key, correct prefix,
SCD columns (if Type 2), correct row count relative to Silver source.

### Why it matters
Dimension tables are the backbone of the star schema. A missing surrogate key or
incorrect row count means every fact table join will produce wrong results.

### How to execute
1. DESCRIBE dimension table — verify structure
2. Check surrogate key uniqueness
3. Check natural key presence
4. Verify row count vs Silver source
5. For Type 2 SCDs: verify effective_date, expiry_date, is_current columns

### Validation SQL
```sql
-- Verify dim_ prefix and table exists
SELECT table_name FROM information_schema.tables
WHERE table_catalog = '<catalog>' AND table_schema = 'gold_schema'
  AND table_name LIKE 'dim_%';
-- Pass: expected dimension tables listed

-- Surrogate key uniqueness
SELECT surrogate_key_column, COUNT(*) AS occurrences
FROM gold_schema.dim_table_name
GROUP BY surrogate_key_column
HAVING COUNT(*) > 1;
-- Pass: 0 rows

-- Natural key present and non-null
SELECT COUNT(*) AS null_natural_key
FROM gold_schema.dim_table_name
WHERE natural_key_column IS NULL;
-- Pass: 0

-- Row count vs Silver
SELECT
  (SELECT COUNT(*) FROM silver_schema.source_table) AS silver_count,
  (SELECT COUNT(*) FROM gold_schema.dim_table_name) AS gold_count;
-- Pass: gold_count >= silver_count (SCD Type 2 may add rows; Type 1 should match)

-- SCD Type 2: is_current flag
SELECT COUNT(*) AS invalid_scd
FROM gold_schema.dim_table_name
WHERE is_current NOT IN (TRUE, FALSE);
-- Pass: 0
```

### Pass Criteria
Zero duplicate surrogate keys. Zero null natural keys. Row count consistent with Silver
(explained for SCDs). SCD columns correctly populated.

---

### ✅ Good Example 1 — Surrogate Key Unique
**Scenario:** `dim_customer` has 25,000 rows. Surrogate key `customer_pk` is unique on all rows.
**SQL used:**
```sql
SELECT customer_pk, COUNT(*) AS cnt FROM prod_gold.dim_customer
GROUP BY customer_pk HAVING COUNT(*) > 1;
-- Result: 0 rows
```
**Result:** 0 rows ✅

### ✅ Good Example 2 — SCD Type 2 Correct Structure
**Scenario:** `dim_product` uses SCD Type 2. Product price changed — 2 rows for same product.
**SQL used:**
```sql
SELECT product_natural_key, COUNT(*) AS versions,
  SUM(CASE WHEN is_current = TRUE THEN 1 ELSE 0 END) AS current_versions
FROM prod_gold.dim_product
GROUP BY product_natural_key
HAVING COUNT(*) > 1;
-- Result: product_natural_key='PROD-001', versions=2, current_versions=1
```
**Result:** Exactly 1 current version per product ✅

### ❌ Bad Example 1 — Duplicate Surrogate Keys
**Scenario:** Surrogate key generated using ROW_NUMBER() partitioned incorrectly — duplicates.
**SQL that caught it:**
```sql
SELECT customer_pk, COUNT(*) FROM prod_gold.dim_customer
GROUP BY customer_pk HAVING COUNT(*) > 1;
-- Result: 500 duplicate surrogate keys
```
**Suggested corrective action:** Review surrogate key generation logic. Use
`MONOTONICALLY_INCREASING_ID()` or a hash of natural key. Rebuild dim_customer.

### ❌ Bad Example 2 — Gold Row Count Less Than Silver
**Scenario:** `dim_location` has 10% fewer rows than Silver source. Silent filter applied.
**SQL that caught it:**
```sql
SELECT
  (SELECT COUNT(*) FROM prod_silver.location) AS silver_count,
  (SELECT COUNT(*) FROM prod_gold.dim_location) AS gold_count;
-- Result: silver=10000, gold=9000 (variance=-1000, unexplained)
```
**Suggested corrective action:** Review Gold ETL for unintended WHERE filters. Check JOIN
conditions — INNER JOINs may be dropping rows. Change to LEFT JOIN and investigate NULLs.

---

## GLD-002 — Fact Table Validation

### What is being tested
Fact tables have a single grain, all FK references are valid, measures are numeric,
and aggregated values match Silver source exactly.

### Why it matters
Fan-out from incorrect JOINs is the most common Gold defect — it silently inflates every
metric. A fact table with the wrong grain produces every KPI incorrectly.

### Validation SQL
```sql
-- Single grain check (no duplicate rows at defined grain)
SELECT grain_column_1, grain_column_2, COUNT(*) AS row_count
FROM gold_schema.fact_table_name
GROUP BY grain_column_1, grain_column_2
HAVING COUNT(*) > 1;
-- Pass: 0 rows (each grain combination appears exactly once)

-- FK referential integrity check
SELECT f.dimension_fk_column
FROM gold_schema.fact_table_name f
LEFT JOIN gold_schema.dim_table_name d
  ON f.dimension_fk_column = d.surrogate_key_column
WHERE d.surrogate_key_column IS NULL;
-- Pass: 0 rows (all FKs resolve)

-- Aggregated measure match vs Silver source
SELECT
  (SELECT SUM(amount_column) FROM silver_schema.source_table) AS silver_total,
  (SELECT SUM(amount_column) FROM gold_schema.fact_table_name) AS gold_total,
  (SELECT SUM(amount_column) FROM silver_schema.source_table) -
  (SELECT SUM(amount_column) FROM gold_schema.fact_table_name) AS variance;
-- Pass: variance = 0 (exact match)
```

### Pass Criteria
Zero duplicate grain combinations. Zero orphaned FKs. Aggregated measures match Silver
exactly — zero tolerance.

---

### ✅ Good Example 1 — Single Grain Confirmed
**Scenario:** `fact_sales_order` grain is order_id + line_number. No duplicates.
**SQL used:**
```sql
SELECT order_id, line_number, COUNT(*) AS cnt
FROM prod_gold.fact_sales_order
GROUP BY order_id, line_number HAVING COUNT(*) > 1;
-- Result: 0 rows
```
**Result:** 0 rows ✅

### ✅ Good Example 2 — Aggregated Revenue Matches Silver
**Scenario:** Total revenue in Gold fact matches Silver source exactly.
**SQL used:**
```sql
SELECT
  (SELECT SUM(revenue_amount) FROM prod_silver.sales_order) AS silver_total,
  (SELECT SUM(revenue_amount) FROM prod_gold.fact_sales_order) AS gold_total;
-- Result: silver_total = gold_total = 4523891.50
```
**Result:** Exact match ✅

### ❌ Bad Example 1 — Fan-Out from JOIN Inflating Measures
**Scenario:** JOIN to dim_date used date only but fact has multiple transactions per date —
caused fan-out, inflating revenue by 3x.
**SQL that caught it:**
```sql
SELECT
  (SELECT SUM(revenue_amount) FROM prod_silver.sales_order) AS silver_total,
  (SELECT SUM(revenue_amount) FROM prod_gold.fact_sales_order) AS gold_total;
-- Result: silver_total=4523891.50, gold_total=13571674.50 (3x inflation)
```
**Suggested corrective action:** Review all JOIN conditions in fact table ETL. Ensure
JOIN keys are unique in dimension tables before joining. Use DISTINCT or aggregate before join.

### ❌ Bad Example 2 — Orphaned FK After Dimension Rebuild
**Scenario:** `dim_product` was rebuilt with new surrogate keys. Old fact table FKs now orphaned.
**SQL that caught it:**
```sql
SELECT COUNT(*) AS orphaned_fks
FROM prod_gold.fact_sales_order f
LEFT JOIN prod_gold.dim_product p ON f.product_pk = p.product_pk
WHERE p.product_pk IS NULL;
-- Result: 15000 orphaned rows
```
**Suggested corrective action:** Always rebuild dependent fact tables when dimension
surrogate keys change. Or use natural keys as FK references. Reload fact_sales_order.

---

## GLD-003 — View Validation

### What is being tested
Views produce correct row counts, apply correct filter logic, contain no nested types,
and follow naming conventions (no `vw_` prefix, no 'view' in name).

### Validation SQL
```sql
-- View exists and returns data
SELECT COUNT(*) AS row_count FROM gold_schema.view_name;
-- Pass: row_count > 0

-- Filter logic correct (e.g., only open orders in open_orders view)
SELECT DISTINCT order_status_flag FROM gold_schema.open_orders_view;
-- Pass: only 'O' values

-- No fan-out from JOINs
SELECT
  (SELECT COUNT(*) FROM gold_schema.fact_table_name) AS fact_count,
  (SELECT COUNT(*) FROM gold_schema.view_name) AS view_count;
-- Pass: view_count = fact_count (or documented and justified difference)

-- Naming: no vw_ prefix, no 'view' in name
SELECT table_name FROM information_schema.views
WHERE table_catalog = '<catalog>' AND table_schema = 'gold_schema'
  AND (table_name LIKE 'vw_%' OR table_name LIKE '%view%');
-- Pass: 0 rows
```

---

### ✅ Good Example 1 — Filter Logic Correct
**Scenario:** `open_orders` view filters order_status_flag = 'O'. Only open orders returned.
**SQL used:**
```sql
SELECT DISTINCT order_status_flag FROM prod_gold.open_orders;
-- Result: 'O' only
```
**Result:** Only 'O' values ✅

### ✅ Good Example 2 — View Naming Correct
**Scenario:** View named `service_open_status` — no `vw_` prefix, no 'view' in name.
**SQL used:**
```sql
SELECT table_name FROM information_schema.views
WHERE table_schema = 'gold'
  AND (table_name LIKE 'vw_%' OR table_name LIKE '%view%');
-- Result: 0 rows
```
**Result:** 0 rows ✅

### ❌ Bad Example 1 — View Named with vw_ Prefix
**Scenario:** View created as `vw_open_orders` — violates naming standard.
**SQL that caught it:**
```sql
SELECT table_name FROM information_schema.views
WHERE table_schema = 'gold' AND table_name LIKE 'vw_%';
-- Result: vw_open_orders
```
**Suggested corrective action:** Rename view to `open_orders`. Update all downstream
references. Update Genie Space table configurations.

### ❌ Bad Example 2 — View Fan-Out from Missing JOIN Condition
**Scenario:** View joins fact to dim_date but is missing the year condition — fans out 12x.
**SQL that caught it:**
```sql
SELECT
  (SELECT COUNT(*) FROM prod_gold.fact_sales_order) AS fact_count,
  (SELECT COUNT(*) FROM prod_gold.monthly_sales_summary) AS view_count;
-- Result: fact_count=50000, view_count=600000 (12x fan-out)
```
**Suggested corrective action:** Review view JOIN conditions. Add year filter to dim_date
join. Verify view row count matches expected grain.

---

## GLD-004 — Business Logic / Computed Column Validation

### What is being tested
Computed columns in Gold match their inferred formula exactly. Zero tolerance — any
mismatch is a failure.

### How Formulas Are Inferred
Formulas are inferred by the skill using three sources in priority order:
1. **Transformation code** — notebook or SQL file used to build the Gold table (highest priority)
2. **Unity Catalog column comments** — column descriptions in information_schema
3. **Column name pattern matching** — fallback when code and comments provide no formula

Cross-layer validations are generated automatically when the transformation code
references source tables in Bronze or Silver layers.

### How Inference Works
The skill identifies computed columns using these naming patterns:

| Pattern | Inferred Formula Type |
|---|---|
| `total_*`, `*_total` | SUM of component columns with similar names |
| `*_cost`, `*_amount`, `*_revenue` | Financial aggregation or arithmetic |
| `*_margin`, `*_gm` | Revenue minus cost type calculation |
| `days_*`, `*_aging`, `*_duration` | DATEDIFF between two date columns |
| `*_rate`, `*_pct`, `*_percent` | Division producing percentage |
| `*_flag`, `is_*` | CASE or boolean expression |
| `*_count` | COUNT of related records |

### Validation SQL Template
```sql
-- Formula inferred from transformation code — total_cost = sum of component cost columns
SELECT
  order_id,
  total_cost AS stored_value,
  (component_cost_1 + component_cost_2 + component_cost_3) AS recalculated_value,
  total_cost - (component_cost_1 + component_cost_2 + component_cost_3) AS variance
FROM gold_schema.table_name
WHERE total_cost != (component_cost_1 + component_cost_2 + component_cost_3);
-- Pass: 0 rows (exact match, zero tolerance)

-- Formula inferred from transformation code — days_aging = DATEDIFF(current_date, start_date)
SELECT order_id, days_aging,
  DATEDIFF(CURRENT_DATE(), start_date) AS recalculated,
  days_aging - DATEDIFF(CURRENT_DATE(), start_date) AS variance
FROM gold_schema.table_name
WHERE days_aging != DATEDIFF(CURRENT_DATE(), start_date);
-- Pass: 0 rows

-- Formula inferred from transformation code — margin_pct = (revenue - cost) / revenue * 100
SELECT order_id, margin_pct,
  ROUND((revenue - cost) / NULLIF(revenue, 0) * 100, 2) AS recalculated
FROM gold_schema.table_name
WHERE margin_pct != ROUND((revenue - cost) / NULLIF(revenue, 0) * 100, 2);
-- Pass: 0 rows
```

### Pass Criteria
Zero rows returned for any formula mismatch query. Exact match required — zero tolerance.

---

### ✅ Good Example 1 — Total Cost Formula Exact Match
**Scenario:** `total_cost` = labor_cost + parts_cost + expense_cost. All rows match.
**SQL used:**
```sql
SELECT COUNT(*) AS mismatches
FROM prod_gold.fact_work_order
WHERE total_cost != (labor_cost + parts_cost + expense_cost);
-- Result: 0
```
**Result:** 0 mismatches ✅

### ✅ Good Example 2 — Days Aging Calculation Correct
**Scenario:** `scheduled_aging` = DATEDIFF(CURRENT_DATE, eta_date). All rows match.
**SQL used:**
```sql
SELECT COUNT(*) AS mismatches
FROM prod_gold.open_orders
WHERE scheduled_aging != DATEDIFF(CURRENT_DATE(), eta_date);
-- Result: 0
```
**Result:** 0 mismatches ✅

### ❌ Bad Example 1 — Cost Total Missing One Component
**Scenario:** `total_cost` formula missing `expense_cost` component — understated by that amount.
**SQL that caught it:**
```sql
SELECT order_id, total_cost,
  (labor_cost + parts_cost + expense_cost) AS correct_total
FROM prod_gold.fact_work_order
WHERE total_cost != (labor_cost + parts_cost + expense_cost);
-- Result: 50000 rows (all rows have mismatch)
```
**Suggested corrective action:** Add `expense_cost` to total_cost formula in Gold ETL.
Rebuild fact table. Notify dashboard owners of corrected figures.

### ❌ Bad Example 2 — Aging Calculation Uses Wrong Date Column
**Scenario:** `days_since_resolve` uses `open_date` instead of `resolve_date` — wrong result.
**SQL that caught it:**
```sql
SELECT order_id, days_since_resolve,
  DATEDIFF(CURRENT_DATE(), resolve_date) AS correct_value
FROM prod_gold.resolved_orders
WHERE days_since_resolve != DATEDIFF(CURRENT_DATE(), resolve_date);
-- Result: All rows mismatch
```
**Suggested corrective action:** Fix formula to use `resolve_date`. Rebuild view/table.

---

## GLD-005 — Data Completeness

### What is being tested
All expected columns are present. No columns dropped during Silver → Gold promotion.
Hierarchy columns all populated. No unexpected orphaned dimension records.

### Validation SQL
```sql
-- All expected columns present
SELECT COUNT(*) AS column_count
FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND table_schema = 'gold_schema'
  AND table_name = 'table_name';
-- Pass: count = expected column count from design document

-- Hierarchy completeness (all levels populated)
SELECT
  COUNT(*) AS total_rows,
  COUNT(country_id) AS has_country,
  COUNT(region_id) AS has_region,
  COUNT(district_id) AS has_district,
  COUNT(site_id) AS has_site
FROM gold_schema.dim_geography;
-- Pass: all counts equal total_rows
```

---

## Exit Gate Checklist
Before consumption layer (BI / Genie) work begins:

- [ ] All dim_ and fact_ tables created with correct prefixes
- [ ] Surrogate keys unique on all dimensions
- [ ] All FK references valid — zero orphaned rows (within Gold and cross-layer to Silver)
- [ ] Fact table grain confirmed — no fan-out
- [ ] All aggregated measures match Silver source (exact match)
- [ ] Zero formula mismatches — all computed columns validated
- [ ] Cross-layer aggregation validations passing
- [ ] View filter logic verified
- [ ] View naming correct — no vw_ prefix
- [ ] No nested types in Gold
- [ ] No FLOAT/DOUBLE on financial columns
- [ ] Object naming verified — dim_/fact_ prefix, snake_case, no abbreviations
- [ ] Data completeness confirmed — all hierarchy levels populated
- [ ] Exit gate completed: _________________ Date: _____________
