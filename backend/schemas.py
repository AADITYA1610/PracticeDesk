
from pydantic import BaseModel, Field, ConfigDict


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    firm_name: str = Field(min_length=2, max_length=200)


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str
    is_active: bool


class ClientCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)


class ClientResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    firm_id: int
    name: str


class AssignmentRequest(BaseModel):
    user_id: int


class MemberCreateRequest(BaseModel):
    email: str
    role: str = "accountant"


class MemberResponse(BaseModel):
    user_id: int
    email: str
    full_name: str
    role: str


class DocumentResponse(BaseModel):
    id: int
    firm_id: int
    client_id: int
    filename: str
    mime_type: str
    size_bytes: int
    status: str
    extraction_status: str
    indexing_status: str
    created_at: str


class DocumentUploadResponse(BaseModel):
    message: str
    duplicate: bool
    document: DocumentResponse
    job_id: int | None = None


class SearchRequest(BaseModel):
    query: str = Field(min_length=3, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=10)


class CitationReference(BaseModel):
    document_id: int
    filename: str
    page_number: int
    evidence_excerpt: str
    endpoint: str


class SearchResult(BaseModel):
    document_id: int
    filename: str
    chunk_id: int
    page_number: int
    content: str
    similarity: float
    vector_similarity: float
    keyword_score: float
    citation: CitationReference


class SearchResponse(BaseModel):
    query: str
    result_count: int
    results: list[SearchResult]


class DocumentPageResponse(BaseModel):
    document_id: int
    filename: str
    page_number: int
    extraction_method: str | None = None
    extracted_text: str
    blocks_json: str | None = None
    warnings: str | None = None
    created_at: str | None = None


class InvoiceExtractionResponse(BaseModel):
    document_id: int
    filename: str
    extraction_status: str
    vendor: dict
    invoice_number: dict
    invoice_date: dict
    currency: dict
    total_amount: dict
    line_items: list[dict]
    flags: list[dict]
    summary: dict


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    mode: str = "create"
    firm_name: str | None = Field(default=None, min_length=2, max_length=200)
    invitation_code: str | None = Field(default=None, min_length=20, max_length=200)


class InvitationCreateRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    role: str = "accountant"
