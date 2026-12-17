"""Request and response schemas for a single model question."""

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.usage import RequestUsage


class QuestionRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=4_000)


class QuestionResponse(BaseModel):
    answer: str
    database_function_used: bool
    usage: RequestUsage
