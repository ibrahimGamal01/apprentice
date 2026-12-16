#!/usr/bin/env python3
"""Build the release zip from exactly the files git tracks, checked for personal data and tested from the zip itself.

Usage: python3 tools/make_release.py [--profile DIR] [--names WORD ...]
--profile: a profile whose owner's messages must not appear anywhere in the package (no six words in a row).
--names: words that must not appear at all, such as the owner's employer or clients.
Nothing is uploaded. The zip and its SHA-256 land in dist/.
"""
import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from export import leaks  # noqa: E402

PERSONAL = re.compile(r"/Users/(?!sara\b)\w+|/home/\w+|[\w.+-]+@(?!example\.)[\w-]+\.(com|net|org|agency|one)\b|claude\.ai/artifact|\bsk-[A-Za-z0-9]{8}", re.I)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile")
    ap.add_argument("--names", nargs="*", default=[])
    a = ap.parse_args()
    version = (ROOT / "VERSION").read_text().strip()
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="apprentice-release-"))
    top = work / f"apprentice-{version}"
    top.mkdir()
    try:
        tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.split("\0")
        for item in filter(None, tracked):  # what is checked here is exactly what is public
            (top / item).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / item, top / item)
        bad, text = [], ""
        for p in sorted(x for x in top.rglob("*") if x.is_file()):
            body = p.read_text(encoding="utf-8")
            text += body + "\n"
            rel = p.relative_to(top)
            bad += [f"{rel}: {m.group(0)}" for m in PERSONAL.finditer(body)]
            bad += [f"{rel}: {n}" for n in a.names if re.search(rf"\b{re.escape(n)}\b", body, re.I)]
            bad += [f"{rel}: unfinished {m.group(0)}" for m in re.finditer(r"\{(COST|CODEX)\}", body)]
        if a.profile:
            bad += [f"the owner's words: {x!r}" for x in leaks(text, Path(a.profile) / "events.jsonl")]
        if bad:
            print("NOT BUILT. Take these out first:\n  " + "\n  ".join(bad[:40]))
            return 1
        out = dist / f"apprentice-{version}.zip"
        out.unlink(missing_ok=True)
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted(x for x in top.rglob("*") if x.is_file()):
                z.write(p, p.relative_to(work))
        # Test what a client will open, not the folder it came from.
        opened = work / "opened"
        subprocess.run(["unzip", "-q", str(out), "-d", str(opened)], check=True)
        t = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"], cwd=opened / top.name, capture_output=True, text=True)
        tail = t.stderr.strip().splitlines()[-3:]
        if t.returncode:
            out.unlink()
            print("NOT BUILT. Tests failed in the unpacked package:\n" + t.stderr[-2000:])
            return 1
        digest = hashlib.sha256(out.read_bytes()).hexdigest()
        (dist / f"{out.name}.sha256").write_text(f"{digest}  {out.name}\n")
        files = len(zipfile.ZipFile(out).namelist())
        print(f"{out}\n{files} files, {out.stat().st_size // 1024} KB, SHA-256 {digest}\nTests from the unpacked package: {tail[0]} {tail[-1]}")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
