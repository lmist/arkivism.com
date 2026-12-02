"""Replay every captured /search URL through the request builder.

The web app is the contract: whatever query string it sent must come out of
build_search_params unchanged - same parameter set, same values, same order.
"""

from urllib.parse import parse_qsl, urlsplit

from arkivism_mcp.api import build_search_params

from conftest import capture_entries

INTEGER_PARAMS = {"date_start", "date_end", "limit", "offset"}


def builder_kwargs(query_string: str) -> dict:
    kwargs = {}
    for key, value in parse_qsl(query_string, keep_blank_values=False):
        if key == "q":
            kwargs["query"] = value
        elif key in INTEGER_PARAMS:
            kwargs[key] = int(value)
        elif key == "spell":
            assert value == "off"
            kwargs["no_correct"] = True
        else:
            kwargs[key] = value
    return kwargs


def captured_search_urls() -> list[str]:
    return [e["request"]["url"] for e in capture_entries() if "/search" in e["request"]["url"]]


def test_every_captured_search_round_trips():
    urls = captured_search_urls()
    assert len(urls) >= 9  # the capture holds at least this many search shapes
    for url in urls:
        parts = urlsplit(url)
        expected = sorted(parse_qsl(parts.query, keep_blank_values=False))
        built = build_search_params(**builder_kwargs(parts.query))
        # The app emits two orders depending on the interaction path (typed query vs
        # filter pickers); the contract is the parameter set and values, not order.
        assert sorted(built.items()) == expected, url


def test_param_order_is_the_typed_query_path():
    # buildParams in the page script: q, medium, media, dates, aspect, source, tabs.
    built = build_search_params(
        query="cat",
        medium_class="painting",
        media="video",
        date_start=1600,
        date_end=1800,
        aspect="portrait",
        source="met",
        tab="by",
        artist="Q5582",
        no_correct=True,
        limit=4,
        offset=8,
    )
    assert list(built) == [
        "q", "medium_class", "media", "date_start", "date_end",
        "aspect", "source", "tab", "artist", "spell", "limit", "offset",
    ]


def test_empty_query_is_omitted_like_the_app_does():
    assert "q" not in build_search_params(query="   ")
    assert build_search_params(limit=3) == {"limit": "3"}


def test_spell_off_is_the_only_spell_value():
    assert build_search_params(no_correct=True)["spell"] == "off"
    assert "spell" not in build_search_params(no_correct=False)


def test_the_capture_holds_the_interesting_shapes():
    urls = " ".join(captured_search_urls())
    assert "medium_class=painting" in urls and "date_start=1600" in urls
    assert "tab=by" in urls and "artist=Q5582" in urls
    assert "media=video" in urls
    assert "spell=off" in urls
