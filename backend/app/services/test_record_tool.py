"""Read-only, bounded database access for fictional savings tools."""

from decimal import Decimal
from typing import TypedDict

from app.db.session import SessionLocal
from app.repositories.test_record_repository import TestRecordRepository
from app.services.test_record_service import SYNTHETIC_SAVINGS_PATTERN, parse_demo_target


MAX_TOOL_RECORDS = 50


class TestRecordToolResult(TypedDict):
    limit: int
    truncated: bool
    records: list[str]


class SavingsTargetDataError(Exception):
    """The saved demo records cannot provide a reliable winner."""


def list_test_records_for_tool() -> TestRecordToolResult:
    """Return approved demo clients and goals with their saved numeric targets."""
    with SessionLocal() as db:
        candidates = TestRecordRepository(db).list_descriptions_matching(
            SYNTHETIC_SAVINGS_PATTERN.pattern, limit=MAX_TOOL_RECORDS + 1
        )

    # Check the full text again at the boundary before sending it to the provider.
    descriptions = [text for text in candidates if SYNTHETIC_SAVINGS_PATTERN.fullmatch(text)]
    return {
        "limit": MAX_TOOL_RECORDS,
        "truncated": len(descriptions) > MAX_TOOL_RECORDS,
        "records": descriptions[:MAX_TOOL_RECORDS],
    }


def find_largest_savings_target() -> tuple[list[str], Decimal]:
    """Read current fictional targets and return the maximum and all clients tied at it."""
    snapshot = list_test_records_for_tool()
    if snapshot["truncated"] or not snapshot["records"]:
        raise SavingsTargetDataError("Check the Test table for the seeded fictional savings targets.")

    targets = [parse_demo_target(description) for description in snapshot["records"]]
    largest = max(amount for _, amount in targets)
    clients = sorted({client for client, amount in targets if amount == largest})
    return clients, largest
