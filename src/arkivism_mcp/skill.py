"""Agent skill text served by `arkivism skills`.

Keep this in a module so an editable install and a wheel both serve the same
text. Do not tell the agent to reconstruct commands from the README's MCP tables.
"""

SKILL = """\
---
name: arkivism
description: Search Arkivism for public-domain images and videos from museums and archives. Use when the user asks to find artwork, historical photos, archival film, a visual reference, or public-domain media, or to page through Arkivism results.
---

# arkivism

Search Arkivism: 4.5 million public-domain (CC0 or PD) images and videos from
museums and archives - Rijksmuseum, The Met, National Gallery of Art,
Smithsonian, NASA, Library of Congress and more. Results are JSON. Keep `thumb`,
`image`, and `url`.

Start here, then follow this file. `arkivism --help` lists every command.

## Search

```bash
arkivism search "storm at sea" -n 20
arkivism search "storm at sea" --video
arkivism search "storm at sea" --medium painting --source met --aspect portrait --from 1600 --to 1800
arkivism search "storm at sea" -n 20 --offset '<next_offset from the previous JSON>'
arkivism search            # no query: the browse feed the site opens with
```

Search is semantic: describe the scene, mood or subject ("fog over a harbor at
dawn"), not tags. Every result is free to download and reuse; each record keeps
`license`, and full records carry `attribution_text` ready to paste.

Search prints JSON. A page has `results` and, when another page exists,
`next_offset`. Pass that value to `--offset`. Stop when `next_offset` is absent.
The API stops returning new rows around 10,000 deep.

## Filters

| Flag | Values |
| --- | --- |
| `--medium` | painting, print, drawing, photograph, sculpture, map, diagram, object |
| `--video` / `--images` | video clips or still images |
| `--source` | archive code from `arkivism sources` (`met`, `nga`, `rijks`, `nasa`, ...) |
| `--aspect` | landscape, portrait, square |
| `--from YEAR` / `--to YEAR` | date range the work was made |

## Suggestions

The site renders suggestions under its search box; `arkivism suggest` returns
them without the full result set:

```bash
arkivism suggest "stary night"
```

The response carries the same `interpretation` the site shows - "Did you mean"
spelling suggestions, artist identity with tabs - plus `verdict` and `hint`.
When a search response includes `interpretation`, you can act on it:

- `suggested_query` / `corrected_query`: the site already searched the
  correction; pass `--no-correct` to force the typed spelling (`spell=off`).
- `artist_identity` and `tabs`: pass `--tab by --artist <artist_identity.id>`
  for works by that artist, `--tab about` for works depicting them.

A search page may also carry `hint: "filters_exclude_matches"` and `weak: true`
rows: the text matched but the filters did not. Relax a filter in that case.

## Other reads

```bash
arkivism item nga-123678           # description, tags, credit line, rights URL
arkivism similar nga-123678 -n 12  # visual neighbours
arkivism film prelinger:YourChan1972   # an archival film and its shots
arkivism sources                   # the 50+ archives, with codes and counts
arkivism image nga-123678 -o work.jpg  # download a thumbnail
```

`item` accepts a work id or an arkivism.com item URL. Video records carry a
`video` block (`preview`, `clip`, `poster`, `film_id`); `film_id` feeds
`arkivism film`.

## Failures

Errors go to stderr and start with `arkivism:`. A usage error exits 2. An
Arkivism or input error exits 1. The guest API is rate limited per session id;
if a call says to wait, wait and retry once instead of looping. There are no
accounts here: downloads of full-resolution originals on arkivism.com need the
website, but every `image`/`thumb`/`clip` URL in a record is freely fetchable.
"""

