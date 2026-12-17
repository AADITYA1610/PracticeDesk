
import hashlib
import json
import secrets
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import (
    FastAPI,
    Depends,
    HTTPException,
    status,
    UploadFile,
    File,
)
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy import text

from backend.database import engine, Base, get_db
from backend import models
from backend.models import (
    User,
    Firm,
    Membership,
    Client,
    ClientAssignment,
    Document,
    DocumentPage,
    ProcessingJob,
    InvoiceExtraction,
    FirmInvitation,
)
from backend.schemas import (
    RegisterRequest,
    LoginRequest,
    TokenResponse,
    UserResponse,
    ClientCreateRequest,
    ClientResponse,
    AssignmentRequest,
    MemberCreateRequest,
    InvitationCreateRequest,
    DocumentResponse,
    DocumentUploadResponse,
)
from backend.security import (
    hash_password,
    verify_password,
    create_access_token,
)
from backend.dependencies import (
    get_current_user,
    get_firm_membership,
    get_authorized_client,
)
from backend.storage import validate_file, save_file

from backend.schemas import SearchRequest, SearchResponse, DocumentPageResponse, InvoiceExtractionResponse
from retrieval.search import search_workspace
from retrieval.indexer import initialize_index_table

from backend.rag_routes import router as rag_router

Base.metadata.create_all(bind=engine)
initialize_index_table(engine)
app = FastAPI(
    title="Practice Desk API",
    description="Document Intelligence Platform for Accountants",
    version="1.0.0",
)
app.include_router(rag_router)

def serialize_document(document):
    return {
        "id": document.id,
        "firm_id": document.firm_id,
        "client_id": document.client_id,
        "filename": document.filename,
        "mime_type": document.mime_type,
        "size_bytes": document.size_bytes,
        "status": document.status,
        "extraction_status": document.extraction_status,
        "indexing_status": document.indexing_status,
        "created_at": document.created_at.isoformat(),
    }


@app.get("/")
def home():
    return {
        "message": "Welcome to Practice Desk API",
        "status": "Running",
    }


@app.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {
            "status": "healthy",
            "database": "connected",
        }
    except Exception:
        raise HTTPException(
            status_code=503,
            detail={
                "status": "unhealthy",
                "database": "disconnected",
            },
        )

# ---------------- AUTHENTICATION ----------------

@app.post(
    "/auth/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    email = data.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists")

    mode = (data.mode or "create").strip().lower()
    if mode not in ("create", "join"):
        raise HTTPException(status_code=400, detail="Registration mode must be create or join")

    user = User(full_name=data.full_name.strip(), email=email,
                password_hash=hash_password(data.password), is_active=True)
    try:
        db.add(user)
        db.flush()

        if mode == "create":
            firm_name = (data.firm_name or "").strip()
            if len(firm_name) < 2:
                raise HTTPException(status_code=422, detail="Firm name is required when creating a firm")
            firm = Firm(name=firm_name)
            db.add(firm)
            db.flush()
            db.add(Membership(firm_id=firm.id, user_id=user.id, role="owner"))
        else:
            code = (data.invitation_code or "").strip()
            if not code:
                raise HTTPException(status_code=422, detail="An invitation code is required to join a firm")
            code_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
            invitation = db.query(FirmInvitation).filter(
                FirmInvitation.token_hash == code_hash,
                FirmInvitation.email == email,
                FirmInvitation.used_at.is_(None),
                FirmInvitation.revoked_at.is_(None),
                FirmInvitation.expires_at > datetime.utcnow(),
            ).with_for_update().first()
            if not invitation:
                raise HTTPException(status_code=400, detail="Invitation is invalid, expired, revoked, or does not match this email")
            db.add(Membership(firm_id=invitation.firm_id, user_id=user.id, role=invitation.role))
            invitation.used_at = datetime.utcnow()

        db.commit()
        return {"access_token": create_access_token(user.id), "token_type": "bearer"}
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


@app.post("/auth/login", response_model=TokenResponse)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    email = data.email.strip().lower()

    user = db.query(User).filter(
        User.email == email
    ).first()

    if not user or not verify_password(
        data.password,
        user.password_hash,
    ):
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=403,
            detail="Account is inactive",
        )

    return {
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
    }


@app.get("/auth/me", response_model=UserResponse)
def get_me(user: User = Depends(get_current_user)):
    return user


@app.get("/auth/me/firms")
def get_my_firms(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    memberships = db.query(
        Membership.firm_id,
        Firm.name,
        Membership.role,
    ).join(
        Firm,
        Firm.id == Membership.firm_id,
    ).filter(
        Membership.user_id == user.id
    ).all()

    return [
        {
            "firm_id": membership.firm_id,
            "firm_name": membership.name,
            "role": membership.role,
        }
        for membership in memberships
    ]

# ---------------- CLIENT WORKSPACES ----------------

@app.post(
    "/firms/{firm_id}/clients",
    response_model=ClientResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_client(
    firm_id: int,
    data: ClientCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = get_firm_membership(firm_id, user, db)

    if membership.role not in ("owner", "admin"):
        raise HTTPException(
            status_code=403,
            detail="Only firm owners and admins can create clients",
        )

    client_name = data.name.strip()

    existing = db.query(Client).filter(
        Client.firm_id == firm_id,
        Client.name == client_name,
    ).first()

    if existing:
        raise HTTPException(
            status_code=409,
            detail="A client with this name already exists",
        )

    client = Client(firm_id=firm_id, name=client_name)

    db.add(client)
    db.commit()
    db.refresh(client)

    return client


@app.get(
    "/firms/{firm_id}/clients",
    response_model=list[ClientResponse],
)
def list_clients(
    firm_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = get_firm_membership(firm_id, user, db)

    query = db.query(Client).filter(
        Client.firm_id == firm_id
    )

    if membership.role not in ("owner", "admin"):
        query = query.join(
            ClientAssignment,
            ClientAssignment.client_id == Client.id,
        ).filter(
            ClientAssignment.user_id == user.id
        )

    return query.order_by(Client.id.desc()).all()


@app.post("/firms/{firm_id}/clients/{client_id}/assign")
def assign_user_to_client(
    firm_id: int,
    client_id: int,
    data: AssignmentRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = get_firm_membership(firm_id, user, db)

    if membership.role not in ("owner", "admin"):
        raise HTTPException(
            status_code=403,
            detail="Only firm owners and admins can assign users",
        )

    client = db.query(Client).filter(
        Client.id == client_id,
        Client.firm_id == firm_id,
    ).first()

    if not client:
        raise HTTPException(
            status_code=404,
            detail="Client workspace not found",
        )

    target_membership = db.query(Membership).filter(
        Membership.firm_id == firm_id,
        Membership.user_id == data.user_id,
    ).first()

    if not target_membership:
        raise HTTPException(
            status_code=400,
            detail="User does not belong to this firm",
        )

    existing = db.query(ClientAssignment).filter(
        ClientAssignment.client_id == client_id,
        ClientAssignment.user_id == data.user_id,
    ).first()

    if existing:
        return {"message": "User is already assigned"}

    assignment = ClientAssignment(
        client_id=client_id,
        user_id=data.user_id,
    )

    db.add(assignment)
    db.commit()

    return {"message": "User assigned successfully"}


@app.get(
    "/firms/{firm_id}/clients/{client_id}/access-check"
)
def check_client_access(
    firm_id: int,
    client_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    client = get_authorized_client(
        firm_id, client_id, user, db
    )

    return {
        "message": "Access granted",
        "client_id": client.id,
        "client_name": client.name,
    }


# ---------------- FIRM INVITATIONS ----------------

@app.post("/firms/{firm_id}/invitations", status_code=status.HTTP_201_CREATED)
def create_firm_invitation(
    firm_id: int, data: InvitationCreateRequest,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    membership = get_firm_membership(firm_id, user, db)
    if membership.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only owners and admins can invite members")
    email = data.email.strip().lower()
    role = data.role.strip().lower()
    if role not in ("accountant", "viewer"):
        raise HTTPException(status_code=400, detail="Allowed roles: accountant, viewer")
    if db.query(User).filter(User.email == email).first() and db.query(Membership).filter(
        Membership.firm_id == firm_id, Membership.user_id == db.query(User.id).filter(User.email == email).scalar_subquery()
    ).first():
        raise HTTPException(status_code=409, detail="This user is already a member of the firm")
    raw_code = secrets.token_urlsafe(32)
    invitation = FirmInvitation(
        firm_id=firm_id, email=email, role=role,
        token_hash=hashlib.sha256(raw_code.encode("utf-8")).hexdigest(),
        expires_at=datetime.utcnow() + timedelta(days=7), created_by=user.id,
    )
    db.add(invitation)
    db.commit()
    return {"message": "Invitation created", "email": email, "role": role,
            "invitation_code": raw_code, "expires_at": invitation.expires_at.isoformat()}

@app.get("/firms/{firm_id}/invitations")
def list_firm_invitations(
    firm_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    membership = get_firm_membership(firm_id, user, db)
    if membership.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only owners and admins can view invitations")
    rows = db.query(FirmInvitation).filter(FirmInvitation.firm_id == firm_id,
        FirmInvitation.used_at.is_(None), FirmInvitation.revoked_at.is_(None)).order_by(FirmInvitation.id.desc()).all()
    return [{"id": x.id, "email": x.email, "role": x.role, "expires_at": x.expires_at.isoformat()} for x in rows]

@app.delete("/firms/{firm_id}/invitations/{invitation_id}")
def revoke_firm_invitation(
    firm_id: int, invitation_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    membership = get_firm_membership(firm_id, user, db)
    if membership.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only owners and admins can revoke invitations")
    invitation = db.query(FirmInvitation).filter(FirmInvitation.id == invitation_id, FirmInvitation.firm_id == firm_id).first()
    if not invitation:
        raise HTTPException(status_code=404, detail="Invitation not found")
    invitation.revoked_at = datetime.utcnow()
    db.commit()
    return {"message": "Invitation revoked"}


# ---------------- FIRM MEMBER MANAGEMENT ----------------

@app.post("/firms/{firm_id}/members")
def add_firm_member(
    firm_id: int,
    data: MemberCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    membership = get_firm_membership(firm_id, user, db)

    if membership.role not in ("owner", "admin"):
        raise HTTPException(
            status_code=403,
            detail="Only owners and admins can add firm members",
        )

    email = data.email.strip().lower()
    role = data.role.strip().lower()

    if role not in ("accountant", "viewer"):
        raise HTTPException(
            status_code=400,
            detail="Allowed roles: accountant, viewer",
        )

    target_user = db.query(User).filter(
        User.email == email,
        User.is_active == True,
    ).first()

    if not target_user:
        raise HTTPException(
            status_code=404,
            detail="User not found. They must register first.",
        )

    existing = db.query(Membership).filter(
        Membership.firm_id == firm_id,
        Membership.user_id == target_user.id,
    ).first()

    if existing:
        raise HTTPException(
            status_code=409,
            detail="User is already a member of this firm",
        )

    new_membership = Membership(
        firm_id=firm_id,
        user_id=target_user.id,
        role=role,
    )

    db.add(new_membership)
    db.commit()

    return {
        "message": "Member added successfully",
        "user_id": target_user.id,
        "email": target_user.email,
        "role": role,
    }


@app.get("/firms/{firm_id}/members")
def list_firm_members(
    firm_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_firm_membership(firm_id, user, db)

    members = db.query(
        User.id,
        User.email,
        User.full_name,
        Membership.role,
    ).join(
        Membership,
        Membership.user_id == User.id,
    ).filter(
        Membership.firm_id == firm_id
    ).all()

    return [
        {
            "user_id": member.id,
            "email": member.email,
            "full_name": member.full_name,
            "role": member.role,
        }
        for member in members
    ]


# ---------------- DOCUMENT MANAGEMENT ----------------

@app.post(
    "/firms/{firm_id}/clients/{client_id}/documents",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    firm_id: int,
    client_id: int,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Check firm membership and client assignment.
    get_authorized_client(
        firm_id, client_id, user, db
    )

    original_filename = Path(
        file.filename or ""
    ).name.strip()

    if not original_filename:
        raise HTTPException(
            status_code=400,
            detail="A valid filename is required",
        )

    content = await file.read(25 * 1024 * 1024 + 1)

    try:
        mime_type = validate_file(
            original_filename,
            content,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    sha256 = hashlib.sha256(content).hexdigest()
    extension = Path(original_filename).suffix.lower()

    # Deduplicate only within the same client workspace.
    existing = db.query(Document).filter(
        Document.client_id == client_id,
        Document.sha256 == sha256,
    ).first()

    if existing:
        existing_job = db.query(ProcessingJob).filter(
            ProcessingJob.document_id == existing.id
        ).first()

        return {
            "message": "This document already exists in this workspace",
            "duplicate": True,
            "document": serialize_document(existing),
            "job_id": existing_job.id if existing_job else None,
        }

    # Save the file under a server-generated path.
    try:
        storage_path = save_file(
            firm_id=firm_id,
            client_id=client_id,
            sha256=sha256,
            extension=extension,
            content=content,
        )
    except OSError:
        raise HTTPException(
            status_code=500,
            detail="Unable to store the uploaded document",
        )

    document = Document(
        firm_id=firm_id,
        client_id=client_id,
        uploaded_by=user.id,
        filename=original_filename,
        sha256=sha256,
        mime_type=mime_type,
        size_bytes=len(content),
        storage_path=str(storage_path),
        status="Queued",
        extraction_status="Pending",
        indexing_status="Pending",
    )

    try:
        db.add(document)
        db.flush()

        job = ProcessingJob(
            document_id=document.id,
            status="Queued",
            attempts=0,
        )

        db.add(job)
        db.commit()
        db.refresh(document)
        db.refresh(job)

    except IntegrityError:
        db.rollback()

        # Handles a simultaneous duplicate upload.
        existing = db.query(Document).filter(
            Document.client_id == client_id,
            Document.sha256 == sha256,
        ).first()

        if existing:
            existing_job = db.query(ProcessingJob).filter(
                ProcessingJob.document_id == existing.id
            ).first()

            return {
                "message": "This document already exists in this workspace",
                "duplicate": True,
                "document": serialize_document(existing),
                "job_id": existing_job.id if existing_job else None,
            }

        raise HTTPException(
            status_code=409,
            detail="Could not register this document",
        )

    return {
        "message": "Document uploaded and queued successfully",
        "duplicate": False,
        "document": serialize_document(document),
        "job_id": job.id,
    }


@app.get(
    "/firms/{firm_id}/clients/{client_id}/documents",
    response_model=list[DocumentResponse],
)
def list_documents(
    firm_id: int,
    client_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_authorized_client(
        firm_id, client_id, user, db
    )

    return [
        serialize_document(document)
        for document in db.query(Document).filter(
            Document.firm_id == firm_id,
            Document.client_id == client_id,
        ).order_by(Document.id.desc()).all()
    ]


@app.get(
    "/firms/{firm_id}/clients/{client_id}/documents/{document_id}",
    response_model=DocumentResponse,
)
def get_document(
    firm_id: int,
    client_id: int,
    document_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_authorized_client(
        firm_id, client_id, user, db
    )

    document = db.query(Document).filter(
        Document.id == document_id,
        Document.firm_id == firm_id,
        Document.client_id == client_id,
    ).first()

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found",
        )

    return serialize_document(document)


# ---------------- SECURE DOCUMENT PAGE CITATIONS ----------------

@app.get(
    "/firms/{firm_id}/clients/{client_id}/documents/{document_id}/pages/{page_number}",
    response_model=DocumentPageResponse,
)
def get_document_page(
    firm_id: int,
    client_id: int,
    document_id: int,
    page_number: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Return extracted evidence for one page.

    Access is checked against the authenticated user's firm membership
    and client assignment. Page evidence is available once extraction
    succeeds, independently of the indexing status.
    """

    if page_number < 1:
        raise HTTPException(
            status_code=400,
            detail="Page numbers start at 1",
        )

    get_authorized_client(
        firm_id,
        client_id,
        user,
        db,
    )

    document = db.query(Document).filter(
        Document.id == document_id,
        Document.firm_id == firm_id,
        Document.client_id == client_id,
        Document.status == "Ready",
        Document.extraction_status == "Ready",
    ).first()

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Ready document not found",
        )

    page = db.query(DocumentPage).filter(
        DocumentPage.document_id == document.id,
        DocumentPage.page_number == page_number,
    ).first()

    if not page:
        raise HTTPException(
            status_code=404,
            detail="Page evidence not found",
        )

    return {
        "document_id": document.id,
        "filename": document.filename,
        "page_number": page.page_number,
        "extraction_method": page.extraction_method,
        "extracted_text": page.extracted_text,
        "blocks_json": page.blocks_json,
        "warnings": page.warnings,
        "created_at": (
            page.created_at.isoformat()
            if page.created_at else None
        ),
    }


# ---------------- SEMANTIC DOCUMENT SEARCH ----------------

@app.post(
    "/firms/{firm_id}/clients/{client_id}/search",
    response_model=SearchResponse,
)
def search_documents(
    firm_id: int,
    client_id: int,
    data: SearchRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # First verify that the user can access this workspace.
    get_authorized_client(
        firm_id,
        client_id,
        user,
        db,
    )

    try:
        results = search_workspace(
            db=db,
            firm_id=firm_id,
            client_id=client_id,
            query=data.query,
            top_k=data.top_k,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    
    enriched_results = []

    for result in results:
        citation_endpoint = (
            f"/firms/{firm_id}/clients/{client_id}"
            f"/documents/{result['document_id']}"
            f"/pages/{result['page_number']}"
        )

        enriched_results.append({
            **result,
            "citation": {
                "document_id": result["document_id"],
                "filename": result["filename"],
                "page_number": result["page_number"],
                "evidence_excerpt": result["content"],
                "endpoint": citation_endpoint,
            },
        })

    return {
        "query": data.query,
        "result_count": len(enriched_results),
        "results": enriched_results,
    }



# ---------------- STRUCTURED INVOICE EXTRACTION ----------------

@app.get(
    "/firms/{firm_id}/clients/{client_id}/documents/{document_id}/invoice",
    response_model=InvoiceExtractionResponse,
)
def get_invoice_extraction(
    firm_id: int,
    client_id: int,
    document_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return extracted invoice fields and their page-level evidence."""
    get_authorized_client(firm_id, client_id, user, db)

    document = db.query(Document).filter(
        Document.id == document_id,
        Document.firm_id == firm_id,
        Document.client_id == client_id,
        Document.extraction_status == "Ready",
    ).first()
    if not document:
        raise HTTPException(status_code=404, detail="Extracted document not found")

    record = db.query(InvoiceExtraction).filter(
        InvoiceExtraction.document_id == document.id
    ).first()
    if not record:
        raise HTTPException(status_code=404, detail="Invoice extraction is not available")

    payload = json.loads(record.data_json)
    return {
        "document_id": document.id,
        "filename": document.filename,
        "extraction_status": document.extraction_status,
        **payload,
    }
