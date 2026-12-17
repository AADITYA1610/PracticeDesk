
from backend.models import Firm, User


def register_user(client, db, name, email, firm_name):
    response = client.post(
        "/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": "StrongPassword123!",
            "firm_name": firm_name
        }
    )

    assert response.status_code == 201

    token = response.json()["access_token"]

    firm = db.query(Firm).filter(
        Firm.name == firm_name
    ).one()

    user = db.query(User).filter(
        User.email == email
    ).one()

    return token, firm.id, user.id


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def create_client(client, token, firm_id, name):
    response = client.post(
        f"/firms/{firm_id}/clients",
        headers=auth(token),
        json={"name": name}
    )

    assert response.status_code == 201
    return response.json()["id"]


def test_firm_and_client_isolation(test_environment):
    client, db = test_environment

    # Create Firm Alpha.
    alpha_token, alpha_id, alpha_user_id = register_user(
        client, db,
        "Alpha Owner",
        "alpha@test.com",
        "Firm Alpha"
    )

    # Create Firm Beta.
    beta_token, beta_id, beta_user_id = register_user(
        client, db,
        "Beta Owner",
        "beta@test.com",
        "Firm Beta"
    )

    # Create clients in both firms.
    juniper_id = create_client(
        client, alpha_token, alpha_id, "Juniper Transit"
    )

    cedar_id = create_client(
        client, alpha_token, alpha_id, "Cedar Fulfilment"
    )

    meridian_id = create_client(
        client, beta_token, beta_id, "Meridian Venue Works"
    )

    # Create an accountant with their own initial firm.
    accountant_token, _, accountant_id = register_user(
        client, db,
        "Alpha Accountant",
        "accountant@test.com",
        "Temporary Firm"
    )

    # Add accountant to Firm Alpha.
    response = client.post(
        f"/firms/{alpha_id}/members",
        headers=auth(alpha_token),
        json={
            "email": "accountant@test.com",
            "role": "accountant"
        }
    )

    assert response.status_code == 200

    # Assign accountant only to Juniper.
    response = client.post(
        f"/firms/{alpha_id}/clients/{juniper_id}/assign",
        headers=auth(alpha_token),
        json={"user_id": accountant_id}
    )

    assert response.status_code == 200

    # Accountant can access assigned client.
    response = client.get(
        f"/firms/{alpha_id}/clients/{juniper_id}/access-check",
        headers=auth(accountant_token)
    )

    assert response.status_code == 200

    # Accountant cannot access unassigned client.
    response = client.get(
        f"/firms/{alpha_id}/clients/{cedar_id}/access-check",
        headers=auth(accountant_token)
    )

    assert response.status_code == 403

    # Accountant cannot access another firm's client.
    response = client.get(
        f"/firms/{beta_id}/clients/{meridian_id}/access-check",
        headers=auth(accountant_token)
    )

    assert response.status_code == 403

    # Firm Alpha owner cannot access Firm Beta's client.
    response = client.get(
        f"/firms/{beta_id}/clients/{meridian_id}/access-check",
        headers=auth(alpha_token)
    )

    assert response.status_code == 403
