# Deployment & Operations Checks

These checks cover the operational correctness of a pipeline — how it's parameterized,
how it recovers from failure, how it's scheduled and monitored, and how its impact is assessed
before changes go to production. OPS-001 is code-level; OPS-002 through OPS-005 are process
and configuration concerns that belong in the pipeline's design, not just its code.

## Table of Contents

- [OPS-001 — Environment Parameterization & Secrets Management](#ops-001--environment-parameterization--secrets-management)
- [OPS-002 — Recovery & Backfill Readiness](#ops-002--recovery--backfill-readiness)
- [OPS-003 — Orchestration & Scheduling Clarity](#ops-003--orchestration--scheduling-clarity)
- [OPS-004 — Monitoring & SLA Accountability](#ops-004--monitoring--sla-accountability)
- [OPS-005 — Change Impact Assessment](#ops-005--change-impact-assessment)
- [Rule Recap](#rule-recap)

---

## OPS-001 — Environment Parameterization & Secrets Management

**What This Rule Checks:** No hardcoded credentials, connection strings, or secrets in code;
environment-specific values (catalog names, schema names, environment tags) resolved from
parameters or configuration, not literals; secrets retrieved from a secret store (Databricks
Secrets, Azure Key Vault), not plain text.

**Why It Matters:** A hardcoded credential checked into a notebook or SQL script is a security
incident waiting to be discovered — by a team member with read access, by a source control
history export, or by a log that captures the query text.

**How to Detect — Primary:** Check for any string literal that looks like a password, token,
connection string, or storage account key. Check for catalog, schema, or environment names
hardcoded as literals in object references rather than resolved from widgets or config maps.
Check whether any credential retrieval uses `dbutils.secrets.get()` or an equivalent vault
call — never a hardcoded value.

**How to Detect — Optional Confirmation:** None — secret presence is directly visible in code.

**Compliant Pattern:** Credentials retrieved exclusively via `dbutils.secrets.get()` or Azure
Key Vault. Environment values resolved from widgets, job parameters, or a config dictionary.
No literal environment names in object references.

**Violation Indicators:** Hardcoded password/token string · `storageAccountKey = "abc123..."` ·
`catalog = "prod_catalog"` as a literal rather than a parameter. *(Maps to Red Flag #2.)*

### ✅ Compliant Patterns

**1. Credentials retrieved from Databricks Secrets, never hardcoded**

```sql
-- SQL: secrets resolved via Databricks secret scope — never appear in query text
SET spark.hadoop.fs.azure.account.key.${storageAccount}.dfs.core.windows.net =
  ${secrets/scope-name/storage-account-key};
```

```python
storage_key = dbutils.secrets.get(scope="prod-scope", key="storage-account-key")
spark.conf.set(
    f"fs.azure.account.key.{storage_account}.dfs.core.windows.net",
    storage_key
)
# key value never appears in code, logs, or version history
```

*Why good:* The secret value is fetched at runtime from a vault — it never appears in the
notebook code, the query text, or the execution log. **Transferable pattern:** any value
that would be a security incident if it appeared in a log or a Git diff belongs in a secret
store, not in code — the retrieval call is the only thing that should be visible.

**2. Environment values resolved from job parameters / widgets**

```sql
-- Catalog and schema resolved from job parameters, not hardcoded
CREATE OR REPLACE TABLE IDENTIFIER(:catalog || '.' || :schema || '.fact_sales') AS
SELECT * FROM IDENTIFIER(:source_catalog || '.bronze.raw_sales');
```

```python
catalog = dbutils.widgets.get("catalog_name")       # set by job config per environment
schema  = dbutils.widgets.get("target_schema")
env     = dbutils.widgets.get("environment")        # "dev" / "qa" / "prod"

df.write.format("delta").saveAsTable(f"{catalog}.{schema}.fact_sales")
```

*Why good:* The same notebook runs in DEV, QA, and PROD — nothing changes except the widget
values passed by the job configuration. **Transferable pattern:** any value that differs between
environments is a parameter, not a literal — the notebook is environment-agnostic by design,
the job config supplies the environment.

**3. Config dictionary centralizes all environment values in one cell**

```python
# Cell 1: Config — all environment-specific values in one place
ENV_CONFIG = {
    "catalog":        dbutils.widgets.get("catalog_name"),
    "schema":         dbutils.widgets.get("target_schema"),
    "checkpoint_dir": dbutils.widgets.get("checkpoint_base") + "/fact_sales",
    "batch_date":     dbutils.widgets.get("batch_date"),
}
# All subsequent cells reference ENV_CONFIG["catalog"] etc. — never bare literals
```

*Why good:* A single config dictionary means every environment-specific value is visible and
changeable in one place — no hunting through 30 cells for scattered hardcoded values.
**Transferable pattern:** centralizing config in a named dictionary at the top of the notebook
is the code-level version of a config file — the same value in 10 places becomes 1 place with
10 references.

### ❌ Violation Patterns

**1. Storage account key hardcoded in the notebook**

```python
spark.conf.set(
    "fs.azure.account.key.mystorageaccount.dfs.core.windows.net",
    "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789/ABC+DEF=="  # hardcoded key
)
```

*Why bad:* This key is now in the notebook's version history, any export of the workspace,
and any execution log that captures the configuration call. **Transferable pattern:** a
hardcoded secret in code is a secret that has already escaped the secret store — treat its
presence as a current security incident, not a future risk.

**2. Catalog and schema names hardcoded — notebook breaks in other environments**

```sql
CREATE OR REPLACE TABLE prod_catalog.silver.fact_sales AS
SELECT * FROM prod_catalog.bronze.raw_sales;
```

```python
df.write.format("delta").saveAsTable("prod_catalog.silver.fact_sales")
```

*Why bad:* Running this in DEV writes to `prod_catalog` — the environment name is baked into
the DDL. **Transferable pattern:** a notebook with `prod_catalog` in its code is a DEV/QA
environment that's one accidental execution away from writing to production.

**3. Database connection string embedded in code**

```python
jdbc_url = "jdbc:sqlserver://prod-server.database.windows.net:1433;" \
           "database=SourceDB;user=etl_user;password=P@ssw0rd123!"
df = spark.read.format("jdbc").option("url", jdbc_url).load()
```

*Why bad:* Username, password, and server name are all in plain text — visible to anyone with
notebook read access. **Transferable pattern:** JDBC connection strings almost always contain
credentials; the entire connection string belongs in a secret store, not inline.

**Recommendation Templates:**
- Hardcoded credential → "Move [key/password/token] to Databricks Secrets and retrieve with
  `dbutils.secrets.get(scope, key)` — remove the literal from the notebook immediately."
- Hardcoded environment name → "Replace `[prod_catalog]` with a widget or job parameter so
  this notebook runs in any environment unmodified."
- Inline connection string → "Store the full JDBC URL in a secret scope and retrieve it at
  runtime."

**Default Severity:** Critical for hardcoded credentials (active security risk) · Medium for
hardcoded environment names (operational risk, not security).

**See Also:** GEN-001 (the same parameterization principle for general hardcoding) · MART-004
(access control at the view layer, which depends on secrets being properly scoped)

---

## OPS-002 — Recovery & Backfill Readiness

**What This Rule Checks:** The pipeline supports date-range backfill; a rollback procedure is
documented; a partial failure can be recovered without a full reload; the recovery path is
tested or at minimum documented.

**Why It Matters:** A pipeline that can only run forward — with no documented way to reprocess a
specific date range or roll back a bad load — turns every incident into a manual emergency
requiring the original author.

**How to Detect — Primary:** Check whether the pipeline accepts a `batch_date` or `start_date /
end_date` parameter that allows arbitrary date-range reprocessing. Check whether a rollback
procedure (Delta `RESTORE`, partition delete, or table-level overwrite) is documented in the
pipeline's design notes or a runbook. Check whether a partial failure (job dies mid-run) leaves
the pipeline in a recoverable state.

**How to Detect — Optional Confirmation:** Attempting a test backfill on a non-critical table
is the most reliable confirmation — not the primary review method.

**Compliant Pattern:** Date-range parameter exists and is tested. A documented rollback
procedure references the specific Delta command or runbook step. Partial failure recovery is
handled by idempotent write logic (GEN-002's MERGE/replaceWhere).

**Violation Indicators:** No `batch_date` widget or parameter · no documented rollback
procedure anywhere in the pipeline's documentation.

### ✅ Compliant Patterns

**1. Backfill-ready pipeline accepts parameterized date range**

```python
# Widgets support arbitrary date-range reprocessing
dbutils.widgets.text("start_date", "2024-01-01", "Backfill start date (YYYY-MM-DD)")
dbutils.widgets.text("end_date",   "2024-01-31", "Backfill end date (YYYY-MM-DD)")

start_date = dbutils.widgets.get("start_date")
end_date   = dbutils.widgets.get("end_date")

df = spark.table("bronze.orders").filter(
    (F.col("load_date") >= start_date) & (F.col("load_date") <= end_date)
)
```

*Why good:* Any date range can be reprocessed by supplying parameters — no code changes needed
for a backfill. **Transferable pattern:** a pipeline that can reprocess any date range by
parameter change alone is operationally self-sufficient; one that requires code edits for a
backfill creates a code-change risk during a production incident.

**2. Rollback procedure documented with specific Delta command**

```python
# Rollback procedure (documented in pipeline runbook):
# If this load produces bad data, restore silver.orders to the prior version:
#   spark.sql("RESTORE TABLE silver.orders TO VERSION AS OF <version_before_load>")
# Find the version number with: spark.sql("DESCRIBE HISTORY silver.orders").show()
# This restores all data including schema — safe for any failed or bad load.
```

*Why good:* The rollback procedure is documented in-notebook and references the exact Delta
command — an on-call engineer who didn't write the pipeline can execute the rollback without
finding the original author. **Transferable pattern:** a rollback procedure that lives only in
someone's memory isn't a rollback procedure — it's tribal knowledge that disappears when that
person is unavailable.

**3. Partial failure recoverable without full reload**

```python
# Checkpoint-based streaming: if the job dies mid-run, restart resumes from last checkpoint
(df.writeStream
    .format("delta")
    .option("checkpointLocation", f"{ENV_CONFIG['checkpoint_dir']}/silver_orders")
    .outputMode("append")
    .table("silver.orders"))
# For batch: MERGE/replaceWhere means a rerun of a failed batch is safe (GEN-002)
```

*Why good:* A failure mid-stream resumes from the last checkpoint; a failed batch job
re-MERGEs idempotently. Neither requires manual cleanup before rerunning. **Transferable
pattern:** the combination of checkpoints (streaming) or MERGE/replaceWhere (batch) is what
makes partial failure recovery automatic rather than manual.

### ❌ Violation Patterns

**1. No date parameter — backfill requires code change**

```python
# Pipeline always processes "today" — no way to reprocess a past date without editing code
batch_date = datetime.date.today().strftime("%Y-%m-%d")
df = spark.table("bronze.orders").filter(F.col("load_date") == batch_date)
```

*Why bad:* Reprocessing last Tuesday requires editing the code, testing the change, and
deploying it — during an incident. **Transferable pattern:** hardcoding `today()` as the batch
date is the most common way to make backfill impossible without a code change.

**2. No rollback procedure documented**

```python
# Pipeline writes to silver.orders with mode("overwrite").
# No comment, no runbook reference, no Delta RESTORE note anywhere.
df.write.format("delta").mode("overwrite").saveAsTable("silver.orders")
```

*Why bad:* If this overwrite produces bad data, recovery requires either knowing Delta's
`RESTORE` command or re-extracting from source — neither of which is documented.
**Transferable pattern:** any write that isn't trivially reversible needs a documented
rollback procedure — an overwrite is the highest-risk write mode and needs the clearest
rollback path.

**3. Partial failure leaves pipeline in an unrecoverable state**

```python
# Step 1: delete existing partition
spark.sql("DELETE FROM silver.orders WHERE load_date = '2024-01-15'")
# Step 2: insert new data — if this fails, the deleted data is gone
spark.sql("INSERT INTO silver.orders SELECT * FROM staging.orders_20240115")
```

*Why bad:* If Step 2 fails after Step 1 succeeds, `load_date = '2024-01-15'` data is
permanently deleted — rerun re-deletes what's already gone and re-inserts what was never
missing. **Transferable pattern:** delete-then-insert without a transaction is the most common
way to create an unrecoverable partial failure — use `replaceWhere` or MERGE instead.

**Recommendation Templates:**
- No backfill parameter → "Add `start_date` / `end_date` widget parameters so any date range
  can be reprocessed without code changes."
- No rollback procedure → "Document a rollback procedure, at minimum:
  `RESTORE TABLE [table] TO VERSION AS OF [pre-load version]`."
- Unrecoverable partial failure → "Replace DELETE + INSERT with `replaceWhere` or MERGE so a
  partial failure is safe to rerun."

**Default Severity:** High for missing rollback on an overwrite (high blast radius) · Medium
for missing backfill parameter and partial-failure risk.

**See Also:** GEN-002 (idempotency — the code-level prerequisite for recovery to be safe) ·
OPS-003 (orchestration — retry configuration affects whether recovery happens automatically)

---

## OPS-003 — Orchestration & Scheduling Clarity

**What This Rule Checks:** Pipeline has a defined schedule; task dependencies are explicit, not
assumed; retry limits and failure behavior are configured; downstream dependencies are identified
so a late run's impact is known.

**Why It Matters:** A pipeline with no configured retry that fails at 2 AM will sit in a failed
state until someone manually restarts it at 9 AM — by which point every downstream job that
depended on its output has also failed, silently.

**How to Detect — Primary:** Check whether the pipeline's Databricks Job has a schedule
configured. Check whether retry count and retry interval are explicitly set (not left at default
0). Check whether task dependencies within the job are modeled as explicit task graph edges,
not assumed by start-time proximity.

**How to Detect — Optional Confirmation:** Viewing the Databricks Jobs UI for the pipeline
confirms schedule, retry config, and dependency graph.

**Compliant Pattern:** Schedule defined. Retry count ≥ 1 with retry interval. Task dependencies
explicit in the job DAG. Downstream jobs listed in the design doc or pipeline runbook.

**Violation Indicators:** Job with no schedule configured · retries set to 0 · upstream job
assumed to complete before downstream by start-time offset alone.

### ✅ Compliant Patterns

**1. Job configuration with schedule, retries, and explicit task dependencies**

```json
{
  "name": "silver_orders_load",
  "schedule": {
    "quartz_cron_expression": "0 30 2 * * ?",
    "timezone_id": "UTC"
  },
  "max_concurrent_runs": 1,
  "tasks": [
    {
      "task_key": "extract_bronze",
      "max_retries": 2,
      "min_retry_interval_millis": 300000
    },
    {
      "task_key": "transform_silver",
      "depends_on": [{"task_key": "extract_bronze"}],
      "max_retries": 2,
      "min_retry_interval_millis": 300000
    }
  ]
}
```

*Why good:* Schedule is explicit (2:30 AM UTC daily), retries are configured (2 retries,
5-minute interval), and `transform_silver` waits for `extract_bronze` via an explicit
dependency — not a 15-minute time buffer. **Transferable pattern:** explicit task dependencies
are the only reliable way to express "B runs after A" — a time offset between job schedules
is a race condition waiting to fail the first time A runs slow.

**2. Downstream dependencies documented in design notes**

```python
# Pipeline: silver_orders_load
# Schedule: 02:30 UTC daily
# Downstream dependents (will fail if this pipeline is late or missing):
#   - gold_order_summary (runs 04:00 UTC, depends on silver.orders)
#   - mart_daily_revenue (runs 05:00 UTC, depends on gold.order_summary)
# SLA: must complete by 03:30 UTC to avoid downstream cascade
```

*Why good:* Downstream impact is documented with the pipeline — an on-call engineer knows
exactly which jobs will be affected before deciding whether to retry or escalate.
**Transferable pattern:** knowing a pipeline's downstream dependents at incident time is the
difference between a controlled recovery and a multi-team fire drill.

**3. `max_concurrent_runs = 1` enforces single-writer discipline**

```json
{
  "name": "silver_customer_cdc",
  "max_concurrent_runs": 1
}
```

*Why good:* Prevents two runs of the same job from merging into the same Delta table
simultaneously — directly addressing CDC-002's concurrent-write conflict concern.
**Transferable pattern:** `max_concurrent_runs = 1` is the orchestration-level guard for
any pipeline that writes to a table via MERGE; it prevents concurrent-modification exceptions
by design.

### ❌ Violation Patterns

**1. No schedule — pipeline run manually or by undocumented trigger**

```json
{
  "name": "silver_orders_load",
  "tasks": [{"task_key": "transform_silver", "max_retries": 0}]
}
```

*Why bad:* No schedule means no automated execution — the pipeline runs only when someone
manually triggers it or a fragile external dependency fires. **Transferable pattern:** a
production pipeline without a schedule is an operational risk the moment the person who
"always runs it manually" is unavailable.

**2. Retries set to 0 — transient failures become manual incidents**

```json
{"task_key": "silver_load", "max_retries": 0}
```

*Why bad:* A transient cluster startup failure or a momentary storage latency spike fails the
job permanently, requiring manual intervention. **Transferable pattern:** `max_retries = 0` is
appropriate for a dev notebook; it's never appropriate for a production job where transient
infrastructure failures are normal.

**3. Downstream dependency implied by time offset, not explicit**

```json
{
  "name": "gold_order_summary",
  "schedule": {"quartz_cron_expression": "0 0 4 * * ?"}
  // assumed to run after silver_orders_load (02:30), which "always finishes by 03:45"
}
```

*Why bad:* Any time `silver_orders_load` takes longer than usual — reprocessing, cluster cold
start, data volume spike — `gold_order_summary` starts before its input is ready and produces
wrong or empty results. **Transferable pattern:** "always finishes before X" is an assumption
that will eventually be wrong — an explicit `depends_on` edge is always correct.

**Recommendation Templates:**
- No schedule → "Add an explicit schedule to this job — manual execution is not a production
  operating model."
- Retries = 0 → "Set `max_retries` to at least 2 with a retry interval to handle transient
  infrastructure failures."
- Time-offset dependency → "Replace the time-offset assumption between [upstream] and
  [downstream] with an explicit `depends_on` task dependency."

**Default Severity:** High for no retry on a production job · Medium for no schedule and
implicit time-offset dependencies.

**See Also:** OPS-002 (recovery readiness — orchestration retry is the first level of recovery) ·
OPS-004 (monitoring — knowing a retry failed requires alerting) · PY-008 (notebook governance —
correct job DAG dependencies depend on notebooks being in a deployable, shared path first)

---

## OPS-004 — Monitoring & SLA Accountability

**What This Rule Checks:** Failure alerts are configured and routed to someone who can act;
SLA completion time is defined; health checks go beyond job-succeeded/failed to include data
volume signals; alerting is tested before go-live.

**Why It Matters:** A pipeline that runs to completion but processes zero rows looks identical
to a healthy run from a job-status perspective — without a volume-based health check, the
failure is invisible until a downstream consumer notices missing data.

**How to Detect — Primary:** Check whether Databricks Job notifications are configured with a
recipient. Check whether the pipeline's `ops.pipeline_run_log` (from GEN-005) includes a
source and target count. Check whether any count-based alert exists — not just job
succeeded/failed. Check whether an SLA completion time is stated anywhere in the pipeline's
documentation.

**How to Detect — Optional Confirmation:** Running a deliberate zero-row test against the
monitoring to confirm it would alert is the most reliable secondary check.

**Compliant Pattern:** Job failure notification configured with a named recipient. Volume-based
alert threshold defined (e.g., source count < 1000 triggers alert). SLA completion time stated.

**Violation Indicators:** Databricks Job with no notification settings · no volume checks in
the run log · no SLA defined anywhere.

### ✅ Compliant Patterns

**1. Job failure notification configured with named recipients**

```json
{
  "name": "silver_orders_load",
  "email_notifications": {
    "on_failure": ["data-engineering-team@calfus.com"],
    "on_success": [],
    "no_alert_for_skipped_runs": true
  }
}
```

*Why good:* A failure routes to a named team immediately — no manual log polling required.
**Transferable pattern:** a job with no failure notification is only monitored when someone
chooses to look at it — which is less reliable than automated alerting.

**2. Volume-based alert catches silent zero-row runs**

```python
source_count = staging_df.count()
target_count = spark.table("silver.orders").filter(F.col("batch_id") == batch_id).count()

log_run(batch_id=batch_id, source_count=source_count, target_count=target_count)

# Volume alert: fewer than 1000 source rows is anomalous for this pipeline
EXPECTED_MIN_ROWS = 1000
if source_count < EXPECTED_MIN_ROWS:
    alert_team(f"Low row count: {source_count} source rows (expected >= {EXPECTED_MIN_ROWS})")
```

*Why good:* A zero-row or near-zero-row run triggers an alert even if the job exits SUCCESS —
the failure mode of "upstream sent nothing" is caught by volume, not by job status.
**Transferable pattern:** a job-status alert and a volume alert serve different failure modes —
status catches crashes; volume catches silent upstream issues. Both are needed.

**3. SLA defined and linked to the monitoring alert**

```python
# SLA: silver_orders_load must complete by 03:30 UTC daily.
# If the pipeline_run_log shows no SUCCESS entry for today's batch by 03:30,
# the on-call engineer should be paged via PagerDuty rule "silver_orders_sla".
SLA_COMPLETION_HOUR_UTC = 3
SLA_COMPLETION_MINUTE_UTC = 30
```

*Why good:* The SLA is documented in-code and linked to a specific monitoring action —
not just known informally to one engineer. **Transferable pattern:** an SLA that isn't
documented and monitored is a service commitment that can only be verified after it's been
missed.

### ❌ Violation Patterns

**1. No failure notification — failures discovered when a consumer complains**

```json
{
  "name": "silver_orders_load",
  "email_notifications": {}
}
```

*Why bad:* A failure at 2:30 AM isn't discovered until a downstream consumer raises a support
ticket the next morning. **Transferable pattern:** a production pipeline with no failure
notification relies on downstream consumers as its monitoring system — which means the failure
is discovered after its impact has already propagated.

**2. Run log records status only — volume anomalies invisible**

```python
log_run(batch_id=batch_id, status="SUCCESS")
# no source_count, no target_count — a run that processed 0 rows looks identical to one that processed 1M
```

*Why bad:* A successful job that processed zero rows due to a silent upstream gap looks
identical to a healthy run. **Transferable pattern:** "job succeeded" is a necessary but not
sufficient health signal — volume checks are the second required layer.

**3. SLA implied but not documented or monitored**

```python
# Engineers "know" this pipeline needs to finish before 04:00 for the morning report.
# No SLA documented, no monitoring rule configured, no alert if it finishes at 05:00.
```

*Why bad:* An implicit SLA is only remembered when it's missed — usually during the post-
incident review. **Transferable pattern:** an undocumented SLA is indistinguishable from no
SLA from a monitoring perspective; it can only be violated, never proactively protected.

**Recommendation Templates:**
- No failure notification → "Add `email_notifications.on_failure` with at least one recipient
  to this job."
- Status-only log → "Add `source_count` and `target_count` to the run log, with a volume-
  based alert threshold."
- No SLA → "Document the SLA completion time for this pipeline and add a corresponding
  monitoring rule."

**Default Severity:** High for no failure notification (operational gap) · Medium for missing
volume check and missing SLA documentation.

**See Also:** GEN-005 (error handling & observability — the code-level signals OPS-004's
monitoring consumes) · OPS-003 (orchestration — retry configuration is the first-line response
before monitoring escalates)

---

## OPS-005 — Change Impact Assessment

**What This Rule Checks:** Before deploying a schema or pipeline logic change, downstream
consumers (tables, views, reports) are identified; a breaking-change communication procedure
exists; data lineage is reviewed; stakeholders are notified before deployment, not after.

**Why It Matters:** A column removed from a Silver table may break five Gold tables, twelve Mart
views, and eight BI reports — most of which belong to teams who weren't involved in the Silver
change. Without a lineage review, none of those teams know the change is coming.

**How to Detect — Primary:** Check whether the change ticket or design note includes a lineage
review — a list of downstream consumers identified before deployment. Check whether any
breaking changes (column removal, grain change, table rename) have a stakeholder notification
record. Check whether a test of the change was run against a lower environment before
production deployment.

**How to Detect — Optional Confirmation:** Unity Catalog's `information_schema.column_lineage`
or the workspace's data lineage view can confirm downstream consumers — useful before any
breaking change.

**Compliant Pattern:** Downstream consumers identified via lineage review before any breaking
change. Stakeholders notified. Breaking changes tested in DEV/QA before PROD. Non-breaking
changes (additive columns) deployed with lower notification burden.

**Violation Indicators:** A schema change deployed to PROD without a documented lineage review ·
a breaking change discovered by a consumer team through a broken report, not a notification.

### ✅ Compliant Patterns

**1. Lineage review documented before a breaking change is deployed**

```python
# Change: removing column 'legacy_fax_number' from gold.dim_customer
# Lineage review (Unity Catalog column_lineage, confirmed 2024-03-15):
#   Downstream consumers of 'legacy_fax_number':
#   - gold.dim_customer_v2 (being replaced — OK to remove)
#   - mart.customer_contact (updated in same deployment — OK)
#   - No BI reports reference this column (confirmed via Tableau lineage)
# Stakeholders notified: none required — column unused in active reports
```

*Why good:* The lineage review is documented in the change ticket — anyone reviewing the
deployment can see exactly which downstream consumers were checked and what the conclusion
was. **Transferable pattern:** a documented lineage review is the engineering equivalent of a
change advisory board — it forces the question "who else does this affect?" before the change,
not after.

**2. Breaking change communicated to downstream teams before deployment**

```python
# Change: grain change on silver.fact_claims — adding claim_line_id to the grain
# (one row per claim → one row per claim line item)
# Notification sent 2024-03-10 to:
#   - Finance Analytics team (mart.claims_summary rebuilt against new grain)
#   - BI team (two Tableau workbooks updated before this goes live)
# Deployment date: 2024-03-20 (10-day notice period observed)
```

*Why good:* A grain change is the most breaking possible schema change — a 10-day notice period
and confirmation that downstream teams have updated their work before deployment is exactly the
right process. **Transferable pattern:** a breaking change deployed without downstream team
notification is a production incident that looks like a change deployment.

**3. Additive change deployed with minimal notification (proportionate process)**

```python
# Change: adding column 'customer_segment' to gold.dim_customer
# Type: additive — no existing consumers affected, column is optional
# Lineage review: confirmed no existing views SELECT * from this table
# Notification: none required for additive column — change notes posted to #data-platform channel
```

*Why good:* The process is proportionate to the risk — an additive column that doesn't break
anything doesn't need the same 10-day notice period as a grain change. **Transferable pattern:**
change impact assessment is risk-tiered: breaking changes (removal, rename, grain change) get
full lineage review and notification; additive changes get a lighter confirmation that nothing
breaks.

### ❌ Violation Patterns

**1. Schema change deployed to PROD with no lineage review**

```python
# Ticket: "Remove legacy_address columns from silver.customer — no longer used"
# Deployed to PROD on 2024-03-15 without checking downstream consumers
# Result: mart.customer_360 broke immediately; Finance team raised P1 incident same day
```

*Why bad:* "No longer used by the pipeline that writes it" is not the same as "no longer used
by anything" — removing a column without a lineage review is a production incident risk.
**Transferable pattern:** every column removal is a breaking change until proven otherwise —
and "proven otherwise" requires a lineage check, not an assumption.

**2. Breaking change communicated after deployment, not before**

```python
# Column 'gross_premium' renamed to 'gross_written_premium' to match Finance Glossary
# Deployed to PROD on Monday; Finance team's weekly report broke on Monday afternoon
# Notification sent Tuesday morning: "sorry, please update your workbooks"
```

*Why bad:* Post-deployment notification isn't notification — it's an incident briefing.
**Transferable pattern:** a rename that's communicated after deployment forces every downstream
team to make emergency updates against a live production system.

**3. No environment progression — change goes directly to PROD**

```python
# Change tested only locally in a personal dev cluster
# Deployed directly to PROD without running against shared DEV or QA environment
```

*Why bad:* Issues caught in DEV/QA are bugs; issues caught in PROD are incidents — the cost
difference is an order of magnitude. **Transferable pattern:** a change that hasn't been tested
in a shared lower environment hasn't been tested for integration issues — only for the author's
specific test case.

**Recommendation Templates:**
- No lineage review → "Document a lineage review confirming which downstream consumers are
  affected before deploying this change."
- Post-deployment notification → "Move stakeholder notification to before deployment — provide
  at least [N] days' notice for breaking changes."
- No environment progression → "Run this change against the shared DEV/QA environment before
  promoting to PROD."

**Default Severity:** High for breaking change without lineage review (production incident
risk) · Medium for missing environment progression and post-deployment notification.

**See Also:** MART-003 (column contract stability at the mart layer — this rule covers the
upstream change process that governs what MART-003 can rely on) · OPS-003 (orchestration —
downstream pipeline dependencies are part of the impact map)

---

## Rule Recap

- **OPS-001** — Environment Parameterization & Secrets Management
- **OPS-002** — Recovery & Backfill Readiness
- **OPS-003** — Orchestration & Scheduling Clarity
- **OPS-004** — Monitoring & SLA Accountability
- **OPS-005** — Change Impact Assessment
