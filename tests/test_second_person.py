"""Phase 4: Apprentice works for someone who is not its first user.

A made-up data journalist's sessions, written the way the Claude Code terminal writes them (no promptSource),
go through observe, notice, onboard and build. Nothing of the first user may appear in her folder.
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

import build  # noqa: E402
import export  # noqa: E402
from common import read_jsonl, write_jsonl  # noqa: E402
from notice import classify, mirror  # noqa: E402
from observe import observe  # noqa: E402

TURNS = [
    ("user", "Summarise the council budget table for tomorrow's story", "2026-11-02T09:00:00Z"),
    ("assistant", "Here is a 900 word summary with every line item explained in detail.", "2026-11-02T09:01:00Z"),
    ("user", "no, too long. readers need the three biggest changes and the total, nothing else", "2026-11-02T09:02:00Z"),
    ("assistant", "Revised: the three biggest changes and the total.", "2026-11-02T09:03:00Z"),
    ("user", "from now on always give the source page number next to every figure", "2026-11-02T09:04:00Z"),
    ("assistant", "Understood.", "2026-11-02T09:05:00Z"),
    ("user", "great, ship it", "2026-11-02T09:06:00Z"),
]


def write_sessions(root: Path) -> None:
    project = root / "-Users-sara-newsroom"
    project.mkdir(parents=True)
    with open(project / "s-sara-1.jsonl", "w") as fh:
        fh.write(json.dumps({"type": "summary", "summary": "budget"}, separators=(",", ":")) + "\n")
        fh.write(json.dumps({"type": "user", "isCompactSummary": True, "message": {"role": "user", "content":
                             "This session is being continued from a previous conversation."}, "timestamp": "2026-11-02T08:59:00Z",
                             "cwd": "/Users/sara/newsroom"}, separators=(",", ":")) + "\n")
        for role, text, when in TURNS:
            content = text if role == "user" else [{"type": "text", "text": text}]
            fh.write(json.dumps({"message": {"role": role, "content": content}, "type": role, "timestamp": when,
                                 "cwd": "/Users/sara/newsroom", "sessionId": "s-sara-1"}, separators=(",", ":")) + "\n")


class SecondPerson(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="apprentice-sara-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_her_history_becomes_her_folder(self):
        write_sessions(self.tmp / "claude")
        (self.tmp / "codex").mkdir()
        profile = self.tmp / "profile"
        stats = observe(profile / "events.jsonl", self.tmp / "claude", self.tmp / "codex")
        self.assertEqual(stats["kept"], 4)  # her four typed messages; the compaction summary is not hers
        events = list(read_jsonl(profile / "events.jsonl"))
        notes = [classify(e) for e in events]
        write_jsonl(profile / "notices.jsonl", notes)
        kinds = [n["kind"] for n in notes]
        self.assertEqual(kinds, ["request", "correction", "standing rule", "approval"])
        self.assertEqual(mirror(events, notes)["projects"][0][0], "newsroom")

        folder = self.tmp / "folder"
        build.onboard(ROOT / "starter", folder, "Sara", "Sara is a data journalist who turns public records into stories.")
        rules = [{"id": "r001", "text": "Give the source page number next to every figure", "why": "she said so",
                  "kind_of_work": "data and numbers", "scope": "everywhere", "evidence": [events[2]["id"]],
                  "violation_regex": None, "confidence": "high", "in_folder": "new", "first_seen": "2026-11-02",
                  "last_seen": "2026-11-02", "status": "approved"}]
        out = self.tmp / "built"
        build.build(profile, folder, out, rules)
        text = "\n".join(p.read_text() for p in out.rglob("*.md"))
        self.assertIn("Work the way Sara works", text)
        self.assertIn("source page number", text)
        for word in ("{name}", "{about}", "/Users/"):
            self.assertNotIn(word, text)
        card = self.tmp / "card.json"
        export.share_card({"pairs": {}, "cost": {}}, {"kinds": {"data and numbers": {"shape": "folder"}}}, card, profile / "events.jsonl")
        self.assertTrue(card.exists())


if __name__ == "__main__":
    unittest.main()
