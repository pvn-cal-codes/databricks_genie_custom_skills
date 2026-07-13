# Medallion-Test-Forge

**Medallion layer unit testing for Databricks pipelines.**

## What It Does
Given a project, environment (DEV/QA), and one or more Medallion layers/tables,
Medallion-Test-Forge loads the matching layer-specific test reference(s), generates
unit test cases and validation checklists, runs entry/exit gate logic, and produces
a branded Excel and PDF report of results.

## Status
Built. Workspace-only (DEV/QA) — not intended for production use.

## Reference Coverage

| File | Covers |
|---|---|
| 01 | Bronze layer tests |
| 02 | Silver layer tests |
| 03 | Gold layer tests |
| 04 | CDC / incremental tests |
| 05 | Business logic tests |
| 06 | Data quality tests |
| 07 | Naming & datatype tests |

## Key Capabilities
- Auto-detects the relevant layer(s) from the tables named in the prompt
- Supports single-table, multi-table same-layer, and multi-layer requests in one run
- Outputs both Excel and PDF reports, Calfus-branded (logo embedded as base64 to
  avoid Databricks path-resolution issues)
- Timestamped filenames (`YYYYMMDD_HHMMSS`) prevent overwriting prior runs

## Genie Deployment Path
`.assistant/skills/genie-unit-test-generator/`

## Maintained By
Calfus CoE

---
[← Back to all skills](../README.md)
