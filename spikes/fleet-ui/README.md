# fleet UI spike

An htmx mock of the fleet phone UI, on made-up data, to settle layout and UX
before v9 decides the real API and abstractions. It does not talk to `fleetd`.

```sh
python3 spikes/fleet-ui/serve.py         # http://127.0.0.1:7434/ ; Ctrl-C stops
curl -X POST 127.0.0.1:7434/mock/reset   # back to the starting data
```

Python 3 standard library only. The page loads htmx 2.0.11 from unpkg (pinned,
with SRI), so the browser needs the network; the server binds loopback only.

| File | What |
|---|---|
| `mock.py` | the node and seven sessions, shaped like `fleet/README.md` (turns, `exited` reasons, push refusals, an unreadable session) |
| `serve.py` | pages and htmx fragments; the running turn advances one Pi line every `MOCK_STEP` seconds (2.5) |
| `style.css` | light and dark, phone first |

Pages: `/` (metrics and a board grouped as Running, Your turn, Failed, Idle),
`/s/<sid>` (one card per turn with its phases, exit and push, plus the
composer), `/s/<sid>/raw`, `/node`. Spawn, send, abort and fork work against
the mock, including the 409 and 503 refusals.

Mock-only ideas the real API does not have yet: per-turn phases (VM start,
clone, Pi, push), "your turn" as a status, and a node-wide snapshot for the
metrics.
