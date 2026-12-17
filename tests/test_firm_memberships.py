
from backend.models import User, Firm, Membership
from backend.security import hash_password, create_access_token


def test_user_can_only_list_their_own_firms(test_environment):
    client, db = test_environment

    user = User(
        full_name="Dashboard Owner",
        email="dashboard-owner@example.com",
        password_hash=hash_password("test-password-123"),
        is_active=True,
    )
    other_user = User(
        full_name="Other Owner",
        email="other-owner@example.com",
        password_hash=hash_password("test-password-123"),
        is_active=True,
    )

    db.add_all([user, other_user])
    db.flush()

    own_firm = Firm(name="My Accounting Practice")
    other_firm = Firm(name="Another Accounting Practice")

    db.add_all([own_firm, other_firm])
    db.flush()

    db.add_all([
        Membership(
            firm_id=own_firm.id,
            user_id=user.id,
            role="owner",
        ),
        Membership(
            firm_id=other_firm.id,
            user_id=other_user.id,
            role="owner",
        ),
    ])
    db.commit()

    token = create_access_token(user.id)

    response = client.get(
        "/auth/me/firms",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200

    firms = response.json()

    assert len(firms) == 1
    assert firms[0]["firm_id"] == own_firm.id
    assert firms[0]["firm_name"] == "My Accounting Practice"
    assert firms[0]["role"] == "owner"
