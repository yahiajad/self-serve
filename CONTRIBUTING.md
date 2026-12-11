# Contributing

self-serve is one file, [`plugins/self-serve/hooks/self_serve.py`](plugins/self-serve/hooks/self_serve.py), written against the Python standard library. Keep it that way, so anyone can read a rule in a minute and the hook installs with nothing else.

## Run the tests

```
python3 -m unittest discover -s tests
```

The hook supports Python 3.8. The example GitHub Actions workflow in `tests/github-actions.example.yml` covers Linux, macOS and Windows.

## Fix a misjudged reply

1. Save the reply to a file and run `python3 plugins/self-serve/hooks/self_serve.py check --json < reply.txt` to see which rule matched and which sentence it quoted.
2. Add the reply to the test fixtures in `tests/`, rewritten so it holds nothing private. A reply that was sent back by mistake goes in as a must-pass case, and a handoff that got through goes in as a must-bounce case.
3. Change the pattern until the new case and every old case pass.

## The precision rule

A false positive costs a user's trust faster than a missed handoff does, because it interrupts work that was fine. So a new pattern, or a wider one, needs fixtures on both sides before it merges:

- must-bounce replies that show the handoff it catches, and
- must-pass replies that look similar and are fine, such as an honest report of a limit or a confirmation before a risky act.

When a pattern cannot tell those apart, leave it out.

## Rules that never change

- A bounce must never push an agent toward a destructive, paid, public or binding action. Replies that confirm one of those pass.
- The hook fails open. Any error lets the reply through.
- The hook makes no model call and no network request, and it imports nothing outside the standard library.
- The log holds rule ids and times, never reply text.
- Fixtures are written fresh. Never paste a real transcript, a key or anyone's private text into a test or an issue.

## Releases

Bump `version` in `plugins/self-serve/.claude-plugin/plugin.json` with every change to the plugin folder. Claude Code keeps installed copies on the version they were installed at until that number changes.

## The eval

`eval/install_check.sh` installs the plugin into a throwaway profile and checks that the three hooks register. `python3 eval/run.py --dry-run` builds the task repos with no model call. `python3 eval/run.py` runs every task with and without the plugin on a small model, which spends real tokens, so read the notes at the top of the file first.
