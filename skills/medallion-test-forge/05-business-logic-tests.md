# Business Logic & Metrics — Unit Test Cases

## Entry Gate Checklist
- [ ] Metric formulas inferred from Gold schema, Unity Catalog metadata, and transformation code
- [ ] Division-by-zero handling detected in formula code
- [ ] NULL input behavior detected per formula
- [ ] CASE statement branches identified from code

---

## How Formula Inference Works

The skill infers formulas using three sources in priority order:

**Source 1 — Transformation code (highest priority)**
Read the notebook or SQL file used to build the Gold table. Extract the actual
formula from the SELECT statement for each computed column. Use this verbatim
to build the validation SQL.

```sql
-- Example: skill reads this in the notebook
total_cost = COALESCE(labor_cost,0) + COALESCE(parts_cost,0) + COALESCE(expense_cost,0)

-- Skill generates this validation SQL automatically
SELECT order_id, total_cost,
  (COALESCE(labor_cost,0) + COALESCE(parts_cost,0) + COALESCE(expense_cost,0)) AS recalculated
FROM gold_schema.fact_table
WHERE total_cost != (COALESCE(labor_cost,0) + COALESCE(parts_cost,0) + COALESCE(expense_cost,0));
```

**Source 2 — Unity Catalog column comments**
```sql
-- Read column descriptions from Unity Catalog
SELECT column_name, comment
FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND table_schema = 'gold_schema'
  AND table_name = 'table_name'
  AND comment IS NOT NULL;
-- Use comment text to extract formula definition
```

**Source 3 — Column name pattern matching (fallback)**
Used only when transformation code and Unity Catalog comments provide no formula.

| Column Name Pattern | Inferred Formula Type | Example |
|---|---|---|
| `total_*`, `*_total` | SUM of components | `total_cost = a + b + c` |
| `*_margin`, `*_gm` | Revenue - Cost | `gross_margin = revenue - total_cost` |
| `days_*`, `*_aging` | DATEDIFF | `days_open = DATEDIFF(today, open_date)` |
| `*_since_*` | DATEDIFF | `days_since_resolve = DATEDIFF(today, resolve_date)` |
| `*_rate`, `*_pct`, `*_percent` | Division × 100 | `win_rate = won / total * 100` |
| `*_avg`, `avg_*` | Average | `avg_order_value = total / count` |
| `*_count` | COUNT of related | `line_item_count = COUNT(line_id)` |
| `is_*`, `*_flag` | CASE / Boolean | `is_overdue = CASE WHEN days_open > sla THEN TRUE` |

**Cross-Layer Aggregation Inference**
When a Gold column aggregates data from a lower layer (Bronze or Silver), identify
the source table and filter conditions from the transformation code, then generate
a cross-layer validation SQL:

```sql
-- Example: labor_hours_total in Gold aggregates from Silver demand table
-- Skill reads notebook: SUM(qty) WHERE line_type = 'Labor' AND is_fulfilled = TRUE
-- Generates cross-layer validation:
SELECT
  g.order_id,
  g.labor_hours_total AS stored_value,
  SUM(CASE WHEN s.line_type = 'Labor' AND s.is_fulfilled = TRUE
      THEN s.qty ELSE 0 END) AS recalculated_from_silver
FROM gold_schema.fact_demand_summary g
LEFT JOIN silver_schema.demand s ON g.order_id = s.order_id
GROUP BY g.order_id, g.labor_hours_total
HAVING g.labor_hours_total !=
  SUM(CASE WHEN s.line_type = 'Labor' AND s.is_fulfilled = TRUE
      THEN s.qty ELSE 0 END);
-- Pass: 0 rows
```

Cross-layer validation applies to any Gold column sourced from Bronze or Silver —
not just within-table computations.

---

## BL-001 — Additive Total Column Validation

### What is being tested
A column representing the sum of component columns exactly equals the sum of those
components recalculated from source. Zero tolerance.

### Validation SQL
```sql
SELECT
  grain_key_column,
  total_column AS stored_total,
  (component_a + component_b + component_c) AS recalculated_total
FROM gold_schema.table_name
WHERE total_column != (component_a + component_b + component_c);
-- Pass: 0 rows (exact match, zero tolerance)
```

### Pass Criteria
Zero rows returned. Any row where stored_total ≠ recalculated_total is a failure.

---

### ✅ Good Example 1 — 5-Component Cost Total Matches
**Scenario:** `total_estimated_cost` = labor_cost + parts_cost + expense_cost + sub_cost + other_cost.
All 50,000 rows match exactly.
**SQL used:**
```sql
SELECT COUNT(*) AS mismatches
FROM prod_gold.fact_work_order
WHERE total_estimated_cost !=
  (labor_cost + parts_cost + expense_cost + sub_cost + other_cost);
-- Result: 0
```
**Result:** 0 mismatches ✅

### ✅ Good Example 2 — COALESCE in Total Handles NULLs Correctly
**Scenario:** Some component columns are NULL (no charge for that category).
`total_cost` uses COALESCE to treat NULLs as 0.
**SQL used:**
```sql
SELECT COUNT(*) AS mismatches
FROM prod_gold.fact_work_order
WHERE total_cost !=
  (COALESCE(labor_cost,0) + COALESCE(parts_cost,0) + COALESCE(expense_cost,0));
-- Result: 0
```
**Result:** 0 mismatches ✅

### ❌ Bad Example 1 — Missing Component in Total
**Scenario:** `total_revenue` formula excludes `service_fee_revenue`. Understated by ~8%.
**SQL that caught it:**
```sql
SELECT order_id, total_revenue,
  (product_revenue + service_fee_revenue) AS correct_total
FROM prod_gold.fact_sales_order
WHERE total_revenue != (product_revenue + service_fee_revenue);
-- Result: 50000 rows (all rows affected)
```
**Suggested corrective action:** Add `service_fee_revenue` to total_revenue formula.
Rebuild fact table. Alert stakeholders — all revenue KPIs understated.

### ❌ Bad Example 2 — NULL Not Handled in Total (Produces NULL Result)
**Scenario:** `total_cost = a + b + c` — when `c` is NULL, entire total_cost becomes NULL.
**SQL that caught it:**
```sql
SELECT COUNT(*) AS null_totals
FROM prod_gold.fact_work_order
WHERE total_cost IS NULL;
-- Result: 3200 (rows where any component is NULL produce NULL total)
```
**Suggested corrective action:** Wrap each component in COALESCE:
`COALESCE(a,0) + COALESCE(b,0) + COALESCE(c,0)`.

---

## BL-002 — Margin / Difference Column Validation

### What is being tested
Margin, gross profit, or net columns correctly represent the difference between
revenue and cost columns. Zero tolerance.

### Validation SQL
```sql
SELECT
  grain_key_column,
  margin_column AS stored_margin,
  (revenue_column - cost_column) AS recalculated_margin
FROM gold_schema.table_name
WHERE margin_column != (revenue_column - cost_column);
-- Pass: 0 rows
```

---

### ✅ Good Example 1 — Gross Margin Matches Revenue Minus Cost
**SQL used:**
```sql
SELECT COUNT(*) AS mismatches
FROM prod_gold.open_orders
WHERE estimated_gross_margin != (invoiced_total - total_estimated_cost);
-- Result: 0
```
**Result:** 0 mismatches ✅

### ❌ Bad Example 1 — Wrong Sign (Cost Subtracted from Wrong Column)
**Scenario:** `net_profit = cost - revenue` instead of `revenue - cost`. Negative values everywhere.
**SQL that caught it:**
```sql
SELECT COUNT(*) AS sign_errors
FROM prod_gold.fact_sales_order
WHERE net_profit < 0 AND revenue > cost;
-- Result: 45000 (most profitable orders showing negative profit)
```
**Suggested corrective action:** Fix formula to `revenue - cost`. Rebuild Gold table.

---

## BL-003 — Date Difference Column Validation

### What is being tested
Columns representing elapsed days are calculated correctly using the right date
columns and the right direction (positive = future, negative = past).

### Validation SQL
```sql
SELECT
  grain_key_column,
  days_aging_column AS stored_value,
  DATEDIFF(CURRENT_DATE(), start_date_column) AS recalculated_value
FROM gold_schema.table_name
WHERE days_aging_column != DATEDIFF(CURRENT_DATE(), start_date_column);
-- Pass: 0 rows

-- Check for negative aging (future dates — data quality issue)
SELECT COUNT(*) AS negative_aging
FROM gold_schema.table_name
WHERE days_aging_column < 0;
-- Pass: 0 (or documented for future-dated records)
```

---

### ✅ Good Example 1 — Scheduled Aging Matches DATEDIFF
**SQL used:**
```sql
SELECT COUNT(*) AS mismatches
FROM prod_gold.open_orders
WHERE scheduled_aging != DATEDIFF(CURRENT_DATE(), eta_date);
-- Result: 0
```
**Result:** 0 ✅

### ❌ Bad Example 1 — Wrong Column Used in DATEDIFF
**Scenario:** `days_since_resolve` uses `open_date` instead of `resolve_date`.
**SQL that caught it:**
```sql
SELECT order_id, days_since_resolve,
  DATEDIFF(CURRENT_DATE(), resolve_date) AS correct_value
FROM prod_gold.resolved_orders
WHERE days_since_resolve != DATEDIFF(CURRENT_DATE(), resolve_date)
LIMIT 5;
-- Result: Mismatches on all rows
```
**Suggested corrective action:** Fix DATEDIFF to reference `resolve_date`. Rebuild view.

---

## BL-004 — Conditional Aggregation Validation

### What is being tested
Aggregated columns that apply a filter condition (SUM WHERE x = 'Y', COUNT WHERE status ≠ 'U')
are correctly computed. Both the included and excluded records are verified.

### Validation SQL
```sql
-- Example: labor_hours_total = SUM(quantity) WHERE line_type = 'Labor' AND is_fulfilled = TRUE
SELECT
  grain_key_column,
  labor_hours_total AS stored_value,
  SUM(CASE WHEN line_type = 'Labor' AND is_fulfilled = TRUE
      THEN quantity ELSE 0 END) AS recalculated_value
FROM silver_schema.demand_table
GROUP BY grain_key_column
HAVING labor_hours_total !=
  SUM(CASE WHEN line_type = 'Labor' AND is_fulfilled = TRUE
      THEN quantity ELSE 0 END);
-- Pass: 0 rows
```

---

### ✅ Good Example 1 — Conditional SUM Excludes Correct Records
**Scenario:** `fulfilled_cost` = SUM(cost) WHERE is_fulfilled ≠ 'U'. Unfulfilled records
correctly excluded.
**SQL used:**
```sql
-- Verify excluded records are truly absent from sum
SELECT order_id,
  SUM(CASE WHEN is_fulfilled != 'U' THEN cost ELSE 0 END) AS manual_sum,
  fulfilled_cost AS stored_sum
FROM prod_gold.fact_demand
GROUP BY order_id
HAVING fulfilled_cost != SUM(CASE WHEN is_fulfilled != 'U' THEN cost ELSE 0 END);
-- Result: 0 rows
```
**Result:** 0 mismatches ✅

### ❌ Bad Example 1 — Wrong Filter Condition on Aggregation
**Scenario:** Filter should exclude `is_fulfilled = 'U'` but code uses `is_fulfilled = 'N'`.
Unfulfilled ('U') records incorrectly included, 'N' records incorrectly excluded.
**SQL that caught it:**
```sql
SELECT COUNT(*) AS mismatches
FROM (
  SELECT order_id,
    fulfilled_cost,
    SUM(CASE WHEN is_fulfilled != 'U' THEN cost ELSE 0 END) AS correct_sum
  FROM prod_gold.fact_demand
  GROUP BY order_id, fulfilled_cost
) WHERE fulfilled_cost != correct_sum;
-- Result: 1500 mismatches
```
**Suggested corrective action:** Fix filter from `is_fulfilled = 'N'` to `is_fulfilled != 'U'`.

---

## BL-005 — CASE Statement Branch Validation

### What is being tested
CASE statement columns correctly categorize all input values. Every branch
(WHEN/ELSE) produces the expected output. No unexpected values in output.

### Validation SQL
```sql
-- Verify all output values are in expected set
SELECT DISTINCT case_output_column
FROM gold_schema.table_name
WHERE case_output_column NOT IN ('Expected_Value_1', 'Expected_Value_2');
-- Pass: 0 rows

-- Verify each input maps to correct output
SELECT input_column, case_output_column, COUNT(*) AS row_count
FROM gold_schema.table_name
GROUP BY input_column, case_output_column
ORDER BY input_column;
-- Pass: each input maps to exactly one expected output value
```

---

### ✅ Good Example 1 — Billable/Non-Billable Classification Correct
**Scenario:** `billing_category` CASE maps source codes to 'Billable' or 'Non-Billable'.
No unexpected values in output.
**SQL used:**
```sql
SELECT DISTINCT billing_category FROM prod_gold.open_orders
WHERE billing_category NOT IN ('Billable', 'Non-Billable');
-- Result: 0 rows
```
**Result:** Only valid values ✅

### ❌ Bad Example 1 — CASE ELSE Produces NULL (Missing Branch)
**Scenario:** New source code 'HYBRID' introduced — not in CASE statement. ELSE returns NULL.
**SQL that caught it:**
```sql
SELECT DISTINCT billing_category FROM prod_gold.open_orders
WHERE billing_category IS NULL;
-- Result: 500 rows (HYBRID code not handled)
```
**Suggested corrective action:** Add `WHEN source_code = 'HYBRID' THEN 'Billable'` branch.
Confirm mapping with business. Rebuild Gold table.

---

## Exit Gate Checklist
- [ ] Zero mismatches on all additive total columns
- [ ] Zero mismatches on all margin/difference columns
- [ ] Zero mismatches on all date difference columns
- [ ] Conditional aggregation filter conditions verified
- [ ] All CASE branches tested including ELSE
- [ ] Division-by-zero handling confirmed
- [ ] NULL input behavior confirmed per formula
- [ ] Cross-layer aggregation validations passing
- [ ] Exit gate completed: _________________ Date: _____________
