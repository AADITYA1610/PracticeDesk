
import json
import os
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

from backend.models import (
    Client,
    Document,
    Firm,
    InvoiceExtraction,
    Membership,
    ProcessingJob,
    User,
)
from backend.security import create_access_token, hash_password
from processing.worker import extract_document, process_job


FIXTURE_ROOT = Path(
    os.getenv(
        "PRACTICEDESK_FIXTURES",
        Path(__file__).resolve().parents[1]
        / "fixtures"
        / "UBI_SDE_Dense_Demo_Fixtures",
    )
)

INVOICE_CASES = [
    pytest.param(
        Path("01_Juniper_Transit/01_steel_tax_invoice.pdf"),
        "Northforge Steelworks",
        "NST-441",
        "112406.80",
        30,
        "95260.00",
        id="juniper-steel-invoice",
    ),
    pytest.param(
        Path("02_Meridian_Venue_Works/01_steel_distributor_invoice.pdf"),
        "Rivetlane Metals Distribution",
        "RM-071",
        "102288.30",
        27,
        "86685.00",
        id="meridian-steel-invoice",
    ),
]


@pytest.mark.parametrize(
    """
    relative_path,
    expected_vendor,
    expected_number,
    expected_total,
    expected_rows,
    expected_taxable,
    """,
    INVOICE_CASES,
)
def test_real_invoice_extraction(
    relative_path,
    expected_vendor,
    expected_number,
    expected_total,
    expected_rows,
    expected_taxable,
):
    from processing.invoice_extractor import extract_invoice_data

    file_path = FIXTURE_ROOT / relative_path

    assert file_path.is_file(), (
        f"Missing fixture: {file_path}"
    )

    pages = extract_document(
        file_path,
        file_path.name,
    )

    result = extract_invoice_data(
        9001,
        pages,
    )

    assert result["vendor"]["value"] == expected_vendor
    assert result["invoice_number"]["value"] == expected_number
    assert result["invoice_date"]["value"] == "02 DEC 2026"
    assert result["currency"]["value"] == "INR"
    assert result["total_amount"]["value"] == expected_total

    assert len(result["line_items"]) == expected_rows
    assert result["summary"]["line_item_count"] == expected_rows

    # Every extracted row must retain source evidence.
    for item in result["line_items"]:
        evidence = item["evidence"]

        assert evidence["document_id"] == 9001
        assert evidence["page_number"] in (1, 2)
        assert evidence["text"]

        assert item["description"]
        assert item["quantity"] is not None
        assert item["unit_price"] is not None
        assert item["amount"] is not None

    # Verify line items against the printed taxable subtotal.
    row_sum = sum(
        (
            Decimal(str(item["amount"]))
            for item in result["line_items"]
        ),
        Decimal("0.00"),
    )

    assert row_sum == Decimal(expected_taxable)

    assert not any(
        flag["code"] == "line_total_mismatch"
        for flag in result["flags"]
    )


def test_invoice_processing_persists_structured_result_and_api_evidence(
    test_environment,
):
    client, db = test_environment

    file_path = (
        FIXTURE_ROOT
        / "01_Juniper_Transit"
        / "01_steel_tax_invoice.pdf"
    )

    assert file_path.is_file(), (
        f"Missing fixture: {file_path}"
    )

    firm = Firm(name="Invoice Integration Firm")
    db.add(firm)
    db.flush()

    user = User(
        full_name="Invoice Owner",
        email="invoice-owner@example.com",
        password_hash=hash_password("StrongPassword123!"),
        is_active=True,
    )
    db.add(user)
    db.flush()

    db.add(
        Membership(
            firm_id=firm.id,
            user_id=user.id,
            role="owner",
        )
    )

    workspace = Client(
        firm_id=firm.id,
        name="Juniper Transit",
    )
    db.add(workspace)
    db.flush()

    document = Document(
        firm_id=firm.id,
        client_id=workspace.id,
        uploaded_by=user.id,
        filename=file_path.name,
        sha256="a" * 64,
        mime_type="application/pdf",
        size_bytes=file_path.stat().st_size,
        storage_path=str(file_path),
        status="Processing",
        extraction_status="Processing",
        indexing_status="Pending",
    )
    db.add(document)
    db.flush()

    job = ProcessingJob(
        document_id=document.id,
        status="Processing",
        attempts=1,
    )
    db.add(job)
    db.commit()

    test_sessions = sessionmaker(
        bind=db.get_bind(),
        autocommit=False,
        autoflush=False,
    )

    process_job(
        job.id,
        session_factory=test_sessions,
    )

    db.expire_all()

    stored = (
        db.query(InvoiceExtraction)
        .filter(
            InvoiceExtraction.document_id == document.id
        )
        .one()
    )

    payload = json.loads(stored.data_json)

    assert payload["vendor"]["value"] == "Northforge Steelworks"
    assert payload["invoice_number"]["value"] == "NST-441"
    assert len(payload["line_items"]) == 30

    token = create_access_token(user.id)

    response = client.get(
        f"/firms/{firm.id}/clients/{workspace.id}"
        f"/documents/{document.id}/invoice",
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    assert response.status_code == 200, response.text

    api_payload = response.json()

    assert api_payload["document_id"] == document.id
    assert api_payload["vendor"]["value"] == "Northforge Steelworks"
    assert len(api_payload["line_items"]) == 30


def test_invoice_endpoint_denies_unassigned_same_firm_member(
    test_environment,
):
    client, db = test_environment

    firm = Firm(name="Invoice Access Firm")
    db.add(firm)
    db.flush()

    owner = User(
        full_name="Workspace Owner",
        email="workspace-owner@example.com",
        password_hash=hash_password("StrongPassword123!"),
        is_active=True,
    )

    outsider = User(
        full_name="Unassigned Accountant",
        email="unassigned-accountant@example.com",
        password_hash=hash_password("StrongPassword123!"),
        is_active=True,
    )

    db.add_all([owner, outsider])
    db.flush()

    db.add_all([
        Membership(
            firm_id=firm.id,
            user_id=owner.id,
            role="owner",
        ),
        Membership(
            firm_id=firm.id,
            user_id=outsider.id,
            role="accountant",
        ),
    ])

    workspace = Client(
        firm_id=firm.id,
        name="Private Client",
    )
    db.add(workspace)
    db.flush()

    document = Document(
        firm_id=firm.id,
        client_id=workspace.id,
        uploaded_by=owner.id,
        filename="private-invoice.pdf",
        sha256="b" * 64,
        mime_type="application/pdf",
        size_bytes=100,
        storage_path="not-needed-for-api-test.pdf",
        status="Ready",
        extraction_status="Ready",
        indexing_status="Ready",
    )
    db.add(document)
    db.flush()

    db.add(
        InvoiceExtraction(
            document_id=document.id,
            data_json=json.dumps({
                "vendor": {
                    "value": "Private Supplier",
                    "status": "found",
                    "evidence": [],
                },
                "invoice_number": {
                    "value": "PRIVATE-1",
                    "status": "found",
                    "evidence": [],
                },
                "invoice_date": {
                    "value": None,
                    "status": "missing",
                    "evidence": [],
                },
                "currency": {
                    "value": "INR",
                    "status": "found",
                    "evidence": [],
                },
                "total_amount": {
                    "value": "100.00",
                    "status": "found",
                    "evidence": [],
                },
                "line_items": [],
                "flags": [],
                "summary": {},
            }),
        )
    )

    db.commit()

    token = create_access_token(outsider.id)

    response = client.get(
        f"/firms/{firm.id}/clients/{workspace.id}"
        f"/documents/{document.id}/invoice",
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    assert response.status_code == 403
