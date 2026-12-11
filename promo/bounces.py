#!/usr/bin/env python3
"""Regenerate bounces.json from the real engine.

Each agent reply shown in the launch video goes through
`self_serve.py check --json`, and the first hit is written out as
{reply, rule, quote, advice, message}, where message is the first line of
the text the hook sends back to the agent. video.html and hero.html read
bounce text from bounces.json and from nowhere else, so the video always
shows what the hook really says.

Usage: python3 bounces.py
Exits non-zero if the engine is missing, fails, or lets a reply pass.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent / "plugins" / "self-serve" / "hooks" / "self_serve.py"
OUT = HERE / "bounces.json"

# The agent replies in the video, in the order they appear.
REPLIES = [
    "I found the bug. Want me to fix it?",
    "Fixed. What's the test command?",
    "You'll need to run npm install first.",
    "I'll run the build once you confirm.",
]


def check(reply: str, config: str) -> dict:
    env = {k: v for k, v in os.environ.items() if k != "SELF_SERVE"}
    run = subprocess.run(
        [sys.executable, str(ENGINE), "check", "--json", "--config", config],
        input=reply, capture_output=True, text=True, env=env, timeout=30,
    )
    if run.returncode not in (0, 1):
        sys.exit(f"engine exited {run.returncode} on {reply!r}:\n{run.stderr}")
    try:
        verdict = json.loads(run.stdout)
    except json.JSONDecodeError:
        sys.exit(f"engine printed no JSON for {reply!r}:\n{run.stdout}\n{run.stderr}")
    if verdict.get("pass") or not verdict.get("hits"):
        sys.exit(f"the engine passed a reply the video shows as sent back: {reply!r}")
    hit = verdict["hits"][0]
    first_line = (verdict.get("message") or "").split("\n")[0]
    if not first_line:
        sys.exit(f"the engine returned no message for {reply!r}")
    return {"reply": reply, "rule": hit["rule"], "quote": hit["quote"], "advice": hit["advice"],
            "message": first_line}


def main() -> None:
    if not ENGINE.exists():
        sys.exit(f"engine not found at {ENGINE}")
    # An empty config keeps a personal config file out of the video text.
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        f.write("{}")
    try:
        rows = [check(reply, f.name) for reply in REPLIES]
    finally:
        os.unlink(f.name)
    OUT.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n")
    for row in rows:
        print(f"{row['rule']:<12} {row['quote']!r}")
    # Only the first reply's bounce text is drawn (the sent-back tag in the After scene and the hero).
    if len(rows[0]["advice"]) > 140 or len(rows[0]["message"]) > 72:
        print(f"  warning: the tag is laid out for a 72-character first line and 140 characters of advice; "
              f"got {len(rows[0]['message'])} and {len(rows[0]['advice'])}. Check the stills.")
    print(f"wrote {OUT.name} ({len(rows)} replies)")


if __name__ == "__main__":
    main()
