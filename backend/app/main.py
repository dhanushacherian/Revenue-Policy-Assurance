import os
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv

# Load backend/.env before importing workflow services.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from app.data.seed_leads import get_seed_leads
from app.models.schemas import (
    LeadRecord,
    WorkflowRequest,
    WorkflowResponse,
)
from app.services.workflow_service import LeadWorkflowService
from app.services.audit_service import audit_service
from app.api.access import router as access_router
from app.core.config import get_settings


app = FastAPI(
    title="AA007 - Lead Follow-up Prioritization Intelligence",
    description="Deterministic agentic AI MVP for lead follow-up prioritization.",
    version="0.1.0",
)


@app.middleware("http")
async def request_correlation_middleware(request: Request, call_next):
    """Assign a server-generated correlation ID to every request."""
    correlation_id = str(uuid4())
    request.state.correlation_id = correlation_id

    response = await call_next(request)
    response.headers["X-Request-ID"] = correlation_id
    return response

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://127.0.0.1:5173,http://127.0.0.1:5174,http://localhost:5173,http://localhost:5174"
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

workflow_service = LeadWorkflowService()
app.include_router(access_router)


def require_local_demo_mode() -> None:
    """Keep unscoped synthetic demo routes unavailable in shared mode."""
    if get_settings().app_env != "local":
        raise HTTPException(status_code=404, detail="Not found")


@app.get("/")
def root():
    return {
        "project": "AA007 - Lead Follow-up Prioritization Intelligence",
        "status": "running",
        "message": "Welcome to the AA007 API",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "AA007 Backend",
    }


@app.get("/leads", response_model=list[LeadRecord])
def list_leads(_: None = Depends(require_local_demo_mode)):
    """Return the seeded sample leads."""
    return get_seed_leads()


@app.post("/workflow/run", response_model=WorkflowResponse)
def run_lead_workflow(request: WorkflowRequest, _: None = Depends(require_local_demo_mode)):
    """Execute all five agents and return the lead decision."""
    return workflow_service.run(request)


@app.get("/audit/{audit_reference}")
def get_audit_record(audit_reference: str, _: None = Depends(require_local_demo_mode)):
    """Retrieve an actual stored workflow audit record."""
    record = audit_service.get_audit_record(audit_reference)

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Audit record not found.",
        )

    return record
