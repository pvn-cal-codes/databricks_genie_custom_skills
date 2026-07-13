# ╔══════════════════════════════════════════════════════════════════╗
# ║  CODE REVIEW PDF REPORT SCRIPT — READ BEFORE RUNNING           ║
# ║                                                                  ║
# ║  Genie: Fill the DATA SECTION with actual Python values.         ║
# ║  Do NOT rewrite or simplify the TEMPLATE section.                ║
# ║  Execute this complete file to generate the PDF report.          ║
# ╚══════════════════════════════════════════════════════════════════╝

# ── Step 0: Install dependencies ──────────────────────────────────
import subprocess
import sys


def install_dependencies():
    for lib in ["reportlab"]:
        try:
            __import__(lib)
        except ImportError:
            subprocess.check_call([sys.executable, "-m", "pip", "install", lib, "--quiet"])
            print(f"Installed {lib}")


install_dependencies()

# ── Imports ───────────────────────────────────────────────────────
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.colors import HexColor, white, black
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
    HRFlowable,
    KeepTogether,
    Preformatted,
)

# ═══════════════════════════════════════════════════════════════════
# DATA SECTION — Genie assigns actual Python values here
# ═══════════════════════════════════════════════════════════════════

PROJECT_NAME = "Sample Orders Pipeline"
REVIEW_SCOPE = "PySpark + Delta + Notebook"
REVIEWER = "Pavan Palve"
REVIEW_DATE = datetime.now().strftime("%Y-%m-%d")
REPOSITORY = "orders-pipeline"
BRANCH = "feature/incremental-merge"
STATUS = "Needs Changes"  # Approved | Approved with Suggestions | Needs Changes
RISK_LEVEL = "Critical"   # Critical | High | Medium | Low
FINAL_SCORE = 72.5
TOTAL_PENALTY = 27.5
SEVERITY_COUNTS = {"Critical": 1, "High": 1, "Medium": 2, "Low": 0}

PRIMARY_CONCERNS = [
    "MERGE source is not deduplicated before upsert.",
    "Large fact table is joined before filtering.",
    "Notebook uses hard-coded processing date.",
]

DECISION_SUMMARY = "Do not merge until the Critical and High findings are resolved."

FINDINGS = [
    {
        "id": "DELTA-F001",
        "title": "MERGE source is not deduplicated",
        "severity": "Critical",
        "category": "Production Writes / MERGE",
        "multiplier": 1.4,
        "score": 14.0,
        "fix_priority": "Must fix before merge",
        "auto_fix": "Partial",
        "location": "Notebook Cell 8",
        "issue": "The source DataFrame is merged directly into the target table without deduplication.",
        "why_it_matters": "If multiple source rows match the same target key, the MERGE can fail or update the target table unpredictably.",
        "current_code": "target_table.alias('target').merge(updates_df.alias('source'), 'target.order_id = source.order_id').whenMatchedUpdateAll().whenNotMatchedInsertAll().execute()",
        "recommended_code": "source_deduped_df = updates_df.withColumn('rn', row_number().over(order_window)).filter(col('rn') == 1).drop('rn')",
        "rule_applied": "MERGE source must be deduplicated before upsert when source may contain multiple records per business key.",
        "developer_action": "Deduplicate the MERGE source using deterministic ordering before executing the MERGE.",
        "developer_question": "Is order_id the correct unique business key, and should latest record selection use updated_at, ingestion_timestamp, or _commit_version?",
    },
    {
        "id": "PY-F002",
        "title": "Large table joined before filtering",
        "severity": "High",
        "category": "Performance / Cost / Scalability",
        "multiplier": 1.2,
        "score": 7.2,
        "fix_priority": "Should fix before merge",
        "auto_fix": "Yes",
        "location": "Notebook Cell 5",
        "issue": "The orders DataFrame is joined with customers before applying the order_date filter.",
        "why_it_matters": "Joining before filtering can create avoidable shuffle, higher runtime, and unnecessary compute cost.",
        "current_code": "orders_df.join(customers_df, 'customer_id').filter(col('order_date') >= processing_date)",
        "recommended_code": "recent_orders_df = orders_df.filter(col('order_date') >= processing_date)\nresult_df = recent_orders_df.join(customers_df, 'customer_id')",
        "rule_applied": "Filter large DataFrames before joins.",
        "developer_action": "Apply the date filter before joining to customer data.",
        "developer_question": "",
    },
]

OPEN_QUESTIONS = [
    {
        "id": "DELTA-F001",
        "question": "Is order_id the correct MERGE business key?",
        "why_it_matters": "Determines safe deduplication and upsert behavior.",
        "blocks_merge": "Yes",
    }
]

ACTION_CHECKLIST = {
    "blocking": [
        "DELTA-F001: Deduplicate MERGE source before upsert.",
        "PY-F002: Filter large DataFrame before join.",
    ],
    "recommended": [
        "Parameterize processing date using notebook widgets or job parameters.",
        "Add markdown explanation for key notebook transformation cells.",
    ],
    "before_re_review": [
        "Run the job on representative data volume.",
        "Validate target row counts and duplicate business keys.",
        "Attach job run link or validation output for re-review.",
    ],
}

DECISION_REASONS = [
    "At least one Critical finding exists.",
    "The production write path has unresolved MERGE correctness risk.",
    "Final review score is below the approval threshold.",
]

REQUIRED_BEFORE_MERGE = [
    "Resolve DELTA-F001 by deduplicating source before MERGE.",
    "Resolve PY-F002 by filtering before join.",
    "Confirm MERGE business key and latest-record ordering columns.",
]

OUTPUT_PATH = f"{PROJECT_NAME.replace(' ', '_')}_{REVIEW_SCOPE.replace(' ', '').replace('+', '')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_CodeReview.pdf"

# ═══════════════════════════════════════════════════════════════════
# TEMPLATE SECTION — DO NOT MODIFY BELOW THIS LINE
# ═══════════════════════════════════════════════════════════════════

# ── Colors ────────────────────────────────────────────────────────
NAVY = HexColor("#1F3864")
NAVY_LT = HexColor("#2E75B6")
NAVY_BG = HexColor("#EEF2F8")
ALT_BG = HexColor("#F4F6FA")
GRID = HexColor("#D0D0D0")
TEXT = HexColor("#1A1A1A")
MUTED = HexColor("#666666")
GREEN_BG = HexColor("#C6EFCE")
GREEN_FG = HexColor("#276221")
RED_BG = HexColor("#FFC7CE")
RED_FG = HexColor("#9C0006")
AMBER_BG = HexColor("#FFEB9C")
AMBER_FG = HexColor("#7B5200")
BLUE_BG = HexColor("#D9EAF7")
BLUE_FG = HexColor("#1F4E79")
GREY_BG = HexColor("#F2F2F2")
CRIT = HexColor("#C00000")
HIGH = HexColor("#E46C0A")
MED = HexColor("#2E75B6")
LOW = HexColor("#70AD47")

W, H = A4

# ── Styles ────────────────────────────────────────────────────────
SS = getSampleStyleSheet()


def sty(name, parent="Normal", **kwargs):
    return ParagraphStyle(name, parent=SS[parent], **kwargs)


S_TITLE = sty("title", fontSize=22, leading=28, textColor=NAVY, fontName="Helvetica-Bold", alignment=TA_CENTER)
S_SUBTITLE = sty("subtitle", fontSize=11, leading=16, textColor=NAVY_LT, alignment=TA_CENTER)
S_H1 = sty("h1", fontSize=16, leading=21, textColor=NAVY, fontName="Helvetica-Bold")
S_H2 = sty("h2", fontSize=13, leading=18, textColor=NAVY, fontName="Helvetica-Bold")
S_H3 = sty("h3", fontSize=10.5, leading=15, textColor=NAVY_LT, fontName="Helvetica-Bold")
S_BODY = sty("body", fontSize=9.5, leading=13.5, textColor=TEXT)
S_SMALL = sty("small", fontSize=8, leading=11, textColor=MUTED)
S_CELL = sty("cell", fontSize=8.4, leading=11.5, textColor=TEXT)
S_CELL_B = sty("cell_b", fontSize=8.4, leading=11.5, textColor=TEXT, fontName="Helvetica-Bold")
S_CELL_W = sty("cell_w", fontSize=8.4, leading=11.5, textColor=white, fontName="Helvetica-Bold")
S_METRIC = sty("metric", fontSize=20, leading=25, textColor=white, fontName="Helvetica-Bold", alignment=TA_CENTER)
S_METRIC_LABEL = sty("metric_label", fontSize=8, leading=10, textColor=white, alignment=TA_CENTER)
S_FOOTER = sty("footer", fontSize=7.5, leading=10, textColor=HexColor("#999999"), alignment=TA_CENTER)
S_CODE = ParagraphStyle("code", parent=SS["Code"], fontSize=7.2, leading=9, leftIndent=4, rightIndent=4)


def esc(value):
    if value is None:
        return ""
    return escape(str(value)).replace("\n", "<br/>")


def p(value, style=S_BODY):
    return Paragraph(esc(value), style)


def sp(height=6):
    return Spacer(1, height)


def hr(color=GRID, thickness=1, space_after=6):
    return HRFlowable(width="100%", thickness=thickness, color=color, spaceAfter=space_after)


def severity_color(severity):
    return {
        "Critical": (CRIT, white),
        "High": (HIGH, white),
        "Medium": (MED, white),
        "Low": (LOW, white),
    }.get(severity, (GREY_BG, TEXT))


def status_colors(status):
    return {
        "Approved": (GREEN_BG, GREEN_FG),
        "Approved with Suggestions": (AMBER_BG, AMBER_FG),
        "Needs Changes": (RED_BG, RED_FG),
    }.get(status, (GREY_BG, TEXT))


def safe_float(value):
    try:
        return float(value)
    except Exception:
        return 0.0


def compute_counts(findings):
    counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
    for finding in findings:
        sev = finding.get("severity", "Low")
        counts[sev] = counts.get(sev, 0) + 1
    return counts


def compute_penalty(findings):
    return round(sum(safe_float(f.get("score", 0)) for f in findings), 1)


# Derive counts/score from findings if DATA SECTION values are inconsistent or omitted.
if FINDINGS:
    derived_counts = compute_counts(FINDINGS)
    if not SEVERITY_COUNTS or sum(SEVERITY_COUNTS.values()) != len(FINDINGS):
        SEVERITY_COUNTS = derived_counts
    if TOTAL_PENALTY is None:
        TOTAL_PENALTY = compute_penalty(FINDINGS)
    if FINAL_SCORE is None:
        FINAL_SCORE = round(max(0, 100 - compute_penalty(FINDINGS)), 1)

# ── Document setup ────────────────────────────────────────────────
doc = SimpleDocTemplate(
    OUTPUT_PATH,
    pagesize=A4,
    leftMargin=18 * mm,
    rightMargin=18 * mm,
    topMargin=16 * mm,
    bottomMargin=14 * mm,
    title=f"{PROJECT_NAME} Code Review Report",
)
content_width = W - 36 * mm
story = []

# ── Common tables/helpers ─────────────────────────────────────────
def add_footer():
    story.append(sp(10))
    story.append(Paragraph(f"Generated by Genie Code Review Skill · {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", S_FOOTER))


def metric_cell(value, label, bg):
    return [Paragraph(str(value), S_METRIC), Paragraph(label, S_METRIC_LABEL)]


def make_key_value_table(rows):
    data = [[p(k, S_CELL_B), p(v, S_CELL)] for k, v in rows]
    tbl = Table(data, colWidths=[42 * mm, content_width - 42 * mm])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), NAVY_BG),
        ("GRID", (0, 0), (-1, -1), 0.5, GRID),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
    ]))
    return tbl


def code_block(text):
    if not text:
        return Paragraph("Not provided", S_SMALL)
    clean = str(text)
    if len(clean) > 1800:
        clean = clean[:1800] + "\n... [truncated in PDF]"
    return Preformatted(clean, S_CODE, maxLineLength=95)


# ═══════════════════════════════════════════════════════════════════
# PAGE 1 — Cover
# ═══════════════════════════════════════════════════════════════════
story.append(sp(30))
story.append(hr(NAVY, 2.5, 14))
story.append(Paragraph("Code Review Executive Report", S_TITLE))
story.append(sp(8))
story.append(Paragraph(f"{esc(PROJECT_NAME)} · {esc(REVIEW_SCOPE)}", S_SUBTITLE))
story.append(sp(22))

status_bg, status_fg = status_colors(STATUS)
cover_rows = [
    ("Project", PROJECT_NAME),
    ("Repository", REPOSITORY),
    ("Branch", BRANCH),
    ("Review Scope", REVIEW_SCOPE),
    ("Reviewer", REVIEWER),
    ("Review Date", REVIEW_DATE),
    ("Status", STATUS),
    ("Risk Level", RISK_LEVEL),
    ("Final Review Score", f"{FINAL_SCORE} / 100"),
]
story.append(make_key_value_table(cover_rows))
story.append(sp(18))

score_tbl = Table([[Paragraph(f"{FINAL_SCORE} / 100", S_METRIC), Paragraph(esc(STATUS), S_METRIC)]], colWidths=[content_width / 2, content_width / 2], rowHeights=[22 * mm])
score_tbl.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (0, 0), NAVY_LT),
    ("BACKGROUND", (1, 0), (1, 0), status_bg),
    ("TEXTCOLOR", (1, 0), (1, 0), status_fg),
    ("GRID", (0, 0), (-1, -1), 2, white),
    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
]))
story.append(score_tbl)
add_footer()
story.append(PageBreak())

# ═══════════════════════════════════════════════════════════════════
# PAGE 2 — Executive Summary
# ═══════════════════════════════════════════════════════════════════
story.append(Paragraph("Executive Summary", S_H1))
story.append(hr(NAVY, 2, 8))

summary_rows = [
    ("Status", STATUS),
    ("Risk Level", RISK_LEVEL),
    ("Final Review Score", f"{FINAL_SCORE} / 100"),
    ("Total Findings", str(len(FINDINGS))),
    ("Critical", str(SEVERITY_COUNTS.get("Critical", 0))),
    ("High", str(SEVERITY_COUNTS.get("High", 0))),
    ("Medium", str(SEVERITY_COUNTS.get("Medium", 0))),
    ("Low", str(SEVERITY_COUNTS.get("Low", 0))),
    ("Total Penalty", str(TOTAL_PENALTY)),
    ("Decision", DECISION_SUMMARY),
]
story.append(make_key_value_table(summary_rows))
story.append(sp(12))
story.append(Paragraph("Primary Concerns", S_H2))
for item in PRIMARY_CONCERNS:
    story.append(Paragraph(f"• {esc(item)}", S_BODY))
    story.append(sp(2))
add_footer()
story.append(PageBreak())

# ═══════════════════════════════════════════════════════════════════
# PAGE 3 — Findings Summary
# ═══════════════════════════════════════════════════════════════════
story.append(Paragraph("Findings Summary", S_H1))
story.append(hr(NAVY, 2, 8))

metrics = [[
    metric_cell(len(FINDINGS), "Findings", NAVY),
    metric_cell(SEVERITY_COUNTS.get("Critical", 0), "Critical", CRIT),
    metric_cell(SEVERITY_COUNTS.get("High", 0), "High", HIGH),
    metric_cell(SEVERITY_COUNTS.get("Medium", 0), "Medium", MED),
    metric_cell(SEVERITY_COUNTS.get("Low", 0), "Low", LOW),
    metric_cell(FINAL_SCORE, "Score", NAVY_LT),
]]
metric_width = content_width / 6
metric_table = Table(metrics, colWidths=[metric_width] * 6, rowHeights=[24 * mm])
metric_table.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (0, 0), NAVY),
    ("BACKGROUND", (1, 0), (1, 0), CRIT),
    ("BACKGROUND", (2, 0), (2, 0), HIGH),
    ("BACKGROUND", (3, 0), (3, 0), MED),
    ("BACKGROUND", (4, 0), (4, 0), LOW),
    ("BACKGROUND", (5, 0), (5, 0), NAVY_LT),
    ("GRID", (0, 0), (-1, -1), 2, white),
    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
]))
story.append(metric_table)
story.append(sp(12))

header = ["ID", "Severity", "Category", "Score", "Finding", "Fix Priority"]
data = [[Paragraph(h, S_CELL_W) for h in header]]
for f in FINDINGS:
    data.append([
        p(f.get("id", ""), S_CELL_B),
        p(f.get("severity", ""), S_CELL_B),
        p(f.get("category", ""), S_CELL),
        p(f.get("score", ""), S_CELL_B),
        p(f.get("title", ""), S_CELL),
        p(f.get("fix_priority", ""), S_CELL),
    ])
summary_table = Table(data, colWidths=[23 * mm, 22 * mm, 38 * mm, 16 * mm, 50 * mm, content_width - 149 * mm])
style = TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), NAVY),
    ("GRID", (0, 0), (-1, -1), 0.5, GRID),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("TOPPADDING", (0, 0), (-1, -1), 5),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, ALT_BG]),
])
for row_idx, f in enumerate(FINDINGS, start=1):
    bg, fg = severity_color(f.get("severity", ""))
    style.add("BACKGROUND", (1, row_idx), (1, row_idx), bg)
    style.add("TEXTCOLOR", (1, row_idx), (1, row_idx), fg)
summary_table.setStyle(style)
story.append(summary_table)
story.append(sp(12))
story.append(Paragraph("Score Computation", S_H2))
story.append(Paragraph(f"Base Score: 100 · Total Penalty: {TOTAL_PENALTY} · Final Review Score: {FINAL_SCORE} / 100", S_BODY))
add_footer()
story.append(PageBreak())

# ═══════════════════════════════════════════════════════════════════
# PAGES 4..N — Detailed Findings
# ═══════════════════════════════════════════════════════════════════
story.append(Paragraph("Detailed Findings", S_H1))
story.append(hr(NAVY, 2, 8))

for idx, f in enumerate(FINDINGS, start=1):
    sev_bg, sev_fg = severity_color(f.get("severity", ""))
    title = f"{f.get('id', '')} — {f.get('title', '')}"
    card_header = Table([[Paragraph(esc(title), S_CELL_W), Paragraph(esc(f.get("severity", "")), S_CELL_W)]], colWidths=[content_width - 32 * mm, 32 * mm])
    card_header.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), NAVY),
        ("BACKGROUND", (1, 0), (1, 0), sev_bg),
        ("TEXTCOLOR", (1, 0), (1, 0), sev_fg),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))

    meta_rows = [
        ("Category", f.get("category", "")),
        ("Multiplier", f.get("multiplier", "")),
        ("Finding Score", f.get("score", "")),
        ("Fix Priority", f.get("fix_priority", "")),
        ("Auto-Fix", f.get("auto_fix", "")),
        ("Location", f.get("location", "")),
    ]

    block = [card_header, sp(4), make_key_value_table(meta_rows), sp(6)]
    for label, key in [
        ("Issue", "issue"),
        ("Why It Matters", "why_it_matters"),
        ("Developer Action", "developer_action"),
        ("Developer Question", "developer_question"),
        ("Genie Rule Applied", "rule_applied"),
    ]:
        value = f.get(key, "")
        if value:
            block.append(Paragraph(label, S_H3))
            block.append(Paragraph(esc(value), S_BODY))
            block.append(sp(4))

    if f.get("current_code"):
        block.append(Paragraph("Current Code", S_H3))
        block.append(code_block(f.get("current_code")))
        block.append(sp(4))
    if f.get("recommended_code"):
        block.append(Paragraph("Recommended Code / Pattern", S_H3))
        block.append(code_block(f.get("recommended_code")))
        block.append(sp(8))

    story.append(KeepTogether(block))
    if idx % 2 == 0 and idx < len(FINDINGS):
        add_footer()
        story.append(PageBreak())
    else:
        story.append(sp(8))

add_footer()
story.append(PageBreak())

# ═══════════════════════════════════════════════════════════════════
# Open Questions and Missing Context
# ═══════════════════════════════════════════════════════════════════
story.append(Paragraph("Open Questions and Missing Context", S_H1))
story.append(hr(NAVY, 2, 8))

if OPEN_QUESTIONS:
    q_data = [[p("ID", S_CELL_W), p("Question", S_CELL_W), p("Why It Matters", S_CELL_W), p("Blocks Merge?", S_CELL_W)]]
    for q in OPEN_QUESTIONS:
        q_data.append([p(q.get("id", ""), S_CELL_B), p(q.get("question", ""), S_CELL), p(q.get("why_it_matters", ""), S_CELL), p(q.get("blocks_merge", ""), S_CELL_B)])
    q_table = Table(q_data, colWidths=[24 * mm, 58 * mm, 62 * mm, content_width - 144 * mm])
    q_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("GRID", (0, 0), (-1, -1), 0.5, GRID),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, ALT_BG]),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(q_table)
else:
    story.append(Paragraph("No open questions were recorded.", S_BODY))

story.append(sp(12))
story.append(Paragraph("Missing Context Rule", S_H2))
story.append(Paragraph("If a recommendation requires business, governance, or pipeline-specific context, Genie must not invent the answer. Genie should provide a safe pattern and ask a targeted developer question.", S_BODY))
add_footer()
story.append(PageBreak())

# ═══════════════════════════════════════════════════════════════════
# Developer Action Checklist
# ═══════════════════════════════════════════════════════════════════
story.append(Paragraph("Developer Action Checklist", S_H1))
story.append(hr(NAVY, 2, 8))
for section, title in [("blocking", "Blocking"), ("recommended", "Recommended"), ("before_re_review", "Before Re-Review")]:
    story.append(Paragraph(title, S_H2))
    items = ACTION_CHECKLIST.get(section, [])
    if items:
        for item in items:
            story.append(Paragraph(f"☐ {esc(item)}", S_BODY))
            story.append(sp(3))
    else:
        story.append(Paragraph("No items recorded.", S_SMALL))
    story.append(sp(8))
add_footer()
story.append(PageBreak())

# ═══════════════════════════════════════════════════════════════════
# Merge Decision Record
# ═══════════════════════════════════════════════════════════════════
story.append(Paragraph("Merge Decision Record", S_H1))
story.append(hr(NAVY, 2, 8))
story.append(make_key_value_table([
    ("Decision", STATUS),
    ("Risk Level", RISK_LEVEL),
    ("Final Review Score", f"{FINAL_SCORE} / 100"),
    ("Decision Summary", DECISION_SUMMARY),
]))
story.append(sp(12))
story.append(Paragraph("Decision Reasons", S_H2))
for reason in DECISION_REASONS:
    story.append(Paragraph(f"• {esc(reason)}", S_BODY))
    story.append(sp(3))
story.append(sp(8))
story.append(Paragraph("Required Before Merge", S_H2))
for item in REQUIRED_BEFORE_MERGE:
    story.append(Paragraph(f"☐ {esc(item)}", S_BODY))
    story.append(sp(3))
story.append(sp(14))
story.append(Paragraph("Completion / Sign-Off", S_H2))
sign_data = [[p("Role", S_CELL_W), p("Name", S_CELL_W), p("Date", S_CELL_W), p("Status", S_CELL_W), p("Notes", S_CELL_W)]]
for role in ["Developer", "Reviewer", "Tech Lead", "Data Owner"]:
    sign_data.append([p(role, S_CELL_B), p("", S_CELL), p("", S_CELL), p("", S_CELL), p("", S_CELL)])
sign_table = Table(sign_data, colWidths=[28 * mm, 40 * mm, 28 * mm, 28 * mm, content_width - 124 * mm], rowHeights=[8 * mm] + [12 * mm] * 4)
sign_table.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), NAVY),
    ("GRID", (0, 0), (-1, -1), 0.5, GRID),
    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, ALT_BG]),
]))
story.append(sign_table)
add_footer()

# ── Build and verify ──────────────────────────────────────────────
doc.build(story)
output = Path(OUTPUT_PATH)
if not output.exists() or output.stat().st_size == 0:
    raise RuntimeError(f"PDF generation failed: {OUTPUT_PATH}")
print(f"Saved: {OUTPUT_PATH}")
print(f"Findings: {len(FINDINGS)}")
print(f"Final Review Score: {FINAL_SCORE} / 100")
print(f"Status: {STATUS}")
