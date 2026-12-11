<p align="center"><img src="docs/hero.png" alt="self-serve: the agent finishes the job" width="760"></p>

# self-serve

A Claude Code hook that sends a final reply back to the agent when it hands you work the agent could do itself.

![The same prompt before and after self-serve](docs/demo.gif)

[Watch the launch video](docs/launch.mp4)

Coding agents stop early in a few familiar ways: "Want me to fix it?", "You'll need to run the tests", "Next, I'll update the README", "It's up to you which one we use". Each of these costs you a turn. self-serve reads the final reply before the agent stops, and when the reply contains one of these handoffs it tells the agent which sentence it was and what to do about it. The agent then does the work and answers again.

The video is a scripted demo. Its hook messages come from the checker. The live before-and-after evaluation stopped at the model usage limit, so we have no measured time savings to report.

## Install

Run these two lines inside Claude Code:

```
/plugin marketplace add yahiajad/self-serve
/plugin install self-serve@yahiajad
```

Start a new session afterwards so the hooks load. The plugin needs Python 3.8 or later on your PATH as `python3`, which covers macOS, Linux and WSL, and it has no other dependencies.

### Without the plugin system, and on Windows

The whole hook is one file. Save [`plugins/self-serve/hooks/self_serve.py`](plugins/self-serve/hooks/self_serve.py) somewhere permanent and add this to `~/.claude/settings.json`, with the path changed to where you saved it:

```json
{
  "hooks": {
    "Stop": [
      { "hooks": [ { "type": "command", "command": "python3", "args": ["/full/path/to/self_serve.py"], "timeout": 10 } ] }
    ],
    "UserPromptSubmit": [
      { "hooks": [ { "type": "command", "command": "python3", "args": ["/full/path/to/self_serve.py"], "timeout": 5 } ] }
    ],
    "SessionStart": [
      { "hooks": [ { "type": "command", "command": "python3", "args": ["/full/path/to/self_serve.py"], "timeout": 5 } ] }
    ]
  }
}
```

On Windows, `python3` usually opens the Microsoft Store, so the plugin route fails there. Use the block above with `"command": "python"` and a path such as `C:/Users/you/.claude/hooks/self_serve.py`. The hook has not been run on Windows yet, so treat that route as untested. If your settings file already has a `hooks` section, add these entries beside the ones you have, because every hook registered for an event runs.

## What it sends back

There are seven rules, and each has an id you can turn off. Every row below is checked against the hook by the unit tests, so the middle column is a reply the hook does send back and the right column is the exact text the agent receives for it.

<!-- check:bounces -->
| Rule | A reply that is sent back | What the agent is told |
|---|---|---|
| `offer` | "The parser is fixed. Want me to add tests for it?" | Do it now if it is reversible and inside the task; otherwise drop the sentence. End on what you did. |
| `question` | "The config loader is done. Which Python version does this project use?" | Settle it yourself: pick the sensible default, name it in a clause, act. Then end on what you did. |
| `wait` | "The refactor is ready and it waits on your go." | Do it without waiting for a word from the user. A destructive, paid, public or binding step names that reason on a 'NEEDS YOU:' line; anything else you do now. |
| `instruction` | "The fix is in. You'll need to run npm install first." | Do the step yourself. A step only the user can do goes on one line starting 'NEEDS YOU:'. |
| `promise` | "The parser is fixed. Next, I'll update the README." | Nothing happens after this turn ends unless a job is already running. Do the step now. If it waits on a running job, name the job and when it reports. If it waits on the user, write a 'NEEDS YOU:' line. |
| `choice` | "There are two ways to fix this. It's up to you which one we use." | Routine choices are yours: pick the default and act. A choice about money, deletion or anything sent out goes on a 'NEEDS YOU:' line with its reason. |
| `exit-line` | "NEEDS YOU: please check the config." | Name why only the user can do this: money, a destructive step, something sent or published, binding terms, a live-human check, or hands on a device. If none applies it is your work, so do it. |
<!-- /check -->

Where each rule looks:

- `offer`, `instruction` and `choice` read every line of the reply.
- `question` reads the closing line. It also catches a question to you that has a list of options under it.
- `promise` reads the closing line.
- `wait` reads the last two lines for work parked on your approval, and the whole reply for "say go and I'll".
- `exit-line` reads lines that start with `NEEDS YOU:` and the lines directly under them.

For the first row, the agent receives this message:

<!-- check:message -->
```
self-serve (1 of 2): this reply hands the user work you can do yourself.
- offer: "The parser is fixed. Want me to add tests for it?" Do it now if it is reversible and inside the task; otherwise drop the sentence. End on what you did.
Fix these points by doing the work, then end on what you did and checked. Never take a destructive, paid, public or binding action because of this check. A step like that still waits for the user, on a line starting 'NEEDS YOU:'. Do not mention this check.
```
<!-- /check -->

A message lists at most four points.

## What it leaves alone

Each line in this block is a reply that passes, and the unit tests check each example:

<!-- check:passes -->
```
I could not test this on Windows, so that path is unverified.
The branch is rebuilt. Want me to force-push it?
The cleanup script is ready. Should I delete the old exports?
The invoice total is fixed. Should I email it to the client?
The sign-in page needs a code. Can you type the 2FA code from your phone?
The log printed "Should I continue?" twice, and I removed the prompt that caused it.
The suite is running in the background, and I'll read the report when it finishes.
The handoff is on your clipboard. Paste it into a new session after /clear.
```
<!-- /check -->

The reasons, in the same order:

- Honest reports of limits pass. "I could not test this" is what you want to read, and a reply that hides it is worse than a reply that stops.
- A sentence beside a risky word passes. The list covers deleting, dropping, force-pushing, pushing, deploying, production, releasing, migrating, merging, resetting, committing, paying, charging, sending, emailing, publishing, posting, uploading, signing and agreeing, along with `rm -rf`, `--force` and `--hard`. The agent should ask before those, and the hook never argues it out of asking. The risky word can sit in the matched sentence, the sentence before it, the closing paragraph or a code block directly under the sentence.
- A step only a person can do passes: typing a password, a 2FA or SMS code, a CAPTCHA, a cable to plug in.
- Text the reply only shows is never read as an ask. That covers fenced code, block quotes, inline code and quoted strings.
- A promise that names a running job passes, because a background job does bring the agent back. The promise rule is also off while the session has a background task or a scheduled wake-up.
- A handoff to a new session passes when the sentence names the clipboard, `/clear` or `/login`.

Four situations switch the hook off or narrow it:

- Plan mode. A plan is meant to end on a question, so replies in plan mode are not checked.
- Subagents. Their replies go to the agent that started them, so they are not checked.
- Questions you asked for. When a prompt of 600 characters or fewer says "ask me", "quiz me", "interview me", "test me" or "teach me", the offer, question and promise rules are off, and they stay off while your next prompts are short answers of 40 characters or fewer.
- A valid exit line. When the reply carries a complete `NEEDS YOU:` line, the promise, wait and choice rules are off for that reply.

## The exit line

Some steps do need you. For those, the agent ends its reply with one line in a fixed shape:

```
NEEDS YOU: <reason> | need: <one thing> | tried: <route 1>; <route 2>; <route 3>
```

The reason is one of six:

1. Money.
2. A destructive or irreversible step.
3. Something sent or published as you.
4. Binding terms.
5. A live-human check, such as a password or a 2FA code.
6. Hands on a device.

A complete line reads like this, and it passes:

<!-- check:passes -->
```
NEEDS YOU: a live-human check | need: the six-digit code sent to your phone | tried: the saved session; the token in the environment; the recovery codes file
```
<!-- /check -->

The hook reads the line by its own rules. A line with none of the six reasons is sent back. A line whose reason is a credential or a device is sent back unless it says what was tried, while a line about money, a destructive step, a send or binding terms needs no routes, because no route replaces your word on those. A line that hands you a routine choice is sent back too. Under the default config a line that names a risky word stands as written, and `strict` removes that pass.

## How it works

- It reads the final reply of the turn, which Claude Code passes to every Stop hook. It reads nothing else from the session, except that it falls back to the last message in the transcript file when a Claude Code version leaves the reply out of the hook input.
- The rules are regular expressions in one Python file that uses only the standard library. The hook makes no model call and no network request, so the check itself costs no tokens.
- One prompt is sent back at most twice. After the second bounce the reply goes through as written, so the most a false positive can cost you is two short retries. The count belongs to the prompt, and tool calls in between do not reset it.
- It fails open. A crash, a timeout or input it cannot parse lets the reply through, and the hook always exits 0.
- At session start it gives the agent a contract of about 120 words, so the agent knows the rules and the exit line before the first bounce.
- It keeps a small counter for each session and a log of rule ids and times, never reply text. With the plugin these live in the plugin's data folder under `~/.claude/plugins/data/`, and with the manual install they live in `~/.claude/self-serve/`. Counters older than 14 days are removed, and the log is trimmed to its last 5,000 lines when it passes 1 MB.

`python3 self_serve.py stats` prints the counts from the log in `~/.claude/self-serve/`. For a plugin install, set `CLAUDE_PLUGIN_DATA` to the plugin's data folder when you run it.

## Configuration

Settings are optional. The hook reads `~/.claude/self-serve.json` first and then `.claude/self-serve.json` in the project, and the project file wins key by key. Unknown keys, wrong types and broken patterns are skipped, and `self_serve.py check` prints a note for each one.

<!-- check:config -->
| Key | Default | What it does |
|---|---|---|
| `max_bounces` | `2` | How many times one prompt can be sent back. Values above 8 count as 8, and 0 turns bouncing off. |
| `disable` | `[]` | Rule ids to turn off, for example `["promise"]`. |
| `name` | `"the user"` | What the messages to the agent call you. |
| `exit_labels` | `["NEEDS YOU"]` | Labels that open an exit line. The first one is the label the agent is told to use. |
| `note_labels` | `[]` | Labels for a line that leaves you a step without stopping the turn, such as `"TODO"`. The line is read by the exit-line rules for held items and routine choices, and by no other rule. |
| `signoffs` | `[]` | Patterns for closing lines of your own, such as `"^over and out"`. When the last line matches one, the line above it is read as the closing line too. Common sign-offs such as "Hope this helps" are built in. |
| `strict` | `false` | When true, the risky-word pass is off and every hit is sent back. A step that needs you then has to use the exit line. |
| `hazards` | `[]` | Extra risky words, as pattern fragments such as `"purg\\w*"`. A sentence beside one passes. |
| `held` | `[]` | Things the agent already holds. Each entry is `{id, label, pattern, advice, unless}`. An exit or note line that asks you for one is sent back with your advice. Two are built in: a command written out for you to run, and a request for information the agent can look up. |
| `extra_rules` | `[]` | Your own rules. Each entry is `{id, pattern, advice, scope, unless}`, where `scope` is `body`, `last_line` or `last_lines`. |
| `advice` | `{}` | Replacement advice text, keyed by rule id. `{name}` and `{label}` are filled in for you. |
| `contract` | `true` | Give the agent the rules at session start. |
| `skip_entrypoints` | `[]` | Values of `CLAUDE_CODE_ENTRYPOINT` to leave alone, matched from the start. `["sdk"]` skips scripted `claude -p` runs. |
| `log` | `true` | Keep the local log of rule ids and times. |
<!-- /check -->

A config that uses several keys:

```json
{
  "name": "Sam",
  "disable": ["promise"],
  "note_labels": ["TODO"],
  "hazards": ["purg\\w*"],
  "held": [
    { "id": "staging-token", "label": "the staging token", "pattern": "staging token",
      "advice": "It is in the STAGING_TOKEN environment variable." }
  ],
  "extra_rules": [
    { "id": "no-trailing-todo", "pattern": "^TODO\\b", "scope": "last_line",
      "advice": "Finish it or leave the line out." }
  ]
}
```

Two environment variables override the files. `SELF_SERVE_CONFIG=/path/to/file.json` replaces both config files, and `SELF_SERVE=off` turns the hook off for that shell.

## Compared with /goal and prompt rules

`/goal` is built into Claude Code and keeps a session working until a condition you wrote is met, which costs a model call at every stop. self-serve checks the wording of every final reply with no goal to write and no model call, and the two can run together.

A rule in `CLAUDE.md` asks for the same behaviour and the model can drift from it over a long session, while a hook checks every reply.

## Limits

- It reads English only.
- It matches wording. An agent that phrases a handoff in a way no rule covers gets through, and a harmless sentence that looks like a handoff is sent back. "Let me know if you have any questions" is one of those: it counts as an offer.
- The rules were tuned on one person's sessions. How often they misfire on your sessions is unmeasured, so expect some false bounces and report them.
- The risky-word pass is wide on purpose. A reply that mentions a commit or a push near its closing offer passes even when the offer is routine.
- The promise rule is off whenever a background task or a scheduled job is active in the session. An unrelated long-running task therefore lets a "next I'll" through.
- It judges the reply and cannot see whether the work was done well.
- Windows is untested.

## Report a false positive

Save the reply that was sent back to a file and run the checker on it:

```
python3 plugins/self-serve/hooks/self_serve.py check --json < reply.txt
```

With the plugin installed, `find ~/.claude/plugins -name self_serve.py` prints where the file is. The output names the rule and quotes the sentence it matched. Open an issue with the rule id and that sentence, with anything private removed, and the fix will ship with a test for it. A missed handoff is worth an issue too.

## Updates

```
claude plugin marketplace update yahiajad
claude plugin update self-serve@yahiajad
```

Restart Claude Code to apply an update. To remove the hook, run `/plugin uninstall self-serve@yahiajad`.

## Licence

self-serve is released under the MIT licence. See [LICENSE](LICENSE).
