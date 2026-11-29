"""Send a plain-text summary of the current largest fictional savings target."""

import smtplib
import ssl
from decimal import Decimal
from email.errors import MessageError
from email.headerregistry import Address
from email.message import EmailMessage

from app.core.config import (
    EMAIL_FROM,
    EMAIL_SMTP_HOST,
    EMAIL_SMTP_PASSWORD,
    EMAIL_SMTP_PORT,
    EMAIL_SMTP_USERNAME,
    EMAIL_TO,
)
from app.services.test_record_service import parse_demo_target
from app.services.test_record_tool import list_test_records_for_tool


class SavingsTargetDataError(Exception):
    """The saved demo records cannot provide a reliable winner."""


class EmailConfigurationError(Exception):
    """The backend email settings are incomplete or invalid."""


def send_largest_savings_target() -> tuple[list[str], Decimal]:
    """Read current demo values and submit the result to the configured inbox."""
    if not all((EMAIL_SMTP_HOST, EMAIL_SMTP_USERNAME, EMAIL_SMTP_PASSWORD, EMAIL_FROM, EMAIL_TO)):
        raise EmailConfigurationError("Configure the email settings in backend/.env and restart FastAPI.")

    try:
        port = int(EMAIL_SMTP_PORT)
        if not 1 <= port <= 65535:
            raise ValueError("Port out of range")
        sender = Address(addr_spec=EMAIL_FROM)
        recipient = Address(addr_spec=EMAIL_TO)
    except (ValueError, MessageError) as exc:
        raise EmailConfigurationError("Check EMAIL_SMTP_PORT, EMAIL_FROM and EMAIL_TO in backend/.env.") from exc

    snapshot = list_test_records_for_tool()
    if snapshot["truncated"] or not snapshot["records"]:
        raise SavingsTargetDataError("Check the Test table for the seeded fictional savings targets.")

    targets = [parse_demo_target(description) for description in snapshot["records"]]
    largest = max(amount for _, amount in targets)
    clients = sorted({client for client, amount in targets if amount == largest})

    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = "Financial Advisor AI Lab: Largest demo savings target"
    lines = [f"{client} has a savings target of AUD ${largest:,.2f}." for client in clients]
    message.set_content("Largest saved savings target in the fictional demo data:\n\n" + "\n".join(lines))

    connection = smtplib.SMTP_SSL(EMAIL_SMTP_HOST, port, timeout=15, context=ssl.create_default_context())
    try:
        connection.login(EMAIL_SMTP_USERNAME, EMAIL_SMTP_PASSWORD)
        connection.send_message(message)
    finally:
        connection.close()

    return clients, largest
