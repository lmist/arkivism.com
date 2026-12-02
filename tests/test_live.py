"""Live smoke tests. Opt in with ARKIVISM_LIVE=1: three small API calls.

    ARKIVISM_LIVE=1 uv run pytest tests/test_live.py
"""

import os

import pytest

from arkivism_mcp.config import Settings
from arkivism_mcp.server import ArkivismApp

pytestmark = pytest.mark.skipif(
    os.environ.get("ARKIVISM_LIVE") != "1", reason="ARKIVISM_LIVE=1 to touch the live API"
)


async def test_search_and_item_round_trip():
    app = ArkivismApp(Settings.from_env())
    try:
        page = await app.search(query="storm at sea", limit=3)
        assert page["verdict"] in ("ok", "weak_match")
        assert page["results"]
        record = await app.get_item(page["results"][0]["id"])
        assert record["id"] == page["results"][0]["id"]
    finally:
        await app.aclose()


async def test_sources_counts_add_up():
    app = ArkivismApp(Settings.from_env())
    try:
        payload = await app.get_sources()
        assert payload["count"] > 4_000_000
        assert len(payload["sources"]) >= 50
    finally:
        await app.aclose()


async def test_suggestion_for_a_typo():
    app = ArkivismApp(Settings.from_env())
    try:
        out = await app.suggest("stary night")
        interp = out["interpretation"] or {}
        assert interp.get("suggested_query") or interp.get("corrected_query")
    finally:
        await app.aclose()
