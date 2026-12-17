"""Endpoint for one question and one model answer."""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from app.schemas.question import QuestionRequest, QuestionResponse
from app.services.openai_service import OpenAIServiceError, answer_question
from app.services.test_record_tool import list_test_records_for_tool
from app.services.token_usage import UsageCollector

router = APIRouter(prefix="/api/ask", tags=["questions"])


@router.post("", response_model=QuestionResponse)
async def ask_question(payload: QuestionRequest, request: Request) -> QuestionResponse | JSONResponse:
    """Return one OpenAI answer without storing a conversation."""
    usage = UsageCollector()
    try:
        answer, database_function_used = await answer_question(
            payload.question,
            request.state.openai_client,
            list_test_records_for_tool,
            usage=usage,
        )
    except OpenAIServiceError as exc:
        if usage.calls:
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": str(exc), "usage": usage.summary().model_dump(mode="json")},
            )
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return QuestionResponse(
        answer=answer, database_function_used=database_function_used, usage=usage.summary()
    )
