# self-serve

A Claude Code plugin for the moment your agent asks, "Want me to run the tests?" after you already asked it to fix the build. Self-serve spots the handoff and asks Claude to run the tests before it replies.

[![Watch the demo: the same checkout bug before and after installing self-serve](docs/hero.png)](https://raw.githubusercontent.com/yahiajad/self-serve/main/docs/launch.mp4)

[Watch the 38-second launch film with sound](https://raw.githubusercontent.com/yahiajad/self-serve/main/docs/launch.mp4) · [See the silent demo](docs/demo.gif)

## Install

Run these commands inside Claude Code, then start a new session.

```text
/plugin marketplace add yahiajad/self-serve
/plugin install self-serve@yahiajad
```

Requires Python 3.8+ as `python3` on macOS, Linux or WSL. [Manual installation and Windows setup](docs/reference.md#manual-installation)

## What happens at the end of a turn?

| When Claude says… | What self-serve does |
| --- | --- |
| "The parser is fixed. Want me to add tests for it?" | Flags the offer and tells Claude to do the in-scope work. |
| "The fix is in. You'll need to run npm install first." | Sends the instruction back to Claude. |
| "The cleanup script is ready. Should I delete the old exports?" | Lets the question through so you can decide. |

The hook checks English text locally. It uses Python's standard library, makes no model or network call of its own, and logs rule names and times. By default it asks Claude to retry at most twice per prompt. Each retry is a normal Claude turn.

It can miss a handoff or flag an innocent sentence. It checks what Claude says, so the tests and build output still tell you whether the fix worked. The film is a scripted example using real hook responses.

## Try it on a reply

From a checkout of this repository:

```sh
echo 'The parser is fixed. Want me to add tests for it?' | python3 plugins/self-serve/hooks/self_serve.py check --json
```

The output identifies the `offer` rule, quotes the sentence and shows the advice Claude would receive.

[Rules and examples](docs/reference.md#what-it-sends-back) · [Configuration](docs/reference.md#configuration) · [Update or uninstall](docs/reference.md#updates) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)
