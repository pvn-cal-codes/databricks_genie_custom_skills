# Bronze Layer Checks

Bronze should preserve raw source data with minimal transformation — it is the system of record
for what arrived, exactly as it arrived. Every check here protects that single goal from a
different angle: nothing missed, nothing duplicated, nothing silently altered.

## Table of Contents

- [BRZ-001 — Source Completeness & Duplicate Prevention](#brz-001--source-completeness--duplicate-prevention)
- [BRZ-002 — Metadata & Audit Column Capture](#brz-002--metadata--audit-column-capture)
- [BRZ-003 — Schema Evolution & Corrupt Record Handling](#brz-003--schema-evolution--corrupt-record-handling)
- [BRZ-004 — Raw Fidelity / Minimal Transformation](#brz-004--raw-fidelity--minimal-transformation)
- [Rule Recap](#rule-recap)

---

## BRZ-001 — Source Completeness & Duplicate Prevention

**What This Rule Checks:** No missed source files, records, or events; duplicate file ingestion
prevented.

**Why It Matters:** A silently missed file produces no error — the pipeline just runs with less
data than it should have, indistinguishable from a legitimately quiet day; an accidentally
re-ingested file duplicates every row it contains, with the same silence.

**How to Detect — Primary:** Check whether ingestion tracks which files/records have already
been processed — a manifest, a checkpoint, or platform-native file tracking — rather than
assuming every run sees a clean, single set of new files. Check whether a retry after partial
failure resumes from where it stopped or restarts the whole batch.

**How to Detect — Optional Confirmation:** Comparing an expected file/record count (from a
source-system manifest) against the actually-ingested count is a reasonable secondary
confirmation, not the primary check.

**Compliant Pattern:** A processed-files manifest or checkpoint exists and is consulted before
ingesting. Platform-native file tracking (Auto Loader, `COPY INTO`) is used where available. A
retry resumes from the last success point.

**Violation Indicators:** No tracking of which files have been processed · a rerun re-reads and
re-ingests already-processed files · missing data looks identical to a legitimately quiet day.

### ✅ Compliant Patterns

**1. Platform-native file tracking prevents reprocessing**

```sql
COPY INTO bronze.erp_sales_order
FROM '/mnt/raw/erp/'
FILEFORMAT = CSV
FORMAT_OPTIONS ('header' = 'true');
-- COPY INTO tracks which files have already been loaded; re-running on the same files is a no-op
```

```python
(spark.readStream.format("cloudFiles")
    .option("cloudFiles.format", "csv")
    .option("cloudFiles.schemaLocation", "/mnt/checkpoints/erp_schema")
    .load("/mnt/raw/erp/")
    .writeStream.format("delta")
    .option("checkpointLocation", "/mnt/checkpoints/erp_ingest")
    .table("bronze.erp_sales_order"))
# Auto Loader's checkpoint tracks exactly which files have been ingested
```

*Why good:* Both mechanisms maintain their own record of which files have already been loaded,
so a rerun — intentional or accidental — doesn't reprocess them. **Transferable pattern:**
file-level idempotency requires the ingestion mechanism itself to remember what it's already
seen, whether that memory is `COPY INTO`'s internal state or a streaming checkpoint.

**2. Explicit manifest check before ingesting**

```sql
SELECT file_name FROM raw_files_listing
WHERE file_name NOT IN (SELECT file_name FROM ops.processed_files_log);
-- only unprocessed files get loaded; the log is updated after each successful load
```

```python
all_files = set(dbutils.fs.ls("/mnt/raw/erp/"))
processed = set(spark.table("ops.processed_files_log").select("file_name").rdd.flatMap(lambda x: x).collect())
new_files = [f for f in all_files if f.name not in processed]
```

*Why good:* New files are identified explicitly against a log of what's already been processed,
rather than assuming the source directory only ever contains new files. **Transferable
pattern:** an explicit "what have I already seen" check, kept current after every successful
load, is the general version of file-level idempotency — with or without a platform-native
feature.

**3. Expected-vs-actual count check catches a silent miss**

```sql
SELECT COUNT(*) AS bronze_count FROM bronze.erp_sales_order WHERE batch_id = :current_batch;
-- compared against a captured expected count from the source system before ingestion began
```

```python
expected_count = get_source_record_count()  # captured before ingestion starts
actual_count = spark.table("bronze.erp_sales_order").filter(F.col("batch_id") == current_batch).count()
assert actual_count == expected_count, f"Expected {expected_count}, got {actual_count}"
```

*Why good:* A discrepancy between expected and actual surfaces immediately, rather than silently
passing as a normal but smaller-than-usual load. **Transferable pattern:** capturing an expected
volume before ingestion and verifying it after is the most direct way to catch a missed file or
partial read.

### ❌ Violation Patterns

**1. No tracking — every run reads the whole directory**

```sql
CREATE OR REPLACE TABLE bronze.erp_sales_order AS
SELECT * FROM read_files('/mnt/raw/erp/', format => 'csv');
-- every run reads every file, with no record of what's already been loaded
```

```python
df = spark.read.csv("/mnt/raw/erp/")
df.write.mode("append").saveAsTable("bronze.erp_sales_order")
# rerunning this job re-reads and re-appends every file already in the directory
```

*Why bad:* If this job runs twice — to recover from a failure, or by accident — every file gets
ingested twice, duplicating the entire load. **Transferable pattern:** reading an entire
directory with no tracking of what's already processed is unsafe the moment a rerun becomes
possible.

**2. Missing data is indistinguishable from a quiet day**

```sql
INSERT INTO bronze.erp_sales_order SELECT * FROM read_files('/mnt/raw/erp/new/', format => 'csv');
-- if no new files exist, the job has nothing to insert and exits "successfully"
```

```python
files = dbutils.fs.ls("/mnt/raw/erp/new/")
if files:
    process(files)
# if files is empty, the job exits SUCCESS — identical to a legitimately quiet day
```

*Why bad:* A genuinely missing file (an upstream export that failed silently) looks exactly like
a day with no new data — there's no way to tell the two apart from this job's own output.
**Transferable pattern:** "ran successfully with zero new files" needs to be distinguishable from
"ran successfully because there was nothing to do," usually via a minimum-expected-count or
upstream heartbeat check.

**3. Retry restarts the whole batch instead of resuming**

```sql
-- job fails after loading 8 of 10 files; on retry, it re-reads and re-inserts all 10,
-- including the 8 that already succeeded
INSERT INTO bronze.erp_sales_order SELECT * FROM read_files('/mnt/raw/erp/', format => 'csv');
```

```python
for file in get_all_files("/mnt/raw/erp/"):
    process_file(file)  # if this loop fails partway and is retried, it restarts from file 1
```

*Why bad:* A retry after a partial failure duplicates everything that succeeded before the
failure point, rather than resuming from where it actually stopped. **Transferable pattern:** any
retry mechanism needs to know what already succeeded — the file-level version of GEN-002's
"retry logic does not corrupt the target table."

**Recommendation Templates:**
- No tracking → "Add file-level tracking (checkpoint, `COPY INTO`, or a processed-files log) so
  already-ingested files aren't reprocessed."
- Missing-vs-quiet ambiguity → "Add a minimum-expected-file-count or heartbeat check so a missing
  file doesn't look identical to an empty day."
- Retry duplication → "Make the retry resume from the last successful file/checkpoint, not
  restart the full batch."

**Default Severity:** Critical, uniform — both missing and duplicated source data are silent
failures with no natural detection point downstream.

**See Also:** GEN-002 (idempotency generally) · BRZ-002 (the metadata that makes "what's been
processed" traceable)

---

## BRZ-002 — Metadata & Audit Column Capture

**What This Rule Checks:** File/event metadata captured — `source_file_name`, `source_system`,
`ingestion_timestamp`, `batch_id`, `record_hash`, `raw_payload`.

**Why It Matters:** Without these columns, there's no way to trace which file, system, or run
produced any given row in Bronze — every downstream investigation has to start from nothing.

**How to Detect — Primary:** Check whether each recommended metadata column is actually present
and populated on every row, not just some of them. Check whether a content hash (`record_hash`)
exists to support cheap change detection downstream. Check whether the original unparsed payload
is retained for semi-structured sources.

**How to Detect — Optional Confirmation:** `DESCRIBE EXTENDED` or a null-count query against
each metadata column on the live table confirms population — useful as a spot-check.

**Compliant Pattern:** All six recommended metadata columns populated at ingestion time, on
every row, for every source type.

**Violation Indicators:** Some or all metadata columns absent · raw payload discarded
immediately after parsing for semi-structured sources. *(Maps to Red Flag #4.)*

### ✅ Compliant Patterns

**1. Full metadata column set populated at ingestion**

```sql
CREATE OR REPLACE TABLE bronze.erp_sales_order AS
SELECT *,
  'erp_sales_order_20240115.csv' AS source_file_name,
  'ERP' AS source_system,
  CURRENT_TIMESTAMP() AS ingestion_timestamp,
  'BATCH_20240115_001' AS batch_id
FROM read_files('/mnt/raw/erp/erp_sales_order_20240115.csv', format => 'csv');
```

```python
df = (spark.read.csv(file_path)
        .withColumn("source_file_name", F.lit(file_path.split("/")[-1]))
        .withColumn("source_system", F.lit("ERP"))
        .withColumn("ingestion_timestamp", F.current_timestamp())
        .withColumn("batch_id", F.lit(batch_id)))
```

*Why good:* Every row can be traced back to exactly which file, system, run, and moment produced
it. **Transferable pattern:** metadata columns populated at the point of ingestion, not added
later, guarantee every row carries its own provenance regardless of which engine wrote it.

**2. `record_hash` captured for downstream change detection**

```sql
SELECT *, sha2(concat_ws('|', col1, col2, col3), 256) AS record_hash
FROM staging.raw_extract;
```

```python
df = df.withColumn("record_hash", F.sha2(F.concat_ws("|", "col1", "col2", "col3"), 256))
```

*Why good:* A stable hash of the row's content lets downstream layers detect whether a record
actually changed without comparing every column individually. **Transferable pattern:**
computing a content hash once, at Bronze, makes every later change-detection step cheaper and
more consistent.

**3. `raw_payload` preserved alongside parsed columns**

```sql
CREATE OR REPLACE TABLE bronze.api_customer AS
SELECT customer_id, customer_name, raw_response AS raw_payload
FROM read_files('/mnt/raw/api/', format => 'json');
```

```python
df = (spark.read.json(path)
        .withColumn("raw_payload", F.col("_raw_json_string")))  # original payload retained verbatim
```

*Why good:* If a parsing assumption turns out wrong later, the original payload is still there to
re-derive from — nothing about the source is lost to the parsing step. **Transferable pattern:**
keeping the raw, unparsed payload alongside extracted fields is cheap insurance against a
parsing mistake discovered after the fact.

### ❌ Violation Patterns

**1. No metadata columns at all**

```sql
CREATE OR REPLACE TABLE bronze.erp_sales_order AS
SELECT * FROM read_files('/mnt/raw/erp/', format => 'csv');
```

```python
df = spark.read.csv("/mnt/raw/erp/")
df.write.saveAsTable("bronze.erp_sales_order")
```

*Why bad:* There's no way to tell, after the fact, which file or run produced any given row.
**Transferable pattern:** omitting metadata columns is the permanent loss of row-level
provenance — the Bronze-layer instance of GEN-005's broader audit-column gap.

**2. Partial metadata — one column populated, the rest absent**

```sql
SELECT *, CURRENT_TIMESTAMP() AS ingestion_timestamp
FROM read_files('/mnt/raw/erp/', format => 'csv');
-- only one of six recommended metadata columns is present
```

```python
df = spark.read.csv(path).withColumn("ingestion_timestamp", F.current_timestamp())
# source_file_name, source_system, batch_id, record_hash all absent
```

*Why bad:* Knowing *when* a row was ingested without knowing *from which file* or *which run*
still leaves most investigation questions unanswerable. **Transferable pattern:** partial
metadata capture creates a false sense of traceability — the gap only becomes visible the first
time someone actually needs the missing column.

**3. Raw payload discarded immediately after parsing**

```sql
CREATE OR REPLACE TABLE bronze.api_customer AS
SELECT customer_id, customer_name FROM read_files('/mnt/raw/api/', format => 'json');
-- the original JSON response is never stored anywhere
```

```python
df = spark.read.json(path).select("customer_id", "customer_name")
# the raw response object is discarded the moment it's parsed
```

*Why bad:* If a parsing assumption is later found wrong, there's no original payload left to
re-derive from — the source data is gone. **Transferable pattern:** discarding the raw form the
moment it's parsed is the inverse of Compliant Pattern 3 — recoverable only until the next run
overwrites Bronze, then gone for good.

**Recommendation Templates:**
- Missing metadata → "Add [source_file_name/source_system/ingestion_timestamp/batch_id] to this
  Bronze write — currently no row-level provenance exists."
- Partial metadata → "Complete the metadata column set — [specific missing columns] are absent,
  limiting traceability."
- Discarded raw payload → "Retain the original raw payload alongside parsed columns, in case a
  parsing assumption needs revisiting later."

**Default Severity:** High, uniform — matches Red Flag #4's anchor directly.

**See Also:** GEN-005 (the general audit-column principle, of which this is the Bronze-specific
instance) · BRZ-001 (file tracking, which these same metadata columns make traceable)

---

## BRZ-003 — Schema Evolution & Corrupt Record Handling

**What This Rule Checks:** New or changed source columns don't break the load; corrupt records
are stored, logged, or quarantined rather than silently dropped.

**Why It Matters:** A pipeline that fails outright on one malformed row turns a small, localized
data issue into a full outage; one that silently drops bad rows or unrecognized columns turns
that same issue into invisible, permanent data loss. Neither extreme is acceptable.

**How to Detect — Primary:** Check the parse mode used for the source format — does it fail the
entire load on one bad row, silently drop bad rows, or capture them for review? Check whether
incoming schema is compared against the current Bronze table's schema before write, and whether
a new or missing column is surfaced rather than silently absorbed or silently excluded.

**How to Detect — Optional Confirmation:** None — parse-mode choice and schema-comparison logic
are both directly visible in the ingestion code.

**Compliant Pattern:** A permissive parse mode that captures corrupt records to a quarantine
location, paired with a count. Schema changes are either deliberately absorbed (with
`mergeSchema` used intentionally, not by default) or explicitly flagged for review.

**Violation Indicators:** Fail-fast parse mode that aborts an entire load over one bad row ·
silent-drop parse mode with no count or quarantine · a new source column silently excluded by an
explicit, unmonitored column list.

### ✅ Compliant Patterns

**1. Deliberate schema evolution for additive source changes**

```sql
COPY INTO bronze.erp_customer
FROM '/mnt/raw/erp/'
FILEFORMAT = CSV
COPY_OPTIONS ('mergeSchema' = 'true');
-- a new column appearing in the source CSV is added to Bronze automatically
```

```python
(df.write.format("delta")
   .option("mergeSchema", "true")
   .mode("append")
   .saveAsTable("bronze.erp_customer"))
```

*Why good:* A new source column is absorbed without the job failing, and this is a deliberate
Bronze-layer policy — Bronze should accept additive schema changes, since dropping them would
violate raw fidelity. **Transferable pattern:** schema evolution handling is a deliberate
decision, expressible the same way in either API.

**2. Corrupt records captured via a permissive parse mode**

```sql
CREATE OR REPLACE TABLE bronze.csv_orders AS
SELECT * FROM read_files('/mnt/raw/orders/', format => 'csv', mode => 'PERMISSIVE');
-- malformed rows land in _corrupt_record rather than being silently skipped
```

```python
df = spark.read.option("mode", "PERMISSIVE").option("columnNameOfCorruptRecord", "_corrupt_record").csv(path)
corrupt = df.filter(F.col("_corrupt_record").isNotNull())
corrupt.write.format("delta").mode("append").saveAsTable("quarantine.csv_orders_corrupt")
```

*Why good:* Malformed rows are captured and visible for investigation, rather than vanishing as
if they never existed. **Transferable pattern:** a permissive parse mode that surfaces corrupt
records to an inspectable location turns an invisible loss into a visible, fixable one.

**3. Schema baseline comparison run explicitly before accepting a load**

```sql
SELECT column_name FROM information_schema.columns WHERE table_name = 'erp_customer_staging'
EXCEPT
SELECT column_name FROM information_schema.columns WHERE table_name = 'erp_customer';
-- any result here is a new column, surfaced for review before being silently absorbed
```

```python
new_cols = set(staging_df.columns) - set(spark.table("bronze.erp_customer").columns)
if new_cols:
    alert_team(f"New columns detected: {new_cols}")
```

*Why good:* A schema change is surfaced for human awareness even when the load mechanism itself
would handle it automatically. **Transferable pattern:** comparing incoming schema against the
current baseline before write keeps drift a known event rather than a silent one.

### ❌ Violation Patterns

**1. Fail-fast mode aborts the entire load over one bad row**

```sql
CREATE OR REPLACE TABLE bronze.csv_orders AS
SELECT * FROM read_files('/mnt/raw/orders/', format => 'csv', mode => 'FAILFAST');
-- one malformed row anywhere in the file fails the entire load
```

```python
df = spark.read.option("mode", "FAILFAST").csv(path)
# a single bad row anywhere in a 500,000-row file kills the whole job
```

*Why bad:* One bad row blocks every good row in the same file from loading at all, turning a
localized data issue into a full outage. **Transferable pattern:** a parse mode that fails the
whole batch on any single malformed record trades a small, fixable problem for a complete and
disruptive one.

**2. Corrupt records silently dropped with no trace**

```sql
CREATE OR REPLACE TABLE bronze.csv_orders AS
SELECT * FROM read_files('/mnt/raw/orders/', format => 'csv', mode => 'DROPMALFORMED');
-- malformed rows are discarded with no trace, no count, no quarantine
```

```python
df = spark.read.option("mode", "DROPMALFORMED").csv(path)
# rows that fail to parse simply disappear, with no count or log of how many
```

*Why bad:* There's no way to know how many rows were lost, or that any were lost at all — Bronze
quietly contains less data than the source had. **Transferable pattern:** a silent-drop parse
mode is the file-format-level version of GEN-004's "duplicates silently dropped with no count
captured" — same blind spot, different cause.

**3. New source column silently excluded by an unmonitored column list**

```sql
INSERT INTO bronze.erp_customer (customer_id, name, email)
SELECT customer_id, name, email FROM staging.erp_customer_raw;
-- staging now has a new "loyalty_tier" column, which this explicit list silently excludes
```

```python
df = spark.table("staging.erp_customer_raw").select("customer_id", "name", "email")
# the new loyalty_tier column exists upstream but is never selected, never noticed
```

*Why bad:* A new source field exists and is simply never captured — Bronze is no longer a true
mirror of source, and nobody decided that deliberately. **Transferable pattern:** an explicit,
unmonitored column list silently filters out anything new at the source — the opposite failure
of Violation Pattern 1, same root cause: no schema-change detection in place.

**Recommendation Templates:**
- Fail-fast on schema change → "Switch from a fail-on-change parse mode to one that absorbs or
  quarantines the change, paired with an explicit alert."
- Silent corrupt-record drop → "Switch from DROPMALFORMED/silent-drop to PERMISSIVE mode with
  corrupt records captured to quarantine."
- Unmonitored column list → "Add a schema-comparison check before ingestion so a new source
  column is surfaced, not silently excluded."

**Default Severity:**

| Facet | Severity | Basis |
|---|---|---|
| Schema evolution breaking the load | High | A visible, disruptive failure — detectable immediately, not silent |
| Corrupt records silently dropped | Critical | Silent data loss, same tier as GEN-004's equivalent |

**See Also:** BRZ-004 (raw fidelity — schema handling must stay consistent with "don't transform
or drop columns without traceability") · CDC-004 (the same schema-drift concern, happening
continuously mid-stream rather than at a single load boundary)

---

## BRZ-004 — Raw Fidelity / Minimal Transformation

**What This Rule Checks:** No heavy business transformations, no over-cleaning, no dropping
source columns without traceability, no premature business filters — source must be
reconstructable from Bronze.

**Why It Matters:** Bronze is the only layer that can serve as ground truth if something
downstream is later found to be wrong. Any cleaning, casting, dropping, or filtering applied at
Bronze is a decision made on behalf of every future consumer, and it's effectively irreversible
once the source extraction window has passed.

**How to Detect — Primary:** Check whether any `CAST`, cleaning function, or business-rule
`WHERE` clause appears in the Bronze write path. Check whether the Bronze column list is
narrower than the source's, and if so, whether that's documented as a deliberate decision.

**How to Detect — Optional Confirmation:** Comparing Bronze's column list and a sample of raw
values against the original source extract is a reasonable confirmation of fidelity — secondary,
not primary.

**Compliant Pattern:** Bronze captures the full source width and the exact raw values, with all
casting, cleaning, and business filtering deferred to Silver or later.

**Violation Indicators:** `CAST`/cleaning functions present in Bronze ingestion logic · a
narrower column list than source with no documentation of why · a business-condition `WHERE`
clause anywhere in the Bronze write path.

### ✅ Compliant Patterns

**1. Source preserved as-is, no casting or cleaning**

```sql
CREATE OR REPLACE TABLE bronze.erp_customer AS
SELECT * FROM read_files('/mnt/raw/erp/', format => 'csv');
-- no casting, no filtering, no cleaning — exact mirror of source, even malformed-looking values
```

```python
df = spark.read.option("header", True).csv(path)  # all columns land as string, no transformation
df.write.format("delta").mode("overwrite").saveAsTable("bronze.erp_customer")
```

*Why good:* Bronze is an exact, reconstructable mirror of the source — any cleaning decision made
in Silver can be revisited without re-extracting from the original source system.
**Transferable pattern:** Bronze's only job is faithful capture; any transformation logic
belongs downstream, regardless of which engine wrote the Bronze table.

**2. Unused columns still captured, not dropped**

```sql
CREATE OR REPLACE TABLE bronze.erp_customer AS
SELECT customer_id, name, email, legacy_fax_number, internal_notes
FROM read_files('/mnt/raw/erp/', format => 'csv');
-- legacy_fax_number and internal_notes aren't used by anything today, but are still captured
```

```python
df = spark.read.csv(path)  # .select() is never used to narrow columns at Bronze
df.write.saveAsTable("bronze.erp_customer")
```

*Why good:* A column that looks unused today might matter later, and dropping it at Bronze means
it's gone forever, not just unused. **Transferable pattern:** column-dropping decisions belong
downstream of Bronze, where they're documented and reversible.

**3. No business filter applied, even for records that look like exceptions**

```sql
CREATE OR REPLACE TABLE bronze.policy AS
SELECT * FROM read_files('/mnt/raw/policy/', format => 'csv');
-- includes cancelled, expired, and draft policies — no WHERE clause at all
```

```python
df = spark.read.csv(path)  # no .filter() of any kind applied before writing to Bronze
df.write.saveAsTable("bronze.policy")
```

*Why good:* Whether cancelled policies matter for a given downstream use case is a Silver/Gold
decision, not something Bronze should pre-decide for every possible future consumer.
**Transferable pattern:** any `WHERE` clause encoding a business rule at Bronze prevents some
future use case from ever having access to the excluded rows again.

### ❌ Violation Patterns

**1. Type casting and cleaning applied during Bronze ingestion**

```sql
CREATE OR REPLACE TABLE bronze.erp_sales_order AS
SELECT order_id, CAST(order_date AS DATE) AS order_date, TRIM(customer_name) AS customer_name
FROM read_files('/mnt/raw/erp/', format => 'csv');
```

```python
df = (spark.read.csv(path)
        .withColumn("order_date", F.to_date("order_date"))
        .withColumn("customer_name", F.trim("customer_name")))
```

*Why bad:* An invalid date string that would have been visible as a malformed value is now
silently cast to NULL, and the original raw value is gone — Bronze no longer mirrors source.
**Transferable pattern:** any casting or cleaning function at Bronze destroys the ability to
tell "this was always NULL" from "this failed to parse," and Bronze is the last layer where that
distinction is still visible.

**2. A column dropped with no record it ever existed**

```sql
CREATE OR REPLACE TABLE bronze.erp_customer AS
SELECT customer_id, name, email
FROM read_files('/mnt/raw/erp/', format => 'csv');
-- the source also has internal_notes and legacy_fax_number; neither is selected, and nothing
-- documents that they were dropped intentionally
```

```python
df = spark.read.csv(path).select("customer_id", "name", "email")
# two source columns are silently excluded, with no comment or log explaining the decision
```

*Why bad:* Six months from now, nobody can tell whether `internal_notes` was deliberately
excluded or simply forgotten — and either way, it's unrecoverable from Bronze. **Transferable
pattern:** dropping a column without traceability makes a Bronze layer that looks complete but
silently isn't — the inverse of Compliant Pattern 2's full-width capture.

**3. Business filter applied during Bronze ingestion**

```sql
CREATE OR REPLACE TABLE bronze.policy AS
SELECT * FROM read_files('/mnt/raw/policy/', format => 'csv')
WHERE status != 'CANCELLED';
-- cancelled policies are excluded before they ever reach Bronze
```

```python
df = spark.read.csv(path).filter(F.col("status") != "CANCELLED")
df.write.saveAsTable("bronze.policy")
```

*Why bad:* If a future report needs cancellation data — churn analysis, audit, anything — it was
never captured anywhere and can't be recovered without re-extracting from a source system that
may no longer have it. **Transferable pattern:** a `WHERE` clause at Bronze is an irreversible
decision made on behalf of every future consumer — the same root cause as Violation Pattern 2's
column-dropping, applied to rows instead of columns.

**Recommendation Templates:**
- Transformation in Bronze → "Move [casting/cleaning logic] to Silver — Bronze should preserve
  the raw value, including malformed ones, for traceability."
- Dropped column → "Either restore [column] to the Bronze select list, or document explicitly
  why it's intentionally excluded."
- Business filter in Bronze → "Remove the [status/condition] filter from Bronze ingestion —
  apply it downstream instead."

**Default Severity:** Critical, uniform — Bronze's entire purpose is to be the reconstructable
system of record; any violation here is silent and effectively permanent once the source
extraction window has passed.

**See Also:** BRZ-003 (schema evolution and corrupt-record handling, protecting the same raw-
fidelity goal from a different angle) · PY-001 (the PySpark-specific version of this same
principle, e.g., `inferSchema` misuse during Bronze reads)

---

## Rule Recap

- **BRZ-001** — Source Completeness & Duplicate Prevention
- **BRZ-002** — Metadata & Audit Column Capture
- **BRZ-003** — Schema Evolution & Corrupt Record Handling
- **BRZ-004** — Raw Fidelity / Minimal Transformation
