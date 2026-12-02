import json
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import pytest

from arkivism_mcp.config import Settings

CAPTURE = Path(__file__).parent.parent / "capture" / "arkivism-api.har"
TEST_SETTINGS = Settings(
    base_url="https://arkivism.com",
    session="00000000-0000-4000-8000-000000000000",
    user_agent="arkivism-tests",
    timeout=5,
    max_image_bytes=1024,
)

_ENTRIES: list[dict] | None = None


def capture_entries() -> list[dict]:
    """Every captured request/response, loaded once."""
    global _ENTRIES
    if _ENTRIES is None:
        _ENTRIES = json.loads(CAPTURE.read_text())["log"]["entries"]
    return _ENTRIES


def captured_bodies() -> dict[str, dict]:
    """Captured URL -> parsed JSON response body (entries without a body are skipped)."""
    out = {}
    for entry in capture_entries():
        text = entry["response"]["content"].get("text")
        if text:
            out[entry["request"]["url"]] = json.loads(text)
    return out


class FakeBackend:
    """Answers from the capture, so server and CLI tests stay offline.

    /search bodies route by query first (the response is about the query) and
    exact parameter match second; everything else routes by id.
    """

    def __init__(self) -> None:
        from urllib.parse import unquote

        self.search_pages: list[tuple[str, list, dict]] = []  # (q, sorted pairs, body)
        self.item_bodies: dict[str, dict] = {}
        self.similar_bodies: dict[str, dict] = {}
        self.film_bodies: dict[str, dict] = {}
        self.sources_body: dict | None = None
        self.calls: list[tuple[str, object]] = []
        for url, body in captured_bodies().items():
            parts = urlsplit(url)
            if parts.path == "/search":
                pairs = sorted(parse_qsl(parts.query))
                q = dict(pairs).get("q", "")
                self.search_pages.append((q, pairs, body))
            elif parts.path.startswith("/item/"):
                self.item_bodies[unquote(parts.path.rsplit("/", 1)[-1])] = body
            elif parts.path.startswith("/similar/"):
                self.similar_bodies[unquote(parts.path.rsplit("/", 1)[-1])] = body
            elif parts.path.startswith("/film/"):
                self.film_bodies[unquote(parts.path.rsplit("/", 1)[-1])] = body
            elif parts.path == "/api/sources":
                self.sources_body = body

    async def search(self, params: dict[str, str]) -> dict:
        self.calls.append(("/search", dict(params)))
        q = params.get("q", "")
        pairs = sorted(params.items())
        for body_q, body_pairs, body in self.search_pages:
            if body_pairs == pairs:
                return body
        for body_q, _, body in self.search_pages:
            if body_q == q:
                return body
        if self.search_pages:
            return self.search_pages[0][2]
        raise AssertionError(f"no captured search for {params}")

    async def item(self, item_id: str) -> dict:
        self.calls.append((f"/item/{item_id}", None))
        if item_id in self.item_bodies:
            return self.item_bodies[item_id]
        raise AssertionError(f"no captured item for {item_id}")

    async def similar(self, item_id: str, limit: int | None) -> dict:
        self.calls.append((f"/similar/{item_id}", {"limit": limit}))
        if item_id in self.similar_bodies:
            return self.similar_bodies[item_id]
        return {"count": 0, "results": []}

    async def film(self, film_id: str) -> dict:
        self.calls.append((f"/film/{film_id}", None))
        if film_id in self.film_bodies:
            return self.film_bodies[film_id]
        raise AssertionError(f"no captured film for {film_id}")

    async def sources(self) -> dict:
        self.calls.append(("/api/sources", None))
        if self.sources_body is not None:
            return self.sources_body
        raise AssertionError("no captured sources")

    async def aclose(self) -> None:
        pass


@pytest.fixture
def settings() -> Settings:
    return TEST_SETTINGS


@pytest.fixture
def fake() -> FakeBackend:
    return FakeBackend()


@pytest.fixture
def app(settings, fake):
    from arkivism_mcp.server import ArkivismApp

    return ArkivismApp(settings, backend=fake)
