from datetime import datetime, timedelta
import hashlib

from backend.models import Firm, FirmInvitation, Membership, User


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def register(client, *, name, email, mode="create", firm_name=None, code=None):
    payload = {
        "full_name": name,
        "email": email,
        "password": "StrongPassword123!",
        "mode": mode,
        "firm_name": firm_name,
        "invitation_code": code,
    }
    return client.post("/auth/register", json=payload)


def test_create_firm_registration_still_creates_owner(test_environment):
    client, db = test_environment
    response = register(
        client, name="Firm Owner", email="owner-invite@test.com",
        firm_name="New Test Firm",
    )
    assert response.status_code == 201
    user = db.query(User).filter_by(email="owner-invite@test.com").one()
    membership = db.query(Membership).filter_by(user_id=user.id).one()
    assert membership.role == "owner"
    assert db.query(Firm).filter_by(id=membership.firm_id).one().name == "New Test Firm"


def test_existing_firm_name_alone_does_not_join(test_environment):
    client, db = test_environment
    response = register(
        client, name="Intruder", email="intruder@test.com",
        mode="join", firm_name="Existing Firm", code=None,
    )
    assert response.status_code == 422
    assert db.query(User).filter_by(email="intruder@test.com").first() is None


def test_valid_invitation_joins_existing_firm_and_consumes_code(test_environment):
    client, db = test_environment
    owner_response = register(
        client, name="Owner", email="invite-owner@test.com", firm_name="Invite Firm"
    )
    owner_token = owner_response.json()["access_token"]
    owner = db.query(User).filter_by(email="invite-owner@test.com").one()
    owner_membership = db.query(Membership).filter_by(user_id=owner.id).one()

    invite_response = client.post(
        f"/firms/{owner_membership.firm_id}/invitations",
        headers=auth(owner_token),
        json={"email": "new-accountant@test.com", "role": "accountant"},
    )
    assert invite_response.status_code == 201
    code = invite_response.json()["invitation_code"]

    joined = register(
        client, name="New Accountant", email="new-accountant@test.com",
        mode="join", code=code,
    )
    assert joined.status_code == 201
    new_user = db.query(User).filter_by(email="new-accountant@test.com").one()
    memberships = db.query(Membership).filter_by(user_id=new_user.id).all()
    assert len(memberships) == 1
    assert memberships[0].firm_id == owner_membership.firm_id
    assert memberships[0].role == "accountant"
    assert db.query(Firm).count() == 1

    reused = register(
        client, name="Another User", email="reuse-code@test.com",
        mode="join", code=code,
    )
    assert reused.status_code == 400


def test_invitation_email_must_match(test_environment):
    client, db = test_environment
    owner_response = register(
        client, name="Owner", email="email-owner@test.com", firm_name="Email Firm"
    )
    owner = db.query(User).filter_by(email="email-owner@test.com").one()
    firm_id = db.query(Membership).filter_by(user_id=owner.id).one().firm_id
    invite = client.post(
        f"/firms/{firm_id}/invitations", headers=auth(owner_response.json()["access_token"]),
        json={"email": "expected@test.com", "role": "viewer"},
    ).json()
    response = register(
        client, name="Wrong Email", email="other@test.com", mode="join",
        code=invite["invitation_code"],
    )
    assert response.status_code == 400


def test_expired_invitation_is_rejected(test_environment):
    client, db = test_environment
    owner_response = register(
        client, name="Owner", email="expired-owner@test.com", firm_name="Expired Firm"
    )
    owner = db.query(User).filter_by(email="expired-owner@test.com").one()
    firm_id = db.query(Membership).filter_by(user_id=owner.id).one().firm_id
    raw_code = "expired-test-invitation-code-123456789"
    invitation = FirmInvitation(
        firm_id=firm_id, email="expired-user@test.com", role="accountant",
        token_hash=hashlib.sha256(raw_code.encode()).hexdigest(),
        expires_at=datetime.utcnow() - timedelta(minutes=1), created_by=owner.id,
    )
    db.add(invitation)
    db.commit()
    response = register(
        client, name="Expired User", email="expired-user@test.com",
        mode="join", code=raw_code,
    )
    assert response.status_code == 400
