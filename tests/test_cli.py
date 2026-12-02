"""CLI wiring: argument parsing, JSON output, exit codes, offline everywhere."""

import json

import pytest

from arkivism_mcp.cli import build_parser, main
from arkivism_mcp.server import ArkivismApp

from conftest import FakeBackend


def run_cli(monkeypatch, capsys, argv, backend=None):
    fake = backend or FakeBackend()

    def patched_init(self, settings, **kwargs):
        self.settings = settings
        self.backend = fake

    monkeypatch.setattr(ArkivismApp, "__init__", patched_init)
    main(argv)
    return json.loads(capsys.readouterr().out)


def test_parser_defaults():
    args = build_parser().parse_args(["search", "storm"])
    assert args.limit == 24 and args.compact is False and args.no_correct is False
    assert args.medium_class is None and args.media is None


def test_search_flags_map_to_params(monkeypatch, capsys):
    fake = FakeBackend()
    payload = run_cli(monkeypatch, capsys, [
        "search", "cat", "-n", "5", "--medium", "painting", "--video",
        "--source", "met", "--aspect", "square", "--from", "1600", "--to", "1800",
        "--tab", "by", "--artist", "Q5582", "--no-correct", "--compact",
    ], backend=fake)
    (_, params), = fake.calls
    assert params == {
        "q": "cat", "medium_class": "painting", "media": "video",
        "date_start": "1600", "date_end": "1800", "aspect": "square",
        "source": "met", "tab": "by", "artist": "Q5582", "spell": "off",
        "limit": "5",
    }
    assert payload["query"] == "cat"


def test_no_query_is_the_browse_feed(monkeypatch, capsys):
    fake = FakeBackend()
    run_cli(monkeypatch, capsys, ["search"], backend=fake)
    (_, params), = fake.calls
    assert "q" not in params


def test_offset_is_passed_through(monkeypatch, capsys):
    fake = FakeBackend()
    run_cli(monkeypatch, capsys, ["search", "cat", "--offset", "48"], backend=fake)
    (_, params), = fake.calls
    assert params["offset"] == "48"


def test_limit_is_clamped(monkeypatch, capsys):
    fake = FakeBackend()
    run_cli(monkeypatch, capsys, ["search", "cat", "-n", "999"], backend=fake)
    (_, params), = fake.calls
    assert params["limit"] == "50"


def test_item_accepts_a_deep_link(monkeypatch, capsys):
    fake = FakeBackend()
    payload = run_cli(monkeypatch, capsys, ["item", "https://arkivism.com/explore?item=met-39799&tab=all"], backend=fake)
    assert payload["id"] == "met-39799"
    assert payload["attribution_text"]


def test_suggest_prints_interpretation(monkeypatch, capsys):
    payload = run_cli(monkeypatch, capsys, ["suggest", "stary night"])
    assert payload["interpretation"]["suggested_query"] == "story night"
    assert payload["verdict"] == "ok"


def test_sources_limit_flag(monkeypatch, capsys):
    payload = run_cli(monkeypatch, capsys, ["sources", "-n", "3"])
    assert payload["count"] == 3 and len(payload["sources"]) == 3


def test_skills_get_core(monkeypatch, capsys):
    from arkivism_mcp.skill import SKILL

    main(["skills", "get", "core"])
    assert capsys.readouterr().out.strip() == SKILL.strip()


def test_runtime_errors_exit_1(monkeypatch, capsys):
    class Boom(FakeBackend):
        async def search(self, params):
            from arkivism_mcp.api import ArkivismError

            raise ArkivismError("rate limit reached (Retry-After 30s); wait and try again")

    with pytest.raises(SystemExit) as exc:
        run_cli(monkeypatch, capsys, ["search", "cat"], backend=Boom())
    assert exc.value.code == 1
    assert capsys.readouterr().err.startswith("arkivism: rate limit reached")


def test_usage_errors_exit_2(monkeypatch, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["search", "cat", "--aspect", "diagonal"])
    assert exc.value.code == 2


def test_status_prints_configuration(monkeypatch, capsys):
    payload = run_cli(monkeypatch, capsys, ["status"])
    assert payload["server"] == "arkivism"
    assert payload["base_url"] == "https://arkivism.com"
