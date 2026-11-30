#!/usr/bin/env python3
"""fleet UI spike: htmx pages over mock data (mock.py). Loopback only; no fleetd."""

import html
import itertools
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import mock

HERE = os.path.dirname(os.path.abspath(__file__))
STEP = float(os.environ.get("MOCK_STEP", "2.5"))  # seconds between mock Pi lines
SESSIONS = {}
LIVE = {}  # sid -> (started, script) for running turns
ids = (f"n{i:03d}" for i in itertools.count(1))
e = html.escape


def reset():
    SESSIONS.clear()
    LIVE.clear()
    for s in mock.sessions():
        SESSIONS[s["sid"]] = s
    LIVE["k7q2"] = (time.time() - 2 * STEP - 5, mock.FIX_LINES)


def ago(t):
    d = max(0, time.time() - t)
    if d < 60:
        return "just now"
    for unit, n in (("day", 86400), ("h", 3600), ("min", 60)):
        if d >= n:
            v = int(d // n)
            return f"{v} {unit}{'s' if unit == 'day' and v > 1 else ''} ago"


def secs(ms):
    s = ms / 1000
    return f"{s:.1f} s" if s < 60 else f"{int(s // 60)}:{int(s % 60):02d}"


def tok(n):
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def advance(s):
    """Move a running mock turn forward by wall time."""
    if s["sid"] not in LIVE:
        return
    started, script = LIVE[s["sid"]]
    t = s["turns"][-1]
    el = time.time() - started
    boot = sum(ms for p, ms in t["phases"] if p != "pi") / 1000
    shown = max(0, min(len(script), int((el - boot) / STEP)))
    t["lines"] = list(script[:shown])
    pi_ms = int(max(0, el - boot) * 1000)
    t["phases"] = [p for p in t["phases"] if p[0] in ("vm", "clone")] + [("pi", pi_ms)]
    t["usage"] = {"input": 9000 * shown, "output": 260 * shown}
    if shown == len(script) and el - boot > (len(script) + 1) * STEP:
        t["phases"].append(("push", 1200))
        if s["repo"]:
            t["commit"] = f"{abs(hash((s['sid'], t['n']))) % 16**8:08x}"
        t["running"] = False
        del LIVE[s["sid"]]


def status(s):
    advance(s)
    if not s["turns"]:
        return "idle"
    t = s["turns"][-1]
    if t["running"]:
        return "running"
    if t["push"] or (t["code"] and t["reason"] != "aborted"):
        return "failed"
    if t["reason"] == "aborted" or time.time() - t["t"] > 86400:
        return "idle"
    return "yours"


LABEL = {"running": "Running", "yours": "Your turn", "failed": "Failed", "idle": "Idle"}


def where(s, short=False):
    if not s["repo"]:
        return '<span class="scratch">scratch</span>'
    repo = s["repo"].split("/")[1] if short else s["repo"]
    return f'{e(repo)} <span class="dim">→</span> <code>fleet/{e(s["sid"])}</code>'


def usage(s):
    i = sum(t["usage"]["input"] for t in s["turns"])
    o = sum(t["usage"]["output"] for t in s["turns"])
    return i, o


def last_line(s, st):
    t = s["turns"][-1] if s["turns"] else None
    if not t:
        return '<span class="dim">no turns yet</span>'
    if st == "running":
        phase, ms = t["phases"][-1]
        return f'turn {t["n"]} · <b>{phase}</b> {secs(ms)} · {len(t["lines"])} lines'
    if t["push"]:
        return f'<span class="err">push {e(t["push"])}</span>'
    if t["code"] and t["reason"] != "aborted":
        return f'<span class="err">exit {t["code"]}: {e(t["reason"])}</span>'
    if t["reason"] == "aborted":
        return f'turn {t["n"]} aborted · {ago(t["t"])}'
    pushed = f' · pushed <code>{e(t["commit"][:7])}</code>' if t["commit"] else ""
    return f'turn {t["n"]}{pushed} · {ago(t["t"])}'


def card(s):
    st = status(s)
    poll = f' hx-get="/frag/card/{s["sid"]}" hx-trigger="every 2s" hx-swap="outerHTML"' if st == "running" else ""
    i, o = usage(s)
    fork = f' <span class="chip">fork of {e(s["fork_of"])}</span>' if s["fork_of"] else ""
    return f'''<a class="card {st}" href="/s/{s["sid"]}"{poll}>
  <div class="row"><span class="dot {st}"></span><b class="title">{e(s["title"])}</b></div>
  <div class="sub">{where(s, short=True)}{fork}</div>
  <div class="sub">{last_line(s, st)}</div>
  <div class="foot"><span>{e(s["model"].split("/")[-1])}</span><span>{tok(i)} in · {tok(o)} out</span></div>
</a>'''


def metrics():
    by = {k: 0 for k in LABEL}
    i = o = ms = 0
    for s in SESSIONS.values():
        by[status(s)] += 1
        for t in s["turns"]:
            if time.time() - t["t"] < 86400:
                i += t["usage"]["input"]
                o += t["usage"]["output"]
                ms += sum(m for _, m in t["phases"])
    slots = mock.NODE["max_turns"]
    cells = [
        ("Running", f'{by["running"]}<small>/{slots} slots</small>', "running"),
        ("Your turn", by["yours"], "yours"),
        ("Failed", by["failed"], "failed"),
        ("Tokens, 24 h", f"{tok(i)}<small> in · {tok(o)} out</small>", ""),
        ("Turn time, 24 h", f"{ms // 3600000} h {ms // 60000 % 60} min" if ms >= 3600000 else f"{ms // 60000} min", ""),
    ]
    return '<div class="metrics" id="metrics">' + "".join(
        f'<div class="metric {c}"><span>{k}</span><b>{v}</b></div>' for k, v, c in cells) + "</div>"


def board():
    groups = {k: [] for k in LABEL}
    for s in sorted(SESSIONS.values(), key=lambda s: -(s["turns"][-1]["t"] if s["turns"] else s["created"])):
        groups[status(s)].append(s)
    out = []
    for k, label in LABEL.items():
        cards = "".join(card(s) for s in groups[k]) or '<p class="empty">Nothing here.</p>'
        out.append(f'<section class="group"><h2>{label} <span class="count">{len(groups[k])}</span></h2><div class="cards">{cards}</div></section>')
    bad = "".join(f'<li><code>{e(sid)}</code> {e(why)}</li>' for sid, why in mock.NODE["unreadable"].items())
    if bad:
        out.append(f'<section class="group"><h2>Unreadable <span class="count">{len(mock.NODE["unreadable"])}</span></h2><ul class="unreadable">{bad}</ul></section>')
    return "".join(out)


def hint(repo):
    if repo.strip():
        return f"Each turn clones <b>{e(repo.strip())}</b> and pushes to <b>fleet/&lt;session&gt;</b>."
    return "<b>No repo: scratch.</b> Files Pi writes are gone after each turn; only the transcript is kept."


def home():
    cfg = mock.NODE["config"]
    return f'''<details class="spawn" id="spawn"><summary>New session</summary>
<form hx-post="/spawn" hx-target="#flash">
  <label>Repo <input name="repo" placeholder="owner/repo (blank: scratch)" autocapitalize="off"
    hx-get="/frag/hint" hx-trigger="input changed delay:150ms" hx-target="#hint"></label>
  <label>Branch <input name="branch" placeholder="default branch" autocapitalize="off"></label>
  <label>Model <input name="model" list="models" placeholder="settings.json default"></label>
  <label class="wide">Prompt <textarea name="prompt" rows="3" placeholder="First prompt (blank: create without a turn)"></textarea></label>
  <p class="hint wide" id="hint">{hint("")}</p>
  <div class="wide bar"><button class="primary">Spawn</button>
    <span class="dim">runs on {e(cfg["image"])} · egress {e(cfg["egress"])}</span></div>
</form>
<datalist id="models"><option>thinkingmachines/inkling-2-small</option><option>google/gemini-4-neon</option></datalist>
</details>
<div hx-get="/frag/metrics" hx-trigger="every 3s" hx-swap="innerHTML">{metrics()}</div>
<div id="board" hx-get="/frag/board" hx-trigger="every 5s" hx-swap="innerHTML">{board()}</div>'''


PHASE = {"vm": "VM start", "clone": "clone", "pi": "Pi", "push": "push"}


def phasebar(t):
    total = sum(ms for _, ms in t["phases"]) or 1
    segs = "".join(f'<span class="ph {p}" style="flex-grow:{max(ms, total * 0.04):.0f}" title="{PHASE[p]} {secs(ms)}"></span>' for p, ms in t["phases"])
    legend = " · ".join(f'<span class="key {p}"></span>{PHASE[p]} {secs(ms)}' for p, ms in t["phases"])
    return f'<div class="phases">{segs}</div><div class="legend">{legend}</div>'


def line(item):
    k = item[0]
    if k == "tool":
        res = f'<span class="res">{e(item[2])}</span>' if item[2] else ""
        return f'<li class="ln tool"><code>{e(item[1])}</code>{res}</li>'
    return f'<li class="ln {k}">{e(item[1])}</li>'


def turn_html(s, t, last):
    running = t["running"]
    poll = f' hx-get="/s/{s["sid"]}/turn/{t["n"]}" hx-trigger="every 2s" hx-swap="outerHTML"' if running else ""
    if running:
        end = '<span class="live">running</span>'
    elif t["push"]:
        end = f'<span class="err">push {e(t["push"])}</span>'
    elif t["code"]:
        end = f'<span class="err">exit {t["code"]} · {e(t["reason"])}</span>'
    elif t["commit"]:
        end = f'pushed <code>{e(t["commit"][:7])}</code> <a href="#" class="dim">compare</a>'
    else:
        end = "exit 0 · nothing to push" if s["repo"] else "exit 0 · scratch"
    lines = "".join(line(x) for x in t["lines"]) or '<li class="ln dim">waiting for Pi…</li>'
    u = t["usage"]
    return f'''<details class="turn" id="turn-{t["n"]}"{" open" if last else ""}{poll}>
<summary><span class="n">{t["n"]}</span><span class="prompt">{e(t["prompt"])}</span><span class="when">{ago(t["t"])}</span></summary>
{phasebar(t)}
<div class="end"><span>{end}</span><span class="dim">{tok(u["input"])} in · {tok(u["output"])} out</span></div>
<ul class="lines">{lines}</ul>
</details>'''


def composer(s):
    st = status(s)
    dis = " disabled" if st == "running" else ""
    note = "A turn is running. Send when it ends (one turn at a time)." if dis else (
        "Each send is one turn: fresh VM, clone, Pi, push." if s["repo"] else "Scratch: one turn, nothing but the transcript kept.")
    return f'''<div id="composer" hx-get="/s/{s["sid"]}/composer" hx-trigger="turn-ended from:body" hx-swap="outerHTML">
<form class="composer" hx-post="/s/{s["sid"]}/input" hx-target="#flash">
<textarea name="text" rows="2" placeholder="Next prompt" required{dis}></textarea>
<div class="bar"><button class="primary"{dis}>Send</button><span class="dim">{note}</span></div>
</form></div>'''


def session(s):
    st = status(s)
    i, o = usage(s)
    chips = [f'<span class="chip {st}"><span class="dot {st}"></span>{LABEL[st]}</span>',
             f'<span class="chip">{where(s)}</span>']
    if s["base"]:
        chips.append(f'<span class="chip">base <code>{e(s["base"])}</code></span>')
    chips.append(f'<span class="chip">{e(s["model"])}</span>')
    if s["fork_of"]:
        chips.append(f'<a class="chip" href="/s/{e(s["fork_of"])}">fork of {e(s["fork_of"])}</a>')
    abort = f'<button hx-post="/s/{s["sid"]}/abort" hx-target="#flash" class="danger">Abort</button>' if st == "running" else ""
    turns = "".join(turn_html(s, t, k == len(s["turns"]) - 1) for k, t in enumerate(s["turns"]))
    return f'''<p class="crumbs"><a href="/">← sessions</a></p>
<h1 class="stitle">{e(s["title"])}</h1>
<div class="chips">{"".join(chips)}</div>
<div class="bar actions">{abort}<button hx-post="/s/{s["sid"]}/fork" hx-target="#flash">Fork</button>
<a class="button" href="/s/{s["sid"]}/raw">Raw log</a><span class="dim">{len(s["turns"])} turns · {tok(i)} in · {tok(o)} out · started {ago(s["created"])}</span></div>
<div class="turns">{turns or '<p class="empty">No turns yet. Send the first prompt.</p>'}</div>
{composer(s)}'''


def raw(s):
    seq = itertools.count(1)
    rows = [f'{{"seq":{next(seq)},"sid":"{s["sid"]}","kind":"created","by":"TanGentleman@github"}}']
    for t in s["turns"]:
        rows.append(f'{{"seq":{next(seq)},"run":{t["n"]},"kind":"input","data":{{"text":{e(repr(t["prompt"]))},"config":{{"image":"pi-full:local","egress":"standard"}}}}}}')
        for x in t["lines"]:
            rows.append(f'{{"seq":{next(seq)},"run":{t["n"]},"kind":"out","data":"{{\\"type\\":\\"message_end\\",...}}"}}  <span class="dim"># {e(x[1][:60])}</span>')
        if not t["running"]:
            rows.append(f'{{"seq":{next(seq)},"run":{t["n"]},"kind":"exited","data":{{"code":{t["code"]},"commit":"{t["commit"]}"}}}}')
    return f'''<p class="crumbs"><a href="/s/{s["sid"]}">← {e(s["title"])}</a></p>
<h1 class="stitle">events.jsonl <span class="dim">({len(rows)} lines, mock)</span></h1>
<pre class="raw">{"<br>".join(rows)}</pre>'''


def node_page():
    n = mock.NODE
    cfg = n["config"]
    rows = [("Name", e(n["name"])), ("URL", f'<code>{e(n["url"])}</code>'), ("You", e(n["you"])),
            ("Owners", ", ".join(e(x) for x in n["owners"])), ("Harness", ", ".join(n["harnesses"])),
            ("Turn slots", str(n["max_turns"])), ("Image", f'<code>{e(cfg["image"])}</code>'),
            ("Egress", f'<code>{e(cfg["egress"])}</code> · GitHub tunnel, OpenRouter with the real key added by pi-proxy'),
            ("Model URL", f'<code>{e(cfg["model_url"])}</code>')]
    table = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in rows)
    return f'''<p class="crumbs"><a href="/">← sessions</a></p><h1 class="stitle">Node</h1>
<table class="kv">{table}</table>
<p class="hint">Every turn runs with this config; it is recorded on the turn's input event. Change it with <code>run.sh</code> flags and restart <code>pic serve</code>.</p>'''


def page(title, body):
    n = mock.NODE
    return f'''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} · fleet</title><link rel="stylesheet" href="/style.css">
<script src="https://unpkg.com/htmx.org@2.0.11/dist/htmx.min.js" integrity="sha384-2OatzQy1H+Zd/IIrjr1TcuDGqLXeHhbooAyJY1KdQMKnr4LZ22k31GBLdYKHmVjg" crossorigin="anonymous"></script>
<header class="top"><div class="in"><a href="/" class="brand">fleet</a><a href="/node" class="nodelink"><span class="dot running"></span>{e(n["name"])}</a><span class="who">{e(n["you"])}</span></div></header>
<div id="flash"></div>
<main>{body}</main>
<footer class="dim">mock data · spikes/fleet-ui</footer>
</html>'''


def new_turn(s, text):
    t = mock.turn(len(s["turns"]) + 1, text, 0, [("vm", 2900)] + ([("clone", 1800)] if s["repo"] else []) + [("pi", 0)],
                  [], running=True)
    s["turns"].append(t)
    LIVE[s["sid"]] = (time.time(), mock.FIX_LINES[:5])


def running_count():
    return sum(1 for s in SESSIONS.values() if status(s) == "running")


def flash(msg, kind="err"):
    return f'<div class="flash {kind}" hx-on:click="this.remove()">{msg}<span class="x">×</span></div>'


class H(BaseHTTPRequestHandler):
    def send(self, body, code=200, ctype="text/html; charset=utf-8", headers=None):
        b = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass

    def form(self):
        n = int(self.headers.get("Content-Length") or 0)
        return {k: v[0] for k, v in parse_qs(self.rfile.read(n).decode(), keep_blank_values=True).items()}

    def do_GET(self):
        u = urlsplit(self.path)
        p = u.path.rstrip("/") or "/"
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        parts = p.strip("/").split("/")
        if p == "/style.css":
            with open(os.path.join(HERE, "style.css")) as f:
                return self.send(f.read(), ctype="text/css")
        if p == "/":
            return self.send(page("sessions", home()))
        if p == "/node":
            return self.send(page("node", node_page()))
        if p == "/frag/board":
            return self.send(board())
        if p == "/frag/metrics":
            return self.send(metrics())
        if p == "/frag/hint":
            return self.send(hint(q.get("repo", "")))
        if parts[0] == "frag" and len(parts) == 3 and parts[2] in SESSIONS:
            return self.send(card(SESSIONS[parts[2]]))
        if parts[0] == "s" and len(parts) >= 2 and parts[1] in SESSIONS:
            s = SESSIONS[parts[1]]
            if len(parts) == 2:
                return self.send(page(s["title"], session(s)))
            if parts[2:] == ["raw"]:
                return self.send(page("raw", raw(s)))
            if parts[2:] == ["composer"]:
                return self.send(composer(s))
            if parts[2] == "turn" and len(parts) == 4:
                advance(s)
                t = s["turns"][int(parts[3]) - 1]
                hdr = {} if t["running"] else {"HX-Trigger": "turn-ended"}
                return self.send(turn_html(s, t, True), headers=hdr)
        self.send(page("not found", '<p class="empty">No such page or session.</p>'), 404)

    def do_POST(self):
        parts = urlsplit(self.path).path.strip("/").split("/")
        if parts == ["mock", "reset"]:
            reset()
            return self.send("ok\n", ctype="text/plain")
        f = self.form()
        if parts == ["spawn"]:
            if f.get("prompt", "").strip() and running_count() >= mock.NODE["max_turns"]:
                return self.send(flash(f"<b>503</b> Node busy: its {mock.NODE['max_turns']} turn slots are running. Try again when one ends."))
            sid = next(ids)
            SESSIONS[sid] = {"sid": sid, "title": (f.get("prompt") or "untitled")[:60], "repo": f.get("repo", "").strip(),
                             "base": f.get("branch", "").strip() or ("main" if f.get("repo", "").strip() else ""),
                             "model": f.get("model", "").strip() or "thinkingmachines/inkling-2-small",
                             "created": time.time(), "fork_of": "", "turns": []}
            if f.get("prompt", "").strip():
                new_turn(SESSIONS[sid], f["prompt"])
            return self.send("", headers={"HX-Redirect": f"/s/{sid}"})
        if parts[0] == "s" and len(parts) == 3 and parts[1] in SESSIONS:
            s = SESSIONS[parts[1]]
            if parts[2] == "input":
                if status(s) == "running":
                    return self.send(flash("<b>409</b> A turn is already running in this session."))
                if running_count() >= mock.NODE["max_turns"]:
                    return self.send(flash(f"<b>503</b> Node busy: its {mock.NODE['max_turns']} turn slots are running."))
                new_turn(s, f.get("text", ""))
                return self.send("", headers={"HX-Refresh": "true"})
            if parts[2] == "abort" and s["sid"] in LIVE:
                del LIVE[s["sid"]]
                t = s["turns"][-1]
                t.update(running=False, code=143, reason="aborted")
                return self.send("", headers={"HX-Refresh": "true"})
            if parts[2] == "fork":
                sid = next(ids)
                SESSIONS[sid] = dict(s, sid=sid, title=s["title"] + " (fork)", fork_of=s["sid"],
                                     base=f"fleet/{s['sid']}" if s["repo"] else "", created=time.time(), turns=[])
                return self.send("", headers={"HX-Redirect": f"/s/{sid}"})
        self.send(flash("Not found."), 404)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 7434
    reset()
    print(f"fleet UI spike on http://127.0.0.1:{port}/  (mock data; Ctrl-C stops)")
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
