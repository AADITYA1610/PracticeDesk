from backend.rag_routes import (
    normalize_gstin_ocr_candidate,
    prepare_llm_evidence,
    normalize_manufacturer_gstin_in_answer,
    select_supporting_citations,
)


def test_gstin_ocr_candidate_normalizes_only_format_defined_digit_positions():
    assert normalize_gstin_ocr_candidate("OSDEMOX0105A1ZX") == "05DEMOX0105A1ZX"
    assert normalize_gstin_ocr_candidate("05DEMOX0105A1ZX") == "05DEMOX0105A1ZX"
    assert normalize_gstin_ocr_candidate("NOT-A-GSTIN") is None


def test_llm_evidence_keeps_raw_ocr_and_adds_normalized_candidate():
    evidence = [{
        "document_id": 2,
        "filename": "03_manufacturer_registration_scan.pdf",
        "page_number": 1,
        "content": "Legal name: Arcbeam Rolling Works\nGSTIN sample: OSDEMOX0105A1ZX",
    }]

    prepared = prepare_llm_evidence(evidence)

    assert "OSDEMOX0105A1ZX" in prepared[0]["content"]
    assert "05DEMOX0105A1ZX" in prepared[0]["content"]
    assert evidence[0]["content"].endswith("OSDEMOX0105A1ZX")


def test_only_manufacturer_gstin_is_normalized_not_supplier_gstin():
    evidence = [{
        "document_id": 2,
        "filename": "03_manufacturer_registration_scan.pdf",
        "page_number": 1,
        "content": "GSTIN sample: OSDEMOX0105A1ZX\nLegal name: Arcbeam Rolling Works",
    }]
    answer = (
        "Supplier: Rivetlane Metals Distribution (GSTIN 05DEMOX0071R1ZX). "
        "Manufacturer: Arcbeam Rolling Works (GSTIN 0SDEMOXO105A1ZX)."
    )

    result = normalize_manufacturer_gstin_in_answer(answer, evidence)

    assert "Supplier: Rivetlane Metals Distribution (GSTIN 05DEMOX0071R1ZX)" in result
    assert "Manufacturer: Arcbeam Rolling Works (GSTIN 05DEMOX0105A1ZX)" in result


def test_supplier_manufacturer_question_gets_two_primary_citations():
    evidence = [
        {
            "document_id": 1,
            "filename": "01_steel_distributor_invoice.pdf",
            "page_number": 1,
            "content": "Supplier name: Rivetlane Metals Distribution\nGSTIN 05DEMOX0071R1ZX",
        },
        {
            "document_id": 1,
            "filename": "01_steel_distributor_invoice.pdf",
            "page_number": 2,
            "content": "Invoice line items and total",
        },
        {
            "document_id": 2,
            "filename": "03_manufacturer_registration_scan.pdf",
            "page_number": 1,
            "content": (
                "REGISTRANT PROFILE\nLegal name: Arcbeam Rolling Works\n"
                "GSTIN sample: OSDEMOX0105A1ZX\n"
                "Main activity: Manufacturer of structural steel"
            ),
        },
        {
            "document_id": 3,
            "filename": "04_GST_sectionwise_invoice_register.pdf",
            "page_number": 1,
            "content": "GST register summary",
        },
    ]

    citations = select_supporting_citations(
        "Who supplied the steel, who manufactured it, and what is the manufacturer's GSTIN?",
        5,
        8,
        evidence,
    )

    assert [(item["filename"], item["page_number"]) for item in citations] == [
        ("01_steel_distributor_invoice.pdf", 1),
        ("03_manufacturer_registration_scan.pdf", 1),
    ]
