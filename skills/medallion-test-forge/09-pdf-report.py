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
# 09-pdf-report.py
# Genie: fill the DATA SECTION with actual Python values,
# then execute this entire file. Do NOT use string replacement.
# Structure: install → imports → DATA SECTION → template
# ═══════════════════════════════════════════════════════════════════

# ── Step 0: Install dependencies ──────────────────────────────────
import subprocess, sys

def install_dependencies():
    for lib in ['openpyxl', 'reportlab']:
        try: __import__(lib)
        except ImportError:
            subprocess.check_call([sys.executable, "-m", "pip", "install", lib, "--quiet"])
            print(f"✅ {lib} installed")

install_dependencies()

# ── Imports ───────────────────────────────────────────────────────
import os, base64, io
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                 TableStyle, PageBreak, HRFlowable, Image,
                                 KeepTogether)
from reportlab.lib.colors import HexColor, white, black

# ── DATA SECTION — Genie assigns actual Python values here ────────
# Assign real Python objects. Do NOT use string replacement.
# All variables must be assigned before the template section runs.

PROJECT   = 'PROJECT_NAME'            # str e.g. 'MCS Reports'
ENV       = 'ENVIRONMENT'             # str e.g. 'DEV'
ENGINEER  = 'ENGINEER_NAME'           # str e.g. 'pavan.palve@calfus.com'
EXEC_DATE = 'EXECUTION_DATE'          # str e.g. '2026-05-21'
SPRINT    = 'SPRINT_RELEASE'          # str e.g. 'Sprint 14'
LAYER     = 'LAYERS_TESTED'           # str e.g. 'Gold'

# List of str — schema.table format, no catalog prefix, no workspace. prefix
TABLES_TESTED = ['schema.table_name']

# List of dicts — one per test case from Step 4.5 execution.
# SIMPLEST APPROACH: build from TEST_DATA tuples used in 08-excel-report.py
# Copy TEST_DATA from the Excel script and convert using:
#
# TEST_RESULTS = [
#     {'test_id': t[0], 'category': t[1], 'priority': t[2],
#      'test_case': t[3], 'what_was_tested': t[4], 'status': t[5],
#      'technical_blocker': t[6], 'issue': t[7], 'corrective_action': t[8],
#      'table': t[11]}
#     for t in TEST_DATA
# ]
#
# Or assign directly as list of dicts:
# status:   'Pass' | 'Fail' | 'Blocked' | 'Not Run'
# priority: 'Critical' | 'High' | 'Medium' | 'Low'
# table:    must match an entry in TABLES_TESTED
TEST_RESULTS = [
    {
        'test_id':           'TEST-001',
        'table':             'schema.table_name',
        'category':          'Data Quality',
        'priority':          'Critical',
        'test_case':         'Test case name',
        'what_was_tested':   'What was tested',
        'status':            'Pass',
        'technical_blocker': '',
        'issue':             '',
        'corrective_action': '',
    },
]

# List of 7 str — HTML allowed (<strong> for bold)
# Generated from actual test results — scope, result, critical, failures,
# blocked, confirmed validations, recommendation
EXEC_BULLETS = [
    '<strong>Scope:</strong> N test cases across LAYER in ENV on DATE.',
    '<strong>Overall Result:</strong> N of N passed (X%).',
    '<strong>Critical Tests:</strong> N of N Critical passed (X%).',
    '<strong>Failures:</strong> Description of failures or "No failures recorded."',
    '<strong>Blocked:</strong> Description of blocked tests or "No technical blockers."',
    '<strong>Confirmed:</strong> List key validations that passed.',
    '<strong>Recommendation:</strong> GO / CONDITIONAL GO / NO-GO with reason.',
]

# List of str — from passed Critical tests
KEY_VALIDATIONS = [
    'Validation item 1',
    'Validation item 2',
]

# Output path — auto-generate with timestamp to avoid overwrites
OUTPUT_PATH = f'{PROJECT.replace(" ","_")}_{ENV}_{datetime.now().strftime("%Y%m%d_%H%M%S")}_Executive.pdf'

# Logo hardcoded as base64 — no file path dependency
LOGO_B64 = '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'

# ── TEMPLATE SECTION — DO NOT MODIFY BELOW THIS LINE ─────────────
# ── Colours ───────────────────────────────────────────
NAVY     = HexColor('#1F3864')
NAVY_LT  = HexColor('#2E75B6')
NAVY_BG  = HexColor('#EEF2F8')
TBL_BG   = HexColor('#203864')
TOTAL_BG = HexColor('#D6DCE4')
ALT_BG   = HexColor('#F4F6FA')
PASS_BG  = HexColor('#C6EFCE');  PASS_FG  = HexColor('#276221')
FAIL_BG  = HexColor('#FFC7CE');  FAIL_FG  = HexColor('#9C0006')
BLOCK_BG = HexColor('#FFEB9C');  BLOCK_FG = HexColor('#7B5200')
NOTRUN_BG= HexColor('#F2F2F2');  NOTRUN_FG= HexColor('#666666')
CRIT_BG  = HexColor('#FF0000');  HIGH_BG  = HexColor('#FF6600')
MED_BG   = HexColor('#2E75B6');  LOW_BG   = HexColor('#70AD47')
GREY_BG  = HexColor('#888888')

W, H = A4

# ── Styles ─────────────────────────────────────────────
SS = getSampleStyleSheet()

def sty(name, **kw):
    base = kw.pop('parent', 'Normal')
    return ParagraphStyle(name, parent=SS[base], **kw)

S_BODY   = sty('body',  fontSize=10, leading=14, textColor=HexColor('#1a1a1a'))
S_H2     = sty('h2',    fontSize=13, leading=18, textColor=NAVY, fontName='Helvetica-Bold')
S_H3     = sty('h3',    fontSize=10.5, leading=15, textColor=NAVY_LT, fontName='Helvetica-Bold')
S_NOTE   = sty('note',  fontSize=8.5, leading=12, textColor=HexColor('#666666'), fontName='Helvetica-Oblique')
S_BULLET = sty('bul',   fontSize=10.5, leading=17, leftIndent=12, bulletIndent=0, textColor=HexColor('#1a1a1a'))
S_CELL   = sty('cell',  fontSize=9, leading=13, textColor=HexColor('#1a1a1a'))
S_CELL_B = sty('cellb', fontSize=9, leading=13, textColor=HexColor('#1a1a1a'), fontName='Helvetica-Bold')
S_CELL_W = sty('cellw', fontSize=9, leading=13, textColor=white, fontName='Helvetica-Bold')
S_COVER_T= sty('covt',  fontSize=21, leading=26, textColor=NAVY, fontName='Helvetica-Bold', alignment=TA_CENTER)
S_COVER_S= sty('covs',  fontSize=11, leading=16, textColor=NAVY_LT, alignment=TA_CENTER)
S_FOOTER = sty('foot',  fontSize=8, leading=11, textColor=HexColor('#999999'), alignment=TA_CENTER)
S_METRIC = sty('met',   fontSize=22, leading=28, textColor=white, fontName='Helvetica-Bold', alignment=TA_CENTER)
S_MLBL   = sty('mlbl',  fontSize=8.5, leading=12, textColor=white, alignment=TA_CENTER)
S_CARD_L = sty('cl',    fontSize=9.5, leading=14, textColor=NAVY, fontName='Helvetica-Bold')
S_CARD_V = sty('cv',    fontSize=9.5, leading=14, textColor=HexColor('#1a1a1a'))
S_CARD_ID= sty('cid',   fontSize=10, leading=14, textColor=NAVY, fontName='Helvetica-Bold')
S_CONFIRM= sty('conf',  fontSize=10, leading=18, textColor=HexColor('#1a1a1a'))
S_DEC_SEL= sty('dsel',  fontSize=10.5, leading=16, fontName='Helvetica-Bold')
S_DEC_OPT= sty('dopt',  fontSize=10, leading=15, textColor=HexColor('#aaaaaa'))

def hr(): return HRFlowable(width="100%", thickness=1, color=HexColor('#d0d0d0'), spaceAfter=6)
def sp(h=6): return Spacer(1, h)
def navy_hr(): return HRFlowable(width="100%", thickness=2.5, color=NAVY, spaceBefore=2, spaceAfter=8)

def badge_para(text, bg, fg, style=None):
    s = style or S_CELL
    return Paragraph(f'<font color="#{fg.hexval()[2:] if hasattr(fg,"hexval") else "ffffff"}"><b>{text}</b></font>', s)

def pri_color(p):
    return {
        'Critical': (CRIT_BG, white), 'High': (HIGH_BG, white),
        'Medium':   (MED_BG,  white), 'Low':  (LOW_BG,  white),
    }.get(p, (NOTRUN_BG, NOTRUN_FG))

def sta_color(s):
    return {
        'Pass':       (PASS_BG, PASS_FG),
        'Fail':       (FAIL_BG, FAIL_FG),
        'Blocked':    (BLOCK_BG, BLOCK_FG),
        'Not Run':    (NOTRUN_BG, NOTRUN_FG),
        'In Progress':(NAVY_BG, NAVY),
    }.get(s, (NOTRUN_BG, NOTRUN_FG))

def row_bg(status, i):
    if status == 'Fail':    return FAIL_BG
    if status == 'Blocked': return BLOCK_BG
    if status == 'Not Run': return NOTRUN_BG
    return ALT_BG if i % 2 == 0 else white

# ── Stats ─────────────────────────────────────────────
total    = len(TEST_RESULTS)
passed   = sum(1 for t in TEST_RESULTS if t['status'] == 'Pass')
failed   = sum(1 for t in TEST_RESULTS if t['status'] == 'Fail')
blocked  = sum(1 for t in TEST_RESULTS if t['status'] == 'Blocked')
not_run  = sum(1 for t in TEST_RESULTS if t['status'] == 'Not Run')
pass_rate= round(passed/total*100,1) if total else 0
ct = sum(1 for t in TEST_RESULTS if t['priority']=='Critical')
cp = sum(1 for t in TEST_RESULTS if t['priority']=='Critical' and t['status']=='Pass')
cr = round(cp/ct*100) if ct else 0
cf = sum(1 for t in TEST_RESULTS if t['priority']=='Critical' and t['status']=='Fail')
executed = total - not_run
today    = datetime.now().strftime('%Y-%m-%d')
next_env = 'QA' if ENV == 'DEV' else 'PROD'

if cf == 0 and failed == 0 and blocked == 0:
    verdict = 'GO';             v_bg = PASS_BG; v_fg = PASS_FG
elif cf > 0:
    verdict = 'NO-GO';          v_bg = FAIL_BG; v_fg = FAIL_FG
else:
    verdict = 'CONDITIONAL GO'; v_bg = BLOCK_BG; v_fg = BLOCK_FG

# ── Document setup ────────────────────────────────────
doc = SimpleDocTemplate(
    OUTPUT_PATH, pagesize=A4,
    leftMargin=20*mm, rightMargin=20*mm,
    topMargin=18*mm, bottomMargin=14*mm,
    title=f'{PROJECT} — Data Pipeline Test Report',
)
CW = W - 40*mm  # content width

story = []

# ═══════════════════════════════════════════════════════
# PAGE 1 — Cover
# ═══════════════════════════════════════════════════════

# Logo
try:
    logo_img = Image(io.BytesIO(base64.b64decode(LOGO_B64)), width=50*mm, height=19*mm)
    logo_img.hAlign = 'CENTER'
    story.append(sp(20))
    story.append(logo_img)
except Exception as e:
    print(f'Logo warning: {e}')
    story.append(sp(20))

story.append(sp(8))
story.append(HRFlowable(width="100%", thickness=2.5, color=NAVY, spaceBefore=0, spaceAfter=16))
story.append(Paragraph(f'{PROJECT} — Data Pipeline Test Report', S_COVER_T))
story.append(sp(6))
story.append(Paragraph(f'{LAYER} Layer &nbsp;&middot;&nbsp; {ENV} Environment &nbsp;&middot;&nbsp; {EXEC_DATE}', S_COVER_S))
story.append(sp(20))

# Run identity table
id_data = [
    ['Project',          PROJECT],
    ['Environment',      ENV],
    ['Layer(s) Tested',  LAYER],
    ['Tables Tested',    ', '.join(TABLES_TESTED)],
    ['Sprint / Release', SPRINT],
    ['Prepared By',      ENGINEER],
    ['Execution Date',   EXEC_DATE],
    ['Report Date',      today],
]
id_table = Table(id_data, colWidths=[45*mm, CW*0.55])
id_table.setStyle(TableStyle([
    ('FONTNAME',    (0,0), (-1,-1), 'Helvetica'),
    ('FONTSIZE',    (0,0), (-1,-1), 10),
    ('FONTNAME',    (0,0), (0,-1), 'Helvetica-Bold'),
    ('TEXTCOLOR',   (0,0), (0,-1), NAVY),
    ('BACKGROUND',  (0,0), (0,-1), NAVY_BG),
    ('BACKGROUND',  (1,0), (1,-1), white),
    ('BOX',         (0,0), (-1,-1), 0.5, HexColor('#d0d0d0')),
    ('INNERGRID',   (0,0), (-1,-1), 0.5, HexColor('#d0d0d0')),
    ('TOPPADDING',  (0,0), (-1,-1), 5),
    ('BOTTOMPADDING',(0,0),(-1,-1), 5),
    ('LEFTPADDING', (0,0), (-1,-1), 10),
    ('RIGHTPADDING',(0,0), (-1,-1), 10),
    ('VALIGN',      (0,0), (-1,-1), 'MIDDLE'),
    ('ALIGN',       (0,0), (-1,-1), 'LEFT'),
]))
story.append(id_table)
story.append(sp(30))
story.append(Paragraph(f'Report auto-generated by Medallion-Test-Forge &nbsp;&middot;&nbsp; {today}', S_FOOTER))
story.append(PageBreak())

# ═══════════════════════════════════════════════════════
# PAGE 2 — Executive Summary
# ═══════════════════════════════════════════════════════
story.append(Paragraph('Executive Summary', S_H2))
story.append(navy_hr())
story.append(sp(4))
for b in EXEC_BULLETS:
    story.append(Paragraph(f'&#8226; &nbsp; {b}', S_BULLET))
    story.append(sp(4))
story.append(sp(20))
story.append(Paragraph(f'Report auto-generated by Medallion-Test-Forge &nbsp;&middot;&nbsp; {today}', S_FOOTER))
story.append(PageBreak())

# ═══════════════════════════════════════════════════════
# PAGE 3 — Test Results Summary
# ═══════════════════════════════════════════════════════
story.append(Paragraph('Test Results Summary', S_H2))
story.append(navy_hr())
story.append(sp(4))

# Metrics bar
def metric_cell(val, lbl, bg):
    return [Paragraph(str(val), S_METRIC), Paragraph(lbl, S_MLBL)]

metrics_data = [[
    [Paragraph(str(total),    S_METRIC), Paragraph('Total Tests', S_MLBL)],
    [Paragraph(str(passed),   S_METRIC), Paragraph('Passed',      S_MLBL)],
    [Paragraph(str(failed),   S_METRIC), Paragraph('Failed',      S_MLBL)],
    [Paragraph(str(blocked),  S_METRIC), Paragraph('Blocked',     S_MLBL)],
    [Paragraph(str(not_run),  S_METRIC), Paragraph('Not Run',     S_MLBL)],
    [Paragraph(f'{pass_rate}%',S_METRIC),Paragraph('Pass Rate',   S_MLBL)],
]]
cw6 = CW / 6
m_table = Table(metrics_data, colWidths=[cw6]*6, rowHeights=[28*mm])
m_table.setStyle(TableStyle([
    ('BACKGROUND', (0,0), (0,0), NAVY),
    ('BACKGROUND', (1,0), (1,0), PASS_BG),
    ('BACKGROUND', (2,0), (2,0), FAIL_BG),
    ('BACKGROUND', (3,0), (3,0), BLOCK_BG),
    ('BACKGROUND', (4,0), (4,0), GREY_BG),
    ('BACKGROUND', (5,0), (5,0), NAVY_LT),
    ('TEXTCOLOR',  (0,0), (-1,-1), white),
    ('TEXTCOLOR',  (1,0), (1,0), PASS_FG),
    ('TEXTCOLOR',  (2,0), (2,0), FAIL_FG),
    ('TEXTCOLOR',  (3,0), (3,0), BLOCK_FG),
    ('VALIGN',     (0,0), (-1,-1), 'MIDDLE'),
    ('ALIGN',      (0,0), (-1,-1), 'CENTRE'),
    ('LEFTPADDING',(0,0), (-1,-1), 2),
    ('RIGHTPADDING',(0,0),(-1,-1), 2),
    ('GRID',       (0,0), (-1,-1), 2, white),
]))
story.append(m_table)
story.append(sp(12))

# Results by table
story.append(Paragraph('Results by Table', S_H3))
story.append(Paragraph('Only tested layers shown.', S_NOTE))
story.append(sp(4))

hdr_style = TableStyle([
    ('BACKGROUND', (0,0), (-1,0), NAVY),
    ('TEXTCOLOR',  (0,0), (-1,0), white),
    ('FONTNAME',   (0,0), (-1,0), 'Helvetica-Bold'),
    ('FONTSIZE',   (0,0), (-1,-1), 9),
    ('ALIGN',      (2,0), (-1,-1), 'CENTRE'),
    ('VALIGN',     (0,0), (-1,-1), 'MIDDLE'),
    ('GRID',       (0,0), (-1,-1), 0.5, HexColor('#d0d0d0')),
    ('TOPPADDING', (0,0), (-1,-1), 6),
    ('BOTTOMPADDING',(0,0),(-1,-1),6),
    ('LEFTPADDING',(0,0), (-1,-1), 8),
    ('RIGHTPADDING',(0,0),(-1,-1),8),
    ('ROWBACKGROUNDS',(0,1),(-1,-1),[white, ALT_BG]),
])

tbl_hdr = [Paragraph(h, S_CELL_W) for h in ['Layer','Table','Total','Pass','Fail','Blocked','Not Run','Pass Rate']]
tbl_rows_data = [tbl_hdr]
for tbl in TABLES_TESTED:
    short = tbl.split('.')[-1]
    tr = [t for t in TEST_RESULTS if short.lower() in t['test_id'].lower()]
    t_ = len(tr); p_ = sum(1 for t in tr if t['status']=='Pass')
    f_ = sum(1 for t in tr if t['status']=='Fail'); b_ = sum(1 for t in tr if t['status']=='Blocked')
    n_ = sum(1 for t in tr if t['status']=='Not Run')
    r_ = f"{round(p_/t_*100,1)}%" if t_ else "N/A"
    layer = tbl.split('.')[-2].title() if '.' in tbl else LAYER
    tbl_rows_data.append([
        Paragraph(layer, S_CELL), Paragraph(tbl, S_CELL), Paragraph(str(t_), S_CELL_B),
        Paragraph(str(p_), S_CELL_B), Paragraph(str(f_) if f_ else '', S_CELL),
        Paragraph(str(b_) if b_ else '', S_CELL), Paragraph(str(n_) if n_ else '', S_CELL),
        Paragraph(r_, S_CELL_B),
    ])
# Total row
tbl_rows_data.append([
    Paragraph('TOTAL', S_CELL_B), Paragraph('', S_CELL_B),
    Paragraph(str(total), S_CELL_B), Paragraph(str(passed), S_CELL_B),
    Paragraph(str(failed) if failed else '', S_CELL_B),
    Paragraph(str(blocked) if blocked else '', S_CELL_B),
    Paragraph(str(not_run) if not_run else '', S_CELL_B),
    Paragraph(f'{pass_rate}%', S_CELL_B),
])

tbl_table = Table(tbl_rows_data, colWidths=[20*mm, 55*mm, 14*mm, 14*mm, 12*mm, 16*mm, 16*mm, 18*mm])
tbl_ts = TableStyle(list(hdr_style._cmds) + [
    ('BACKGROUND', (0,-1), (-1,-1), TOTAL_BG),
    ('FONTNAME',   (0,-1), (-1,-1), 'Helvetica-Bold'),
    ('LINEABOVE',  (0,-1), (-1,-1), 2, NAVY),
])
for i, tbl_n in enumerate(TABLES_TESTED, 1):
    short = tbl_n.split('.')[-1]
    f_ = sum(1 for t in TEST_RESULTS if short.lower() in t['test_id'].lower() and t['status']=='Fail')
    b_ = sum(1 for t in TEST_RESULTS if short.lower() in t['test_id'].lower() and t['status']=='Blocked')
    if f_: tbl_ts.add('BACKGROUND', (0,i), (-1,i), HexColor('#FFF0F0'))
    elif b_: tbl_ts.add('BACKGROUND', (0,i), (-1,i), HexColor('#FFFBE6'))
tbl_table.setStyle(tbl_ts)
story.append(tbl_table)
story.append(sp(12))

# Results by priority
story.append(Paragraph('Results by Priority', S_H3))
story.append(sp(4))
pri_hdr = [Paragraph(h, S_CELL_W) for h in ['Priority','Total','Pass','Fail','Blocked','Not Run','Pass Rate']]
pri_data = [pri_hdr]
for pri, pbg in [('Critical',CRIT_BG),('High',HIGH_BG),('Medium',MED_BG),('Low',LOW_BG)]:
    t_ = sum(1 for t in TEST_RESULTS if t['priority']==pri)
    if not t_: continue
    p_ = sum(1 for t in TEST_RESULTS if t['priority']==pri and t['status']=='Pass')
    f_ = sum(1 for t in TEST_RESULTS if t['priority']==pri and t['status']=='Fail')
    b_ = sum(1 for t in TEST_RESULTS if t['priority']==pri and t['status']=='Blocked')
    n_ = sum(1 for t in TEST_RESULTS if t['priority']==pri and t['status']=='Not Run')
    r_ = round(p_/t_*100) if t_ else 0
    pri_data.append([
        Paragraph(pri.upper(), S_CELL_W),
        Paragraph(str(t_), S_CELL_B), Paragraph(str(p_), S_CELL_B),
        Paragraph(str(f_) if f_ else '', S_CELL),
        Paragraph(str(b_) if b_ else '', S_CELL),
        Paragraph(str(n_) if n_ else '', S_CELL),
        Paragraph(f'{r_}%', S_CELL_B),
    ])
pri_data.append([
    Paragraph('TOTAL', S_CELL_B), Paragraph(str(total), S_CELL_B),
    Paragraph(str(passed), S_CELL_B), Paragraph(str(failed) if failed else '', S_CELL_B),
    Paragraph(str(blocked) if blocked else '', S_CELL_B),
    Paragraph(str(not_run) if not_run else '', S_CELL_B),
    Paragraph(f'{pass_rate}%', S_CELL_B),
])
pri_table = Table(pri_data, colWidths=[25*mm, 18*mm, 18*mm, 18*mm, 18*mm, 18*mm, 20*mm])
pri_ts = TableStyle([
    ('BACKGROUND', (0,0), (-1,0), NAVY),
    ('FONTSIZE',   (0,0), (-1,-1), 9),
    ('ALIGN',      (1,0), (-1,-1), 'CENTRE'),
    ('VALIGN',     (0,0), (-1,-1), 'MIDDLE'),
    ('GRID',       (0,0), (-1,-1), 0.5, HexColor('#d0d0d0')),
    ('TOPPADDING', (0,0), (-1,-1), 6), ('BOTTOMPADDING',(0,0),(-1,-1),6),
    ('LEFTPADDING',(0,0), (-1,-1), 8), ('RIGHTPADDING',(0,0),(-1,-1),8),
    ('BACKGROUND', (0,-1), (-1,-1), TOTAL_BG),
    ('FONTNAME',   (0,-1), (-1,-1), 'Helvetica-Bold'),
    ('LINEABOVE',  (0,-1), (-1,-1), 2, NAVY),
])
for i, (pri, pbg) in enumerate([p for p in [('Critical',CRIT_BG),('High',HIGH_BG),('Medium',MED_BG),('Low',LOW_BG)] if sum(1 for t in TEST_RESULTS if t['priority']==p[0])], 1):
    pri_ts.add('BACKGROUND', (0,i), (0,i), pbg)
    pri_ts.add('TEXTCOLOR',  (0,i), (0,i), white)
    if i % 2 == 0: pri_ts.add('BACKGROUND', (1,i), (-1,i), ALT_BG)
pri_table.setStyle(pri_ts)
story.append(pri_table)
story.append(sp(20))
story.append(Paragraph(f'Report auto-generated by Medallion-Test-Forge &nbsp;&middot;&nbsp; {today}', S_FOOTER))
story.append(PageBreak())

# ═══════════════════════════════════════════════════════
# PAGES 4+: Test case list — one page per table
# ═══════════════════════════════════════════════════════
for tbl in TABLES_TESTED:
    short = tbl.split('.')[-1]
    parts = tbl.split('.')
    display = '.'.join(parts[-2:]) if len(parts) >= 2 else tbl
    # Match by explicit 'table' key if present, otherwise fall back to test_id matching
    t_rows = [t for t in TEST_RESULTS if 
              t.get('table', '') == tbl or                          # exact table match
              t.get('table', '') == short or                        # short name match
              short.lower() in t.get('table', '').lower() or       # partial table match
              short.lower() in t['test_id'].lower()]                # test_id fallback

    # Table banner
    banner = Table([[Paragraph(f'TABLE: {display} &nbsp;&middot;&nbsp; {len(t_rows)} test cases', S_CELL_W)]],
                   colWidths=[CW])
    banner.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), TBL_BG),
        ('TOPPADDING', (0,0), (-1,-1), 8), ('BOTTOMPADDING',(0,0),(-1,-1),8),
        ('LEFTPADDING',(0,0), (-1,-1), 10),
    ]))
    story.append(Paragraph('Test Case Results', S_H2))
    story.append(navy_hr())
    story.append(banner)

    # Test case table
    tc_hdr = [Paragraph(h, S_CELL_W) for h in ['Test ID','Category','Priority','Test Case','Status']]
    tc_data = [tc_hdr]
    for t in t_rows:
        pbg, pfg = pri_color(t['priority'])
        sbg, sfg = sta_color(t['status'])
        tc_data.append([
            Paragraph(t['test_id'], S_CELL),
            Paragraph(t['category'], S_CELL),
            Paragraph(t['priority'].upper(), ParagraphStyle('px', parent=S_CELL, textColor=pfg, fontName='Helvetica-Bold')),
            Paragraph(t['test_case'], S_CELL),
            Paragraph(t['status'], ParagraphStyle('sx', parent=S_CELL, textColor=sfg, fontName='Helvetica-Bold')),
        ])

    tc_table = Table(tc_data, colWidths=[25*mm, 30*mm, 18*mm, 65*mm, 22*mm])
    tc_ts = TableStyle([
        ('BACKGROUND', (0,0), (-1,0), NAVY_LT),
        ('FONTSIZE',   (0,0), (-1,-1), 9),
        ('VALIGN',     (0,0), (-1,-1), 'MIDDLE'),
        ('GRID',       (0,0), (-1,-1), 0.5, HexColor('#d0d0d0')),
        ('TOPPADDING', (0,0), (-1,-1), 6), ('BOTTOMPADDING',(0,0),(-1,-1),6),
        ('LEFTPADDING',(0,0), (-1,-1), 6), ('RIGHTPADDING',(0,0),(-1,-1),6),
    ])
    for i, t in enumerate(t_rows, 1):
        pbg, pfg = pri_color(t['priority'])
        sbg, sfg = sta_color(t['status'])
        row_color = FAIL_BG if t['status']=='Fail' else BLOCK_BG if t['status']=='Blocked' else NOTRUN_BG if t['status']=='Not Run' else (ALT_BG if i%2==0 else white)
        tc_ts.add('BACKGROUND', (0,i), (-1,i), row_color)
        tc_ts.add('BACKGROUND', (2,i), (2,i), pbg)
        tc_ts.add('BACKGROUND', (4,i), (4,i), sbg)
    tc_table.setStyle(tc_ts)
    story.append(tc_table)
    story.append(sp(20))
    story.append(Paragraph(f'Report auto-generated by Medallion-Test-Forge &nbsp;&middot;&nbsp; {today}', S_FOOTER))
    story.append(PageBreak())

# ═══════════════════════════════════════════════════════
# Failures and Blocked
# ═══════════════════════════════════════════════════════
story.append(Paragraph('Failures and Blocked Tests', S_H2))
story.append(navy_hr())

failures_list = [t for t in TEST_RESULTS if t['status']=='Fail']
blocked_list  = [t for t in TEST_RESULTS if t['status']=='Blocked']

story.append(Paragraph('Failed Tests', S_H3))
story.append(sp(4))

if failures_list:
    for t in failures_list:
        pbg, pfg = pri_color(t['priority'])
        card_data = [
            # Header row
            [Paragraph(t['test_id'] + '   ' + t['priority'].upper(), S_CARD_ID),
             Paragraph(t['test_id'].rsplit('-',1)[0], S_NOTE)],
            # Body rows
            [Paragraph('Test Case',       S_CARD_L), Paragraph(t['test_case'],       S_CARD_V)],
            [Paragraph('What Was Tested', S_CARD_L), Paragraph(t['what_was_tested'], S_CARD_V)],
            [Paragraph('Failure Detail',  S_CARD_L), Paragraph(t['issue'],            S_CARD_V)],
            [Paragraph('Corrective Action',S_CARD_L),Paragraph(t['corrective_action'],S_CARD_V)],
        ]
        card = Table(card_data, colWidths=[37*mm, CW-37*mm])
        card_ts = TableStyle([
            ('BACKGROUND', (0,0), (-1,0), NAVY_BG),
            ('BACKGROUND', (1,0), (1,0), pbg),
            ('FONTSIZE',   (0,0), (-1,-1), 9.5),
            ('VALIGN',     (0,0), (-1,-1), 'TOP'),
            ('TOPPADDING', (0,0), (-1,-1), 6), ('BOTTOMPADDING',(0,0),(-1,-1),6),
            ('LEFTPADDING',(0,0), (-1,-1), 8), ('RIGHTPADDING',(0,0),(-1,-1),8),
            ('LINEAFTER',  (0,0), (0,-1), 3, FAIL_FG),
            ('LINEBEFORE', (0,0), (0,-1), 3, FAIL_FG),
            ('BOX',        (0,0), (-1,-1), 0.5, HexColor('#d0d0d0')),
            ('INNERGRID',  (0,1), (-1,-1), 0.5, HexColor('#eeeeee')),

        ])
        card.setStyle(card_ts)
        story.append(KeepTogether([card, sp(10)]))
else:
    story.append(Paragraph('No failures recorded.', ParagraphStyle('ni', parent=S_NOTE, fontSize=10)))

story.append(sp(8))
story.append(Paragraph('Blocked Tests — Technical Reasons', S_H3))
story.append(Paragraph('Re-run once technical dependencies are resolved.', S_NOTE))
story.append(sp(4))

if blocked_list:
    for t in blocked_list:
        pbg, pfg = pri_color(t['priority'])
        card_data = [
            [Paragraph(t['test_id'] + '   ' + t['priority'].upper(), S_CARD_ID),
             Paragraph(t['test_id'].rsplit('-',1)[0], S_NOTE)],
            [Paragraph('Test Case',        S_CARD_L), Paragraph(t['test_case'],          S_CARD_V)],
            [Paragraph('Technical Reason', S_CARD_L), Paragraph(t['technical_blocker'],  S_CARD_V)],
            [Paragraph('Resolution',       S_CARD_L), Paragraph(t['corrective_action'],  S_CARD_V)],
        ]
        card = Table(card_data, colWidths=[37*mm, CW-37*mm])
        card_ts = TableStyle([
            ('BACKGROUND', (0,0), (-1,0), NAVY_BG),
            ('BACKGROUND', (1,0), (1,0), pbg),
            ('FONTSIZE',   (0,0), (-1,-1), 9.5),
            ('VALIGN',     (0,0), (-1,-1), 'TOP'),
            ('TOPPADDING', (0,0), (-1,-1), 6), ('BOTTOMPADDING',(0,0),(-1,-1),6),
            ('LEFTPADDING',(0,0), (-1,-1), 8), ('RIGHTPADDING',(0,0),(-1,-1),8),
            ('LINEBEFORE', (0,0), (0,-1), 3, BLOCK_FG),
            ('BOX',        (0,0), (-1,-1), 0.5, HexColor('#d0d0d0')),
            ('INNERGRID',  (0,1), (-1,-1), 0.5, HexColor('#eeeeee')),

        ])
        card.setStyle(card_ts)
        story.append(KeepTogether([card, sp(10)]))
else:
    story.append(Paragraph('No blocked tests.', ParagraphStyle('ni2', parent=S_NOTE, fontSize=10)))

story.append(sp(20))
story.append(Paragraph(f'Report auto-generated by Medallion-Test-Forge &nbsp;&middot;&nbsp; {today}', S_FOOTER))
story.append(PageBreak())

# ═══════════════════════════════════════════════════════
# Technical Completion Summary
# ═══════════════════════════════════════════════════════
story.append(Paragraph('Technical Completion Summary', S_H2))
story.append(navy_hr())
story.append(sp(4))

compl_data = [
    ['Test Execution Date',       EXEC_DATE],
    ['Total Tests in Scope',      str(total)],
    ['Tests Executed',            f'{executed} ({round(executed/total*100) if total else 0}% of scope)'],
    ['Tests Passed',              f'{passed} ({pass_rate}% of total)'],
    ['Tests Failed — Open',       str(failed)],
    ['Tests Blocked — Technical', str(blocked)],
    ['Tests Not Run',             str(not_run)],
    ['Critical Pass Rate',        f'{cp} of {ct} ({cr}%)'],
]
compl_table = Table([[Paragraph(k, S_CELL_B), Paragraph(v, S_CELL)] for k,v in compl_data],
                    colWidths=[58*mm, CW-58*mm])
compl_table.setStyle(TableStyle([
    ('BACKGROUND', (0,0), (0,-1), NAVY_BG),
    ('FONTSIZE',   (0,0), (-1,-1), 10.5),
    ('VALIGN',     (0,0), (-1,-1), 'MIDDLE'),
    ('GRID',       (0,0), (-1,-1), 0.5, HexColor('#d0d0d0')),
    ('TOPPADDING', (0,0), (-1,-1), 7), ('BOTTOMPADDING',(0,0),(-1,-1),7),
    ('LEFTPADDING',(0,0), (-1,-1), 10),('RIGHTPADDING',(0,0),(-1,-1),10),
    ('ROWBACKGROUNDS',(0,0),(-1,-1),[white, ALT_BG]),
]))
story.append(compl_table)
story.append(sp(12))
story.append(Paragraph('Key Validations Confirmed', S_H3))
story.append(sp(4))
for v in KEY_VALIDATIONS:
    story.append(Paragraph(f'&#10003; &nbsp; {v}', S_CONFIRM))
story.append(sp(20))
story.append(Paragraph(f'Report auto-generated by Medallion-Test-Forge &nbsp;&middot;&nbsp; {today}', S_FOOTER))
story.append(PageBreak())

# ═══════════════════════════════════════════════════════
# Promotion Decision + Completion Record
# ═══════════════════════════════════════════════════════
story.append(Paragraph('Promotion Decision &amp; Completion Record', S_H2))
story.append(navy_hr())
story.append(sp(4))

# Decision title
story.append(Paragraph(f'PROMOTION DECISION: {PROJECT} {ENV} &rarr; {next_env}', S_CELL_B))
story.append(sp(6))

# Decision options
options = [
    ('GO',             verdict=='GO',            PASS_BG, PASS_FG,  'All Critical and High tests passed.'),
    ('CONDITIONAL GO', verdict=='CONDITIONAL GO', BLOCK_BG,BLOCK_FG, 'Technical blockers tracked. Data accuracy validated.'),
    ('NO-GO',          verdict=='NO-GO',          FAIL_BG, FAIL_FG,  'Critical/High failures unresolved.'),
]
for opt_label, selected, obg, ofg, opt_desc in options:
    if selected:
        d_data = [[Paragraph(f'&#10003; &nbsp; {opt_label}', ParagraphStyle('ds', parent=S_DEC_SEL, textColor=ofg, fontName='Helvetica-Bold')),
                   Paragraph(opt_desc, ParagraphStyle('dd', parent=S_DEC_SEL, textColor=ofg))]]
        d_table = Table(d_data, colWidths=[40*mm, CW-40*mm])
        d_table.setStyle(TableStyle([
            ('BACKGROUND',(0,0),(-1,-1), obg),
            ('TOPPADDING',(0,0),(-1,-1),8), ('BOTTOMPADDING',(0,0),(-1,-1),8),
            ('LEFTPADDING',(0,0),(-1,-1),10),('RIGHTPADDING',(0,0),(-1,-1),10),
            ('ROUNDEDCORNERS', [4]),
            ('BOX',(0,0),(-1,-1),1,ofg),
        ]))
    else:
        d_data = [[Paragraph(f'&#9675; &nbsp; {opt_label}', S_DEC_OPT), Paragraph(opt_desc, S_DEC_OPT)]]
        d_table = Table(d_data, colWidths=[40*mm, CW-40*mm])
        d_table.setStyle(TableStyle([
            ('TOPPADDING',(0,0),(-1,-1),6), ('BOTTOMPADDING',(0,0),(-1,-1),6),
            ('LEFTPADDING',(0,0),(-1,-1),10),
            ('LINEBELOW',(0,0),(-1,-1),0.5,HexColor('#eeeeee')),
        ]))
    story.append(d_table)
    story.append(sp(4))

story.append(sp(12))
story.append(Paragraph('Technical Completion Record', S_H3))
story.append(Paragraph('Record of technical review completion.', S_NOTE))
story.append(sp(6))

sign_hdr = [Paragraph(h, S_CELL_W) for h in ['Role','Name','Completion Date','Status','Notes']]
sign_data = [sign_hdr]
for role in ['Data Engineer','QA Lead','Technical Lead','Project Manager']:
    sign_data.append([Paragraph(role, S_CELL_B)] + [Paragraph('', S_CELL)]*4)
sign_table = Table(sign_data, colWidths=[35*mm, 40*mm, 32*mm, 25*mm, CW-132*mm])
sign_ts = TableStyle([
    ('BACKGROUND', (0,0), (-1,0), NAVY),
    ('FONTSIZE',   (0,0), (-1,-1), 9.5),
    ('VALIGN',     (0,0), (-1,-1), 'MIDDLE'),
    ('GRID',       (0,0), (-1,-1), 0.5, HexColor('#d0d0d0')),
    ('TOPPADDING', (0,0), (-1,-1), 8), ('BOTTOMPADDING',(0,0),(-1,-1),8),
    ('LEFTPADDING',(0,0), (-1,-1), 8), ('RIGHTPADDING',(0,0),(-1,-1),8),
    ('ROWBACKGROUNDS',(0,1),(-1,-1),[white, ALT_BG]),
])
sign_table.setStyle(sign_ts)
story.append(sign_table)
story.append(sp(20))
story.append(Paragraph(f'Report auto-generated by Medallion-Test-Forge &nbsp;&middot;&nbsp; {today} &nbsp;&middot;&nbsp; For SQL queries and sample data refer to the Excel workbook.', S_FOOTER))

# ── Build ─────────────────────────────────────────────
doc.build(story)
print(f"Saved: {OUTPUT_PATH}")
print(f"Pages: {len(TABLES_TESTED) + 6} expected")