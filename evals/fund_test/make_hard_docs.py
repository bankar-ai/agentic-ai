"""Generate the fictional documents for the HARD question set (AGT-080).

Every fund house, fund, issuer and figure here is invented. Run from this folder:
    uv run --no-project --with reportlab python make_hard_docs.py

Documents written to hard_docs/ (page numbers in questions_hard.json are physical PDF pages,
which equal the "Page N" printed in each footer):
  kestrel-omni-annual-report-fy2026.pdf   long report, multi-page table with one header row only
  kestrel-omni-factsheets-nov2026.pdf     three near-identical fund pages with footnotes that change values
  kestrel-omni-addendum-1.pdf             effective 1 Oct 2026
  kestrel-omni-addendum-2.pdf             effective 1 Dec 2026, replaces part of addendum 1
"""

from pathlib import Path

from make_docs import NOTICE, h1, h2, p, table
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Table,
    TableStyle,
)

OUT = Path(__file__).parent / "hard_docs"
REPORT = "kestrel-omni-annual-report-fy2026.pdf"
HOLDING_COUNT = 150
OTHER_NET_CURRENT_ASSETS = 46_000.00  # Rs lakh
SECTORS = ["Banking", "Software", "Energy", "Pharma", "Consumer", "Metals", "Telecom", "Autos"]


class Doc(SimpleDocTemplate):
    """Records the physical page on which each Heading1 lands."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.heading_pages = {}

    def afterFlowable(self, flowable):
        if isinstance(flowable, Paragraph) and flowable.style.name == "Heading1":
            self.heading_pages[flowable.getPlainText()] = self.page


def build(filename, story):
    def footer(canvas, doc):
        canvas.setFont("Helvetica", 7)
        canvas.drawString(40, 25, NOTICE)
        canvas.drawRightString(A4[0] - 40, 25, f"Page {doc.page}")

    doc = Doc(str(OUT / filename), pagesize=A4, title=filename)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return doc.heading_pages


def holdings_data():
    rows = []
    for i in range(1, HOLDING_COUNT + 1):
        quantity = 10_000 + (i * 7919) % 90_000
        price = 8 * (50 + (i * 37) % 450)
        rows.append(
            {
                "code": f"KZ{i * 13 + 4000:06d}A{i % 10}",
                "name": f"Meridian Holding {i:03d} Ltd",
                "sector": SECTORS[i % len(SECTORS)],
                "quantity": quantity,
                "value": round(quantity * price / 100_000, 2),  # Rs lakh
            }
        )
    total = round(sum(r["value"] for r in rows), 2)
    net_assets = round(total + OTHER_NET_CURRENT_ASSETS, 2)
    for r in rows:
        r["pct"] = round(r["value"] / net_assets * 100, 2)
    return rows, total, net_assets


def portfolio_table(rows, total, net_assets):
    """Header row on the first page only: repeatRows is deliberately 0."""
    data = [["Code", "Issuer", "Sector", "Quantity", "Market value (Rs lakh)", "% of net assets"]]
    data += [
        [r["code"], r["name"], r["sector"], f"{r['quantity']:,}", f"{r['value']:,.2f}", f"{r['pct']:.2f}"]
        for r in rows
    ]
    data.append(["", "Total equity holdings", "", "", f"{total:,.2f}", f"{total / net_assets * 100:.2f}"])
    style = TableStyle(
        [
            ("GRID", (0, 0), (-1, -1), 0.4, colors.black),
            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ("ALIGN", (3, 0), (-1, -1), "RIGHT"),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ]
    )
    return Table(data, style=style, colWidths=[70, 130, 60, 70, 100, 70], repeatRows=0)


def sector_table(rows, net_assets):
    data = [["Sector", "Holdings", "Market value (Rs lakh)", "% of net assets"]]
    for sector in SECTORS:
        picked = [r for r in rows if r["sector"] == sector]
        value = sum(r["value"] for r in picked)
        data.append([sector, str(len(picked)), f"{value:,.2f}", f"{value / net_assets * 100:.2f}"])
    return table(data, widths=[140, 80, 140, 100])


def report_story(pages):
    rows, total, net_assets = holdings_data()
    sections = [
        "1. Trustees' message",
        "2. Fund performance",
        "3. Fees and expenses",
        "4. Portfolio statement: Kestrel Omni Equity Fund",
        "5. Sector summary",
        "6. Financial statements",
        "7. Notes to the accounts",
        "8. Related party transactions",
        "9. Unclaimed redemptions and distributions",
    ]
    toc = [p(f"{s} {'.' * (70 - len(s))} {pages.get(s, '?')}") for s in sections]
    story = [
        h1("Kestrel Omni Funds: Annual Report 2025-26"),
        p("Kestrel Sample Mutual Fund (fictional). Financial year ended 31 March 2026. Published 15 June "
          "2026. Covers Kestrel Omni Equity Fund, Kestrel Omni Growth Fund and Kestrel Omni Value Fund."),
        h2("Contents"),
        p("Page numbers below are the page numbers printed in each page footer."),
        *toc,
        PageBreak(),
        h1(sections[0]),
        p("The year saw steady inflows. Net assets of Kestrel Omni Equity Fund grew by 14% over the year. "
          "The trustees thank unit holders for their continued trust. Details of fees, performance and the "
          "portfolio follow in the sections listed on the first page."),
        p("The trustees have reviewed the compliance reports of the asset manager for the year and found no "
          "material breach. The report below describes each scheme as at 31 March 2026. Later changes to "
          "scheme terms are published in addenda, which prevail over this report from their effective date."),
        PageBreak(),
        h1(sections[1]),
        p("Compound annual growth rate (CAGR %) to 31 March 2026, Regular plan."),
        table(
            [
                ["Fund", "Period", "Fund return", "Benchmark return"],
                ["Omni Equity", "1 year", "12.1", "11.0"],
                ["Omni Equity", "3 years", "14.6", "13.2"],
                ["Omni Equity", "5 years", "15.9", "14.6"],
                ["Omni Growth", "1 year", "10.4", "10.9"],
                ["Omni Growth", "3 years", "15.2", "13.9"],
                ["Omni Growth", "5 years", "16.8", "14.9"],
                ["Omni Value", "1 year", "9.6", "9.9"],
                ["Omni Value", "3 years", "12.8", "11.9"],
                ["Omni Value", "5 years", "14.2", "13.1"],
            ],
            widths=[120, 90, 100, 120],
        ),
        p("Returns are shown for one, three and five years only."),
        PageBreak(),
        h1(sections[2]),
        p("Terms of each scheme as at 31 March 2026. Total expense ratio (TER) includes GST."),
        table(
            [
                ["Fund", "Regular TER (% p.a.)", "Direct TER (% p.a.)", "Exit load", "Minimum lump sum"],
                ["Omni Equity", "1.75", "0.72", "1.00% within 365 days", "Rs 5,000"],
                ["Omni Growth", "1.81", "0.99", "1.00% within 365 days", "Rs 5,000"],
                ["Omni Value", "1.20", "0.72", "0.75% within 180 days", "Rs 5,000"],
            ],
            widths=[90, 100, 100, 130, 90],
        ),
        PageBreak(),
        h1(sections[3]),
        p("Kestrel Omni Equity Fund, portfolio as at 31 March 2026. Market values in Rs lakh "
          "(1 crore = 100 lakh). The table continues over the following pages."),
        portfolio_table(rows, total, net_assets),
        PageBreak(),
        h1(sections[4]),
        p("Sector weights of Kestrel Omni Equity Fund as at 31 March 2026."),
        sector_table(rows, net_assets),
        PageBreak(),
        h1(sections[5]),
        h2("Statement of net assets: Kestrel Omni Equity Fund (Rs lakh)"),
        table(
            [
                ["Item", "31 March 2026"],
                ["Investments at market value", f"{total:,.2f}"],
                ["Cash and other net current assets", f"{OTHER_NET_CURRENT_ASSETS:,.2f}"],
                ["Net assets", f"{net_assets:,.2f}"],
            ],
            widths=[260, 130],
        ),
        h2("Average net assets during the year, by plan (Rs crore)"),
        table(
            [["Plan", "Average net assets"], ["Regular", "1,400.00"], ["Direct", "800.00"]],
            widths=[260, 130],
        ),
        PageBreak(),
        h1(sections[6]),
        p("Note 1. The fund follows the accounting policies prescribed by the regulator. Note 2. Investments "
          "are valued at closing market prices on the last business day of the year."),
        p("Note 3. Investment management fees are charged within the total expense ratio shown in section 3. "
          "Note 4. Brokerage and transaction costs are borne by the fund."),
        p("Note 5. Contingent liabilities: Nil. Note 6. There were no investments in securities of "
          "associate companies of the sponsor during the year."),
        PageBreak(),
        h1(sections[7]),
        table(
            [
                ["Related party", "Nature of transaction", "Amount (Rs crore)"],
                ["Kestrel Asset Managers", "Investment management fee", "17.40"],
                ["Kestrel Trustee Company", "Trustee fee", "0.12"],
                ["Kestrel Securities", "Brokerage", "0.48"],
            ],
            widths=[160, 170, 110],
        ),
        PageBreak(),
        h1(sections[8]),
        p("As at 31 March 2026, redemption and distribution amounts remaining unclaimed totalled "
          "Rs 3.65 crore across 412 folios of Kestrel Omni Equity Fund. Unit holders can claim them from "
          "the registrar."),
        PageBreak(),
        h1("Disclaimer"),
        p("This is a fictional document created to test software. It describes no real fund. Past "
          "performance is not an indicator of future returns."),
    ]
    return story


def factsheet_page(spec):
    return [
        h1(f"Kestrel {spec['name']} Fund: Factsheet"),
        p("Kestrel Sample Mutual Fund (fictional). Data as of 30 November 2026. Published 5 December 2026."),
        h2("Fund overview"),
        table(
            [
                ["Item", "Detail"],
                ["Fund manager", spec["manager"]],
                ["Benchmark", spec["benchmark"]],
                ["Assets under management (Rs crore)", f"{spec['aum']} (1)"],
                ["Minimum lump sum", spec["lump"]],
                ["Minimum SIP", "Rs 500"],
                ["Exit load", f"{spec['exit']} (2)"],
            ],
            widths=[220, 220],
        ),
        h2("Total expense ratio including GST, as on 30 November 2026 (% p.a.)"),
        table([["Plan", "TER"], ["Regular", spec["regular"]], ["Direct", spec["direct"]]], widths=[220, 120]),
        h2("Risk statistics"),
        table([["Measure", "Value"], *spec["stats"]], widths=[260, 120]),
        h2("Top five holdings (% of net assets)"),
        table(
            [["Holding", "% of net assets"], *spec["top"]],
            widths=[260, 120],
        ),
        h2("Notes"),
        p(f"(1) {spec['note1']}"),
        p(f"(2) {spec['note2']}"),
        p("Figures are as of the data date. Where an addendum issued by the fund house takes effect after the "
          "data date, the addendum prevails."),
    ]


FACTSHEETS = [
    {
        "name": "Omni Equity",
        "manager": "A. Placeholder",
        "benchmark": "Sample 200 Index",
        "aum": "2,418.6",
        "lump": "Rs 10,000",
        "exit": "1.00% if redeemed within 365 days, Nil thereafter",
        "regular": "1.71",
        "direct": "0.69",
        "stats": [["Annualised standard deviation, 3 years (%)", "12.84"], ["Portfolio turnover ratio", "0.46"]],
        "top": [["Orion Bank Ltd", "6.42"], ["Vega Software Ltd", "5.10"], ["Atlas Energy Ltd", "4.37"],
                ["Helio Pharma Ltd", "3.95"], ["Nimbus Telecom Ltd", "3.21"]],
        "note1": "AUM includes Rs 118.6 crore received on 29 November 2026 and pending allotment of units. "
                 "AUM net of this amount is Rs 2,300.0 crore.",
        "note2": "No exit load applies to redemption of up to 12% of units in each financial year.",
    },
    {
        "name": "Omni Growth",
        "manager": "B. Sample",
        "benchmark": "Sample 500 Index",
        "aum": "2,481.6",
        "lump": "Rs 5,000",
        "exit": "1.00% if redeemed within 365 days, Nil thereafter",
        "regular": "1.74",
        "direct": "0.96",
        "stats": [["Annualised standard deviation, 3 years (%)", "12.48"], ["Portfolio turnover ratio", "0.64"]],
        "top": [["Orion Bank Ltd", "6.24"], ["Vega Software Ltd", "5.01"], ["Atlas Energy Ltd", "4.73"],
                ["Helio Pharma Ltd", "3.59"], ["Nimbus Telecom Ltd", "3.12"]],
        "note1": "AUM is as at the close of 30 November 2026 and includes no amounts pending allotment.",
        "note2": "For units bought through a systematic investment plan (SIP), the exit load of 1.00% applies "
                 "only if redeemed within 180 days of each instalment; Nil thereafter.",
    },
    {
        "name": "Omni Value",
        "manager": "C. Dummy",
        "benchmark": "Sample Value 150 Index",
        "aum": "2,148.6",
        "lump": "Rs 5,000",
        "exit": "1.00% if redeemed within 270 days, Nil thereafter",
        "regular": "1.17",
        "direct": "0.69",
        "stats": [["Portfolio turnover ratio", "0.46"]],
        "top": [["Orion Bank Ltd", "4.62"], ["Vega Software Ltd", "4.30"], ["Atlas Energy Ltd", "4.12"],
                ["Helio Pharma Ltd", "3.95"], ["Nimbus Telecom Ltd", "3.90"]],
        "note1": "AUM is as at the close of 30 November 2026 and includes no amounts pending allotment.",
        "note2": "No other exit load exceptions apply to this scheme.",
    },
]


def factsheets():
    story = []
    for index, spec in enumerate(FACTSHEETS):
        if index:
            story.append(PageBreak())
        story += factsheet_page(spec)
    return story


def addendum_1():
    return [
        h1("Addendum No. 1: Kestrel Omni Funds"),
        p("Kestrel Sample Mutual Fund (fictional). Issued 20 September 2026. Effective 1 October 2026."),
        h2("Clause 1. Minimum lump sum, Omni Equity"),
        p("The minimum lump sum investment in Kestrel Omni Equity Fund is revised from Rs 5,000 to "
          "Rs 10,000."),
        h2("Clause 2. Exit load, Omni Value"),
        p("The exit load of Kestrel Omni Value Fund is revised from 0.75% within 180 days to 1.00% within "
          "270 days. The revised load applies to all units redeemed on or after 1 October 2026."),
    ]


def addendum_2():
    return [
        h1("Addendum No. 2: Kestrel Omni Funds"),
        p("Kestrel Sample Mutual Fund (fictional). Issued 25 November 2026. Effective 1 December 2026."),
        h2("Clause 1. Exit load, Omni Value (replaces Addendum No. 1, clause 2)"),
        p("Clause 2 of Addendum No. 1 is withdrawn. With effect from 1 December 2026 the exit load of "
          "Kestrel Omni Value Fund is 0.50% if units are redeemed within 180 days, and Nil thereafter. "
          "This applies to all units redeemed on or after 1 December 2026."),
        h2("Clause 2. Expense ratio, Omni Growth"),
        p("With effect from 1 December 2026 the total expense ratio of the Regular plan of Kestrel Omni "
          "Growth Fund, including GST, is revised from 1.74% to 1.69% p.a."),
        h2("Clause 3. Minimum SIP, all three funds"),
        p("For SIPs registered on or after 1 January 2027, the minimum SIP amount of Kestrel Omni Equity "
          "Fund, Kestrel Omni Growth Fund and Kestrel Omni Value Fund is Rs 250, reduced from Rs 500. SIPs "
          "registered before 1 January 2027 are not affected."),
        h2("Clause 4. Other terms"),
        p("Clause 1 of Addendum No. 1 (minimum lump sum of Omni Equity) remains in force."),
    ]


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    pages = build(REPORT, report_story({}))  # first pass finds the pages; second prints them in the contents
    build(REPORT, report_story(pages))
    build("kestrel-omni-factsheets-nov2026.pdf", factsheets())
    build("kestrel-omni-addendum-1.pdf", addendum_1())
    build("kestrel-omni-addendum-2.pdf", addendum_2())
    for path in sorted(OUT.glob("*.pdf")):
        print(path.name, path.stat().st_size)
    print(pages)
