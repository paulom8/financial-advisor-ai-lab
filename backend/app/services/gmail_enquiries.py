"""Draft grounded replies to labelled Gmail messages for the lab demo."""

import re
from asyncio import Lock
from base64 import b64decode
from email.errors import MessageError
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import getaddresses
from hashlib import sha256
from urllib.parse import quote

from fastapi import HTTPException

from app.services import document_rag, google_workspace as google


LABEL_NAME = "Lab enquiry"
MESSAGE_ID = re.compile(r"<[^<>\s@]+@[^<>\s@]+>")
DRAFT_DOMAIN = "financial-advisor-ai-lab.invalid"
QUOTED_REPLY = re.compile(
    r"^On .{1,500} wrote:[ \t]*\r?$"
    r"|^-----Original Message-----[ \t]*\r?$"
    r"|^[ \t]*From:[^\r\n]*\r?\n(?:[ \t]*\r?\n)*"
    r"[ \t]*(?:Sent|Date):[^\r\n]*\r?\n(?:[ \t]*\r?\n)*[ \t]*(?:To|Subject):",
    re.IGNORECASE | re.MULTILINE,
)
scan_lock = Lock()


def plain_text(part: dict) -> str:
    if part.get("filename"):
        return ""
    if part.get("mimeType") == "text/plain":
        data = part.get("body", {}).get("data", "")
        if not data or len(data) > 32_000:
            return ""
        try:
            return b64decode(data + "=" * (-len(data) % 4), altchars=b"-_", validate=True).decode("utf-8-sig", errors="replace")
        except ValueError:
            return ""
    if part.get("mimeType", "").startswith("multipart/"):
        for child in part.get("parts", []):
            text = plain_text(child)
            if text:
                return text
    return ""


def prepare_reply(payload: dict, reply_id: str) -> tuple[EmailMessage, str] | None:
    headers = {item["name"].lower(): item["value"] for item in payload.get("headers", [])}
    original_id = headers.get("message-id", "").strip()
    if not MESSAGE_ID.fullmatch(original_id) or original_id.endswith(f"@{DRAFT_DOMAIN}>"):
        return None

    text = plain_text(payload)
    text = QUOTED_REPLY.split(text, maxsplit=1)[0]
    question = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith(">")).strip()
    if not question or len(question) > 4_000:
        return None

    try:
        recipients = getaddresses([headers.get("reply-to") or headers.get("from", "")])
        if len(recipients) != 1:
            return None
        message = EmailMessage()
        message["To"] = Address(addr_spec=recipients[0][1])
        message["Subject"] = headers.get("subject", "")
        message["In-Reply-To"] = original_id
        references = MESSAGE_ID.findall(headers.get("references", ""))[-20:]
        message["References"] = " ".join([*references, original_id])
        message["Message-ID"] = f"<{reply_id}>"
    except (ValueError, MessageError):
        return None
    return message, question


async def gmail_get(token: str, resource: str, **params) -> dict:
    return await google.google_request("GET", f"{google.GMAIL_API}/{resource}", token, params=params)


async def scan_enquiries(token: str, client, handled: dict[str, str]) -> dict[str, int]:
    counts = {"matched": 0, "saved": 0, "not_covered": 0, "skipped": 0}
    if scan_lock.locked():
        return counts
    async with scan_lock:
        labels = await gmail_get(token, "labels")
        label = next((item for item in labels.get("labels", []) if item.get("name") == LABEL_NAME), None)
        if not label:
            raise HTTPException(409, f'Create the "{LABEL_NAME}" label in Gmail before checking.')

        inbox = await gmail_get(token, "messages", labelIds=["INBOX", label["id"]], maxResults=25)
        inbox_messages = inbox.get("messages", [])
        counts["matched"] = len(inbox_messages)
        pending = [item for item in inbox_messages if item["id"] not in handled]

        for item in pending[:3]:
            outcome = await draft_enquiry(token, client, item, label["id"])
            if outcome:
                if len(handled) >= 100:
                    handled.pop(next(iter(handled)))
                handled[item["id"]] = outcome
                counts[outcome] += 1
    return counts


async def draft_enquiry(token: str, client, item: dict, label_id: str) -> str | None:
    thread_id = item["threadId"]
    reply_id = f"reply-{sha256(item['id'].encode()).hexdigest()}@{DRAFT_DOMAIN}"
    previous = await gmail_get(token, "messages", q=f"in:anywhere rfc822msgid:{reply_id}", maxResults=1)
    if previous.get("messages"):
        return "skipped"

    incoming = await gmail_get(token, f"messages/{quote(item['id'], safe='')}", format="full")
    if incoming.get("threadId") != thread_id or not {"INBOX", label_id}.issubset(incoming.get("labelIds", [])):
        return None
    reply = prepare_reply(incoming.get("payload", {}), reply_id)
    if not reply:
        return "skipped"
    message, question = reply

    thread = await gmail_get(
        token, f"threads/{quote(thread_id, safe='')}", format="metadata", metadataHeaders=["In-Reply-To"],
    )
    original_id = str(message["In-Reply-To"])
    for thread_message in thread.get("messages", []):
        labels = thread_message.get("labelIds", [])
        if "DRAFT" not in labels or "TRASH" in labels:
            continue
        headers = thread_message.get("payload", {}).get("headers", [])
        if any(header["name"].lower() == "in-reply-to" and original_id in MESSAGE_ID.findall(header["value"])
               for header in headers):
            return "skipped"

    answer, _ = await document_rag.generate(question, document_rag.retrieve(question), client)
    if answer.status != "answered":
        return "not_covered"
    message.set_content(f"Hi,\n\nThanks for your enquiry. {answer.answer.strip()}\n\nKind regards,\nPaulo Financial Planning")
    await google.create_gmail_draft(token, message, thread_id=thread_id)
    return "saved"
