"""Phases 1 to 4 without model calls: the model is replaced by fixed answers."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

import build  # noqa: E402
import distil  # noqa: E402
import export  # noqa: E402
import knowme  # noqa: E402
import llm  # noqa: E402
import prove  # noqa: E402
import review  # noqa: E402
from common import read_jsonl, write_jsonl  # noqa: E402

_TEMP = []


def mkdtemp():
    _TEMP.append(tempfile.mkdtemp(prefix="apprentice-test-"))
    return _TEMP[-1]


def tearDownModule():
    import shutil
    for d in _TEMP:
        shutil.rmtree(d, ignore_errors=True)


def rule(i, text, kind="writing and letters", scope="everywhere", evidence=("e1",), regex=None, status="proposed", seen="2026-11-01"):
    return {"id": i, "text": text, "why": "they said so", "kind_of_work": kind, "scope": scope, "evidence": list(evidence),
            "violation_regex": regex, "confidence": "high", "in_folder": "new", "first_seen": seen, "last_seen": seen, "status": status}


def profile_with(events, notes, rules=None):
    p = Path(mkdtemp())
    write_jsonl(p / "events.jsonl", events)
    write_jsonl(p / "notices.jsonl", notes)
    if rules is not None:
        write_jsonl(p / "awareness" / "rules.jsonl", rules)
    return p


def ev(i, t, text, prev="", session="s1"):
    return {"id": i, "source": "claude-code", "session": session, "project": "demo", "time": t, "text": text, "prev_agent": prev}


class Phase1(unittest.TestCase):
    def test_distil_drops_made_up_evidence_and_bad_regex(self):
        events = [ev("a", "2026-11-01T10:00", "write the intro"), ev("b", "2026-11-01T10:05", "no, too long", "Here is a long intro")]
        notes = [{"id": "a", "kind": "request", "themes": [], "areas": ["writing and letters"]},
                 {"id": "b", "kind": "correction", "themes": [], "areas": ["writing and letters"]}]
        p = profile_with(events, notes)
        answers = iter([
            {"rules": [{"text": "Keep intros short", "why": "too long", "kind_of_work": "writing and letters", "scope": "everywhere",
                        "evidence": ["b", "zz"], "violation_regex": "([", "confidence": "high"}]},
            {"rules": [{"text": "Keep intros short", "why": "too long", "kind_of_work": "writing and letters", "scope": "everywhere",
                        "evidence": ["b", "zz"], "violation_regex": "([", "confidence": "high", "in_folder": "new"},
                       {"text": "Invented rule", "why": "?", "kind_of_work": "other", "scope": "everywhere",
                        "evidence": ["zz"], "violation_regex": None, "confidence": "low", "in_folder": "new"}]}])
        real = llm.ask_json
        llm.ask_json = lambda *a, **k: next(answers)
        try:
            out = distil.distil(p, ROOT / "starter")
        finally:
            llm.ask_json = real
        rules = list(read_jsonl(p / "awareness" / "rules.jsonl"))
        self.assertEqual(out["moments"], 1)
        self.assertEqual([r["text"] for r in rules], ["Keep intros short"])  # the rule with only a made-up id is gone
        self.assertEqual(rules[0]["evidence"], ["b"])
        self.assertIsNone(rules[0]["violation_regex"])
        self.assertEqual(rules[0]["status"], "proposed")

    def test_a_refresh_never_loses_a_decision(self):
        fix = {"kind": "correction", "themes": [], "areas": ["writing and letters"]}
        p = profile_with([ev("a", "2026-11-01T10:00", "no, shorter", "Long text")], [dict(fix, id="a")],
                         [rule("r001", "Keep it short", evidence=["a"], status="approved"), rule("r002", "Use blue", evidence=["a"], status="rejected")])
        real, prompts = llm.ask_json, []
        draft = {"why": "w", "kind_of_work": "writing and letters", "scope": "everywhere", "violation_regex": None, "confidence": "high"}

        def fake(prompt, schema, purpose, **k):
            prompts.append(prompt)
            rules = [dict(draft, text="Be brief", evidence=["b"]), dict(draft, text="Use euro", evidence=["c"])]
            if purpose == "distil merge":
                rules = [dict(rules[0], in_folder="new", same_as="r001"), dict(rules[1], in_folder="new", same_as=None)]
            return {"rules": rules}
        llm.ask_json = fake
        try:
            self.assertEqual(distil.distil(p, ROOT / "starter")["moments"], 0)  # nothing new: nothing sent, nothing changed
            self.assertEqual(prompts, [])
            write_jsonl(p / "events.jsonl", [ev("a", "2026-11-01T10:00", "no, shorter", "Long text"), ev("b", "2026-11-09T10:00", "no, too long", "Long"),
                                             ev("c", "2026-11-09T11:00", "no, in euro", "5 dollars")])
            write_jsonl(p / "notices.jsonl", [dict(fix, id=i) for i in "abc"])
            out = distil.distil(p, ROOT / "starter")
            self.assertEqual(distil.distil(p, ROOT / "starter")["moments"], 0)
        finally:
            llm.ask_json = real
        self.assertNotIn("no, shorter", prompts[0])  # only the new corrections are read again
        self.assertEqual((out["added"], out["strengthened"]), (1, 1))
        rules = [(r["id"], r["text"], r["status"], r["evidence"]) for r in read_jsonl(p / "awareness" / "rules.jsonl")]
        self.assertEqual(rules, [("r001", "Keep it short", "approved", ["a", "b"]), ("r002", "Use blue", "rejected", ["a"]),
                                 ("r003", "Use euro", "proposed", ["c"])])

    def test_review_records_decisions_and_edits(self):
        p = profile_with([], [], [rule("r001", "A", regex="old-a"), rule("r002", "B"), rule("r003", "C", regex="old-c")])
        out = review.decide(p, approve=["r001"], reject=["r002"], edits={"r003": "C, said better"})
        self.assertEqual(out, {"approved": 2, "rejected": 1, "still_waiting": 0})
        rules = {r["id"]: r for r in read_jsonl(p / "awareness" / "rules.jsonl")}
        self.assertEqual(rules["r003"]["text"], "C, said better")
        self.assertIsNone(rules["r003"]["violation_regex"])
        log = list(read_jsonl(p / "awareness" / "decisions.jsonl"))
        self.assertEqual(len(log), 3)
        review.decide(p, edits={"r001": "A"})
        self.assertEqual(next(read_jsonl(p / "awareness" / "rules.jsonl"))["violation_regex"], "old-a")
        with self.assertRaises(KeyError):
            review.decide(p, approve=["r999"])

    def test_only_approved_rules_reach_the_live_folder(self):
        p = profile_with([], [], [rule("r001", "Approved one", status="approved"), rule("r002", "Waiting one")])
        self.assertEqual([r["id"] for r in build.select(p, "approved")], ["r001"])

    def test_ladder(self):
        self.assertEqual(build.rung(rule("x", "No em dashes", regex="\u2014")), "check")
        self.assertEqual(build.rung(rule("x", "Verify numbers", evidence=("a", "b"))), "checker")
        self.assertEqual(build.rung(rule("x", "Warm tone")), "guide")

    def test_build_puts_each_rule_on_its_rung_and_gate_blocks(self):
        out = Path(mkdtemp()) / "folder"
        rules = [rule("r1", "Never write the word synergy", regex=r"(?i)\bsynergy\b"),
                 rule("r2", "Check every number against its source", kind="data and numbers", evidence=("a", "b")),
                 rule("r3", "Open with the answer"),
                 rule("r4", "Use the client's German terms", kind="marketing and clients", scope="Client X")]
        m = build.build(Path("."), ROOT / "starter", out, rules, routing={"kinds": {"writing and letters": {"shape": "team"}}},
                        trust={"writing and letters": {"level": "ask more"}})
        self.assertEqual(m["rules"], {"check": ["r1"], "checker": ["r2"], "guide": ["r3"], "scoped": ["r4"]})
        self.assertIn("Check every number", (out / "team" / "checker-duties.md").read_text())
        self.assertIn("Open with the answer", (out / "skills" / "writing" / "STYLE.md").read_text())
        self.assertTrue((out / "skills" / "data" / "SKILL.md").exists())
        self.assertIn("Client X", (out / "clients" / "client-x.md").read_text())
        self.assertNotIn("German terms", (out / "skills" / "marketing" / "SKILL.md").read_text()
                         if (out / "skills" / "marketing" / "SKILL.md").exists() else "")
        for name in ("maker", "checker", "judge"):
            self.assertTrue((out / ".claude" / "agents" / f"{name}.md").exists())
        self.assertEqual((out / "CLAUDE.md").read_text(), "@AGENTS.md\n")
        answer = out / "workspace" / "answer.md"
        answer.write_text("Our synergy plan is ready.\n")
        bad = subprocess.run([sys.executable, str(out / "checks" / "check_answer.py"), str(answer)], capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("synergy", bad.stdout)
        self.assertTrue(bad.stdout.strip().splitlines()[-1].startswith("FAIL"))

    def test_build_never_replaces_its_own_base(self):
        base = Path(mkdtemp()) / "folder"
        shutil.copytree(ROOT / "starter", base)
        for out in (base, base / "inner"):
            with self.assertRaises(ValueError):
                build.build(Path("."), base, out, [])
        self.assertTrue((base / "AGENTS.md").exists())

    def test_client_scope_names_never_overwrite_each_other(self):
        scopes = ["Client X", "Client A", "Client-A", "Other", "العربية", "日本語", "!!!"]
        rules = [rule(f"r{i}", f"Unique instruction {i}", scope=scope) for i, scope in enumerate(scopes)]
        out = Path(mkdtemp()) / "folder"
        build.build(Path("."), ROOT / "starter", out, rules)
        first = {p.name: p.read_text() for p in (out / "clients").glob("*.md")}
        self.assertEqual(len(first), len(scopes))
        self.assertIn("client-x.md", first)
        for i, scope in enumerate(scopes):
            self.assertEqual(sum(scope in text and f"Unique instruction {i}" in text for text in first.values()), 1)
        build.build(Path("."), ROOT / "starter", out, list(reversed(rules)))
        self.assertEqual(first, {p.name: p.read_text() for p in (out / "clients").glob("*.md")})

    def test_cli_preview_preserves_the_live_folder(self):
        p = profile_with([], [], [rule("r001", "Approved one", status="approved"), rule("r002", "Waiting one")])
        live = p / "live"
        live.mkdir()
        (live / "keep.txt").write_text("live version")
        (p / "setup.json").write_text(json.dumps({"base": str(ROOT / "starter"), "folder": str(live)}))
        command = [sys.executable, str(ROOT / "pipeline" / "apprentice.py"), "build", "--profile", str(p), "--preview"]
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((live / "keep.txt").read_text(), "live version")
        self.assertTrue((p / "preview-folder" / "apprentice.json").exists())
        for out in (live, live / "nested", p):
            refused = subprocess.run(command + ["--out", str(out)], capture_output=True, text=True)
            self.assertNotEqual(refused.returncode, 0)
            self.assertEqual((live / "keep.txt").read_text(), "live version")

    def test_conflicting_rules_are_flagged(self):
        a = rule("r1", "Always include detailed source links for each claim")
        b = rule("r2", "Never include detailed source links for each claim")
        self.assertEqual(build.conflicts([a, b]), [("r1", "r2")])


class Phase2(unittest.TestCase):
    def test_summary_needs_wins_over_most_runs(self):
        vs = [{"pair": "team vs folder", "kind": "writing", "run": r, "winner": w}
              for r, w in [(1, "team"), (1, "team"), (2, "team"), (2, "folder"), (3, "split"), (3, "folder")]]
        s = prove.summarise(vs, [], [{"name": "folder"}, {"name": "team"}], 3)["pairs"]["team vs folder"]
        self.assertEqual((s["win"], s["loss"], s["split"], s["runs_won"]), (3, 2, 1, 1))
        self.assertFalse(s["earns_its_place"])  # more wins overall, but it won only one run of three

    def test_no_test_run_can_open_the_answer_key_or_the_projects(self):
        home = Path(tempfile.mkdtemp()).resolve()
        profile = home / "Apprentice" / "me"
        profile.mkdir(parents=True)
        (home / ".codex").mkdir()
        write_jsonl(profile / "events.jsonl", [dict(ev("a", "2026-11-01T10:00", "x"), path=str(home / "clients" / "acme")),
                                               dict(ev("b", "2026-11-01T10:00", "x"), path="")])
        self.assertEqual(prove.private_folders(profile, home), sorted([home / ".codex", home / "clients", profile]))
        seen, real, model = [], llm._run, llm._model
        llm._model = lambda: []
        llm._run = lambda cmd, *a, **k: (seen.append(" ".join(cmd)), (0, 1.0))[1]
        try:
            box = home / "box"
            box.mkdir()
            llm.work(box, "x", "t", locked=[profile])
        finally:
            llm._run, llm._model = real, model
        self.assertIn(f'"{profile}" = "deny"', seen[0])
        self.assertIn('":project_roots" = {"." = "write"}', seen[0])
        self.assertNotIn("workspace-write", seen[0])  # the two sandboxes don't mix: that flag would drop the rules

    def test_trust_levels(self):
        events = [ev(f"e{i}", "2026-11-01T10:00", "x", prev="reply") for i in range(40)]
        notes = [{"id": f"e{i}", "kind": "correction" if i < 4 else "go-ahead" if i < 30 else "request", "themes": [],
                  "areas": ["writing and letters"]} for i in range(40)]
        t = knowme.trust(profile_with(events, notes))
        self.assertTrue(t["writing and letters"]["level"].startswith("ask more"))  # 10 fixes per 100


    def test_routing_is_proposed_then_needs_a_yes(self):
        events = [ev("t1", "2026-12-02T10:00", "x"), ev("t2", "2026-12-03T10:00", "y")]
        notes = [{"id": "t1", "kind": "correction", "themes": [], "areas": ["writing and letters"]},
                 {"id": "t2", "kind": "correction", "themes": [], "areas": ["data and numbers"]}]
        p = profile_with(events, notes)
        (p / "awareness").mkdir(exist_ok=True)
        vs = [{"pair": "team+rules vs folder", "test": "t1", "run": 1, "winner": "team+rules"},
              {"pair": "team+rules vs folder", "test": "t2", "run": 1, "winner": "folder"},
              {"pair": "folder+rules vs folder", "test": "t2", "run": 1, "winner": "folder+rules"}]
        prop = prove.propose_routing(p, vs)
        self.assertEqual({k: v["shape"] for k, v in prop["kinds"].items()},
                         {"writing and letters": "team", "data and numbers": "folder"})
        self.assertEqual(prop["status"], "proposed")
        (p / "awareness" / "routing-proposed.json").write_text(json.dumps(prop))
        self.assertFalse((p / "awareness" / "routing.json").exists())
        review.accept_routing(p)
        self.assertEqual(json.loads((p / "awareness" / "routing.json").read_text())["status"], "approved")


class Phase3(unittest.TestCase):
    def test_score_and_seal(self):
        xs = [{"id": "a", "actual": "corrected"}, {"id": "b", "actual": "accepted"}, {"id": "c", "actual": "moved on"}]
        preds = [{"id": "a", "reaction": "corrected", "confidence": 0.9, "likely_words": ""},
                 {"id": "b", "reaction": "corrected", "confidence": 0.6, "likely_words": ""},
                 {"id": "c", "reaction": "moved on", "confidence": 0.3, "likely_words": ""}]
        s = knowme.score(xs, preds)
        self.assertEqual(s["accuracy"], 0.67)
        self.assertEqual(s["judge_agreement_accept_vs_correct"], 0.5)
        f = Path(mkdtemp()) / "sealed.json"
        h = knowme.seal(f, preds)
        import hashlib
        self.assertEqual(hashlib.sha256(f.read_bytes()).hexdigest(), h)


class Phase4(unittest.TestCase):
    def test_starter_and_onboard_carry_no_owner(self):
        text = "\n".join(p.read_text() for p in (ROOT / "starter").rglob("*.md"))
        self.assertIn("{name}", text)  # a blank to fill in, where a name would be
        out = Path(mkdtemp()) / "sara"
        build.onboard(ROOT / "starter", out, "Sara", "Sara is a data journalist.")
        agents = (out / "AGENTS.md").read_text()
        self.assertIn("# Work the way Sara works", agents)
        self.assertIn("Sara is a data journalist.", agents)
        with self.assertRaises(FileExistsError):
            build.onboard(ROOT / "starter", out, "Sara", "again")

    def test_share_card_refuses_the_persons_words(self):
        p = profile_with([ev("a", "2026-11-01T10:00", "please never send the quarterly numbers to anyone outside")], [])
        clean = export.share_card({"pairs": {}, "cost": {}}, {"kinds": {"writing": {"shape": "team"}}}, p / "card.json", p / "events.jsonl")
        self.assertEqual(clean["shapes"], {"writing": "team"})
        with self.assertRaises(ValueError):
            export.share_card({"pairs": {}, "cost": {}}, {"kinds": {"never send the quarterly numbers to anyone": {"shape": "x"}}},
                              p / "card2.json", p / "events.jsonl")
        self.assertFalse((p / "card2.json").exists())

    def test_export_targets(self):
        folder = Path(mkdtemp()) / "f"
        build.build(Path("."), ROOT / "starter", folder, [rule("r1", "Open with the answer")])
        t = export.export(folder, folder.parent / "out", "demo")
        self.assertEqual(sorted(t), ["buzz", "claude-code", "codex", "foundry"])
        agents = json.loads(Path(t["foundry"]).read_text())["agents"]
        self.assertEqual([a["name"] for a in agents], ["demo-maker", "demo-checker"])


class Budget(unittest.TestCase):
    def test_guard_stops_at_cap(self):
        real = llm.weekly_used_pct
        llm.weekly_used_pct = lambda *a, **k: llm.CAP
        try:
            with self.assertRaises(llm.BudgetStop):
                llm.guard("a test")
        finally:
            llm.weekly_used_pct = real

    def test_weekly_budget_uses_the_weekly_window_in_either_slot(self):
        weekly = {"usedPercent": 91, "windowDurationMins": 10080}
        short = {"usedPercent": 12, "windowDurationMins": 300}
        for limits in ({"primary": weekly}, {"primary": short, "secondary": weekly}):
            with patch.object(llm, "_usage", {"t": 0.0, "pct": None}), patch.object(llm, "_app_server", return_value={"rateLimits": limits}):
                self.assertEqual(llm.weekly_used_pct(0), 91)
                with self.assertRaises(llm.BudgetStop):
                    llm.guard("synthetic call")
        with patch.object(llm, "_usage", {"t": 0.0, "pct": None}), patch.object(llm, "_app_server", return_value={"rateLimits": {"primary": short}}):
            self.assertIsNone(llm.weekly_used_pct(0))

    def test_app_server_timeout_covers_silence_and_partial_lines(self):
        real = subprocess.Popen
        for partial in (False, True):
            code = ("import sys,time; " + ("sys.stdout.write('{'); sys.stdout.flush(); " if partial else "") + "time.sleep(60)")
            with patch.object(llm.subprocess, "Popen", wraps=subprocess.Popen) as spawn:
                spawn.side_effect = lambda command, **kw: real([sys.executable, "-c", code], **kw)
                started = time.monotonic()
                self.assertIsNone(llm._app_server("model/list", timeout=0.1))
                self.assertLess(time.monotonic() - started, 3)

    def test_relative_privacy_probe_checks_the_existing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            secret = Path(tmp) / "diary.txt"
            secret.write_text("synthetic private text")
            relative = Path(os.path.relpath(secret))
            commands = []

            real_run = subprocess.run
            def probe(command, **kwargs):
                commands.append(command)
                return real_run(command[command.index("--") + 1:], **kwargs)

            with patch.object(llm.subprocess, "run", side_effect=probe):
                self.assertFalse(llm.files_are_closed(relative))
            self.assertEqual(Path(commands[-1][-1]), secret.resolve())
            with self.assertRaises(FileNotFoundError):
                llm.files_are_closed(Path(tmp) / "missing")


if __name__ == "__main__":
    unittest.main()
