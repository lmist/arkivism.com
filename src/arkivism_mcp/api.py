"""Live calls to arkivism.com.

One public JSON API, same origin as the site:

* ``GET /search``      - semantic search over the catalogue, and the no-``q`` browse feed
* ``GET /item/<id>``   - full record for one work
* ``GET /similar/<id>``- visually similar works
* ``GET /film/<id>``   - one archival film and its shots (video sources)
* ``GET /api/sources`` - the archives and museums in the index, with counts

Search responses carry the interpretation the site renders under the search box:
spelling suggestions, artist identity with result tabs. That object is passed
through untouched.
"""

from __future__ import annotations

from urllib.parse import urlparse

import httpx

from .config import IMAGE_HOSTS, THUMB_HOSTS, Settings

SEARCH_FIELDS = ("q", "medium_class", "media", "source", "aspect", "tab", "artist")
INTEGER_FIELDS = ("date_start", "date_end", "limit", "offset")


class ArkivismError(RuntimeError):
    """A request arkivism.com answered with an error, or could not answer."""


def build_search_params(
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
) -> dict[str, str]:
    """The exact query parameters the web app sends; ordering and omission matter."""
    params: dict[str, str] = {}
    if query and query.strip():
        params["q"] = query.strip()
    if medium_class:
        params["medium_class"] = medium_class
    if media:
        params["media"] = media
    if date_start is not None:
        params["date_start"] = str(int(date_start))
    if date_end is not None:
        params["date_end"] = str(int(date_end))
    if aspect:
        params["aspect"] = aspect
    if source:
        params["source"] = source
    if tab:
        params["tab"] = tab
    if artist:
        params["artist"] = artist
    if no_correct:
        params["spell"] = "off"
    if limit is not None:
        params["limit"] = str(int(limit))
    if offset is not None:
        params["offset"] = str(int(offset))
    return params


class Arkivism:
    """The live API, bound to one settings object and one HTTP client."""

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        self.settings = settings
        self._client = client or httpx.AsyncClient(
            base_url=settings.base_url,
            timeout=settings.timeout,
            follow_redirects=True,
            headers={
                "user-agent": settings.user_agent,
                "x-session": settings.session,
                "referer": f"{settings.base_url}/explore",
                "accept": "application/json",
            },
        )
        self._owns_client = client is None

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _get(self, path: str, params: dict[str, str] | None = None) -> dict:
        try:
            response = await self._client.get(path, params=params)
        except httpx.HTTPError as exc:
            raise ArkivismError(f"could not reach Arkivism: {exc}") from exc
        if response.status_code in (429, 401):
            detail = ""
            try:
                detail = response.json().get("error") or ""
            except Exception:
                pass
            if response.status_code == 429:
                retry = response.headers.get("retry-after", "")
                suffix = f" (Retry-After {retry}s)" if retry else ""
                raise ArkivismError(
                    (detail or "rate limit reached") + suffix + "; wait and try again"
                )
            raise ArkivismError(
                detail or "this surface needs a signed-in account; the CLI works with public data only"
            )
        if response.status_code >= 400:
            raise ArkivismError(f"Arkivism answered HTTP {response.status_code} for {path}")
        try:
            return response.json()
        except ValueError as exc:
            raise ArkivismError(f"Arkivism returned a response that was not JSON for {path}") from exc

    async def search(self, params: dict[str, str]) -> dict:
        return await self._get("/search", params)

    async def item(self, item_id: str) -> dict:
        return await self._get(f"/item/{item_id}")

    async def similar(self, item_id: str, limit: int | None = None) -> dict:
        params = {"limit": str(limit)} if limit is not None else None
        return await self._get(f"/similar/{item_id}", params)

    async def film(self, film_id: str) -> dict:
        return await self._get(f"/film/{film_id}")

    async def sources(self) -> dict:
        return await self._get("/api/sources")

    async def download_bytes(self, url: str) -> tuple[bytes, str]:
        """Fetch an image from the Arkivism CDNs. Returns ``(bytes, format)``."""
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        allowed = IMAGE_HOSTS + THUMB_HOSTS
        if parsed.scheme not in ("http", "https") or not any(
            host == a or host.endswith("." + a) for a in allowed
        ):
            raise ArkivismError(
                f"only Arkivism image hosts are allowed ({', '.join(allowed)}); "
                f"download the 'image' URL on the record yourself for others"
            )
        try:
            response = await self._client.get(url)
        except httpx.HTTPError as exc:
            raise ArkivismError(f"image download failed: {exc}") from exc
        if response.status_code >= 400:
            raise ArkivismError(f"image download failed with HTTP {response.status_code}")
        data = response.content
        if len(data) > self.settings.max_image_bytes:
            raise ArkivismError(
                f"image is {len(data)} bytes, above ARKIVISM_MAX_IMAGE_BYTES "
                f"({self.settings.max_image_bytes})"
            )
        mime = response.headers.get("content-type", "").split(";")[0].strip().lower()
        fmt = {"png": "png", "gif": "gif", "webp": "webp"}.get(mime.split("/")[1] if "/" in mime else "", "jpeg")
        return data, fmt
