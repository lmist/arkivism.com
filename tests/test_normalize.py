"""The captured response bodies must normalize into the compact records."""

import json

from arkivism_mcp.normalize import film, item, row, search_page, source_summary

from conftest import capture_entries


def body_of(url_part: str) -> dict:
    for entry in capture_entries():
        if url_part in entry["request"]["url"]:
            text = entry["response"]["content"].get("text")
            if text:
                return json.loads(text)
    raise AssertionError(f"no captured body for {url_part}")


def test_search_row_keeps_what_agents_need():
    page = body_of("/search?q=storm+at+sea")
    raw = page["results"][0]
    record = row("https://arkivism.com", raw)
    assert record["id"] == raw["id"]
    assert record["url"] == f"https://arkivism.com/explore?item={raw['id']}"
    assert record["title"] == raw["title"]
    assert record["license"] in ("CC0", "PD", "Public domain")
    assert record["thumb"].startswith("https://thumbs.arkivism.com/")
    assert record["aspect_ratio"] > 0
    assert "mature" not in record and "weak" not in record  # absent when false


def test_slim_row_drops_detail_fields():
    page = body_of("/search?q=storm+at+sea")
    record = row("https://arkivism.com", page["results"][0], slim=True)
    assert "image" not in record and "score" not in record and "source_page_url" not in record
    assert record["title"]


def test_video_row_carries_the_clip_contract():
    page = body_of("media=video")
    record = row("https://arkivism.com", page["results"][0])
    video = record["video"]
    assert video["preview"].endswith(".mp4")
    assert video["clip"].endswith(".mp4")
    assert video["poster"].endswith(".jpg")
    assert video["duration_s"] > 0
    assert video["film_id"] == "prelinger:YourChan1972"
    assert video["film_url"].startswith("https://arkivism.com/")  # made absolute


def test_image_rows_have_no_video_block():
    page = body_of("/search?q=storm+at+sea")
    assert all("video" not in row("https://arkivism.com", r) for r in page["results"])


def test_search_page_next_offset_only_when_full():
    page = body_of("/search?q=storm+at+sea")  # captured with limit=4, 4 results
    result = search_page("https://arkivism.com", page, {"q": "storm at sea", "limit": "4"})
    assert result["next_offset"] == 4
    short = dict(page, results=page["results"][:2])
    result = search_page("https://arkivism.com", short, {"q": "storm at sea", "limit": "4"})
    assert "next_offset" not in result


def test_search_page_carries_interpretation_and_verdict():
    page = body_of("/search?q=van+gogh")
    result = search_page("https://arkivism.com", page, {"q": "van gogh", "limit": "5"})
    interp = result["interpretation"]
    assert interp["artist_identity"]["id"] == "Q5582"
    assert {t["tab"] for t in interp["tabs"]} == {"all", "by", "about"}
    assert result["verdict"] == "ok"


def test_weak_rows_keep_their_flag():
    page = body_of("microscope+slide+of+a+microchip")
    result = search_page("https://arkivism.com", page, {"q": "x", "limit": "5"})
    assert result["hint"] == "filters_exclude_matches"
    assert all(r["weak"] for r in result["results"])


def test_item_record_is_full():
    record = item("https://arkivism.com", body_of("/item/met-39799"))
    assert record["source"] == "met"
    assert record["attribution_text"].endswith("CC0.")
    assert record["rights_url"].startswith("https://")
    assert isinstance(record["tags"], list) and record["tags"]
    assert record["width"] > 0 and record["height"] > 0


def test_description_drops_the_appended_tag_sentence():
    record = item("https://arkivism.com", body_of("/item/prelinger"))
    assert record["description"]
    assert " Tags: " not in record["description"]


def test_film_shots_flatten():
    payload = film(body_of("/film/"))
    assert payload["film_id"] == "prelinger:YourChan1972"
    assert payload["count"] == len(payload["shots"]) == 77
    shot = payload["shots"][0]
    assert shot["clip"].endswith(".mp4") and shot["start_s"] >= 0


def test_sources_summary():
    payload = source_summary(body_of("/api/sources"))
    assert payload["count"] > 4_000_000
    assert len(payload["sources"]) >= 50
    codes = {s["source"] for s in payload["sources"]}
    assert {"met", "nga", "rijks", "nasa"} <= codes
    assert all(s["count"] > 0 for s in payload["sources"])


def test_work_url_shape():
    from arkivism_mcp.normalize import work_url

    assert work_url("https://arkivism.com", "nga-123678") == "https://arkivism.com/explore?item=nga-123678"
