# Silver Layer — Unit Test Cases

## Entry Gate Checklist
Before Silver transformation begins, confirm all of the following:

- [ ] Bronze table exists and Bronze Exit Gate is completed
- [ ] Source type confirmed for type-correction rules
- [ ] S2T mapping documented and versioned
- [ ] Data type targets confirmed per playbook standards
- [ ] DQ rules defined and documented per column
- [ ] NULL handling rules defined per column (empty string / 'Unknown' / 0 / NULL)
- [ ] Business key / grain defined
- [ ] CDE (Critical Data Element) columns identified

---

## SLV-001 — 3-Way Row Count Reconciliation

### What is being tested
Row count is tracked at three checkpoints: Bronze (source truth), Silver pre-transformation,
and Silver post-transformation. All three must be documented and variances explained.

### Why it matters
A 2-way count only tells you if rows were lost end-to-end. The 3-way count tells you exactly
WHERE rows were lost — during load or during transformation. Without the middle checkpoint,
debugging data loss is guesswork.

### How to execute
1. Capture Bronze row count (already validated at Bronze exit gate)
2. Add a pre-transformation count assertion in the Silver notebook before any transforms run
3. Capture post-transformation count after all transforms complete
4. Document all three counts and explain any variance

### Validation SQL
```sql
-- Checkpoint 1: Bronze count (source truth)
SELECT COUNT(*) AS bronze_count FROM bronze_schema.source_table_name;

-- Checkpoint 2: Silver pre-transformation count
-- (Add this as an assertion in Silver notebook before transforms)
SELECT COUNT(*) AS silver_pre_transform_count FROM silver_schema.source_table_name;

-- Checkpoint 3: Silver post-transformation count
SELECT COUNT(*) AS silver_post_transform_count FROM silver_schema.final_table_name;

-- Variance check
SELECT
  (SELECT COUNT(*) FROM bronze_schema.source_table_name) AS bronze_count,
  (SELECT COUNT(*) FROM silver_schema.source_table_name) AS pre_transform_count,
  (SELECT COUNT(*) FROM silver_schema.final_table_name) AS post_transform_count;
-- Pass: all three counts equal (or variance is documented and justified)
```

### Pass Criteria
All three counts equal. If variance exists (e.g., dedup removes duplicates), variance must
be documented, quantified, and completed. Zero undocumented row loss.

### Failure Indicators
- Post-transform count < pre-transform count with no dedup rule documented
- Pre-transform count ≠ Bronze count with no explanation
- Any count is 0

---

### ✅ Good Example 1 — All Three Counts Match
**Scenario:** Full Silver load with type conversions only. No rows dropped.
**SQL used:**
```sql
SELECT
  50000 AS bronze_count,
  50000 AS pre_transform_count,
  50000 AS post_transform_count;
-- All three equal
```
**Result:** All counts = 50,000 ✅

### ✅ Good Example 2 — Documented Dedup Reduces Row Count
**Scenario:** 500 duplicate records removed during Silver dedup. Documented in S2T.
**SQL used:**
```sql
SELECT
  50500 AS bronze_count,
  50500 AS pre_transform_count,
  50000 AS post_transform_count;
-- variance = 500 (documented dedup)
```
**Result:** Variance of 500 documented and completed ✅

### ❌ Bad Example 1 — Silent Row Loss During Transform
**Scenario:** INNER JOIN dropped 200 rows where lookup key was missing in reference table.
**What went wrong:** post_transform_count = 49,800. No dedup rule. Undocumented loss.
**SQL that caught it:**
```sql
SELECT
  (SELECT COUNT(*) FROM bronze.erp_order) AS bronze_count,
  (SELECT COUNT(*) FROM silver.erp_order) AS pre_transform_count,
  (SELECT COUNT(*) FROM silver.order_cleansed) AS post_transform_count;
-- Result: 50000 | 50000 | 49800 (variance = -200, undocumented)
```
**Suggested corrective action:** Change INNER JOIN to LEFT JOIN for enrichment lookups.
Log unmatched rows to a quarantine table. Document and complete variance.

### ❌ Bad Example 2 — Pre-Transform Count Differs from Bronze
**Scenario:** Silver notebook reloaded only last 7 days instead of full table.
**SQL that caught it:**
```sql
-- bronze_count = 50000, pre_transform_count = 7200
-- Variance = -42800 (not documented)
```
**Suggested corrective action:** Verify Silver load scope matches Bronze. Check watermark
logic — incremental loads must document expected variance from Bronze full count.

---

## SLV-002 — Data Type Conversion Tests

### What is being tested
All columns are converted to correct Databricks data types per playbook standards.
No anti-patterns (STRING dates, FLOAT currency, STRING booleans) remain in Silver.

### Why it matters
Wrong data types cause incorrect aggregations, silent precision loss, broken date functions,
and BI tool rendering failures. Type errors in Silver propagate to Gold and are expensive to fix.

### How to execute
Run DESCRIBE on Silver table and compare every column's data type against the standard.

### Validation SQL
```sql
-- Check all column data types
DESCRIBE silver_schema.table_name;

-- Detect anti-patterns: STRING dates
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND table_schema = 'silver_schema'
  AND table_name = 'table_name'
  AND column_name LIKE '%date%'
  AND data_type = 'string';
-- Pass: 0 rows

-- Detect anti-patterns: FLOAT/DOUBLE on financial columns
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND table_schema = 'silver_schema'
  AND table_name = 'table_name'
  AND (column_name LIKE '%cost%' OR column_name LIKE '%price%'
    OR column_name LIKE '%amount%' OR column_name LIKE '%revenue%')
  AND data_type IN ('float', 'double');
-- Pass: 0 rows

-- Detect anti-patterns: STRING booleans
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND table_schema = 'silver_schema'
  AND table_name = 'table_name'
  AND (column_name LIKE '%is_%' OR column_name LIKE '%has_%'
    OR column_name LIKE '%flag%')
  AND data_type = 'string';
-- Pass: 0 rows
```

### Pass Criteria
Zero anti-patterns detected. All column types match playbook standard exactly.

### Failure Indicators
- Any date column stored as STRING in Silver
- Any financial column stored as FLOAT or DOUBLE
- Any boolean flag stored as STRING ('Y'/'N', '1'/'0', 'true'/'false')
- DECIMAL precision/scale does not match standard (e.g., currency as DECIMAL(10,2) not DECIMAL(18,2))

---

### ✅ Good Example 1 — Date Column Correctly Converted
**Scenario:** `order_date` was STRING in Bronze, correctly converted to DATE in Silver.
**SQL used:**
```sql
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_catalog = 'prod_catalog'
  AND table_schema = 'silver'
  AND table_name = 'sales_order'
  AND column_name = 'order_date';
-- Result: order_date | date
```
**Result:** data_type = 'date' ✅

### ✅ Good Example 2 — Currency Column as DECIMAL(18,2)
**Scenario:** `unit_price` correctly typed as DECIMAL(18,2) in Silver.
**SQL used:**
```sql
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_catalog = 'prod_catalog'
  AND table_schema = 'silver'
  AND table_name = 'sales_order'
  AND column_name = 'unit_price';
-- Result: unit_price | decimal(18,2)
```
**Result:** data_type = 'decimal(18,2)' ✅

### ❌ Bad Example 1 — Currency Column Left as DOUBLE
**Scenario:** `total_amount` converted from STRING but cast to DOUBLE instead of DECIMAL.
**What went wrong:** DOUBLE causes floating point precision errors. 1.10 stored as 1.0999999...
**SQL that caught it:**
```sql
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_catalog = 'prod_catalog'
  AND table_schema = 'silver'
  AND table_name = 'invoice'
  AND column_name = 'total_amount';
-- Result: total_amount | double
```
**Suggested corrective action:** Change `CAST(total_amount AS DOUBLE)` to
`CAST(total_amount AS DECIMAL(18,2))` in Silver transformation notebook. Reload Silver.

### ❌ Bad Example 2 — Boolean Flag Still STRING in Silver
**Scenario:** `is_active` flag loaded as 'Y'/'N' STRING from Bronze, not converted to BOOLEAN.
**What went wrong:** Gold BOOLEAN checks will fail. BI tools cannot use as boolean filter.
**SQL that caught it:**
```sql
SELECT DISTINCT is_active FROM prod_silver.customer;
-- Result: 'Y', 'N' (STRING values — should be TRUE/FALSE BOOLEAN)
```
**Suggested corrective action:** Add conversion in Silver:
`CASE WHEN is_active = 'Y' THEN TRUE WHEN is_active = 'N' THEN FALSE END AS is_active`
with correct BOOLEAN data type.

---

## SLV-003 — NULL and Default Value Handling

### What is being tested
NULL handling rules are applied correctly. COALESCE and IFNULL produce expected results.
Non-nullable columns have zero NULLs. CDE columns have zero NULLs.

### Why it matters
Unexpected NULLs in Silver propagate silently to Gold, breaking aggregations, KPIs,
and JOIN conditions. A broken COALESCE that still outputs NULLs is particularly dangerous
because it looks correct in code but fails at runtime.

### How to execute
1. Identify all non-nullable columns from S2T / CDE list
2. Run NULL count check on each
3. For COALESCE columns: test with all-null inputs, partial inputs, and valid inputs

### Validation SQL
```sql
-- NULL check on non-nullable / CDE columns
SELECT
  COUNT(*) AS total_rows,
  SUM(CASE WHEN order_id IS NULL THEN 1 ELSE 0 END) AS null_order_id,
  SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END) AS null_customer_id,
  SUM(CASE WHEN order_date IS NULL THEN 1 ELSE 0 END) AS null_order_date
FROM silver_schema.table_name;
-- Pass: all NULL counts = 0

-- COALESCE check: result must be non-null when any input has a value
SELECT COUNT(*) AS coalesce_nulls
FROM silver_schema.table_name
WHERE full_address IS NULL
  AND (street IS NOT NULL OR city IS NOT NULL OR state IS NOT NULL);
-- Pass: 0 (COALESCE worked correctly)

-- COALESCE all-null scenario: result should be NULL (not empty string or 0)
SELECT COUNT(*) AS wrong_default
FROM silver_schema.table_name
WHERE full_address = ''
  AND street IS NULL AND city IS NULL AND state IS NULL;
-- Pass: 0 (should be NULL, not empty string)
```

### Pass Criteria
Zero NULLs on non-nullable columns. COALESCE outputs non-null when any input has value.
All-null COALESCE inputs produce NULL (not 0 or empty string unless documented).

### Failure Indicators
- NULLs in PK, business key, or CDE columns
- COALESCE result is NULL when input columns have values
- COALESCE produces empty string or 0 when all inputs are NULL (undocumented default)

---

### ✅ Good Example 1 — Non-Nullable PK Has Zero NULLs
**Scenario:** `order_id` is PK and CDE. After Silver load, verified non-null.
**SQL used:**
```sql
SELECT SUM(CASE WHEN order_id IS NULL THEN 1 ELSE 0 END) AS null_order_id
FROM prod_silver.sales_order;
-- Result: 0
```
**Result:** null_order_id = 0 ✅

### ✅ Good Example 2 — COALESCE Produces Correct Result
**Scenario:** `full_name` = COALESCE(first_name, preferred_name). Row has NULL first_name
but has preferred_name = 'Bob'. full_name correctly resolves to 'Bob'.
**SQL used:**
```sql
SELECT COUNT(*) AS coalesce_nulls
FROM prod_silver.customer
WHERE full_name IS NULL
  AND (first_name IS NOT NULL OR preferred_name IS NOT NULL);
-- Result: 0
```
**Result:** COALESCE working correctly ✅

### ❌ Bad Example 1 — NULLs in CDE Column
**Scenario:** `product_code` is a CDE. 150 rows have NULL product_code after Silver load.
**What went wrong:** LEFT JOIN to product lookup returned NULLs for unmatched product IDs.
**SQL that caught it:**
```sql
SELECT SUM(CASE WHEN product_code IS NULL THEN 1 ELSE 0 END) AS null_product_code
FROM prod_silver.order_line;
-- Result: 150
```
**Suggested corrective action:** Investigate 150 unmatched product IDs. Add quarantine
logic for rows where product lookup fails. Work with source team to resolve missing products.

### ❌ Bad Example 2 — Broken COALESCE Produces NULLs
**Scenario:** `shipping_address` = COALESCE(ship_to_address, bill_to_address). Bug in code
uses wrong column name — outputs NULL even when bill_to_address has a value.
**SQL that caught it:**
```sql
SELECT COUNT(*) AS coalesce_nulls
FROM prod_silver.order_header
WHERE shipping_address IS NULL
  AND (ship_to_address IS NOT NULL OR bill_to_address IS NOT NULL);
-- Result: 3200 (broken COALESCE)
```
**Suggested corrective action:** Review COALESCE expression in Silver notebook. Verify
column names match exactly. Fix and reload Silver.

---

## SLV-004 — Data Quality Checks (Value Ranges and Allowed Values)

### What is being tested
Column values are within expected ranges. Categorical/flag columns contain only permitted values.
String columns are clean (no whitespace, correct case, no special characters).

### Why it matters
Invalid values in Silver produce incorrect aggregations in Gold, mislead dashboards,
and cause BI filter failures. A status code not in the allowed list can cascade through
every report that uses it.

### How to execute
For each categorical column: query DISTINCT values and compare to allowed list.
For each numeric column: check MIN/MAX against business bounds.
For each string column: check for whitespace, case, special characters.

### Validation SQL
```sql
-- Allowed values check
SELECT DISTINCT status_code
FROM silver_schema.table_name
WHERE status_code NOT IN ('OPEN', 'CLOSED', 'PENDING', 'CANCELLED');
-- Pass: 0 rows

-- Numeric range check
SELECT
  MIN(quantity) AS min_qty,
  MAX(quantity) AS max_qty,
  COUNT(*) FILTER (WHERE quantity < 0) AS negative_qty_count,
  COUNT(*) FILTER (WHERE quantity > 100000) AS unrealistic_qty_count
FROM silver_schema.table_name;
-- Pass: min_qty >= 0, negative_qty_count = 0

-- String whitespace check
SELECT COUNT(*) AS whitespace_count
FROM silver_schema.table_name
WHERE customer_name != TRIM(customer_name);
-- Pass: 0

-- Date logic check
SELECT COUNT(*) AS invalid_date_order
FROM silver_schema.table_name
WHERE end_date < start_date;
-- Pass: 0
```

### Pass Criteria
Zero rows with invalid values, out-of-range numerics, unallowed categories, or string issues.

---

### ✅ Good Example 1 — Status Code Allowed Values Pass
**Scenario:** `order_status` contains only 'OPEN', 'CLOSED', 'PENDING'. No unexpected values.
**SQL used:**
```sql
SELECT DISTINCT order_status
FROM prod_silver.sales_order
WHERE order_status NOT IN ('OPEN', 'CLOSED', 'PENDING');
-- Result: 0 rows
```
**Result:** 0 rows ✅

### ✅ Good Example 2 — Numeric Range Within Bounds
**Scenario:** `unit_price` — all values between 0.01 and 99,999.99. No negatives.
**SQL used:**
```sql
SELECT COUNT(*) FILTER (WHERE unit_price < 0) AS negative_price
FROM prod_silver.product;
-- Result: 0
```
**Result:** negative_price = 0 ✅

### ❌ Bad Example 1 — Unexpected Status Code
**Scenario:** Source ERP introduced new status 'ON_HOLD' not in allowed list.
**What went wrong:** Gold view filters on known status codes — ON_HOLD orders invisible in Gold.
**SQL that caught it:**
```sql
SELECT DISTINCT order_status
FROM prod_silver.sales_order
WHERE order_status NOT IN ('OPEN', 'CLOSED', 'PENDING');
-- Result: 'ON_HOLD' (3 rows)
```
**Suggested corrective action:** Add 'ON_HOLD' to allowed values list after business
confirmation. Update Gold filter logic. Notify downstream dashboard owners.

### ❌ Bad Example 2 — Leading Whitespace in Customer Name
**Scenario:** `customer_name` has leading spaces in 500 rows from ERP extract.
**What went wrong:** GROUP BY customer_name produces duplicate groups (' Acme Corp' vs 'Acme Corp').
**SQL that caught it:**
```sql
SELECT COUNT(*) AS whitespace_count
FROM prod_silver.customer
WHERE customer_name != TRIM(customer_name);
-- Result: 500
```
**Suggested corrective action:** Add `TRIM(customer_name)` to Silver transformation.
Reload Silver. Verify Gold GROUP BY results after fix.

---

## SLV-005 — Derived and Enrichment Column Validation

### What is being tested
Columns derived from other columns (concatenations, lookups, enrichments) produce
correct, non-null values when inputs are valid.

### Why it matters
Derived columns in Silver feed directly into Gold dimensions and facts. A broken
derived column is invisible until it surfaces in a dashboard or KPI discrepancy.

### Validation SQL
```sql
-- Derived column non-null check (when inputs are valid)
SELECT COUNT(*) AS null_derived
FROM silver_schema.table_name
WHERE full_address IS NULL
  AND street IS NOT NULL AND city IS NOT NULL;
-- Pass: 0

-- Lookup enrichment: description column populated after join
SELECT COUNT(*) AS missing_description
FROM silver_schema.table_name
WHERE status_description IS NULL;
-- Pass: 0 (all status codes have descriptions)

-- Encoded values have description columns
SELECT COUNT(*) AS missing_descr
FROM silver_schema.table_name
WHERE product_type_code IS NOT NULL AND product_type_description IS NULL;
-- Pass: 0
```

---

### ✅ Good Example 1 — Concatenated Address Non-Null
**Scenario:** `full_address` = street + ', ' + city + ', ' + state. All inputs valid.
**SQL used:**
```sql
SELECT COUNT(*) AS null_address
FROM prod_silver.customer_site
WHERE full_address IS NULL
  AND street IS NOT NULL AND city IS NOT NULL AND state IS NOT NULL;
-- Result: 0
```
**Result:** 0 ✅

### ✅ Good Example 2 — Lookup Join Populates Description
**Scenario:** `status_description` populated from status lookup table for all rows.
**SQL used:**
```sql
SELECT COUNT(*) AS missing_desc
FROM prod_silver.work_order
WHERE status_description IS NULL;
-- Result: 0
```
**Result:** 0 ✅

### ❌ Bad Example 1 — Derived Column NULL Due to Missing Concat Space
**Scenario:** `full_name` = first_name || last_name — missing space separator produces 'JohnDoe'.
**What went wrong:** Logic error in concatenation. Names are technically non-null but incorrect.
**SQL that caught it:**
```sql
SELECT full_name FROM prod_silver.person WHERE full_name NOT LIKE '% %' LIMIT 5;
-- Result: 'JohnDoe', 'JaneSmith' (no space)
```
**Suggested corrective action:** Fix concatenation to `first_name || ' ' || last_name`.
Reload Silver. Validate sample output.

### ❌ Bad Example 2 — Lookup Join Returns NULL for Unknown Codes
**Scenario:** 50 rows have `product_type_code` = 'MISC' not present in lookup table.
**SQL that caught it:**
```sql
SELECT COUNT(*) AS missing_desc
FROM prod_silver.order_line
WHERE product_type_description IS NULL AND product_type_code IS NOT NULL;
-- Result: 50
```
**Suggested corrective action:** Add 'MISC' to lookup/reference table with business-approved
description. For missing codes: use COALESCE to default to 'Unknown' and log for investigation.

---

## Silver Object Naming Validation

```sql
-- Verify intermediate Silver table carries same name as Bronze
-- (differentiated by schema only)
SELECT table_name, table_schema
FROM information_schema.tables
WHERE table_catalog = '<catalog>'
  AND table_schema IN ('bronze_schema', 'silver_schema')
  AND table_name = 'source_table_name';
-- Pass: same table_name appears in both schemas

-- Verify no dim_ or fact_ prefix in Silver
SELECT table_name
FROM information_schema.tables
WHERE table_catalog = '<catalog>'
  AND table_schema = 'silver_schema'
  AND (table_name LIKE 'dim_%' OR table_name LIKE 'fact_%');
-- Pass: 0 rows

-- Verify no mdl_ prefix in Silver
SELECT table_name
FROM information_schema.tables
WHERE table_catalog = '<catalog>'
  AND table_schema = 'silver_schema'
  AND table_name LIKE 'mdl_%';
-- Pass: 0 rows
```

---

## Exit Gate Checklist
Before Gold work begins, confirm all of the following are completed:

- [ ] 3-way row count reconciled — all variances documented and explained
- [ ] All data types conform to playbook standards — zero anti-patterns
- [ ] Zero NULLs on non-nullable and CDE columns
- [ ] COALESCE checks passing
- [ ] Value range and allowed value checks passing
- [ ] String checks passing (no whitespace, correct case)
- [ ] Derived and enrichment columns correct and non-null
- [ ] Object naming verified — snake_case, no dim_/fact_/mdl_ prefixes
- [ ] S2T mapping verified
- [ ] DQ failures logged and flagged for remediation
- [ ] Exit gate completed: _________________ Date: _____________
