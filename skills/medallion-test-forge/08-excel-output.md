# Excel Test Report — Output Specification

## Required Libraries
Install these libraries before creating reports: `openpyxl`, `reportlab`

---

## Workbook Structure

Always-present sheets (every run, in this order):
1. Summary Dashboard
2. [Layer sheets — only if tested: Bronze Tests / Silver Tests / Gold Tests / CDC & Incremental]
3. Business Logic
4. Data Quality
5. Naming & Data Types
6. Table Profiles
7. Sign-off & Completion

Do NOT create blank sheets for untested layers.

---

## How Genie Uses This Template

1. All data in the DATA SECTION comes from actual SQL execution in Step 4.5 — no guessing, no placeholders left empty
2. TEST_DATA tuples contain real Pass/Fail/Blocked statuses from executed validation SQL
3. SAMPLE_RECORDS contains all 10 rows from `SELECT * FROM table ORDER BY RAND() LIMIT 10` — executed and collected in Step 4.5
4. COLUMN_STATS comes from DESCRIBE EXTENDED + profiling queries — executed in Step 4.5
5. Do NOT modify the TEMPLATE SECTION
6. Run the complete script — all formatting, colors, row heights, column widths are handled
7. Summary Dashboard values are computed dynamically from TEST_DATA — never hardcoded

---

## File Naming Convention

```
[ProjectName]_[Environment]_[YYYYMMDD].xlsx
Example: MCSReports_DEV_20260521_143022.xlsx
```
- ProjectName: exactly as provided, spaces replaced with underscores
- Environment: DEV / QA / PROD — always uppercase
- Timestamp suffix (HHMMSS) ensures no overwrites on same-day re-runs

---

## Complete Generation Script

```python
# ═══════════════════════════════════════════════════════════════════
# STEP 0: Install required libraries
# ═══════════════════════════════════════════════════════════════════
import subprocess, sys

def install_dependencies():
    for lib in ['openpyxl', 'reportlab']:
        try:
            __import__(lib)
        except ImportError:
            subprocess.check_call([sys.executable, "-m", "pip", "install", lib, "--quiet"])
            print(f"✅ {lib} installed")

install_dependencies()

# ═══════════════════════════════════════════════════════════════════
# DATA SECTION — Genie fills all {{PLACEHOLDERS}} from test execution
# ═══════════════════════════════════════════════════════════════════

PROJECT    = '{{PROJECT_NAME}}'       # e.g. 'MCS Reports'
ENV        = '{{ENVIRONMENT}}'        # DEV / QA / PROD
ENGINEER   = '{{ENGINEER_NAME}}'      # auto from Genie session
EXEC_DATE  = '{{EXECUTION_DATE}}'     # e.g. '2026-05-21'
SPRINT     = '{{SPRINT_RELEASE}}'     # e.g. '[SPRINT/RELEASE]'
LAYER      = '{{LAYERS_TESTED}}'      # e.g. 'Gold'

# One dict per table. Populate from Unity Catalog at runtime.
# row_count, col_count, size, last_updated from Unity Catalog metadata.
TABLES = [
    # {'name': 'schema.table_name', 'short': 'table_name',
    #  'row_count': 200, 'col_count': 23,
    #  'size': '~48 KB', 'last_updated': '2026-05-21'}
    {{TABLE_DICTS}}
]

# Column stats per table. Populate from DESCRIBE EXTENDED + profiling queries.
# Each tuple: (col_name, data_type, 'rows/nulls', min_val, max_val, avg_val, distinct_count)
COLUMN_STATS = {
    # 'table_short_name': [
    #     ('order_id', 'STRING', '200/0', 'N/A', 'N/A', 'N/A', '200'),
    #     ('open_date', 'DATE', '200/0', '2024-01-03', '2026-05-15', 'N/A', '195'),
    # ],
    {{COLUMN_STATS_DICT}}
}

# MANDATORY: Before filling this placeholder, execute the following query for EACH table:
#   SELECT * FROM <fully_qualified_table_name> ORDER BY RAND() LIMIT 10
# Collect ALL 10 rows returned and populate them here as a list of dicts.
# Each dict key = column name, each dict value = cell value as string.
# Do NOT put fewer than 10 rows unless the table has fewer than 10 rows total.
# Do NOT leave as placeholder or empty list if the table exists and has data.
# Set to [] ONLY if the query fails or the table is not accessible.
SAMPLE_RECORDS = {
    # Example with 10 rows (truncated here for brevity — always include all 10):
    # 'fact_service_order': [
    #     {'order_id': 'SO-001', 'open_date': '2024-01-03', 'sr_type': 'PM', 'est_labor_cost': '312.75'},
    #     {'order_id': 'SO-002', 'open_date': '2024-01-05', 'sr_type': 'CM', 'est_labor_cost': '450.00'},
    #     ... 8 more rows ...
    # ],
    {{SAMPLE_RECORDS_DICT}}
}

# One tuple per test case — populated from ACTUAL SQL EXECUTION in Step 4.5.
# Every test case must have a real status (Pass/Fail/Blocked).
# Status = 'Not Run' only if SQL could not be generated — should be rare.
# Index:  0=test_id, 1=category, 2=priority, 3=test_case, 4=what_was_tested,
#         5=status, 6=technical_blocker, 7=issue_actual_result,
#         8=suggested_corrective_action, 9=actual_corrective_action,
#         10=comments, 11=table (fully qualified name matching TABLES[n]['name'])
# IMPORTANT: always include index 11 (table name) — used for per-table stats and routing
# Example (Pass):  ('GLD-FSO-001','Naming','High','fact_ prefix','fact_service_order check',
#                   'Pass','','','','','','gold.fact_service_order')
# Example (Fail):  ('GLD-FSO-013','Data Quality','High','Date logic','resolve_date >= open_date',
#                   'Fail','','40 orders have resolve_date < open_date',
#                   'Investigate and fix in Silver layer','','','gold.fact_service_order')
# Example (Block): ('GLD-FSO-009','Business Logic','Critical','Formula inv_total','inv_total formula',
#                   'Blocked','Silver source table not found via Unity Catalog lineage',
#                   '','Re-run after registering Unity Catalog lineage','','','gold.fact_service_order')
# status: 'Pass'|'Fail'|'Blocked'|'Not Run'|'In Progress'
# priority: 'Critical'|'High'|'Medium'|'Low'
# technical_blocker: technical reason only when status='Blocked'. Never human language.
TEST_DATA = [
    {{TEST_CASE_TUPLES}}
]

# Derives automatically from TEST_DATA where status='Blocked'.
# (test_id, blocking_reason, priority, table_short, resolution_action)
OUTSTANDING_ITEMS = [
    {{OUTSTANDING_ITEM_TUPLES}}
]

# Layers actually tested — determines which layer sheets to create
LAYERS_IN_SCOPE = ['{{LAYER_1}}']  # e.g. ['Gold'] or ['Bronze', 'Silver', 'Gold']

# ═══════════════════════════════════════════════════════════════════
# TEMPLATE SECTION — Do NOT modify below this line
# ═══════════════════════════════════════════════════════════════════

import openpyxl
from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.drawing.image import Image as XLImage
import base64, io, os
from datetime import datetime

# ── Color palette ──────────────────────────────────────────────────
C = {
    'navy':     '1F3864', 'navy_lt':  '2E75B6', 'navy_bg':  'EEF2F8',
    'tbl_bg':   '203864', 'total_bg': 'D6DCE4', 'alt_bg':   'F4F6FA',
    'pass_bg':  'C6EFCE', 'pass_fg':  '276221',
    'fail_bg':  'FFC7CE', 'fail_fg':  '9C0006',
    'block_bg': 'FFEB9C', 'block_fg': '7B5200',
    'notrun_bg':'F2F2F2', 'notrun_fg':'666666',
    'prog_bg':  'DDEBF7', 'prog_fg':  '1F3864',
    'crit_bg':  'FF0000', 'crit_fg':  'FFFFFF',
    'high_bg':  'FF6600', 'high_fg':  'FFFFFF',
    'med_bg':   '2E75B6', 'med_fg':   'FFFFFF',
    'low_bg':   '70AD47', 'low_fg':   'FFFFFF',
    'hdr_bg':   '1F3864', 'hdr_fg':   'FFFFFF',
    'white':    'FFFFFF',
}

# Logo loaded from file at runtime — see Row 1 banner code below

def fill(h): return PatternFill('solid', fgColor=h)
def mk_font(h, bold=False, sz=10): return Font(color=h, bold=bold, size=sz, name='Arial')
def center(): return Alignment(horizontal='center', vertical='center', wrap_text=True)
def left():   return Alignment(horizontal='left',   vertical='center', wrap_text=True)
def bdr():
    s = Side(style='thin', color='BFBFBF')
    return Border(left=s, right=s, top=s, bottom=s)

def sc(cell, bg=None, fg='1a1a1a', bold=False, sz=10, align='left'):
    if bg: cell.fill = fill(bg)
    cell.font = mk_font(fg, bold=bold, sz=sz)
    cell.alignment = center() if align == 'center' else left()
    cell.border = bdr()

def hdr(ws, row, cols, texts, bg='1F3864', fg='FFFFFF'):
    for col, txt in zip(cols, texts):
        c = ws.cell(row=row, column=col, value=txt)
        sc(c, bg=bg, fg=fg, bold=True, align='center')

def status_style(s):
    return {'Pass':(C['pass_bg'],C['pass_fg']), 'Fail':(C['fail_bg'],C['fail_fg']),
            'Blocked':(C['block_bg'],C['block_fg']), 'Not Run':(C['notrun_bg'],C['notrun_fg']),
            'In Progress':(C['prog_bg'],C['prog_fg'])}.get(s,(C['white'],'1a1a1a'))

def priority_style(p):
    return {'Critical':(C['crit_bg'],C['crit_fg']), 'High':(C['high_bg'],C['high_fg']),
            'Medium':(C['med_bg'],C['med_fg']), 'Low':(C['low_bg'],C['low_fg'])}.get(p,(C['white'],'1a1a1a'))

# ── Compute summary stats from TEST_DATA (never hardcode) ──────────
total    = len(TEST_DATA)
passed   = sum(1 for t in TEST_DATA if t[5] == 'Pass')
failed   = sum(1 for t in TEST_DATA if t[5] == 'Fail')
blocked  = sum(1 for t in TEST_DATA if t[5] == 'Blocked')
not_run  = sum(1 for t in TEST_DATA if t[5] == 'Not Run')
pass_rate = round(passed / total * 100, 1) if total else 0
crit_total  = sum(1 for t in TEST_DATA if t[2] == 'Critical')
crit_passed = sum(1 for t in TEST_DATA if t[2] == 'Critical' and t[5] == 'Pass')

# Per-table stats computed dynamically
# TEST_DATA tuple index 11 = table name (optional, added by Genie)
# Falls back to matching short name against test_id or what_was_tested
table_stats = {}
for tbl in TABLES:
    short = tbl['short']
    full  = tbl['name']
    def match_table(t, short=short, full=full):
        # Index 11 = table field if present
        if len(t) > 11 and t[11]:
            return t[11] == full or t[11] == short or short.lower() in t[11].lower()
        # Fallback: short name anywhere in test_id or what_was_tested
        return short.lower() in t[0].lower() or short.lower() in t[4].lower()
    rows = [t for t in TEST_DATA if match_table(t)]
    table_stats[short] = {
        'total':   len(rows),
        'passed':  sum(1 for t in rows if t[5] == 'Pass'),
        'failed':  sum(1 for t in rows if t[5] == 'Fail'),
        'blocked': sum(1 for t in rows if t[5] == 'Blocked'),
        'not_run': sum(1 for t in rows if t[5] == 'Not Run'),
    }
    n = table_stats[short]['total']
    p = table_stats[short]['passed']
    table_stats[short]['pass_rate'] = f"{round(p/n*100,1)}%" if n else "N/A"

failures  = [t for t in TEST_DATA if t[5] == 'Fail']
blocked_l = [t for t in TEST_DATA if t[5] == 'Blocked']

wb = openpyxl.Workbook()

# ══════════════════════════════════════════════════════════════════
# SHEET: Summary Dashboard
# ══════════════════════════════════════════════════════════════════
ws = wb.active
ws.title = 'Summary Dashboard'
ws.sheet_view.showGridLines = False

# Column widths
ws.column_dimensions['A'].width = 32
for col in 'BCDEFGH': ws.column_dimensions[col].width = 18

# Row 1 — Banner: logo at left, project name + title centered
ws.row_dimensions[1].height = 50
ws.merge_cells('A1:H1')
c = ws['A1']
# Title text: centered with spaces to account for logo width on left
c.value = f'          {PROJECT}  —  Unit Test Report'
c.fill = fill(C['navy'])
c.font = Font(color='FFFFFF', bold=True, size=16, name='Arial')
c.alignment = Alignment(horizontal='center', vertical='center')
# Load logo from file — avoids base64 truncation
try:
    with open('references/calfus_logo_b64.txt') as lf:
        logo_bytes = base64.b64decode(lf.read().strip())
    img = XLImage(io.BytesIO(logo_bytes))
    img.width = 90; img.height = 34
    ws.add_image(img, 'A1')
except Exception as e:
    pass  # Logo not available — title text still shows

# Rows 2-8 — Run identity
identity = [
    ('Project', PROJECT), ('Environment', ENV), ('Layer(s) Tested', LAYER),
    ('Tables Tested', ', '.join([t['short'] for t in TABLES])),
    ('Executed By', ENGINEER), ('Execution Date', EXEC_DATE), ('Sprint/Release', SPRINT),
]
for i, (label, val) in enumerate(identity):
    r = i + 2
    ws.row_dimensions[r].height = 20
    cl = ws.cell(row=r, column=1, value=label)
    sc(cl, bg=C['navy_bg'], fg=C['navy'], bold=True)
    cv = ws.cell(row=r, column=2, value=val)
    sc(cv, bg=C['white'])
    ws.merge_cells(f'B{r}:H{r}')

# Spacer row 9
ws.row_dimensions[9].height = 14

# Row 10 — Stats section heading
ws.merge_cells('A10:H10')
c = ws['A10']; c.value = 'OVERALL TEST RESULTS'
c.fill = fill(C['navy_lt']); c.font = Font(color='FFFFFF', bold=True, size=11, name='Arial')
c.alignment = Alignment(horizontal='center', vertical='center')
ws.row_dimensions[10].height = 24

# Rows 11-13 — Stats cards (label / large value / spacer — 3-row structure per metric)
stats = [('Total Tests', total, C['navy'], C['hdr_fg']),
         ('Passed',      passed,  C['pass_bg'], C['pass_fg']),
         ('Failed',      failed,  C['fail_bg'], C['fail_fg']),
         ('Blocked',     blocked, C['block_bg'], C['block_fg']),
         ('Not Run',     not_run, C['notrun_bg'], C['notrun_fg']),
         ('Pass Rate',   f"{pass_rate}%", C['pass_bg'], C['pass_fg']),]
ws.row_dimensions[11].height = 18
ws.row_dimensions[12].height = 36
ws.row_dimensions[13].height = 18
for i, (label, val, bg, fg) in enumerate(stats):
    col = i + 1
    for row, v, sz, bold in [(11, label, 9, True), (12, val, 20, True), (13, '', 9, False)]:
        c = ws.cell(row=row, column=col, value=v)
        c.fill = fill(bg); c.border = bdr()
        c.font = Font(color=fg, bold=bold, size=sz, name='Arial')
        c.alignment = Alignment(horizontal='center', vertical='center')

# Row 14 — spacer
ws.row_dimensions[14].height = 10

# Row 15 — Critical stats bar
ws.merge_cells('A15:H15')
c = ws['A15']
crit_rate = round(crit_passed/crit_total*100,1) if crit_total else 0
c.value = f'Critical Tests: {crit_passed}/{crit_total} passed ({crit_rate}%)   |   Overall Pass Rate: {pass_rate}%'
c.fill = fill(C['block_bg']); c.font = Font(color=C['block_fg'], bold=True, size=10, name='Arial')
c.alignment = Alignment(horizontal='center', vertical='center')
ws.row_dimensions[15].height = 22

# Spacer row 16
ws.row_dimensions[16].height = 14

# Row 17 — Results by table heading
ws.merge_cells('A17:H17')
c = ws['A17']; c.value = 'RESULTS BY TABLE'
c.fill = fill(C['navy_lt']); c.font = Font(color='FFFFFF', bold=True, size=11, name='Arial')
c.alignment = Alignment(horizontal='center', vertical='center')
ws.row_dimensions[17].height = 24

# Row 18 — Table results header
hdr(ws, 18, range(1,9), ['Table','Total','Passed','Failed','Blocked','Not Run','Pass Rate','Layer'])
ws.row_dimensions[18].height = 20

# Rows 19+ — Table result rows (dynamic)
r = 19
for tbl in TABLES:
    s = table_stats[tbl['short']]
    ws.row_dimensions[r].height = 20
    bg = C['alt_bg'] if (r % 2 == 0) else C['white']
    vals = [tbl['short'], s['total'], s['passed'], s['failed'], s['blocked'], s['not_run'], s['pass_rate'], LAYER]
    for j, val in enumerate(vals):
        c = ws.cell(row=r, column=j+1, value=val)
        if j == 2:   sc(c, bg=C['pass_bg'],  fg=C['pass_fg'])
        elif j == 3 and val: sc(c, bg=C['fail_bg'],  fg=C['fail_fg'])
        elif j == 4 and val: sc(c, bg=C['block_bg'], fg=C['block_fg'])
        elif j == 5 and val: sc(c, bg=C['notrun_bg'],fg=C['notrun_fg'])
        else: sc(c, bg=bg)
    r += 1
# Total row
ws.row_dimensions[r].height = 20
total_vals = ['TOTAL', total, passed, failed, blocked, not_run, f"{pass_rate}%", '']
for j, val in enumerate(total_vals):
    c = ws.cell(row=r, column=j+1, value=val)
    sc(c, bg=C['total_bg'], bold=True)
r += 2  # spacer

# Failures section — only if there are failures
if failures:
    ws.merge_cells(f'A{r}:H{r}')
    c = ws.cell(row=r, column=1, value='OUTSTANDING FAILURES')
    c.fill = fill(C['fail_bg']); c.font = Font(color=C['fail_fg'], bold=True, size=11, name='Arial')
    c.alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[r].height = 24; r += 1
    hdr(ws, r, range(1,6), ['Test ID','Priority','Table','Test Case','Issue']); r += 1
    for t in failures:
        pbg, pfg = priority_style(t[2])
        ws.row_dimensions[r].height = 22
        for j, val in enumerate([t[0], t[2], t[4][:30], t[3], t[7]]):
            c = ws.cell(row=r, column=j+1, value=val)
            if j == 1: sc(c, bg=pbg, fg=pfg, bold=True, align='center')
            else: sc(c, bg=C['fail_bg'], fg=C['fail_fg'])
        r += 1
    r += 1  # spacer

# Blocked section — only if there are blocked tests
if blocked_l:
    ws.merge_cells(f'A{r}:H{r}')
    c = ws.cell(row=r, column=1, value='BLOCKED TESTS — TECHNICAL DEPENDENCIES')
    c.fill = fill(C['block_bg']); c.font = Font(color=C['block_fg'], bold=True, size=11, name='Arial')
    c.alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[r].height = 24; r += 1
    hdr(ws, r, range(1,6), ['Test ID','Priority','Table','Test Case','Technical Reason']); r += 1
    for t in blocked_l:
        pbg, pfg = priority_style(t[2])
        ws.row_dimensions[r].height = 22
        for j, val in enumerate([t[0], t[2], t[4][:30], t[3], t[6]]):
            c = ws.cell(row=r, column=j+1, value=val)
            if j == 1: sc(c, bg=pbg, fg=pfg, bold=True, align='center')
            else: sc(c, bg=C['block_bg'], fg=C['block_fg'])
        r += 1

# ══════════════════════════════════════════════════════════════════
# HELPER: Write a test sheet (layer or cross-cutting)
# ══════════════════════════════════════════════════════════════════
COLS     = ['Test ID','Category','Priority','Test Case','What Was Tested','Status',
            'Technical Blocker','Issue / Actual Result','Suggested Corrective Action',
            'Actual Corrective Action','Comments']
WIDTHS   = [18, 22, 12, 38, 55, 14, 45, 45, 45, 35, 25]

def write_test_sheet(wb, title, rows, extra_col=False):
    ws = wb.create_sheet(title)
    ws.sheet_view.showGridLines = False
    cols = COLS + (['Source Layer'] if extra_col else [])
    widths = WIDTHS + ([20] if extra_col else [])
    for i, w in enumerate(widths):
        ws.column_dimensions[get_column_letter(i+1)].width = w

    # Row 1 — title banner
    ws.merge_cells(f'A1:{get_column_letter(len(cols))}1')
    c = ws.cell(row=1, column=1, value=f'  {title.upper()}')
    c.fill = fill(C['navy']); c.font = Font(color='FFFFFF', bold=True, size=13, name='Arial')
    c.alignment = Alignment(horizontal='left', vertical='center')
    ws.row_dimensions[1].height = 32

    # Row 2 — run identity
    identity_str = f'Project: {PROJECT}   |   Environment: {ENV}   |   Layer: {LAYER}   |   Engineer: {ENGINEER}   |   Date: {EXEC_DATE}'
    ws.merge_cells(f'A2:{get_column_letter(len(cols))}2')
    c = ws.cell(row=2, column=1, value=identity_str)
    c.fill = fill(C['navy_bg']); c.font = Font(color=C['navy'], size=9, name='Arial')
    c.alignment = Alignment(horizontal='left', vertical='center')
    ws.row_dimensions[2].height = 18

    cur = 3; cur_tbl = None
    for row_data in rows:
        tid = row_data[0]
        # Detect table group change — insert table banner + column headers
        # Use index 11 (table name) for grouping if present, else fall back to test_id segment
        tbl_key = row_data[11] if len(row_data) > 11 and row_data[11] else (tid.split('-')[1] if '-' in tid else '')
        if tbl_key != cur_tbl:
            cur_tbl = tbl_key
            if cur > 3:
                ws.row_dimensions[cur].height = 10; cur += 1
            # Find matching table display name
            # Find display name — match by full name, short name, or partial
            tbl_display = next(
                (t['short'] for t in TABLES if
                 t['name'] == tbl_key or t['short'] == tbl_key or
                 tbl_key.lower() in t['short'].lower() or t['short'].lower() in tbl_key.lower()),
                tbl_key.split('.')[-1] if '.' in tbl_key else tbl_key
            )
            tbl_tests = len([r for r in rows if
                (len(r) > 11 and r[11] == tbl_key) or
                (tbl_key.lower() in r[0].lower())])
            ws.merge_cells(f'A{cur}:{get_column_letter(len(cols))}{cur}')
            c = ws.cell(row=cur, column=1, value=f'  TABLE: {tbl_display}   |   {tbl_tests} test cases')
            c.fill = fill(C['tbl_bg']); c.font = Font(color='FFFFFF', bold=True, size=10, name='Arial')
            c.alignment = Alignment(horizontal='left', vertical='center')
            ws.row_dimensions[cur].height = 24; cur += 1
            hdr(ws, cur, range(1, len(cols)+1), cols)
            ws.row_dimensions[cur].height = 22; cur += 1

        # Data row
        status = row_data[5]; priority = row_data[2]
        sbg, sfg = status_style(status); pbg, pfg = priority_style(priority)
        row_bg = sbg if status in ('Fail','Blocked') else (C['alt_bg'] if cur % 2 == 0 else C['white'])
        ws.row_dimensions[cur].height = 36
        data = list(row_data) + ([LAYER] if extra_col else [])
        for j, val in enumerate(data):
            c = ws.cell(row=cur, column=j+1, value=val)
            if j == 2:   sc(c, bg=pbg, fg=pfg, bold=True, align='center')
            elif j == 5: sc(c, bg=sbg, fg=sfg, bold=True, align='center')
            else:        sc(c, bg=row_bg)
        cur += 1

    ws.freeze_panes = 'A3'

# ══════════════════════════════════════════════════════════════════
# Create layer sheets (only for layers in scope)
# ══════════════════════════════════════════════════════════════════
layer_sheet_map = {
    'bronze': 'Bronze Tests', 'silver': 'Silver Tests',
    'gold':   'Gold Tests',   'cdc':    'CDC & Incremental'
}
for layer_key in LAYERS_IN_SCOPE:
    sheet_title = layer_sheet_map.get(layer_key.lower(), f'{layer_key} Tests')
    write_test_sheet(wb, sheet_title, TEST_DATA)

# Cross-cutting sheets (always present, purposeful duplicates with Source Layer column)
bl = [t for t in TEST_DATA if t[1] == 'Business Logic']
dq = [t for t in TEST_DATA if t[1] == 'Data Quality']
nt = [t for t in TEST_DATA if t[1] == 'Naming & Data Types']
write_test_sheet(wb, 'Business Logic',    bl, extra_col=True)
write_test_sheet(wb, 'Data Quality',      dq, extra_col=True)
write_test_sheet(wb, 'Naming & Data Types',nt, extra_col=True)

# ══════════════════════════════════════════════════════════════════
# SHEET: Table Profiles
# ══════════════════════════════════════════════════════════════════
ws = wb.create_sheet('Table Profiles')
ws.sheet_view.showGridLines = False
ws.column_dimensions['A'].width = 28
for col in 'BCDEFGHIJ': ws.column_dimensions[col].width = 20

ws.merge_cells('A1:J1')
c = ws['A1']; c.value = '  TABLE PROFILES — BASIC STATS & SAMPLE RECORDS'
c.fill = fill(C['navy']); c.font = Font(color='FFFFFF', bold=True, size=13, name='Arial')
c.alignment = Alignment(horizontal='left', vertical='center')
ws.row_dimensions[1].height = 32

r = 2
for tbl in TABLES:
    short = tbl['short']
    # Spacer + table banner
    ws.row_dimensions[r].height = 10; r += 1
    ws.merge_cells(f'A{r}:J{r}')
    c = ws.cell(row=r, column=1, value=f'  TABLE: {tbl["name"]}')
    c.fill = fill(C['tbl_bg']); c.font = Font(color='FFFFFF', bold=True, size=11, name='Arial')
    c.alignment = Alignment(horizontal='left', vertical='center')
    ws.row_dimensions[r].height = 26; r += 1

    # Basic stats header
    c = ws.cell(row=r, column=1, value='Basic Statistics')
    c.font = Font(bold=True, size=10, name='Arial', color=C['navy'])
    ws.row_dimensions[r].height = 18; r += 1

    # Basic stats in 3-column pairs
    basic = [('Row Count', tbl['row_count']), ('Column Count', tbl['col_count']),
             ('Table Size', tbl['size']),      ('Last Updated', tbl['last_updated']),
             ('PK Column',  'order_id'),        ('NULL Columns', 'See column stats below')]
    for i in range(0, len(basic), 3):
        ws.row_dimensions[r].height = 20
        for k in range(3):
            if i+k < len(basic):
                lbl, val = basic[i+k]
                cl = ws.cell(row=r, column=k*2+1, value=lbl)
                sc(cl, bg=C['navy_bg'], fg=C['navy'], bold=True)
                cv = ws.cell(row=r, column=k*2+2, value=str(val))
                sc(cv, bg=C['white'])
        r += 1

    # Column stats
    r += 1
    c = ws.cell(row=r, column=1, value='Column Statistics')
    c.font = Font(bold=True, size=10, name='Arial', color=C['navy'])
    ws.row_dimensions[r].height = 18; r += 1

    hdr(ws, r, range(1,8), ['Column Name','Data Type','Rows / NULLs','Min','Max','Avg','Distinct'])
    ws.row_dimensions[r].height = 20; r += 1

    for i, col_stat in enumerate(COLUMN_STATS.get(short, [])):
        ws.row_dimensions[r].height = 20
        bg = C['alt_bg'] if i % 2 else C['white']
        for j, val in enumerate(col_stat):
            c = ws.cell(row=r, column=j+1, value=str(val)); sc(c, bg=bg)
        r += 1

    # Sample records — 10 random rows at runtime
    # Generated via: SELECT * FROM {tbl['name']} ORDER BY RAND() LIMIT 10
    r += 1
    c = ws.cell(row=r, column=1, value='Sample Records (10 random rows)')
    c.font = Font(bold=True, size=10, name='Arial', color=C['navy'])
    ws.row_dimensions[r].height = 18; r += 1

    # Try multiple key formats: short name, full name, last segment
    samples = (SAMPLE_RECORDS.get(short) or
               SAMPLE_RECORDS.get(tbl['name']) or
               SAMPLE_RECORDS.get(tbl['name'].split('.')[-1]) or
               [])
    if samples:
        # Write column headers from first sample record keys
        col_keys = list(samples[0].keys())
        hdr(ws, r, range(1, len(col_keys)+1), col_keys, bg=C['navy_lt'])
        ws.row_dimensions[r].height = 20; r += 1
        for i, sample_row in enumerate(samples[:10]):
            ws.row_dimensions[r].height = 18
            bg = C['alt_bg'] if i % 2 else C['white']
            for j, key in enumerate(col_keys):
                c = ws.cell(row=r, column=j+1, value=str(sample_row.get(key, '')))
                sc(c, bg=bg)
            r += 1
    else:
        # Fallback placeholder if sample query failed
        ws.merge_cells(f'A{r}:J{r}')
        c = ws.cell(row=r, column=1,
            value=f'[ Sample records populated at test execution time via: SELECT * FROM {tbl["name"]} ORDER BY RAND() LIMIT 10 ]')
        c.fill = fill(C['alt_bg']); c.font = Font(color='666666', italic=True, size=9, name='Arial')
        c.alignment = left(); ws.row_dimensions[r].height = 20; r += 1

# ══════════════════════════════════════════════════════════════════
# SHEET: Sign-off & Completion
# ══════════════════════════════════════════════════════════════════
ws = wb.create_sheet('Sign-off & Completion')
ws.sheet_view.showGridLines = False
ws.column_dimensions['A'].width = 30; ws.column_dimensions['B'].width = 30
ws.column_dimensions['C'].width = 20; ws.column_dimensions['D'].width = 20
ws.column_dimensions['E'].width = 35

ws.merge_cells('A1:E1')
c = ws['A1']; c.value = '  SIGN-OFF & TECHNICAL COMPLETION'
c.fill = fill(C['navy']); c.font = Font(color='FFFFFF', bold=True, size=13, name='Arial')
c.alignment = Alignment(horizontal='left', vertical='center')
ws.row_dimensions[1].height = 32

# Verdict banner — derived from test results
ws.row_dimensions[2].height = 10
crit_fails = sum(1 for t in TEST_DATA if t[5]=='Fail' and t[2]=='Critical')
verdict_text = ('GO' if crit_fails == 0 and blocked == 0
                else 'NO-GO' if crit_fails > 0
                else 'CONDITIONAL GO')
verdict_bg = C['pass_bg'] if verdict_text=='GO' else C['fail_bg'] if verdict_text=='NO-GO' else C['block_bg']
verdict_fg = C['pass_fg'] if verdict_text=='GO' else C['fail_fg'] if verdict_text=='NO-GO' else C['block_fg']
ws.merge_cells('A3:E3')
c = ws['A3']; c.value = f'  PROMOTION DECISION: {verdict_text}'
c.fill = fill(verdict_bg); c.font = Font(color=verdict_fg, bold=True, size=11, name='Arial')
c.alignment = Alignment(horizontal='left', vertical='center')
ws.row_dimensions[3].height = 28

# Completion metrics — all computed from TEST_DATA
ws.row_dimensions[4].height = 10
compl_data = [
    ('Total Tests', total), ('Tests Executed', total - not_run),
    ('Tests Passed', f'{passed} ({pass_rate}%)'),
    ('Tests Failed — Open', failed), ('Tests Blocked — Technical', blocked),
    ('Tests Not Run', not_run),
    ('Critical Pass Rate', f'{crit_passed}/{crit_total} ({crit_rate}%)' if crit_total else 'N/A'),
]
hdr(ws, 5, [1,2], ['Metric','Value'])
for i, (lbl, val) in enumerate(compl_data):
    r = 6 + i; ws.row_dimensions[r].height = 20
    cl = ws.cell(row=r, column=1, value=lbl); sc(cl, bg=C['navy_bg'], fg=C['navy'], bold=True)
    cv = ws.cell(row=r, column=2, value=str(val)); sc(cv, bg=C['white'])

# Outstanding technical items — derived from blocked tests
r = 14; ws.row_dimensions[r].height = 14; r += 1
ws.merge_cells(f'A{r}:E{r}')
c = ws.cell(row=r, column=1, value='OUTSTANDING TECHNICAL ITEMS')
c.fill = fill(C['navy_lt']); c.font = Font(color='FFFFFF', bold=True, size=11, name='Arial')
c.alignment = Alignment(horizontal='left', vertical='center')
ws.row_dimensions[r].height = 24; r += 1
hdr(ws, r, range(1,6), ['Test ID','Blocking Reason','Priority','Table','Resolution Action'])
ws.row_dimensions[r].height = 20; r += 1
for item in OUTSTANDING_ITEMS:
    pbg, pfg = priority_style(item[2])
    ws.row_dimensions[r].height = 22
    for j, val in enumerate(item):
        c = ws.cell(row=r, column=j+1, value=val)
        if j == 2: sc(c, bg=pbg, fg=pfg, bold=True, align='center')
        else: sc(c, bg=C['block_bg'], fg=C['block_fg'])
    r += 1

# Technical completion record
r += 1
ws.merge_cells(f'A{r}:E{r}')
c = ws.cell(row=r, column=1, value='TECHNICAL COMPLETION RECORD')
c.fill = fill(C['navy_lt']); c.font = Font(color='FFFFFF', bold=True, size=11, name='Arial')
c.alignment = Alignment(horizontal='left', vertical='center')
ws.row_dimensions[r].height = 24; r += 1
hdr(ws, r, range(1,6), ['Role','Name','Completion Date','Status','Notes'])
ws.row_dimensions[r].height = 20; r += 1
for i, role in enumerate(['Data Engineer','QA Lead','Technical Lead','Project Manager']):
    ws.row_dimensions[r].height = 22
    bg = C['alt_bg'] if i % 2 else C['white']
    c = ws.cell(row=r, column=1, value=role); sc(c, bg=bg, bold=True)
    for j in range(2, 6): sc(ws.cell(row=r, column=j, value=''), bg=bg)
    r += 1

# ── Save ───────────────────────────────────────────────────────────
output_path = f'{PROJECT.replace(" ","_")}_{ENV}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
wb.save(output_path)
print(f"✅ Saved: {output_path}")
```
