
import pytest

from backend.models import (
    User,
    Firm,
    Membership,
    Client,
    Document,
    DocumentPage,
)


def register_user(client, email, firm_name):
    response = client.post(
        "/auth/register",
        json={
            "full_name": "Citation Tester",
            "email": email,
            "password": "testpassword123",
            "firm_name": firm_name,
        },
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def create_ready_document(client, db, email, firm_name):
    token = register_user(client, email, firm_name)
    headers = {"Authorization": f"Bearer {token}"}

    user = db.query(User).filter(User.email == email).first()
    firm = db.query(Firm).filter(Firm.name == firm_name).first()

    client_response = client.post(
        f"/firms/{firm.id}/clients",
        headers=headers,
        json={"name": "Citation Client"},
    )
    assert client_response.status_code == 201
    client_id = client_response.json()["id"]

    document = Document(
        firm_id=firm.id,
        client_id=client_id,
        uploaded_by=user.id,
        filename="invoice.pdf",
        sha256="a" * 64,
        mime_type="application/pdf",
        size_bytes=1000,
        storage_path="test/invoice.pdf",
        status="Ready",
        extraction_status="Ready",
        indexing_status="Ready",
    )
    db.add(document)
    db.flush()

    page = DocumentPage(
        document_id=document.id,
        page_number=1,
        extraction_method="native",
        extracted_text="Invoice total: INR 12,500.",
        blocks_json="[]",
        warnings=None,
    )
    db.add(page)
    db.commit()

    return {
        "token": token,
        "firm_id": firm.id,
        "client_id": client_id,
        "document_id": document.id,
        "user_id": user.id,
    }


def test_authorized_owner_can_retrieve_document_page(test_environment):
    client, db = test_environment

    data = create_ready_document(
        client, db, "citation-owner@example.com", "Citation Firm"
    )

    response = client.get(
        f"/firms/{data['firm_id']}/clients/{data['client_id']}"
        f"/documents/{data['document_id']}/pages/1",
        headers={"Authorization": f"Bearer {data['token']}"},
    )

    assert response.status_code == 200
    assert response.json()["page_number"] == 1
    assert "12,500" in response.json()["extracted_text"]


def test_another_firm_cannot_retrieve_document_page(test_environment):
    client, db = test_environment

    data = create_ready_document(
        client, db, "first-owner@example.com", "First Firm"
    )

    other_token = register_user(
        client, "second-owner@example.com", "Second Firm"
    )

    response = client.get(
        f"/firms/{data['firm_id']}/clients/{data['client_id']}"
        f"/documents/{data['document_id']}/pages/1",
        headers={"Authorization": f"Bearer {other_token}"},
    )

    assert response.status_code == 403


def test_unassigned_same_firm_member_cannot_retrieve_page(test_environment):
    client, db = test_environment

    data = create_ready_document(
        client, db, "firm-owner@example.com", "Assignment Firm"
    )

    member_token = register_user(
        client, "unassigned@example.com", "Member's Own Firm"
    )
    member = db.query(User).filter(
        User.email == "unassigned@example.com"
    ).first()

    db.add(
        Membership(
            firm_id=data["firm_id"],
            user_id=member.id,
            role="accountant",
        )
    )
    db.commit()

    response = client.get(
        f"/firms/{data['firm_id']}/clients/{data['client_id']}"
        f"/documents/{data['document_id']}/pages/1",
        headers={"Authorization": f"Bearer {member_token}"},
    )

    assert response.status_code == 403


def test_non_ready_document_cannot_expose_page(test_environment):
    client, db = test_environment

    data = create_ready_document(
        client, db, "processing-owner@example.com", "Processing Firm"
    )

    document = db.query(Document).filter(
        Document.id == data["document_id"]
    ).first()

    document.status = "Processing"
    document.indexing_status = "Pending"
    db.commit()

    response = client.get(
        f"/firms/{data['firm_id']}/clients/{data['client_id']}"
        f"/documents/{data['document_id']}/pages/1",
        headers={"Authorization": f"Bearer {data['token']}"},
    )

    assert response.status_code == 404


def test_missing_page_returns_404(test_environment):
    client, db = test_environment

    data = create_ready_document(
        client, db, "missing-page@example.com", "Missing Page Firm"
    )

    response = client.get(
        f"/firms/{data['firm_id']}/clients/{data['client_id']}"
        f"/documents/{data['document_id']}/pages/99",
        headers={"Authorization": f"Bearer {data['token']}"},
    )

    assert response.status_code == 404


def test_search_results_include_citation_reference(
    test_environment, monkeypatch
):
    client, db = test_environment

    data = create_ready_document(
        client, db, "search-citation@example.com", "Search Citation Firm"
    )

    from backend import main

    monkeypatch.setattr(
        main,
        "search_workspace",
        lambda **kwargs: [
            {
                "document_id": data["document_id"],
                "filename": "invoice.pdf",
                "chunk_id": 1,
                "page_number": 1,
                "content": "Invoice total: INR 12,500.",
                "similarity": 0.91,
                "vector_similarity": 0.90,
                "keyword_score": 0.93,
            }
        ],
    )

    response = client.post(
        f"/firms/{data['firm_id']}/clients/{data['client_id']}/search",
        headers={"Authorization": f"Bearer {data['token']}"},
        json={"query": "invoice total", "top_k": 5},
    )

    assert response.status_code == 200

    result = response.json()["results"][0]
    assert result["citation"]["document_id"] == data["document_id"]
    assert result["citation"]["page_number"] == 1
    assert result["citation"]["filename"] == "invoice.pdf"
    assert "/pages/1" in result["citation"]["endpoint"]
