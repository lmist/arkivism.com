"""Command-line interface: every MCP tool as a subcommand that prints JSON.

Shares ``ArkivismApp`` with the MCP server, so the CLI and the tools answer from
the same backend with the same configuration (``ARKIVISM_*`` variables).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from . import package_version
from .api import ArkivismError
from .config import ASPECTS, MEDIA_CLASSES, TABS, Settings
from .server import SERVER_NAME, ArkivismApp, _clean_id


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="arkivism",
        description=(
            "Search Arkivism, 4M+ public-domain images and videos. Prints JSON. "
            "Agents: arkivism skills get core"
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {package_version()}")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--compact",
        action="store_true",
        default=argparse.SUPPRESS,
        help="print single-line JSON",
    )
    parser.set_defaults(compact=False)
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def add(name: str, help: str) -> argparse.ArgumentParser:
        return sub.add_parser(name, help=help, description=help, parents=[common])

    p = add("search", "search the catalogue (omit the query for the browse feed)")
    p.add_argument("query", nargs="?", help="describe the scene, mood or subject")
    p.add_argument("-n", "--limit", type=int, default=24, help="results per page, 1-50 (default 24)")
    p.add_argument("--offset", type=int, help="next_offset from the previous page")
    p.add_argument("--medium", dest="medium_class", choices=MEDIA_CLASSES, help="painting, print, ...")
    p.add_argument("--video", dest="media", action="store_const", const="video", help="only video clips")
    p.add_argument("--images", dest="media", action="store_const", const="image", help="only still images")
    p.add_argument("--source", help="archive code, see: arkivism sources")
    p.add_argument("--aspect", choices=ASPECTS, help="landscape, portrait or square")
    p.add_argument("--from", dest="date_start", type=int, metavar="YEAR", help="earliest year")
    p.add_argument("--to", dest="date_end", type=int, metavar="YEAR", help="latest year")
    p.add_argument("--tab", choices=TABS, help="all | by | about: artist search tabs")
    p.add_argument("--artist", help="artist id from an interpretation block, e.g. Q5582")
    p.add_argument("--no-correct", action="store_true", help="spell=off: keep the typed spelling")

    p = add("suggest", "what the search box suggests for a query (one search call)")
    p.add_argument("query")

    p = add("similar", "works that look like one work")
    p.add_argument("item", help="work id or arkivism.com item URL")
    p.add_argument("-n", "--limit", type=int, default=24)

    p = add("item", "full detail for one work")
    p.add_argument("item", help="work id or arkivism.com item URL")

    p = add("film", "one archival film and its shots")
    p.add_argument("film_id", help="film id like prelinger:YourChan1972")

    p = add("sources", "the archives and museums in the index")
    p.add_argument("-n", "--limit", type=int, help="print at most this many sources")

    p = add("image", "download a work's thumbnail image")
    p.add_argument("item", help="work id, thumb URL, or arkivism.com item URL")
    p.add_argument("-o", "--output", type=Path, help="output path (default <id>.jpg)")

    add("status", "show the resolved configuration")

    p = sub.add_parser("skills", help="print the agent skill for this CLI")
    p.add_argument("action", nargs="?")
    p.add_argument("name", nargs="?")
    return parser


def _print(payload, compact: bool) -> None:
    print(json.dumps(payload, indent=None if compact else 2, ensure_ascii=False))


def skills_command(argv: list[str]) -> None:
    from .skill import SKILL

    if argv and argv[0] in ("get",) and (len(argv) == 1 or argv[1] == "core"):
        print(SKILL)
        return
    if not argv or argv[0] == "list":
        print("core")
        return
    raise SystemExit(f"unknown skills command: {' '.join(argv)} (try: arkivism skills get core)")


async def _run(args: argparse.Namespace, app: ArkivismApp) -> object:
    if args.command == "search":
        return await app.search(
            query=args.query,
            medium_class=args.medium_class,
            media=args.media,
            source=args.source,
            aspect=args.aspect,
            date_start=args.date_start,
            date_end=args.date_end,
            tab=args.tab,
            artist=args.artist,
            no_correct=args.no_correct,
            limit=max(1, min(50, args.limit)),
            offset=args.offset,
        )
    if args.command == "suggest":
        return await app.suggest(args.query)
    if args.command == "similar":
        return await app.similar_works(_clean_id(args.item), max(1, min(50, args.limit)))
    if args.command == "item":
        return await app.get_item(_clean_id(args.item))
    if args.command == "film":
        return await app.get_film(args.film_id)
    if args.command == "sources":
        payload = await app.get_sources()
        if args.limit is not None:
            payload["sources"] = payload["sources"][: max(0, args.limit)]
            payload["count"] = len(payload["sources"])
        return payload
    if args.command == "image":
        data, fmt = await app.fetch_image(
            url=args.item if args.item.startswith("http") else None,
            item_id=None if args.item.startswith("http") else _clean_id(args.item),
        )
        if args.output is not None:
            target = args.output
        elif args.item.startswith("http"):
            target = Path(f"arkivism-image.{fmt}")
        else:
            target = Path(_clean_id(args.item).replace(":", "-") + "." + fmt)
        target.write_bytes(data)
        return {"saved": str(target), "bytes": len(data), "format": fmt}
    if args.command == "status":
        return app.status()
    raise SystemExit(f"unknown command: {args.command}")  # pragma: no cover - argparse owns this


async def _run_and_close(args: argparse.Namespace, app: ArkivismApp) -> object:
    try:
        return await _run(args, app)
    finally:
        await app.aclose()


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "skills":
        skills_command([part for part in (args.action, args.name) if part])
        return
    app = ArkivismApp(Settings.from_env())
    try:
        payload = asyncio.run(_run_and_close(args, app))
    except (ArkivismError, ValueError) as exc:
        print(f"arkivism: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    _print(payload, args.compact)


if __name__ == "__main__":
    main()
