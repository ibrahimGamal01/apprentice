"""The team, the install into Codex, and a client's first run, with the model replaced by fixed answers."""
import contextlib
import io
import json
import os
import shlex
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

import apprentice  # noqa: E402
import doctor  # noqa: E402
import install  # noqa: E402
import llm  # noqa: E402
import observe  # noqa: E402
import team  # noqa: E402

try:
    import tomllib
except ImportError:  # Python 3.9 and 3.10
    tomllib = None


def agent(name, **kw):
    return dict({"name": name, "title": f"{name} work", "use_when": f"anything {name}", "usual_requests": ["a"], "good_answer": ["b"],
                 "kinds": ["software and systems"]}, **kw)


def raw(agents, owners, project="Shop"):
    return {"about": "They run a shop.", "agents": agents, "projects": [{"name": project, "about": "The shop", "folders": ["shop"]}],
            "sessions": [{"n": i, "agent": a, "project": project} for i, a in enumerate(owners, 1)]}


def rows(n):
    return [{"source": "codex", "session": f"s{i}", "folder": "shop", "path": "/w/shop", "messages": 2, "first": "2026-12-01",
             "last": f"2026-12-{i:02d}", "asks": ["fix the checkout"]} for i in range(1, n + 1)]


class Temp(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="apprentice-test-"))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def folder(self, names=("engineer",), person="Sara"):
        out = self.dir / "folder"
        if not out.exists():
            shutil.copytree(ROOT / "starter", out)
            (out / "team").mkdir()
        t = team.settle(raw([agent(n) for n in names], [n for n in names for _ in range(3)]), rows(3 * len(names)))
        t["made"] = "2026-12-15"
        team.write_team(t, out, person, [])
        return out


class Design(Temp):
    def test_an_agent_needs_real_evidence(self):
        t = team.settle(raw([agent("engineer"), agent("poet")], ["engineer"] * 4 + ["poet"] * 2), rows(6))
        self.assertEqual([a["name"] for a in t["agents"]], ["engineer"])
        self.assertEqual(t["dropped"], [{"name": "poet", "sessions": 2}])
        self.assertEqual((t["agents"][0]["sessions"], t["agents"][0]["messages"]), (4, 8))

    def test_made_up_sessions_count_for_nothing_and_reserved_names_are_refused(self):
        r = raw([agent("engineer"), agent("manager")], ["engineer"] * 2 + ["manager"] * 3)
        r["sessions"] += [{"n": 99, "agent": "engineer", "project": "Shop"}]
        self.assertEqual(team.settle(r, rows(5))["agents"], [])

    def test_each_kind_of_work_has_one_owner(self):
        t = team.settle(raw([agent("engineer"), agent("builder")], ["engineer"] * 3 + ["builder"] * 3), rows(6))
        self.assertEqual(sum(len(a["kinds"]) for a in t["agents"]), 1)

    @unittest.skipUnless(tomllib, "needs Python 3.11 to read TOML")
    def test_agent_files_survive_awkward_text(self):
        text = 'say "hi"\n"""\nname = "other"\n\\ back slash\x7f \U0001f600'
        got = tomllib.loads(team.toml("engineer", {"description": text, "instructions": text}))
        self.assertEqual((got["name"], got["developer_instructions"]), ("engineer", text.replace("\x7f", "")))

    def test_paths_are_full_paths(self):
        f = self.folder()
        for p in (f / ".codex" / "agents").glob("*.toml"):
            self.assertIn(str(f.resolve()), p.read_text())
            self.assertNotIn("{folder}", p.read_text())
        self.assertIn("**engineer**", (f / "team" / "manager.md").read_text())


class Export(Temp):
    def test_foundry_gets_the_manager_and_everyone_it_calls(self):
        import export
        f = self.folder(("engineer", "writer"))
        f = f.rename(self.dir / "Sara's work folder")
        export.export(f, self.dir / "out", "sara")
        agents = json.loads((self.dir / "out" / "foundry-agents.json").read_text())["agents"]
        self.assertEqual([a["name"] for a in agents], ["sara-checker", "sara-engineer", "sara-writer", "sara-manager"])
        self.assertEqual(agents[-1]["connected_agents"], ["sara-checker", "sara-engineer", "sara-writer"])
        self.assertIn("You are the writer", agents[2]["instructions"])
        claude = (self.dir / "out" / "claude-code.md").read_text().split("run: ")[1].strip()
        self.assertEqual(shlex.split(claude), ["CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD=1", "claude", "--add-dir", str(f)])
        codex = (self.dir / "out" / "codex.md").read_text().splitlines()[0].split("root: ")[1]
        self.assertEqual(shlex.split(codex), ["codex", "-C", str(f)])


class Install(Temp):
    def setUp(self):
        super().setUp()
        self.home = self.dir / "home"
        self.home.mkdir()
        self.page = self.home / "AGENTS.md"

    def test_goes_in_and_comes_out_exactly(self):
        theirs = "\n# My rules\n\nAlways use tabs.  \n\n\n"
        self.page.write_text(theirs)
        (self.home / "agents").mkdir()
        (self.home / "agents" / "mine.toml").write_text("name = 'mine'")
        before = {p.relative_to(self.home) for p in self.home.rglob("*") if p.is_file()}
        r = install.install(self.folder(), home=os.path.relpath(self.home))
        self.assertEqual(r["agents"], ["checker", "engineer"])
        record = json.loads((self.home / install.RECORD).read_text())
        self.assertTrue(all(Path(path).is_absolute() for path in record["files"]))
        self.assertIn("Always use tabs.", self.page.read_text())
        self.assertIn("# You are the manager", self.page.read_text())
        install.install(self.folder(), home=self.home.resolve())  # refresh through an absolute path must find its own files
        self.assertEqual(self.page.read_text().count("# You are the manager"), 1)
        install.uninstall(home=self.home.resolve())
        self.assertEqual(self.page.read_text(), theirs)
        self.assertEqual({p.relative_to(self.home) for p in self.home.rglob("*") if p.is_file()}, before)

    def test_edits_made_after_install_are_kept(self):
        install.install(self.folder(), home=self.home)
        self.page.write_text("New rule of mine.\n\n" + self.page.read_text())
        install.uninstall(home=self.home)
        self.assertEqual(self.page.read_text(), "New rule of mine.\n")

    def test_never_replaces_an_agent_it_did_not_make(self):
        (self.home / "agents").mkdir()
        (self.home / "agents" / "engineer.toml").write_text("theirs")
        with self.assertRaises(FileExistsError):
            install.install(self.folder(), home=self.home)
        self.assertEqual((self.home / "agents" / "engineer.toml").read_text(), "theirs")
        self.assertFalse(self.page.exists())

    def test_an_agent_that_left_the_team_goes(self):
        install.install(self.folder(("engineer", "writer")), home=self.home)
        install.install(self.folder(("engineer",)), home=self.home)
        self.assertEqual(sorted(p.stem for p in (self.home / "agents").iterdir()), ["checker", "engineer"])

    def test_claude_code_gets_the_same_team(self):
        install.install(self.folder(), "claude", self.home)
        self.assertTrue((self.home / "agents" / "engineer.md").read_text().startswith("---\nname: engineer\n"))
        self.assertIn("# You are the manager", (self.home / "CLAUDE.md").read_text())

    def test_preview_cannot_create_or_change_an_installation(self):
        import build
        source, live, preview = self.folder(), self.dir / "live", self.dir / "preview"
        build.build(self.dir, source, live, [])
        build.build(self.dir, source, preview, [], label="preview, not approved")
        for runtime in ("codex", "claude"):
            for existing in (False, True):
                with self.subTest(runtime=runtime, existing=existing):
                    home = self.home / f"{runtime}-{existing}"
                    if existing:
                        install.install(live, runtime, home)
                    before = {p.relative_to(home): p.read_bytes() if p.is_file() else None for p in home.rglob("*")}
                    args = SimpleNamespace(folder=str(preview), out=None, runtime=runtime, home=home)
                    with self.assertRaisesRegex(SystemExit, "Not installed: .*preview, not approved"):
                        apprentice.cmd_install(self.dir, args)
                    after = {p.relative_to(home): p.read_bytes() if p.is_file() else None for p in home.rglob("*")}
                    self.assertEqual(before, after)
                    self.assertEqual(home.exists(), existing)
                    if existing:
                        install.uninstall(runtime, home)
                        self.assertFalse((home / install.RECORD).exists())

    def test_native_runtime_homes_and_explicit_override(self):
        homes = {"codex": self.dir / "Codex home", "claude": self.dir / "Claude home"}
        env = {"CODEX_HOME": str(homes["codex"]), "CLAUDE_CONFIG_DIR": str(homes["claude"]), "HOME": str(self.dir)}
        with mock.patch.dict("os.environ", env, clear=True):
            for runtime, home in homes.items():
                with self.subTest(runtime=runtime):
                    result = install.install(self.folder(), runtime)
                    self.assertEqual(result["home"], str(home.resolve()))
                    self.assertTrue((home / install.RECORD).exists())
                    self.assertEqual(install.uninstall(runtime)["home"], str(home.resolve()))
                    result = install.install(self.folder(), runtime, self.home)
                    self.assertEqual(result["home"], str(self.home.resolve()))
                    self.assertFalse((home / install.RECORD).exists())
                    install.uninstall(runtime, self.home)
        with mock.patch.dict("os.environ", {"HOME": str(self.dir)}, clear=True):
            self.assertEqual(install._home("codex"), (self.dir / ".codex").resolve())
            self.assertEqual(install._home("claude"), (self.dir / ".claude").resolve())

    def test_maintenance_commands_keep_the_selected_profile_and_home(self):
        profile = self.dir / "Sara's profile"
        home = self.dir / "Sara's runtime home"
        for runtime in ("codex", "claude"):
            with self.subTest(runtime=runtime):
                install.install(self.folder(), runtime, home, profile=profile)
                skill = (home / "skills" / "apprentice" / "SKILL.md").read_text()
                commands = [line.strip() for line in skill.splitlines() if line.startswith("   ") and "apprentice" in line]
                commands.append(skill.split("they run: ")[1].strip())
                product = str(ROOT / "apprentice")
                profile_args = ["--profile", str(profile.resolve())]
                flags = profile_args + ["--home", str(home.resolve())] + ([] if runtime == "codex" else ["--runtime", runtime])
                self.assertEqual([shlex.split(command) for command in commands], [
                    [product, "evolve"] + profile_args, [product, "install"] + flags, [product, "uninstall"] + flags])
                install.uninstall(runtime, home)

    def test_usage_reads_who_really_ran(self):
        d = self.home / "sessions" / "2026"
        d.mkdir(parents=True)
        (d / "a.jsonl").write_text(json.dumps({"payload": {"id": "p", "timestamp": "2026", "source": "exec"}}) + "\n")
        (d / "b.jsonl").write_text(json.dumps({"payload": {"id": "c", "timestamp": "2026", "source": {"subagent": {"thread_spawn": {
            "parent_thread_id": "p", "agent_role": "engineer"}}}}}) + "\n")
        self.assertEqual(install.usage(self.home), {"sessions": 1, "handed_over": {"p": ["engineer"]}})


class FirstRun(Temp):
    """A new client: nothing set up, a few Codex sessions, one of them under a confidential project."""

    def setUp(self):
        super().setUp()
        self.sessions = self.dir / "sessions"
        self.sessions.mkdir()
        for i in range(1, 6):
            cwd = "/w/secret-deal/app" if i == 5 else "/w/shop"
            lines = [{"type": "session_meta", "payload": {"id": f"s{i}", "cwd": cwd, "originator": "codex_cli", "source": "cli"}},
                     {"type": "event_msg", "timestamp": f"2026-12-0{i}T10:00:00Z", "payload": {
                         "type": "user_message", "message": f"fix the checkout bug number {i}, token=abcd1234efgh"}}]
            (self.sessions / f"{i}.jsonl").write_text("\n".join(json.dumps(x) for x in lines) + "\n")
        self.profile = self.dir / "me"

    def go(self, *args, stage="organize"):
        real, sent = observe.observe, []

        def fake_model(prompt, schema, purpose, **kw):
            sent.append(prompt)
            return raw([agent("engineer")], ["engineer"] * 4)
        out = io.StringIO()
        with mock.patch.object(observe, "observe", lambda o, **kw: real(o, self.dir / "claude", self.sessions, **kw)), \
                mock.patch.object(llm, "ask_json", fake_model), mock.patch.object(doctor, "doctor", lambda p: [(True, "fine", "")]), \
                mock.patch.object(sys, "argv", ["apprentice", stage, "--profile", str(self.profile), "--name", "Sara", *args]), \
                mock.patch.object(sys, "stdin", io.StringIO("")), contextlib.redirect_stdout(out):
            self.profile.mkdir(exist_ok=True)
            try:
                apprentice.main()
            except SystemExit as e:
                return e.code, out.getvalue(), sent
        return 0, out.getvalue(), sent

    def test_nothing_is_sent_without_a_yes(self):
        code, text, sent = self.go()
        self.assertEqual((code, sent), (1, []))
        self.assertIn("the 5 messages you typed (5 in Codex)", text)
        self.assertFalse((self.profile / "folder").exists())

    def test_one_command_builds_the_team_and_leaves_out_what_they_said(self):
        code, text, sent = self.go("--yes", "--exclude", "Secret-Deal")
        self.assertEqual(code, 0, text)
        self.assertNotIn("number 5", "".join(sent))
        self.assertNotIn("abcd1234efgh", "".join(sent))
        live = self.profile / "folder"
        self.assertIn("Sara: they run a shop.", (live / "AGENTS.md").read_text())
        self.assertTrue((live / ".codex" / "agents" / "engineer.toml").exists())
        self.assertIn("| Shop |", (live / "WORK-MAP.md").read_text())
        self.assertEqual(json.loads((self.profile / "setup.json").read_text())["exclude"], ["Secret-Deal"])
        # Asking to read more than they agreed to brings the question back.
        self.assertEqual(self.go("--exclude")[0], 1)

    def test_a_refresh_starts_from_the_team_they_know(self):
        self.go("--yes")
        _, text, sent = self.go("--yes")
        self.assertIn("- engineer: engineer work.", sent[0])
        self.assertNotIn("Since last time", text)

    def test_the_weekly_refresh_asks_before_reading_a_new_app(self):
        self.go("--yes")
        self.assertEqual(self.go(stage="evolve")[0], 0)  # nothing new to agree to: it just runs
        theirs = self.dir / "claude" / "-w-shop"
        theirs.mkdir(parents=True)
        (theirs / "c1.jsonl").write_text(json.dumps({"type": "user", "timestamp": "2026-12-09T10:00:00Z", "cwd": "/w/shop", "sessionId": "c1", "uuid": "u1",
                                                     "userType": "external", "message": {"role": "user", "content": "write the new year offer"}},
                                                    separators=(",", ":")) + "\n")
        code, text, sent = self.go(stage="evolve")
        self.assertEqual((code, sent), (1, []))
        self.assertIn("That includes your Claude Code sessions", text)
        self.assertIn("needs your yes", self.go(stage="distil")[0])  # the single steps are held to the same yes

    def test_a_failure_is_one_plain_sentence(self):
        with mock.patch.object(team, "design", side_effect=ValueError("only 2 past sessions")):
            code, text, _ = self.go("--yes")
        self.assertIn("Stopped: only 2 past sessions", code)
        self.assertNotIn("Traceback", text)

    def test_starter_has_nobodys_taste(self):
        text = "\n".join(p.read_text() for p in (ROOT / "starter").rglob("*") if p.is_file() and p.suffix in (".md", ".py"))
        self.assertNotRegex(text.lower(), r"em dash|u2014| he has | his ")


if __name__ == "__main__":
    unittest.main()
