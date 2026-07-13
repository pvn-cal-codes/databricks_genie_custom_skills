# ╔══════════════════════════════════════════════════════════════════╗
# ║  SCRIPT LENGTH NOTICE — READ BEFORE DOING ANYTHING              ║
# ║                                                                  ║
# ║  This script is intentionally ~25,000 characters long.          ║
# ║  DO NOT simplify, shorten, or rewrite it.                       ║
# ║  DO NOT replace it with your own implementation.                ║
# ║  DO NOT summarise what it does instead of running it.           ║
# ║                                                                  ║
# ║  Correct steps:                                                  ║
# ║  1. Fill the DATA SECTION variables with actual values           ║
# ║  2. Execute the complete script using the python execution tool  ║
# ║  3. The script handles all formatting — supply data, run it      ║
# ╚══════════════════════════════════════════════════════════════════╝

# ═══════════════════════════════════════════════════════════════════
# 08-excel-report.py
# Genie: fill the DATA SECTION below with actual Python values,
# then execute this entire file. Do NOT use string replacement.
# Assign real Python objects directly (str, int, list, dict).
# ═══════════════════════════════════════════════════════════════════

import subprocess, sys
def install_dependencies():
    for lib in ['openpyxl', 'reportlab']:
        try: __import__(lib)
        except ImportError:
            subprocess.check_call([sys.executable, "-m", "pip", "install", lib, "--quiet"])
            print(f"✅ {lib} installed")
install_dependencies()

# ── DATA SECTION — Genie assigns actual Python values here ────────

PROJECT    = 'PROJECT_NAME'            # e.g. 'MCS Reports'
ENV        = 'ENVIRONMENT'             # e.g. 'DEV'
ENGINEER   = 'ENGINEER_NAME'           # e.g. 'pavan.palve@calfus.com'
EXEC_DATE  = 'EXECUTION_DATE'          # e.g. '2026-05-21'
SPRINT     = 'SPRINT_RELEASE'          # e.g. 'Sprint 14'
LAYER      = 'LAYERS_TESTED'           # e.g. 'Gold'

# List of dicts — one per table. All fields required.
# 'name' = schema.table (no catalog prefix). 'short' = last segment only.
TABLES = [
    {'name': 'schema.table_name', 'short': 'table_name',
     'row_count': 0, 'col_count': 0, 'size': 'N/A', 'last_updated': 'N/A'},
]

# List of lowercase layer names actually tested e.g. ['gold']
LAYERS_IN_SCOPE = ['layer_name']

# List of tuples. One per test case from Step 4.5 execution.
# (test_id, category, priority, test_case, what_was_tested,
#  status, technical_blocker, issue_actual_result,
#  suggested_corrective_action, actual_corrective_action, comments, table_name)
# status: 'Pass'|'Fail'|'Blocked'|'Not Run'
# CRITICAL: index 11 (table_name) must exactly match TABLES[n]['name']
TEST_DATA = [
    ('TEST-001', 'Data Quality', 'Critical', 'Test case name', 'What was tested',
     'Pass', '', '', '', '', '', 'schema.table_name'),
]

# List of tuples. Derived from TEST_DATA where status='Blocked'.
# (test_id, blocking_reason, priority, table_short, resolution_action)
OUTSTANDING_ITEMS = [
    ('TEST-001', 'Technical reason', 'Critical', 'table_name', 'Resolution action'),
]

# Dict keyed by short table name.
# Each value: list of tuples (col_name, data_type, 'rows/nulls', min, max, avg, distinct)
COLUMN_STATS = {
    'table_name': [
        ('column_name', 'STRING', '0 / 0', 'N/A', 'N/A', 'N/A', '0'),
    ],
}

# Dict keyed by short table name (last segment after final '.').
# Each value: list of dicts from SELECT * FROM table ORDER BY RAND() LIMIT 10
# Must have exactly 10 dicts unless table has fewer than 10 rows.
SAMPLE_RECORDS = {
    'table_name': [
        {'col1': 'val1', 'col2': 'val2'},
        # ... 9 more rows ...
    ],
}

# TEMPLATE SECTION — Do NOT modify below this line
# ═══════════════════════════════════════════════════════════════════

import os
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
    _LOGO_B64 = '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'
    logo_bytes = base64.b64decode(_LOGO_B64)
    img = XLImage(io.BytesIO(logo_bytes))
    img.width = 90; img.height = 34
    ws.add_image(img, 'A1')
except Exception as e:
    print(f'Logo warning: {e}')  # title text still shows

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