# PDF Executive Report — Output Specification

## Required Libraries
Install these libraries before creating reports: `openpyxl`, `reportlab`

---

## CRITICAL INSTRUCTIONS

1. DO NOT write your own Python. Use ONLY the script below verbatim.
2. COPY the entire script. Only fill the DATA SECTION placeholders.
3. DO NOT simplify or modify the template section.
4. Execute the script using bash_tool. Do NOT output it as text in chat.
5. Verify the output PDF has all required pages before presenting.
6. The Calfus logo loads from references/calfus_logo_b64.txt — bundled with skill.
7. Every TEST_RESULTS dict MUST include a "table" key matching the TABLES_TESTED entry.
   This is how the per-table test case pages are populated at runtime.

---

## Page Structure
- Page 1: Cover — Calfus logo, title, run identity (NO verdict badge)
- Page 2: Executive Summary — bullet points
- Page 3: Test Results Summary — metrics bar + results tables
- Pages 4..N: Test case list — one NEW PAGE per table tested
- Page N+1: Failures and Blocked — card sections, full text, no truncation
- Page N+2: Technical Completion Summary
- Page N+3: Promotion Decision + Completion Record (same page)

---

## File Naming Convention
```
[ProjectName]_[Environment]_[YYYYMMDD]_Executive.pdf
Example: MCSReports_DEV_20260521_143022_Executive.pdf
```

---

## Complete Generation Script

```python
# ── Step 0: Install required libraries ────────────────────────────
import subprocess, sys

def install_dependencies():
    for lib in ['openpyxl', 'reportlab']:
        try:
            __import__(lib)
        except ImportError:
            subprocess.check_call([sys.executable, "-m", "pip", "install", lib, "--quiet"])
            print(f"✅ {lib} installed")

install_dependencies()

# ── Test data ─────────────────────────────────────────────────────
PROJECT   = "{{PROJECT_NAME}}"
ENV       = "{{ENVIRONMENT}}"
ENGINEER  = "{{ENGINEER_NAME}}"
EXEC_DATE = "{{EXECUTION_DATE}}"
SPRINT    = "{{SPRINT_RELEASE}}"
LAYER     = "{{LAYERS_TESTED}}"
TABLES_TESTED = [{{TABLES_LIST}}]  # e.g. "gold.fact_service_order", "gold.fact_demand_summary"

TEST_RESULTS = [
    # One dict per test case — populated from ACTUAL SQL EXECUTION in Step 4.5.
    # Every test must have a real executed status (Pass/Fail/Blocked).
    # Status = Not Run only if SQL could not be generated — should be rare.
    # IMPORTANT: include "table" key matching the fully qualified table name in TABLES_TESTED
    # Required keys: test_id, table, category, priority, test_case, what_was_tested,
    #                status, technical_blocker, issue, corrective_action
    # status: Pass | Fail | Blocked | Not Run | In Progress
    # priority: Critical | High | Medium | Low
    # technical_blocker: populate only when status=Blocked. Technical reason only.
    # Example:
    # {"test_id":"GLD-FSO-001","table":"gold.fact_service_order",
    #  "category":"Data Quality","priority":"Critical",
    #  "test_case":"PK uniqueness","what_was_tested":"order_id uniqueness",
    #  "status":"Pass","technical_blocker":"","issue":"","corrective_action":""},
    {{TEST_RESULT_DICTS}}
]

EXEC_BULLETS = [
    # 7 bullet points — generate from test execution data
    "Scope: {{SCOPE_TEXT}}",
    "Overall Result: {{RESULT_TEXT}}",
    "Critical Tests: {{CRITICAL_TEXT}}",
    "Failures: {{FAILURES_TEXT}}",
    "Blocked: {{BLOCKED_TEXT}}",
    "Confirmed: {{CONFIRMED_TEXT}}",
    "Recommendation: {{RECOMMENDATION_TEXT}}",
]

KEY_VALIDATIONS = [
    # Key validations confirmed — derive from passed Critical tests
    "{{VALIDATION_1}}",
    "{{VALIDATION_2}}",
]

LOGO_B64_PATH = "references/calfus_logo_b64.txt"  # bundled with skill
OUTPUT_PATH   = f'{{PROJECT_NAME}}_{{ENVIRONMENT}}_{datetime.now().strftime("%Y%m%d_%H%M%S")}_Executive.pdf'

# ═══════════════════════════════════════════════════════
# TEMPLATE — DO NOT MODIFY
# ═══════════════════════════════════════════════════════
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                 TableStyle, PageBreak, HRFlowable, Image,
                                 KeepTogether)
from reportlab.platypus.flowables import BalancedColumns
from reportlab.lib.colors import HexColor, white, black
from datetime import datetime
import base64, io, os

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
    with open(LOGO_B64_PATH) as lf:
        logo_bytes = base64.b64decode(lf.read().strip())
    logo_img = Image(io.BytesIO(logo_bytes), width=50*mm, height=19*mm)
    logo_img.hAlign = 'CENTER'
    story.append(sp(20))
    story.append(logo_img)
except:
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

```
