"""Generate fictional fund documents for the plain-RAG baseline test (AGT-061).

Every fund, fund house and figure here is invented. Run:
    uv run --no-project --with reportlab python make_docs.py
"""

from pathlib import Path

from reportlab.graphics.shapes import Drawing, Line, String, Wedge
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Table,
    TableStyle,
)

OUT = Path(__file__).parent / "docs"
STYLES = getSampleStyleSheet()
NOTICE = "FICTIONAL SAMPLE for software testing. Not a real fund. Not investment material."


def h1(text):
    return Paragraph(text, STYLES["Heading1"])


def h2(text):
    return Paragraph(text, STYLES["Heading2"])


def p(text):
    return Paragraph(text, STYLES["BodyText"])


def table(rows, spans=(), widths=None, header_rows=1):
    style = [
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("BACKGROUND", (0, 0), (-1, header_rows - 1), colors.lightgrey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    style += [("SPAN", start, end) for start, end in spans]
    return Table(rows, style=TableStyle(style), colWidths=widths, repeatRows=header_rows)


def riskometer(level_index, with_label):
    """A half-dial with six bands and a needle. `with_label=False` states the level nowhere in text."""
    names = ["Low", "Low to Moderate", "Moderate", "Moderately High", "High", "Very High"]
    palette = [colors.darkgreen, colors.green, colors.yellow, colors.orange, colors.orangered, colors.red]
    d = Drawing(240, 130)
    for i, fill in enumerate(palette):
        d.add(Wedge(120, 20, 90, 180 - (i + 1) * 30, 180 - i * 30, fillColor=fill, strokeColor=colors.white))
    import math

    angle = math.radians(180 - level_index * 30 - 15)
    d.add(Line(120, 20, 120 + 80 * math.cos(angle), 20 + 80 * math.sin(angle), strokeWidth=3))
    d.add(String(120, 118, "Riskometer", textAnchor="middle", fontSize=10))
    if with_label:
        d.add(String(120, 4, f"Risk level: {names[level_index]}", textAnchor="middle", fontSize=10))
    return d


def build(filename, story):
    def footer(canvas, doc):
        canvas.setFont("Helvetica", 7)
        canvas.drawString(40, 25, NOTICE)
        canvas.drawRightString(A4[0] - 40, 25, f"Page {doc.page}")

    SimpleDocTemplate(str(OUT / filename), pagesize=A4, title=filename).build(
        story, onFirstPage=footer, onLaterPages=footer
    )


def holdings(prefix, count):
    rows = [["Holding", "Sector", "% of net assets"]]
    sectors = ["Banking", "Software", "Energy", "Pharma", "Consumer", "Metals"]
    for i in range(1, count + 1):
        rows.append([f"{prefix} Holding {i:02d} Ltd", sectors[i % 6], f"{(count - i + 8) / 12:.2f}"])
    return table(rows, widths=[220, 150, 100])


def alpha():
    return [
        h1("Zephyr Alpha Bluechip Fund: Factsheet"),
        p("Zephyr Sample Mutual Fund (fictional). Data as of 30 November 2026."),
        h2("Fund overview"),
        p("An open-ended equity scheme investing mainly in large companies. Benchmark: Sample 100 Index. "
          "Fund manager: R. Placeholder. Inception date: 4 March 2015. Minimum lump sum: Rs 5,000. "
          "Minimum SIP: Rs 500."),
        h2("Expense ratio"),
        table(
            [["Plan", "Total expense ratio (% p.a.)", ""], ["", "Base", "Including GST"],
             ["Regular", "1.62", "1.84"], ["Direct", "0.71", "0.81"]],
            spans=[((1, 0), (2, 0)), ((0, 0), (0, 1))], widths=[140, 130, 130], header_rows=2,
        ),
        h2("Load structure"),
        p("Entry load: Nil."),
        table(
            [["Holding period from allotment", "Exit load"], ["Up to 90 days", "2.00%"],
             ["91 days to 365 days", "1.00%"], ["More than 365 days", "Nil"]],
            widths=[260, 140],
        ),
        p("Footnote 1: No exit load applies to redemption of up to 10% of units allotted, in each "
          "financial year. Units above this limit attract the load shown."),
        PageBreak(),
        h2("Risk"),
        riskometer(5, with_label=True),
        p("Suitable for investors seeking long-term capital growth over five years or more."),
        h2("Performance (CAGR %)"),
        table(
            [["Period", "Fund", "Benchmark"], ["1 year", "11.4", "10.2"], ["3 years", "14.1", "13.0"],
             ["5 years", "15.6", "14.4"]], widths=[150, 100, 100],
        ),
        h2("Top holdings"),
        holdings("Alpha", 12),
    ]


def beta():
    return [
        h1("Zephyr Beta Flexicap Fund: Factsheet"),
        p("Zephyr Sample Mutual Fund (fictional). Data as of 30 November 2026."),
        h2("Fund overview"),
        p("An open-ended equity scheme investing across large, mid and small companies. Benchmark: Sample "
          "500 Index. Fund manager: S. Example. Inception date: 18 July 2018. Minimum lump sum: Rs 1,000. "
          "Minimum SIP: Rs 100."),
        h2("Expense ratio"),
        table(
            [["Plan", "Total expense ratio (% p.a.)", ""], ["", "Base", "Including GST"],
             ["Regular", "1.78", "2.01"], ["Direct", "0.58", "0.66"]],
            spans=[((1, 0), (2, 0)), ((0, 0), (0, 1))], widths=[140, 130, 130], header_rows=2,
        ),
        h2("Load structure"),
        p("Entry load: Nil. Exit load: as revised. Refer to Addendum No. 3 for the exit load currently "
          "applicable to this scheme."),
        PageBreak(),
        h2("Risk"),
        riskometer(4, with_label=False),
        h2("Performance (CAGR %)"),
        table(
            [["Period", "Fund", "Benchmark"], ["1 year", "9.8", "10.9"], ["3 years", "16.3", "14.7"],
             ["5 years", "17.2", "15.1"]], widths=[150, 100, 100],
        ),
        h2("Top holdings"),
        holdings("Beta", 12),
    ]


def beta_addendum():
    return [
        h1("Addendum No. 3: Zephyr Beta Flexicap Fund"),
        p("Zephyr Sample Mutual Fund (fictional). Effective 1 October 2026."),
        h2("Revised exit load"),
        p("This addendum replaces the earlier exit load of 1.50% within 18 months."),
        table(
            [["Holding period from allotment", "Exit load"], ["Up to 12 months", "1.00%"],
             ["More than 12 months", "Nil"]], widths=[260, 140],
        ),
        h2("Exceptions"),
        p("No exit load applies to switches between the Regular and Direct plans of this scheme, or to "
          "units allotted by reinvestment of income distribution."),
        p("The revised load applies to investments made on or after 1 October 2026."),
    ]


def gamma():
    return [
        h1("Zephyr Gamma Balanced Fund: Factsheet"),
        p("Zephyr Sample Mutual Fund (fictional). Data as of 30 November 2026."),
        h2("Fund overview"),
        p("An open-ended hybrid scheme holding equity and debt. Benchmark: Sample Hybrid 65:35 Index. "
          "Fund manager: T. Dummy. Inception date: 9 January 2020. Minimum lump sum: Rs 5,000. "
          "Minimum SIP: Rs 1,000."),
        h2("Expense ratio"),
        p("Regular plan: 1.95% p.a. including GST."),
        h2("Load structure"),
        p("Entry load: Nil. Exit load: 0.50% if units are redeemed or switched out within 270 days of "
          "allotment. Nil thereafter."),
        h2("Risk"),
        riskometer(3, with_label=True),
        h2("Asset allocation"),
        table(
            [["Asset class", "% of net assets"], ["Equity", "66.2"], ["Debt", "29.5"],
             ["Cash and equivalents", "4.3"]], widths=[220, 140],
        ),
        PageBreak(),
        h2("Full portfolio"),
        holdings("Gamma", 55),
    ]


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    build("zephyr-alpha-bluechip-factsheet.pdf", alpha())
    build("zephyr-beta-flexicap-factsheet.pdf", beta())
    build("zephyr-beta-flexicap-addendum-3.pdf", beta_addendum())
    build("zephyr-gamma-balanced-factsheet.pdf", gamma())
    for path in sorted(OUT.glob("*.pdf")):
        print(path.name, path.stat().st_size)
