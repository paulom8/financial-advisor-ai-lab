"""Check the opted-in Gmail enquiry label from the lab page."""

from fastapi import APIRouter, HTTPException, Request

from app.api.routes.google_workspace import google_session
from app.services.gmail_enquiries import scan_enquiries
from app.services.openai_service import OpenAIServiceError


router = APIRouter(prefix="/api/gmail-enquiries", tags=["Gmail enquiries"])


@router.post("/check")
async def check_gmail_enquiries(request: Request) -> dict:
    if request.headers.get("origin") not in {"http://localhost:5173", "http://127.0.0.1:5173"}:
        raise HTTPException(403, "Check Gmail enquiries from the lab page.")
    session = google_session(request)
    if not session or not session.can_read_mail:
        raise HTTPException(401, "Connect Gmail with permission to read enquiries.")
    try:
        return await scan_enquiries(session.token, request.state.openai_client, session.enquiry_results)
    except OpenAIServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
