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
                "prompt": "Identify the vendor, landlord, or counterparty contracting with Acme Digital Operations S.L.",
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
                "prompt": "Does the contract automatically renew? Answer Yes/No and specify the required notice period (e.g., 'Yes (90 days notice)').",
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
                "prompt": "Extract the governing law country or state (e.g., Spain, Germany, Sweden, Delaware US).",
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
                "prompt": "Extract the ISSUING supplier/seller company name (the sender billing us). NEVER return the 'Bill To' customer name.",
            },
            {
                "name": "Tax ID / NIF",
                "data_type": "text",
                "prompt": "Extract the supplier/seller Tax ID / NIF listed right under the vendor name (NOT the 'Bill To' customer Tax ID).",
            },
            {
                "name": "Invoice #",
                "data_type": "text",
                "prompt": "Extract the invoice number (e.g., INV-2026-001).",
            },
            {
                "name": "Issue Date",
                "data_type": "date",
                "prompt": "Extract the invoice issue date in YYYY-MM-DD format.",
            },
            {
                "name": "Subtotal",
                "data_type": "currency",
                "prompt": "Extract the pre-tax Subtotal / Base Imponible numeric amount (exclude VAT/IVA).",
            },
            {
                "name": "VAT",
                "data_type": "currency",
                "prompt": "Extract the VAT / IVA tax monetary amount (NOT the percentage rate).",
            },
            {
                "name": "Withholding",
                "data_type": "currency",
                "prompt": "Extract the IRPF withholding monetary amount. Return 0.00 if zero or not applied.",
            },
            {
                "name": "Total",
                "data_type": "currency",
                "prompt": "Find the line labeled 'TOTAL DUE' and return the exact billed final monetary amount in both 'value' and 'normalized_number'.",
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
}


def list_templates() -> list[dict]:
    return list(TEMPLATES.values())


def get_template(template_id: str) -> dict | None:
    return TEMPLATES.get(template_id)
