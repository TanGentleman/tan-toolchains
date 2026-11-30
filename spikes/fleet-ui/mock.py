"""Mock fleet state for the UI spike. Shapes follow fleet/README.md; nothing here talks to fleetd."""

import time

NOW = time.time()
MIN, HOUR, DAY = 60, 3600, 86400

NODE = {
    "name": "tan-mbp",
    "url": "https://tan-mbp.tail3c2e1.ts.net",
    "you": "TanGentleman@github",
    "owners": ["TanGentleman@github"],
    "harnesses": ["pi-ctr"],
    "config": {"image": "pi-full:local", "egress": "standard", "model_url": "openrouter"},
    "max_turns": 2,
    "unreadable": {"m3x9": "line 41: exited outside run (written by an older fleetd?)"},
}

# Lines Pi printed, already folded the way ui.html folds them: text, tool calls, errors.
FIX_LINES = [
    ("text", "I'll read fleet/node/node.go to see how a turn is started and stopped."),
    ("tool", "read fleet/node/node.go", "723 lines"),
    ("tool", "grep -n 'SIGTERM\\|abort' fleet/node/*.go", "node.go:412 ... node.go:431 (6 matches)"),
    ("text", "Abort sends SIGTERM, then SIGKILL after 3 s. A stall timeout can reuse that path: track the time of the last out line and abort when it is older than StallAfter."),
    ("tool", "edit fleet/node/node.go", "+38 -4"),
    ("tool", "edit fleet/core/core.go", "+12 -1  (exited reason \"stalled\")"),
    ("tool", "bash: cd fleet && go test -race ./...", "ok core 1.2s, ok node 6.8s, ok store 0.4s"),
    ("text", "Tests pass. Adding a rules test for the new exit reason."),
    ("tool", "edit fleet/core/core_test.go", "+27"),
    ("tool", "bash: cd fleet && go test -race ./core", "ok core 1.3s"),
    ("text", "Done: turns with no output for 10 minutes (StallAfter) are aborted and recorded as exited, reason \"stalled\"."),
]


def turn(n, prompt, ago, phases, lines, *, code=0, reason="", commit="", push="", usage=(0, 0), running=False):
    return {
        "n": n, "prompt": prompt, "by": "TanGentleman@github", "t": NOW - ago,
        "phases": phases, "lines": lines, "code": code, "reason": reason,
        "commit": commit, "push": push, "usage": {"input": usage[0], "output": usage[1]},
        "running": running,
    }


def sessions():
    return [
        {
            "sid": "k7q2", "title": "Add a stall timeout to fleetd turns",
            "repo": "TanGentleman/tan-toolchains", "base": "container-bootstrap-8",
            "model": "thinkingmachines/inkling-2-small", "created": NOW - 40 * MIN, "fork_of": "",
            "turns": [
                turn(1, "Read fleet/README.md and propose where a stall timeout belongs. No code yet.", 40 * MIN,
                     [("vm", 3100), ("clone", 1800), ("pi", 94000), ("push", 1200)],
                     [("text", "It belongs in node.go next to abort, with the reason in core so the fold can check it.")],
                     commit="3f1c2a9e", usage=(48210, 2104)),
                turn(2, "Do it. Default 10 minutes, configurable, with a rules test.", 0,
                     [("vm", 2900), ("clone", 1700), ("pi", 0)], [], usage=(0, 0), running=True),
            ],
        },
        {
            "sid": "r2dd", "title": "Story page: tighten chapter 3",
            "repo": "TanGentleman/kranti-sandbox", "base": "main",
            "model": "thinkingmachines/inkling-2-small", "created": NOW - 3 * HOUR, "fork_of": "",
            "turns": [
                turn(1, "Chapter 3 on the story page repeats chapter 2. Cut it to five sentences.", 3 * HOUR,
                     [("vm", 3300), ("clone", 2600), ("pi", 141000), ("push", 1400)],
                     [("tool", "read convex/web.ts", "1180 lines"), ("tool", "edit convex/web.ts", "+9 -31"),
                      ("text", "Chapter 3 is five sentences now; the repeated proposal flow is gone.")],
                     commit="a91e0b44", usage=(91022, 3410)),
                turn(2, "Keep the PR row. Run npm test.", 2 * HOUR,
                     [("vm", 3000), ("clone", 2400), ("pi", 212000), ("push", 1300)],
                     [("tool", "bash: npm test", "212 passed"), ("text", "PR row restored; tests pass.")],
                     commit="c04d7f12", usage=(120400, 2210)),
                turn(3, "Good. Make the dates in the timeline column relative.", 12 * MIN,
                     [("vm", 2800), ("clone", 2300), ("pi", 167000), ("push", 1100)],
                     [("tool", "edit convex/web.ts", "+14 -6"), ("tool", "bash: npm test", "214 passed"),
                      ("text", "Dates read \"3 days ago\" with the full date in a title attribute. Two new tests.")],
                     commit="e7b20c31", usage=(133870, 2950)),
            ],
        },
        {
            "sid": "w4ze", "title": "Try google/gemini-4-neon on the zigpeek tests",
            "repo": "TanGentleman/tan-toolchains", "base": "container-bootstrap-8",
            "model": "google/gemini-4-neon", "created": NOW - 55 * MIN, "fork_of": "",
            "turns": [
                turn(1, "Run zig build test in zigpeek and fix any failure.", 55 * MIN,
                     [("vm", 3200), ("clone", 1900), ("pi", 2100), ("push", 900)],
                     [("error", "402: This request requires more credits, or fewer max_tokens. You requested up to 942365 tokens, but can only afford 260444.")],
                     code=1, reason="model call failed (stopReason error)", commit="5d0e9a77", usage=(0, 0)),
            ],
        },
        {
            "sid": "p8ns", "title": "Record a fresh image fixture",
            "repo": "TanGentleman/tan-toolchains", "base": "container-bootstrap-8",
            "model": "thinkingmachines/inkling-2-small", "created": NOW - 5 * HOUR, "fork_of": "",
            "turns": [
                turn(1, "Write a debug note with the env you see, then commit it.", 5 * HOUR,
                     [("vm", 3000), ("clone", 1800), ("pi", 38000), ("push", 400)],
                     [("tool", "bash: env > debug-env.txt", ""), ("text", "Saved the environment to debug-env.txt.")],
                     push="refused: debug-env.txt looks like it holds a GitHub token", usage=(22010, 640)),
            ],
        },
        {
            "sid": "h1sc", "title": "Explain the egress lock in three sentences",
            "repo": "", "base": "", "model": "thinkingmachines/inkling-2-small",
            "created": NOW - 26 * MIN, "fork_of": "",
            "turns": [
                turn(1, "Explain the egress lock in three sentences for a new user.", 26 * MIN,
                     [("vm", 2700), ("pi", 18000)],
                     [("text", "Pi's VM sits on a host-only network. iptables inside the VM allows only the proxy's port, then the VM drops the rights to change that. The proxy tunnels GitHub and adds your OpenRouter key, and refuses every other host.")],
                     usage=(8102, 190)),
            ],
        },
        {
            "sid": "r9fk", "title": "Story page: tighten chapter 3 (fork: one paragraph)",
            "repo": "TanGentleman/kranti-sandbox", "base": "fleet/r2dd",
            "model": "thinkingmachines/inkling-2-small", "created": NOW - 2 * DAY, "fork_of": "r2dd",
            "turns": [
                turn(1, "Same, but one paragraph.", 2 * DAY,
                     [("vm", 3400), ("clone", 2500), ("pi", 98000), ("push", 1300)],
                     [("text", "Chapter 3 is one paragraph.")], commit="0be4d1f8", usage=(70210, 1840)),
            ],
        },
        {
            "sid": "v9ab", "title": "Sketch v9 abstractions (scratch)",
            "repo": "", "base": "", "model": "thinkingmachines/inkling-2-small",
            "created": NOW - 3 * DAY, "fork_of": "",
            "turns": [
                turn(1, "List what fleetd and pic duplicate today.", 3 * DAY,
                     [("vm", 2600), ("pi", 61000)],
                     [("text", "Both resolve image, egress and model_url ...")], code=143,
                     reason="aborted", usage=(30110, 900)),
            ],
        },
    ]
