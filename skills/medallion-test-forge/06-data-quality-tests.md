# Data Quality — Cross-Cutting Unit Test Cases

These checks apply across all layers. Run the applicable subset at each layer.

---

## DQ-001 — Primary Key Checks

### What is being tested
PK columns are non-null, unique, correctly named (`{table_name}_pk`), and use
the correct data type (BIGINT or STRING).

### Validation SQL
```sql
-- PK non-null
SELECT COUNT(*) AS null_pk_count
FROM schema.table_name
WHERE table_name_pk IS NULL;
-- Pass: 0

-- PK uniqueness
SELECT table_name_pk, COUNT(*) AS occurrences
FROM schema.table_name
GROUP BY table_name_pk
HAVING COUNT(*) > 1;
-- Pass: 0 rows

-- PK naming convention
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND table_schema = 'schema'
  AND table_name = 'table_name'
  AND column_name LIKE '%_pk';
-- Pass: column name = table_name + '_pk'

-- PK data type
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND table_schema = 'schema'
  AND table_name = 'table_name'
  AND column_name LIKE '%_pk'
  AND data_type NOT IN ('bigint', 'string');
-- Pass: 0 rows
```

---

### ✅ Good Example 1 — PK Non-Null and Unique
**SQL used:**
```sql
SELECT COUNT(*) AS null_pk FROM prod_gold.dim_customer WHERE customer_pk IS NULL;
-- Result: 0
SELECT customer_pk, COUNT(*) FROM prod_gold.dim_customer
GROUP BY customer_pk HAVING COUNT(*) > 1;
-- Result: 0 rows
```
**Result:** Both pass ✅

### ✅ Good Example 2 — PK Correctly Named
**SQL used:**
```sql
SELECT column_name FROM information_schema.columns
WHERE table_name = 'dim_customer' AND column_name LIKE '%_pk';
-- Result: customer_pk ✅ (matches {table_name}_pk convention after removing dim_ prefix — confirm convention)
```

### ❌ Bad Example 1 — Duplicate PKs After MERGE
**SQL that caught it:**
```sql
SELECT order_pk, COUNT(*) FROM prod_silver.sales_order
GROUP BY order_pk HAVING COUNT(*) > 1;
-- Result: 250 duplicate PKs
```
**Suggested corrective action:** Review MERGE logic — check for non-unique merge key.
Add PK uniqueness assertion as post-load check in notebook.

### ❌ Bad Example 2 — PK Column Named 'id' (Violates Convention)
**SQL that caught it:**
```sql
SELECT column_name FROM information_schema.columns
WHERE table_name = 'customer' AND column_name = 'id';
-- Result: 'id' found — should be 'customer_pk'
```
**Suggested corrective action:** Rename column to `customer_pk`. Update all FK references.

---

## DQ-002 — Foreign Key Checks

### What is being tested
FK values in child tables exist in the referenced parent/dimension table.
Applies to all FK relationships — within the same layer and cross-layer.
FK columns follow naming convention `{child_table}_{referenced_table}_fk`.

### Validation SQL
```sql
-- Within-layer FK referential integrity (e.g., Gold fact → Gold dim)
SELECT f.fk_column_name
FROM gold_schema.fact_table f
LEFT JOIN gold_schema.dim_table p
  ON f.fk_column_name = p.parent_pk_column
WHERE p.parent_pk_column IS NULL
  AND f.fk_column_name IS NOT NULL;
-- Pass: 0 rows

-- Cross-layer FK referential integrity (e.g., Gold fact → Silver source table)
SELECT f.source_key_column
FROM gold_schema.fact_table f
LEFT JOIN silver_schema.source_table s
  ON f.source_key_column = s.source_pk_column
WHERE s.source_pk_column IS NULL
  AND f.source_key_column IS NOT NULL;
-- Pass: 0 rows (every Gold row traces back to a Silver source row)

-- FK naming convention
SELECT column_name FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND table_schema = 'schema'
  AND table_name = 'child_table'
  AND column_name LIKE '%_fk'
  AND column_name NOT LIKE '%child_table%_%_fk';
-- Pass: 0 rows (all FK columns follow convention)
```

---

### ✅ Good Example 1 — All FKs Resolve
**SQL used:**
```sql
SELECT COUNT(*) AS orphaned_fks
FROM prod_gold.fact_sales_order f
LEFT JOIN prod_gold.dim_customer d ON f.customer_pk = d.customer_pk
WHERE d.customer_pk IS NULL AND f.customer_pk IS NOT NULL;
-- Result: 0
```
**Result:** 0 orphaned FKs ✅

### ❌ Bad Example 1 — Orphaned FKs After Dimension Truncate (Within-Layer)
**SQL that caught it:**
```sql
SELECT COUNT(*) AS orphaned
FROM prod_gold.fact_sales_order f
LEFT JOIN prod_gold.dim_product p ON f.product_fk = p.product_pk
WHERE p.product_pk IS NULL;
-- Result: 5000 orphaned rows
```
**Suggested corrective action:** dim_product was truncated and rebuilt — fact table FKs
now invalid. Rebuild fact_sales_order after dim_product reload.

### ❌ Bad Example 2 — Cross-Layer FK Fails (Gold fact → Silver source)
**Scenario:** `fact_service_order` references `silver.service_order` by order_id.
After a partial Silver reload, 200 Gold rows reference order_ids no longer in Silver.
**SQL that caught it:**
```sql
SELECT COUNT(*) AS orphaned_cross_layer
FROM prod_gold.fact_service_order f
LEFT JOIN prod_silver.service_order s ON f.order_id = s.order_id
WHERE s.order_id IS NULL;
-- Result: 200 rows
```
**Suggested corrective action:** Reload Silver completely before rebuilding Gold.
Cross-layer FK failures indicate a partial load or out-of-order pipeline execution.

---

## DQ-003 — Non-Null Constraint Checks

### What is being tested
All CDE columns, required business keys, and audit columns are non-null on every row.

### Validation SQL
```sql
-- Template: replace column list with actual CDEs for the table
SELECT
  COUNT(*) AS total_rows,
  SUM(CASE WHEN cde_column_1 IS NULL THEN 1 ELSE 0 END) AS null_cde_1,
  SUM(CASE WHEN cde_column_2 IS NULL THEN 1 ELSE 0 END) AS null_cde_2,
  SUM(CASE WHEN audit_column IS NULL THEN 1 ELSE 0 END) AS null_audit
FROM schema.table_name;
-- Pass: all NULL counts = 0
```

---

### ✅ Good Example 1 — All CDEs Non-Null
**SQL used:**
```sql
SELECT
  SUM(CASE WHEN order_id IS NULL THEN 1 ELSE 0 END) AS null_order_id,
  SUM(CASE WHEN customer_id IS NULL THEN 1 ELSE 0 END) AS null_customer_id,
  SUM(CASE WHEN order_date IS NULL THEN 1 ELSE 0 END) AS null_order_date
FROM prod_silver.sales_order;
-- Result: all = 0
```
**Result:** All CDEs non-null ✅

### ❌ Bad Example 1 — Audit Column NULL on All Rows
**SQL that caught it:**
```sql
SELECT SUM(CASE WHEN ingestion_timestamp IS NULL THEN 1 ELSE 0 END) AS null_ts
FROM prod_bronze.erp_purchase_order;
-- Result: 50000 (all rows null)
```
**Suggested corrective action:** Add `current_timestamp() AS ingestion_timestamp` to
ingestion SELECT. Re-run ingestion.

---

## DQ-004 — COALESCE / IFNULL Level Checks

### What is being tested
COALESCE expressions produce non-null output when any input has a value.
When all inputs are null, output is NULL (not 0 or empty string unless documented).
All three scenarios tested: all-null inputs, partial inputs, all valid inputs.

### Validation SQL
```sql
-- Scenario 1: Output must be non-null when any input has value
SELECT COUNT(*) AS broken_coalesce
FROM schema.table_name
WHERE coalesce_output_column IS NULL
  AND (input_col_1 IS NOT NULL OR input_col_2 IS NOT NULL OR input_col_3 IS NOT NULL);
-- Pass: 0

-- Scenario 2: All inputs null → output must be NULL (not default)
SELECT COUNT(*) AS wrong_default
FROM schema.table_name
WHERE coalesce_output_column IS NOT NULL
  AND input_col_1 IS NULL AND input_col_2 IS NULL AND input_col_3 IS NULL;
-- Pass: 0 (unless a non-null default is documented)

-- Scenario 3: First input takes priority when available
SELECT COUNT(*) AS wrong_priority
FROM schema.table_name
WHERE coalesce_output_column != input_col_1
  AND input_col_1 IS NOT NULL;
-- Pass: 0
```

---

### ✅ Good Example 1 — COALESCE Resolves Correctly
**Scenario:** `primary_contact` = COALESCE(mobile_phone, office_phone, email).
Row has NULL mobile, valid office phone — resolves to office_phone.
**SQL used:**
```sql
SELECT COUNT(*) AS broken
FROM prod_silver.customer
WHERE primary_contact IS NULL
  AND (mobile_phone IS NOT NULL OR office_phone IS NOT NULL OR email IS NOT NULL);
-- Result: 0
```
**Result:** 0 ✅

### ❌ Bad Example 1 — COALESCE Uses Wrong Column Order
**Scenario:** COALESCE(office_phone, mobile_phone) but mobile should take priority.
Mobile available but office_phone returned instead.
**SQL that caught it:**
```sql
SELECT COUNT(*) AS wrong_priority
FROM prod_silver.customer
WHERE primary_contact != mobile_phone AND mobile_phone IS NOT NULL;
-- Result: 8000 rows (wrong column prioritized)
```
**Suggested corrective action:** Swap column order to COALESCE(mobile_phone, office_phone).

---

## DQ-005 — String Level Checks

### What is being tested
String columns are clean: no whitespace, correct case, no embedded newlines, no
special characters where unexpected, format validation where applicable.

### Validation SQL
```sql
-- Whitespace check
SELECT COUNT(*) AS whitespace_count
FROM schema.table_name
WHERE string_column != TRIM(string_column);
-- Pass: 0

-- Lowercase check (for columns requiring lowercase)
SELECT COUNT(*) AS case_violations
FROM schema.table_name
WHERE login_id_column != LOWER(login_id_column);
-- Pass: 0

-- Embedded newline check
SELECT COUNT(*) AS newline_count
FROM schema.table_name
WHERE string_column LIKE '%\n%' OR string_column LIKE '%\r%';
-- Pass: 0

-- NULL-masking empty string check
SELECT COUNT(*) AS empty_string_count
FROM schema.table_name
WHERE string_column = '';
-- Pass: 0 (or documented default)

-- Format validation (email)
SELECT COUNT(*) AS invalid_email
FROM schema.table_name
WHERE email_column IS NOT NULL
  AND email_column NOT LIKE '%@%.%';
-- Pass: 0
```

---

### ✅ Good Example 1 — No Whitespace in String Columns
**SQL used:**
```sql
SELECT COUNT(*) AS ws_count
FROM prod_silver.customer
WHERE customer_name != TRIM(customer_name);
-- Result: 0
```
**Result:** 0 ✅

### ❌ Bad Example 1 — Leading Spaces in Product Code
**SQL that caught it:**
```sql
SELECT COUNT(*) AS ws_count
FROM prod_silver.product
WHERE product_code != TRIM(product_code);
-- Result: 3000 rows with leading/trailing spaces
```
**Suggested corrective action:** Add `TRIM(product_code)` to Silver transformation.
Reload Silver. Verify Gold GROUP BY results.

---

## DQ-006 — Date Level Checks

### What is being tested
Date columns use DATE type (not STRING), contain valid dates within business bounds,
required dates are non-null, and date logic is consistent (end ≥ start).

### Validation SQL
```sql
-- No STRING dates in Silver/Gold
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_catalog = '<catalog>' AND table_schema = 'schema'
  AND table_name = 'table_name'
  AND column_name LIKE '%date%' AND data_type = 'string';
-- Pass: 0 rows

-- No dates before business minimum
SELECT COUNT(*) AS pre_min_date
FROM schema.table_name
WHERE date_column < '1900-01-01';
-- Pass: 0

-- No far-future dates
SELECT COUNT(*) AS future_date_count
FROM schema.table_name
WHERE date_column > ADD_MONTHS(CURRENT_DATE(), 24);
-- Pass: 0 (configurable window)

-- Date logical order
SELECT COUNT(*) AS invalid_order
FROM schema.table_name
WHERE end_date < start_date;
-- Pass: 0

-- Timestamps in UTC
SELECT COUNT(*) AS non_utc
FROM schema.table_name
WHERE HOUR(CONVERT_TIMEZONE('UTC', timestamp_column)) !=
  HOUR(timestamp_column);
-- Pass: 0
```

---

### ✅ Good Example 1 — Date Columns Are DATE Type
**SQL used:**
```sql
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_schema = 'silver' AND table_name = 'sales_order'
  AND column_name LIKE '%date%' AND data_type = 'string';
-- Result: 0 rows
```
**Result:** 0 ✅

### ❌ Bad Example 1 — Resolve Date Before Open Date
**SQL that caught it:**
```sql
SELECT COUNT(*) AS invalid_dates
FROM prod_silver.work_order
WHERE resolve_date < open_date;
-- Result: 45 rows
```
**Suggested corrective action:** Investigate 45 records — likely data entry errors in source.
Add DQ rule to flag/quarantine records where resolve_date < open_date.

---

## DQ-007 — Currency / Decimal Checks

### What is being tested
Financial columns use DECIMAL type with correct precision/scale. No FLOAT or DOUBLE.
No negative values where business rules prohibit. Rounding consistent.

### Validation SQL
```sql
-- No FLOAT/DOUBLE on financial columns
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_catalog = '<catalog>' AND table_schema = 'schema'
  AND table_name = 'table_name'
  AND (column_name LIKE '%cost%' OR column_name LIKE '%price%'
    OR column_name LIKE '%amount%' OR column_name LIKE '%revenue%')
  AND data_type IN ('float', 'double');
-- Pass: 0 rows

-- Correct precision/scale for currency
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_catalog = '<catalog>' AND table_schema = 'schema'
  AND table_name = 'table_name'
  AND (column_name LIKE '%cost%' OR column_name LIKE '%price%')
  AND data_type NOT IN ('decimal(18,2)', 'decimal(18,4)', 'decimal(18,6)');
-- Pass: 0 rows

-- No negative values on all numeric measure columns in fact tables
-- Apply to: cost, price, amount, revenue, fee, charge, hours, quantity, units, count
SELECT
  SUM(CASE WHEN cost_column < 0 THEN 1 ELSE 0 END) AS negative_cost,
  SUM(CASE WHEN hours_column < 0 THEN 1 ELSE 0 END) AS negative_hours,
  SUM(CASE WHEN quantity_column < 0 THEN 1 ELSE 0 END) AS negative_quantity,
  SUM(CASE WHEN amount_column < 0 THEN 1 ELSE 0 END) AS negative_amount
FROM schema.table_name;
-- Pass: all counts = 0

-- Auto-detect all numeric measure columns from Unity Catalog and apply non-negative check
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND table_schema = 'schema'
  AND table_name = 'table_name'
  AND data_type IN ('decimal', 'int', 'bigint', 'double', 'float')
  AND (column_name LIKE '%cost%' OR column_name LIKE '%price%'
    OR column_name LIKE '%amount%' OR column_name LIKE '%revenue%'
    OR column_name LIKE '%fee%' OR column_name LIKE '%charge%'
    OR column_name LIKE '%hours%' OR column_name LIKE '%hour%'
    OR column_name LIKE '%quantity%' OR column_name LIKE '%qty%'
    OR column_name LIKE '%units%' OR column_name LIKE '%count%'
    OR column_name LIKE '%total%');
-- For each column returned above, generate:
-- SELECT COUNT(*) FROM table WHERE <column> < 0;
-- Pass: 0 for every column
```

---

### ✅ Good Example 1 — All Financial Columns Are DECIMAL
**SQL used:**
```sql
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_schema = 'gold' AND table_name = 'fact_sales_order'
  AND column_name LIKE '%amount%'
  AND data_type IN ('float', 'double');
-- Result: 0 rows
```
**Result:** 0 ✅

### ❌ Bad Example 1 — Unit Price Stored as DOUBLE
**SQL that caught it:**
```sql
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_name = 'dim_product' AND column_name = 'unit_price';
-- Result: unit_price | double
```
**Suggested corrective action:** Cast to DECIMAL(18,6) for unit prices. Reload Silver and Gold.

---

## DQ-008 — Percentage Checks

### What is being tested
Percentage columns are DECIMAL(5,2), values are within 0.00–100.00 (or 0.0–1.0
as documented per project). No negatives unless explicitly allowed.

### Validation SQL
```sql
-- Data type check
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_catalog = '<catalog>' AND table_schema = 'schema'
  AND table_name = 'table_name'
  AND (column_name LIKE '%pct%' OR column_name LIKE '%percent%'
    OR column_name LIKE '%rate%')
  AND data_type != 'decimal(5,2)';
-- Pass: 0 rows

-- Value range check
SELECT COUNT(*) AS out_of_range
FROM schema.table_name
WHERE percentage_column < 0 OR percentage_column > 100;
-- Pass: 0 (or documented exceptions for growth rates > 100)
```

---

### ✅ Good Example 1 — Discount Rate Within Valid Range
**SQL used:**
```sql
SELECT COUNT(*) AS out_of_range
FROM prod_gold.fact_sales_order
WHERE discount_rate < 0 OR discount_rate > 100;
-- Result: 0
```
**Result:** 0 ✅

### ❌ Bad Example 1 — Percentage Stored as Decimal Fraction (0–1 Scale)
**Scenario:** Team expected 0–100 scale. Column stores 0.15 instead of 15.00 for 15%.
**SQL that caught it:**
```sql
SELECT MAX(win_rate) FROM prod_gold.sales_performance;
-- Result: 0.87 (should be 87.00)
```
**Suggested corrective action:** Clarify scale convention with business — 0–1 or 0–100.
Apply multiplication by 100 if 0–100 convention required. Update column documentation.
