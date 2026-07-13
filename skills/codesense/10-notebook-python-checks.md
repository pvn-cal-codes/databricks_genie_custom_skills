# Notebook & Python Checks

These checks apply to PySpark and Python code specifically — the patterns and pitfalls that are
Python-specific rather than general ETL concerns. PY-001 through PY-005 address code-level
patterns; PY-006 and PY-007 address notebook structure and documentation; PY-008 addresses
notebook governance and deployability, which are language-agnostic but most relevant to Python
notebooks in Databricks.

*All examples are Python only — Spark SQL equivalents are covered in their respective layer files
and in the SQL cross-cutting checks.*

## Table of Contents

- [PY-001 — Schema & Data Type Handling](#py-001--schema--data-type-handling)
- [PY-002 — Write Modes & Idempotency](#py-002--write-modes--idempotency)
- [PY-003 — Performance Patterns](#py-003--performance-patterns)
- [PY-004 — Error Handling & Code Quality](#py-004--error-handling--code-quality)
- [PY-005 — Linting & Style Conformance](#py-005--linting--style-conformance)
- [PY-006 — Notebook Cell Atomicity & Structure](#py-006--notebook-cell-atomicity--structure)
- [PY-007 — Notebook Cell-Level Documentation](#py-007--notebook-cell-level-documentation)
- [PY-008 — Notebook Governance & Deployability](#py-008--notebook-governance--deployability)
- [Rule Recap](#rule-recap)

---

## PY-001 — Schema & Data Type Handling

**What This Rule Checks:** Schema inferred lazily vs. defined explicitly; type mismatches
between DataFrame and target table schema; correct use of `StructType` / `StructField`;
risks from `inferSchema=True` and `.csv()` without schema.

**Why It Matters:** `inferSchema=True` reads the entire dataset to infer types — on a large file
this is a full extra pass, and the inferred type may be wrong (a column of mostly integers with
one string infers `StringType`), changing silently next time the data changes.

**How to Detect — Primary:** Check whether any read call uses `inferSchema=True` or omits a
schema entirely (the default for CSV is string-only, which is only correct for Bronze). Check
whether explicit `StructType` schemas are defined for any Silver or Gold writes. Check whether
type casts are applied explicitly or left to inference.

**Compliant Pattern:** Explicit schema for Silver/Gold reads. Bronze reads use string-type
inference acceptable for raw capture. Explicit `.cast()` at the standardization step.

**Violation Indicators:** `inferSchema=True` on a large production file · Silver write with
no schema enforcement.

### ✅ Compliant Patterns

**1. Explicit `StructType` schema for Silver reads**

```python
from pyspark.sql.types import StructType, StructField, StringType, DecimalType, DateType

schema = StructType([
    StructField("order_id", StringType(), nullable=False),
    StructField("order_date", DateType(), nullable=True),
    StructField("amount", DecimalType(18, 2), nullable=True),
])
df = spark.read.schema(schema).parquet("/mnt/silver/orders/")
```

*Why good:* The schema is defined once and used to read — no scan to infer, no silent type
change if source data varies. **Transferable pattern:** explicit schema on Silver/Gold reads
is a contract: any mismatch between the schema and the file produces an error immediately,
not a silently wrong type.

**2. Bronze reads string-only (acceptable for raw ingestion)**

```python
# Bronze: all columns as string — raw fidelity, consistent with BRZ-004
df = spark.read.option("header", True).csv("/mnt/raw/orders/")
# All columns land as StringType; casting happens at Silver
```

*Why good:* String-only at Bronze is the correct choice — it captures exactly what arrived
without any type inference that could fail or change. **Transferable pattern:** `inferSchema=False`
with no schema on a CSV read defaults to all strings — appropriate at Bronze, never appropriate
at Silver or Gold.

**3. Type mismatch detected before write via schema comparison**

```python
expected_types = {f.name: f.dataType for f in spark.table("silver.orders").schema.fields}
for col_name, dtype in expected_types.items():
    actual = dict(df.dtypes)[col_name]
    assert str(dtype) == actual, f"Type mismatch: {col_name} expected {dtype}, got {actual}"
```

*Why good:* Any type mismatch between the incoming DataFrame and the target table schema is
caught before the write runs. **Transferable pattern:** explicit pre-write schema comparison
catches drift between what the pipeline produces and what the target expects.

### ❌ Violation Patterns

**1. `inferSchema=True` on a large production dataset**

```python
df = spark.read.option("inferSchema", True).option("header", True).csv("/mnt/silver/orders/")
# scans the entire file to infer types; inferred type can change when data changes
```

*Why bad:* A column of `[1, 2, 3, "N/A"]` infers as `StringType` because of the one
non-numeric value — and the inference result changes silently when that row disappears.
**Transferable pattern:** `inferSchema=True` trades a schema definition now for an unpredictable
type later — it's an acceptable shortcut in interactive exploration, not in a production pipeline.

**2. Silver write with no schema enforcement**

```python
df = spark.table("bronze.orders").select("order_id", "order_date", "amount")
df.write.format("delta").mode("append").saveAsTable("silver.orders")
# no .cast(), no schema validation — types from Bronze (all strings) land in Silver as strings
```

*Why bad:* `order_date` as a string in Silver means every downstream aggregation has to cast it
independently — the same problem SLV-001 describes for type standardization. **Transferable
pattern:** `write.saveAsTable()` without a schema check inherits whatever types the DataFrame
currently has — which at Bronze is always `StringType`.

**3. Implicit coercion on write silently changes types**

```python
df = df.withColumn("amount", F.col("amount"))  # StringType from Bronze
df.write.format("delta").mode("append").saveAsTable("silver.orders")
# silver.orders.amount is DecimalType(18,2) in the table; Spark coerces string on write
# coercion succeeds for "123.45", silently fails (NULL) for "$123.45"
```

*Why bad:* Implicit coercion silently NULLs any value that can't be cast — a dollar sign or
comma in the source makes the amount disappear without an error. **Transferable pattern:**
implicit coercion on write is invisible data loss — always apply an explicit `.cast()` so any
casting failure is visible.

**Recommendation Templates:**
- `inferSchema=True` → "Replace `inferSchema=True` with an explicit `StructType` schema."
- No type enforcement at Silver → "Apply explicit `.cast()` to each typed column before writing
  to Silver."
- Implicit coercion → "Add a null-count check after any implicit write-time cast to confirm
  no values were silently NULLed."

**Default Severity:** High for implicit coercion causing silent NULLs · Medium for `inferSchema`
and missing schema enforcement (potential type instability, not immediate data loss).

**See Also:** SLV-001 (standardization — type casting belongs at Silver) · BRZ-004 (raw fidelity
— Bronze should stay string-typed)

---

## PY-002 — Write Modes & Idempotency

**What This Rule Checks:** `mode("append")` without a merge creates duplicates on rerun;
`mode("overwrite")` without `replaceWhere` overwrites the full table; MERGE preferred for
keyed upsert; write mode documented.

**Why It Matters:** The wrong write mode is the most common source of data corruption in PySpark
pipelines — and mode choices that look correct in isolation (like `overwrite`) can silently
delete unrelated partitions.

**How to Detect — Primary:** Check write mode against the pipeline's rerun behavior. `append`
is safe only if the load has external dedup protection. `overwrite` replaces the entire table
unless scoped with `replaceWhere`. MERGE is the idempotent option for keyed writes.

**Compliant Pattern:** MERGE for keyed idempotent writes. `overwrite` + `replaceWhere` for
partition-scoped rewrites. `append` only for tables that are explicitly designed as append-only
logs.

**Violation Indicators:** `mode("append")` on a table that can be rerun · `mode("overwrite")`
without `replaceWhere` that deletes entire table history.

### ✅ Compliant Patterns

**1. Delta MERGE for idempotent keyed upsert**

```python
from delta.tables import DeltaTable
target = DeltaTable.forName(spark, "silver.orders")
(target.alias("t")
    .merge(source_df.alias("s"), "t.order_id = s.order_id")
    .whenMatchedUpdateAll()
    .whenNotMatchedInsertAll()
    .execute())
```

*Why good:* MERGE is idempotent — same input produces same end state, regardless of how many
times it runs. **Transferable pattern:** any write to a target with a defined business key should
use MERGE, not append — the key is the contract.

**2. `overwrite` scoped with `replaceWhere` to the reprocessed partition only**

```python
(df.filter(F.col("load_date") == "2024-01-15")
   .write.format("delta")
   .mode("overwrite")
   .option("replaceWhere", "load_date = '2024-01-15'")
   .saveAsTable("bronze.daily_orders"))
```

*Why good:* Only the `2024-01-15` partition is replaced — all other partitions are untouched.
**Transferable pattern:** `mode("overwrite")` without `replaceWhere` is equivalent to truncating
the entire table — `replaceWhere` is always needed to scope an overwrite to a safe boundary.

**3. `append` documented as intentional for an event log**

```python
# Append-only: pipeline_run_log is a cumulative audit log, never re-keyed.
# No dedup needed — each row is a unique run event by design.
run_log_df.write.format("delta").mode("append").saveAsTable("ops.pipeline_run_log")
```

*Why good:* `append` is correct for a genuine event log where every write is a distinct event.
The comment confirms intent. **Transferable pattern:** `mode("append")` needs a comment
confirming the table is designed as append-only — without it, a reviewer can't distinguish
"intentional append log" from "forgot to use MERGE."

### ❌ Violation Patterns

**1. `mode("append")` on a rerunnable keyed table**

```python
df.write.format("delta").mode("append").saveAsTable("silver.orders")
# rerunning this job appends the same rows again
```

*Why bad:* Same failure as GEN-002 Violation 1 — in PySpark-specific terms, `mode="append"`
has no dedup protection. **Transferable pattern:** `mode("append")` and "can be safely rerun"
are mutually exclusive unless the table has external dedup.

**2. `mode("overwrite")` without `replaceWhere` — truncates the full table**

```python
df.write.format("delta").mode("overwrite").saveAsTable("bronze.daily_orders")
# overwrites ALL data in bronze.daily_orders, not just today's
```

*Why bad:* A rerun for one day's data deletes all other days. **Transferable pattern:**
`mode("overwrite")` in PySpark is a full table truncate-and-reload unless scoped with
`replaceWhere`.

**3. Write mode not specified — defaults to error on existing table**

```python
df.write.format("delta").saveAsTable("silver.orders")
# mode not specified — raises AnalysisException if table exists
# engineer adds mode("overwrite") to "fix" it, accidentally truncating the table
```

*Why bad:* The missing mode causes an error that's "fixed" by overwrite without understanding
the risk. **Transferable pattern:** always specify write mode explicitly — an omitted mode
defaults to error, which gets "fixed" in ways that often cause larger problems.

**Recommendation Templates:**
- `append` on keyed table → "Replace `mode('append')` with a Delta MERGE keyed on [business key]."
- Unscoped `overwrite` → "Add `option('replaceWhere', '[partition filter]')` to scope the
  overwrite."
- No mode → "Always specify write mode explicitly — ambiguous defaults get 'fixed' incorrectly."

**Default Severity:** Critical for unscoped overwrite (full table truncation) and append on
rerunnable table (silent duplication).

**See Also:** GEN-002 (idempotency generally — this rule is the PySpark-specific depth)

---

## PY-003 — Performance Patterns

**What This Rule Checks:** Python UDFs avoided where native Spark functions exist; `collect()`
not called on large datasets; redundant `count()` calls eliminated; `cache()`/`persist()` used
deliberately, not by default; broadcast join used explicitly for small lookups.

**Why It Matters:** A Python UDF applied to 100M rows forces each row through the Python
interpreter individually — orders of magnitude slower than a native Spark SQL function that
executes in JVM/Vectorized mode.

**How to Detect — Primary:** Check for `udf(...)` definitions where a native Spark SQL function
would serve. Check for `.collect()` calls on DataFrames that could be millions of rows. Check
for `.cache()` or `.persist()` calls on DataFrames that are only used once.

**Compliant Pattern:** Native Spark SQL functions used for standard transformations. `collect()`
only on small, bounded result sets. `cache()` only on reused DataFrames.

**Violation Indicators:** Python UDF for string cleaning, date parsing, or type casting ·
`collect()` used to drive a Python for-loop over rows · `cache()` on a DataFrame used once.

### ✅ Compliant Patterns

**1. Native Spark SQL function replaces Python UDF**

```python
# Instead of UDF for phone cleaning:
df = df.withColumn("phone_clean", F.regexp_replace(F.trim(F.col("phone")), r"[^0-9]", ""))
# Not: @udf(StringType()) def clean_phone(p): return re.sub(r'[^0-9]', '', p.strip()) if p else None
```

*Why good:* `regexp_replace` + `trim` execute in Spark's native execution engine — orders of
magnitude faster than a Python UDF for the same transformation.
**Transferable pattern:** before writing a Python UDF, check whether a native Spark SQL function
covers the use case — `F.regexp_replace`, `F.when`, `F.date_format`, `F.sha2` all eliminate
common UDF patterns.

**2. `cache()` applied only to DataFrames used multiple times**

```python
# Used twice in the same job: worth caching
summary_df = df.groupBy("region").agg(F.sum("amount")).cache()
report_a = summary_df.filter("region = 'APAC'")
report_b = summary_df.join(targets_df, "region")
summary_df.unpersist()  # released after both uses
```

*Why good:* Caching is applied deliberately where recomputation would be expensive, and released
after the reuse is complete. **Transferable pattern:** `cache()` on a DataFrame that's used once
is wasted memory and extra overhead — it only saves work when the same transformation is
triggered more than once.

**3. `collect()` on a small, bounded result set**

```python
valid_statuses = spark.table("ref.status_codes").select("code").collect()
# bounded: ref table has ~20 rows — collect() is safe here
valid_list = [r.code for r in valid_statuses]
df = df.filter(F.col("status").isin(valid_list))
```

*Why good:* `collect()` is safe on a reference table known to be small and bounded.
**Transferable pattern:** the question before any `collect()` is "what's the maximum size of
this result?" — small reference tables are safe; large transactional tables are not.

### ❌ Violation Patterns

**1. Python UDF for a transformation covered by a native function**

```python
from pyspark.sql.functions import udf
from pyspark.sql.types import StringType

@udf(StringType())
def clean_phone(p):
    import re
    return re.sub(r'[^0-9]', '', p.strip()) if p else None

df = df.withColumn("phone_clean", clean_phone(F.col("phone")))
# every row goes through Python serialization/deserialization
```

*Why bad:* Python UDFs are called row-by-row through a serialization bridge — 10–100x slower
than native Spark SQL functions for the same operation.
**Transferable pattern:** Python UDFs are for logic that genuinely has no native Spark equivalent
— not for operations already covered by `regexp_replace`, `trim`, `coalesce`, or `date_format`.

**2. `collect()` on a large transactional DataFrame**

```python
all_orders = spark.table("silver.orders").collect()  # could be 100M rows
for row in all_orders:
    process(row)  # single-threaded Python loop — defeats distributed computing entirely
```

*Why bad:* 100M rows collected to the driver is memory exhaustion waiting to happen — and
a Python for-loop over them defeats the entire purpose of distributed computing.
**Transferable pattern:** `collect()` on a transactional table is the most common way to
accidentally turn a distributed job into a single-machine job.

**3. `cache()` on a DataFrame used only once**

```python
df = spark.table("silver.orders").filter("order_date >= '2024-01-01'").cache()
result = df.groupBy("region").agg(F.sum("amount").alias("total"))  # df used once
# cache overhead added for zero benefit
```

*Why bad:* `cache()` stores the materialized result in memory, increasing memory pressure and
adding a write-to-memory step before the actual computation — with no benefit if the DataFrame
is only read once. **Transferable pattern:** cache adds cost before it saves any — it's only a
net win when the cached result is used at least twice.

**4. `repartition(1)` forces all data to a single partition**

```python
final_df.repartition(1).write.parquet("/mnt/output/report.parquet")
# forces every row to one executor before writing
```

*Why bad:* Every row is shuffled to a single partition — serial processing, single-point memory
risk, and on high-volume data it turns a distributed job into a single-machine one.
**Transferable pattern:** `repartition(1)` is only safe for tiny reference or config outputs; on
any production fact table it is a performance and stability risk — use Delta's `OPTIMIZE` for
file compaction instead.

**5. `toPandas()` on a large or unknown production DataFrame**

```python
df = spark.table("silver.orders").toPandas()
# pulls every row to the driver as an in-memory Pandas object
```

*Why bad:* Bypasses distributed processing entirely — the entire DataFrame lands on the driver.
On production volumes this causes OOM or crashes the driver.
**Transferable pattern:** `toPandas()` is only safe after aggressive filtering or aggregation to
a bounded small result (typically < 10K rows); on any unfiltered production table it is the same
failure mode as an unguarded `collect()`.

**6. Python row loop drives per-row processing serially**

```python
for row in transactions_df.toLocalIterator():
    update_external_system(row["order_id"], row["amount"])
# even toLocalIterator() processes rows one at a time in Python
```

*Why bad:* Row-by-row Python processing defeats distributed execution — even `toLocalIterator()`
processes rows serially. **Transferable pattern:** for sink-side writes or external API calls,
use `foreachBatch` (streaming) or a vectorized approach; a Python loop over Spark rows is only
appropriate for tiny, bounded lookup tables.

**Recommendation Templates:**
- Python UDF → "Replace `udf([function])` with the native Spark equivalent: `F.regexp_replace`,
  `F.when`, `F.date_format`, etc."
- `collect()` on large DataFrame → "Replace `.collect()` + Python loop with a Spark
  transformation — `filter`, `join`, `withColumn`, or `foreachBatch`."
- Unused `cache()` → "Remove `.cache()` — this DataFrame is used only once, so caching adds
  overhead with no benefit."
- `repartition(1)` → "Remove `repartition(1)` — use Delta `OPTIMIZE` for file compaction; never
  force all data to one partition in a production job."
- `toPandas()` → "Filter/aggregate to a small bounded result before calling `toPandas()`, or
  replace with a Spark-native approach."
- Python row loop → "Replace the row loop with `foreachBatch`, `foreach`, or a vectorized
  transformation — row-by-row Python processing is serial."

**Default Severity:** Medium, uniform — performance anti-patterns cause slowness and resource
waste, not incorrect results.

**See Also:** GEN-006 (performance & scalability generally — this rule provides the PySpark-
specific depth)

---

## PY-004 — Error Handling & Code Quality

**What This Rule Checks:** No bare `except:` clauses; error messages include context (which
step, what input); `except Exception` preferred over `except:` (allows `SystemExit` and
`KeyboardInterrupt` to propagate); deeply nested try/except avoided.

**Why It Matters:** A bare `except:` swallows everything including `SystemExit` and
`KeyboardInterrupt` — a job that's supposed to stop on Ctrl+C or cluster shutdown may not.
More practically, a generic `except: pass` hides the actual error, turning a clear exception
into a silent failure.

**How to Detect — Primary:** Check for `except:` with no exception type. Check whether any
`except` clause re-raises or at minimum logs with context (step name, batch ID, input value)
before swallowing. Check for `except Exception: pass` which is only marginally better.

**Compliant Pattern:** `except SpecificExceptionType` or `except Exception as e` with
`log_error(context, str(e))` before re-raising or handling.

**Violation Indicators:** Bare `except:` · `except Exception: pass` · swallowed exceptions
with no logging.

### ✅ Compliant Patterns

**1. Specific exception type with context logging**

```python
try:
    df = spark.read.schema(schema).parquet(file_path)
except AnalysisException as e:
    log_failure(step="read_parquet", file=file_path, error=str(e), batch_id=batch_id)
    raise
```

*Why good:* `AnalysisException` is the specific type expected; context (step, file, batch) is
logged before re-raising; `SystemExit` and `KeyboardInterrupt` are not accidentally caught.
**Transferable pattern:** logging context before re-raising is the minimum correct pattern —
the next person debugging the failure gets step name, input, and error in one log entry.

**2. `except Exception as e` with re-raise after logging**

```python
try:
    process_batch(batch_id)
except Exception as e:
    log_failure(pipeline="customer_load", batch_id=batch_id, step="process_batch", error=str(e))
    raise  # re-raise so the caller (orchestrator) knows the step failed
```

*Why good:* `except Exception` catches most errors while allowing `SystemExit` and
`KeyboardInterrupt` to propagate correctly. Re-raising ensures the orchestrator sees a failure.
**Transferable pattern:** `except Exception as e` + `log + raise` is the safe general pattern
when you can't be more specific — it logs context without swallowing the exception.

**3. Exception includes diagnostic context, not just the error message**

```python
try:
    delta_table.merge(staging_df, condition).execute()
except Exception as e:
    raise RuntimeError(
        f"MERGE failed for batch={batch_id}, target=silver.customer, "
        f"source_row_count={staging_df.count()}, error: {e}"
    ) from e
```

*Why good:* The re-raised exception includes batch ID, target table, and source row count —
a debugger knows what was happening when it failed without reading through logs.
**Transferable pattern:** wrapping an exception with diagnostic context is more valuable than
letting the raw exception propagate with no runtime state attached.

### ❌ Violation Patterns

**1. Bare `except:` — catches everything including `SystemExit`**

```python
try:
    process_batch(batch_id)
except:
    print("something went wrong")  # swallows the exception, prints generic message
```

*Why bad:* Catches `SystemExit`, `KeyboardInterrupt`, and `GeneratorExit` — a cluster shutdown
signal can be swallowed here, preventing graceful shutdown. **Transferable pattern:** bare
`except:` is always wrong — it catches things it shouldn't and hides what it did catch.

**2. `except Exception: pass` — silently swallows the error**

```python
try:
    df.write.saveAsTable("silver.orders")
except Exception:
    pass  # silently ignores a failed write
```

*Why bad:* A write failure is silently ignored — the pipeline continues as if the write
succeeded, and downstream steps operate on a Silver table that was never updated.
**Transferable pattern:** `except: pass` is the programmatic equivalent of the "detection
without enforcement" pattern in GEN-004 — an error happened, nobody knows.

**3. Exception swallowed with logging but without re-raise**

```python
try:
    delta_table.merge(staging_df, condition).execute()
except Exception as e:
    log_failure("merge_failed", str(e))
    # no raise — pipeline continues as if the merge succeeded
```

*Why bad:* The failure is logged but the caller (orchestrator) sees a SUCCESS return code —
the next step runs on data that was never merged. **Transferable pattern:** logging an exception
without re-raising it is a half-measure — the log captures the failure but the program continues
as if it didn't happen.

**4. `spark.sql()` with unsafe f-string / string concatenation**

```python
region = dbutils.widgets.get("region")
df = spark.sql(f"SELECT * FROM silver.orders WHERE region = '{region}'")
# if region = "'; DROP TABLE silver.orders;--", that SQL runs
```

*Why bad:* String interpolation inside `spark.sql()` is SQL injection — a widget value or
upstream input containing SQL metacharacters executes as SQL against production tables.
**Transferable pattern:** always parameterize `spark.sql()` using the `args={}` parameter
dict — never f-string, `%`-format, or `.format()` directly into the SQL string; the `args`
dict escapes values safely.

```python
# Correct: parameterised — never execute the widget value as raw SQL
df = spark.sql(
    "SELECT * FROM silver.orders WHERE region = :region",
    args={"region": dbutils.widgets.get("region")}
)
```

**Recommendation Templates:**
- Bare `except:` → "Replace bare `except:` with `except Exception as e` and log context before
  handling."
- Swallowed exception → "Add a `raise` after logging — a silently swallowed exception lets
  downstream steps run on bad state."
- Generic message → "Include [batch_id, step_name, input_count] in the exception message so
  failures are diagnosable."
- `spark.sql()` f-string → "Replace f-string / string-concatenation SQL with the `args={}` dict
  parameter to prevent SQL injection from widget or upstream values."

**Default Severity:** High for swallowed write failures (downstream corruption) · Medium for
bare `except:` and missing context (debugging difficulty, not direct data corruption).

**See Also:** GEN-005 (error handling & observability generally)

---

## PY-005 — Linting & Style Conformance

**What This Rule Checks:** Magic numbers named as constants; non-descriptive variable names
avoided (`df`, `df2`, `df3`); imports at the top of the notebook/module; no wildcard imports.

**Why It Matters:** A magic number like `0.001` in a filter tells the next engineer nothing —
naming it `DEDUP_TOLERANCE = 0.001` tells them what it is and why it exists.

**How to Detect — Primary:** Check for numeric or string literals embedded in conditions where
a named constant would communicate intent. Check for variable names that don't convey what the
DataFrame contains. Check whether all imports are at the top of the first cell.

**Compliant Pattern:** Threshold values and repeated literals named as constants. DataFrames
named for their content. All imports in the first cell.

**Violation Indicators:** `0.001`, `'ACTIVE'`, `-1` appearing as bare literals in filter logic
· `df`, `df2`, `df3` as variable names · `from pyspark.sql.functions import *`.

### ✅ Compliant Patterns

**1. Magic numbers named as constants**

```python
# Constants defined at top of notebook — intent visible, single place to change
RECONCILIATION_TOLERANCE_PCT = 0.001  # 0.1% variance tolerance agreed with Finance
UNKNOWN_MEMBER_KEY = -1               # standard unknown-member surrogate per DIM-002 convention

variance = abs(gold_total - trusted_total) / trusted_total
if variance > RECONCILIATION_TOLERANCE_PCT:
    raise ReconciliationError(...)
```

*Why good:* `RECONCILIATION_TOLERANCE_PCT` is more informative than `0.001`, and changing the
tolerance happens in one place. **Transferable pattern:** any literal that encodes a business
decision or threshold should be named — the name is the documentation.

**2. Descriptive DataFrame names**

```python
raw_orders_df = spark.read.parquet("/mnt/raw/orders/")
deduped_orders_df = raw_orders_df.dropDuplicates(["order_id"])
enriched_orders_df = deduped_orders_df.join(dim_customer_df, "customer_id", "left")
```

*Why good:* Each variable name describes what the DataFrame contains — not just its stage.
**Transferable pattern:** `df` → `deduped_orders_df` costs three extra seconds to type and
saves three minutes per review cycle for everyone who reads the notebook.

**3. All imports in the first cell**

```python
# Cell 1: all imports
from pyspark.sql import functions as F, Window
from pyspark.sql.types import StructType, StructField, StringType, DecimalType
from delta.tables import DeltaTable
import datetime
```

*Why good:* All dependencies are visible at the top — a reader knows what's available without
scanning the notebook. **Transferable pattern:** first-cell imports are a Python convention that
applies equally to notebooks — a mid-notebook `import` is an implicit dependency that's easy to
miss during code review.

### ❌ Violation Patterns

**1. Magic numbers in filter conditions**

```python
if variance / trusted_total > 0.001:  # what does 0.001 mean? why that threshold?
    raise Exception("reconciliation failed")
```

*Why bad:* `0.001` is uninterpretable without context — and changing it requires finding every
place it appears. **Transferable pattern:** a bare literal in a condition is documentation debt;
a named constant is documentation paid.

**2. Non-descriptive DataFrame names**

```python
df = spark.read.parquet("/mnt/raw/orders/")
df2 = df.dropDuplicates(["order_id"])
df3 = df2.join(dim_df, "customer_id", "left")
```

*Why bad:* `df3` at the end of a long cell chain requires tracing every assignment to understand
what it contains. **Transferable pattern:** `df2` and `df3` are positional names, not content
names — they describe the variable's place in the sequence, not what data it holds.

**3. Wildcard import obscures which functions are used**

```python
from pyspark.sql.functions import *
# later in the code: regexp_replace(trim(col("phone")), ...)
# unclear without the import: is regexp_replace from pyspark, or a locally defined function?
```

*Why bad:* A wildcard import makes it impossible to tell at a glance whether `regexp_replace` is
a Spark built-in or a locally defined function. **Transferable pattern:** `import *` is always
a code quality issue — explicit imports (`from pyspark.sql import functions as F`) are both
clearer and safer.

**4. Duplicated helper functions across notebooks**

```python
# notebook_a.py:
def normalize_status(col):
    return F.lower(F.trim(col))

# notebook_b.py — identical definition copy-pasted:
def normalize_status(col):
    return F.lower(F.trim(col))
```

*Why bad:* A fix to the normalization rule must happen in every copy separately, and they will
eventually drift apart — the same business rule implemented four slightly different ways.
**Transferable pattern:** any helper used in more than one notebook belongs in a shared utility
module imported via `%run` or a Python package — the same "centralize once" discipline
GEN-001 requires for repeated transformation logic.

**Recommendation Templates:**
- Magic number → "Name `[0.001]` as `[TOLERANCE = 0.001]` with a comment explaining the threshold."
- Non-descriptive name → "Rename `df3` to something that describes its content at this stage."
- Wildcard import → "Replace `from pyspark.sql.functions import *` with `import pyspark.sql.functions as F`."
- Duplicated helper → "Move [helper function] to a shared utility notebook/module and import it
  with `%run` — centralize once, reference everywhere."

**Default Severity:** Low, uniform — style issues don't affect correctness; they affect
maintainability and review speed.

**See Also:** GEN-001 (the same "naming and readability" discipline at the pipeline level)

---

## PY-006 — Notebook Cell Atomicity & Structure

**What This Rule Checks:** Cells contain single logical operations; a cell that fails can be
rerun without side effects; config/setup/transform/load cells are clearly separated; no
business logic embedded in configuration cells.

**Why It Matters:** A cell that does setup AND transformation AND write cannot be partially
rerun — if the write fails, the engineer has to rerun the entire cell including the expensive
transformation, which may take minutes.

**How to Detect — Primary:** Check whether cells have a single, named purpose. Check whether
any cell mixes concerns (reads a file AND writes to a table in the same cell). Check whether
the notebook has a clear section structure (Config → Setup → Extract → Transform → Load).

**Compliant Pattern:** One logical operation per cell. A clear section structure with cells
grouped by purpose. No transformation logic in setup/config cells.

**Violation Indicators:** A single cell that reads, transforms, and writes · config values
mixed with transformation logic.

### ✅ Compliant Patterns

**1. One logical operation per cell, named by a markdown header**

```python
# Cell: Read from Bronze (one cell, one operation)
raw_orders_df = spark.read.parquet("/mnt/bronze/orders/")

# Cell: Deduplicate (separate cell)
deduped_orders_df = raw_orders_df.dropDuplicates(["order_id"])

# Cell: Write to Silver (separate cell)
deduped_orders_df.write.format("delta").mode("overwrite").saveAsTable("silver.orders")
```

*Why good:* If the write cell fails, it can be rerun without re-running the expensive
deduplication. **Transferable pattern:** cell boundaries are rerun boundaries — placing one
logical operation per cell makes any step independently retriable.

**2. Clear section structure with config isolated**

```python
# === CONFIG ===
CATALOG = "main"
SCHEMA = "silver"
BATCH_DATE = dbutils.widgets.get("batch_date")
TOLERANCE = 0.001

# === EXTRACT ===
raw_df = spark.read.parquet(f"/mnt/bronze/orders/{BATCH_DATE}/")

# === TRANSFORM ===
clean_df = raw_df.dropDuplicates(["order_id"]).filter(F.col("amount").isNotNull())

# === LOAD ===
clean_df.write.format("delta").mode("append").saveAsTable(f"{CATALOG}.{SCHEMA}.orders")
```

*Why good:* Config is isolated at the top — changing the target catalog or tolerance doesn't
require reading through transformation logic. **Transferable pattern:** the Config → Extract →
Transform → Load structure makes every section independently readable and modifiable.

**3. Expensive transformation isolated, write cell separate**

```python
# Transform cell (expensive — 30 minute window function; only rerun if logic changes)
ranked_df = (large_df
    .withColumn("rn", F.row_number().over(
        Window.partitionBy("customer_id").orderBy(F.col("updated_at").desc())))
    .filter(F.col("rn") == 1))

# Write cell (cheap — only rerun if write fails)
ranked_df.write.format("delta").mode("overwrite").saveAsTable("silver.customer_latest")
```

*Why good:* If the write fails (lock contention, permissions), only the 5-second write cell
needs to be rerun — not the 30-minute transformation. **Transferable pattern:** separating
expensive transformation cells from cheap write cells makes failure recovery fast.

### ❌ Violation Patterns

**1. Single cell reads, transforms, and writes**

```python
# Monolithic cell — can't be partially rerun
(spark.read.parquet("/mnt/bronze/orders/")
    .dropDuplicates(["order_id"])
    .filter(F.col("amount").isNotNull())
    .write.format("delta").mode("append").saveAsTable("silver.orders"))
```

*Why bad:* If the write fails, the entire chain (read + dedup + filter + write) must be rerun.
**Transferable pattern:** chained transformations ending in a write are a single monolithic cell
in practice — they can't be debugged or partially rerun.

**2. Business logic in a configuration cell**

```python
# "Config" cell that also filters the data
BATCH_DATE = dbutils.widgets.get("batch_date")
raw_df = spark.read.parquet("/mnt/bronze/orders/")
filtered_df = raw_df.filter(F.col("order_date") == BATCH_DATE)  # business logic here
```

*Why bad:* Configuration and transformation are mixed — rerunning the config cell also applies
the filter, making it impossible to change config without re-filtering. **Transferable pattern:**
config cells should only assign values; transformation cells should apply logic — mixing them
couples two concerns that should be independently changeable.

**3. Large, undivided transformation block**

```python
# 150-line cell with multiple logical steps: dedup + standardize + enrich + derive metrics
# Cannot be partially rerun or debugged at any intermediate step
result = (raw_df
    .dropDuplicates(["order_id"])
    .withColumn("order_date", F.to_date("order_date"))
    # ... 140 more lines of transformation
    .groupBy("region").agg(F.sum("amount")))
```

*Why bad:* A 150-line cell is the notebook equivalent of a monolithic function — any step can
only be debugged by rerunning everything above it. **Transferable pattern:** notebook cells are
the primary unit of execution and rerun; keeping them focused and short is not style preference,
it's operational discipline.

**4. `display()` / `show()` left in the production execution path**

```python
display(raw_orders_df)  # triggers a full DataFrame scan as a debug action
clean_df = raw_orders_df.filter(F.col("amount") > 0)
clean_df.write.saveAsTable("silver.orders")
```

*Why bad:* `display()` and `show()` trigger a full Spark action — in a production job they scan
the data twice (once for display, once for the actual write) adding significant latency and cost.
**Transferable pattern:** every `display()`/`show()` is a debugging artifact; remove or guard
with a `DEBUG_MODE` flag before the notebook goes to a scheduled job.

**5. Hidden cell dependency — notebook only executes correctly in a specific non-sequential order**

```python
# Cell 3: references result_df — but result_df is defined in Cell 7
enriched_df = result_df.join(reference_df, "id")  # NameError if run top-to-bottom
```

*Why bad:* The notebook only works if an engineer manually runs Cell 7 before Cell 3 — a
scheduled job runner executes top-to-bottom and fails. **Transferable pattern:** every cell must
be executable with all required inputs available from cells that appear before it in reading
order; a cell dependency that requires out-of-order manual execution is a production reliability
failure.

**Recommendation Templates:**
- Monolithic cell → "Split into separate Extract / Transform / Load cells so each step is
  independently retriable."
- Logic in config cell → "Move the `filter()` to a Transform cell — config cells should only
  assign values."
- Large cell block → "Break the transformation chain at natural checkpoints into separate cells."
- `display()`/`show()` in production → "Remove or guard `display()`/`show()` with a
  `DEBUG_MODE` flag — these trigger full scans in a scheduled job."
- Hidden cell dependency → "Reorder cells so every variable is defined before it is referenced
  — the notebook must execute correctly top-to-bottom."

**Default Severity:** Medium, uniform — structural issues affect debuggability and recovery
time, not data correctness. Exception: hidden cell dependency escalates to High when it causes
a scheduled production job to fail on every run.

**See Also:** PY-007 (notebook documentation — structurally sound cells need clear descriptions
too) · PY-008 (notebook governance — deployability depends on correct cell structure here)

---

## PY-007 — Notebook Cell-Level Documentation

**What This Rule Checks:** Markdown cells precede complex transformation blocks; comments
explain business rules within cells; markdown descriptions are not just variable-name
restatements (same standard as GEN-001 for code comments).

**Why It Matters:** A notebook cell with a 20-line window function and no description is only
understandable to the engineer who wrote it in the week after they wrote it. Everyone else —
including future-them — starts from zero.

**How to Detect — Primary:** Check whether complex cells (window functions, multi-step join
chains, business-rule CASE expressions) have a preceding markdown cell explaining what the
transformation does and why. Check whether the markdown restates variable names or adds
genuine information about the business rule.

**Compliant Pattern:** Markdown before complex logic naming the business purpose. Comments on
non-obvious logic explaining the business rule. Markdown that could not be replaced by reading
the code.

**Violation Indicators:** Complex window function or CASE logic with no markdown · markdown
present but describing syntax rather than purpose.

### ✅ Compliant Patterns

**1. Markdown cell before complex transformation names business purpose**

```
## Identify Latest Customer State per Batch

For each customer_id appearing in this batch, keep only the record with the highest LSN
(Log Sequence Number). This collapses multiple CDC events for the same customer into one
row representing the final state at the end of the batch period.
```

```python
w = Window.partitionBy("customer_id").orderBy(F.col("lsn").desc())
latest_df = (batch_df
    .withColumn("rn", F.row_number().over(w))
    .filter(F.col("rn") == 1)
    .drop("rn"))
```

*Why good:* The markdown names the business operation ("Identify Latest Customer State") and
explains the why (collapse multiple CDC events to final state) — the code implements it.
**Transferable pattern:** a markdown header should name the intent, not describe the mechanism;
"Identify Latest Customer State" is intent — "Apply ROW_NUMBER over Window partitioned by
customer_id" is mechanism.

**2. Comment within cell explains the business rule behind a non-obvious choice**

```python
# SCD Type 2 close step: effective_end_date = change_date - 1 day (not change_date itself).
# This ensures continuous, non-overlapping date ranges:
# old record covers [start, change_date-1]; new record covers [change_date, NULL].
spark.sql(f"""
UPDATE gold.dim_customer SET is_current = FALSE,
  effective_end_date = DATE('{change_date}') - INTERVAL 1 DAY
WHERE customer_id = '{customer_id}' AND is_current = TRUE
""")
```

*Why good:* The comment explains why `- INTERVAL 1 DAY` is used — this is the GEN-001
"explain why, not what" standard applied at cell level. **Transferable pattern:** any
non-obvious value or formula in a notebook cell deserves the same comment discipline as
in a SQL script.

**3. Markdown cells organized to create a readable document structure**

```
# Customer Dimension Load — SCD Type 2

## 1. Configuration and Parameters
## 2. Extract: Read from Bronze and Staging
## 3. Change Detection: Identify Modified Attributes
## 4. Apply Type 2 Logic: Close Old / Insert New Records
## 5. Post-Load Validation: Uniqueness and Date-Range Checks
```

*Why good:* The notebook reads as a structured document — a new engineer can orient from the
section headers alone. **Transferable pattern:** section headers in a notebook are free — they
cost nothing to add and provide a navigation structure that pays for itself on the first
handover.

### ❌ Violation Patterns

**1. Complex window function with no markdown or comment**

```python
w = Window.partitionBy("customer_id", "source_system").orderBy(
    F.col("lsn").desc(), F.col("ingestion_timestamp").desc())
latest_df = (batch_df.withColumn("rn", F.row_number().over(w))
    .filter(F.col("rn") == 1).drop("rn"))
# no markdown above, no comment explaining why this window is configured this way
```

*Why bad:* The next engineer has to reconstruct the intent from the code — why `source_system`
in the partition? why two ordering columns? **Transferable pattern:** complex transformation
logic without documentation is knowledge debt — the engineer who wrote it knows the answers;
everyone else has to re-derive them.

**2. Markdown restates variable names rather than explaining purpose**

```
## Apply window function and filter by rn = 1
```

*Why bad:* "Apply window function" tells a reader nothing they couldn't see from the next line
of code. **Transferable pattern:** the GEN-001 "comment narrating mechanism rather than reason"
anti-pattern applies equally to markdown cells — the goal is a description that couldn't be
replaced by reading the code.

**3. Notebook with no markdown at all**

```python
# 500-line notebook, 30 cells, no markdown cells anywhere
# each cell is code only; understanding the notebook requires reading all 500 lines
```

*Why bad:* A notebook without markdown is readable only sequentially — there's no structure,
no section navigation, no explanation of purpose. **Transferable pattern:** at minimum, a
notebook should have: one markdown cell at the top naming the pipeline and its purpose; one
markdown cell per major logical section; comments on non-obvious individual logic.

**Recommendation Templates:**
- No markdown before complex cell → "Add a markdown cell before [window function / CASE block]
  naming the business operation and explaining why it's constructed this way."
- Restatement markdown → "Replace the markdown description with one that explains purpose and
  business context, not just what the code does."
- No markdown at all → "Add at minimum: a top-level title cell, section headers, and comments
  on non-obvious business logic."

**Default Severity:** Low, uniform — documentation gaps affect maintainability and handover
quality, not data correctness.

**See Also:** GEN-001 (the same "explain why, not what" discipline — PY-007 is its notebook-
level application)

---

## PY-008 — Notebook Governance & Deployability

**What This Rule Checks:** Production notebooks live in a shared workspace folder (not a user's
personal folder); code is committed to source control; execution order dependencies are handled
by the job orchestrator — not by manual, non-sequential cell or notebook runs.

*This rule is new content sourced from the Genie Review Skills bundle (genie_pyspark_severity_matrix.md) — it covers deployability concerns distinct from PY-006's cell atomicity and OPS-003's scheduling configuration.*

**Why It Matters:** A production pipeline that lives in `/Users/engineer@company.com/` is
inaccessible to colleagues, invisible to change management, and breaks the moment that
engineer's account is deactivated or renamed. Source control is the minimum bar for any code
that writes to production tables.

**How to Detect — Primary:** Check whether the notebook path starts with `/Users/` (personal)
or a shared folder (`/Repos/`, a team workspace, or a project path). Check whether the
notebook is committed to a Git repository via Databricks Repos or an external CI/CD link.
Check whether the notebook's documented execution instructions say "run manually in this order"
— if so, that dependency is not production-safe.

**How to Detect — Optional Confirmation:** Databricks workspace → check notebook location and
whether a Repos Git link exists. Check whether a Databricks Job references the notebook by
its shared path.

**Compliant Pattern:** Notebook in `/Repos/` or a governed shared workspace folder. Committed
to source control with a change history. Execution dependencies expressed as explicit Databricks
Job task dependencies, not manual steps.

**Violation Indicators:** Notebook path contains `/Users/` · no Git commit history · runbook
says "run Cell 5 before Cell 2."

### ✅ Compliant Patterns

**1. Notebook in shared Repos path, tracked in source control**

```python
# Notebook path: /Repos/calfus-data-platform/silver/customer_load
# Git: main branch, last commit: "fix: add dedup step before merge"
# Databricks Job: task references /Repos/calfus-data-platform/silver/customer_load
```

*Why good:* The notebook is in a team-owned, version-controlled path — any engineer can find it,
review its history, and a job can reference it reliably. **Transferable pattern:** notebook
location and source control are prerequisites for any other governance; a notebook in the right
place with a Git history costs nothing extra and eliminates the largest operational risks.

**2. Execution dependencies expressed in the job DAG, not in a manual runbook**

```json
{
  "tasks": [
    {"task_key": "load_bronze"},
    {"task_key": "load_silver", "depends_on": [{"task_key": "load_bronze"}]},
    {"task_key": "load_gold",   "depends_on": [{"task_key": "load_silver"}]}
  ]
}
```

*Why good:* The execution order is encoded in the job configuration — no manual steps, no risk
of running notebooks in the wrong order. **Transferable pattern:** any dependency that's written
as "run notebook A before notebook B" in a Word document is an operational risk waiting to be
forgotten; encoding it as a job DAG edge makes it enforced by the platform.

**3. Parameterized entry point — job passes values; notebook contains no hardcoded env values**

```python
# Notebook reads all environment values from job parameters — no hardcoded catalog or path
catalog = dbutils.widgets.get("catalog_name")   # set by job config
schema  = dbutils.widgets.get("target_schema")  # set by job config
```

*Why good:* The notebook is environment-agnostic — the same notebook runs in DEV, QA, and PROD
by changing job parameters alone. **Transferable pattern:** a notebook that can only run
correctly against one environment is not a deployable artifact; parameterization via widgets is
the minimum requirement for a notebook to be promoted across environments.

### ❌ Violation Patterns

**1. Production notebook in a personal user folder**

```python
# Notebook path: /Users/pavan.palve@calfus.com/silver_customer_load
# Only Pavan can find it; no team access; breaks if account is deactivated
```

*Why bad:* Personal workspace paths are not team assets — access is per-user, there is no
change management, and the path breaks when the account changes. **Transferable pattern:** a
notebook in a personal folder is effectively undiscoverable to the rest of the team and
unmanageable by anyone else.

**2. Notebook not committed to source control**

```python
# Workspace notebook: last-modified date unknown, no commit history, no diff capability
# "Source of truth" is what's currently in the workspace — could be last night's edits
```

*Why bad:* Without source control there is no change history, no code review trail, no way to
roll back a bad change, and no CI/CD path. **Transferable pattern:** a production notebook
that isn't in Git isn't reviewed, isn't auditable, and can only be rolled back by remembering
what it used to say.

**3. Execution dependency documented as a manual step, not a job dependency**

```python
# Runbook: "Step 1: run silver_customer_load manually. Step 2: run gold_customer_summary."
# No Databricks Job dependency between the two — operator must run them in the right order
```

*Why bad:* A manual execution dependency breaks the moment the operator is distracted, absent,
or new — the downstream notebook runs against stale Silver and produces stale Gold.
**Transferable pattern:** any "run A before B" instruction in a runbook is a race condition
waiting to be violated — encode it as a job DAG dependency instead.

**Recommendation Templates:**
- Personal folder → "Move this notebook to a shared `/Repos/` or team workspace path accessible
  to the whole team."
- No source control → "Commit this notebook to the team's Git repository via Databricks Repos
  before treating it as a production asset."
- Manual execution order → "Replace the manual 'run notebook A before notebook B' instruction
  with an explicit `depends_on` edge in the Databricks Job DAG."

**Default Severity:**

| Facet | Severity | Basis |
|---|---|---|
| Production notebook in personal folder | High | Operational risk — inaccessible if account deactivated |
| Not in source control | High | No change management, no rollback, no code review |
| Manual execution dependency in production | High | Race condition; breaks on every operator mistake |

**See Also:** OPS-003 (orchestration & scheduling — the job DAG where execution dependencies
belong) · PY-006 (cell atomicity — correct structure is a prerequisite for correct deployment)

---

## Rule Recap

- **PY-001** — Schema & Data Type Handling
- **PY-002** — Write Modes & Idempotency
- **PY-003** — Performance Patterns
- **PY-004** — Error Handling & Code Quality
- **PY-005** — Linting & Style Conformance
- **PY-006** — Notebook Cell Atomicity & Structure
- **PY-007** — Notebook Cell-Level Documentation
- **PY-008** — Notebook Governance & Deployability
