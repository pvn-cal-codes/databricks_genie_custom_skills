# Object Naming & Data Type Standards — Validation Tests

These checks are run at every layer. Load this file alongside every layer-specific reference file.

---

## Naming Standards Quick Reference

| Layer | Table Convention | Column Convention |
|---|---|---|
| Bronze | Source name + source prefix | Match source exactly |
| Silver (intermediate) | Same as Bronze source table name | snake_case, no abbreviations |
| Silver (final) | snake_case | snake_case, no abbreviations |
| Gold Dims | `dim_businessname` | snake_case, fully spelled out |
| Gold Facts | `fact_businessname` | snake_case, fully spelled out |
| Views | snake_case (no vw_/view_) | snake_case, fully spelled out |

---

## NAM-001 — Table Naming Convention by Layer

### Validation SQL
```sql
-- Bronze: verify source prefix applied (no collisions)
SELECT table_name FROM information_schema.tables
WHERE table_catalog = '<catalog>' AND table_schema = 'bronze_schema'
  AND table_name NOT LIKE '<source_prefix>_%';
-- Pass: 0 rows (all Bronze tables have source prefix)

-- Silver: verify no dim_ or fact_ prefixes
SELECT table_name FROM information_schema.tables
WHERE table_catalog = '<catalog>' AND table_schema = 'silver_schema'
  AND (table_name LIKE 'dim_%' OR table_name LIKE 'fact_%');
-- Pass: 0 rows

-- Silver: verify no mdl_ prefixes
SELECT table_name FROM information_schema.tables
WHERE table_catalog = '<catalog>' AND table_schema = 'silver_schema'
  AND table_name LIKE 'mdl_%';
-- Pass: 0 rows

-- Gold: verify all tables have dim_ or fact_ prefix
SELECT table_name FROM information_schema.tables
WHERE table_catalog = '<catalog>' AND table_schema = 'gold_schema'
  AND table_name NOT LIKE 'dim_%'
  AND table_name NOT LIKE 'fact_%';
-- Pass: 0 rows (only views should appear here — check separately)

-- Gold: verify no mdl_ tables in Gold
SELECT table_name FROM information_schema.tables
WHERE table_catalog = '<catalog>' AND table_schema = 'gold_schema'
  AND table_name LIKE 'mdl_%';
-- Pass: 0 rows

-- Views: no vw_ prefix, no 'view' in name (all schemas)
SELECT table_name FROM information_schema.views
WHERE table_catalog = '<catalog>'
  AND (table_name LIKE 'vw_%' OR table_name LIKE '%view%');
-- Pass: 0 rows
```

---

### ✅ Good Example 1 — Gold Tables All Have dim_ or fact_ Prefix
**SQL used:**
```sql
SELECT table_name FROM information_schema.tables
WHERE table_schema = 'gold'
  AND table_name NOT LIKE 'dim_%' AND table_name NOT LIKE 'fact_%';
-- Result: 0 rows
```
**Result:** 0 rows ✅

### ✅ Good Example 2 — Silver Has No Prohibited Prefixes
**SQL used:**
```sql
SELECT table_name FROM information_schema.tables
WHERE table_schema = 'silver'
  AND (table_name LIKE 'dim_%' OR table_name LIKE 'fact_%' OR table_name LIKE 'mdl_%');
-- Result: 0 rows
```
**Result:** 0 rows ✅

### ❌ Bad Example 1 — Gold Table Without dim_ or fact_ Prefix
**SQL that caught it:**
```sql
SELECT table_name FROM information_schema.tables
WHERE table_schema = 'gold'
  AND table_name NOT LIKE 'dim_%' AND table_name NOT LIKE 'fact_%';
-- Result: 'service_order_summary' (missing fact_ prefix)
```
**Suggested corrective action:** Rename to `fact_service_order_summary`. Update all
downstream references, Genie Space configurations, and Power BI connections.

### ❌ Bad Example 2 — View Named with vw_ Prefix
**SQL that caught it:**
```sql
SELECT table_name FROM information_schema.views
WHERE table_schema = 'gold' AND table_name LIKE 'vw_%';
-- Result: 'vw_open_orders', 'vw_resolved_orders'
```
**Suggested corrective action:** Rename to `open_orders`, `resolved_orders`.

---

## NAM-002 — Special Characters in Object Names

### What is being tested
No object names (tables, views, columns) contain spaces, dashes, or dots.
Only underscores as separators. All names lowercase in Silver and Gold.

### Validation SQL
```sql
-- Tables: no dashes, spaces, or dots
SELECT table_name FROM information_schema.tables
WHERE table_catalog = '<catalog>'
  AND (table_name LIKE '%-%' OR table_name LIKE '% %' OR table_name LIKE '%.%');
-- Pass: 0 rows

-- Columns: no dashes, spaces, dots
SELECT table_name, column_name FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND (column_name LIKE '%-%' OR column_name LIKE '% %' OR column_name LIKE '%.%');
-- Pass: 0 rows

-- Silver/Gold: all lowercase
SELECT table_name FROM information_schema.tables
WHERE table_catalog = '<catalog>'
  AND table_schema IN ('silver_schema', 'gold_schema')
  AND table_name != LOWER(table_name);
-- Pass: 0 rows

-- Silver/Gold columns: all lowercase
SELECT table_name, column_name FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND table_schema IN ('silver_schema', 'gold_schema')
  AND column_name != LOWER(column_name);
-- Pass: 0 rows
```

---

### ✅ Good Example 1 — All Silver Tables Lowercase snake_case
**SQL used:**
```sql
SELECT table_name FROM information_schema.tables
WHERE table_schema = 'silver' AND table_name != LOWER(table_name);
-- Result: 0 rows
```
**Result:** 0 rows ✅

### ❌ Bad Example 1 — Column Name Contains Dash
**SQL that caught it:**
```sql
SELECT table_name, column_name FROM information_schema.columns
WHERE table_schema = 'gold' AND column_name LIKE '%-%';
-- Result: fact_sales_order | unit-price
```
**Suggested corrective action:** Rename column to `unit_price`. Update all downstream
references. Dashes in column names cause SQL parsing errors without backtick quoting.

---

## NAM-003 — Key Naming Conventions

### What is being tested
PK columns follow `{table_name}_pk` pattern.
FK columns follow `{child_table}_{referenced_table}_fk` pattern.

### Validation SQL
```sql
-- PK naming: expect column ending in _pk
SELECT table_name, column_name FROM information_schema.columns
WHERE table_catalog = '<catalog>' AND table_schema = 'schema'
  AND column_name IN ('id', 'ID', 'Id', 'key', 'primary_key');
-- Pass: 0 rows (no generic PK names)

-- FK naming: expect pattern child_parent_fk
SELECT table_name, column_name FROM information_schema.columns
WHERE table_catalog = '<catalog>' AND table_schema = 'schema'
  AND column_name LIKE '%_id'
  AND column_name NOT LIKE '%_fk'
  AND column_name NOT LIKE '%_pk';
-- Review: columns ending in _id may be FKs that should be renamed to _fk
```

---

### ✅ Good Example 1 — PK Correctly Named
**SQL used:**
```sql
SELECT column_name FROM information_schema.columns
WHERE table_schema = 'gold' AND table_name = 'dim_customer'
  AND column_name LIKE '%_pk';
-- Result: customer_pk ✅
```

### ❌ Bad Example 1 — PK Named 'id' (Generic)
**SQL that caught it:**
```sql
SELECT table_name, column_name FROM information_schema.columns
WHERE table_schema = 'silver' AND column_name = 'id';
-- Result: sales_order | id
```
**Suggested corrective action:** Rename to `sales_order_pk`.

---

## NAM-004 — Column Abbreviation Check (Gold Layer)

### What is being tested
Gold layer columns have no abbreviations — all names are fully spelled out.
Common abbreviations to flag: `id` (→ identifier), `amt` (→ amount), `qty` (→ quantity),
`dt` (→ date), `ts` (→ timestamp), `cnt` (→ count), `nm` (→ name), `cd` (→ code),
`desc` (→ description), `num` (→ number), `addr` (→ address), `pct` (→ percent).

### Validation SQL
```sql
-- Flag common abbreviations in Gold column names
SELECT table_name, column_name
FROM information_schema.columns
WHERE table_catalog = '<catalog>' AND table_schema = 'gold_schema'
  AND (
    column_name LIKE '%_amt' OR column_name LIKE '%_qty'
    OR column_name LIKE '%_dt' OR column_name LIKE '%_ts'
    OR column_name LIKE '%_cnt' OR column_name LIKE '%_nm'
    OR column_name LIKE '%_cd' OR column_name LIKE '%_desc'
    OR column_name LIKE '%_num' OR column_name LIKE '%_addr'
    OR column_name LIKE '%_pct' OR column_name = 'id'
    OR column_name LIKE '%_id' AND column_name NOT LIKE '%_pk'
      AND column_name NOT LIKE '%_fk'
  );
-- Review list: each flagged column needs assessment for abbreviation
```

---

### ✅ Good Example 1 — Gold Columns Fully Spelled Out
**SQL used:**
```sql
SELECT column_name FROM information_schema.columns
WHERE table_schema = 'gold' AND table_name = 'dim_customer'
  AND (column_name LIKE '%_amt' OR column_name LIKE '%_qty'
    OR column_name LIKE '%_cd' OR column_name LIKE '%_nm');
-- Result: 0 rows
```
**Result:** 0 rows ✅

### ❌ Bad Example 1 — Abbreviated Column Names in Gold
**SQL that caught it:**
```sql
SELECT column_name FROM information_schema.columns
WHERE table_schema = 'gold' AND table_name = 'fact_sales_order'
  AND (column_name LIKE '%_amt' OR column_name LIKE '%_qty');
-- Result: order_amt, ship_qty, inv_amt
```
**Suggested corrective action:** Rename `order_amt` → `order_amount`,
`ship_qty` → `shipped_quantity`, `inv_amt` → `invoice_amount`.

---

## DT-001 — Data Type Anti-Pattern Detection (All Layers)

### What is being tested
No prohibited data type patterns exist in Silver or Gold:
- No FLOAT/DOUBLE on financial columns
- No STRING dates/timestamps in Silver/Gold
- No STRING booleans in Silver/Gold
- No nested types (ARRAY/MAP/STRUCT) in Gold
- No CHAR/VARCHAR anywhere

### Validation SQL
```sql
-- FLOAT/DOUBLE on financial columns
SELECT table_name, column_name, data_type
FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND table_schema IN ('silver_schema', 'gold_schema')
  AND (column_name LIKE '%cost%' OR column_name LIKE '%price%'
    OR column_name LIKE '%amount%' OR column_name LIKE '%revenue%'
    OR column_name LIKE '%fee%' OR column_name LIKE '%charge%')
  AND data_type IN ('float', 'double');
-- Pass: 0 rows

-- STRING dates in Silver/Gold
SELECT table_name, column_name, data_type
FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND table_schema IN ('silver_schema', 'gold_schema')
  AND (column_name LIKE '%_date' OR column_name LIKE '%_dt'
    OR column_name LIKE 'date_%')
  AND data_type = 'string';
-- Pass: 0 rows

-- STRING booleans in Silver/Gold
SELECT table_name, column_name, data_type
FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND table_schema IN ('silver_schema', 'gold_schema')
  AND (column_name LIKE 'is_%' OR column_name LIKE 'has_%'
    OR column_name LIKE '%_flag')
  AND data_type = 'string';
-- Pass: 0 rows

-- Nested types in Gold
SELECT table_name, column_name, data_type
FROM information_schema.columns
WHERE table_catalog = '<catalog>' AND table_schema = 'gold_schema'
  AND data_type IN ('array', 'map', 'struct')
  AND data_type LIKE 'array<%'
  OR data_type LIKE 'map<%'
  OR data_type LIKE 'struct<%';
-- Pass: 0 rows

-- CHAR/VARCHAR anywhere
SELECT table_name, column_name, data_type
FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND data_type IN ('char', 'varchar')
  AND data_type LIKE 'char%'
  OR data_type LIKE 'varchar%';
-- Pass: 0 rows
```

---

### ✅ Good Example 1 — No Anti-Patterns in Gold
**SQL used:**
```sql
SELECT COUNT(*) AS anti_pattern_count
FROM information_schema.columns
WHERE table_schema = 'gold'
  AND ((column_name LIKE '%cost%' AND data_type IN ('float','double'))
    OR (column_name LIKE '%date%' AND data_type = 'string')
    OR (column_name LIKE 'is_%' AND data_type = 'string'));
-- Result: 0
```
**Result:** 0 anti-patterns ✅

### ❌ Bad Example 1 — Multiple Anti-Patterns Found
**SQL that caught it:**
```sql
-- Result: 3 rows found:
-- fact_sales_order | unit_price | double
-- dim_customer | created_date | string
-- silver.order | is_priority | string
```
**Suggested corrective actions:**
- `unit_price`: Change from DOUBLE to DECIMAL(18,6)
- `created_date`: Change from STRING to DATE, reload Silver
- `is_priority`: Change from STRING to BOOLEAN, convert 'Y'/'N' to TRUE/FALSE in Silver
