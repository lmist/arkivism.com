# Arkivism

Search 4.5 million public-domain images and videos from museums and archives
from the command line. Agents should run `arkivism skills get core` and follow
that text. It matches this install.

```bash
uv tool install git+https://github.com/lmist/arkivism.com
arkivism search "storm at sea" -n 20
arkivism search "storm at sea" --video
arkivism search "storm at sea" --medium painting --source met --from 1600 --to 1800
arkivism search "storm at sea" -n 20 --offset '<next_offset from the previous JSON>'
arkivism suggest "stary night"
arkivism item nga-123678
arkivism similar nga-123678 -n 12
arkivism film prelinger:YourChan1972
arkivism sources
arkivism image nga-123678 -o work.jpg
arkivism skills get core
```

No account is needed: Arkivism answers public data only, and every work in the
index is CC0 or public domain. Each request carries an `X-Session` uuid - the
same header the web app sends - because the guest rate budget is counted per
session. One is generated and saved to `~/.config/arkivism-mcp/session` on first
use, so the CLI and the MCP server share one budget; `ARKIVISM_SESSION` pins
your own. The guest API is rate limited: if a call answers with a wait request,
wait and retry once instead of looping.

The same commands are MCP tools. `uv run arkivism-mcp` speaks MCP on stdin and
stdout.

## Request contract

The request contract was captured from a live browser session
(`capture/arkivism-api.har`) and is byte-for-byte identical to the traffic the
web app sends - see `tests/test_api_contract.py`, which replays every captured
`/search` URL through the request builder.

## Tools

| Tool | Purpose |
| --- | --- |
| `search_works` | semantic search, filters, pagination via `offset`; no `query` = the browse feed |
| `suggest` | the search box's own suggestions: spelling, artist identity, verdicts |
| `get_item` | full record: description, tags, credit line, rights URL, video block |
| `similar_works` | visually similar works |
| `get_film` | one archival film and its shots (`film_id` from a video record) |
| `get_sources` | the archives in the index: codes for the `source` filter, names, counts |
| `fetch_image` | downloads a thumbnail and returns it as MCP image content |
| `arkivism_status` | configuration and limits |

Search pages carry `verdict`, an optional `interpretation` (the suggestions the
site renders under the search box: `suggested_query`, `corrected_query`,
`artist_identity` with `tabs`), and sometimes `hint: "filters_exclude_matches"`
with `weak: true` rows. Pass `--no-correct` (`spell=off`) to force the typed
spelling; pass `--tab by --artist <id>` to search by an artist the
interpretation identified. Work ids come from results or from
`https://arkivism.com/explore?item=<id>` links.

## CLI

Every tool is also an `arkivism` subcommand that prints JSON, using the same
backend and `ARKIVISM_*` configuration as the server. `--compact` prints
single-line JSON. Errors go to stderr and start with `arkivism:`.

| Variable | Default | Meaning |
| --- | --- | --- |
| `ARKIVISM_BASE_URL` | `https://arkivism.com` | API base |
| `ARKIVISM_SESSION` | generated | the `X-Session` uuid |
| `ARKIVISM_TIMEOUT` | `30` | request timeout, seconds |
| `ARKIVISM_MAX_IMAGE_BYTES` | `41943040` | refuse images above this size |

## Setup

```bash
git clone https://github.com/lmist/arkivism.com && cd arkivism.com
uv sync
cp mcp.example.json mcp.json     # then point your client at `uv run arkivism-mcp`
uv run arkivism-mcp --check      # prints the resolved config and runs one search
```

Register it with any MCP client (Claude Code, Claude Desktop, Cursor, omp…):

```json
{
  "mcpServers": {
    "arkivism": {
      "command": "uv",
      "args": ["--directory", "/absolute/path/to/arkivism.com", "run", "arkivism-mcp"]
    }
  }
}
```

## Tests

```bash
uv run pytest            # offline: contract replay, normalization, CLI, server
ARKIVISM_LIVE=1 uv run pytest tests/test_live.py   # three live calls
```

`test_api_contract.py` replays the captured request URLs through the request
builder, and `test_normalize.py` runs the captured response bodies through the
normalizers - the same files the site answered with.
