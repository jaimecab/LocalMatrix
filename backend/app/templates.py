"""Built-in column templates & deterministic validation rules."""

from __future__ import annotations

TEMPLATES: dict[str, dict] = {
    "contracts": {
        "id": "contracts",
        "name": "Contract & Lease Review",
        "description": "Audit NDAs, MSAs, SaaS subscriptions, and office leases for renewal traps, liability caps, and governing law.",
        "columns": [
            {
                "name": "Counterparty",
                "data_type": "text",
                "prompt": "Identify the external vendor, landlord, or counterparty company/entity named in the agreement (not the reviewing buyer/tenant if two parties are listed).",
            },
            {
                "name": "Annual Value",
                "data_type": "currency",
                "prompt": "Extract the annual contract value or total fixed fee (include currency code EUR/USD).",
            },
            {
                "name": "Expiration Date",
                "data_type": "date",
                "prompt": "Extract the expiration or end date of the initial agreement term in YYYY-MM-DD format.",
            },
            {
                "name": "Auto-Renewal",
                "data_type": "text",
                "prompt": "Does the contract automatically renew? Answer Yes or No and state any notice period mentioned.",
            },
            {
                "name": "Termination Penalty",
                "data_type": "text",
                "prompt": "Summarize any early termination penalty, break fee, or late cancellation penalty. State 'None' if explicitly zero penalty.",
            },
            {
                "name": "Liability Cap",
                "data_type": "text",
                "prompt": "Extract the maximum aggregate liability cap stated in the Limitation of Liability clause.",
            },
            {
                "name": "Governing Law",
                "data_type": "text",
                "prompt": "Extract the governing law jurisdiction (country, state, or legal system).",
            },
        ],
        "validation_rules": [],
    },
    "invoices": {
        "id": "invoices",
        "name": "Invoice & Expense Audit",
        "description": "Extract supplier tax IDs, dates, base subtotal, VAT/IVA, IRPF withholding, and Total with automatic arithmetic mismatch detection.",
        "columns": [
            {
                "name": "Vendor",
                "data_type": "text",
                "prompt": "Extract the issuing vendor/supplier name (the seller, not the billed recipient).",
            },
            {
                "name": "Tax ID / NIF",
                "data_type": "text",
                "prompt": "Extract the supplier tax identification number (VAT ID, EIN, NIF, or Tax ID).",
            },
            {
                "name": "Invoice #",
                "data_type": "text",
                "prompt": "Extract the invoice reference or number.",
            },
            {
                "name": "Issue Date",
                "data_type": "date",
                "prompt": "Extract the invoice issue date in YYYY-MM-DD format.",
            },
            {
                "name": "Subtotal",
                "data_type": "currency",
                "prompt": "Extract the pre-tax taxable amount (Subtotal / Base Imponible / Base neta) BEFORE tax or VAT is added. Do NOT extract the grand total (Total factura / Total a pagar / Importe final), an earlier unapplied quote, or a prior paid balance. Preserve negative signs or parentheses on credit notes.",
            },
            {
                "name": "VAT",
                "data_type": "currency",
                "prompt": "Extract the VAT / IVA tax monetary amount (NOT the percentage rate like 21%). Preserve negative signs or parentheses on credit notes.",
            },
            {
                "name": "Withholding",
                "data_type": "currency",
                "prompt": "Extract any tax withholding/retention/IRPF monetary amount in the final summary if listed, or 0.00 if zero or omitted.",
            },
            {
                "name": "Total",
                "data_type": "currency",
                "prompt": "Extract ONLY the printed final grand total / amount payable / importe final. NEVER compute or invent a total from subtotal + tax. If pending, undetermined, or absent, return 'Not found'. Preserve negative signs or parentheses on credit notes.",
            },
        ],
        "validation_rules": [
            {
                "name": "Invoice Math Audit",
                "formula_expr": "subtotal + vat - withholding == total",
            }
        ],
    },
    "quotes": {
        "id": "quotes",
        "name": "Vendor Quote Comparison",
        "description": "Compare competing RFPs, supplier quotes, and renovation proposals side-by-side.",
        "columns": [
            {"name": "Supplier", "data_type": "text", "prompt": "Extract the company submitting the quote."},
            {"name": "Total Price", "data_type": "currency", "prompt": "Extract the final total quoted price including currency."},
            {"name": "Delivery Timeline", "data_type": "text", "prompt": "Extract the promised delivery or completion timeframe."},
            {"name": "Warranty", "data_type": "text", "prompt": "Extract warranty duration and coverage terms."},
            {"name": "Exclusions", "data_type": "text", "prompt": "List any items explicitly excluded from the quote."},
        ],
        "validation_rules": [],
    },
    "resumes": {
        "id": "resumes",
        "name": "Candidate Screening",
        "description": "Structure dozens of resumes into a comparable hiring matrix with verifiable quotes.",
        "columns": [
            {"name": "Candidate Name", "data_type": "text", "prompt": "Extract the candidate's full name."},
            {"name": "Years Experience", "data_type": "number", "prompt": "Extract total years of relevant professional experience."},
            {"name": "Core Skills", "data_type": "text", "prompt": "List top 5 technical or domain skills mentioned."},
            {"name": "Languages", "data_type": "text", "prompt": "List spoken languages and proficiency levels."},
            {"name": "Location", "data_type": "text", "prompt": "Extract city/country or remote status."},
        ],
        "validation_rules": [],
    },
    "real_estate": {
        "id": "real_estate",
        "name": "Real Estate Lease & Mortgage Audit",
        "description": "Compare residential or commercial leases and mortgage offers side-by-side with exact clause citations.",
        "columns": [
            {
                "name": "Property / Address",
                "data_type": "text",
                "prompt": "Extract the full property address, suite/unit number, or area.",
            },
            {
                "name": "Landlord / Lender",
                "data_type": "text",
                "prompt": "Extract the landlord, property owner, or mortgage lender name.",
            },
            {
                "name": "Monthly Payment",
                "data_type": "currency",
                "prompt": "Extract the monthly base rent or monthly mortgage installment amount (include currency).",
            },
            {
                "name": "Security Deposit",
                "data_type": "currency",
                "prompt": "Extract the mandatory security deposit, guarantee, or down payment amount.",
            },
            {
                "name": "Lease / Loan Term",
                "data_type": "text",
                "prompt": "Extract the total duration, start date, and expiration/maturity date.",
            },
            {
                "name": "Indexation / IPC",
                "data_type": "text",
                "prompt": "Extract any annual rent adjustment, CPI/IPC indexation, or interest rate reset clause.",
            },
            {
                "name": "Break Fee & Notice",
                "data_type": "text",
                "prompt": "Extract the early termination penalty, break fee, and required written notice period.",
            },
        ],
        "validation_rules": [],
    },
    "papers": {
        "id": "papers",
        "name": "Scientific Paper / Literature Review",
        "description": "Run air-gapped systematic reviews across research PDFs with verbatim result and limitation citations.",
        "columns": [
            {
                "name": "Paper Title",
                "data_type": "text",
                "prompt": "Extract the full title of the research paper.",
            },
            {
                "name": "Authors & Year",
                "data_type": "text",
                "prompt": "Extract the lead authors (or first author et al.) and publication year.",
            },
            {
                "name": "Methodology",
                "data_type": "text",
                "prompt": "Summarize the core method, model architecture, or experimental design in 1 short sentence.",
            },
            {
                "name": "Dataset / Sample Size",
                "data_type": "text",
                "prompt": "Extract the benchmark dataset(s), cohort, or sample size evaluated.",
            },
            {
                "name": "Key Quantitative Result",
                "data_type": "text",
                "prompt": "Extract the headline quantitative metric or finding (e.g., accuracy, F1, speedup, p-value).",
            },
            {
                "name": "Limitations",
                "data_type": "text",
                "prompt": "Extract the main limitation, caveat, or failure mode acknowledged by the authors.",
            },
            {
                "name": "Code / Data Availability",
                "data_type": "text",
                "prompt": "Extract any GitHub repo, dataset link, or open-source license availability statement.",
            },
        ],
        "validation_rules": [],
    },
}


def list_templates() -> list[dict]:
    return list(TEMPLATES.values())


def get_template(template_id: str) -> dict | None:
    return TEMPLATES.get(template_id)
