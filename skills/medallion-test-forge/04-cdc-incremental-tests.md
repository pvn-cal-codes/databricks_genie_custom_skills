# CDC & Incremental Load — Unit Test Cases

## Entry Gate Checklist
- [ ] CDC strategy documented (watermark / log-based / snapshot diff)
- [ ] Watermark column identified and indexed on source
- [ ] Merge/upsert key defined
- [ ] Late-arriving data window defined and documented
- [ ] Delete handling strategy confirmed (soft delete / hard delete / ignore)
- [ ] Idempotency requirement confirmed

---

## CDC-001 — Watermark Capture and Advance

### What is being tested
The watermark (last processed timestamp or ID) is correctly captured before each run
and advances correctly after each successful run.

### Why it matters
A watermark that does not advance causes the same records to be reprocessed repeatedly.
A watermark that advances too far causes records to be skipped permanently.

### Validation SQL
```sql
-- Verify watermark table/column exists and has a value
SELECT watermark_value, last_updated
FROM control_schema.pipeline_watermark
WHERE pipeline_name = 'pipeline_name';
-- Pass: watermark_value is not NULL, last_updated is recent

-- After run: verify watermark advanced to match max source value
SELECT
  (SELECT MAX(modified_timestamp) FROM bronze_schema.source_table) AS source_max,
  (SELECT watermark_value FROM control_schema.pipeline_watermark
   WHERE pipeline_name = 'pipeline_name') AS stored_watermark;
-- Pass: source_max = stored_watermark
```

---

### ✅ Good Example 1 — Watermark Advances Correctly
**Scenario:** Incremental load processes records from 2024-01-01 to 2024-01-02.
Watermark advances from '2024-01-01 00:00:00' to '2024-01-02 23:59:59'.
**SQL used:**
```sql
SELECT watermark_value FROM control.pipeline_watermark
WHERE pipeline_name = 'erp_sales_order_incremental';
-- Before: 2024-01-01 00:00:00
-- After:  2024-01-02 23:59:59
```
**Result:** Watermark advanced to max source timestamp ✅

### ✅ Good Example 2 — No Records in Window = Watermark Still Advances
**Scenario:** No new records in source for 2024-01-03. Pipeline runs successfully.
Watermark advances to end of 2024-01-03 window even with 0 records loaded.
**Result:** Watermark advances, 0 rows loaded, no error ✅

### ❌ Bad Example 1 — Watermark Not Persisted After Run
**Scenario:** Pipeline completed successfully but watermark table not updated.
Next run reprocesses all previous records.
**SQL that caught it:**
```sql
SELECT watermark_value FROM control.pipeline_watermark
WHERE pipeline_name = 'erp_invoice_incremental';
-- Result: watermark_value still = '2024-01-01' after multiple runs
```
**Suggested corrective action:** Add watermark update as final step in pipeline.
Use a MERGE/UPDATE into watermark table inside a transaction with the load.

### ❌ Bad Example 2 — Watermark Advances Beyond Source Max
**Scenario:** Watermark set to CURRENT_TIMESTAMP() at pipeline start instead of
MAX(modified_timestamp) from source — skips records modified during pipeline run.
**SQL that caught it:**
```sql
SELECT
  (SELECT MAX(modified_timestamp) FROM bronze.erp_order) AS source_max,
  (SELECT watermark_value FROM control.pipeline_watermark
   WHERE pipeline_name = 'erp_order_incremental') AS stored_watermark;
-- Result: source_max = '2024-01-02 14:30:00'
--         stored_watermark = '2024-01-02 14:45:00' (pipeline start time, too far ahead)
```
**Suggested corrective action:** Set watermark to MAX(modified_timestamp) of loaded
records, not pipeline start time.

---

## CDC-002 — New Record Detection and Load

### What is being tested
Only new records (after watermark) are loaded. No existing records reloaded.
Change count from source matches change count loaded to target.

### Validation SQL
```sql
-- Count new records in source since last watermark
SELECT COUNT(*) AS source_new_records
FROM bronze_schema.source_table
WHERE modified_timestamp > (
  SELECT watermark_value FROM control_schema.pipeline_watermark
  WHERE pipeline_name = 'pipeline_name'
);

-- Count records loaded in current batch
SELECT COUNT(*) AS batch_loaded_count
FROM target_schema.target_table
WHERE batch_id = 'current_batch_id';

-- Pass: source_new_records = batch_loaded_count
```

---

### ✅ Good Example 1 — Exact Change Count Match
**Scenario:** 500 new orders in source since watermark. 500 loaded to Silver.
**SQL used:**
```sql
SELECT 500 AS source_new, 500 AS target_loaded, 500 - 500 AS variance;
-- Result: variance = 0
```
**Result:** 0 variance ✅

### ✅ Good Example 2 — Zero New Records Handled Cleanly
**Scenario:** No new records since watermark. Pipeline runs with 0 rows loaded.
No error, no alert, watermark still advances.
**Result:** 0 rows loaded, pipeline succeeds, watermark updated ✅

### ❌ Bad Example 1 — Records Loaded from Before Watermark
**Scenario:** Watermark logic used >= instead of > — last watermark record reloaded.
**SQL that caught it:**
```sql
SELECT COUNT(*) AS duplicate_risk
FROM silver.sales_order
WHERE batch_id = 'BATCH_20240102'
  AND order_id IN (
    SELECT order_id FROM silver.sales_order
    WHERE batch_id != 'BATCH_20240102'
  );
-- Result: 1 (watermark boundary record duplicated)
```
**Suggested corrective action:** Change watermark filter from >= to >. Ensure boundary
record not double-loaded.

### ❌ Bad Example 2 — Change Count Mismatch
**Scenario:** 500 records changed in source. Only 480 loaded — 20 failed silently.
**SQL that caught it:**
```sql
SELECT 500 AS source_changes, 480 AS loaded_count, 500 - 480 AS variance;
-- Result: variance = 20
```
**Suggested corrective action:** Check pipeline error logs for rejected records.
Implement PERMISSIVE mode with _corrupt_record capture for failed rows.

---

## CDC-003 — Upsert / MERGE Logic Validation

### What is being tested
Updated records are correctly merged into the target table. Updated records replace old
values (not duplicated). New records are inserted. No data from previous version remains
incorrectly.

### Validation SQL
```sql
-- After MERGE: no duplicate records on merge key
SELECT merge_key_column, COUNT(*) AS occurrences
FROM silver_schema.target_table
GROUP BY merge_key_column
HAVING COUNT(*) > 1;
-- Pass: 0 rows (no duplicates after MERGE)

-- Updated record has new value (not old value)
-- Run after a known update
SELECT order_id, status, last_modified
FROM silver_schema.sales_order
WHERE order_id = 'KNOWN_UPDATED_ORDER_ID';
-- Pass: status = new value, last_modified = updated timestamp
```

---

### ✅ Good Example 1 — MERGE Produces No Duplicates
**Scenario:** 100 existing orders updated in source. After MERGE, each order_id appears once.
**SQL used:**
```sql
SELECT order_id, COUNT(*) FROM prod_silver.sales_order
GROUP BY order_id HAVING COUNT(*) > 1;
-- Result: 0 rows
```
**Result:** 0 duplicates ✅

### ✅ Good Example 2 — Updated Value Correctly Applied
**Scenario:** Order ORD-001 status changed from 'PENDING' to 'SHIPPED'.
**SQL used:**
```sql
SELECT order_id, status FROM prod_silver.sales_order
WHERE order_id = 'ORD-001';
-- Result: ORD-001 | SHIPPED
```
**Result:** New value applied ✅

### ❌ Bad Example 1 — MERGE Produces Duplicates (INSERT instead of UPSERT)
**Scenario:** MERGE logic had bug — updated records were INSERTed instead of UPDATEd.
**SQL that caught it:**
```sql
SELECT order_id, COUNT(*) FROM prod_silver.sales_order
GROUP BY order_id HAVING COUNT(*) > 1;
-- Result: 100 order_ids with COUNT = 2
```
**Suggested corrective action:** Review MERGE statement WHEN MATCHED clause. Ensure UPDATE
is applied on match, not INSERT. Deduplicate target table and reload.

### ❌ Bad Example 2 — Soft Delete Not Applied
**Scenario:** Source deleted record. Target still shows record as active (no is_deleted flag).
**SQL that caught it:**
```sql
SELECT COUNT(*) AS should_be_deleted
FROM prod_silver.customer
WHERE customer_id = 'CUST-DELETED-001'
  AND (is_deleted IS NULL OR is_deleted = FALSE);
-- Result: 1 (should have is_deleted = TRUE)
```
**Suggested corrective action:** Add DELETE handling to MERGE WHEN NOT MATCHED BY SOURCE
clause. Set is_deleted = TRUE and deleted_timestamp = current_timestamp().

---

## CDC-004 — Idempotency Check

### What is being tested
Re-running the same pipeline batch produces identical results — no duplicates, no
missing records.

### Why it matters
Pipelines must be safely re-runnable for failure recovery. A non-idempotent pipeline
creates duplicates on retry, corrupting all downstream data.

### Validation SQL
```sql
-- Step 1: Capture count before re-run
SELECT COUNT(*) AS count_before FROM target_schema.target_table;

-- Step 2: Re-run pipeline with same batch parameters

-- Step 3: Capture count after re-run
SELECT COUNT(*) AS count_after FROM target_schema.target_table;

-- Pass: count_before = count_after (no new rows created on re-run)

-- Also verify no duplicate keys
SELECT merge_key_column, COUNT(*) FROM target_schema.target_table
GROUP BY merge_key_column HAVING COUNT(*) > 1;
-- Pass: 0 rows
```

---

### ✅ Good Example 1 — Re-run Produces Same Row Count
**Scenario:** Pipeline re-run with same date range. Count before = count after = 50,000.
**Result:** Idempotent ✅

### ✅ Good Example 2 — Re-run with 0 Net New Records
**Scenario:** Full reload scenario. Switching from incremental to full load. Result matches
expected total count.
**Result:** Full reload count = incremental cumulative count ✅

### ❌ Bad Example 1 — Re-run Doubles Records
**Scenario:** Pipeline uses INSERT instead of MERGE. Every re-run doubles row count.
**SQL that caught it:**
```sql
-- count_before = 50000, count_after = 100000 after re-run
```
**Suggested corrective action:** Replace INSERT with MERGE keyed on business key.
Truncate and reload target table. Add idempotency test to CI/CD pipeline.

---

## Exit Gate Checklist
- [ ] Watermark captured and persists correctly
- [ ] Watermark advances to correct position after each run
- [ ] Change count: source delta = target delta
- [ ] No duplicates after MERGE
- [ ] Updated records show new values (not old)
- [ ] Delete handling verified per strategy
- [ ] Idempotency confirmed — re-run produces no duplicates
- [ ] Late-arriving data scenario tested
- [ ] Schema change scenario tested (new column handled without failure)
- [ ] Exit gate completed: _________________ Date: _____________
