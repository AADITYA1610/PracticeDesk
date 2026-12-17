"""Rule-based invoice extraction with explicit evidence and uncertainty.

This first version deliberately avoids inventing values: every extracted field
has a source quote and page reference, and absent fields remain null/missing.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

MONEY = r"-?(?:₹|INR\s*)?\s*\d[\d,]*(?:\.\d{1,2})?"
ROW_RE = re.compile(
    r"^\s*(?P<sku>[A-Z]{1,6}-\d{2,5})\s+"
    r"(?P<description>.+?)\s+"
    r"(?P<hsn>\d{4,8})\s+"
    r"(?P<quantity>-?\d[\d,]*(?:\.\d+)?)\s+"
    r"(?P<uom>[A-Z]{1,10})\s+"
    r"(?P<unit_price>-?\d[\d,]*\.\d{2})\s+"
    r"(?P<tax_rate>\d+(?:\.\d+)?%)\s+"
    r"(?P<amount>-?\d[\d,]*\.\d{2})\s*$"
)


def _decimal(value: str | None):
    if value is None:
        return None
    cleaned = value.replace(",", "").replace("₹", "").replace("INR", "").strip()
    try:
        return Decimal(cleaned).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


def _bbox_for_quote(page: dict, quote: str):
    """Find the first block containing a quote; coordinates are page-relative."""
    normalized = " ".join(quote.lower().split())
    for block in page.get("blocks", []) or []:
        text = " ".join(str(block.get("text", "")).lower().split())
        if normalized and (normalized in text or text in normalized):
            return block.get("bbox")
    return None


def _evidence(document_id: int, page_number: int, quote: str, page: dict):
    return {
        "document_id": document_id,
        "page_number": page_number,
        "bbox": _bbox_for_quote(page, quote),
        "text": quote[:500],
    }


def _field(value: Any, evidence: list | None = None, status: str | None = None):
    state = status or ("found" if value is not None else "missing")
    return {"value": value, "status": state, "evidence": evidence or []}


def _collect_lines(pages: list[dict]):
    result = []
    for page_number, page in enumerate(pages, start=1):
        for raw in (page.get("text") or "").splitlines():
            line = " ".join(raw.split()).strip()
            if line:
                result.append((page_number, line, page))
    return result


def _find_field(lines, patterns, document_id, flags, field_name, transform=lambda x: x):
    candidates = []
    for page_number, line, page in lines:
        for pattern in patterns:
            match = re.search(pattern, line, re.IGNORECASE)
            if match:
                raw = match.group(1).strip(" :|\t")
                value = transform(raw)
                if value is not None and value != "":
                    candidates.append((value, page_number, line, page))
                break
    unique = []
    for item in candidates:
        if item[0] not in [x[0] for x in unique]:
            unique.append(item)
    if not unique:
        flags.append({"code": f"missing_{field_name}", "severity": "warning", "message": f"{field_name.replace('_', ' ').title()} was not found."})
        return _field(None)
    if len(unique) > 1:
        flags.append({"code": f"ambiguous_{field_name}", "severity": "review", "message": f"Multiple different {field_name.replace('_', ' ')} values were found; manual review is required."})
        return _field(None, [_evidence(document_id, p, line, page) for _, p, line, page in unique], "ambiguous")
    value, page_number, line, page = unique[0]
    return _field(value, [_evidence(document_id, page_number, line, page)])


def extract_invoice_data(document_id: int, pages: list[dict]) -> dict:
    lines = _collect_lines(pages)
    flags: list[dict] = []

    vendor = _find_field(
        lines,
        [r"(?:legal\s+name|supplier\s+name|vendor\s+name)\s*:\s*(.+?)(?=\s+(?:Document\s+no\.?|GSTIN\s+sample|Branch|Supply\s+location|Email)\s*:|$)", r"(?:billed\s+from)\s*:\s*(.+)$"],
        document_id, flags, "vendor",
    )
    invoice_number = _find_field(
        lines,
        [r"(?:document\s+no\.?|invoice\s*(?:no\.?|number)|bill\s*no\.?)\s*:\s*([A-Z0-9][A-Z0-9/-]+)\s*$", r"^\s*([A-Z]{1,8}-[A-Z0-9-]+)\s*\|\s*\d{1,2}\s+[A-Z]{3,9}\s+\d{4}\s*\|"],
        document_id, flags, "invoice_number",
    )
    invoice_date = _find_field(
        lines,
        [r"(?:invoice\s*date|date)\s*:\s*(\d{1,2}[/-][A-Za-z0-9/-]+)", r"^[A-Z0-9-]+\s*\|\s*(\d{1,2}\s+[A-Z]{3,9}\s+\d{4})\s*\|"],
        document_id, flags, "invoice_date",
    )
    currency = _find_field(
        lines,
        [r"\|\s*(INR|USD|EUR|GBP|AED|CAD|AUD)\s*\|", r"\bCurrency\s*:\s*([A-Z]{3})\b"],
        document_id, flags, "currency", lambda x: x.upper(),
    )

    total_candidates = []
    total_patterns = [
        r"(?:amount\s+due\s+as\s+printed|grand\s+total|invoice\s+total|total\s+amount|net\s+payable|amount\s+payable)\s*[: ]+\s*(?:INR\s*)?(₹?\s*-?[\d,]+\.\d{2})",
    ]
    for page_number, line, page in lines:
        for pattern in total_patterns:
            match = re.search(pattern, line, re.IGNORECASE)
            if match:
                value = _decimal(match.group(1))
                if value is not None:
                    total_candidates.append((value, page_number, line, page))
                break
    # Prefer the explicitly printed amount due; don't mistake tax subtotals for total.
    total_candidates.sort(key=lambda x: ("amount due as printed" not in x[2].lower(), x[1]))
    if total_candidates:
        chosen = total_candidates[0]
        total_amount = _field(str(chosen[0]), [_evidence(document_id, chosen[1], chosen[2], chosen[3])])
    else:
        total_amount = _field(None)
        flags.append({"code": "missing_total_amount", "severity": "warning", "message": "Invoice total was not found."})

    line_items = []
    taxable_total = None
    taxable_evidence = []
    for page_number, line, page in lines:
        match = ROW_RE.match(line)
        if not match:
            continue
        values = match.groupdict()
        quantity = _decimal(values["quantity"])
        unit_price = _decimal(values["unit_price"])
        amount = _decimal(values["amount"])
        if quantity is None or unit_price is None or amount is None:
            continue
        line_items.append({
            "sku": values["sku"],
            "description": values["description"].strip(),
            "quantity": float(quantity),
            "unit_price": float(unit_price),
            "amount": float(amount),
            "tax_rate": values["tax_rate"],
            "evidence": _evidence(document_id, page_number, line, page),
        })

    if not line_items:
        flags.append({"code": "line_items_not_detected", "severity": "review", "message": "No line items matched the supported table layout. Review the page transcription."})

    # Reconcile line amount against net taxable value when that explicit subtotal exists.
    for page_number, line, page in lines:
        match = re.search(r"net\s+taxable\s+value\s*[: ]+\s*(?:INR\s*)?(₹?\s*-?[\d,]+\.\d{2})", line, re.IGNORECASE)
        if match:
            taxable_total = _decimal(match.group(1))
            taxable_evidence = [_evidence(document_id, page_number, line, page)]
            break
    if line_items and taxable_total is not None:
        calculated = sum((Decimal(str(item["amount"])) for item in line_items), Decimal("0.00"))
        if abs(calculated - taxable_total) > Decimal("0.02"):
            flags.append({
                "code": "line_total_mismatch",
                "severity": "review",
                "message": f"Line amounts sum to {calculated:.2f}, but printed net taxable value is {taxable_total:.2f}.",
                "calculated": str(calculated),
                "printed": str(taxable_total),
                "evidence": taxable_evidence,
            })

    for name, field in [("vendor", vendor), ("invoice_number", invoice_number), ("invoice_date", invoice_date), ("currency", currency), ("total_amount", total_amount)]:
        if field["status"] == "ambiguous":
            continue

    return {
        "vendor": vendor,
        "invoice_number": invoice_number,
        "invoice_date": invoice_date,
        "currency": currency,
        "total_amount": total_amount,
        "line_items": line_items,
        "flags": flags,
        "summary": {
            "line_item_count": len(line_items),
            "fields_requiring_review": sum(1 for f in [vendor, invoice_number, invoice_date, currency, total_amount] if f["status"] != "found"),
            "has_warnings": bool(flags),
            "reconciliation_basis": "net_taxable_value" if taxable_total is not None else None,
        },
    }
