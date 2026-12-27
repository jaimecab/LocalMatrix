"""Deterministic generator for LocalMatrix demo PDF packs.

Creates:
- demo_docs/contracts/: 5 realistic multi-page commercial contracts/leases.
- demo_docs/invoices/: 5 realistic vendor invoices (1 intentional math mismatch).
"""

from __future__ import annotations

from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT_DIR = Path(__file__).resolve().parents[2]
CONTRACTS_DIR = ROOT_DIR / "demo_docs" / "contracts"
INVOICES_DIR = ROOT_DIR / "demo_docs" / "invoices"


def _styles():
    base = getSampleStyleSheet()
    title = ParagraphStyle(
        "DocTitle",
        parent=base["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=16,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=6,
    )
    subtitle = ParagraphStyle(
        "DocSubtitle",
        parent=base["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        textColor=colors.HexColor("#475569"),
        spaceAfter=14,
    )
    heading = ParagraphStyle(
        "ClauseHeading",
        parent=base["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        textColor=colors.HexColor("#1E293B"),
        spaceBefore=12,
        spaceAfter=4,
    )
    body = ParagraphStyle(
        "ClauseBody",
        parent=base["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=14,
        textColor=colors.HexColor("#1E293B"),
        spaceAfter=6,
    )
    meta = ParagraphStyle(
        "Meta",
        parent=base["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#334155"),
    )
    return title, subtitle, heading, body, meta


def _build_contract_pdf(spec: dict) -> Path:
    CONTRACTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = CONTRACTS_DIR / spec["filename"]
    title_st, sub_st, h_st, body_st, meta_st = _styles()

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=spec["title"],
    )

    story = [
        Paragraph(spec["title"], title_st),
        Paragraph(spec["subtitle"], sub_st),
    ]

    summary_rows = [
        ["Effective Date", spec["effective_date"]],
        ["Expiration Date", spec["expiration_date"]],
        ["Parties", f"{spec['party_a']} & {spec['party_b']}"],
        ["Reference ID", spec["ref_id"]],
    ]
    tbl = Table(summary_rows, colWidths=[45 * mm, 125 * mm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#0F172A")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(tbl)
    story.append(Spacer(1, 10))

    for idx, (heading, text) in enumerate(spec["clauses"]):
        if idx == 4:
            story.append(PageBreak())
            story.append(Paragraph(f"{spec['title']} (Continued)", sub_st))
        story.append(Paragraph(heading, h_st))
        story.append(Paragraph(text, body_st))

    story.append(Spacer(1, 18))
    sig_table = Table(
        [
            [
                Paragraph(f"<b>For {spec['party_a']}</b><br/><br/>__________________________<br/>Authorized Signatory", meta_st),
                Paragraph(f"<b>For {spec['party_b']}</b><br/><br/>__________________________<br/>Authorized Signatory", meta_st),
            ]
        ],
        colWidths=[85 * mm, 85 * mm],
    )
    sig_table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(sig_table)

    doc.build(story)
    return out_path


def _build_invoice_pdf(spec: dict) -> Path:
    INVOICES_DIR.mkdir(parents=True, exist_ok=True)
    out_path = INVOICES_DIR / spec["filename"]
    title_st, sub_st, h_st, body_st, meta_st = _styles()

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=f"Invoice {spec['invoice_number']}",
    )

    header_tbl = Table(
        [
            [
                Paragraph(f"<b>{spec['vendor']}</b><br/>Tax ID / NIF: {spec['tax_id']}<br/>{spec['vendor_address']}", meta_st),
                Paragraph(f"<b>INVOICE</b><br/>Invoice #: {spec['invoice_number']}<br/>Issue Date: {spec['issue_date']}<br/>Due Date: {spec['due_date']}", meta_st),
            ]
        ],
        colWidths=[95 * mm, 75 * mm],
    )
    header_tbl.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#F8FAFC")),
                ("BOX", (1, 0), (1, 0), 0.7, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )

    story = [
        Paragraph("COMMERCIAL INVOICE", title_st),
        Paragraph("Bill To: Acme Digital Operations S.L. (Tax ID: B87654321) - Paseo de la Castellana 120, Madrid", sub_st),
        header_tbl,
        Spacer(1, 16),
        Paragraph("Line Items", h_st),
    ]

    item_rows = [["Description", "Qty", "Unit Price (EUR)", "Amount (EUR)"]]
    for desc, qty, unit_price, amount in spec["items"]:
        item_rows.append([desc, str(qty), f"{unit_price:,.2f}", f"{amount:,.2f}"])

    items_tbl = Table(item_rows, colWidths=[88 * mm, 18 * mm, 32 * mm, 32 * mm])
    items_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(items_tbl)
    story.append(Spacer(1, 14))

    totals_rows = [
        ["Subtotal (Base Imponible)", f"EUR {spec['subtotal']:,.2f}"],
        [f"VAT / IVA ({spec['vat_rate']}%)", f"EUR {spec['vat_amount']:,.2f}"],
        [f"IRPF Withholding ({spec['irpf_rate']}%)", f"EUR {spec['irpf_amount']:,.2f}"],
        ["TOTAL DUE", f"EUR {spec['total']:,.2f}"],
    ]
    totals_tbl = Table(totals_rows, colWidths=[115 * mm, 55 * mm])
    totals_tbl.setStyle(
        TableStyle(
            [
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("FONTNAME", (0, 0), (-1, -2), "Helvetica"),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E2E8F0")),
                ("LINEABOVE", (0, -1), (-1, -1), 1.0, colors.HexColor("#0F172A")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(totals_tbl)
    story.append(Spacer(1, 18))
    story.append(Paragraph(f"Payment Method: Bank Transfer to {spec['iban']}. Reference: {spec['invoice_number']}.", body_st))
    if spec.get("note"):
        story.append(Paragraph(f"Notes: {spec['note']}", body_st))

    doc.build(story)
    return out_path


CONTRACTS = [
    {
        "filename": "MSA_ApexCloud_2026.pdf",
        "title": "Master Services Agreement - ApexCloud Infrastructure",
        "subtitle": "Enterprise cloud hosting, disaster recovery, and managed database services.",
        "ref_id": "MSA-APEX-2026-01",
        "effective_date": "2026-01-15",
        "expiration_date": "2027-01-14",
        "party_a": "ApexCloud Systems GmbH",
        "party_b": "Acme Digital Operations S.L.",
        "clauses": [
            ("1. Scope of Services", "ApexCloud Systems GmbH shall provide dedicated EU cloud compute clusters, automated encrypted backups, and 24/7 incident response for Acme Digital Operations S.L. with a monthly uptime SLA of 99.95%."),
            ("2. Fees and Payment Terms", "The total annual contract value is EUR 48,000.00, payable quarterly in advance (EUR 12,000.00 per quarter). Undisputed invoices are due within 30 days of receipt (Net 30)."),
            ("3. Confidentiality & Data Protection", "Each party shall hold all Confidential Information in strict confidence for 5 years following termination. Personal data shall be processed exclusively in EU regions in full compliance with GDPR."),
            ("4. Intellectual Property", "Customer retains sole ownership of all Customer Data, configurations, and outputs generated through the Platform. Provider retains ownership of underlying infrastructure software."),
            ("5. Term and Auto-Renewal", "This Agreement remains effective for 12 months. It automatically renews for successive 12-month periods unless either party provides written notice of non-renewal at least 60 days prior to expiration."),
            ("6. Early Termination Penalty", "Termination for convenience prior to expiration requires payment of 50% of the remaining unpaid quarterly fees as liquidated damages."),
            ("7. Limitation of Liability", "Except for willful misconduct or data protection breaches, each party's aggregate liability shall not exceed the total fees paid under this Agreement in the preceding 12 months (capped at EUR 48,000.00)."),
            ("8. Governing Law and Jurisdiction", "This Agreement shall be governed by and construed in accordance with the laws of Germany. Any disputes shall be subject to the exclusive jurisdiction of the courts of Munich."),
        ],
    },
    {
        "filename": "OfficeLease_MadridCentro_2026.pdf",
        "title": "Commercial Office Lease Agreement - Paseo de Recoletos",
        "subtitle": "Furnished Grade-A office suite lease (4th Floor, Suite 4B, 210 sqm).",
        "ref_id": "LEASE-MAD-2026-04B",
        "effective_date": "2026-03-01",
        "expiration_date": "2029-02-28",
        "party_a": "Inmobiliaria Recoletos S.A.",
        "party_b": "Acme Digital Operations S.L.",
        "clauses": [
            ("1. Leased Premises", "Landlord leases Suite 4B located at Paseo de Recoletos 32, Madrid, Spain (210 square meters) including access to shared conference rooms and two underground parking bays."),
            ("2. Rent and Deposit", "Base monthly rent is EUR 5,400.00 plus applicable VAT, totaling EUR 64,800.00 per year. Tenant shall provide a mandatory security deposit equivalent to two months of base rent (EUR 10,800.00)."),
            ("3. Annual CPI Adjustment", "Rent shall adjust annually on each anniversary date strictly in line with the official Spanish Consumer Price Index (IPC) published by INE."),
            ("4. Maintenance and Utilities", "Landlord maintains structural elements, HVAC plant, and elevators. Tenant pays directly for metered electricity, fiber internet, and interior office cleaning."),
            ("5. Auto-Renewal and Break Clause", "At the end of the 3-year term, this Lease automatically renews for one additional year unless written notice is delivered at least 90 days before expiration. Early termination before month 18 triggers a termination penalty equal to 3 months of base rent (EUR 16,200.00)."),
            ("6. Permitted Use", "The premises may be used solely for software engineering, general corporate offices, and client meetings. Subleasing requires prior written approval from Landlord."),
            ("7. Limitation of Liability", "Landlord liability for business interruption or indirect losses is excluded, and direct property liability is capped at EUR 100,000.00 per calendar year."),
            ("8. Governing Law", "This Lease is governed by Spanish law (Ley de Arrendamientos Urbanos). Exclusive jurisdiction rests with the civil courts of Madrid."),
        ],
    },
    {
        "filename": "VendorAgreement_NordicLogistics.pdf",
        "title": "Freight & Fulfillment Vendor Agreement - NordicLogistics",
        "subtitle": "Regional warehousing, cold-chain transit, and last-mile parcel fulfillment.",
        "ref_id": "VND-NORD-2026-88",
        "effective_date": "2026-02-01",
        "expiration_date": "2027-01-31",
        "party_a": "NordicLogistics AB",
        "party_b": "Acme Digital Operations S.L.",
        "clauses": [
            ("1. Fulfillment Services", "NordicLogistics AB will receive, store, pick, pack, and dispatch Client hardware kits from its Gothenburg distribution hub to destinations across the European Union."),
            ("2. Pricing and Contract Value", "Minimum annual volume commitment is EUR 36,000.00. Standard parcel dispatch is billed monthly based on weight tiers with payment terms of Net 45 days."),
            ("3. Service Levels", "Orders received before 14:00 CET shall ship the same business day. Target on-time delivery rate is 98.5% measured quarterly."),
            ("4. Insurance and Risk of Loss", "Risk of loss passes to NordicLogistics upon signed dock receipt and remains insured up to EUR 25,000.00 per shipment."),
            ("5. Renewal and Notice", "This Agreement does NOT automatically renew. Any extension must be executed in writing by both parties at least 30 days prior to the Expiration Date."),
            ("6. Termination for Cause", "Either party may terminate immediately for material breach uncured within 20 business days of written notice. No convenience termination penalty applies after month 6."),
            ("7. Liability Cap", "Total cumulative liability of NordicLogistics AB for all claims arising in any contract year shall not exceed EUR 75,000.00."),
            ("8. Governing Law", "This Agreement is governed by the laws of Sweden. Any dispute shall be finally settled by arbitration in Stockholm."),
        ],
    },
    {
        "filename": "SaaS_Enterprise_DataPulse.pdf",
        "title": "Enterprise SaaS Subscription Agreement - DataPulse Analytics",
        "subtitle": "Annual seat license for business intelligence and automated pipeline monitoring.",
        "ref_id": "SAAS-DP-2026-309",
        "effective_date": "2026-04-01",
        "expiration_date": "2027-03-31",
        "party_a": "DataPulse Inc.",
        "party_b": "Acme Digital Operations S.L.",
        "clauses": [
            ("1. Subscription Grant", "DataPulse Inc. grants Customer a non-exclusive, worldwide right for up to 35 named users to access the DataPulse Enterprise Cloud Platform during the Subscription Term."),
            ("2. Annual Subscription Fee", "Total annual fee is USD 29,400.00 (USD 70 per seat per month), invoiced annually in advance and payable Net 15 days."),
            ("3. Security & SOC 2 Compliance", "Provider maintains SOC 2 Type II certification, AES-256 encryption at rest, TLS 1.3 in transit, and notifies Customer of any confirmed security incident within 48 hours."),
            ("4. Support SLA", "Enterprise support includes a 2-hour response target for Severity 1 outages and a dedicated customer success engineer."),
            ("5. Auto-Renewal Trap Notice", "Subscription automatically renews for a subsequent 12-month term at a 7% annual uplift unless Customer provides written cancellation notice at least 90 days before expiration. Late cancellation incurs a full-year renewal commitment penalty (USD 31,458.00)."),
            ("6. Data Portability", "Upon termination, Customer has 30 days to export all historical dashboards and event tables in JSON and Parquet formats at no extra fee."),
            ("7. Limitation of Liability", "Each party's maximum aggregate liability is strictly limited to 12 months of subscription fees paid (USD 29,400.00)."),
            ("8. Governing Law", "This Agreement is governed by the laws of the State of Delaware, United States, without regard to conflict-of-law principles."),
        ],
    },
    {
        "filename": "Consultancy_IberiaTech_2026.pdf",
        "title": "Independent Consultancy Services Agreement - IberiaTech Advisors",
        "subtitle": "Technical architecture review, ISO 27001 readiness, and security advisory.",
        "ref_id": "CNS-IBT-2026-12",
        "effective_date": "2026-05-01",
        "expiration_date": "2026-10-31",
        "party_a": "IberiaTech Advisors S.L.",
        "party_b": "Acme Digital Operations S.L.",
        "clauses": [
            ("1. Advisory Deliverables", "Consultant will deliver an ISO 27001 gap assessment report, cloud network hardening blueprint, and executive remediation workshops over a 6-month engagement."),
            ("2. Total Fixed Fee", "The total fixed fee for the 6-month engagement is EUR 24,000.00 plus applicable VAT, billed in three equal milestones of EUR 8,000.00. Payment terms are Net 30 days."),
            ("3. Work Product Ownership", "All custom reports, diagrams, and policies prepared specifically for Client become the sole intellectual property of Acme Digital Operations S.L. upon full payment."),
            ("4. Independent Contractor Status", "Consultant acts exclusively as an independent contractor and retains full responsibility for taxes, social security contributions, and equipment."),
            ("5. Non-Renewal & Termination", "This Agreement expires automatically on 2026-10-31 with NO automatic renewal. Client may terminate for convenience with 15 days written notice and zero termination penalty, paying only for completed milestones."),
            ("6. Confidentiality", "Consultant shall protect all technical schematics, penetration-test findings, and customer records for 3 years post-engagement."),
            ("7. Limitation of Liability", "Consultant's maximum aggregate liability under this Agreement is capped at two times the total fees paid (EUR 48,000.00)."),
            ("8. Governing Law", "This Agreement shall be governed by Spanish law. Both parties submit to the courts of Barcelona."),
        ],
    },
]

INVOICES = [
    {
        "filename": "INV-2026-001_CloudVortex.pdf",
        "vendor": "CloudVortex Hosting S.L.",
        "tax_id": "B91234567",
        "vendor_address": "Av. Diagonal 405, 08008 Barcelona, Spain",
        "invoice_number": "INV-2026-001",
        "issue_date": "2026-01-31",
        "due_date": "2026-03-02",
        "items": [
            ("Dedicated GPU Node (EU-West, Monthly)", 1, 850.00, 850.00),
            ("Encrypted Object Storage (4 TB)", 1, 150.00, 150.00),
        ],
        "subtotal": 1000.00,
        "vat_rate": 21,
        "vat_amount": 210.00,
        "irpf_rate": 0,
        "irpf_amount": 0.00,
        "total": 1210.00,
        "iban": "ES12 2100 0418 4002 0012 3456",
        "note": "Monthly infrastructure services for January 2026.",
    },
    {
        "filename": "INV-2026-002_ElenaMorales.pdf",
        "vendor": "Elena Morales Legal Advisory",
        "tax_id": "44219876K",
        "vendor_address": "C/ Velazquez 54, 28001 Madrid, Spain",
        "invoice_number": "INV-2026-002",
        "issue_date": "2026-02-14",
        "due_date": "2026-03-16",
        "items": [
            ("GDPR Contract Review (5 Vendor Agreements)", 1, 1200.00, 1200.00),
            ("Data Processing Addendum Drafting", 1, 400.00, 400.00),
        ],
        "subtotal": 1600.00,
        "vat_rate": 21,
        "vat_amount": 336.00,
        "irpf_rate": 15,
        "irpf_amount": 240.00,
        "total": 1696.00,
        "iban": "ES91 0049 1500 0512 3456 7890",
        "note": "Professional freelance legal invoice subject to 15% IRPF withholding.",
    },
    {
        "filename": "INV-2026-003_SolisPrint.pdf",
        "vendor": "Solis Print & Packaging S.A.",
        "tax_id": "A28456789",
        "vendor_address": "Pol. Ind. Alcobendas Nave 12, Madrid",
        "invoice_number": "INV-2026-003",
        "issue_date": "2026-02-22",
        "due_date": "2026-03-24",
        "items": [
            ("Trade Show Booth Banners (Roll-up 200x85cm)", 4, 125.00, 500.00),
            ("Printed Product Catalogs (500 copies)", 1, 350.00, 350.00),
        ],
        "subtotal": 850.00,
        "vat_rate": 21,
        "vat_amount": 178.50,
        "irpf_rate": 0,
        "irpf_amount": 0.00,
        "total": 1028.50,
        "iban": "ES66 0182 2370 4202 0199 8877",
        "note": "Delivery confirmed on 2026-02-20.",
    },
    {
        "filename": "INV-2026-004_MeridianDesign.pdf",
        "vendor": "Meridian Design Studio",
        "tax_id": "51990823P",
        "vendor_address": "C/ Colon 19, 46004 Valencia, Spain",
        "invoice_number": "INV-2026-004",
        "issue_date": "2026-03-05",
        "due_date": "2026-04-04",
        "items": [
            ("UI Design System Sprint (Landing + Docs)", 1, 1800.00, 1800.00),
            ("Vector Icon Pack & Brand Kit", 1, 200.00, 200.00),
        ],
        "subtotal": 2000.00,
        "vat_rate": 21,
        "vat_amount": 420.00,
        "irpf_rate": 15,
        "irpf_amount": 300.00,
        # Intentional math discrepancy: correct total is 2120.00, billed 2165.00 (+45.00 EUR overcharge!)
        "total": 2165.00,
        "iban": "ES45 2085 8012 3403 0045 6789",
        "note": "Sprint deliverables approved via email. (Contains deliberate EUR 45.00 total discrepancy for audit testing.)",
    },
    {
        "filename": "INV-2026-005_EuroTrain.pdf",
        "vendor": "EuroTrain Corporate Travel S.L.",
        "tax_id": "B66321987",
        "vendor_address": "C/ Tarragona 141, 08014 Barcelona, Spain",
        "invoice_number": "INV-2026-005",
        "issue_date": "2026-03-18",
        "due_date": "2026-04-17",
        "items": [
            ("High-Speed Rail Madrid - Barcelona (Round Trip)", 3, 140.00, 420.00),
            ("Corporate Booking Fee", 1, 30.00, 30.00),
        ],
        "subtotal": 450.00,
        "vat_rate": 10,
        "vat_amount": 45.00,
        "irpf_rate": 0,
        "irpf_amount": 0.00,
        "total": 495.00,
        "iban": "ES77 0081 0234 5600 0123 4567",
        "note": "Reduced 10% passenger transport VAT rate applied.",
    },
]


def generate_all() -> tuple[list[Path], list[Path]]:
    contracts = [_build_contract_pdf(spec) for spec in CONTRACTS]
    invoices = [_build_invoice_pdf(spec) for spec in INVOICES]
    return contracts, invoices


if __name__ == "__main__":
    c_paths, i_paths = generate_all()
    print(f"Generated {len(c_paths)} contract PDFs in {CONTRACTS_DIR}")
    for p in c_paths:
        print(f"  - {p.name} ({p.stat().st_size} bytes)")
    print(f"Generated {len(i_paths)} invoice PDFs in {INVOICES_DIR}")
    for p in i_paths:
        print(f"  - {p.name} ({p.stat().st_size} bytes)")
