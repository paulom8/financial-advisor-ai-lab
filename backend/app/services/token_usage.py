"""Collect only usage metadata, scoped to one request."""

from time import perf_counter

from openai.types.responses import Response

from app.schemas.usage import CallUsage, RequestUsage, TokenCounts


def _count(source: object, field: str) -> int | None:
    # SDK extensions such as write lifetime details can arrive as dictionaries.
    value = source.get(field) if isinstance(source, dict) else getattr(source, field, None)
    return value if type(value) is int and value >= 0 else None


class UsageCollector:
    def __init__(self) -> None:
        self.started = perf_counter()
        self.calls: list[CallUsage] = []

    def record(self, response: Response | None, elapsed_ms: float) -> None:
        usage = getattr(response, "usage", None)
        inputs = getattr(usage, "input_tokens_details", None)
        writes = getattr(inputs, "cache_write_tokens_details", None)
        outputs = getattr(usage, "output_tokens_details", None)
        self.calls.append(CallUsage(
            model=getattr(response, "model", None),
            response_time_ms=elapsed_ms,
            input_tokens=_count(usage, "input_tokens"),
            cached_input_tokens=_count(inputs, "cached_tokens"),
            cache_write_tokens=_count(inputs, "cache_write_tokens"),
            cache_write_30m_tokens=_count(writes, "ttl_30m_tokens"),
            cache_write_12h_tokens=_count(writes, "ttl_12h_tokens"),
            output_tokens=_count(usage, "output_tokens"),
            reasoning_tokens=_count(outputs, "reasoning_tokens"),
            total_tokens=_count(usage, "total_tokens"),
        ))

    def summary(self) -> RequestUsage:
        elapsed_ms = (perf_counter() - self.started) * 1000
        # Sum each provider field independently. A partial sum can mislead.
        totals = {}
        for field in TokenCounts.model_fields:
            values = [getattr(call, field) for call in self.calls]
            totals[field] = sum(values) if values and None not in values else None
        return RequestUsage(
            calls=self.calls,
            totals=TokenCounts(**totals),
            api_calls=len(self.calls),
            api_time_ms=sum(call.response_time_ms for call in self.calls),
            response_time_ms=elapsed_ms,
        )
