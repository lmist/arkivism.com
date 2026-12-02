"""MCP tools: same app, same records, offline via the fake backend."""

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from arkivism_mcp.server import create_server


from conftest import FakeBackend


async def test_search_tool(app):
    page = await app.search(query="storm at sea", limit=3)
    assert page["count"] == len(page["results"])
    assert page["results"][0]["id"]
    (_, params), = app.backend.calls
    assert params["q"] == "storm at sea" and params["limit"] == "3"


async def test_mcp_tool_validates_enums(settings):
    from arkivism_mcp.server import ArkivismApp

    app = ArkivismApp(settings, backend=FakeBackend())
    server = create_server(app=app)
    for kwargs in (
        {"query": "x", "medium_class": "oil"},
        {"query": "x", "media": "gif"},
        {"query": "x", "tab": "near"},
    ):
        with pytest.raises(ToolError):
            await server.call_tool("search_works", kwargs)


async def test_suggest_tool(app):
    out = await app.suggest("stary night")
    assert out["interpretation"]["spelling_changes"] == [["stary", "story"]]


async def test_item_tool_accepts_deep_links(app):
    record = await app.get_item("https://arkivism.com/explore?item=met-39799")
    assert record["source"] == "met"


async def test_bad_ids_are_rejected(app):
    for bad in ("", "two words", "a/b"):
        with pytest.raises(ValueError):
            await app.get_item(bad)


async def test_similar_tool(app):
    out = await app.similar_works("masterworks-q252485", 6)
    assert out["item_id"] == "masterworks-q252485"
    assert out["count"] == 6
    assert "image" not in out["results"][0]  # slim rows


async def test_film_tool(app):
    payload = await app.get_film("prelinger:YourChan1972")
    assert payload["count"] == 77 and payload["shots"]


async def test_sources_tool(app):
    payload = await app.get_sources()
    assert payload["sources"][0]["source"]


async def test_fetch_image_needs_a_target(app):
    with pytest.raises(ValueError):
        await app.fetch_image()


async def test_fetch_image_only_allows_arkivism_hosts(app):
    with pytest.raises(Exception):
        await app.fetch_image(url="https://evil.example.com/x.jpg")


async def test_status_tool(app):
    assert app.status()["server"] == "arkivism"


async def test_create_server_registers_all_tools():
    server = create_server()
    tools = await server.list_tools()
    names = {t.name for t in tools}
    assert {
        "search_works", "suggest", "get_item", "similar_works",
        "get_film", "get_sources", "fetch_image", "arkivism_status",
    } <= names


async def test_tool_errors_surface_as_tool_errors(settings):
    from arkivism_mcp.api import ArkivismError
    from arkivism_mcp.server import ArkivismApp

    class Boom:
        async def search(self, params):
            raise ArkivismError("the archive is unreachable")

        async def aclose(self):
            pass

    app = ArkivismApp(settings, backend=Boom())
    server = create_server(app=app)
    with pytest.raises(ToolError, match="the archive is unreachable"):
        await server.call_tool("search_works", {"query": "x"})
