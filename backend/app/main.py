"""FastAPI application entry point."""

from contextlib import asynccontextmanager, nullcontext
from importlib.util import find_spec

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from openai import AsyncOpenAI

from app.api.routes.automation import router as automation_router
from app.api.routes.client_follow_up import router as client_follow_up_router
from app.api.routes.documents import router as documents_router
from app.api.routes.evaluation import router as evaluation_router
from app.api.routes.gmail_enquiries import router as gmail_enquiries_router
from app.api.routes.google_workspace import router as google_workspace_router
from app.api.routes.questions import router as questions_router
from app.api.routes.test_records import router as test_records_router
from app.core.config import OPENAI_API_KEY
from app.db.session import SessionLocal, engine
from app.services.test_record_service import initialize_test_table


# Keep the rest of the lab available in environments set up before the MCP experiment.
if find_spec("mcp") is not None:
    from app import mcp_savings
else:
    mcp_savings = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize the demo database and share the HTTP client across requests."""
    client = None
    try:
        with SessionLocal.begin() as db:
            initialize_test_table(db)
        if OPENAI_API_KEY:
            client = AsyncOpenAI(api_key=OPENAI_API_KEY, timeout=30.0, max_retries=0)
        mcp_lifespan = mcp_savings.server.session_manager.run() if mcp_savings else nullcontext()
        async with mcp_lifespan:
            yield {"openai_client": client}
    finally:
        if client is not None:
            await client.close()
        engine.dispose()


app = FastAPI(title="Financial Advisor AI Lab", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(test_records_router)
app.include_router(questions_router)
app.include_router(evaluation_router)
app.include_router(documents_router)
app.include_router(automation_router)
app.include_router(client_follow_up_router)
app.include_router(google_workspace_router)
app.include_router(gmail_enquiries_router)
if mcp_savings:
    app.mount("/mcp", mcp_savings.http_app)
