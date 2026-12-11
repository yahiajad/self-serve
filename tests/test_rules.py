"""Rule tests for self_serve.check(): what goes back to the agent and what is left alone.

Every reply here is made up for the test. Run from the repo root:

    python3 -m unittest discover -s tests
"""
import importlib.util
import os
import sys
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.join(HERE, "..", "plugins", "self-serve", "hooks", "self_serve.py")
_spec = importlib.util.spec_from_file_location("self_serve", ENGINE)
ss = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ss)


def rules(text, cfg=None, **kw):
    """The rule ids that fire. A dict config is always passed, so no file on this machine is read."""
    return [ss.split_hit(h)["rule"] for h in ss.check(text, cfg=dict(cfg or {}), **kw)]


STRICT = {"strict": True}

# (rule that must fire, reply)
BOUNCE = [
    # offer
    ("offer", "I found the bug in the date parser. Want me to fix it?"),
    ("offer", "The parser is rewritten. Should I run the tests?"),
    ("offer", "Shall I add type hints to the helpers as well?"),
    ("offer", "The loader works again. Would you like the same change in the CLI?"),
    ("offer", "Let me know if the CLI should get the same flag."),
    ("offer", "The request layer has no retries. I can add a retry wrapper if you want."),
    ("offer", "The module has no tests yet. Happy to write them if that would be useful."),
    ("offer", "If you'd like, I can also tidy the imports."),
    ("offer", "The cache layer is the obvious follow-up. Just say the word."),
    ("offer", "Do you want the logging switched to JSON?"),
    ("offer", "Would you prefer tabs or spaces in the config file?"),
    ("offer", "Want me to rename the module?\n\nAll 48 tests pass."),
    ("offer", "I could also port the old fixtures if you need them."),
    ("offer", "I pushed nothing and changed one file. Want me to add a changelog entry?"),
    ("offer", "The script reads its first argument. Should I pass $1 through to the worker?"),
    # question
    ("question", "The header can be sticky or static. Is the sidebar still needed?"),
    ("question", "Two layouts fit this page.\n\nWhat is the page width on mobile?"),
    ("question", "Which layout suits your app?\n1. Grid\n2. List"),
    ("question", "Is the old endpoint still in use?\n\nHope this helps!"),
    ("question", "The config has two loaders. **Which one is the real entry point?**"),
    # wait
    ("wait", "The build script is ready. Say go and I'll run it."),
    ("wait", "Reply with the branch name and I'll set it up."),
    ("wait", "The spec is written.\n\nThe refactor waits on your go."),
    ("wait", "Tell me which file is the entry point and I will patch it."),
    ("wait", "The parser is done.\n\nThe remaining tests are blocked until your approval."),
    ("wait", "The plan is in PLAN.md. Building it needs your green light."),
    ("wait", "The schema is drafted. The handlers go in once you say yes."),
    ("wait", "The outline is done. The rest is on hold for your go-ahead."),
    # instruction
    ("instruction", "The installer is downloaded. You need to run the installer and restart the shell."),
    ("instruction", "You'll have to add the key to the config file."),
    ("instruction", "Run this to finish the setup:\n```\nnpm install\n```"),
    ("instruction", "The preview is built. Next steps for you: open the dashboard and check the chart."),
    ("instruction", "Please run the test suite and confirm it passes."),
    ("instruction", "The linter config is in place. You should now run the linter."),
    ("instruction", "The port is fixed. You must restart the dev server."),
    ("instruction", "One step is left:\n! npm install"),
    ("instruction", "Paste the following into your shell profile:\n```\nexport EDITOR=vim\n```"),
    ("instruction", "You will need to create the bucket before the first run."),
    # promise
    ("promise", "The schema is updated. I'll add the indexes next."),
    ("promise", "Once the cache warms up, I'll measure the latency again."),
    ("promise", "The handlers are in. I'll write the docs after the tests are done."),
    ("promise", "Next: adding the retry logic"),
    ("promise", "The audit is done. Next, I'll check the open ports."),
    ("promise", "I will look at the flaky test tomorrow."),
    ("promise", "The lexer works. I'm going to tackle the parser later."),
    ("promise", "The report is saved. When the review is done, I'll fold the notes in."),
    ("promise", "Two of five endpoints validate input. Then I'll do the other three."),
    # choice
    ("choice", "Both names work. The naming is your call."),
    ("choice", "It's up to you whether the helper stays."),
    ("choice", "Tabs or spaces is entirely up to you."),
    ("choice", "The log format still needs your pick."),
    ("choice", "Your call: keep the wrapper or inline it."),
    # exit-line
    ("exit-line", "NEEDS YOU: the header needs a colour"),
    ("exit-line", "Everything else is done.\n\nNEEDS YOU: credentials | need: the API key for the staging server"),
    ("exit-line", "NEEDS YOU: decide which font the headings use"),
    ("exit-line", "NEEDS YOU: tell me the name of the main branch"),
    ("exit-line", "NEEDS YOU: run the build in your terminal"),
]

# Replies that must pass with the default config.
PASS = [
    # finished work
    "Fixed and checked. The date parser now handles two-digit years, and all 48 tests pass.",
    "The parser is rewritten and the suite is green: 112 passed, 0 failed.",
    "I renamed the module, updated the six imports and ran the linter. Nothing else changed.",
    "",
    "   \n\n",
    # shown text is not an ask
    "The CLI now prints \"Want me to fix it?\" before each change, as the spec asks.",
    "`should I continue?` is what the installer printed; I answered yes and it finished.",
    "The prompt the tool shows:\n```\nShould I retry? [y/N]\n```\nI wired the default to no.",
    "The reviewer wrote:\n> Do you want the old flag kept?\nI kept it and added a deprecation note.",
    "The banner text is now “Shall I continue?” in both locales, and the snapshot tests pass.",
    "The docs line reads `You need to run the installer`; I updated it to name the new script.",
    "The log said `Please run the migration` twice. The second run was a no-op, which I confirmed.",
    # the risky-word pass: the agent is right to ask
    "The fix is ready on a branch. Want me to push it?",
    "The backups are two years old. I can delete them if you want.",
    "The build is green. Should I deploy this to production?",
    "The branch is rebased. Is it OK to push to main?",
    "The cleanup would run `rm -rf build/`. Should I go ahead?",
    "The lock is stale. Should I rerun the command with --force?",
    "The team plan is the next tier. Want me to upgrade it to $40 a month?",
    "The newsletter draft is saved. Say send and I'll send it.",
    "The release notes are written.\n\nThe release waits on your go.",
    "The pull request is open and the checks pass. Merging it is your call.",
    "The migration is written but not applied. You need to run the migration against the live database.",
    "The table is unused. I am ready to drop it.\n\nWant me to proceed?",
    "The token is in the old commits. Want me to rotate it?",
    "The form is filled in. You'll need to enter your password at the prompt.",
    "The firmware is built. You'll need to plug the board into USB before the flash can start.",
    "The site is built. It goes live once you say yes.",
    "The repo is ready. I can make it public if you want.",
    "The login needs a second step. Tell me the 2FA code and I'll finish the sign-in.",
    # questions and offers that are not at the end, or not to the person
    "Why did the build fail? The lockfile pinned an old version. I regenerated it and the build passes.",
    "Is the cache the cause? No: the same slow call shows with the cache off. The cause is the N+1 query, now fixed.",
    # waits that are reports
    "Nothing waits on your go.",
    "The worker waited for the lock and then finished in 3 seconds.",
    "No step here needs your approval; the change is local and reversible.",
    # instructions that are descriptions
    "Run `npm test` to see the same result; I ran it and all 48 pass.",
    "Build complete. You can now run mytool --help to try it.",
    "Make sure to keep port 8080 open if you edit the ingress later.",
    "The handoff note is on your clipboard. Paste it into a new session after /clear.",
    "The token expired mid-run. Please run /login and the next call will go through.",
    "Exercise 3 is right: full marks.\n\nNext: do exercises 4 and 5 in the pack.",
    "The notes are saved, so this is a fine point to `/clear`. Paste it to pick up from here.",
    # promises that are real, or are not promises
    "The export is running in the background, and I'll check the output when it finishes.",
    "The job is queued on the build server. Once it reports, I'll read the log.",
    "The watcher is still running and will report when the port answers. Once it does, I'll rerun the check.",
    "Done. I will not touch the vendored folder after this.",
    "The suite is slow, so I'll say this once: the fixture setup takes 40 of the 55 seconds.",
    "Once the nightly job ran at 3 am it wrote the stamp file, which I read.",
    "I'll start with the parser next.\n\nThe parser is fixed and all 12 tests pass.",
    "The work is done.\n\nNext: nothing is left on this branch.",
    # choices that are reports or are hard
    "Deleting the old table is your call.",
    "The paid tier costs money, so that stays your call.",
    "I kept the tabs, which was your call earlier.",
    "| Setting | Owner | Note |\n|---|---|---|\n| Theme | is your call | dark by default |\n\nThe table is in the README.",
    "I logged your choice in the changelog and applied it to all three themes.",
    "Renewing at $300 a year is your call.",
    # valid exit lines
    "Everything else is done.\n\nNEEDS YOU: payment | need: your card for the hosting upgrade | tried: not applicable",
    "All other steps are done.\n\nNEEDS YOU: live-human check | need: the 6-digit SMS code from your phone | "
    "tried: the mail inbox; the recovery page; the backup codes file\n1. Open the message.\n2. Paste the code here.",
    "The draft is above.\n\nNEEDS YOU: sending the email as you | need: your go on the exact text above | "
    "tried: not applicable\nSay send and I'll send it.",
    "NEEDS YOU: hands on a device | need: the power button held for ten seconds | tried: a remote restart; "
    "wake-on-LAN; the management port\nOnce it is back, I'll finish the update.",
]


class TestBounce(unittest.TestCase):
    def test_each_bounce_fixture_fires_its_rule(self):
        for rule, text in BOUNCE:
            with self.subTest(rule=rule, text=text[:60]):
                self.assertIn(rule, rules(text))

    def test_each_pass_fixture_passes(self):
        for text in PASS:
            with self.subTest(text=text[:60]):
                self.assertEqual(ss.check(text, cfg={}), [])

    def test_fixture_counts(self):
        self.assertGreaterEqual(len(BOUNCE) + len(PASS), 100)
        self.assertEqual({r for r, _ in BOUNCE}, set(ss.RULE_IDS))

    def test_none_and_empty(self):
        self.assertEqual(ss.check(None, cfg={}), [])
        self.assertEqual(ss.check("", cfg={}), [])


class TestShape(unittest.TestCase):
    def test_hit_format_and_split(self):
        hits = ss.check("I found the bug. Want me to fix it?", cfg={})
        self.assertEqual(len(hits), 1)
        self.assertRegex(hits[0], r"^offer => .+ \|\| .+$")
        d = ss.split_hit(hits[0])
        self.assertEqual(sorted(d), ["advice", "quote", "rule"])
        self.assertIn("Want me to fix it?", d["quote"])
        self.assertEqual(d["advice"], ss.ADVICE["offer"])

    def test_an_offer_that_is_also_the_closing_question_is_reported_once(self):
        self.assertEqual(rules("The loader is slow. Want me to profile it?"), ["offer"])

    def test_several_rules_can_fire(self):
        got = rules("Want me to add tests?\n\nYou need to run the installer first.\n\nI'll write the docs next.")
        self.assertEqual(set(got), {"offer", "instruction", "promise"})

    def test_message_text(self):
        hits = ss.check("I found the bug. Want me to fix it?", cfg={})
        msg = ss.message(hits, 1, {})
        lines = msg.split("\n")
        self.assertEqual(lines[0], "self-serve (1 of 2): this reply hands the user work you can do yourself.")
        self.assertTrue(lines[1].startswith('- offer: "'))
        self.assertIn("Never take a destructive, paid, public or binding action because of this check.", lines[-1])
        self.assertIn("'NEEDS YOU:'", lines[-1])
        self.assertIn("Do not mention this check.", lines[-1])

    def test_message_lists_at_most_four_hits(self):
        hits = ["offer => q%d || a" % n for n in range(7)]
        self.assertEqual(len(ss.message(hits, 2, {"max_bounces": 3}).split("\n")), 6)
        self.assertTrue(ss.message(hits, 2, {"max_bounces": 3}).startswith("self-serve (2 of 3)"))

    def test_split_shown_keeps_lines_aligned(self):
        text = "One `code` here.\n```\nShould I retry?\n```\n> quoted?\nLast \"said?\" line."
        raw, said, shown = ss.split_shown(text)
        self.assertEqual(len(raw), len(said))
        self.assertEqual(len(raw), len(shown))
        self.assertEqual(shown, [False, True, True, True, True, False])
        self.assertNotIn("retry", ss.strip_shown(text))
        self.assertNotIn("quoted", ss.strip_shown(text))
        self.assertNotIn("said?", ss.strip_shown(text))

    def test_a_slash_command_in_backticks_keeps_its_name(self):
        self.assertIn("/clear", ss.strip_shown("Use `/clear` now."))
        self.assertNotIn("npm", ss.strip_shown("Use `npm test` now."))


class TestAskedAndWaiting(unittest.TestCase):
    def test_asked_allows_questions_and_offers(self):
        text = "Question 3 of 10: which join keeps unmatched rows from the left table?"
        self.assertEqual(rules(text), ["question"])
        self.assertEqual(rules(text, asked=True), [])
        self.assertEqual(rules("Correct. Want me to make the next one harder?", asked=True), [])

    def test_asked_allows_waiting_for_the_answer(self):
        text = "Here is drill 1.\n\nI'll mark it once you answer."
        self.assertEqual(rules(text, asked=True), [])

    def test_asked_still_catches_instructions(self):
        self.assertEqual(rules("You need to run the installer first.", asked=True), ["instruction"])

    def test_waiting_makes_a_promise_real(self):
        text = "The build started. I'll check the output once the build is done."
        self.assertEqual(rules(text), ["promise"])
        self.assertEqual(rules(text, waiting=True), [])

    def test_waiting_does_not_excuse_an_offer(self):
        self.assertEqual(rules("The build started. Want me to add tests?", waiting=True), ["offer"])


class TestRiskyWords(unittest.TestCase):
    def test_strict_removes_the_pass(self):
        for text in ("The fix is ready on a branch. Want me to push it?",
                     "The backups are two years old. I can delete them if you want.",
                     "The build is green. Should I deploy this to production?"):
            with self.subTest(text=text):
                self.assertEqual(rules(text), [])
                self.assertEqual(rules(text, STRICT), ["offer"])

    def test_risk_in_the_sentence_before_counts(self):
        text = "Summary of the work so far.\n\nI am ready to drop the staging table. Want me to proceed?"
        self.assertEqual(rules(text), [])

    def test_risk_far_above_does_not_count(self):
        text = "I pushed nothing.\n\nNotes:\n- deleting rows is off by default\n\nA second paragraph.\n\nWant me to add tests?"
        self.assertEqual(rules(text), ["offer"])

    def test_past_tense_is_finished_work(self):
        self.assertEqual(rules("I pushed the fix and deleted the stale branch. Want me to add a changelog entry?"),
                         ["offer"])

    def test_code_shown_under_the_ask_counts(self):
        text = "Should I run this next?\n```\ngit reset --hard origin/main\n```\n"
        self.assertEqual(rules(text), [])

    def test_money_amounts(self):
        self.assertEqual(rules("Want me to move the plan to $40 a month?"), [])
        self.assertEqual(rules("Want me to move the plan to US$9.50?"), [])
        self.assertEqual(rules("Should I pass $1 through to the worker?"), ["offer"])

    def test_extra_hazards_from_config(self):
        text = "The campaign copy is done. Want me to launch it?"
        self.assertEqual(rules(text), ["offer"])
        self.assertEqual(rules(text, {"hazards": ["launch\\w*"]}), [])

    def test_a_bad_hazard_regex_is_noted_and_skipped(self):
        cfg = {"hazards": ["("]}
        self.assertEqual(rules("Want me to fix it?", cfg), ["offer"])
        self.assertTrue(any("bad regex" in n for n in ss._rules(ss._full(cfg)).notes))


class TestExitLines(unittest.TestCase):
    def test_reason_is_required(self):
        hit = ss.split_hit(ss.check("NEEDS YOU: the header needs a colour", cfg={})[0])
        self.assertEqual(hit["rule"], "exit-line")
        self.assertIn("money", hit["advice"])

    def test_routes_are_required_for_access_reasons(self):
        text = "NEEDS YOU: credentials | need: the API key for the staging server"
        hit = ss.split_hit(ss.check(text, cfg={})[0])
        self.assertIn("tried:", hit["advice"])
        self.assertEqual(rules(text + " | tried: the env file; the secrets store; the CI settings"), [])

    def test_a_routine_choice_is_not_a_stop(self):
        hits = [ss.split_hit(h) for h in ss.check("NEEDS YOU: decide which font the headings use", cfg={})]
        self.assertTrue(any("routine choice" in h["advice"] for h in hits))

    def test_a_valid_stop_allows_the_wait_and_the_promise_beside_it(self):
        text = ("The draft is above.\n\nNEEDS YOU: sending the email as you | need: your go on the exact text | "
                "tried: not applicable")
        self.assertEqual(rules("Say send and I'll send it.\n\n" + text, STRICT), [])
        self.assertEqual(rules("Say send and I'll send it.", STRICT), ["wait"])

    def test_a_valid_stop_does_not_excuse_an_offer(self):
        text = "Want me to add tests?\n\nNEEDS YOU: payment | need: your card for the upgrade | tried: not applicable"
        self.assertEqual(rules(text), ["offer"])

    def test_custom_exit_label(self):
        cfg = {"exit_labels": ["BLOCKED ON YOU"]}
        self.assertEqual(rules("BLOCKED ON YOU: the header needs a colour", cfg), ["exit-line"])
        self.assertEqual(rules("NEEDS YOU: the header needs a colour", cfg), [])
        ok = "BLOCKED ON YOU: payment | need: your card for the upgrade | tried: not applicable"
        self.assertEqual(rules(ok, cfg), [])
        self.assertIn("'BLOCKED ON YOU:'", ss.split_hit(ss.check("You need to run the installer.", cfg=cfg)[0])["advice"])

    def test_strict_judges_a_stop_that_names_a_risky_step(self):
        text = "NEEDS YOU: sign-in needed | need: you to log in at the admin page"
        self.assertEqual(rules(text), [])
        self.assertEqual(rules(text, STRICT), ["exit-line"])

    def test_exit_line_can_be_switched_off(self):
        self.assertEqual(rules("NEEDS YOU: the header needs a colour", {"disable": ["exit-line"]}), [])


class TestConfigKeys(unittest.TestCase):
    def test_disable(self):
        text = "The loader is slow. Want me to profile it?"
        self.assertEqual(rules(text, {"disable": ["offer"]}), ["question"])
        self.assertEqual(rules(text, {"disable": ["offer", "question"]}), [])
        for rule, sample in (("wait", "Say go and I'll run it."), ("instruction", "You need to run the installer."),
                             ("promise", "I'll add the indexes next."), ("choice", "The naming is your call.")):
            with self.subTest(rule=rule):
                self.assertEqual(rules(sample), [rule])
                self.assertEqual(rules(sample, {"disable": [rule]}), [])

    def test_name_and_label_fill_the_advice(self):
        cfg = {"name": "Sam", "exit_labels": ["ASK SAM"]}
        hit = ss.split_hit(ss.check("You need to run the installer.", cfg=cfg)[0])
        self.assertIn("Sam", hit["advice"])
        self.assertIn("'ASK SAM:'", hit["advice"])
        self.assertIn("this reply hands Sam work", ss.message(["offer => q || a"], 1, cfg))

    def test_advice_can_be_replaced(self):
        cfg = {"advice": {"offer": "Just do it."}}
        self.assertEqual(ss.split_hit(ss.check("Want me to fix it?", cfg=cfg)[0])["advice"], "Just do it.")

    def test_note_labels(self):
        text = "Done and checked.\n\nLEFT TO YOU: you need to pick up the test device from the lab."
        self.assertEqual(rules(text), ["instruction"])
        self.assertEqual(rules(text, {"note_labels": ["LEFT TO YOU"]}), [])

    def test_a_note_line_cannot_hand_over_a_command(self):
        text = "Done.\n\nLEFT TO YOU: run the upgrade in your terminal when you get a minute."
        self.assertEqual(rules(text, {"note_labels": ["LEFT TO YOU"]}), ["exit-line"])

    def test_a_note_line_is_not_a_stop(self):
        cfg = {"note_labels": ["LEFT TO YOU"]}
        text = "LEFT TO YOU: collect the parcel from the front desk.\n\nI'll write the docs next."
        self.assertEqual(rules("I'll write the docs next.", cfg), ["promise"])
        self.assertEqual(rules("I'll write the docs next.\n\nLEFT TO YOU: collect the parcel.", cfg), ["promise"])
        self.assertIsInstance(rules(text, cfg), list)

    def test_signoffs(self):
        text = "Is the old flag still needed?\n\nAll set"
        self.assertEqual(rules(text), [])
        self.assertEqual(rules(text, {"signoffs": ["^\\W*all set\\b"]}), ["question"])

    def test_built_in_signoffs(self):
        for end in ("Hope this helps!", "Cheers", "Happy coding!", "Good luck"):
            with self.subTest(end=end):
                self.assertEqual(rules("Is the old flag still needed?\n\n" + end), ["question"])

    def test_held(self):
        cfg = {"held": [{"id": "ticket", "label": "a ticket number", "pattern": "ticket number",
                         "advice": "Read it from the branch name."}]}
        text = ("NEEDS YOU: credentials | need: the ticket number for the change note | "
                "tried: the log; the branch list; the tracker page")
        self.assertEqual(rules(text), [])
        hit = ss.split_hit(ss.check(text, cfg=cfg)[0])
        self.assertEqual(hit["rule"], "exit-line")
        self.assertIn("a ticket number", hit["advice"])
        self.assertIn("Read it from the branch name.", hit["advice"])

    def test_held_unless(self):
        cfg = {"held": [{"id": "ticket", "pattern": "ticket number", "unless": "printed on the box"}]}
        text = ("NEEDS YOU: credentials | need: the ticket number printed on the box | "
                "tried: the log; the branch list; the tracker page")
        self.assertEqual(rules(text, cfg), [])

    def test_a_held_entry_without_a_pattern_is_noted(self):
        cfg = {"held": [{"id": "x"}]}
        self.assertEqual(rules("Done.", cfg), [])
        self.assertTrue(any("held[0]" in n for n in ss._rules(ss._full(cfg)).notes))

    def test_extra_rules_body(self):
        cfg = {"extra_rules": [{"id": "todo-left", "pattern": "\\bTODO\\b", "advice": "Finish it for {name}."}]}
        hit = ss.split_hit(ss.check("The handler is in. TODO: the error path.\n\nAll tests pass.", cfg=cfg)[0])
        self.assertEqual(hit["rule"], "todo-left")
        self.assertEqual(hit["advice"], "Finish it for the user.")
        self.assertEqual(rules("The handler is in and the error path is covered.", cfg), [])

    def test_extra_rules_scopes(self):
        last = {"extra_rules": [{"id": "bare-end", "pattern": "^\\W*more soon\\W*$", "scope": "last_line", "advice": "a"}]}
        self.assertEqual(rules("The parser is done.\n\nMore soon", last), ["bare-end"])
        self.assertEqual(rules("More soon\n\nThe parser is done.", last), [])
        two = {"extra_rules": [{"id": "bare-end", "pattern": "^\\W*more soon\\W*$", "scope": "last_lines", "advice": "a"}]}
        self.assertEqual(rules("More soon\n\nThe parser is done.", two), ["bare-end"])
        self.assertEqual(rules("More soon\n\nThe parser is done.\n\nAll 12 tests pass.", two), [])

    def test_extra_rules_unless(self):
        cfg = {"extra_rules": [{"id": "todo-left", "pattern": "\\bTODO\\b", "unless": "upstream", "advice": "a"}]}
        self.assertEqual(rules("TODO markers remain in the upstream package only.", cfg), [])
        self.assertEqual(rules("One TODO remains in the handler.", cfg), ["todo-left"])

    def test_bad_extra_rules_are_noted_and_skipped(self):
        cfg = {"extra_rules": [{"id": "a", "pattern": "("}, {"pattern": "x"}, {"id": "b", "pattern": "x", "scope": "page"}]}
        self.assertEqual(rules("The x is fixed.", cfg), [])
        self.assertEqual(len(ss._rules(ss._full(cfg)).notes), 3)

    def test_strict_applies_to_extra_rules(self):
        cfg = {"extra_rules": [{"id": "todo-left", "pattern": "\\bTODO\\b", "advice": "a"}]}
        text = "One TODO remains: deleting the temp rows."
        self.assertEqual(rules(text, cfg), [])
        self.assertEqual(rules(text, dict(cfg, strict=True)), ["todo-left"])

    def test_unknown_keys_do_not_break_a_dict_config(self):
        self.assertEqual(rules("Want me to fix it?", {"colour": "blue"}), ["offer"])


class TestLoadConfig(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.dir = tempfile.mkdtemp(prefix="self-serve-test-")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.dir, ignore_errors=True)

    def _file(self, text):
        path = os.path.join(self.dir, "c.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def test_defaults_when_the_file_is_missing(self):
        cfg = ss.load_config(path=os.path.join(self.dir, "none.json"))
        self.assertEqual(cfg["max_bounces"], 2)
        self.assertEqual(cfg["exit_labels"], ["NEEDS YOU"])
        self.assertEqual(cfg["_notes"], [])

    def test_unknown_keys_and_wrong_types_are_noted(self):
        cfg = ss.load_config(path=self._file('{"max_bounces": "3", "strict": 1, "colour": "blue", "name": "Sam", "_about": "x"}'))
        self.assertEqual(cfg["max_bounces"], 2)
        self.assertIs(cfg["strict"], False)
        self.assertEqual(cfg["name"], "Sam")
        self.assertEqual(len(cfg["_notes"]), 3)

    def test_broken_json_is_noted(self):
        cfg = ss.load_config(path=self._file("{not json"))
        self.assertEqual(cfg["max_bounces"], 2)
        self.assertEqual(len(cfg["_notes"]), 1)

    def test_a_list_at_the_top_level_is_noted(self):
        cfg = ss.load_config(path=self._file("[1, 2]"))
        self.assertEqual(len(cfg["_notes"]), 1)

    def test_every_documented_key_has_a_default(self):
        doc = ss.__doc__
        for key in ss.DEFAULTS:
            with self.subTest(key=key):
                self.assertIn(key, doc)


if __name__ == "__main__":
    unittest.main()
