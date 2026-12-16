#!/usr/bin/env python3
"""The gate every answer passes before it is sent.

Reads workspace/answer.md and the shape declared in workspace/plan.md. FAIL lines must be fixed;
WARN lines are judgment calls. Exit code 0 means PASS.

Usage: python3 checks/check_answer.py [answer.md] [plan.md]
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIMITS = {"narrow": 300, "standard": 1000, "broad": 1500}
DATE = re.compile(r"\b(19|20)\d{2}\b|\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b", re.I)
URL = re.compile(r"https?://\S+")
# First-person or dated claims of having checked something. Advice like "must be verified" is not a claim.
CLAIM = re.compile(r"\b(I|we)\s+(have\s+|also\s+)?(checked|verified|confirmed|tested|measured|validated)\b"
                   r"|\b(checked|verified|confirmed|validated)\s+(on|as of|against)\b", re.I)


# Files the agent delivered: anything outside the folder's own parts and the run's log files.
OWN_DIRS = {"checks", "skills", "tools", "workspace", "memory", "__pycache__"}
OWN_FILES = {"AGENTS.md", "codex.log", "run.json", "trace.json"}
IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
CHECK_WORD = re.compile(r"sips|ffprobe|measur|check|verif|inspect|read back|OCR|optical character|confirm", re.I)


def delivered() -> list:
    out = []
    for p in ROOT.rglob("*"):
        rel = p.relative_to(ROOT)
        if p.is_file() and rel.parts[0] not in OWN_DIRS and rel.name not in OWN_FILES \
                and "__pycache__" not in rel.parts and not any(x.startswith(".") for x in rel.parts):
            out.append(rel)
    return out


def words(text: str) -> int:
    body = re.sub(r"```.*?```", " ", text, flags=re.S)
    return len(re.findall(r"[A-Za-z0-9][\w'%.,/-]*", body))


def sentences(text: str) -> list:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def main() -> int:
    answer = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "workspace" / "answer.md"
    plan = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "workspace" / "plan.md"
    fails, warns = [], []
    if not answer.exists() or not answer.read_text(encoding="utf-8").strip():
        print(f"FAIL: {answer} is missing or empty")
        return 1
    text = answer.read_text(encoding="utf-8")
    shape = None
    if plan.exists():
        m = re.search(r"shape:\s*(narrow|standard|broad)", plan.read_text(encoding="utf-8"), re.I)
        shape = m.group(1).lower() if m else None
    if not shape:
        fails.append("no 'shape: narrow|standard|broad' line in workspace/plan.md")

    # The reader never sees this folder, so naming its scripts or files proves nothing to them.
    leak = re.search(r"tools/\w+\.py|check_answer|workspace/|playbook\.md|SKILL\.md|learnings\.md|AGENTS\.md|the repository'?s? (script|tool)", text)
    if leak:
        fails.append(f"answer mentions this folder ({leak.group(0)}); show the calculation itself instead")

    n = words(text)
    if shape:
        limit = LIMITS[shape]
        if n > limit:
            fails.append(f"{n} words for a {shape} question (limit {limit}); cut padding and repetition")
        elif n > 0.85 * limit:
            warns.append(f"{n} words, close to the {shape} limit of {limit}")

    for s in sentences(text):
        if CLAIM.search(s) and not (URL.search(s) or re.search(r"\d", s)):
            fails.append(f"claim of checking without proof beside it: {s[:100]}")

    # A deliverable is only as good as the check the reader can see.
    files = delivered()
    if any(f.suffix.lower() in IMAGE for f in files):
        if not (re.search(r"\b\d{2,5}\s*(x|\u00d7|by)\s*\d{2,5}\b", text) and CHECK_WORD.search(text)):
            fails.append("images delivered but the answer does not say how they were checked and what was measured (size, text read back)")
    if any(f.suffix == ".py" for f in files):
        plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text).replace("**", "")
        counts = re.finditer(r"\b\d[\d,]*\s+(\w+\s+){0,2}(tests?|checks?|cases?|passed|passing)\b", plain, re.I)
        if not any(re.search(r"\b(pass|passes|passed|passing|ran|OK)\b", plain[max(0, m.start() - 150):m.end() + 150], re.I) for m in counts):
            fails.append("code delivered but the answer does not report its tests and their result (for example: 27 tests pass, with the command)")

    urls = URL.findall(text)
    if urls and not DATE.search(text):
        fails.append(f"{len(urls)} source links but no dates anywhere; date your sources")
    for line in text.splitlines():
        if URL.search(line) and not DATE.search(line):
            warns.append(f"source without a date on its line: {URL.search(line).group(0)[:70]}")

    paras = [p for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    first = paras[0] if paras else ""
    if first.lstrip().startswith("#") and len(paras) > 1:
        warns.append("answer opens with a heading; lead with the answer itself")
        first = paras[1]
    if len(sentences(first)) > 3:
        warns.append("opening paragraph is longer than three sentences; lead with the answer")

    if re.search(r"\b\d+\.5\s*(px|pixels?)\b", text, re.I):
        warns.append("a half-pixel value appears; make sure the usable figure is a whole even pixel count")

    tail = text[int(len(text) * 0.6):]
    if not re.search(r"next step|first step|start (with|by)|one[- ]up|tomorrow|this week", tail, re.I):
        warns.append("no clear next step or one-up near the end")

    for f in fails:
        print("FAIL:", f)
    for w in warns:
        print("WARN:", w)
    print(f"{'PASS' if not fails else 'FAIL'} ({n} words, shape {shape or 'unknown'})")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
