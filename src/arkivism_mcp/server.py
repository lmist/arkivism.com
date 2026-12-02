"""MCP server exposing Arkivism search and retrieval.

Every tool answers from arkivism.com with public data; no account exists for
this server. Work ids come from ``/search`` responses and deep links like
``https://arkivism.com/explore?item=<id>``.
"""

from __future__ import annotations

import argparse
import functools
import logging
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.mcpserver.utilities.types import Image

from .api import Arkivism, ArkivismError, build_search_params
from .config import ASPECTS, MEDIA_CLASSES, MEDIA_TYPES, TABS, Settings
from .backend import BackendError
from .normalize import film as normalize_film
from .normalize import item as normalize_item
from .normalize import row as normalize_row
from .normalize import search_page, source_summary, work_url

SERVER_NAME = "arkivism"

# MCPServer configures INFO logging; httpx would then log every request URL into
# the client's MCP logs.
logging.getLogger("httpx").setLevel(logging.WARNING)

SERVER_INSTRUCTIONS = (
    "Search Arkivism, a free index of 4.5 million public-domain images and videos from "
    "museums and archives (Rijksmuseum, The Met, NGA, Smithsonian, NASA, Library of "
    "Congress and more). Every work is CC0 or public domain; download and reuse is free. "
    "Search is semantic: describe the scene, mood or subject. Results are compact records "
    "with a thumbnail URL and often a full-resolution image URL; keep those URLs. Pass a "
    "work id to get_item for the full record (description, tags, credit line) or to "
    "similar_works for visual neighbours. Search responses may carry an 'interpretation' "
    "object - spelling suggestions and artist identity - and a 'hint' that filters "
    "excluded matches; pass them back through the same tool's arguments. The guest API "
    "is rate limited; if a call fails asking you to wait, wait and retry once rather "
    "than hammering."
)


class ArkivismApp:
    """Wires the API and shared HTTP client behind every tool and command."""

    def __init__(self, settings: Settings, *, backend: Arkivism | None = None) -> None:
        self.settings = settings
        self.backend = backend or Arkivism(settings)

    async def aclose(self) -> None:
        await self.backend.aclose()

    # ------------------------------------------------------------------- tools

    async def search(
        self,
        *,
        query: str | None = None,
        medium_class: str | None = None,
        media: str | None = None,
        source: str | None = None,
        aspect: str | None = None,
        date_start: int | None = None,
        date_end: int | None = None,
        tab: str | None = None,
        artist: str | None = None,
        no_correct: bool = False,
        limit: int | None = None,
        offset: int | None = None,
    ) -> dict[str, Any]:
        params = build_search_params(
            query=query,
            medium_class=medium_class,
            media=media,
            source=source,
            aspect=aspect,
            date_start=date_start,
            date_end=date_end,
            tab=tab,
            artist=artist,
            no_correct=no_correct,
            limit=limit,
            offset=offset,
        )
        raw = await self.backend.search(params)
        return search_page(self.settings.base_url, raw, params)

    async def suggest(self, query: str) -> dict[str, Any]:
        """One cheap call that answers only with the search box's own suggestions."""
        params = build_search_params(query=query, limit=1)
        raw = await self.backend.search(params)
        out: dict[str, Any] = {"query": query, "verdict": raw.get("verdict")}
        if raw.get("message"):
            out["message"] = raw["message"]
        if raw.get("hint"):
            out["hint"] = raw["hint"]
        if raw.get("interpretation"):
            out["interpretation"] = raw["interpretation"]
        else:
            out["interpretation"] = None
        if raw.get("results"):
            out["example"] = normalize_row(self.settings.base_url, raw["results"][0], slim=True)
        return out

    async def get_item(self, item_id: str) -> dict[str, Any]:
        raw = await self.backend.item(_clean_id(item_id))
        return normalize_item(self.settings.base_url, raw)

    async def similar_works(self, item_id: str, limit: int | None = None) -> dict[str, Any]:
        raw = await self.backend.similar(_clean_id(item_id), limit)
        rows = [normalize_row(self.settings.base_url, r, slim=True) for r in raw.get("results") or []]
        return {"item_id": _clean_id(item_id), "count": len(rows), "results": rows}

    async def get_film(self, film_id: str) -> dict[str, Any]:
        return normalize_film(await self.backend.film(film_id))

    async def get_sources(self) -> dict[str, Any]:
        return source_summary(await self.backend.sources())

    async def fetch_image(self, *, url: str | None = None, item_id: str | None = None) -> tuple[bytes, str]:
        if not url and not item_id:
            raise ValueError("pass a work id or a thumbs.arkivism.com image URL")
        target = url or f"https://thumbs.arkivism.com/{_clean_id(item_id or '')}.jpg"
        return await self.backend.download_bytes(target)

    def status(self) -> dict[str, Any]:
        from . import package_version

        return {
            "server": SERVER_NAME,
            "version": package_version(),
            "base_url": self.settings.base_url,
            "session_configured": bool(self.settings.session),
            "image_size_limit": self.settings.max_image_bytes,
            "note": (
                "public data only; guest requests are rate limited per X-Session, "
                "so space out large crawls"
            ),
        }


def _clean_id(value: str) -> str:
    value = str(value).strip()
    for prefix in ("/explore?item=", "/item/"):
        if prefix in value:
            value = value.rsplit(prefix, 1)[-1]
    value = value.split("&", 1)[0].split("?", 1)[0].rstrip("/")
    if not value or any(ch.isspace() for ch in value) or "/" in value:
        raise ValueError(f"not a work id: {value!r}")
    return value


def _guard(fn):
    """Translate backend failures into tool errors the model can act on."""

    @functools.wraps(fn)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return await fn(*args, **kwargs)
        except (ArkivismError, ValueError) as exc:
            raise ToolError(str(exc)) from exc

    return wrapper


def create_server(settings: Settings | None = None, app: ArkivismApp | None = None) -> MCPServer:
    """Build the MCP server. ``app`` may be injected for tests."""
    application = app or ArkivismApp(settings or Settings.from_env())

    @asynccontextmanager
    async def lifespan(_: MCPServer) -> AsyncIterator[None]:
        try:
            yield
        finally:
            await application.aclose()

    server = MCPServer(
        name=SERVER_NAME,
        title="Arkivism",
        version="0.1.0",
        instructions=SERVER_INSTRUCTIONS,
        lifespan=lifespan,
    )

    @server.tool(
        description=(
            "Search Arkivism: 4.5 million public-domain images and videos from museums "
            "and archives. Semantic search - describe the scene ('storm at sea'), not "
            "keywords. Filter with medium_class, media, source, aspect, date_start/"
            "date_end; artist searches use tab='by'/'about' with an artist id from the "
            "search response's interpretation. Returns compact records and next_offset "
            "for the next page."
        )
    )
    @_guard
    async def search_works(
        query: str | None = None,
        medium_class: str | None = None,
        media: str | None = None,
        source: str | None = None,
        aspect: str | None = None,
        date_start: int | None = None,
        date_end: int | None = None,
        tab: str | None = None,
        artist: str | None = None,
        no_correct: bool = False,
        limit: int = 24,
        offset: int | None = None,
    ) -> dict[str, Any]:
        if medium_class and medium_class not in MEDIA_CLASSES:
            raise ValueError(f"medium_class must be one of {', '.join(MEDIA_CLASSES)}")
        if media and media not in MEDIA_TYPES:
            raise ValueError(f"media must be one of {', '.join(MEDIA_TYPES)}")
        if aspect and aspect not in ASPECTS:
            raise ValueError(f"aspect must be one of {', '.join(ASPECTS)}")
        if tab and tab not in TABS:
            raise ValueError(f"tab must be one of {', '.join(TABS)}")
        return await application.search(
            query=query,
            medium_class=medium_class,
            media=media,
            source=source,
            aspect=aspect,
            date_start=date_start,
            date_end=date_end,
            tab=tab,
            artist=artist,
            no_correct=no_correct,
            limit=max(1, min(50, limit)),
            offset=offset,
        )

    @server.tool(
        description=(
            "Show what Arkivism makes of a query before you commit to it: spelling "
            "suggestions ('Did you mean'), artist identity and tabs, weak-match "
            "verdicts. Costs one search call; use it when a query returns nothing or "
            "looks misspelled."
        )
    )
    @_guard
    async def suggest(query: str) -> dict[str, Any]:
        return await application.suggest(query)

    @server.tool(
        description=(
            "Full record for one work: description, subject tags, credit line "
            "(attribution_text), rights URL, dimensions, and the video block for film "
            "clips. Ids come from search_works and similar_works results, or from an "
            "arkivism.com/explore?item= link."
        )
    )
    @_guard
    async def get_item(item_id: str) -> dict[str, Any]:
        return await application.get_item(item_id)

    @server.tool(
        description=(
            "Works that look like one work - visual neighbours, ideal for expanding "
            "from one good hit to a set. Takes the work id."
        )
    )
    @_guard
    async def similar_works(item_id: str, limit: int = 24) -> dict[str, Any]:
        return await application.similar_works(item_id, max(1, min(50, limit)))

    @server.tool(
        description=(
            "One archival film and all its shots (Internet Archive film sources). Takes "
            "a film_id like 'prelinger:YourChan1972' from a video result's video block."
        )
    )
    @_guard
    async def get_film(film_id: str) -> dict[str, Any]:
        return await application.get_film(film_id)

    @server.tool(
        description="The archives and museums in the index - codes for search_works' source filter, names, homepages, work counts."
    )
    @_guard
    async def get_sources() -> dict[str, Any]:
        return await application.get_sources()

    @server.tool(
        description=(
            "Download a work's thumbnail and return it as image content so you can "
            "actually look at it. Pass a work id or a thumbs.arkivism.com URL from a "
            "record's 'thumb'."
        )
    )
    @_guard
    async def fetch_image(url: str | None = None, item_id: str | None = None) -> Image:
        data, fmt = await application.fetch_image(url=url, item_id=item_id)
        return Image(data=data, format=fmt)

    @server.tool(description="Which server this is, where it answers, and its image size limit.")
    def arkivism_status() -> dict[str, Any]:
        return application.status()

    return server


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="arkivism-mcp",
        description="MCP server for Arkivism public-domain search (stdio transport).",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="print the resolved configuration, run one search and exit",
    )
    args = parser.parse_args()
    if args.check:
        raise SystemExit(_check())
    create_server().run(transport="stdio")


def _check() -> int:
    import asyncio
    import json

    async def run() -> int:
        app = ArkivismApp(Settings.from_env())
        try:
            print(json.dumps(app.status(), indent=2))
            page = await app.search(query="storm at sea", limit=3)
            print(json.dumps({"check_search": {"count": page["count"], "verdict": page["verdict"]}}, indent=2))
        finally:
            await app.aclose()
        return 0

    try:
        return asyncio.run(run())
    except (ArkivismError, ValueError) as exc:
        print(f"arkivism-mcp: {exc}", file=sys.stderr)
        return 1
