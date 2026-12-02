"""FastAPI application entrypoint for Bid Base."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.audit import router as audit_router
from app.api.v1.auth import router as auth_router
from app.api.v1.company import router as company_router
from app.api.v1.ingestion import router as ingestion_router
from app.api.v1.kg import router as kg_router
from app.api.v1.matching import router as matching_router
from app.api.v1.onboarding import router as onboarding_router
from app.api.v1.opportunities import router as opportunities_router
from app.api.v1.post_submission import router as post_submission_router
from app.api.v1.proposals import router as proposals_router
from app.api.v1.pursuits import router as pursuits_router
from app.api.v1.solution_prep import router as solution_prep_router
from app.core.config import get_settings
from app.core.telemetry import setup_telemetry

settings = get_settings()

app = FastAPI(
    title="Bid Base API",
    version="0.1.0",
    description="Supplier-side governed agentic procurement intelligence platform.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3005",
        "http://127.0.0.1:3005",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _health_payload() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "bidbase-backend",
        "version": "0.1.0",
    }


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    """Root healthcheck endpoint."""
    return _health_payload()


@app.get(f"{settings.API_V1_PREFIX}/health", tags=["health"])
async def health_v1() -> dict[str, str]:
    """Versioned API healthcheck endpoint."""
    return _health_payload()


app.include_router(auth_router, prefix=settings.API_V1_PREFIX)
app.include_router(company_router, prefix=settings.API_V1_PREFIX)
app.include_router(onboarding_router, prefix=settings.API_V1_PREFIX)
app.include_router(kg_router, prefix=settings.API_V1_PREFIX)
app.include_router(audit_router, prefix=settings.API_V1_PREFIX)
app.include_router(ingestion_router, prefix=settings.API_V1_PREFIX)
app.include_router(opportunities_router, prefix=settings.API_V1_PREFIX)
app.include_router(matching_router, prefix=settings.API_V1_PREFIX)
app.include_router(pursuits_router, prefix=settings.API_V1_PREFIX)
app.include_router(solution_prep_router, prefix=settings.API_V1_PREFIX)
app.include_router(proposals_router, prefix=settings.API_V1_PREFIX)
app.include_router(post_submission_router, prefix=settings.API_V1_PREFIX)

setup_telemetry(app)
