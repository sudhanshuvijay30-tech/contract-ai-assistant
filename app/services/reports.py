from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.schemas.contracts import (
    ContractRecord,
    DueDiligenceFinding,
    Obligation,
    RiskAnalysisResponse,
)


def build_contract_report(
    contract: ContractRecord,
    findings: list[DueDiligenceFinding],
    obligations: list[Obligation],
    risks: RiskAnalysisResponse,
) -> bytes:
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.65 * inch,
        title=f"Contract review - {contract.filename}",
        author="Contract AI Assistant",
    )
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="ReportTitle",
            parent=styles["Title"],
            fontName="Helvetica-Bold",
            fontSize=19,
            leading=23,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#17324d"),
            spaceAfter=8,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SectionHeading",
            parent=styles["Heading2"],
            textColor=colors.HexColor("#17324d"),
            spaceBefore=15,
            spaceAfter=7,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SmallBody",
            parent=styles["BodyText"],
            fontSize=8.5,
            leading=11,
            wordWrap="CJK",
            spaceAfter=3,
        )
    )
    styles.add(
        ParagraphStyle(
            name="Muted",
            parent=styles["BodyText"],
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#586574"),
        )
    )

    story = [
        Paragraph("Contract Review Report", styles["ReportTitle"]),
        Paragraph(_safe(contract.filename), styles["Heading2"]),
        Paragraph(
            f"Generated from saved review records on {contract.created_at.date().isoformat()} "
            f"| {contract.page_count} page(s) | Contract ID: {_safe(contract.id)}",
            styles["Muted"],
        ),
        Spacer(1, 10),
        Paragraph(
            "Decision-support output only. This report is not legal advice and does not replace "
            "review by qualified counsel. Confirm every finding against the executed contract.",
            styles["SmallBody"],
        ),
        HRFlowable(width="100%", color=colors.HexColor("#d7dee5"), spaceBefore=5, spaceAfter=5),
    ]

    metadata = [
        [
            "Contract type",
            contract.metadata.contract_type or "Not recorded",
            "Jurisdiction",
            contract.metadata.jurisdiction or "Not recorded",
        ],
        [
            "Governing law",
            contract.metadata.governing_law or "Not recorded",
            "Effective date",
            contract.metadata.effective_date or "Not recorded",
        ],
        [
            "Customer",
            contract.metadata.customer or "Not recorded",
            "Supplier",
            contract.metadata.supplier or "Not recorded",
        ],
        [
            "Renewal term",
            contract.metadata.renewal_term or "Not recorded",
            "Overall rule-based risk",
            risks.overall_risk_level.value.upper(),
        ],
    ]
    story.extend(
        [
            Paragraph("Contract profile", styles["SectionHeading"]),
            _table(metadata, [1.1 * inch, 2.25 * inch, 1.1 * inch, 2.25 * inch]),
            Paragraph("Executive summary", styles["SectionHeading"]),
            Paragraph(_safe(risks.executive_summary), styles["SmallBody"]),
            Paragraph("Legal due diligence", styles["SectionHeading"]),
        ]
    )

    if findings:
        for finding in findings:
            story.append(
                KeepTogether(
                    [
                        Paragraph(
                            f"<b>{_safe(finding.checklist_item)}</b> - "
                            f"{_safe(finding.status.value)} / {_safe(finding.severity.value)}",
                            styles["SmallBody"],
                        ),
                        Paragraph(_safe(finding.explanation), styles["SmallBody"]),
                        Paragraph(
                            f"<b>Recommended action:</b> {_safe(finding.recommendation)}",
                            styles["SmallBody"],
                        ),
                        Paragraph(
                            f"<b>Reviewer:</b> {_safe(finding.reviewer_status)}"
                            + (
                                f" | <b>Page:</b> {finding.source_page}"
                                if finding.source_page
                                else ""
                            ),
                            styles["Muted"],
                        ),
                        Paragraph(
                            f"<b>Evidence:</b> {_safe(finding.evidence)}", styles["SmallBody"]
                        )
                        if finding.evidence
                        else Spacer(1, 2),
                        Spacer(1, 7),
                    ]
                )
            )
    else:
        story.append(Paragraph("No saved due-diligence findings.", styles["SmallBody"]))

    story.append(Paragraph("Obligation register", styles["SectionHeading"]))
    if obligations:
        rows = [["Obligation", "Category / party", "Due / recurrence", "Status / owner"]]
        for item in obligations:
            due = item.due_date.date().isoformat() if item.due_date else "Not specified"
            if item.recurrence:
                due += f"; {item.recurrence}"
            rows.append(
                [
                    _cell(f"{item.title}\n{item.description[:240]}"),
                    _cell(f"{item.category.value}\n{item.responsible_party or 'Unspecified'}"),
                    _cell(due),
                    _cell(f"{item.status.value}\n{item.owner or 'Unassigned'}"),
                ]
            )
        story.append(
            _table(rows, [2.55 * inch, 1.35 * inch, 1.25 * inch, 1.55 * inch], repeatRows=1)
        )
    else:
        story.append(Paragraph("No obligations were extracted.", styles["SmallBody"]))

    story.append(Paragraph("Rule-based risk findings", styles["SectionHeading"]))
    if risks.risks:
        for risk in risks.risks:
            story.append(
                KeepTogether(
                    [
                        Paragraph(
                            f"<b>{_safe(risk.title)}</b> - {_safe(risk.level.value.upper())}",
                            styles["SmallBody"],
                        ),
                        Paragraph(_safe(risk.summary), styles["SmallBody"]),
                        Paragraph(
                            f"<b>Recommendation:</b> {_safe(risk.recommendation)}",
                            styles["SmallBody"],
                        ),
                        Paragraph(
                            f"<b>Evidence:</b> {_safe('; '.join(risk.evidence))}", styles["Muted"]
                        ),
                        Spacer(1, 6),
                    ]
                )
            )
    else:
        story.append(Paragraph("No material rule-based risks were detected.", styles["SmallBody"]))

    if risks.compliance_findings:
        story.append(Paragraph("Compliance checks", styles["SectionHeading"]))
        story.extend(
            Paragraph(f"- {_safe(item)}", styles["SmallBody"]) for item in risks.compliance_findings
        )

    document.build(story)
    return buffer.getvalue()


def _table(rows: list[list[str]], widths: list[float], repeatRows: int = 0) -> Table:
    table = Table(rows, colWidths=widths, repeatRows=repeatRows, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaf0f4")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#17324d")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("LEADING", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d7dee5")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return table


def _safe(value: str) -> str:
    normalized = value.encode("latin-1", "replace").decode("latin-1")
    return escape(normalized).replace("\n", "<br/>")


def _cell(value: str) -> Paragraph:
    return Paragraph(_safe(value), getSampleStyleSheet()["BodyText"])
