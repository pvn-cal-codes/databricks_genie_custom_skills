# Data Mart View Checks

Mart views are the final layer consumers interact with directly — they should be thin, clear,
and stable. These checks verify that business logic is documented, views don't re-aggregate
what Gold already computed, column contracts are stable, PII is masked at the right boundary,
and the same metric means the same thing in every mart that exposes it.

## Table of Contents

- [MART-001 — Business Logic Clarity & Documentation](#mart-001--business-logic-clarity--documentation)
- [MART-002 — View Performance & Layering](#mart-002--view-performance--layering)
- [MART-003 — Column Selection & Downstream Contract Stability](#mart-003--column-selection--downstream-contract-stability)
- [MART-004 — Security & Privacy](#mart-004--security--privacy)
- [MART-005 — Cross-Mart Data Consistency](#mart-005--cross-mart-data-consistency)
- [Quick Reviewer Self-Check](#quick-reviewer-self-check)
- [Rule Recap](#rule-recap)

---

## MART-001 — Business Logic Clarity & Documentation

**What This Rule Checks:** All business logic in Mart views is documented; complex expressions
carry comments; derived metrics reference their approved definitions; view logic is transparent
to consumers.

**Why It Matters:** A consumer who can't understand a view's logic from reading it has to
reverse-engineer its business meaning from its output — and has no way to verify it matches the
approved definition.

**How to Detect — Primary:** Check whether every non-trivial derived column carries a comment
explaining the business rule, not just the formula syntax. Check whether any metric present in
the view references the same definition as its equivalent in GLD-001. Check whether the view
could be understood by a business analyst with SQL knowledge, without requiring access to the
build notebooks.

**How to Detect — Optional Confirmation:** None — documentation presence is directly visible.

**Compliant Pattern:** Every derived metric commented with its business definition. View logic
is self-explanatory to anyone with SQL reading skills.

**Violation Indicators:** Multi-level CASE expressions with no comment · a metric name implying
a standard definition with different logic than the Gold equivalent.

### ✅ Compliant Patterns

**1. Derived metric commented with approved definition**

```sql
CREATE OR REPLACE VIEW mart.customer_performance AS
SELECT
  customer_key,
  -- Active policy count: policies with status = 'ACTIVE' only.
  -- Definition per Finance Glossary v3.2; excludes CANCELLED, EXPIRED, LAPSED.
  SUM(CASE WHEN policy_status = 'ACTIVE' THEN 1 ELSE 0 END) AS active_policy_count,
  net_premium_written  -- defined in gold.fact_premium, see GLD-001
FROM gold.dim_customer c
LEFT JOIN gold.fact_premium p ON c.customer_key = p.customer_key
GROUP BY customer_key;
```

```python
spark.sql("""
CREATE OR REPLACE VIEW mart.customer_performance AS
SELECT customer_key,
  -- Active policy count: ACTIVE only. Finance Glossary v3.2.
  SUM(CASE WHEN policy_status = 'ACTIVE' THEN 1 ELSE 0 END) AS active_policy_count,
  net_premium_written
FROM gold.dim_customer c
LEFT JOIN gold.fact_premium p ON c.customer_key = p.customer_key
GROUP BY customer_key
""")
```

*Why good:* The CASE expression's business meaning is visible alongside it — no reverse-
engineering needed. **Transferable pattern:** every derived column in a Mart view that encodes a
business rule needs the same comment discipline GLD-001 and GEN-001 require — the view is the
consumer's primary interface, so clarity here matters most.

**2. View logic decomposed into readable, meaningfully named expressions**

```sql
CREATE OR REPLACE VIEW mart.sales_summary AS
SELECT
  sale_month,
  total_sales_usd,
  total_returns_usd,
  total_sales_usd - total_returns_usd AS net_sales_usd,  -- net = gross minus returns
  net_sales_usd / NULLIF(order_count, 0) AS avg_order_value_usd  -- AoV = net per order
FROM gold.monthly_sales_summary;
```

*Why good:* Each derived expression is named to convey its meaning, and a short comment names
the business concept for any non-obvious ones. **Transferable pattern:** a view with readable
column names and minimal inline computation is self-documenting — complex logic that needs long
comments is a signal it belongs in Gold, not in the view.

**3. View surfaces a pointer to the Gold definition for passthrough metrics**

```sql
CREATE OR REPLACE VIEW mart.finance_kpis AS
SELECT
  load_month,
  net_premium_written,  -- defined in gold.fact_premium (GLD-001: Finance Glossary v3.2)
  gross_written_premium -- passthrough from gold.fact_premium
FROM gold.fact_premium;
```

*Why good:* The passthrough comment tells a consumer exactly where the definition lives without
duplicating it. **Transferable pattern:** a Mart view that only exposes Gold metrics shouldn't
re-document them inline — a pointer to the Gold definition is sufficient and keeps documentation
in one canonical place.

### ❌ Violation Patterns

**1. Complex CASE expression with no comment**

```sql
CREATE OR REPLACE VIEW mart.customer_tier AS
SELECT customer_key,
  CASE
    WHEN lifetime_value > 100000 AND active_policy_count >= 5 THEN 'PLATINUM'
    WHEN lifetime_value > 50000 OR active_policy_count >= 3 THEN 'GOLD'
    WHEN lifetime_value > 10000 THEN 'SILVER'
    ELSE 'STANDARD'
  END AS customer_tier
FROM gold.dim_customer;
```

*Why bad:* The tier thresholds and logic look like they encode a business rule, but the rule is
never stated — were those thresholds agreed with the CRM team? Are they correct?
**Transferable pattern:** any CASE expression where the values or thresholds encode a business
decision needs a comment naming that decision and its source — otherwise it's an undocumented
business rule at the highest-visibility layer.

**2. Metric in Mart has different logic than the Gold equivalent with no explanation**

```sql
-- gold.fact_premium: net_premium_written = gross_written - ceded (Finance Glossary definition)
-- mart.broker_performance: "net_premium" computed differently (no cession subtracted)
CREATE OR REPLACE VIEW mart.broker_performance AS
SELECT broker_key, SUM(gross_written_premium) AS net_premium  -- wrong name for this measure
FROM gold.fact_premium GROUP BY broker_key;
```

*Why bad:* A consumer who sees `net_premium` in this view and knows the Finance Glossary
definition will apply the wrong mental model to this number. **Transferable pattern:** same
name, different logic is a silent definition conflict — either align the logic or rename the
column to reflect what it actually is.

**3. View adds logic that belongs in Gold**

```sql
CREATE OR REPLACE VIEW mart.monthly_revenue AS
SELECT
  DATE_TRUNC('MONTH', sale_date) AS sale_month,
  SUM(sale_amount * fx_rate_to_usd) AS revenue_usd,   -- currency conversion happening in view
  NULLIF(SUM(sale_amount * fx_rate_to_usd), 0) / COUNT(DISTINCT customer_id) AS revenue_per_customer
FROM silver.fact_sales  -- querying Silver directly, not Gold
JOIN ref.fx_rates ON sale_date = fx_rates.rate_date
GROUP BY DATE_TRUNC('MONTH', sale_date);
```

*Why bad:* Currency conversion, aggregation, and derived KPI calculation in a view that queries
Silver bypasses Gold entirely. **Transferable pattern:** a view with this much business logic is
a Gold table that hasn't been materialized — the complexity belongs in Gold where it can be
tested, reconciled, and reused by other consumers.

**Recommendation Templates:**
- Undocumented CASE → "Add a comment explaining the business rule behind the tier/status logic,
  including the source of any thresholds."
- Name/logic mismatch → "Either align the formula to match the Finance Glossary definition of
  '[metric]', or rename the column to reflect what it actually measures."
- Logic in view that belongs in Gold → "Move [aggregation/conversion] to a Gold materialized
  table — a view this complex isn't maintainable or testable."

**Default Severity:** High for definition mismatches (silently wrong for any consumer who trusts
the name) · Medium for documentation gaps (maintainability risk, not direct incorrectness).

**See Also:** GLD-001 (the Gold-layer definition standard this view layer should reference) ·
MART-005 (cross-mart consistency — same metric, same definition)

---

## MART-002 — View Performance & Layering

**What This Rule Checks:** Views pull from pre-aggregated Gold layers, not Silver or Bronze;
views don't contain complex computations that should be materialized; views don't layer
excessively (view on a view on a view).

**Why It Matters:** A view that aggregates from Silver runs the full aggregation on every query —
at scale, this means every report refresh re-computes the same 5-hour aggregation from scratch.

**How to Detect — Primary:** Check whether the view's FROM clause references Silver, Bronze, or
other non-Gold tables — if so, check whether that's justified by a documented reason. Check
whether the same view definition would perform acceptably if queried by 10 BI reports
simultaneously. Check whether views reference other views (view stacking).

**How to Detect — Optional Confirmation:** The view's `EXPLAIN` plan or query profile in
Databricks will reveal the full scan+aggregate cost — useful secondary confirmation.

**Compliant Pattern:** Views query Gold materialized tables. Any aggregation needed was
materialized in Gold, not deferred to the view. No more than one level of view on view.

**Violation Indicators:** FROM `silver.` or `bronze.` in a Mart view · heavy aggregation
(`GROUP BY`, `COUNT`, `SUM`) directly in the view · view that references another view.
*(Maps to Red Flag #11.)*

### ✅ Compliant Patterns

**1. View queries pre-aggregated Gold, no re-aggregation needed**

```sql
CREATE OR REPLACE VIEW mart.monthly_sales AS
SELECT sale_month, region_name, total_sales_usd, order_count
FROM gold.monthly_sales_by_region;
-- gold.monthly_sales_by_region is a materialized table; this view just selects/renames
```

```python
spark.sql("""
CREATE OR REPLACE VIEW mart.monthly_sales AS
SELECT sale_month, region_name, total_sales_usd, order_count
FROM gold.monthly_sales_by_region
""")
```

*Why good:* The aggregation was done once at Gold materialization; the view is a thin projection.
**Transferable pattern:** a mart view should be a selection/filtering/renaming layer over Gold,
not a computation layer — computation belongs in Gold where it can be materialized and monitored.

**2. Heavy calculation materialized in Gold, view exposes the result**

```sql
-- gold.customer_ltv: materialized table with full LTV calculation (runs nightly)
CREATE OR REPLACE VIEW mart.crm_customer_360 AS
SELECT c.customer_id, c.name, c.region, ltv.lifetime_value_usd
FROM gold.dim_customer c LEFT JOIN gold.customer_ltv ltv ON c.customer_key = ltv.customer_key;
-- no heavy computation in this view
```

*Why good:* The expensive LTV calculation is materialized at Gold — the view pays zero
computation cost per query. **Transferable pattern:** any calculation that takes more than a
second to compute should be materialized in Gold, not deferred to a view that runs on every
report refresh.

**3. No view stacking — direct reference to Gold**

```sql
-- mart.sales_summary → gold.monthly_sales (direct — one layer only)
CREATE OR REPLACE VIEW mart.sales_summary AS SELECT * FROM gold.monthly_sales WHERE region != 'TEST';
-- NOT: mart.sales_summary → mart.other_view → gold.monthly_sales (stacked)
```

*Why good:* One layer of view over Gold is maintainable; two or more layers become hard to trace
and profile. **Transferable pattern:** every additional view layer adds opacity and potential
performance degradation — mart views should be directly over Gold, not over other mart views.

### ❌ Violation Patterns

**1. View aggregates directly from Silver**

```sql
CREATE OR REPLACE VIEW mart.monthly_revenue AS
SELECT DATE_TRUNC('MONTH', sale_date) AS sale_month, SUM(sale_amount_usd) AS revenue_usd
FROM silver.fact_sales  -- aggregating from Silver, not Gold
GROUP BY DATE_TRUNC('MONTH', sale_date);
```

```python
spark.sql("""
CREATE OR REPLACE VIEW mart.monthly_revenue AS
SELECT date_trunc('MONTH', sale_date) AS sale_month, SUM(sale_amount_usd) AS revenue_usd
FROM silver.fact_sales GROUP BY date_trunc('MONTH', sale_date)
""")
```

*Why bad:* Every report that queries this view re-runs the full Silver aggregation from scratch.
**Transferable pattern:** a view that aggregates Silver is a Gold table missing its
materialization step — the aggregation cost is paid on every query instead of once at load time.

**2. Complex computation deferred to view — expensive per-query**

```sql
CREATE OR REPLACE VIEW mart.customer_score AS
SELECT c.customer_key,
  (p.active_policy_count * 10) + (LTV * 0.001) + (DATEDIFF(CURRENT_DATE(), c.first_purchase_date) * 0.1) AS customer_score
FROM gold.dim_customer c
LEFT JOIN (SELECT customer_key, COUNT(*) AS active_policy_count
  FROM gold.fact_policy WHERE status = 'ACTIVE' GROUP BY customer_key) p ON c.customer_key = p.customer_key
LEFT JOIN gold.customer_ltv ltv ON c.customer_key = ltv.customer_key;
-- inline subquery aggregation + formula computed on every query
```

*Why bad:* The inline subquery re-aggregates active policies and the score is recomputed on every
query. **Transferable pattern:** any computation involving a subquery aggregation should be
materialized at Gold — the view layer is not the right place to compute something this expensive.

**3. View stacked on another view**

```sql
-- mart.sales_summary → mart.base_sales_view → gold.fact_sales
CREATE OR REPLACE VIEW mart.sales_summary AS
SELECT * FROM mart.base_sales_view WHERE region = 'APAC';
-- mart.base_sales_view is itself a view over gold
```

*Why bad:* Debugging a performance issue on `mart.sales_summary` now requires tracing through
two view definitions. **Transferable pattern:** stacked views compound debugging complexity;
use views only as a direct, single-step layer over materialized Gold tables.

**Recommendation Templates:**
- Aggregates from Silver → "Materialize [aggregation] as a Gold table run on a schedule; the
  view should query the Gold table, not re-aggregate Silver."
- Complex computation in view → "Move [formula/subquery] to a Gold materialized table so the
  computation runs once at load, not once per query."
- Stacked views → "Rewrite [mart.view] to reference Gold directly rather than through
  [mart.base_view]."

**Default Severity:** Medium, uniform — performance issues don't produce wrong results, but
they compound at scale and affect every consumer of the mart.

**See Also:** GEN-006 (performance & scalability generally) · GLD-002 (Gold-layer aggregation
that should precede mart views)

---

## MART-003 — Column Selection & Downstream Contract Stability

**What This Rule Checks:** Views expose only needed columns; column names are stable and
semantically consistent; breaking changes (removal, rename) are communicated before deployment.

**Why It Matters:** A BI report that breaks silently because a mart view column was renamed or
removed doesn't show an error — it just stops showing data, which is often discovered only when
a stakeholder notices.

**How to Detect — Primary:** Check whether the view selects specific columns (not `SELECT *`)
and whether any column removed or renamed in a recent change was also updated in downstream
consumers. Check whether column names are consistent with their Gold counterparts where the
same metric is exposed.

**How to Detect — Optional Confirmation:** Unity Catalog's `information_schema.column_lineage`
can confirm which downstream consumers reference a given column — useful before any breaking change.

**Compliant Pattern:** Explicit column list in the view definition. Column names match Gold
counterparts. No breaking changes deployed without a deprecation notice or dual-column period.

**Violation Indicators:** `SELECT *` in a mart view · a column renamed without a parallel
rename in downstream consumers.

### ✅ Compliant Patterns

**1. Explicit column selection with consistent names**

```sql
CREATE OR REPLACE VIEW mart.customer_kpis AS
SELECT
  c.customer_id,
  c.name AS customer_name,  -- consistent with gold.dim_customer's column naming
  c.region AS customer_region,
  kpi.net_premium_written,  -- same name as in gold.fact_premium
  kpi.active_policy_count
FROM gold.dim_customer c LEFT JOIN gold.customer_kpis kpi ON c.customer_key = kpi.customer_key;
```

*Why good:* Every column is explicitly named — a schema change in Gold doesn't silently
propagate to the view via `SELECT *`. **Transferable pattern:** explicit column lists in mart
views create a stable interface — consumers know exactly what columns exist and their view
breaks loudly (DDL error) rather than silently (empty or missing column) if the source changes.

**2. Deprecated column kept during a transition period**

```sql
-- Transitional: 'revenue' renamed to 'net_sales_usd' per finance rebranding.
-- Both columns available until Q2; 'revenue' will be dropped after all reports are updated.
CREATE OR REPLACE VIEW mart.sales_kpis AS
SELECT sale_month, net_sales_usd, net_sales_usd AS revenue  -- both names for transition
FROM gold.monthly_sales;
```

*Why good:* Both the old and new column name exist simultaneously during a migration window —
existing reports don't break while new reports adopt the correct name. **Transferable pattern:**
a parallel-column period is the safest way to rename a column in a mart view that already has
consumers.

**3. Column list reviewed against known consumers before any removal**

```sql
-- Pre-change checklist comment in the change ticket:
-- Checked Unity Catalog lineage: 'gross_revenue' used in 3 reports (CRM dashboard, Finance P&L, Board KPI).
-- All three updated before this view change is deployed.
CREATE OR REPLACE VIEW mart.revenue_summary AS
SELECT sale_month, net_sales_usd  -- 'gross_revenue' removed after confirmed consumer updates
FROM gold.monthly_sales;
```

*Why good:* The lineage check is documented before the change — nothing breaks silently.
**Transferable pattern:** reviewing downstream lineage before any column removal or rename is
the minimum change-control process for a mart layer that already has consumers.

### ❌ Violation Patterns

**1. `SELECT *` in a mart view**

```sql
CREATE OR REPLACE VIEW mart.customer_360 AS SELECT * FROM gold.dim_customer;
```

```python
spark.sql("CREATE OR REPLACE VIEW mart.customer_360 AS SELECT * FROM gold.dim_customer")
```

*Why bad:* A new column added to `gold.dim_customer` (say, `ssn_masked`) now immediately
appears in the mart view without any review — potentially exposing PII or breaking downstream
schema expectations. **Transferable pattern:** `SELECT *` in a mart view gives up control of
the view's column contract entirely — every Gold schema change propagates to every consumer
immediately and silently.

**2. Column renamed without updating downstream consumers**

```sql
-- Previous view: ... net_premium_written AS total_premium ...
-- New view (column renamed to match Finance Glossary):
CREATE OR REPLACE VIEW mart.broker_summary AS
SELECT broker_key, net_premium_written  -- 'total_premium' removed; BI reports still reference it
FROM gold.fact_premium;
```

*Why bad:* Every BI report that references `total_premium` by name now returns an error or
empty results. **Transferable pattern:** renaming a column in a live mart view is a breaking
change — no different from a REST API removing a field without a deprecation version.

**3. Column removed with no deprecation notice**

```sql
-- Previous view had: customer_id, name, region, legacy_segment
-- New view: legacy_segment silently dropped
CREATE OR REPLACE VIEW mart.customer_kpis AS
SELECT customer_id, name, region FROM gold.dim_customer;
-- legacy_segment removed; any report using it now returns an error
```

*Why bad:* A single column removal can take down multiple reports without any warning.
**Transferable pattern:** any column that has been in production long enough to have consumers
needs a planned removal process — ideally with a null/deprecated version before full removal.

**Recommendation Templates:**
- `SELECT *` → "Replace `SELECT *` with an explicit column list to control the mart view's
  public interface."
- Silent rename → "Provide both old and new column names during a transition period before
  removing the old name."
- Silent removal → "Check Unity Catalog lineage for downstream consumers of [column] before
  removing it."

**Default Severity:** High, uniform — silent breaking changes in mart views affect every
connected report or tool without any code error that could be caught in review.

**See Also:** MART-005 (cross-mart consistency — column naming stability depends on consistent
definitions across marts)

---

## MART-004 — Security & Privacy

**What This Rule Checks:** PII and sensitive columns are masked at the view layer; row-level
security is applied where data scope must be consumer-specific.

**Why It Matters:** A mart view is the layer most BI tools and analysts directly query — it's
the enforcement boundary for PII exposure, not the Gold layer that only data engineers typically
access. Masking that isn't applied here means every consumer of the view sees the plain value.

*Note: GLD-008 establishes that PII should ideally be masked at the Gold layer too. MART-004
is the view-level enforcement point — both layers are important, with Gold protecting DE-level
access and Mart protecting consumer-level access.*

**Sensitive column types:** name, email, phone, address, government IDs, bank account / payment
details, health data, salary / compensation data.

**How to Detect — Primary:** Check whether any sensitive column type appears in the view's
SELECT list in unmasked form. Check whether the view applies any row-level filtering based on
the querying user's role or attributes. Check whether Unity Catalog column masking is applied
at the view level for sensitive columns.

**How to Detect — Optional Confirmation:** `DESCRIBE EXTENDED view.column` confirms whether a
masking policy is attached.

**Compliant Pattern:** Sensitive columns masked via hash/tokenization or Unity Catalog column
masking. Row-level security applied via `WHERE current_user() IN (...)` or a Unity Catalog
row filter.

**Violation Indicators:** Plain `email`, `phone`, `ssn`, or similar columns in the `SELECT`
list with no masking policy. *(Maps to Red Flag #13.)*

### ✅ Compliant Patterns

**1. PII masked at view definition using hashing**

```sql
CREATE OR REPLACE VIEW mart.customer_contact AS
SELECT
  customer_id,
  name,
  sha2(email, 256) AS email_token,  -- email pseudonymized; not reversible at view level
  sha2(phone, 256) AS phone_token,
  region
FROM gold.dim_customer;
```

```python
spark.sql("""
CREATE OR REPLACE VIEW mart.customer_contact AS
SELECT customer_id, name,
  sha2(email, 256) AS email_token,
  sha2(phone, 256) AS phone_token,
  region
FROM gold.dim_customer
""")
```

*Why good:* Email and phone are tokenized — consumers can use tokens for matching/joining but
can't reverse them to the original value. **Transferable pattern:** pseudonymization at the view
layer provides a usable token for analytics without exposing the real value — the appropriate
pattern for columns needed for joins but not for direct display.

**2. Row-level security applied via user-role filter**

```sql
CREATE OR REPLACE VIEW mart.my_team_performance AS
SELECT * FROM gold.fact_sales
WHERE region = (
  SELECT region FROM ref.user_region_mapping WHERE user_email = current_user()
);
-- each user only sees their own region's data
```

```python
spark.sql("""
CREATE OR REPLACE VIEW mart.my_team_performance AS
SELECT * FROM gold.fact_sales
WHERE region = (
  SELECT region FROM ref.user_region_mapping WHERE user_email = current_user()
)
""")
```

*Why good:* The view enforces data scope at query time — no consumer can see other regions
regardless of how they query. **Transferable pattern:** `current_user()` in a view's `WHERE`
clause implements per-user row security without Unity Catalog row filters — a workable pattern
for simpler access models.

**3. Unity Catalog column masking applied to sensitive column**

```sql
-- Unity Catalog: column masking policy applied to 'ssn' column in the view
ALTER VIEW mart.customer_identity ALTER COLUMN ssn
SET MASK ssn_masking_policy;
-- non-DE-team roles see a masked value; DE team sees plain ssn
```

*Why good:* Role-based masking enforced at the column level — the same column shows different
values to different roles without requiring separate views. **Transferable pattern:** Unity
Catalog column masking is more maintainable than building separate "masked" and "unmasked" views
— one view, role-aware values.

### ❌ Violation Patterns

**1. Plain PII column in mart view with no masking**

```sql
CREATE OR REPLACE VIEW mart.customer_profile AS
SELECT customer_id, name, email, phone, address
FROM gold.dim_customer;
-- every analyst and BI tool that queries this view sees plain email, phone, address
```

```python
spark.sql("""
CREATE OR REPLACE VIEW mart.customer_profile AS
SELECT customer_id, name, email, phone, address FROM gold.dim_customer
""")
```

*Why bad:* `email` and `phone` are in plain text — every BI tool user can export a full customer
contact list. **Transferable pattern:** plain PII in a mart view is accessible to anyone who
can query the view — which is typically a much broader group than the Gold layer's audience.

**2. Masking only in some views — consistent enforcement missing**

```sql
-- mart.customer_contact: email masked ✓
-- mart.customer_360: email NOT masked ✗ — same Gold table, different view, different treatment
CREATE OR REPLACE VIEW mart.customer_360 AS
SELECT customer_id, name, email, lifetime_value  -- email unmasked here
FROM gold.dim_customer LEFT JOIN gold.customer_ltv ON ...;
```

*Why bad:* Email is protected in one mart but exposed in another — a consumer who knows about
`mart.customer_360` bypasses the masking in `mart.customer_contact`.
**Transferable pattern:** PII masking needs consistent application across every mart view that
exposes the same column — partial coverage leaves a bypass path.

**3. No row-level security on a consumer-specific dataset**

```sql
CREATE OR REPLACE VIEW mart.broker_performance AS
SELECT broker_id, total_premium, commission_earned FROM gold.fact_broker_performance;
-- every broker can see every other broker's performance data
```

*Why bad:* Broker A can see Broker B's commission and performance figures — this is a data
isolation failure, not just a preference. **Transferable pattern:** any mart view over data with
natural consumer-level isolation (broker sees own data, manager sees team data) needs row-level
security — without it, cross-consumer leakage is a single query away.

**Recommendation Templates:**
- Plain PII → "Apply masking to [email/phone/ssn] in this view — either hash/tokenize, apply a
  Unity Catalog masking policy, or remove the column if consumers don't need it."
- Inconsistent masking → "Apply the same masking pattern to [column] in [mart.other_view] for
  consistent enforcement."
- No row security → "Add a `WHERE current_user()` filter or a Unity Catalog row filter so each
  consumer only sees their own data."

**Default Severity:** Critical, uniform — matches Red Flag #13's anchor; plain PII in a mart
view is accessible to the broadest audience in the stack.

**See Also:** GLD-008 (Gold-layer PII — the upstream protection point) · OPS-001 (access
control at the operational/deployment level)

---

## MART-005 — Cross-Mart Data Consistency

**What This Rule Checks:** The same metric computed in multiple Mart views uses the same
definition and logic; naming is consistent; consumers don't see different values for the same
KPI depending on which mart they query.

**Why It Matters:** When "revenue" in the CRM mart is $1.2M and "revenue" in the Finance mart is
$1.1M — and no one knows why — leadership has to choose which number to trust, usually in a
meeting where the engineering team isn't present.

**How to Detect — Primary:** Check whether any metric appearing in this view also appears in
other mart views. If so, check whether both definitions reference the same Gold source and use
the same formula. Check whether any divergence is documented as intentional (different scope,
different business use case).

**How to Detect — Optional Confirmation:** A `DESCRIBE VIEW` comparison across mart views using
the same metric name is a quick way to surface formula divergence.

**Compliant Pattern:** Metrics shared across marts point to the same Gold source. A documented
exception exists for any deliberate divergence, naming the business reason.

**Violation Indicators:** Same metric name, different formula or different source table, in two
Mart views · no documentation explaining why two marts compute the same concept differently.
*(Maps to Red Flag #11.)*

### ✅ Compliant Patterns

**1. Both marts reference the same Gold source for a shared metric**

```sql
-- mart.crm_performance: references gold.fact_premium for net_premium_written
-- mart.finance_kpis: also references gold.fact_premium for net_premium_written
-- Both views query the same Gold table — same metric, same value, regardless of which mart is queried.
CREATE OR REPLACE VIEW mart.crm_performance AS
SELECT broker_key, net_premium_written FROM gold.fact_premium;

CREATE OR REPLACE VIEW mart.finance_kpis AS
SELECT load_month, SUM(net_premium_written) AS total_net_premium FROM gold.fact_premium GROUP BY load_month;
```

*Why good:* Both views pull from the same Gold table — if the Gold definition changes, both
views update simultaneously. **Transferable pattern:** the canonical definition of any metric
belongs in one Gold table; mart views should reference that table, not independently compute
the same thing.

**2. Divergence between marts is documented with a business justification**

```sql
-- mart.sales_crm: uses 'net_sales' = total_sales - returns (standard definition)
-- mart.sales_ops: uses 'net_sales' = total_sales - returns - adjustments (operations uses adjustments)
-- Documented in Data Catalog: both are correct within their business context.

CREATE OR REPLACE VIEW mart.sales_ops AS
-- Note: 'net_sales' here includes operational adjustments per Ops team definition.
-- See Finance Glossary divergence note: ops-net-sales-definition.confluence
SELECT sale_month, total_sales - returns - adjustments AS net_sales FROM gold.fact_sales_ops;
```

*Why good:* The comment makes the divergence explicit and links to where it's documented — a
consumer who queries both marts knows the difference is intentional, not a bug.
**Transferable pattern:** intentional metric divergence between marts is only safe if documented
— "both are right for their audience" is a valid design, but it must be stated somewhere.

**3. Shared metric utility view reduces divergence risk**

```sql
-- Single source of truth for 'net_premium_written' at mart layer
CREATE OR REPLACE VIEW mart._shared_premium_base AS
SELECT customer_key, broker_key, load_month, net_premium_written
FROM gold.fact_premium;

-- Both marts reference the shared base
CREATE OR REPLACE VIEW mart.crm_premium AS SELECT * FROM mart._shared_premium_base WHERE ...;
CREATE OR REPLACE VIEW mart.finance_premium AS SELECT * FROM mart._shared_premium_base WHERE ...;
```

*Why good:* A shared base view means both consumer marts get exactly the same columns from the
same source — metric drift between them is impossible. **Transferable pattern:** when multiple
marts need the same base metric, a shared intermediate mart view is preferable to independent
definitions that can drift.

### ❌ Violation Patterns

**1. Same metric name, different formula, no documentation**

```sql
-- mart.crm_summary: net_premium = gross_premium - ceded_premium
CREATE OR REPLACE VIEW mart.crm_summary AS
SELECT customer_key, gross_premium - ceded_premium AS net_premium FROM gold.fact_premium;

-- mart.ops_dashboard: net_premium = gross_premium (different definition, same name, no comment)
CREATE OR REPLACE VIEW mart.ops_dashboard AS
SELECT customer_key, gross_premium AS net_premium FROM gold.fact_premium;
```

*Why bad:* CRM reports $800K net premium and Ops reports $1M for the same period — neither
stakeholder knows why they disagree, and both believe their number is correct.
**Transferable pattern:** the same column name with different logic in two mart views is the
most common source of cross-team "the numbers don't match" discussions in management reporting.

**2. Same metric from different source tables**

```sql
-- mart.finance_kpis: SUM(net_premium_written) from gold.fact_premium
-- mart.crm_performance: SUM(collected_premium) from silver.fact_claims (incorrect source, wrong metric)
CREATE OR REPLACE VIEW mart.crm_performance AS
SELECT broker_key, SUM(collected_premium) AS net_premium  -- wrong source table
FROM silver.fact_claims GROUP BY broker_key;
```

*Why bad:* Even if both columns are called `net_premium`, they come from different sources and
represent different business concepts. **Transferable pattern:** sourcing the same-named metric
from a different table is a definition divergence disguised as a naming convergence.

**3. No cross-mart consistency review in the change process**

```sql
-- mart.crm_summary updated to use a new Gold table; mart.finance_kpis still references the old one.
-- No review step checked whether other marts needed the same update.
CREATE OR REPLACE VIEW mart.crm_summary AS
SELECT customer_key, net_premium_written FROM gold.fact_premium_v2;  -- updated
-- mart.finance_kpis still references gold.fact_premium (old table, not updated)
```

*Why bad:* One mart moved to the new data source; the other didn't — now CRM and Finance report
different totals from the same time period. **Transferable pattern:** any Gold-layer source
change that affects a shared metric requires a cross-mart audit before deployment.

**Recommendation Templates:**
- Same name, different formula → "Align [metric name] definitions across [mart A] and [mart B],
  or rename the variant to reflect its different scope and document the distinction."
- Different source tables → "Both marts should reference the same Gold source for [metric] —
  currently using [table A] and [table B] respectively."
- No cross-mart review → "Add a cross-mart consistency check to the change process for any
  Gold-layer change affecting shared metrics."

**Default Severity:** High, uniform — cross-mart inconsistency erodes stakeholder trust in
all analytical data when discovered.

**See Also:** MART-001 (business logic documentation — the first step to preventing divergence) ·
GLD-001 (canonical Gold definitions that all mart views should reference)

---

## Quick Reviewer Self-Check

Before a deeper read, these should have quick answers:

- Does the view query Gold, not Silver or Bronze?
- Is PII masked in the view's SELECT list?
- Does this mart compute any metric already present in another mart — and if so, is the formula the same?
- Does the view use an explicit column list, not `SELECT *`?
- Is any complex CASE or derived column commented with its business definition?

---

## Rule Recap

- **MART-001** — Business Logic Clarity & Documentation
- **MART-002** — View Performance & Layering
- **MART-003** — Column Selection & Downstream Contract Stability
- **MART-004** — Security & Privacy
- **MART-005** — Cross-Mart Data Consistency
