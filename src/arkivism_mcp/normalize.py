"""Compact records out of raw API rows, so tool output stays readable."""

from __future__ import annotations

from typing import Any

Video = dict[str, Any]


def _text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value or None


def clean_description(value: Any) -> str | None:
    """The API sometimes appends a 'Tags: ...' sentence to descriptions; drop it."""
    text = _text(value)
    if not text:
        return None
    marker = text.rfind(" Tags: ")
    if marker > 0:
        text = text[:marker].strip()
    return text or None


def _video_block(row: dict[str, Any]) -> Video | None:
    video = row.get("video")
    if not isinstance(video, dict) or row.get("media_type") != "video":
        return None
    out: Video = {}
    for key in ("preview_url", "clip_url", "poster_url"):
        if _text(video.get(key)):
            out[key.removesuffix("_url")] = video[key]
    for key in ("duration_s", "start_s", "end_s", "fps", "shot_index", "width", "height"):
        if isinstance(video.get(key), (int, float)):
            out[key] = video[key]
    for key in ("has_audio",):
        if key in video:
            out[key] = bool(video[key])
    for key in ("film_id", "film_title", "film_year", "film_slug"):
        if video.get(key) is not None:
            out[key] = video[key]
    if video.get("film_url"):
        out["film_url"] = (
            video["film_url"] if video["film_url"].startswith("http") else f"https://arkivism.com{video['film_url']}"
        )
    return out or None


def work_url(base_url: str, item_id: str) -> str:
    return f"{base_url}/explore?item={item_id}"


def row(base_url: str, raw: dict[str, Any], *, slim: bool = False) -> dict[str, Any]:
    """A search/similar row. ``slim`` drops the fields only detail pages carry."""
    item_id = str(raw.get("id") or "").strip()
    out: dict[str, Any] = {
        "id": item_id,
        "url": work_url(base_url, item_id),
        "title": raw.get("title"),
        "creator": raw.get("creator"),
        "date": raw.get("date_display"),
        "medium": raw.get("medium_class"),
        "license": raw.get("license"),
        "media_type": raw.get("media_type", "image"),
        "thumb": raw.get("thumb"),
    }
    if raw.get("image_full_url"):
        out["image"] = raw["image_full_url"]
    if raw.get("source_page_url"):
        out["source_page_url"] = raw["source_page_url"]
    if isinstance(raw.get("aspect_ratio"), (int, float)):
        out["aspect_ratio"] = raw["aspect_ratio"]
    if isinstance(raw.get("score"), (int, float)):
        out["score"] = raw["score"]
    if raw.get("mature"):
        out["mature"] = True
    if raw.get("weak"):
        out["weak"] = True
    video = _video_block(raw)
    if video:
        out["video"] = video
    if slim:
        for key in ("image", "score", "source_page_url"):
            out.pop(key, None)
        return out
    return out


def item(base_url: str, raw: dict[str, Any]) -> dict[str, Any]:
    """The full record ``GET /item/<id>`` answers with."""
    out = row(base_url, raw)
    for key in ("source", "source_id", "medium_raw", "rights_url"):
        if _text(raw.get(key)):
            out[key] = raw[key]
    for key in ("date_start", "date_end", "width", "height"):
        if isinstance(raw.get(key), (int, float)):
            out[key] = raw[key]
    if raw.get("attribution_text"):
        out["attribution_text"] = raw["attribution_text"]
    description = clean_description(raw.get("description"))
    if description:
        out["description"] = description
    tags = [t for t in (raw.get("tags") or raw.get("ai_tags") or []) if isinstance(t, str) and t.strip()]
    if tags:
        out["tags"] = tags
    return out


def film(raw: dict[str, Any]) -> dict[str, Any]:
    """``GET /film/<id>``: one film, its shots flattened for reading."""
    info = raw.get("film") or {}
    out: dict[str, Any] = {
        "film_id": info.get("film_id"),
        "slug": info.get("slug"),
        "url": f"https://arkivism.com{info.get('film_url')}" if info.get("film_url") else None,
        "title": info.get("title"),
        "year": info.get("year"),
        "producer": info.get("producer"),
        "source": info.get("source"),
        "source_page_url": info.get("source_page_url"),
        "source_file_url": info.get("source_file_url"),
        "runtime_s": info.get("runtime_s"),
        "description": clean_description(info.get("description")),
    }
    out = {k: v for k, v in out.items() if v is not None}
    shots = []
    for shot in raw.get("shots") or []:
        shots.append(
            {
                "id": shot.get("id"),
                "shot_index": shot.get("shot_index"),
                "title": shot.get("title"),
                "caption": clean_description(shot.get("caption")),
                "thumb": shot.get("thumb"),
                "poster": shot.get("poster_url"),
                "preview": shot.get("preview_url"),
                "clip": shot.get("clip_url"),
                "start_s": shot.get("start_s"),
                "end_s": shot.get("end_s"),
                "duration_s": shot.get("duration_s"),
                "work_url": f"https://arkivism.com{shot['work_url']}" if shot.get("work_url") else None,
            }
        )
    out["count"] = raw.get("count", len(shots))
    out["shots"] = shots
    return out


def source_summary(raw: dict[str, Any]) -> dict[str, Any]:
    out = {"count": raw.get("count"), "sources": []}
    for src in raw.get("sources") or []:
        out["sources"].append(
            {
                "source": src.get("source"),
                "name": src.get("name"),
                "url": src.get("url"),
                "count": src.get("count"),
            }
        )
    return out


def search_page(
    base_url: str,
    raw: dict[str, Any],
    params: dict[str, str],
    *,
    slim: bool = False,
) -> dict[str, Any]:
    """A page of results plus the interpretation the site shows under the search box.

    The API does not echo paging state back: ``count`` is this page's result count,
    so ``next_offset`` exists only when the page came back full (the site's own
    exhausted check).
    """
    rows = [row(base_url, r, slim=slim) for r in raw.get("results") or []]
    page: dict[str, Any] = {
        "query": params.get("q"),
        "count": len(rows),
        "verdict": raw.get("verdict"),
        "results": rows,
    }
    try:
        limit = int(params.get("limit") or 0)
    except ValueError:
        limit = 0
    if limit and len(rows) >= limit:
        page["next_offset"] = int(params.get("offset") or 0) + len(rows)
    if raw.get("message"):
        page["message"] = raw["message"]
    if raw.get("hint"):
        page["hint"] = raw["hint"]
    if raw.get("interpretation"):
        page["interpretation"] = raw["interpretation"]
    return page
