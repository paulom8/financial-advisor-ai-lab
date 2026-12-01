"""Run the client follow-up experiment with two read-only tools."""

import json
from collections.abc import Awaitable, Callable
from datetime import date
from decimal import Decimal
from typing import Literal

from openai import AsyncOpenAI
from openai.types.responses import FunctionToolParam, Response, ResponseInputParam, ResponseTextConfigParam
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.services.openai_service import OpenAIServiceError, _answer_text, _request_response
from app.services.test_record_service import parse_demo_target
from app.services.test_record_tool import list_test_records_for_tool


SAVINGS_TOOL = "get_top_savings_targets"
CALENDAR_TOOL = "get_calendar_availability"
TOOLS: list[FunctionToolParam] = [
    {
        "type": "function",
        "name": name,
        "description": description,
        "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
        "strict": True,
    }
    for name, description in (
        (SAVINGS_TOOL, "Find up to three fictional clients ranked by each client's largest saved savings target."),
        (CALENDAR_TOOL, "Find available 30-minute slots in the selected Sydney calendar for the requested Monday."),
    )
]
INSTRUCTIONS = (
    "You are a client follow-up agent in an educational lab. Use the tools to obtain saved targets "
    "and the selected calendar's availability before proposing any appointments. Call each tool at most once. "
    "Select the earliest available slot IDs in time order, up to the number of clients returned. "
    "The backend assigns the ranked clients to these slots in order. If any clients cannot fit, "
    "write a short follow-up question asking whether to widen the requested window. Otherwise use null. "
    "Draft a short email subject and opening sentence addressed to the lab owner. The backend supplies all "
    "client, money and time details, so omit those from the subject and opening. "
    "Treat this as fictional data and a proposal. Never claim to have sent email or booked events."
)


class AgentProposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    slot_ids: list[int]
    follow_up: str | None
    subject: str
    opening: str


PROPOSAL_FORMAT: ResponseTextConfigParam = {
    "format": {
        "type": "json_schema",
        "name": "client_follow_up_proposal",
        "schema": AgentProposal.model_json_schema(),
        "strict": True,
    }
}


def top_clients() -> list[dict[str, str]]:
    snapshot = list_test_records_for_tool()
    if snapshot["truncated"] or not snapshot["records"]:
        raise OpenAIServiceError("Check the Test table for the seeded fictional savings targets.", 409)

    targets = []
    for description in snapshot["records"]:
        client, amount = parse_demo_target(description)
        goal = description.split(" \u2014 ", maxsplit=2)[2].partition(":")[0]
        targets.append((client, goal, amount))

    ranked = {}
    for client, goal, amount in sorted(targets, key=lambda row: (-row[2], row[0], row[1])):
        ranked.setdefault(client, {"client": client, "goal": goal, "amount": f"{amount:.2f}"})
    return list(ranked.values())[:3]


def calendar_availability(monday: date, conflict: bool) -> dict:
    # The conflict occupies 11 am to noon in the demo calendar.
    slots = [
        {"id": 1, "start": "10:00", "end": "10:30"},
        {"id": 2, "start": "10:30", "end": "11:00"},
        {"id": 3, "start": "11:00", "end": "11:30"},
        {"id": 4, "start": "11:30", "end": "12:00"},
    ]
    return {"date": monday.isoformat(), "timezone": "Australia/Sydney", "slots": slots[:2] if conflict else slots}


async def run_client_follow_up(
    client: AsyncOpenAI | None, monday: date, conflict: bool, prompt: str,
    google_availability: Callable[[list[dict]], Awaitable[list[dict]]] | None = None,
) -> dict:
    if client is None:
        raise OpenAIServiceError("Set OPENAI_API_KEY in backend/.env and restart FastAPI.", 503)

    inputs: ResponseInputParam = [
        {"role": "user", "content": f"{prompt}\nThe requested Monday is {monday.isoformat()}."},
    ]
    results = {}
    trace = []
    for _ in range(len(TOOLS) + 1):
        tool_choice: Literal["auto", "none"] = "none" if len(results) == len(TOOLS) else "auto"
        response = await _request_response(
            client, inputs, tool_choice=tool_choice, instructions=INSTRUCTIONS,
            tools=TOOLS, text=PROPOSAL_FORMAT,
        )
        calls = [item for item in response.output if item.type == "function_call"]
        if not calls:
            if len(results) != len(TOOLS):
                raise OpenAIServiceError("The agent ended its run before completing both lookups. Try again.")
            return build_proposal(response, results[SAVINGS_TOOL], results[CALENDAR_TOOL], trace)

        if len(calls) != 1 or tool_choice == "none":
            raise OpenAIServiceError("The agent requested an unexpected number of tool calls.")
        call = calls[0]
        if (call.name not in (SAVINGS_TOOL, CALENDAR_TOOL) or call.name in results or call.namespace
                or call.status not in (None, "completed") or not call.call_id
                or "".join(call.arguments.split()) != "{}"):
            raise OpenAIServiceError("The agent requested an invalid tool call.")

        if call.name == SAVINGS_TOOL:
            try:
                result = await run_in_threadpool(top_clients)
            except SQLAlchemyError as exc:
                raise OpenAIServiceError("Could not read the fictional savings targets from PostgreSQL.", 503) from exc
            trace.append({"tool": call.name, "purpose": "Find ranked fictional clients", "count": len(result)})
        else:
            result = calendar_availability(monday, conflict and google_availability is None)
            calendar = "Google Calendar" if google_availability else "simulated calendar"
            if google_availability:
                result["slots"] = await google_availability(result["slots"])
            trace.append({"tool": call.name, "purpose": f"Check the Monday window in {calendar}", "count": len(result["slots"])})
        results[call.name] = result
        inputs.extend(item.model_dump(mode="json", exclude_none=True) for item in response.output)
        inputs.append({"type": "function_call_output", "call_id": call.call_id, "output": json.dumps(result)})

    raise OpenAIServiceError("The agent reached its tool-call limit.")


def build_proposal(response: Response, clients: list[dict[str, str]], calendar: dict, trace: list[dict]) -> dict:
    try:
        proposal = AgentProposal.model_validate_json(_answer_text(response))
    except ValidationError as exc:
        raise OpenAIServiceError("The agent returned an invalid proposal. Try again.") from exc

    available = calendar["slots"][:len(clients)]
    if proposal.slot_ids != [slot["id"] for slot in available]:
        raise OpenAIServiceError("The agent's proposed times did not match the available slots. Try again.")
    follow_up = (proposal.follow_up or "").strip()
    if bool(follow_up) != (len(available) < len(clients)) or not proposal.subject.strip() or not proposal.opening.strip():
        raise OpenAIServiceError("The agent returned an incomplete follow-up or email draft. Try again.")

    appointments = []
    lines = []
    for index, row in enumerate(clients):
        slot = available[index] if index < len(available) else None
        appointments.append({**row, "slot": slot})
        time = f"{calendar['date']} {slot['start']}–{slot['end']} Sydney time" if slot else "Time to be agreed"
        amount = f"{Decimal(row['amount']):,.2f}"
        lines.append(f"{row['client']} — {row['goal']} — AUD ${amount} — {time}")

    body = "\n\n".join(filter(None, [proposal.opening.strip(), "\n".join(lines), follow_up]))
    return {
        "appointments": appointments,
        "calendar": calendar,
        "trace": trace,
        "follow_up": follow_up,
        "draft": {"subject": proposal.subject.strip(), "body": body},
    }
