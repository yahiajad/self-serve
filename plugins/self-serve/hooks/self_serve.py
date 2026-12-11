#!/usr/bin/env python3
"""self-serve: a Claude Code hook that sends a final reply back when it hands you work the agent can do.

It reads the last message of every turn. A reply that ends on an offer ("want me to fix it?"), a closing
question, a promise of later work, a routine choice or a list of steps for you goes back to the agent with
the exact sentence and what to do about it. The agent then finishes the work in the same turn.

Three ways to run this one file (Python 3.8 or newer, standard library only):

  As a hook       python3 self_serve.py            hook JSON on stdin; handles Stop, UserPromptSubmit, SessionStart
  As a checker    python3 self_serve.py check [--json] [--config PATH] [--asked] [--waiting] [FILE]
                  reads a reply from FILE or stdin; exit code 0 is a pass and 1 is a bounce
  As a report     python3 self_serve.py stats      rule counts from the log

  As a module     check(text, asked=False, cfg=None, waiting=False) returns "rule => quote || advice" strings

What it never reads as an ask: fenced code, block quotes, inline code and quoted strings. Those are text the
reply shows, so a quoted "should I continue?" from a log passes.

When the agent really needs you it writes one line and the hook reads that line by its own rules:

  NEEDS YOU: <reason> | need: <one thing> | tried: <route 1>; <route 2>; <route 3>

Safety: by default a sentence that sits next to a risky word (delete, push, deploy, pay, send, publish and so
on) is left alone, so a reply that asks before a destructive, paid or public step always passes. The same
goes for a step only a person can do: typing a password, a 2FA code, a CAPTCHA, a cable to plug in.

Config is JSON, every key optional. Files: ~/.claude/self-serve.json, then .claude/self-serve.json in the
project (the later file wins key by key). SELF_SERVE_CONFIG=<path> replaces both. SELF_SERVE=off turns the
hook off.

  max_bounces       2      bounces allowed per prompt before the reply is let through
  disable           []     rule ids to switch off: offer, question, wait, instruction, promise, choice, exit-line
  name              "the user"   how the bounce message refers to you
  exit_labels       ["NEEDS YOU"]  line labels that mark a real stop
  note_labels       []     line labels for steps left to you that do not stop the turn
  signoffs          []     regexes for closing lines; the line above one is read as the last line too
  strict            false  true removes the risky-word pass, so every hit bounces
  hazards           []     extra regex fragments that count as risky words
  held              []     things the agent already holds: {id, label, pattern, advice, unless}
  extra_rules       []     your own rules: {id, pattern, advice, scope: body | last_line | last_lines, unless}
  advice            {}     replacement advice text per rule id
  contract          true   SessionStart tells the agent the rule in a few lines
  skip_entrypoints  []     CLAUDE_CODE_ENTRYPOINT prefixes to leave alone, such as "sdk"
  log               true   append rule ids and times (never reply text) to log.jsonl

State and the log live in $CLAUDE_PLUGIN_DATA when set, else ~/.claude/self-serve/.
The hook exits 0 whatever happens: a broken check must never trap a session.
"""
import json
import os
import re
import sys
import time

VERSION = "1.0.0"

DEFAULTS = {
    "max_bounces": 2,
    "disable": [],
    "name": "the user",
    "exit_labels": ["NEEDS YOU"],
    "note_labels": [],
    "signoffs": [],
    "strict": False,
    "hazards": [],
    "held": [],
    "extra_rules": [],
    "advice": {},
    "contract": True,
    "skip_entrypoints": [],
    "log": True,
}
RULE_IDS = ("offer", "question", "wait", "instruction", "promise", "choice", "exit-line")

# ---------------------------------------------------------------------------------------------- patterns
# Reasons no route can replace the person's word: money, a destructive step, something sent out, binding terms.
POLICY_SRC = (
    r"money|pay(?:ment|s|ing)?|paid|card|cost|costs|spend|spends|buy|purchase|fee|"
    r"irreversible|destructive|delet\w*|eras\w*|wip\w*|overwrit\w*|cannot be undone|can't be undone|no undo|kill\w*|"
    r"send\w*|sent|goes out|go out|post\w*|publish\w*|exact text|draft|as you|"
    r"terms|binding|contract|declaration|agree\w*|consent")
# Reasons that need the person present: a live-human check or hands on a device. Routes must have failed first.
ACCESS_SRC = (
    r"password|passkey|touch id|face id|biometric|fingerprint|2fa|sms|captcha|live[- ]human|verification|"
    r"sign[- ]?in|log ?in|identity check|credentials?|api[- ]?keys?|secrets?|permissions?|licen[cs]e|"
    r"hand|hands|physical\w*|plug\w*|cable|button|keyboard|bios|power|restart|reboot|phone|screen|click|tap|"
    r"remote|mouse|hardware|device")
# An amount of money: "$40", "A$120", "US$9.50", "£12". A lone "$1" is a shell argument far more often.
MONEY_RAW = r"(?<![\w$])(?:[A-Z]{1,3}[$£€]\s?\d|[$£€]\s?\d(?:\d|[.,]\d))"
POLICY = re.compile(r"\b(?:" + POLICY_SRC + r")\b|" + MONEY_RAW, re.I)
ACCESS = re.compile(r"\b(?:" + ACCESS_SRC + r")\b", re.I)
TRIED = re.compile(r"\b(?:tried|routes?|checked|attempted|tested|searched|ran|read)\b", re.I)
DEVICE = re.compile(
    r"\b(?:pc|bios|keyboard|at the prompt|no network|offline|phone|iphone|ipad|dfu|usb|cable|restart|reboot|power)\b",
    re.I)
CHOICE = re.compile(
    r"\b(?:decide|decision|choose|your (?:call|choice|pick)|which (?:one|option|do|would|of)|"
    r"(?:say|tell me) which|prefer)\b", re.I)
HARD_CHOICE_SRC = (
    r"money|pay\w*|paid|card|cost\w*|spend\w*|buy|fee|delet\w*|eras\w*|wip\w*|irreversible|"
    r"cannot be undone|kill\w*|send\w*|post\w*|publish\w*|public|pric\w*|credits?|terms|contract")
WAIT_HARD_SRC = (
    POLICY_SRC + r"|draft\w*|e-?mails?|credits?|public|upload\w*|live|push\w*|deploy\w*|merge\w*|invoice|refund|"
    r"renew\w*|subscri\w*|price|quote|legal|sign\w*|" + ACCESS_SRC)
# Risky words for the default pass. Present and -ing forms only: "I pushed the fix" describes finished work.
HAZARD_SRC = (
    r"delet(?:e|es|ing|ion)|drop(?:s|ping)?|truncat(?:e|es|ing)|force[- ]push\w*|push(?:es|ing)?|"
    r"deploy(?:s|ing|ment)?|production|prod|releas(?:e|es|ing)|migrat(?:e|es|ing|ion)|merg(?:e|es|ing)|"
    r"reset(?:s|ting)?|rebas(?:e|es|ing)|commit(?:s|ting)?|pull request|PRs?|"
    r"pay(?:s|ing|ment|ments)?|charg(?:e|es|ing)|invoic(?:e|es|ing)|refund\w*|purchas(?:e|es|ing)|buy(?:s|ing)?|"
    r"billing|subscri(?:be|bes|bing|ption)|money|costs?|"
    r"send(?:s|ing)?|e-?mail(?:s|ing)?|publish(?:es|ing)?|post(?:s|ing)?|tweet\w*|upload(?:s|ing)?|"
    r"submit(?:s|ting)?|sign(?:s|ing)?|agree(?:s|ing|ment)?|terms|contract|"
    r"irreversible|destructive|cannot be undone|can't be undone|no undo|overwrit(?:e|es|ing)|wip(?:e|es|ing)|"
    r"eras(?:e|es|ing)|uninstall\w*|revok(?:e|es|ing)|rotat(?:e|es|ing)|"
    r"history rewrite|rewrit\w+ (?:the |git |its )?history|go(?:es|ing)? (?:live|public)|"
    r"mak(?:e|es|ing) (?:it |this |the \w+ )?public|"
    # Things only a person can do: a secret typed by hand, a live-human check, hands on a device.
    r"(?:type|enter)(?: in)?(?: the| your)? password|"
    r"your password(?! (?:reset|hash\w*|field|form|flow|manager|policy|check\w*|valid\w*|input|column|table|page|"
    r"logic|rules?|store|storage)\b)|"
    r"passkeys?|2fa|two[- ]factor|captcha|verification code|sms code|"
    r"one[- ]time (?:code|password)|otp|touch id|face id|bios|usb|cables?|unplug\w*|"
    r"plug(?:s|ged|ging)? (?:it |the \w+ |your \w+ )?in(?:to)?|power (?:button|switch|supply)")
HAZARD_RAW = r"(?<![\w-])(?:rm\s+-\w*[rf]\w*|--force|--hard|-rf)\b"

OFFER = re.compile(
    r"\b(?:want me to|should I|shall I|do you want|would you like|would you prefer|let me know|"
    r"which (?:one )?(?:do|would) you)\b", re.I)
# Offers that need an action of the agent's in them: "I can tidy it if you want", "happy to add tests if useful".
OFFER_SOFT = re.compile(
    r"\bif you(?:'d| would)? (?:like|want|prefer)[^.\n]{0,60}\bI(?: can| could| will|'ll)\b"
    r"|\bI (?:can|could)(?: also)? [^.\n]{3,90}\bif (?:you(?:'d| would)? (?:like|want|prefer|need)|"
    r"that (?:helps|would help|works))\b"
    r"|\b(?:happy|glad) to [^.\n]{0,60}\bif\b"
    r"|\bjust say (?:the word|so|go)\b|\bsay the word\b", re.I)
SAY_AND = re.compile(r"\b(?:say|reply|tell me)\b[^.\n]{0,60}\band I(?:'ll| will)\b", re.I)
# Work parked on a word of approval: "building it waits on your go", "I'll wire it up once you say yes".
# Waits on an answer, a pick or a finished step are left alone: those are often things only the person has.
_GO = r"(?:go|go-ahead|ok|okay|yes|word|say-so|nod|approval|confirmation|sign-off|green light|thumbs[- ]up)"
WAIT = re.compile(
    r"\b(?:wait(?:s|ing)?|pending|blocked|held|on hold) (?:on|for|until) your " + _GO + r"\b"
    r"|\b(?:needs?|awaiting) your " + _GO + r"\b"
    r"|\b(?:once|when|after|until|as soon as) you (?:say (?:yes|go|so|ok|okay|the word|build|ship|start)|"
    r"give (?:the|your|me the|me your|me a|a) " + _GO + r"|approve|confirm|ok|okay|sign off)\b", re.I)
NEGATED = re.compile(r"\b(?:nothing|no|not|never|isn't|without|none)\b[^.\n]{0,40}$", re.I)
YOU_NEED = re.compile(
    r"\byou(?:'ll| will)? (?:need|have) to (?:run|paste|type|open|click|tap|press|sign|log|enter|approve|confirm|"
    r"install|restart|plug|choose|pick|decide|tell|send|check|do|create|add|set)\b", re.I)
IMPERATIVE = re.compile(r"^[\s\-*\d.)]*\**(?:Run|Paste|Type|Open|Click|Tap|Press)\s+(?:this|the following|these|it)\b")
STEPS_FOR_YOU = re.compile(
    r"(?:^|[.!?:]\s+)\W*next steps? for you\b"
    r"|\bplease (?:run|re-?run|confirm|verify|provide|share|approve|restart|paste|install)\b"
    r"|\byou (?:should|must)(?: now| then)? (?:run|re-?run|paste|type|restart|install|execute)\b", re.I)
HANDOFF_OK = re.compile(r"/clear|clipboard|resume block|new session|/login", re.I)
BANG = re.compile(r"^\s*!\s+\S.*$", re.M)
# A choice handed over in the present tense. "Recorded as your call" and "(your pick)" report a past decision.
YOUR_CALL = re.compile(
    r"\b(?:is|are|it's|that's|stays?|remains?|still) (?:all |entirely |now |also )?your (?:call|choice|pick)\b"
    r"(?! (?:log|was|earlier|yesterday|from|on record)\b)"
    r"|\b(?:for|needs?|awaits?|awaiting|wait(?:s|ing)? (?:on|for)) your (?:call|choice|pick)\b"
    r"|^\W*your (?:call|choice|pick)[\s*_]*:"
    r"|\b(?:is|are|it's|that's|entirely|totally|completely) up to you\b|\bup to you (?:whether|which|to decide)\b",
    re.I)
# A reply that ends on work promised for later. Only the closing line is read, and a sentence that names a
# running job passes, because a background job does wake the session.
_DONE = (r"(?:finish\w*|done|complete\w*|ready|back|lands?|arrives?|repl(?:y|ies|ied)|answers?|ends?|public|live|up|"
         r"through|flush\w*|connect\w*|install\w*|approve\w*|choose|chosen|pick\w*|say|word|confirm\w*)")
PROMISE = re.compile(
    r"\b(?:I'll|I will|I'm going to|I am going to)\b(?!\s+(?:not|never)\b)[^.\n]{0,110}?"
    r"\b(?:once(?!\s*(?:[:;,.!?)]|$)|\s+(?:more|again|and|or|only|per|a|every)\b)|after|as soon as|later|"
    r"tomorrow|next|shortly|soon|when[^.\n]{0,40}?\b" + _DONE + r"\b)"
    r"|(?:^|[.!?:;,]\s+)(?:once|when|after|as soon as)\b[^.\n]{0,110}?\b(?:I'll|I will)\b(?!\s+(?:not|never)\b)"
    r"|(?:^|[.!?:]\s+)(?:next|then|after that|from there)[, ]+(?:I'll|I will)\b", re.I)
NEXT_LABEL = re.compile(
    r"^\W*[Nn]ext(?: up| step)?\s*:\s+(?:I(?:'ll| will)\b|"
    r"(?!(?:no|any|some|every)?thing\b|pending\b|morning\b|evening\b)[a-z]{2,}ing\b)")
RUNNING = re.compile(
    r"\b(?:notice|running|in flight|background|scheduled|launchd|systemd|timer|cron|wakes?|re-?invoke[sd]?|workflows?|"
    r"notif\w+|delegate[sd]?|sub-?agents?|agents?|queued|watch(?:ing|es)?)\b", re.I)
LIST_ITEM = re.compile(r"^\s*(?:[-*\u2022]|\d{1,2}[.)]|[A-Za-z][.)])\s+\S")
SIGNOFF = re.compile(
    r"^\W*(?:hope (?:this|that|it) helps|cheers|thanks(?: again)?|thank you|happy (?:coding|hacking|building|"
    r"shipping)|good luck|enjoy|have fun)\b.{0,30}$", re.I)
ASKED = re.compile(
    r"\b(?:ask me|mcq|multiple[- ]?choice|quiz me|question me|question tool|interview me|ask (?:me )?questions|"
    r"test me|tutor|teach me)\b", re.I)

ADVICE = {
    "offer": "Do it now if it is reversible and inside the task; otherwise drop the sentence. End on what you did.",
    "question": "Settle it yourself: pick the sensible default, name it in a clause, act. Then end on what you did.",
    "wait": "Do it without waiting for a word from {name}. A destructive, paid, public or binding step names "
            "that reason on a '{label}:' line; anything else you do now.",
    "instruction": "Do the step yourself. A step only {name} can do goes on one line starting '{label}:'.",
    "command": "That is a command for {name} to run. Run it yourself with your shell tool.",
    "promise": "Nothing happens after this turn ends unless a job is already running. Do the step now. If it waits "
               "on a running job, name the job and when it reports. If it waits on {name}, write a '{label}:' line.",
    "choice": "Routine choices are yours: pick the default and act. A choice about money, deletion or anything "
              "sent out goes on a '{label}:' line with its reason.",
    "exit-reason": "Name why only {name} can do this: money, a destructive step, something sent or published, "
                   "binding terms, a live-human check, or hands on a device. If none applies it is your work, so "
                   "do it.",
    "exit-tried": "Show the routes that failed first. Use: {label}: <reason> | need: <one thing> | tried: "
                  "<route 1>; <route 2>; <route 3>.",
    "exit-choice": "Pick the default yourself, name it, act.",
}
HELD = [
    {"id": "command", "label": "a command written out for {name} to run",
     "pattern": r"^\s*!\s*\S|\bin (?:the |your |a )?terminal\b", "unless": "@device",
     "advice": "Run it yourself with your shell tool. If a permission check blocked the call, say which call."},
    {"id": "lookup", "label": "a request for information",
     "pattern": r"\b(?:send|tell|give) me\b|\bwhat is your\b|\bwhich (?:one )?(?:do|would) you\b", "unless": "@policy",
     "advice": "Look it up first: the repo, the docs, the environment, earlier messages. Ask only for what exists "
               "nowhere you can read."},
]
CONTRACT = (
    "self-serve is on. Finish the work you were asked to do before you end a turn: settle routine choices "
    "yourself, run commands yourself, and end on what you did and checked. Never end on a question, an offer "
    "(\"want me to...\"), a promise of later work or a list of steps for {name}. When a step truly needs {name} "
    "(money, a destructive or irreversible step, something sent or published, binding terms, a live-human check "
    "such as a password or 2FA code, hands on a device), finish everything else first and write one line: "
    "{label}: <reason> | need: <one thing> | tried: <route 1>; <route 2>; <route 3>. A Stop hook reads each final "
    "reply and returns the ones that hand back work.")

# ------------------------------------------------------------------------------------------------ config
_CONFIG_CACHE = {}
_RULES_CACHE = {}


def _state_dir():
    return os.environ.get("CLAUDE_PLUGIN_DATA") or os.path.expanduser(os.path.join("~", ".claude", "self-serve"))


def config_files(cwd=None, path=None):
    """The config files read, in order. A later file wins key by key."""
    if path:
        return [path]
    env = os.environ.get("SELF_SERVE_CONFIG")
    if env:
        return [os.path.expanduser(env)]
    root = os.environ.get("CLAUDE_PROJECT_DIR") or cwd or os.getcwd()
    return [os.path.expanduser(os.path.join("~", ".claude", "self-serve.json")),
            os.path.join(root, ".claude", "self-serve.json")]


def load_config(cwd=None, path=None):
    """Merge the config files over DEFAULTS. Unreadable files and wrong types are skipped and noted."""
    files = config_files(cwd, path)
    key = tuple(files)
    stamp = []
    for f in files:
        try:
            stamp.append(os.stat(f).st_mtime_ns)
        except OSError:
            stamp.append(None)
    cached = _CONFIG_CACHE.get(key)
    if cached and cached[0] == stamp:
        return cached[1]
    cfg = {k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v) for k, v in DEFAULTS.items()}
    notes = []
    for f in files:
        try:
            with open(f, encoding="utf-8") as fh:
                d = json.load(fh)
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as e:
            notes.append("%s: %s" % (f, e))
            continue
        if not isinstance(d, dict):
            notes.append("%s: the top level must be an object" % f)
            continue
        for k, v in d.items():
            if k.startswith(("_", "$")):
                continue
            if k not in DEFAULTS:
                notes.append("%s: unknown key %r" % (f, k))
            elif isinstance(v, bool) != isinstance(DEFAULTS[k], bool) or not isinstance(v, type(DEFAULTS[k])):
                notes.append("%s: %r should be %s" % (f, k, type(DEFAULTS[k]).__name__))
            else:
                cfg[k] = v
    cfg["_notes"] = notes
    _CONFIG_CACHE[key] = (stamp, cfg)
    return cfg


def _full(cfg):
    if cfg is None:
        return load_config()
    out = dict(DEFAULTS)
    out.update({k: v for k, v in cfg.items() if k in DEFAULTS or k == "_notes"})
    return out


class _Rules(object):
    """Everything compiled from one config."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.notes = list(cfg.get("_notes") or [])
        self.name = str(cfg["name"])[:60] or "the user"
        self.exit_labels = [str(l) for l in cfg["exit_labels"] if str(l).strip()]
        self.note_labels = [str(l) for l in cfg["note_labels"] if str(l).strip()]
        self.label = self.exit_labels[0] if self.exit_labels else "NEEDS YOU"
        self.strict = bool(cfg["strict"])
        self.off = set(cfg["disable"])
        labels = sorted(self.exit_labels + self.note_labels, key=len, reverse=True)
        self.label_rx = re.compile(r"^\W*(" + "|".join(re.escape(l) for l in labels) + r")[\s*_]*:") if labels else None
        extra = [h for h in (self._fragment(x) for x in cfg["hazards"]) if h]
        tail = "".join("|" + h for h in extra)
        self.hazard = re.compile(r"\b(?:" + HAZARD_SRC + tail + r")\b|" + HAZARD_RAW + "|" + MONEY_RAW, re.I)
        self.hard_choice = re.compile(r"\b(?:" + HARD_CHOICE_SRC + tail + r")\b|" + MONEY_RAW, re.I)
        self.wait_hard = re.compile(r"\b(?:" + WAIT_HARD_SRC + tail + r")\b|" + MONEY_RAW, re.I)
        self.signoffs = [SIGNOFF] + [r for r in (self._rx(x, "signoffs") for x in cfg["signoffs"]) if r]
        self.advice = dict(ADVICE)
        for k, v in cfg["advice"].items():
            if isinstance(v, str):
                self.advice[k] = v[:600]
        held = {h["id"]: h for h in HELD}
        order = [h["id"] for h in HELD]
        for n, h in enumerate(cfg["held"]):
            if not isinstance(h, dict) or not h.get("pattern"):
                self.notes.append("held[%d]: needs a pattern" % n)
                continue
            hid = str(h.get("id") or "held-%d" % n)
            if hid not in held:
                order.append(hid)
            held[hid] = h
        self.held = []
        for hid in order:
            h = held[hid]
            rx = self._rx(h["pattern"], "held " + hid, re.I | re.M)
            if rx:
                self.held.append((str(h.get("label") or hid), rx, self._unless(h.get("unless"), "held " + hid),
                                  str(h.get("advice") or "")[:600]))
        self.extra = []
        for n, r in enumerate(cfg["extra_rules"]):
            if not isinstance(r, dict) or not r.get("pattern") or not r.get("id"):
                self.notes.append("extra_rules[%d]: needs an id and a pattern" % n)
                continue
            rx = self._rx(r["pattern"], "extra rule " + str(r["id"]), re.I | re.M)
            scope = r.get("scope") or "body"
            if scope not in ("body", "last_line", "last_lines"):
                self.notes.append("extra rule %s: scope must be body, last_line or last_lines" % r["id"])
                continue
            if rx:
                self.extra.append((str(r["id"])[:40], rx, scope, self._unless(r.get("unless"), "extra rule"),
                                   str(r.get("advice") or "")[:600]))

    def _rx(self, src, where, flags=re.I):
        try:
            return re.compile(str(src), flags)
        except re.error as e:
            self.notes.append("%s: bad regex (%s)" % (where, e))
            return None

    def _fragment(self, src):
        try:
            re.compile(str(src))
            return "(?:%s)" % src
        except re.error as e:
            self.notes.append("hazards: bad regex (%s)" % e)
            return None

    def _unless(self, src, where):
        if not src:
            return None
        named = {"@device": DEVICE, "@policy": POLICY, "@access": ACCESS}
        if src in named:
            return named[src]
        return self._rx(src, where + " unless", re.I | re.M)

    def say(self, key):
        """Advice text for a rule id, with the name and the exit label filled in."""
        text = self.advice.get(key, "")
        return text.replace("{name}", self.name).replace("{label}", self.label)


def _rules(cfg):
    key = json.dumps(cfg, sort_keys=True, default=str)
    r = _RULES_CACHE.get(key)
    if r is None:
        if len(_RULES_CACHE) > 16:
            _RULES_CACHE.clear()
        r = _RULES_CACHE[key] = _Rules(cfg)
    return r


# ---------------------------------------------------------------------------------------------- the check
def _blank_fence(m):
    return "\x00" + "\n\x00" * m.group(0).count("\n")


def split_shown(text):
    """Return (raw, said, shown): the reply's lines as written, the same lines with shown text blanked, and a
    flag per line that is only shown text. Shown text is fenced code, block quotes, inline code and quoted
    strings: the reply displays it, so no rule reads it as an ask. The three lists stay line-aligned."""
    raw = text.split("\n")
    said, shown = [], []
    for line in re.sub(r"```.*?```", _blank_fence, text, flags=re.S).split("\n"):
        if re.match(r"^\s*>", line):
            line = "\x00"
        line = re.sub(r"`(/[a-z][\w:-]*)`", r"\1", line)  # a slash command keeps its name: `/clear`
        line = re.sub(r"`[^`\n]*`", " ", line)
        line = re.sub(r"\"[^\"\n]{1,300}\"|“[^”\n]{1,300}”", " ", line)
        shown.append("\x00" in line and not line.replace("\x00", "").strip())
        said.append(line.replace("\x00", " "))
    return raw, said, shown


def strip_shown(text):
    """The reply with shown text removed, as one string."""
    return "\n".join(split_shown(text)[1])


def _snip(line, m):
    return line[max(0, m.start() - 50):m.end() + 40].replace("\n", " ").strip()


def _sentences(line, also=""):
    return [s for s in re.split(r"(?<=[.!?" + also + r"])\s+", line) if s.strip()]


def _near_hazard(R, raw, shown, idx, mtext, skip=()):
    """True when a risky word sits in the closing paragraph, in the matched sentence, in the sentence before
    it, or in code shown right under it. Read from the raw lines, so a command inside backticks counts.
    Lines in skip (exit and note lines) are not part of the closing paragraph: a stop for one step does not
    excuse the rest of the reply."""
    parts = []
    j = len(raw) - 1
    while j >= 0 and (not raw[j].strip() or j in skip):
        j -= 1
    k = j
    while k >= 0 and raw[k].strip() and k not in skip and j - k < 12:
        parts.append(raw[k])
        k -= 1
    if idx is not None and 0 <= idx < len(raw):
        line = raw[idx]
        pos = line.find(mtext[:16]) if mtext else -1
        first = True
        if pos < 0:
            parts.append(line)
        else:
            before = re.split(r"(?<=[.!?])\s+", line[:pos])
            end = re.search(r"[.!?](?:\s|$)", line[pos:])
            parts.append(before[-1] + (line[pos:pos + end.end()] if end else line[pos:]))
            if len(before) > 1:
                parts.append(before[-2])
                first = False
        if first:
            p = idx - 1
            while p >= 0 and not raw[p].strip():
                p -= 1
            if p >= 0:
                parts.append(re.split(r"(?<=[.!?])\s+", raw[p].strip())[-1])
        t, n = idx + 1, 0
        while t < len(raw) and n < 20 and (shown[t] or not raw[t].strip()):
            parts.append(raw[t])
            t += 1
            n += 1
    return bool(R.hazard.search("\n".join(parts)))


def _check_block(R, block):
    """Rules for one exit or note line, with the lines under it. Returns (quote, advice) pairs."""
    text = "\n".join(block["lines"])
    kind = block["label"]
    out = []
    for label, rx, unless, advice in R.held:
        m = rx.search(text)
        if not m or (unless is not None and unless.search(text)):
            continue
        out.append((_snip(text, m), ("This %s line asks for %s. %s" % (kind, label, advice)).replace("{name}", R.name)))
    m = CHOICE.search(text)
    if m and not R.hard_choice.search(R.label_rx.sub("", text, count=1)):
        out.append((_snip(text, m), "This %s line hands %s a routine choice. %s" % (kind, R.name, R.say("exit-choice"))))
    if block["exit"]:
        if not (POLICY.search(text) or ACCESS.search(text)):
            out.append((text[:150], R.say("exit-reason")))
        elif not POLICY.search(text) and not TRIED.search(text):
            out.append((text[:150], R.say("exit-tried")))
    return out


def check(text, asked=False, cfg=None, waiting=False):
    """Return a list of 'rule => quote || advice' strings. An empty list means the reply passes.

    asked    the person asked to be questioned (a quiz, an interview), so offers and questions are fine
    cfg      a config dict; None loads the config files
    waiting  a background task or scheduled wake-up exists, so a promise of later work is real
    """
    text = text or ""
    R = _rules(_full(cfg))
    raw, said, shown = split_shown(text)
    hits = []

    labelled = set()

    def safe(idx, mtext):
        return not R.strict and _near_hazard(R, raw, shown, idx, mtext, labelled)

    def take(rule, cands, advice):
        if rule in R.off:
            return False
        for idx, quote, mtext in cands:
            if not safe(idx, mtext):
                hits.append((rule, quote, advice))
                return True
        return False

    # A "! command" line is a command for the person to type. Read before code is blanked.
    def bangs():
        for i, line in enumerate(raw):
            if BANG.match(line):
                yield i, line.strip()[:120], line.strip()
    take("instruction", bangs(), R.say("command"))

    # Exit and note lines are judged by their own rules, then left out of the general check.
    rest, blocks, cur = [], [], None
    for i, line in enumerate(said):
        m = R.label_rx.match(line) if R.label_rx else None
        if m:
            cur = {"label": m.group(1), "exit": m.group(1) in R.exit_labels, "i": i, "lines": [line]}
            blocks.append(cur)
        elif cur is not None:
            cur["lines"].append(line)  # steps for the person belong to the line above them
        else:
            rest.append((i, line))
    valid_stop = False
    for b in blocks:
        labelled.update(range(b["i"], b["i"] + len(b["lines"])))
    for b in blocks:
        found = [] if "exit-line" in R.off else _check_block(R, b)
        if found and not R.strict and (R.hazard.search("\n".join(raw[b["i"]:b["i"] + len(b["lines"])]))
                                       or safe(b["i"], "")):
            found = []  # the line names a risky step, so it stands as written
        hits.extend(("exit-line", q, a) for q, a in found)
        if b["exit"] and not found:
            valid_stop = True

    tail = [(i, l) for i, l in rest if l.strip()]
    closing = tail[-1:]
    if len(tail) > 1 and any(rx.search(tail[-1][1]) for rx in R.signoffs):
        closing = tail[-2:]

    if not asked:
        def offers():
            for i, line in rest:
                for rx in (OFFER, OFFER_SOFT):
                    for m in rx.finditer(line):
                        yield i, _snip(line, m), m.group(0)
        offered = take("offer", offers(), R.say("offer"))

        def questions():
            for i, line in reversed(closing):
                s = line.rstrip().rstrip("*_ )")
                if s.endswith("?"):
                    last = _sentences(s)[-1].strip()
                    if offered and (OFFER.search(last) or OFFER_SOFT.search(last)):
                        continue  # the offer hit already quotes this sentence
                    yield i, last[-160:], last
            # A question to the person with a menu of options under it.
            k = len(tail) - 1
            while k >= 0 and LIST_ITEM.match(tail[k][1]):
                k -= 1
            if 0 <= k < len(tail) - 1:
                i, line = tail[k]
                s = line.rstrip().rstrip("*_ )")
                last = _sentences(s)[-1].strip() if s.endswith("?") else ""
                if last and re.search(r"\b(?:you|your)\b", last, re.I):
                    yield i, last[-160:], last
        take("question", questions(), R.say("question"))

    if not asked and not valid_stop and not waiting:
        def promises():
            for i, line in reversed(closing):
                before = ""
                for s in _sentences(line):
                    # A sentence that names a running job, or follows one that does, waits on that job.
                    if (PROMISE.search(s) or NEXT_LABEL.search(s)) and not RUNNING.search(before + " " + s):
                        yield i, s.strip()[:160], s.strip()
                    before = s
        take("promise", promises(), R.say("promise"))

    if not valid_stop:  # beside a valid exit line, "say send and I will" is how the person approves
        def waits():
            for i, line in rest:
                for m in SAY_AND.finditer(line):
                    yield i, _snip(line, m), m.group(0)
            for i, line in ([] if asked else tail[-(len(closing) + 1):]):
                for s in _sentences(line):
                    m = WAIT.search(s)
                    if m and not NEGATED.search(s[:m.start()]) and not R.wait_hard.search(s):
                        yield i, s.strip()[-200:], m.group(0)
        take("wait", waits(), R.say("wait"))

    def instructions():
        for i, line in rest:
            for m in YOU_NEED.finditer(line):
                yield i, _snip(line, m), m.group(0)
        for i, line in rest:
            before = ""
            for s in _sentences(line, ":;"):
                # Only the person can clear a session, log in or paste from the clipboard. "Paste it" right
                # after a sentence about the clipboard belongs to that handoff.
                handoff = HANDOFF_OK.search(s) or (IMPERATIVE.match(s) and HANDOFF_OK.search(before))
                before = s
                if handoff:
                    continue
                m = IMPERATIVE.match(s) or STEPS_FOR_YOU.search(s)
                if m:
                    yield i, s.strip()[:160], m.group(0).strip()
    take("instruction", instructions(), R.say("instruction"))

    if not valid_stop:
        def choices():
            for i, line in rest:
                if line.lstrip().startswith("|"):
                    continue  # a table row reports, it does not ask
                for s in _sentences(line):
                    m = YOUR_CALL.search(s)
                    if m and not R.hard_choice.search(s):
                        yield i, s.strip()[:160], m.group(0)
        take("choice", choices(), R.say("choice"))

    for rid, rx, scope, unless, advice in R.extra:
        def extras(rx=rx, scope=scope, unless=unless):
            lines = rest if scope == "body" else tail[-1:] if scope == "last_line" else tail[-2:]
            for i, line in lines:
                m = rx.search(line)
                if m and not (unless is not None and unless.search(line)):
                    yield i, (line.strip()[:160] or m.group(0)), m.group(0)
        take(rid, extras(), advice.replace("{name}", R.name).replace("{label}", R.label))

    return ["%s => %s || %s" % (rule, quote.replace(" => ", " ").replace(" || ", " "), advice)
            for rule, quote, advice in hits]


def split_hit(hit):
    rule, _, rest = hit.partition(" => ")
    quote, _, advice = rest.partition(" || ")
    return {"rule": rule, "quote": quote, "advice": advice}


def message(hits, n=1, cfg=None):
    """The text the agent receives for a bounced reply."""
    R = _rules(_full(cfg))
    lines = ["self-serve (%d of %d): this reply hands %s work you can do yourself."
             % (n, max(1, int(R.cfg["max_bounces"])), R.name)]
    for h in hits[:4]:
        d = split_hit(h)
        lines.append('- %s: "%s" %s' % (d["rule"], d["quote"][:170], d["advice"]))
    stop = (" A step like that still waits for %s, on a line starting '%s:'." % (R.name, R.label)) if R.exit_labels else ""
    lines.append("Fix these points by doing the work, then end on what you did and checked. Never take a "
                 "destructive, paid, public or binding action because of this check.%s Do not mention this check." % stop)
    return "\n".join(lines)


# ------------------------------------------------------------------------------------------------- hook
def _session_file(data):
    sid = re.sub(r"[^\w-]", "", str(data.get("session_id", "none")))[:64] or "none"
    return os.path.join(_state_dir(), "state", sid + ".json")


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _write(path, d):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def _log(cfg, rules, n):
    """One line per checked reply: the time, the rule ids that fired and the bounce number. Never reply text."""
    if not cfg["log"]:
        return
    path = os.path.join(_state_dir(), "log.jsonl")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path) and os.path.getsize(path) > 1000000:
            with open(path, encoding="utf-8") as f:
                keep = f.readlines()[-5000:]
            with open(path, "w", encoding="utf-8") as f:
                f.writelines(keep)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": int(time.time()), "rules": rules, "n": n}) + "\n")
    except OSError:
        pass


def _prune(days=14):
    d = os.path.join(_state_dir(), "state")
    try:
        cut = time.time() - days * 86400
        for name in os.listdir(d)[:500]:
            p = os.path.join(d, name)
            if os.path.getmtime(p) < cut:
                os.remove(p)
    except OSError:
        pass


def last_assistant_text(path):
    """The last assistant text in a transcript file, for versions that omit last_assistant_message."""
    text = ""
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                msg = entry.get("message", entry) if isinstance(entry, dict) else None
                if not isinstance(msg, dict) or (msg.get("role") != "assistant" and entry.get("type") != "assistant"):
                    continue
                content = msg.get("content", "")
                if not isinstance(content, str):
                    content = "\n".join(b.get("text", "") for b in content
                                        if isinstance(b, dict) and b.get("type") == "text")
                if content.strip():
                    text = content
    except (OSError, TypeError):
        return ""
    return text


def _waiting(data):
    """True when the session has a background task still going or a scheduled wake-up."""
    over = ("completed", "complete", "done", "failed", "killed", "stopped", "cancelled", "canceled", "error", "exited")
    for t in data.get("background_tasks") or []:
        if not isinstance(t, dict) or str(t.get("status", "running")).lower() not in over:
            return True
    return bool(data.get("session_crons"))


def on_session_start(data, cfg):
    _prune()
    if not cfg["contract"]:
        return None
    R = _rules(cfg)
    return {"hookSpecificOutput": {"hookEventName": "SessionStart",
                                   "additionalContext": CONTRACT.replace("{name}", R.name).replace("{label}", R.label)}}


def on_prompt(data, cfg):
    """A new prompt resets the bounce count and records whether the person asked to be questioned."""
    path = _session_file(data)
    old = _read(path) or {}
    prompt = data.get("prompt")
    prompt = prompt if isinstance(prompt, str) else ""
    wrapped = bool(re.search(r"<[a-z][\w-]*>", prompt))  # task reports and reminders arrive wrapped in tags
    if wrapped or not prompt.strip():
        asked = bool(old.get("asked"))
    elif len(prompt) <= 600 and ASKED.search(prompt):
        asked = True
    else:
        asked = bool(old.get("asked")) and len(prompt.strip()) <= 40  # a short answer keeps a quiz going
    st = {"bounces": 0, "asked": asked, "t": int(time.time())}
    if data.get("prompt_id"):
        st["prompt_id"] = str(data["prompt_id"])
    _write(path, st)
    return None


def on_stop(data, cfg):
    if data.get("permission_mode") == "plan":
        return None  # a plan ends on a question by design
    path = _session_file(data)
    st = _read(path)
    had_state = st is not None
    st = st or {}
    active = bool(data.get("stop_hook_active"))
    cap = max(0, min(8, int(cfg["max_bounces"])))  # Claude Code itself ends a turn after 8 continuations
    pid = data.get("prompt_id")
    if pid:
        # Every prompt carries an id, so the count belongs to the prompt and nothing else can reset it.
        if st.get("prompt_id") not in (None, str(pid)):
            st = {"asked": False}  # a new prompt started and no prompt hook recorded it
        st["prompt_id"] = str(pid)
    elif active and not had_state:
        return None  # no prompt id and nothing to count with: never loop
    elif not active:
        # A version with no prompt id: a stop that no hook caused starts a fresh count. The count restarts
        # from the streak (replies sent back in a row with none let through), which is 0 after any reply
        # that passed, so the cap holds even if that flag clears in the middle of a turn.
        st["bounces"] = min(cap, int(st.get("streak", 0) or 0))
    done = int(st.get("bounces", 0) or 0)

    def let_through():
        if st.get("streak") or not had_state:
            st["streak"] = 0
            st.setdefault("bounces", done)
            _write(path, st)
        return None

    if done >= cap:
        return let_through()
    text = data.get("last_assistant_message")
    if not isinstance(text, str) or not text.strip():
        text = last_assistant_text(data.get("transcript_path") or "")
    if not text.strip():
        return None
    hits = check(text, asked=bool(st.get("asked")), cfg=cfg, waiting=_waiting(data))
    if not hits:
        _log(cfg, [], 0)
        return let_through()
    st["bounces"] = done + 1
    st["streak"] = int(st.get("streak", 0) or 0) + 1
    st["t"] = int(time.time())
    if not _write(path, st) and (active or not pid):
        return None  # the count could not be saved, so only the first stop of a prompt may be sent back
    _log(cfg, [split_hit(h)["rule"] for h in hits], done + 1)
    return {"decision": "block", "reason": message(hits, done + 1, cfg)}


def _stdin_text():
    """Standard input as UTF-8 whatever the console encoding is: Claude Code writes UTF-8."""
    buf = getattr(sys.stdin, "buffer", None)
    return buf.read().decode("utf-8", "replace") if buf is not None else sys.stdin.read()


def hook_main():
    data = json.loads(_stdin_text())
    if not isinstance(data, dict):
        return
    if os.environ.get("SELF_SERVE", "").strip().lower() in ("off", "0", "false", "no"):
        return
    if data.get("agent_id"):
        return  # subagents report to the main agent, which is the one that answers to the person
    cfg = load_config(cwd=data.get("cwd"))
    entry = os.environ.get("CLAUDE_CODE_ENTRYPOINT", "cli")
    if any(p and entry.startswith(str(p)) for p in cfg["skip_entrypoints"]):
        return
    event = data.get("hook_event_name")
    if not event:
        event = "Stop" if ("stop_hook_active" in data or "last_assistant_message" in data) else \
            "UserPromptSubmit" if "prompt" in data else ""
    handler = {"Stop": on_stop, "UserPromptSubmit": on_prompt, "SessionStart": on_session_start}.get(event)
    out = handler(data, cfg) if handler else None
    if out:
        sys.stdout.write(json.dumps(out))


# -------------------------------------------------------------------------------------------------- CLI
def cli_check(argv):
    as_json = asked = waiting = False
    path = cfg_path = None
    it = iter(argv)
    for a in it:
        if a == "--json":
            as_json = True
        elif a == "--asked":
            asked = True
        elif a == "--waiting":
            waiting = True
        elif a == "--config":
            cfg_path = next(it, None)
            if not cfg_path:
                sys.stderr.write("--config needs a path\n")
                return 2
        elif a.startswith("--config="):
            cfg_path = a.split("=", 1)[1]
        elif a.startswith("-") and a != "-":
            sys.stderr.write("unknown option %s\n" % a)
            return 2
        else:
            path = a
    if cfg_path and not os.path.isfile(cfg_path):
        sys.stderr.write("no config file at %s\n" % cfg_path)
        return 2
    cfg = load_config(path=cfg_path)
    if path and path != "-":
        with open(path, encoding="utf-8") as f:
            text = f.read()
    else:
        text = _stdin_text()
    hits = check(text, asked=asked, cfg=cfg, waiting=waiting)
    for note in _rules(_full(cfg)).notes:
        sys.stderr.write("config: %s\n" % note)
    msg = message(hits, 1, cfg) if hits else ""
    if as_json:
        print(json.dumps({"pass": not hits, "hits": [split_hit(h) for h in hits], "message": msg}, indent=2))
    else:
        print(msg if hits else "pass")
    return 1 if hits else 0


def cli_stats(argv):
    path = os.path.join(_state_dir(), "log.jsonl")
    checked = bounced = 0
    rules = {}
    first = last = None
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                checked += 1
                first = first or d.get("t")
                last = d.get("t") or last
                if d.get("rules"):
                    bounced += 1
                    for r in d["rules"]:
                        rules[r] = rules.get(r, 0) + 1
    except OSError:
        print("no log yet at %s" % path)
        return 0
    day = lambda t: time.strftime("%Y-%m-%d", time.localtime(t)) if t else "?"
    print("self-serve log: %s (%s to %s)" % (path, day(first), day(last)))
    print("replies checked: %d" % checked)
    print("sent back:       %d (%.1f%%)" % (bounced, 100.0 * bounced / checked if checked else 0.0))
    for r, n in sorted(rules.items(), key=lambda kv: -kv[1]):
        print("  %-12s %d" % (r, n))
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        try:
            sys.stdout.reconfigure(encoding="utf-8")  # a reply quoted back may hold any character
        except (AttributeError, ValueError):
            pass
    if argv and argv[0] == "check":
        return cli_check(argv[1:])
    if argv and argv[0] == "stats":
        return cli_stats(argv[1:])
    if argv and argv[0] in ("--version", "version"):
        print("self-serve %s" % VERSION)
        return 0
    if argv or sys.stdin.isatty():
        print(__doc__.strip())
        return 0 if argv and argv[0] in ("-h", "--help", "help") else 2
    try:
        hook_main()
    except Exception:
        pass  # a broken check must never trap a session
    return 0


if __name__ == "__main__":
    sys.exit(main())
