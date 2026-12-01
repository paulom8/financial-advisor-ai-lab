"""Connect the local browser to Google and keep access tokens on the backend."""

from asyncio import Lock
from base64 import urlsafe_b64encode
from dataclasses import dataclass, field
from hashlib import sha256
from secrets import token_urlsafe
from time import monotonic

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from app.services import google_workspace as google


router = APIRouter(prefix="/api/google", tags=["Google workspace"])
SESSION_COOKIE = "lab_google_session"
STATE_COOKIE = "lab_google_state"


@dataclass
class GoogleSession:
    token: str
    expires: float
    can_read_mail: bool = False
    proposals: dict[str, dict] = field(default_factory=dict)
    approval_lock: Lock = field(default_factory=Lock)
    enquiry_results: dict[str, str] = field(default_factory=dict)


sessions: dict[str, GoogleSession] = {}
pending: dict[str, tuple[str, float, bool]] = {}


def google_session(request: Request) -> GoogleSession | None:
    key = request.cookies.get(SESSION_COOKIE, "")
    session = sessions.get(key)
    if session and session.expires <= monotonic():
        sessions.pop(key, None)
        return None
    return session


@router.get("/connection")
def connection(request: Request) -> dict:
    session = google_session(request)
    return {"configured": google.configured(), "connected": session is not None,
            "can_read_mail": bool(session and session.can_read_mail)}


@router.get("/connect")
def connect(mail_replies: bool = False) -> RedirectResponse:
    if not google.configured():
        raise HTTPException(503, "Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend/.env and restart FastAPI.")
    now = monotonic()
    for key, (_, expires, _) in list(pending.items()):
        if now >= expires:
            pending.pop(key, None)
    state, verifier = token_urlsafe(32), token_urlsafe(64)
    pending[state] = (verifier, now + 600, mail_replies)
    challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip("=")
    response = RedirectResponse(google.authorization_url(state, challenge, mail_replies=mail_replies))
    response.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True, samesite="lax")
    return response


@router.get("/google-callback")
async def google_callback(request: Request, state: str = "", code: str = "") -> RedirectResponse:
    redirect = RedirectResponse(f"{google.FRONTEND_URL}?google=failed")
    redirect.delete_cookie(STATE_COOKIE)
    if not state or request.cookies.get(STATE_COOKIE) != state:
        return redirect
    verifier, expires, mail_replies = pending.pop(state, ("", 0, False))
    frontend_url = google.FRONTEND_URL if not mail_replies else "http://localhost:5173/gmail-enquiries"
    redirect.headers["location"] = f"{frontend_url}?google=failed"
    if not code or monotonic() >= expires:
        return redirect

    try:
        payload = await google.exchange_code(code, verifier)
    except HTTPException:
        return redirect
    if not payload or not payload.get("access_token"):
        return redirect
    granted = set(payload.get("scope", "").split())
    if not set(google.SCOPES).issubset(granted) or (mail_replies and google.GMAIL_READ_SCOPE not in granted):
        return redirect

    lifetime = int(payload.get("expires_in", 3600))
    now = monotonic()
    for key, session in list(sessions.items()):
        if now >= session.expires or key == request.cookies.get(SESSION_COOKIE):
            sessions.pop(key, None)
    session_key = token_urlsafe(32)
    sessions[session_key] = GoogleSession(payload["access_token"], now + lifetime, google.GMAIL_READ_SCOPE in granted)
    redirect.headers["location"] = frontend_url
    redirect.set_cookie(SESSION_COOKIE, session_key, max_age=lifetime, httponly=True, samesite="lax")
    return redirect
