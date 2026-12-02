"""The one backend: live arkivism.com.

The seam exists for tests: the MCP server and the CLI share ``ArkivismApp``,
which takes any object with the same async methods. Tests inject fakes; production
always gets :class:`arkivism_mcp.api.Arkivism`.
"""

from __future__ import annotations

from typing import Any, Protocol


class BackendError(RuntimeError):
    """Raised for backend failures the model or user can act on."""


class Backend(Protocol):
    async def search(self, params: dict[str, str]) -> dict: ...

    async def item(self, item_id: str) -> dict: ...

    async def similar(self, item_id: str, limit: int | None) -> dict: ...

    async def film(self, film_id: str) -> dict: ...

    async def sources(self) -> dict: ...
