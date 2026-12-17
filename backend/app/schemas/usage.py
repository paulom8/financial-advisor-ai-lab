"""Provider counters and backend timings for one user request."""

from pydantic import BaseModel, computed_field


class TokenCounts(BaseModel):
    input_tokens: int | None
    cached_input_tokens: int | None
    cache_write_tokens: int | None
    cache_write_30m_tokens: int | None
    cache_write_12h_tokens: int | None
    output_tokens: int | None
    reasoning_tokens: int | None
    total_tokens: int | None

    @computed_field
    @property
    def ordinary_input_tokens(self) -> int | None:
        if self.input_tokens is None or self.cached_input_tokens is None or self.cache_write_tokens is None:
            return None
        ordinary = self.input_tokens - self.cached_input_tokens - self.cache_write_tokens
        return ordinary if ordinary >= 0 else None

    @computed_field
    @property
    def cache_hit_percent(self) -> float | None:
        if not self.input_tokens or self.cached_input_tokens is None:
            return None
        return 100 * self.cached_input_tokens / self.input_tokens


class CallUsage(TokenCounts):
    model: str | None
    response_time_ms: float


class RequestUsage(BaseModel):
    calls: list[CallUsage]
    totals: TokenCounts
    api_calls: int
    api_time_ms: float
    response_time_ms: float
