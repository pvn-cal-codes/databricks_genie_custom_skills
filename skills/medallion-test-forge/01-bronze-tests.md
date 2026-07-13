# Bronze Layer — Unit Test Cases

## Entry Gate Checklist
Before any Bronze load begins, confirm all of the following:

- [ ] Source connection / file availability confirmed
- [ ] Source schema / DDL documented
- [ ] Landing zone path defined and accessible
- [ ] Ingestion method confirmed (Full / Incremental / CDC)
- [ ] Expected row count from source captured
- [ ] Object naming convention reviewed — table name matches source + source prefix applied
- [ ] Audit columns defined (`ingestion_timestamp`, `source_file_name`, `batch_id`)

---

## Test Case Block Structure

Every test case below follows this structure:
- **What is being tested** — the specific validation
- **Why it matters** — business/technical impact if this fails
- **How to execute** — step-by-step
- **Validation SQL** — fully qualified, uses actual column names from Unity Catalog
- **Pass criteria** — exact condition for Pass
- **Failure indicators** — what a Fail looks like
- ✅ Good Example 1 & 2 — passing scenarios
- ❌ Bad Example 1 & 2 — failing scenarios with corrective action

---

## BRZ-001 — Source File / Connection Availability

### What is being tested
Source file exists, is accessible, and is readable before ingestion starts.

### Why it matters
A missing or locked file causes silent pipeline failures. Without this check, the pipeline may
load zero rows and appear successful.

### How to execute
1. Verify file path / API endpoint / database connection is reachable
2. Confirm file is not empty (size > 0 bytes)
3. Confirm file is not locked by another process

### Validation SQL
```sql
-- After Bronze load, verify row count > 0
SELECT COUNT(*) AS row_count
FROM bronze_schema.source_table_name;
-- Pass: row_count > 0
-- Fail: row_count = 0 (file was empty or unreachable)
```

### Pass Criteria
- File/connection accessible with no errors
- Row count in Bronze table > 0 after load

### Failure Indicators
- File not found at expected path
- Connection timeout or authentication failure
- Row count = 0 after load with no documented empty-load exception

---

### ✅ Good Example 1 — CSV File Available and Loaded
**Scenario:** Daily CSV drop from ERP system lands in ADLS at expected path.
**Input:** `adls://container/raw/erp_sales_order_20240101.csv` — 15,000 rows
**SQL used:**
```sql
SELECT COUNT(*) AS row_count FROM bronze.erp_sales_order;
-- Result: 15000
```
**Result:** row_count = 15,000 ✅
**Why this passes:** File present, readable, all rows loaded into Bronze.

### ✅ Good Example 2 — API Source Returns Data
**Scenario:** REST API paginated call returns 3 pages of customer records.
**Input:** API endpoint returns 300 records across 3 pages (100 per page)
**SQL used:**
```sql
SELECT COUNT(*) AS row_count FROM bronze.api_customer;
-- Result: 300
```
**Result:** row_count = 300 ✅
**Why this passes:** All pages processed, total count matches expected.

### ❌ Bad Example 1 — Empty File Loaded Silently
**Scenario:** Source file exists but is 0 bytes — upstream process failed to write data.
**What went wrong:** Pipeline ran, no error raised, Bronze table has 0 rows.
**SQL that caught it:**
```sql
SELECT COUNT(*) AS row_count FROM bronze.erp_sales_order;
-- Result: 0
```
**Suggested corrective action:** Add pre-ingestion file size check. Raise alert and halt
pipeline if file size = 0. Investigate upstream ERP export job.

### ❌ Bad Example 2 — Connection Timeout Partially Loaded
**Scenario:** API connection timed out mid-pagination, only 2 of 3 pages loaded.
**What went wrong:** 200 records loaded instead of 300. No error raised.
**SQL that caught it:**
```sql
SELECT COUNT(*) AS row_count FROM bronze.api_customer;
-- Result: 200 (expected 300)
```
**Suggested corrective action:** Implement pagination completion check. Compare total record
count from API metadata header against loaded row count. Retry on partial load.

---

## BRZ-002 — Source Row Count Reconciliation

### What is being tested
Row count in Bronze table exactly matches row count at source after load.

### Why it matters
Any discrepancy between source and Bronze means data was lost, duplicated, or truncated
during ingestion. Bronze is the system of record for raw data — it must be a perfect mirror.

### How to execute
1. Capture source row count before ingestion (file line count, API total, DB query)
2. Load Bronze table
3. Compare source count to Bronze count

### Validation SQL
```sql
-- Bronze row count
SELECT COUNT(*) AS bronze_count FROM bronze_schema.source_table_name;

-- Compare against source count (replace :source_count with captured value)
SELECT
  :source_count AS source_count,
  COUNT(*) AS bronze_count,
  :source_count - COUNT(*) AS variance
FROM bronze_schema.source_table_name;
-- Pass: variance = 0
```

### Pass Criteria
Source row count = Bronze row count. Variance = 0. Zero tolerance.

### Failure Indicators
- Bronze count < source count (rows dropped during ingestion)
- Bronze count > source count (duplicates created during ingestion)

---

### ✅ Good Example 1 — Full Load Exact Match
**Scenario:** Full load of purchase order table. Source DB query returns 50,000 rows.
**Input:** Source count = 50,000
**SQL used:**
```sql
SELECT 50000 AS source_count, COUNT(*) AS bronze_count,
  50000 - COUNT(*) AS variance
FROM bronze.erp_purchase_order;
-- Result: source_count=50000, bronze_count=50000, variance=0
```
**Result:** variance = 0 ✅

### ✅ Good Example 2 — CSV with Header Row Excluded
**Scenario:** CSV file has 10,001 lines including header. Source count = 10,000 data rows.
**Input:** File lines = 10,001, header excluded, source_count = 10,000
**SQL used:**
```sql
SELECT 10000 AS source_count, COUNT(*) AS bronze_count,
  10000 - COUNT(*) AS variance
FROM bronze.csv_inventory_item;
-- Result: variance = 0
```
**Result:** variance = 0 ✅ Header correctly excluded from load.

### ❌ Bad Example 1 — Rows Dropped Due to Encoding Error
**Scenario:** CSV has 5 rows with special characters (ñ, ü) that failed UTF-8 parsing.
**What went wrong:** 5 rows silently dropped during ingestion. variance = -5.
**SQL that caught it:**
```sql
SELECT 10000 AS source_count, COUNT(*) AS bronze_count,
  10000 - COUNT(*) AS variance
FROM bronze.csv_customer;
-- Result: variance = -5
```
**Suggested corrective action:** Check ingestion encoding settings. Set encoding to UTF-8
with error handling mode = PERMISSIVE and inspect `_corrupt_record` column for rejected rows.

### ❌ Bad Example 2 — Duplicate Records from API Retry
**Scenario:** API call failed midway, retry logic re-sent page 2, creating duplicates.
**What went wrong:** 100 records duplicated. Bronze count = 1,100, source count = 1,000.
**SQL that caught it:**
```sql
SELECT 1000 AS source_count, COUNT(*) AS bronze_count,
  1000 - COUNT(*) AS variance
FROM bronze.api_transaction;
-- Result: variance = -100 (bronze has 100 extra rows)
```
**Suggested corrective action:** Add deduplication step in ingestion layer keyed on
transaction_id before writing to Bronze. Review API retry logic for idempotency.

---

## BRZ-003 — All Columns Ingested (No Silent Column Drop)

### What is being tested
Every column from the source is present in the Bronze table. No columns silently dropped.

### Why it matters
Missing columns in Bronze cannot be recovered downstream. Silver and Gold will produce
incorrect results or fail entirely if upstream columns are absent.

### How to execute
1. Get source column list (DDL, file header, API schema, ERP field list)
2. Run DESCRIBE on Bronze table
3. Compare column lists

### Validation SQL
```sql
-- List all columns in Bronze table
DESCRIBE bronze_schema.source_table_name;

-- Count columns
SELECT COUNT(*) AS column_count
FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND table_schema = 'bronze_schema'
  AND table_name = 'source_table_name';
-- Pass: column_count = expected_source_column_count
```

### Pass Criteria
Bronze column count = source column count. All column names match source exactly.

### Failure Indicators
- Bronze column count < source column count
- Column present in source but absent in Bronze
- Column name in Bronze does not match source name exactly

---

### ✅ Good Example 1 — All 22 Columns Present
**Scenario:** ERP source has 22 fields. Bronze table created with all 22 columns.
**SQL used:**
```sql
SELECT COUNT(*) AS column_count
FROM information_schema.columns
WHERE table_catalog = 'prod_catalog'
  AND table_schema = 'bronze'
  AND table_name = 'erp_service_order';
-- Result: 22
```
**Result:** column_count = 22 ✅

### ✅ Good Example 2 — Column Names Match Source Exactly
**Scenario:** Source CSV has column `CustomerID` — Bronze preserves it as `CustomerID`.
**SQL used:**
```sql
DESCRIBE prod_bronze.csv_customer;
-- CustomerID is present with correct name
```
**Result:** Column name preserved exactly ✅

### ❌ Bad Example 1 — Column Dropped During Schema Inference
**Scenario:** Spark schema inference skipped a column with all-NULL values in sample.
**What went wrong:** Column `discount_code` absent from Bronze — had nulls in first 100 rows
sampled for schema inference.
**SQL that caught it:**
```sql
SELECT COUNT(*) AS column_count
FROM information_schema.columns
WHERE table_catalog = 'prod_catalog'
  AND table_schema = 'bronze'
  AND table_name = 'csv_order';
-- Result: 14 (expected 15)
```
**Suggested corrective action:** Define schema explicitly in ingestion notebook. Never rely
on schema inference for production pipelines. Add column count assertion as pre-load check.

### ❌ Bad Example 2 — Column Name Mismatch (Renamed During Load)
**Scenario:** Source column is `Order_Date`. Ingestion code renamed it to `order_date`.
**What went wrong:** Bronze is supposed to mirror source exactly. Transformation applied.
**SQL that caught it:**
```sql
DESCRIBE prod_bronze.erp_purchase_order;
-- Shows 'order_date' — source has 'Order_Date'
```
**Suggested corrective action:** Bronze must preserve source column names exactly. Remove
any column renaming from Bronze ingestion notebook. Apply naming transformations in Silver only.

---

## BRZ-004 — No Transformations Applied (Raw Data Preserved)

### What is being tested
Bronze data is an exact copy of source — no transformations, type conversions, filtering,
or business logic applied.

### Why it matters
Bronze is the audit trail and recovery point. Any transformation in Bronze makes it
impossible to replay source data accurately or debug downstream issues.

### How to execute
1. Sample rows from source
2. Compare to same rows in Bronze
3. Verify exact match including NULLs, special characters, raw codes

### Validation SQL
```sql
-- All columns should be STRING type in Bronze
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND table_schema = 'bronze_schema'
  AND table_name = 'source_table_name'
  AND data_type != 'STRING';
-- Pass: 0 rows returned (all columns are STRING)
```

### Pass Criteria
Zero rows returned — all columns are STRING type. No numeric, date, or boolean types in Bronze
unless source system natively provides typed schema (e.g., Parquet/Delta sources).

### Failure Indicators
- DATE, TIMESTAMP, INT, DECIMAL, BOOLEAN columns present in Bronze for CSV/JSON/API sources
- Filtered rows (WHERE clauses in ingestion logic)
- Derived columns added during ingestion

---

### ✅ Good Example 1 — All STRING Types for CSV Source
**Scenario:** CSV ingestion preserves all columns as STRING including date and numeric fields.
**SQL used:**
```sql
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_catalog = 'prod_catalog'
  AND table_schema = 'bronze'
  AND table_name = 'csv_sales_order'
  AND data_type != 'STRING';
-- Result: 0 rows
```
**Result:** 0 rows ✅ All columns are STRING.

### ✅ Good Example 2 — Raw Codes Preserved Without Lookup
**Scenario:** Source has status code '01', '02', '03'. Bronze preserves raw codes, no lookup.
**SQL used:**
```sql
SELECT DISTINCT status_code FROM prod_bronze.erp_order_status;
-- Result: '01', '02', '03' (raw codes, not descriptions)
```
**Result:** Raw codes preserved ✅

### ❌ Bad Example 1 — Date Columns Cast to DATE in Bronze
**Scenario:** Ingestion notebook cast `order_date` STRING to DATE type in Bronze.
**What went wrong:** Bronze no longer mirrors source. Invalid dates silently become NULL.
**SQL that caught it:**
```sql
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_catalog = 'prod_catalog'
  AND table_schema = 'bronze'
  AND table_name = 'csv_sales_order'
  AND data_type != 'STRING';
-- Result: order_date | date
```
**Suggested corrective action:** Remove CAST from Bronze ingestion notebook. Apply type
conversion in Silver layer only. Reload Bronze from source file.

### ❌ Bad Example 2 — Rows Filtered in Bronze Ingestion
**Scenario:** Ingestion notebook had `WHERE status != 'CANCELLED'` filtering out cancelled orders.
**What went wrong:** Bronze is missing 2,000 cancelled order rows. Irreversible data loss.
**SQL that caught it:**
```sql
SELECT 52000 AS source_count, COUNT(*) AS bronze_count,
  52000 - COUNT(*) AS variance
FROM prod_bronze.erp_sales_order;
-- Result: variance = -2000
```
**Suggested corrective action:** Remove all WHERE filters from Bronze ingestion. Bronze must
contain 100% of source rows including cancelled, deleted, and invalid records. Reload from source.

---

## BRZ-005 — Audit Columns Populated

### What is being tested
All required audit columns are present and populated on every row in Bronze.

### Why it matters
Audit columns enable lineage tracking, CDC processing, debugging, and reprocessing. Missing
audit columns break downstream Silver ingestion logic.

### How to execute
1. Verify audit columns exist (DESCRIBE)
2. Verify no NULLs in audit columns
3. Verify values are sensible (timestamps not in future, batch_id not blank)

### Validation SQL
```sql
-- Check audit columns exist and are non-null
SELECT
  COUNT(*) AS total_rows,
  COUNT(ingestion_timestamp) AS has_ingestion_timestamp,
  COUNT(source_file_name) AS has_source_file_name,
  COUNT(batch_id) AS has_batch_id
FROM bronze_schema.source_table_name;
-- Pass: all counts equal total_rows

-- Check for future timestamps
SELECT COUNT(*) AS future_timestamp_count
FROM bronze_schema.source_table_name
WHERE ingestion_timestamp > CURRENT_TIMESTAMP();
-- Pass: 0
```

### Pass Criteria
All audit columns non-null on every row. ingestion_timestamp ≤ current time. batch_id populated.

### Failure Indicators
- Any audit column contains NULLs
- ingestion_timestamp in the future
- batch_id is blank or identical across different load runs

---

### ✅ Good Example 1 — All Audit Columns Populated
**Scenario:** Full load with all audit columns correctly populated.
**SQL used:**
```sql
SELECT COUNT(*) AS total, COUNT(ingestion_timestamp) AS has_ts,
  COUNT(source_file_name) AS has_file, COUNT(batch_id) AS has_batch
FROM prod_bronze.csv_inventory;
-- Result: total=10000, has_ts=10000, has_file=10000, has_batch=10000
```
**Result:** All counts equal ✅

### ✅ Good Example 2 — batch_id Unique Per Run
**Scenario:** Two separate load runs have different batch_id values.
**SQL used:**
```sql
SELECT DISTINCT batch_id FROM prod_bronze.csv_inventory;
-- Result: 'BATCH_20240101_001', 'BATCH_20240102_001'
```
**Result:** Unique batch IDs per run ✅

### ❌ Bad Example 1 — ingestion_timestamp is NULL
**Scenario:** Audit column defined in schema but value not set in ingestion notebook.
**SQL that caught it:**
```sql
SELECT COUNT(*) AS null_ts_count
FROM prod_bronze.erp_customer
WHERE ingestion_timestamp IS NULL;
-- Result: 5000 (all rows have NULL timestamp)
```
**Suggested corrective action:** Add `current_timestamp() AS ingestion_timestamp` to the
SELECT in the ingestion notebook. Re-run ingestion for affected batch.

### ❌ Bad Example 2 — batch_id Same Across All Runs
**Scenario:** batch_id hardcoded as 'LOAD_001' instead of dynamically generated.
**SQL that caught it:**
```sql
SELECT DISTINCT batch_id FROM prod_bronze.erp_invoice;
-- Result: 'LOAD_001' only — same across 30 days of loads
```
**Suggested corrective action:** Generate batch_id dynamically using
`date_format(current_timestamp(), 'yyyyMMdd_HHmmss')` or a UUID. Never hardcode batch_id.

---

## BRZ-006 — Source Type Specific Validations

### CSV / Flat File
```sql
-- Check for BOM character in first column name (indicates UTF-8 BOM encoding issue)
DESCRIBE bronze_schema.csv_table_name;
-- Pass: No column name starts with invisible BOM character (ï»¿)

-- Check for rows with wrong column count (delimiter issues)
SELECT COUNT(*) AS malformed_rows
FROM bronze_schema.csv_table_name
WHERE _corrupt_record IS NOT NULL;
-- Pass: 0
```

### JSON Source
```sql
-- Check for truncated / corrupt JSON records
SELECT COUNT(*) AS corrupt_count
FROM bronze_schema.json_table_name
WHERE _corrupt_record IS NOT NULL;
-- Pass: 0

-- Check nested fields detected correctly
DESCRIBE bronze_schema.json_table_name;
-- Pass: nested fields show as STRUCT or ARRAY types
```

### API Source
```sql
-- Check for duplicate records from retry logic
SELECT api_record_id, COUNT(*) AS occurrences
FROM bronze_schema.api_table_name
GROUP BY api_record_id
HAVING COUNT(*) > 1;
-- Pass: 0 rows
```

### Parquet Source
```sql
-- Check partition columns present
DESCRIBE EXTENDED bronze_schema.parquet_table_name;
-- Pass: expected partition columns listed under 'Partition Information'

-- Check for schema mismatch (column count)
SELECT COUNT(*) AS column_count
FROM information_schema.columns
WHERE table_catalog = '<catalog>'
  AND table_schema = 'bronze_schema'
  AND table_name = 'parquet_table_name';
-- Pass: matches source Parquet schema column count
```

### ERP Source (SAP / Oracle)
```sql
-- Check row cap not hit (ERP extracts often have default row limits)
SELECT COUNT(*) AS bronze_count FROM bronze_schema.erp_table_name;
-- Pass: count does not equal a suspiciously round number (10000, 50000, 100000)
-- that would indicate a row cap was hit

-- Check watermark column for incremental extract
SELECT MAX(last_modified_date) AS max_watermark
FROM bronze_schema.erp_table_name;
-- Pass: max_watermark matches expected extract window end
```

---

## Exit Gate Checklist
Before Silver work begins, confirm all of the following are completed:

- [ ] Source row count = Bronze row count (variance = 0)
- [ ] All source columns present in Bronze
- [ ] All columns are correct type (STRING for CSV/JSON/API; source types for Parquet/Delta)
- [ ] No transformations applied — raw data preserved
- [ ] Audit columns populated on all rows
- [ ] Object naming verified — table name matches source + source prefix
- [ ] Empty load check passed — no zero-row silent loads
- [ ] Source type specific checks passed
- [ ] Schema documented and baselined
- [ ] Exit gate completed: _________________ Date: _____________
