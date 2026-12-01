"""Prepare and approve local client follow-up proposals."""

from datetime import date
from hashlib import sha256
from secrets import token_urlsafe

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from app.api.routes.google_workspace import GoogleSession, google_session
from app.core.config import EMAIL_TO
from app.services import google_workspace as google
from app.services.client_follow_up import run_client_follow_up
from app.services.openai_service import OpenAIServiceError


router = APIRouter(prefix="/api/client-follow-up", tags=["client follow-up"])


class FollowUpRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=700)
    monday: date
    conflict: bool
    use_google: bool = False

    @field_validator("monday")
    @classmethod
    def validate_monday(cls, value: date) -> date:
        if value.weekday() != 0:
            raise ValueError("Choose a Monday for the calendar window.")
        return value


@router.post("")
async def prepare_follow_up(payload: FollowUpRequest, request: Request) -> dict:
    session = google_session(request)
    if payload.use_google and not session:
        raise HTTPException(401, "Connect Google before checking your real calendar.")

    async def lookup(slots: list[dict]) -> list[dict]:
        return await google.available_slots(session.token, payload.monday, slots)

    try:
        proposal = await run_client_follow_up(
            request.state.openai_client, payload.monday, payload.conflict, payload.prompt,
            lookup if payload.use_google else None,
        )
    except OpenAIServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    if payload.use_google and session:
        approval_id = token_urlsafe(24)
        if len(session.proposals) >= 20:
            session.proposals.pop(next(iter(session.proposals)))
        session.proposals[approval_id] = {"proposal": proposal, "events": {}}
        return {**proposal, "approval_id": approval_id}
    return proposal


class ApprovalRequest(BaseModel):
    approval_id: str = Field(min_length=1, max_length=64)


def approved_proposal(payload: ApprovalRequest, request: Request) -> tuple[GoogleSession, dict]:
    if request.headers.get("origin") not in {"http://localhost:5173", "http://127.0.0.1:5173"}:
        raise HTTPException(403, "Approve proposals from the lab page.")
    session = google_session(request)
    if not session:
        raise HTTPException(401, "Reconnect Google and run the agent again.")
    record = session.proposals.get(payload.approval_id)
    if not record:
        raise HTTPException(404, "This proposal expired. Run the agent again before approving.")
    return session, record


@router.post("/gmail-draft")
async def create_gmail_draft(payload: ApprovalRequest, request: Request) -> dict:
    session, record = approved_proposal(payload, request)
    async with session.approval_lock:
        if "draft_id" not in record:
            draft = record["proposal"]["draft"]
            record["draft_id"] = await google.save_gmail_draft(session.token, EMAIL_TO, draft["subject"], draft["body"])
        return {"draft_id": record["draft_id"]}


@router.post("/calendar-events")
async def create_calendar_events(payload: ApprovalRequest, request: Request) -> dict:
    session, record = approved_proposal(payload, request)
    proposal = record["proposal"]
    day = date.fromisoformat(proposal["calendar"]["date"])
    appointments = [item for item in proposal["appointments"] if item["slot"]]
    if not appointments:
        raise HTTPException(409, "This proposal has no available appointments to add.")

    async with session.approval_lock:
        events = record["events"]
        remaining = []
        for appointment in appointments:
            client, slot = appointment["client"], appointment["slot"]
            identifier = sha256(f"lab-client-follow-up:{day}:{slot['start']}:{client}".encode()).hexdigest()
            if identifier in events:
                continue
            existing = await google.get_event(session.token, identifier)
            if existing:
                events[identifier] = {"client": client, "link": existing.get("htmlLink", "")}
            else:
                remaining.append((identifier, appointment))

        if remaining:
            proposed_slots = [appointment["slot"] for _, appointment in remaining]
            free_slots = await google.available_slots(session.token, day, proposed_slots)
            if free_slots != proposed_slots:
                raise HTTPException(409, "Your calendar changed. Check the events already added and run the agent again for new times.")
            for identifier, appointment in remaining:
                try:
                    events[identifier] = await google.insert_event(session.token, identifier, day, appointment)
                except HTTPException as exc:
                    raise HTTPException(exc.status_code, f"Google Calendar confirmed {len(events)} of {len(appointments)} events. {exc.detail}") from exc

        return {"events": list(events.values())}
