"""Google API calls for the local Gmail draft and Calendar experiment."""

import os
from base64 import urlsafe_b64encode
from datetime import date, datetime, time
from email.errors import MessageError
from email.headerregistry import Address
from email.message import EmailMessage
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx
from fastapi import HTTPException


SCOPES = (
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/calendar.events.freebusy",
    "https://www.googleapis.com/auth/calendar.events.owned",
)
GMAIL_READ_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me"
GOOGLE_TIMEOUT = 12
CALENDAR_API = "https://www.googleapis.com/calendar/v3"
EVENTS_URL = f"{CALENDAR_API}/calendars/primary/events"
FRONTEND_URL = "http://localhost:5173/client-follow-up"
TIMEZONE = "Australia/Sydney"
REDIRECT_URI = "http://localhost:8000/api/google/google-callback"


def configured() -> bool:
    return bool(os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET"))


def authorization_url(state: str, challenge: str, *, mail_replies: bool = False) -> str:
    scopes = (*SCOPES, GMAIL_READ_SCOPE) if mail_replies else SCOPES
    parameters = {
        "client_id": os.environ["GOOGLE_CLIENT_ID"],
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(scopes),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account consent",
    }
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(parameters)


async def exchange_code(code: str, verifier: str) -> dict:
    return await google_request(
        "POST", "https://oauth2.googleapis.com/token",
        data={
            "client_id": os.environ["GOOGLE_CLIENT_ID"],
            "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
            "code": code,
            "code_verifier": verifier,
            "redirect_uri": REDIRECT_URI,
            "grant_type": "authorization_code",
        },
    )


async def google_request(method: str, url: str, token: str = "", *, allow_status: int = 0, **kwargs) -> dict | None:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        async with httpx.AsyncClient(timeout=GOOGLE_TIMEOUT) as client:
            response = await client.request(method, url, headers=headers, **kwargs)
    except httpx.RequestError as exc:
        raise HTTPException(502, "Could not reach Google. Check the result in Google before retrying.") from exc
    if response.status_code == allow_status:
        return None
    if response.status_code == 401:
        raise HTTPException(401, "Your Google connection expired. Reconnect your Google account.")
    if response.status_code == 403:
        raise HTTPException(403, "Google declined access. Check the enabled APIs and reconnect with the requested permissions.")
    if not response.is_success:
        raise HTTPException(502, f"Google could not complete the request (HTTP {response.status_code}).")
    try:
        return response.json()
    except ValueError as exc:
        raise HTTPException(502, "Google returned an unreadable result.") from exc


async def save_gmail_draft(token: str, recipient: str, subject: str, body: str) -> str:
    if not recipient:
        raise HTTPException(409, "Set EMAIL_TO in backend/.env to use as the draft recipient.")
    message = EmailMessage()
    try:
        message["To"] = Address(addr_spec=recipient)
        message["Subject"] = subject
    except (ValueError, MessageError) as exc:
        raise HTTPException(422, "The draft has an invalid recipient or subject.") from exc
    message.set_content(body)
    return await create_gmail_draft(token, message)


async def create_gmail_draft(token: str, message: EmailMessage, *, thread_id: str | None = None) -> str:
    draft_message = {"raw": urlsafe_b64encode(message.as_bytes()).decode("ascii")}
    if thread_id:
        draft_message["threadId"] = thread_id
    result = await google_request(
        "POST", f"{GMAIL_API}/drafts", token, json={"message": draft_message},
    )
    if not result or not result.get("id"):
        raise HTTPException(502, "Gmail did not confirm the draft. Check Drafts before retrying.")
    return result["id"]


def sydney_time(day: date, clock: str) -> datetime:
    return datetime.combine(day, time.fromisoformat(clock), ZoneInfo(TIMEZONE))


async def available_slots(token: str, day: date, slots: list[dict]) -> list[dict]:
    response = await google_request(
        "POST", f"{CALENDAR_API}/freeBusy", token,
        json={
            "timeMin": sydney_time(day, slots[0]["start"]).isoformat(),
            "timeMax": sydney_time(day, slots[-1]["end"]).isoformat(),
            "timeZone": TIMEZONE,
            "items": [{"id": "primary"}],
        },
    )
    calendars = response.get("calendars", {})
    primary = next(iter(calendars.values()), {})
    if primary.get("errors") or "busy" not in primary:
        raise HTTPException(502, "Google Calendar did not return availability for the primary calendar.")
    busy = [(datetime.fromisoformat(item["start"]), datetime.fromisoformat(item["end"])) for item in primary["busy"]]
    return [
        slot for slot in slots
        if not any(sydney_time(day, slot["start"]) < end and sydney_time(day, slot["end"]) > start for start, end in busy)
    ]


async def get_event(token: str, event_id: str) -> dict | None:
    result = await google_request("GET", f"{EVENTS_URL}/{event_id}", token, allow_status=404)
    return result if result and result.get("status") != "cancelled" else None


async def insert_event(token: str, identifier: str, day: date, appointment: dict) -> dict:
    slot = appointment["slot"]
    result = await google_request(
        "POST", EVENTS_URL, token, allow_status=409,
        json={
            "id": identifier,
            "summary": f"Client follow-up demo — {appointment['client']}",
            "visibility": "private",
            "start": {"dateTime": sydney_time(day, slot["start"]).isoformat(), "timeZone": TIMEZONE},
            "end": {"dateTime": sydney_time(day, slot["end"]).isoformat(), "timeZone": TIMEZONE},
        },
    )
    if result is None:
        result = await get_event(token, identifier)
    if not result:
        raise HTTPException(502, "Google Calendar did not confirm the event.")
    return {"client": appointment["client"], "link": result.get("htmlLink", "")}
