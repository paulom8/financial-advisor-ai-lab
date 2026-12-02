"""Expose one fictional savings lookup over MCP."""

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.services.test_record_tool import SavingsTargetDataError, find_largest_savings_target


class LargestSavingsTarget(BaseModel):
    clients: list[str]
    amount: str
    currency: str = "AUD"


server = MCPServer("Financial Advisor AI Lab", version="1.0.0")


@server.tool(
    title="Largest fictional savings target",
    annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
)
async def get_largest_savings_target() -> LargestSavingsTarget:
    """Read the current largest saved target and all fictional clients tied at that amount."""
    try:
        clients, amount = await run_in_threadpool(find_largest_savings_target)
    except SavingsTargetDataError as exc:
        raise ToolError(str(exc)) from exc
    except SQLAlchemyError as exc:
        raise ToolError("Could not read the fictional savings targets from PostgreSQL.") from exc
    return LargestSavingsTarget(clients=clients, amount=f"{amount:.2f}")


http_app = server.streamable_http_app(streamable_http_path="/", stateless_http=True, json_response=True)
