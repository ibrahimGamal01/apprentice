"""Before anything else: can this computer run Apprentice, and does the person agree to what it reads and sends?"""
import json
import subprocess
import sys
import time
from pathlib import Path

import llm

NAMES = {"codex": "Codex", "claude-code": "Claude Code"}


def doctor(profile: Path) -> list:
    """[(ok, what, what to do about it)]. ok is None for something worth knowing that doesn't stop anything."""
    out = [(sys.version_info >= (3, 9), f"Python {sys.version.split()[0]}", "Python 3.9 or newer is needed")]
    try:
        v = subprocess.run([llm.CODEX, "--version"], capture_output=True, text=True, timeout=30).stdout.strip()
        out.append((bool(v), v or "Codex", "Codex didn't answer; reinstall it"))
        s = subprocess.run([llm.CODEX, "login", "status"], capture_output=True, text=True, timeout=30, env=llm._env())
        out.append((s.returncode == 0, "Signed in to Codex", "run: codex login"))
    except (OSError, subprocess.TimeoutExpired):
        out.append((False, "Codex", "install Codex first: https://developers.openai.com/codex"))
        return out
    used = llm.weekly_used_pct(0)
    if used is None:
        out.append((None, "Weekly Codex use can't be read on this account, so the budget stop won't work", ""))
    else:
        out.append((used < llm.CAP, f"Weekly Codex use is {used}%", f"Apprentice stops at {llm.CAP:.0f}%; wait for the weekly reset or raise APPRENTICE_MAX_WEEKLY_PCT"))
    for source, root, pattern in (("codex", "~/.codex/sessions", "**/*.jsonl"), ("claude-code", "~/.claude/projects", "*/*.jsonl")):
        n = sum(1 for _ in Path(root).expanduser().glob(pattern))
        out.append((None, f"{NAMES[source]}: {n} session files", ""))
    try:
        profile.mkdir(parents=True, exist_ok=True)
        profile.chmod(0o700)  # only this person's own account can open it
        test = profile / ".write-test"
        test.write_text("private")
        try:
            closed = llm.files_are_closed(test)
        finally:
            test.unlink()
        out.append((True, f"Private profile: {profile}", ""))
        out.append((closed, "The model that sorts your sessions can't open your files", "this Codex can't close them off; update Codex and try again" + (
            "" if sys.platform == "darwin" else ". On some Linux versions, such as Ubuntu 24.04, the system blocks Codex's sandbox; Codex's own guide says how to allow it")))
    except subprocess.TimeoutExpired:
        out.append((False, "Codex sandbox", "it didn't answer; update Codex and try again"))
    except OSError as e:
        out.append((False, f"Private profile: {profile}", f"can't write there ({e.strerror})"))
    return out


def notice(profile: Path, counts: dict, skipped: list) -> str:
    """What is read, what is kept and what is sent, with this person's real numbers."""
    total, per = sum(counts.values()), " and ".join(f"{n} in {NAMES[s]}" for s, n in sorted(counts.items()))
    lines = [
        "Before any model reads your work, here is exactly what happens.", "",
        f"Read, on this computer only: the {total} messages you typed ({per}). Your files, code and attachments are not opened,",
        "and the model has no way to open them.",
        f"Kept, on this computer only: a copy of those messages in {profile}. Keys, passwords, emails, phone and card",
        "numbers are masked first. Names of people and companies are not, and masking can miss an unusual secret.",
        "Sent to OpenAI, through your own Codex account: how each session started (up to three messages, 260 characters each),",
        "and your corrections together with the request and the end of the reply they were about.",
    ]
    if counts.get("claude-code"):
        lines.append("That includes your Claude Code sessions. To leave those out, stop here and add: --sources codex")
    lines.append(("Left out, as you asked: " + ", ".join(skipped) + ".") if skipped else
                 "To leave out a confidential project or client, stop here and add: --exclude FOLDER-NAME")
    lines.append("Nothing goes to whoever gave you Apprentice. Nothing in your Codex changes until you run install.")
    return "\n".join(lines)


def agreed(profile: Path, sources: list, skipped: list) -> bool:
    f = profile / "consent.json"
    old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"sources": [], "left_out": []}
    return f.exists() and set(sources) <= set(old["sources"]) and set(old["left_out"]) <= set(skipped)


def consent(profile: Path, counts: dict, sources: list, skipped: list, yes=False) -> bool:
    """Ask once, and again only when more would be read than the person said yes to."""
    f = profile / "consent.json"
    if agreed(profile, sources, skipped):
        return True
    print(notice(profile, counts, skipped))
    if not yes:
        if not sys.stdin.isatty():
            print("\nNot started: this needs your yes. Run it in a terminal, or add --yes once you have read the notice.")
            return False
        if input("\nGo ahead? Type yes: ").strip().lower() not in ("yes", "y"):
            print("Stopped. Nothing was sent.")
            return False
    f.write_text(json.dumps({"date": time.strftime("%Y-%m-%dT%H:%M:%S"), "sources": sorted(sources), "left_out": sorted(skipped),
                             "how": "--yes" if yes else "typed yes"}, indent=2), encoding="utf-8")
    return True
