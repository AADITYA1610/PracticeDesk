
import pytest

from backend.models import (
    User,
    Firm,
    Membership,
    Client,
    ClientAssignment,
    Document,
)
from backend.security import hash_password, create_access_token
from backend.rag_routes import response_cache


@pytest.fixture
def rag_setup(test_environment):
    # Clear the process-wide cache before EVERY test setup.
    # Clearing it at module import only runs once and is insufficient.
    with response_cache.lock:
        response_cache.items.clear()

    client, db = test_environment

    user = User(
        full_name="RAG Owner",
        email="rag-owner@example.com",
        password_hash=hash_password("test-password-123"),
        is_active=True,
    )
    db.add(user)
    db.flush()

    firm = Firm(name="RAG Test Firm")
    db.add(firm)
    db.flush()

    membership = Membership(
        firm_id=firm.id,
        user_id=user.id,
        role="owner",
    )
    db.add(membership)
    db.flush()

    workspace = Client(
        firm_id=firm.id,
        name="RAG Test Client",
    )
    db.add(workspace)
    db.flush()

    document_one = Document(
        firm_id=firm.id,
        client_id=workspace.id,
        uploaded_by=user.id,
        filename="agreement.pdf",
        sha256="rag-agreement-hash",
        mime_type="application/pdf",
        size_bytes=1000,
        storage_path="uploads/agreement.pdf",
        status="Ready",
        extraction_status="Ready",
        indexing_status="Ready",
    )

    document_two = Document(
        firm_id=firm.id,
        client_id=workspace.id,
        uploaded_by=user.id,
        filename="invoice.pdf",
        sha256="rag-invoice-hash",
        mime_type="application/pdf",
        size_bytes=1000,
        storage_path="uploads/invoice.pdf",
        status="Ready",
        extraction_status="Ready",
        indexing_status="Ready",
    )

    db.add_all([document_one, document_two])
    db.commit()

    token = create_access_token(user.id)

    return {
        "client": client,
        "db": db,
        "user": user,
        "firm": firm,
        "workspace": workspace,
        "document_one": document_one,
        "document_two": document_two,
        "headers": {
            "Authorization": f"Bearer {token}"
        },
    }


def evidence(document, content, page=1):
    return {
        "document_id": document.id,
        "filename": document.filename,
        "chunk_id": document.id * 100,
        "page_number": page,
        "content": content,
        "similarity": 0.91,
        "vector_similarity": 0.90,
        "keyword_score": 1.0,
    }


def ask_url(setup):
    return (
        f"/firms/{setup['firm'].id}"
        f"/clients/{setup['workspace'].id}/ask"
    )


def test_rag_answers_from_retrieved_evidence(
    rag_setup,
    monkeypatch,
):
    setup = rag_setup

    from backend import rag_routes

    monkeypatch.setattr(
        rag_routes,
        "search_scoped",
        lambda **kwargs: [
            evidence(
                setup["document_one"],
                "Payment due date is 30 days after invoice receipt.",
                page=4,
            )
        ],
    )

    monkeypatch.setattr(
        rag_routes,
        "generate_llm_answer",
        lambda question, evidence_items: (
            None,
            "not_configured",
        ),
    )

    response = setup["client"].post(
        ask_url(setup),
        headers=setup["headers"],
        json={
            "question": "What is the payment due date?",
            "top_k": 5,
        },
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["status"] == "answered"
    assert payload["answer_mode"] == "extractive"
    assert "30 days" in payload["answer"]
    assert payload["evidence"][0]["page_number"] == 4
    assert payload["citations"][0]["document_id"] == (
        setup["document_one"].id
    )


def test_rag_abstains_when_evidence_does_not_answer_question(
    rag_setup,
    monkeypatch,
):
    setup = rag_setup

    from backend import rag_routes

    monkeypatch.setattr(
        rag_routes,
        "search_scoped",
        lambda **kwargs: [
            evidence(
                setup["document_one"],
                "The company address is 12 Market Street.",
            )
        ],
    )

    monkeypatch.setattr(
        rag_routes,
        "generate_llm_answer",
        lambda question, evidence_items: (
            None,
            "not_configured",
        ),
    )

    response = setup["client"].post(
        ask_url(setup),
        headers=setup["headers"],
        json={
            "question": "What is the employee retirement age?",
        },
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["status"] == "insufficient_evidence"
    assert payload["answer_mode"] == "abstention"
    assert payload["citations"]


def test_document_scoped_question_passes_document_filter(
    rag_setup,
    monkeypatch,
):
    setup = rag_setup

    from backend import rag_routes

    captured = {}

    def fake_search(**kwargs):
        captured.update(kwargs)

        return [
            evidence(
                setup["document_two"],
                "Invoice total is 5000 INR.",
            )
        ]

    monkeypatch.setattr(
        rag_routes,
        "search_scoped",
        fake_search,
    )

    monkeypatch.setattr(
        rag_routes,
        "generate_llm_answer",
        lambda question, evidence_items: (
            None,
            "not_configured",
        ),
    )

    response = setup["client"].post(
        ask_url(setup),
        headers=setup["headers"],
        json={
            "question": "What is the invoice total?",
            "document_id": setup["document_two"].id,
        },
    )

    assert response.status_code == 200

    assert captured["document_id"] == setup["document_two"].id

    payload = response.json()

    assert all(
        item["document_id"] == setup["document_two"].id
        for item in payload["evidence"]
    )


def test_rag_rejects_document_from_another_workspace(
    rag_setup,
):
    setup = rag_setup
    db = setup["db"]

    other_client = Client(
        firm_id=setup["firm"].id,
        name="Another Client",
    )
    db.add(other_client)
    db.flush()

    foreign_document = Document(
        firm_id=setup["firm"].id,
        client_id=other_client.id,
        uploaded_by=setup["user"].id,
        filename="private.pdf",
        sha256="foreign-document-hash",
        mime_type="application/pdf",
        size_bytes=1000,
        storage_path="uploads/private.pdf",
        status="Ready",
        extraction_status="Ready",
        indexing_status="Ready",
    )
    db.add(foreign_document)
    db.commit()

    response = setup["client"].post(
        ask_url(setup),
        headers=setup["headers"],
        json={
            "question": "What does this document say?",
            "document_id": foreign_document.id,
        },
    )

    assert response.status_code == 404


def test_rag_rejects_unassigned_same_firm_member(
    rag_setup,
):
    setup = rag_setup
    db = setup["db"]

    member = User(
        full_name="Unassigned Member",
        email="rag-member@example.com",
        password_hash=hash_password("test-password-123"),
        is_active=True,
    )
    db.add(member)
    db.flush()

    db.add(
        Membership(
            firm_id=setup["firm"].id,
            user_id=member.id,
            role="accountant",
        )
    )
    db.commit()

    token = create_access_token(member.id)

    response = setup["client"].post(
        ask_url(setup),
        headers={
            "Authorization": f"Bearer {token}"
        },
        json={
            "question": "What is the payment due date?",
        },
    )

    assert response.status_code == 403


def test_rag_rejects_cross_firm_user(
    rag_setup,
):
    setup = rag_setup
    db = setup["db"]

    other_user = User(
        full_name="Other Firm Owner",
        email="other-rag-owner@example.com",
        password_hash=hash_password("test-password-123"),
        is_active=True,
    )
    db.add(other_user)
    db.flush()

    other_firm = Firm(name="Other RAG Firm")
    db.add(other_firm)
    db.flush()

    db.add(
        Membership(
            firm_id=other_firm.id,
            user_id=other_user.id,
            role="owner",
        )
    )
    db.commit()

    token = create_access_token(other_user.id)

    response = setup["client"].post(
        ask_url(setup),
        headers={
            "Authorization": f"Bearer {token}"
        },
        json={
            "question": "What is the payment due date?",
        },
    )

    assert response.status_code == 403


def test_rag_rejects_non_ready_document(
    rag_setup,
):
    setup = rag_setup
    document = setup["document_one"]

    document.indexing_status = "Processing"
    document.status = "Processing"
    setup["db"].commit()

    response = setup["client"].post(
        ask_url(setup),
        headers=setup["headers"],
        json={
            "question": "What are the payment terms?",
            "document_id": document.id,
        },
    )

    assert response.status_code == 404


def test_rag_reuses_cached_response(
    rag_setup,
    monkeypatch,
):
    setup = rag_setup

    from backend import rag_routes

    # Explicitly clear cache before testing the first request.
    with rag_routes.response_cache.lock:
        rag_routes.response_cache.items.clear()

    calls = {"count": 0}

    def fake_search(**kwargs):
        calls["count"] += 1

        return [
            evidence(
                setup["document_one"],
                "Payment due date is 30 days after invoice receipt.",
            )
        ]

    monkeypatch.setattr(
        rag_routes,
        "search_scoped",
        fake_search,
    )

    monkeypatch.setattr(
        rag_routes,
        "generate_llm_answer",
        lambda question, evidence_items: (
            None,
            "not_configured",
        ),
    )

    request_body = {
        "question": "What is the payment due date?",
        "top_k": 5,
    }

    first = setup["client"].post(
        ask_url(setup),
        headers=setup["headers"],
        json=request_body,
    )

    second = setup["client"].post(
        ask_url(setup),
        headers=setup["headers"],
        json=request_body,
    )

    assert first.status_code == 200
    assert second.status_code == 200

    assert first.json()["cache_hit"] is False
    assert second.json()["cache_hit"] is True

    assert calls["count"] == 1


def test_rag_cache_isolated_between_clients(
    rag_setup,
    monkeypatch,
):
    setup = rag_setup
    db = setup["db"]

    from backend import rag_routes

    second_workspace = Client(
        firm_id=setup["firm"].id,
        name="Second RAG Client",
    )
    db.add(second_workspace)
    db.flush()

    second_document = Document(
        firm_id=setup["firm"].id,
        client_id=second_workspace.id,
        uploaded_by=setup["user"].id,
        filename="second-client.pdf",
        sha256="second-client-hash",
        mime_type="application/pdf",
        size_bytes=1000,
        storage_path="uploads/second-client.pdf",
        status="Ready",
        extraction_status="Ready",
        indexing_status="Ready",
    )
    db.add(second_document)
    db.commit()

    calls = []

    def fake_search(**kwargs):
        calls.append(kwargs["client_id"])

        if kwargs["client_id"] == setup["workspace"].id:
            return [
                evidence(
                    setup["document_one"],
                    "Client one payment terms are 30 days.",
                )
            ]

        return [
            evidence(
                second_document,
                "Client two payment terms are 60 days.",
            )
        ]

    monkeypatch.setattr(
        rag_routes,
        "search_scoped",
        fake_search,
    )

    monkeypatch.setattr(
        rag_routes,
        "generate_llm_answer",
        lambda question, evidence_items: (
            None,
            "not_configured",
        ),
    )

    question = "What are the payment terms?"

    first_response = setup["client"].post(
        ask_url(setup),
        headers=setup["headers"],
        json={"question": question},
    )

    second_url = (
        f"/firms/{setup['firm'].id}"
        f"/clients/{second_workspace.id}/ask"
    )

    second_response = setup["client"].post(
        second_url,
        headers=setup["headers"],
        json={"question": question},
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    assert first_response.json()["cache_hit"] is False
    assert second_response.json()["cache_hit"] is False

    assert calls == [
        setup["workspace"].id,
        second_workspace.id,
    ]

    assert (
        first_response.json()["evidence"][0]["document_id"]
        != second_response.json()["evidence"][0]["document_id"]
    )
