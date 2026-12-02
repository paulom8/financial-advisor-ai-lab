"""Expose the manually triggered demo email workflow."""

from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.services.savings_target_email import (
    EmailConfigurationError,
    send_largest_savings_target,
)
from app.services.test_record_tool import SavingsTargetDataError

router = APIRouter(prefix="/api/automation", tags=["automation"])


class SendEmailRequest(BaseModel):
    send: Literal[True]


class SendEmailResponse(BaseModel):
    clients: list[str]
    amount: Decimal


@router.post("/savings-target-email", response_model=SendEmailResponse)
def send_savings_target_email(payload: SendEmailRequest, request: Request) -> SendEmailResponse:
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        raise HTTPException(status_code=415, detail="Send the demo email with a JSON request.")

    try:
        clients, amount = send_largest_savings_target()
    except EmailConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except SavingsTargetDataError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Could not read the demo savings targets.") from exc
    except OSError as exc:
        raise HTTPException(
            status_code=502,
            detail="The mail server did not confirm sending. Check your inbox and email settings before retrying.",
        ) from exc

    return SendEmailResponse(clients=clients, amount=amount)
