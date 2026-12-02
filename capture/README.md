# Capture

`arkivism-api.har` records the API traffic this package was built from: every
`/search`, `/item/`, `/similar/`, `/film/` and `/api/sources` request the web app
sends, with real response bodies. `tests/test_api_contract.py` replays each
captured URL through the request builder, so a request that stops being
byte-for-byte identical to the site's own fails the suite.

The session ids in the capture are throwaway guest uuids the browser generated;
they carry no credentials.
