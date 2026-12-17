
import jwt

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import User, Membership, Client, ClientAssignment
from backend.security import decode_access_token

bearer_scheme = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db)
):
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
        headers={"WWW-Authenticate": "Bearer"}
    )

    try:
        user_id = decode_access_token(credentials.credentials)
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise unauthorized

    user = db.query(User).filter(
        User.id == user_id,
        User.is_active == True
    ).first()

    if not user:
        raise unauthorized

    return user


def get_firm_membership(
    firm_id: int,
    user: User,
    db: Session
):
    membership = db.query(Membership).filter(
        Membership.firm_id == firm_id,
        Membership.user_id == user.id
    ).first()

    if not membership:
        raise HTTPException(
            status_code=403,
            detail="You do not belong to this firm"
        )

    return membership


def get_authorized_client(
    firm_id: int,
    client_id: int,
    user: User,
    db: Session
):
    membership = get_firm_membership(firm_id, user, db)

    client = db.query(Client).filter(
        Client.id == client_id,
        Client.firm_id == firm_id
    ).first()

    if not client:
        raise HTTPException(
            status_code=404,
            detail="Client workspace not found"
        )

    # Owners and admins can access all clients in their firm.
    if membership.role not in ("owner", "admin"):
        assignment = db.query(ClientAssignment).filter(
            ClientAssignment.client_id == client_id,
            ClientAssignment.user_id == user.id
        ).first()

        if not assignment:
            raise HTTPException(
                status_code=403,
                detail="You are not assigned to this client workspace"
            )

    return client
