from processing.invoice_extractor import extract_invoice_data


def test_extracts_invoice_fields_and_line_items_with_evidence():
    pages = [{
        "text": """TAX INVOICE
RM-071 | 02 DEC 2026 | INR | printed training specimen
Legal name: Rivetlane Metals Distribution
Document no.: RM-071
SKU Description HSN Qty/UOM Rate GST Taxable
RM-001 Mild-steel flats 40 x 5 mm / lot 07 7211 3 KG 94.00 18% 282.00
Net taxable value 282.00
IGST on taxable rows 50.76
Amount due as printed 332.76""",
        "blocks": [
            {"text": "Legal name: Rivetlane Metals Distribution", "bbox": [10, 20, 200, 30]},
            {"text": "RM-001 Mild-steel flats 40 x 5 mm / lot 07 7211 3 KG 94.00 18% 282.00", "bbox": [10, 100, 500, 120]},
        ],
    }]
    result = extract_invoice_data(7, pages)

    assert result["vendor"]["value"] == "Rivetlane Metals Distribution"
    assert result["invoice_number"]["value"] == "RM-071"
    assert result["invoice_date"]["value"] == "02 DEC 2026"
    assert result["currency"]["value"] == "INR"
    assert result["total_amount"]["value"] == "332.76"
    assert len(result["line_items"]) == 1
    assert result["line_items"][0]["quantity"] == 3.0
    assert result["line_items"][0]["unit_price"] == 94.0
    assert result["line_items"][0]["amount"] == 282.0
    assert result["line_items"][0]["evidence"]["document_id"] == 7
    assert result["line_items"][0]["evidence"]["page_number"] == 1
    assert result["line_items"][0]["evidence"]["bbox"] == [10, 100, 500, 120]
    assert not any(flag["code"] == "line_total_mismatch" for flag in result["flags"])


def test_missing_values_are_not_converted_to_zero():
    result = extract_invoice_data(9, [{"text": "A small document with no invoice fields", "blocks": []}])
    assert result["total_amount"]["value"] is None
    assert result["total_amount"]["status"] == "missing"
    assert result["line_items"] == []
    assert any(flag["code"] == "missing_total_amount" for flag in result["flags"])


def test_detects_line_amount_reconciliation_mismatch():
    text = """TAX INVOICE
RM-071 | 02 DEC 2026 | INR
Legal name: Rivetlane Metals Distribution
Document no.: RM-071
RM-001 Mild-steel flats 40 x 5 mm / lot 07 7211 3 KG 94.00 18% 282.00
Net taxable value 300.00
Amount due as printed 354.00"""
    result = extract_invoice_data(10, [{"text": text, "blocks": []}])
    mismatch = [flag for flag in result["flags"] if flag["code"] == "line_total_mismatch"]
    assert len(mismatch) == 1
    assert mismatch[0]["calculated"] == "282.00"
    assert mismatch[0]["printed"] == "300.00"
