# CodeSense

**Static code review for Databricks Medallion Architecture pipelines (SQL + PySpark).**

## What It Does
Reviews pipeline source code — before execution — against a fixed rule set, flags
issues by severity, and produces structured findings suitable for PR comments, formal
review sign-off, or a PDF report. CodeSense does not generate tests or reconciliation
queries; that stays with Medallion-Test-Forge.

## Status
Built — 15-file skill package, ~12,433 lines.

## Rule Coverage

| # | Category | Scope |
|---|---|---|
| 01 | General ETL Checks | Any pipeline, any layer |
| 02 | Bronze Layer Checks | Raw ingestion |
| 03 | Silver Layer Checks | Cleansed / conformed data |
| 04 | Gold Layer Checks | Business-ready metrics |
| 05 | Dimension Table Checks | SCD Type 1/2/3/Hybrid |
| 06 | Fact Table Checks | Grain, keys, measures |
| 07 | Data Mart View Checks | Consumer-facing views |
| 08 | SQL Cross-Cutting Checks | Any SQL — always loaded |
| 09 | CDC / Incremental Checks | Change data capture |
| 10 | Notebook & Python Checks | PySpark, notebooks |
| 11 | Deployment & Ops Checks | Secrets, scheduling, monitoring |
| 12 | Red Flags & Quick Reference | Triage index (16 flags) |
| 13 | Scoring & Output Reference | Templates, decision rules |

61 rules total, severity-tiered Critical / High / Medium / Low. Files 08 and 13 load
on every review regardless of layer.

## Key Capabilities
- Batch review mode across multiple notebooks in one pass
- Decision logic runs on severity counts only — numeric scoring was built, then
  deliberately removed in favor of simpler output
- Structural/static detection only — routes to Medallion-Test-Forge when
  execution-time test generation is needed

## Genie Deployment Path
`.assistant/skills/genie-code-review-skill/`

## Maintained By
Calfus CoE

---
[← Back to all skills](../README.md)
