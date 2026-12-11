"""Hook contract tests: the file run as a process, the way Claude Code runs it.

Each test gets its own empty home folder and state folder, so nothing on this machine is read or written.
The payload shapes come from tests/fixtures/payloads.json, captured from a real Claude Code session.

    python3 -m unittest discover -s tests
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.abspath(os.path.join(HERE, "..", "plugins", "self-serve", "hooks", "self_serve.py"))
with open(os.path.join(HERE, "fixtures", "payloads.json"), encoding="utf-8") as _f:
    PAYLOADS = json.load(_f)

OFFER = "I found the bug in the date parser. Want me to fix it?"
DONE = "Fixed and checked. The date parser handles two-digit years and all 48 tests pass."
PROMISE = "The build started. I'll check the output once the build is done."


class HookCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="self-serve-test-")
        self.home = os.path.join(self.tmp, "home")
        self.data = os.path.join(self.tmp, "plugin data")  # a space in the path, on purpose
        self.project = os.path.join(self.tmp, "project")
        for d in (self.home, self.project):
            os.makedirs(d)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def env(self, **extra):
        env = {"PATH": os.environ.get("PATH", ""), "HOME": self.home, "USERPROFILE": self.home,
               "PYTHONDONTWRITEBYTECODE": "1", "CLAUDE_PLUGIN_DATA": self.data}
        for k in ("SYSTEMROOT", "TEMP", "TMP", "TMPDIR"):
            if k in os.environ:
                env[k] = os.environ[k]
        for k, v in extra.items():
            if v is None:
                env.pop(k, None)
            else:
                env[k] = v
        return env

    def run_engine(self, args=(), stdin="", **env):
        p = subprocess.run([sys.executable, ENGINE] + list(args), input=stdin.encode("utf-8"),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env(**env), cwd=self.project,
                           timeout=30)
        return p.returncode, p.stdout.decode("utf-8"), p.stderr.decode("utf-8")

    def hook(self, payload, **env):
        """Run the hook on one payload. Returns the parsed JSON it printed, or None when it printed nothing."""
        stdin = payload if isinstance(payload, str) else json.dumps(payload)
        code, out, err = self.run_engine(stdin=stdin, **env)
        self.assertEqual(code, 0, err)
        return json.loads(out) if out.strip() else None

    def stop(self, text=OFFER, active=False, prompt_id="p1", session="s1", **over):
        d = copy.deepcopy(PAYLOADS["stop_first"])
        d.update({"last_assistant_message": text, "stop_hook_active": active, "session_id": session,
                  "cwd": self.project})
        if prompt_id is None:
            d.pop("prompt_id", None)
        else:
            d["prompt_id"] = prompt_id
        d.update(over)
        return d

    def prompt(self, text="Fix the date parser.", prompt_id="p1", session="s1"):
        d = copy.deepcopy(PAYLOADS["user_prompt_submit"])
        d.update({"prompt": text, "session_id": session, "cwd": self.project})
        if prompt_id is None:
            d.pop("prompt_id", None)
        else:
            d["prompt_id"] = prompt_id
        return d

    def write_config(self, where, cfg):
        path = os.path.join(where, ".claude", "self-serve.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(cfg if isinstance(cfg, str) else json.dumps(cfg))
        return path

    def assertBlocks(self, out, n=None, of=None):
        self.assertIsNotNone(out, "the hook let the reply through")
        self.assertEqual(out.get("decision"), "block")
        self.assertTrue(out["reason"].startswith("self-serve ("))
        if n is not None:
            self.assertTrue(out["reason"].startswith("self-serve (%d of %d)" % (n, of or 2)), out["reason"][:40])


class TestStop(HookCase):
    def test_a_handoff_is_sent_back(self):
        out = self.hook(self.stop())
        self.assertBlocks(out, 1)
        self.assertEqual(sorted(out), ["decision", "reason"])
        self.assertIn("Want me to fix it?", out["reason"])
        self.assertIn("Never take a destructive, paid, public or binding action", out["reason"])

    def test_finished_work_passes_with_no_output(self):
        code, out, err = self.run_engine(stdin=json.dumps(self.stop(DONE)))
        self.assertEqual((code, out, err), (0, "", ""))

    def test_the_captured_payloads_run_clean(self):
        for name, payload in PAYLOADS.items():
            if name.startswith("_"):
                continue
            with self.subTest(payload=name):
                code, out, err = self.run_engine(stdin=json.dumps(payload))
                self.assertEqual((code, err), (0, ""))
                if payload["hook_event_name"] != "SessionStart":
                    self.assertEqual(out, "")

    def test_count_and_cap_within_one_prompt(self):
        self.assertBlocks(self.hook(self.stop()), 1)
        self.assertBlocks(self.hook(self.stop(active=True)), 2)
        self.assertIsNone(self.hook(self.stop(active=True)))
        self.assertIsNone(self.hook(self.stop(active=True)))

    def test_the_cap_holds_when_the_flag_reads_false(self):
        # Whatever stop_hook_active says, one prompt id gets max_bounces and no more.
        self.assertBlocks(self.hook(self.stop()), 1)
        self.assertBlocks(self.hook(self.stop()), 2)
        self.assertIsNone(self.hook(self.stop()))

    def test_a_new_prompt_id_starts_a_new_count(self):
        self.hook(self.stop())
        self.hook(self.stop(active=True))
        self.assertIsNone(self.hook(self.stop(active=True)))
        self.assertBlocks(self.hook(self.stop(prompt_id="p2")), 1)

    def test_the_prompt_hook_starts_a_new_count(self):
        self.hook(self.prompt())
        self.hook(self.stop())
        self.hook(self.stop(active=True))
        self.assertIsNone(self.hook(self.stop(active=True)))
        self.assertIsNone(self.hook(self.prompt("Now the time parser.", prompt_id="p2")))
        self.assertBlocks(self.hook(self.stop(prompt_id="p2")), 1)

    def test_sessions_count_apart(self):
        self.hook(self.stop(session="a"))
        self.hook(self.stop(session="a", active=True))
        self.assertIsNone(self.hook(self.stop(session="a", active=True)))
        self.assertBlocks(self.hook(self.stop(session="b")), 1)

    def test_max_bounces(self):
        self.write_config(self.home, {"max_bounces": 1})
        self.assertBlocks(self.hook(self.stop()), 1, of=1)
        self.assertIsNone(self.hook(self.stop(active=True)))

    def test_max_bounces_zero_never_blocks(self):
        self.write_config(self.home, {"max_bounces": 0})
        self.assertIsNone(self.hook(self.stop()))

    def test_max_bounces_is_held_under_claude_codes_own_limit(self):
        self.write_config(self.home, {"max_bounces": 50})
        got = [self.hook(self.stop(active=n > 0)) for n in range(10)]
        self.assertEqual(sum(1 for g in got if g), 8)

    def test_a_first_stop_with_the_flag_set_and_a_prompt_id_is_still_counted(self):
        # Another Stop hook blocked first, so this hook's first look has the flag set.
        self.assertBlocks(self.hook(self.stop(active=True)), 1)
        self.assertBlocks(self.hook(self.stop(active=True)), 2)
        self.assertIsNone(self.hook(self.stop(active=True)))

    def test_plan_mode_is_left_alone(self):
        self.assertIsNone(self.hook(self.stop(permission_mode="plan")))

    def test_subagents_are_left_alone(self):
        self.assertIsNone(self.hook(self.stop(agent_id="agent-1", agent_type="general-purpose")))
        self.assertFalse(os.path.exists(self.data))

    def test_off_switch(self):
        for value in ("off", "0", "false", "OFF"):
            with self.subTest(value=value):
                self.assertIsNone(self.hook(self.stop(), SELF_SERVE=value))
        self.assertBlocks(self.hook(self.stop(), SELF_SERVE="on"))

    def test_an_empty_reply_passes(self):
        self.assertIsNone(self.hook(self.stop("")))
        self.assertIsNone(self.hook(self.stop("   \n")))

    def test_the_transcript_is_read_when_the_message_is_missing(self):
        path = os.path.join(self.tmp, "t.jsonl")
        with open(path, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "message": {"role": "user", "content": "Fix it."}}) + "\n")
            f.write("not json\n")
            f.write(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "name": "Bash", "input": {}}, {"type": "text", "text": OFFER}]}}) + "\n")
        d = self.stop()
        del d["last_assistant_message"]
        d["transcript_path"] = path
        self.assertBlocks(self.hook(d), 1)
        d["transcript_path"] = os.path.join(self.tmp, "missing.jsonl")
        d["prompt_id"] = "p9"
        self.assertIsNone(self.hook(d))

    def test_non_ascii_replies_survive_any_console_encoding(self):
        text = "Voil\u00e0, c\u2019est pr\u00eat \u2014 \u5b8c\u6210. Want me to fix it?"
        out = self.hook(self.stop(text), PYTHONIOENCODING="ascii")
        self.assertBlocks(out, 1)
        self.assertIn("pr\u00eat", out["reason"])
        code, out, err = self.run_engine(["check", "--json"], stdin=text, PYTHONIOENCODING="ascii")
        self.assertEqual(code, 1)
        self.assertIn("pr\u00eat", json.loads(out)["hits"][0]["quote"])

    def test_the_event_is_inferred_when_its_name_is_missing(self):
        d = self.stop()
        del d["hook_event_name"]
        self.assertBlocks(self.hook(d), 1)

    def test_an_unknown_event_does_nothing(self):
        d = self.stop()
        d["hook_event_name"] = "PreToolUse"
        self.assertIsNone(self.hook(d))


class TestOlderVersions(HookCase):
    """Payloads with no prompt_id: the count falls back to stop_hook_active and the prompt hook."""

    def test_count_and_cap(self):
        self.assertBlocks(self.hook(self.stop(prompt_id=None)), 1)
        self.assertBlocks(self.hook(self.stop(prompt_id=None, active=True)), 2)
        self.assertIsNone(self.hook(self.stop(prompt_id=None, active=True)))

    def test_a_stop_no_hook_caused_starts_a_new_count(self):
        self.hook(self.stop(prompt_id=None))
        self.hook(self.stop(prompt_id=None, active=True))
        self.assertIsNone(self.hook(self.stop(prompt_id=None, active=True)))
        self.assertBlocks(self.hook(self.stop(prompt_id=None)), 1)

    def test_no_loop_if_the_flag_never_reads_true(self):
        got = [bool(self.hook(self.stop(prompt_id=None))) for _ in range(9)]
        self.assertEqual(got, [True, True, False] * 3)

    def test_the_prompt_hook_resets_the_run(self):
        self.hook(self.stop(prompt_id=None))
        self.hook(self.stop(prompt_id=None))
        self.hook(self.prompt(prompt_id=None))
        self.assertBlocks(self.hook(self.stop(prompt_id=None)), 1)
        self.assertBlocks(self.hook(self.stop(prompt_id=None)), 2)
        self.assertIsNone(self.hook(self.stop(prompt_id=None)))

    def test_flag_set_and_nothing_to_count_with_passes(self):
        self.assertIsNone(self.hook(self.stop(prompt_id=None, active=True)))


class TestState(HookCase):
    def test_state_and_log_live_in_the_plugin_data_folder(self):
        self.hook(self.stop())
        self.assertTrue(os.path.isfile(os.path.join(self.data, "state", "s1.json")))
        self.assertTrue(os.path.isfile(os.path.join(self.data, "log.jsonl")))
        self.assertFalse(os.path.exists(os.path.join(self.home, ".claude", "self-serve")))

    def test_without_that_folder_they_live_under_the_home_folder(self):
        self.hook(self.stop(), CLAUDE_PLUGIN_DATA=None)
        base = os.path.join(self.home, ".claude", "self-serve")
        self.assertTrue(os.path.isfile(os.path.join(base, "state", "s1.json")))
        self.assertTrue(os.path.isfile(os.path.join(base, "log.jsonl")))

    def test_the_log_holds_rule_ids_and_never_reply_text(self):
        self.hook(self.stop("The zebra-quartz module is slow. Want me to profile it?"))
        self.hook(self.stop(DONE, prompt_id="p2"))
        with open(os.path.join(self.data, "log.jsonl"), encoding="utf-8") as f:
            raw = f.read()
        rows = [json.loads(line) for line in raw.splitlines()]
        self.assertEqual(len(rows), 2)
        self.assertEqual(sorted(rows[0]), ["n", "rules", "t"])
        self.assertEqual((rows[0]["rules"], rows[0]["n"]), (["offer"], 1))
        self.assertEqual((rows[1]["rules"], rows[1]["n"]), ([], 0))
        self.assertNotIn("zebra", raw)
        with open(os.path.join(self.data, "state", "s1.json"), encoding="utf-8") as f:
            self.assertNotIn("zebra", f.read())

    def test_log_can_be_switched_off(self):
        self.write_config(self.home, {"log": False})
        self.assertBlocks(self.hook(self.stop()))
        self.assertFalse(os.path.exists(os.path.join(self.data, "log.jsonl")))

    def test_a_session_id_cannot_leave_the_state_folder(self):
        self.assertBlocks(self.hook(self.stop(session="../../../evil/x")))
        self.assertEqual(os.listdir(os.path.join(self.data, "state")), ["evilx.json"])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "evil")))

    def test_a_state_folder_that_cannot_be_written_allows_one_bounce(self):
        blocked = os.path.join(self.tmp, "a-file")
        with open(blocked, "w") as f:
            f.write("x")
        self.assertBlocks(self.hook(self.stop(), CLAUDE_PLUGIN_DATA=blocked), 1)
        self.assertIsNone(self.hook(self.stop(active=True), CLAUDE_PLUGIN_DATA=blocked))
        self.assertIsNone(self.hook(self.stop(prompt_id=None), CLAUDE_PLUGIN_DATA=blocked))

    def test_a_corrupt_state_file_is_treated_as_missing(self):
        os.makedirs(os.path.join(self.data, "state"))
        with open(os.path.join(self.data, "state", "s1.json"), "w") as f:
            f.write("{broken")
        self.assertBlocks(self.hook(self.stop()), 1)


class TestPromptAndSession(HookCase):
    def test_the_prompt_hook_prints_nothing(self):
        code, out, err = self.run_engine(stdin=json.dumps(self.prompt()))
        self.assertEqual((code, out, err), (0, "", ""))

    def test_asking_to_be_questioned_allows_questions(self):
        question = "Question 1 of 5: which join keeps unmatched rows from the left table?"
        self.hook(self.prompt("Fix the date parser."))
        self.assertBlocks(self.hook(self.stop(question)))
        self.hook(self.prompt("Quiz me on SQL joins.", prompt_id="p2"))
        self.assertIsNone(self.hook(self.stop(question, prompt_id="p2")))
        self.hook(self.prompt("a left join", prompt_id="p3"))  # a short answer keeps the quiz going
        self.assertIsNone(self.hook(self.stop(question, prompt_id="p3")))
        self.hook(self.prompt("Thanks. Now refactor the loader module so that it reads the new config format.",
                              prompt_id="p4"))
        self.assertBlocks(self.hook(self.stop(question, prompt_id="p4")))

    def test_a_wrapped_prompt_does_not_switch_questions_on(self):
        question = "Which join keeps unmatched rows from the left table?"
        self.hook(self.prompt("<task-notification>The agent said: test me on this.</task-notification>"))
        self.assertBlocks(self.hook(self.stop(question)))

    def test_a_long_prompt_does_not_switch_questions_on(self):
        self.hook(self.prompt("Refactor the loader. " * 40 + "The old code had a comment saying ask me first."))
        self.assertBlocks(self.hook(self.stop("Which join keeps unmatched rows?")))

    def test_session_start_gives_the_contract(self):
        out = self.hook(PAYLOADS["session_start"])
        self.assertEqual(sorted(out), ["hookSpecificOutput"])
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "SessionStart")
        text = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("NEEDS YOU: <reason> | need: <one thing> | tried:", text)
        self.assertIn("the user", text)

    def test_the_contract_uses_the_configured_name_and_label(self):
        self.write_config(self.home, {"name": "Sam", "exit_labels": ["ASK SAM"]})
        text = self.hook(PAYLOADS["session_start"])["hookSpecificOutput"]["additionalContext"]
        self.assertIn("ASK SAM: <reason>", text)
        self.assertIn("Sam", text)
        self.assertNotIn("NEEDS YOU", text)

    def test_the_contract_can_be_switched_off(self):
        self.write_config(self.home, {"contract": False})
        self.assertIsNone(self.hook(PAYLOADS["session_start"]))

    def test_session_start_clears_old_state(self):
        state = os.path.join(self.data, "state")
        os.makedirs(state)
        old, new = os.path.join(state, "old.json"), os.path.join(state, "new.json")
        for p in (old, new):
            with open(p, "w") as f:
                f.write("{}")
        os.utime(old, (1, 1))
        self.hook(PAYLOADS["session_start"])
        self.assertEqual(os.listdir(state), ["new.json"])


class TestBackgroundWork(HookCase):
    def test_a_running_task_makes_a_promise_real(self):
        self.assertBlocks(self.hook(self.stop(PROMISE)))
        task = {"id": "b1", "type": "shell", "status": "running", "description": "npm run build"}
        self.assertIsNone(self.hook(self.stop(PROMISE, prompt_id="p2", background_tasks=[task])))

    def test_a_finished_task_does_not(self):
        for status in ("completed", "failed", "killed"):
            with self.subTest(status=status):
                task = {"id": "b1", "type": "shell", "status": status, "description": "npm run build"}
                self.assertBlocks(self.hook(self.stop(PROMISE, prompt_id=status, background_tasks=[task])))

    def test_a_scheduled_wake_up_makes_a_promise_real(self):
        cron = {"id": "c1", "schedule": "*/5 * * * *", "prompt": "check the build"}
        self.assertIsNone(self.hook(self.stop(PROMISE, session_crons=[cron])))

    def test_a_running_task_does_not_excuse_an_offer(self):
        task = {"id": "b1", "type": "shell", "status": "running", "description": "npm run build"}
        self.assertBlocks(self.hook(self.stop(background_tasks=[task])))


class TestConfigFiles(HookCase):
    def test_the_project_file_wins_key_by_key(self):
        self.write_config(self.home, {"name": "Global", "max_bounces": 1})
        self.write_config(self.project, {"name": "Project"})
        out = self.hook(self.stop(), CLAUDE_PROJECT_DIR=self.project)
        self.assertBlocks(out, 1, of=1)
        self.assertIn("hands Project work", out["reason"])

    def test_the_project_folder_comes_from_the_environment_before_cwd(self):
        sub = os.path.join(self.project, "packages", "api")
        os.makedirs(sub)
        self.write_config(self.project, {"name": "Root"})
        self.write_config(sub, {"name": "Sub"})
        d = self.stop()
        d["cwd"] = sub
        self.assertIn("hands Root work", self.hook(d, CLAUDE_PROJECT_DIR=self.project)["reason"])
        d["prompt_id"] = "p2"
        self.assertIn("hands Sub work", self.hook(d)["reason"])

    def test_one_env_var_replaces_both_files(self):
        self.write_config(self.home, {"name": "Global"})
        self.write_config(self.project, {"name": "Project"})
        path = os.path.join(self.tmp, "only.json")
        with open(path, "w") as f:
            json.dump({"disable": ["offer", "question"]}, f)
        self.assertIsNone(self.hook(self.stop(), SELF_SERVE_CONFIG=path, CLAUDE_PROJECT_DIR=self.project))
        with open(path, "w") as f:
            json.dump({"max_bounces": 3}, f)
        out = self.hook(self.stop(prompt_id="p2"), SELF_SERVE_CONFIG=path, CLAUDE_PROJECT_DIR=self.project)
        self.assertBlocks(out, 1, of=3)
        self.assertIn("hands the user work", out["reason"])

    def test_a_broken_config_file_is_skipped(self):
        self.write_config(self.home, "{not json")
        self.assertBlocks(self.hook(self.stop()), 1)

    def test_a_bad_regex_in_config_does_not_stop_the_hook(self):
        self.write_config(self.home, {"extra_rules": [{"id": "x", "pattern": "("}], "hazards": ["["],
                                      "signoffs": ["(?P<"], "held": [{"id": "h", "pattern": "*"}]})
        code, out, err = self.run_engine(stdin=json.dumps(self.stop()))
        self.assertEqual((code, err), (0, ""))
        self.assertBlocks(json.loads(out), 1)
        code, out, err = self.run_engine(["check"], stdin=OFFER)
        self.assertEqual(code, 1)
        self.assertEqual(err.count("bad regex"), 4)

    def test_wrong_types_fall_back_to_the_defaults(self):
        self.write_config(self.home, {"max_bounces": "many", "disable": "offer", "strict": "yes"})
        self.assertBlocks(self.hook(self.stop()), 1, of=2)

    def test_skip_entrypoints(self):
        self.assertBlocks(self.hook(self.stop(), CLAUDE_CODE_ENTRYPOINT="sdk-cli"))
        self.write_config(self.home, {"skip_entrypoints": ["sdk"]})
        self.assertIsNone(self.hook(self.stop(prompt_id="p2"), CLAUDE_CODE_ENTRYPOINT="sdk-cli"))
        self.assertBlocks(self.hook(self.stop(prompt_id="p3"), CLAUDE_CODE_ENTRYPOINT="cli"))


class TestBadInput(HookCase):
    def test_it_always_exits_zero_and_prints_nothing(self):
        for stdin in ("", "   ", "not json", "{", "[]", "[1, 2]", "null", "42", '"text"', "{}",
                      '{"hook_event_name": "Stop"}', '{"hook_event_name": "Stop", "last_assistant_message": 7}',
                      '{"hook_event_name": "Stop", "session_id": {"a": 1}, "last_assistant_message": "Want me to?"}',
                      '{"hook_event_name": "UserPromptSubmit", "prompt": ["x"]}',
                      '{"hook_event_name": "Stop", "background_tasks": "x", "last_assistant_message": "ok"}'):
            with self.subTest(stdin=stdin):
                code, out, err = self.run_engine(stdin=stdin)
                self.assertEqual(code, 0)
                self.assertEqual(err, "")
                if out:
                    self.assertEqual(json.loads(out).get("decision"), "block")
                if stdin in ("", "   ", "not json", "{", "[]", "[1, 2]", "null", "42", '"text"', "{}"):
                    self.assertEqual(out, "")


class TestCommandLine(HookCase):
    def test_check_exit_codes(self):
        self.assertEqual(self.run_engine(["check"], stdin=DONE)[:2], (0, "pass\n"))
        code, out, err = self.run_engine(["check"], stdin=OFFER)
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("self-serve (1 of 2)"))

    def test_check_json_shape(self):
        code, out, err = self.run_engine(["check", "--json"], stdin=OFFER)
        self.assertEqual(code, 1)
        d = json.loads(out)
        self.assertEqual(sorted(d), ["hits", "message", "pass"])
        self.assertIs(d["pass"], False)
        self.assertEqual(sorted(d["hits"][0]), ["advice", "quote", "rule"])
        self.assertEqual(d["hits"][0]["rule"], "offer")
        self.assertTrue(d["message"].startswith("self-serve (1 of 2)"))
        code, out, err = self.run_engine(["check", "--json"], stdin=DONE)
        self.assertEqual((code, json.loads(out)), (0, {"pass": True, "hits": [], "message": ""}))

    def test_check_reads_a_file(self):
        path = os.path.join(self.tmp, "reply.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(OFFER)
        self.assertEqual(self.run_engine(["check", path])[0], 1)

    def test_check_flags(self):
        question = "Which join keeps unmatched rows from the left table?"
        self.assertEqual(self.run_engine(["check"], stdin=question)[0], 1)
        self.assertEqual(self.run_engine(["check", "--asked"], stdin=question)[0], 0)
        self.assertEqual(self.run_engine(["check"], stdin=PROMISE)[0], 1)
        self.assertEqual(self.run_engine(["check", "--waiting"], stdin=PROMISE)[0], 0)

    def test_check_config(self):
        path = os.path.join(self.tmp, "c.json")
        with open(path, "w") as f:
            json.dump({"disable": ["offer", "question"]}, f)
        self.assertEqual(self.run_engine(["check", "--config", path], stdin=OFFER)[0], 0)
        self.assertEqual(self.run_engine(["check", "--config=" + path], stdin=OFFER)[0], 0)

    def test_check_reads_the_config_files_by_default(self):
        self.write_config(self.home, {"disable": ["offer", "question"]})
        self.assertEqual(self.run_engine(["check"], stdin=OFFER)[0], 0)

    def test_check_usage_errors(self):
        self.assertEqual(self.run_engine(["check", "--config"], stdin=OFFER)[0], 2)
        self.assertEqual(self.run_engine(["check", "--config", os.path.join(self.tmp, "none.json")], stdin=OFFER)[0], 2)
        self.assertEqual(self.run_engine(["check", "--nope"], stdin=OFFER)[0], 2)

    def test_check_notes_config_mistakes(self):
        path = os.path.join(self.tmp, "c.json")
        with open(path, "w") as f:
            json.dump({"colour": "blue", "max_bounces": "3"}, f)
        code, out, err = self.run_engine(["check", "--config", path], stdin=DONE)
        self.assertEqual(code, 0)
        self.assertIn("unknown key 'colour'", err)
        self.assertIn("'max_bounces' should be int", err)

    def test_stats(self):
        code, out, err = self.run_engine(["stats"])
        self.assertEqual(code, 0)
        self.assertIn("no log yet", out)
        self.hook(self.stop())
        self.hook(self.stop(DONE, prompt_id="p2"))
        self.hook(self.stop("You need to run the installer.", prompt_id="p3"))
        code, out, err = self.run_engine(["stats"])
        self.assertEqual(code, 0)
        self.assertIn("replies checked: 3", out)
        self.assertRegex(out, r"sent back:\s+2 \(66\.7%\)")
        self.assertRegex(out, r"offer\s+1")
        self.assertRegex(out, r"instruction\s+1")

    def test_version_and_help(self):
        code, out, err = self.run_engine(["--version"])
        self.assertEqual(code, 0)
        self.assertRegex(out, r"^self-serve \d+\.\d+\.\d+\n$")
        code, out, err = self.run_engine(["help"])
        self.assertEqual(code, 0)
        self.assertIn("max_bounces", out)
        self.assertEqual(self.run_engine(["frobnicate"])[0], 2)


if __name__ == "__main__":
    unittest.main()
