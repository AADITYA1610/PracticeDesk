
def test_user_registration(test_environment):
    client, db = test_environment

    response = client.post(
        "/auth/register",
        json={
            "full_name": "Test Owner",
            "email": "owner@test.com",
            "password": "StrongPassword123!",
            "firm_name": "Test Accounting Firm"
        }
    )

    assert response.status_code == 201
    assert "access_token" in response.json()


def test_user_login(test_environment):
    client, db = test_environment

    client.post(
        "/auth/register",
        json={
            "full_name": "Test Owner",
            "email": "login@test.com",
            "password": "StrongPassword123!",
            "firm_name": "Login Test Firm"
        }
    )

    response = client.post(
        "/auth/login",
        json={
            "email": "login@test.com",
            "password": "StrongPassword123!"
        }
    )

    assert response.status_code == 200
    assert "access_token" in response.json()


def test_login_rejects_wrong_password(test_environment):
    client, db = test_environment

    client.post(
        "/auth/register",
        json={
            "full_name": "Test Owner",
            "email": "wrong@test.com",
            "password": "StrongPassword123!",
            "firm_name": "Test Firm"
        }
    )

    response = client.post(
        "/auth/login",
        json={
            "email": "wrong@test.com",
            "password": "IncorrectPassword123!"
        }
    )

    assert response.status_code == 401


def test_authenticated_user_identity(test_environment):
    client, db = test_environment

    registration = client.post(
        "/auth/register",
        json={
            "full_name": "Identity Test",
            "email": "identity@test.com",
            "password": "StrongPassword123!",
            "firm_name": "Identity Firm"
        }
    )

    token = registration.json()["access_token"]

    response = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    assert response.json()["email"] == "identity@test.com"
    assert response.json()["full_name"] == "Identity Test"


def test_unauthenticated_access_is_rejected(test_environment):
    client, db = test_environment

    response = client.get("/auth/me")

    assert response.status_code in (401, 403)
