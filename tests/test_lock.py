"""The privacy lock, tried with the real Codex. Needs Codex installed but no sign-in; skipped where it isn't there."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

import llm  # noqa: E402


@unittest.skipUnless(shutil.which(llm.CODEX) and sys.platform != "win32", "needs Codex on macOS or Linux")
class Lock(unittest.TestCase):
    def setUp(self):
        self.private = Path(tempfile.mkdtemp(prefix=".apprentice-lock-", dir=Path.home()))
        self.addCleanup(shutil.rmtree, self.private, True)
        (self.private / "diary.txt").write_text("private")

    def test_the_sorting_model_cannot_open_a_file(self):
        self.assertTrue(llm.files_are_closed(self.private / "diary.txt"))

    def test_a_test_run_cannot_open_a_locked_folder_but_can_work_in_its_own(self):
        box = self.private / "box"
        box.mkdir()

        def run(rules, command):
            return subprocess.run([llm.CODEX, "sandbox"] + llm._permit(rules) + ["--", "/bin/sh", "-c", command], cwd=box,
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        diary = self.private / "diary.txt"
        self.assertEqual(run(llm.work_rules(), f"cat '{diary}'").stdout, "private")  # without the lock it would be readable
        self.assertNotIn("private", run(llm.work_rules([self.private]), f"cat '{diary}'").stdout)
        self.assertEqual(run(llm.work_rules([self.private]), "echo hello > note && cat note").stdout.strip(), "hello")


if __name__ == "__main__":
    unittest.main()
