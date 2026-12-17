
def register_user(client, name, email, firm):
    response = client.post(
        "/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": "StrongPass123",
            "firm_name": firm,
        },
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def create_client_workspace(client, token, firm_id, name):
    response = client.post(
        f"/firms/{firm_id}/clients",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": name},
    )
    assert response.status_code == 201
    return response.json()["id"]


def upload_pdf(client, token, firm_id, client_id, content, filename="invoice.pdf"):
    return client.post(
        f"/firms/{firm_id}/clients/{client_id}/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={
            "file": (
                filename,
                content,
                "application/pdf",
            )
        },
    )


def test_document_upload_and_queue(test_environment):
    client, db = test_environment

    token = register_user(
        client, "Alice", "alice@docs.com", "Alpha Firm"
    )

    from backend.models import Firm

    firm = db.query(Firm).filter(
        Firm.name == "Alpha Firm"
    ).first()

    client_id = create_client_workspace(
        client, token, firm.id, "Juniper"
    )

    response = upload_pdf(
        client,
        token,
        firm.id,
        client_id,
        b"%PDF-1.4\nTest invoice content",
    )

    assert response.status_code == 201

    result = response.json()

    assert result["duplicate"] is False
    assert result["document"]["status"] == "Queued"
    assert result["document"]["filename"] == "invoice.pdf"
    assert result["job_id"] is not None


def test_duplicate_document_is_not_uploaded_twice(test_environment):
    client, db = test_environment

    token = register_user(
        client, "Bob", "bob@docs.com", "Beta Firm"
    )

    from backend.models import Firm, Document

    firm = db.query(Firm).filter(
        Firm.name == "Beta Firm"
    ).first()

    client_id = create_client_workspace(
        client, token, firm.id, "Meridian"
    )

    content = b"%PDF-1.4\nSame invoice"

    first = upload_pdf(
        client, token, firm.id, client_id, content
    )

    second = upload_pdf(
        client, token, firm.id, client_id, content
    )

    assert first.status_code == 201
    assert second.status_code == 201

    assert first.json()["duplicate"] is False
    assert second.json()["duplicate"] is True

    documents = db.query(Document).filter(
        Document.client_id == client_id
    ).all()

    assert len(documents) == 1


def test_invalid_file_is_rejected(test_environment):
    client, db = test_environment

    token = register_user(
        client, "Carol", "carol@docs.com", "Gamma Firm"
    )

    from backend.models import Firm

    firm = db.query(Firm).filter(
        Firm.name == "Gamma Firm"
    ).first()

    client_id = create_client_workspace(
        client, token, firm.id, "Cedar"
    )

    response = upload_pdf(
        client,
        token,
        firm.id,
        client_id,
        b"This is not actually a PDF",
    )

    assert response.status_code == 400


def test_unassigned_user_cannot_upload(test_environment):
    client, db = test_environment

    owner_token = register_user(
        client, "Owner", "owner@docs.com", "Delta Firm"
    )

    outsider_token = register_user(
        client, "Outsider", "outsider@docs.com", "Other Firm"
    )

    from backend.models import Firm

    firm = db.query(Firm).filter(
        Firm.name == "Delta Firm"
    ).first()

    client_id = create_client_workspace(
        client, owner_token, firm.id, "Client A"
    )

    response = upload_pdf(
        client,
        outsider_token,
        firm.id,
        client_id,
        b"%PDF-1.4\nInvoice",
    )

    assert response.status_code == 403
