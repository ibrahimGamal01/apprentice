"""Install: put a person's team into their Codex (or Claude Code), and take it out again without a trace.

Codex reads agents from <home>/agents/*.toml and standing instructions from <home>/AGENTS.md, so the main session
becomes the manager through a marked block in that file and every specialist becomes a real agent. Everything the
person already had stays as it was: their AGENTS.md text is kept around the block, and an agent of theirs with the
same name stops the install before anything is written.
"""
import json
import re
import shutil
import time
from pathlib import Path

START, END = "<!-- apprentice:start -->", "<!-- apprentice:end -->"
BLOCK = re.compile(r"\n*" + re.escape(START) + r".*?" + re.escape(END) + r"\n*", re.S)
RUNTIMES = {"codex": {"home": "~/.codex", "agents": ".codex/agents", "instructions": "AGENTS.md"},
            "claude": {"home": "~/.claude", "agents": ".claude/agents", "instructions": "CLAUDE.md"}}
RECORD = "apprentice-install.json"

SKILL = """---
name: apprentice
description: Organizes the person's AI work. Reads their past sessions, maps their projects, creates the agents that fit their work and the manager that runs them. Use when they ask to organize their work, set up or refresh their agents, see their work map, or ask who is on their team.
---

1. To show the team or the work map, read {folder}/team/manager.md and {folder}/WORK-MAP.md and say it in plain words.
2. To refresh the team from their newest sessions, ask them to open Terminal and run these, one at a time. You can't run them
   yourself: they need the person's own yes and a connection this session may not have.
   "{product}/apprentice" evolve
   "{product}/apprentice" install{flag}
3. To take it all out again, they run: "{product}/apprentice" uninstall{flag}
"""


def _home(runtime: str, home=None) -> Path:
    return Path(home or RUNTIMES[runtime]["home"]).expanduser()


def install(folder: Path, runtime="codex", home=None) -> dict:
    rt, home, folder = RUNTIMES[runtime], _home(runtime, home), Path(folder).resolve()
    source = folder / rt["agents"]
    files = sorted(source.glob("*.*")) if (folder / "team" / "manager.md").exists() else []
    if not files:
        raise FileNotFoundError(f"{folder} has no team yet; run organize first")
    team = json.loads((folder / "team" / "team.json").read_text(encoding="utf-8"))
    wanted = {a["name"] for a in team["agents"]} | {"checker"}
    files = [f for f in files if f.stem in wanted]
    record = home / RECORD
    old = json.loads(record.read_text(encoding="utf-8")) if record.exists() else {"files": []}
    skill = home / "skills" / "apprentice" / "SKILL.md"
    targets = {home / "agents" / f.name: f for f in files}
    clash = [str(t) for t in list(targets) + [skill] if t.exists() and str(t) not in old["files"]]
    if clash:
        raise FileExistsError("already there and not made by Apprentice, so nothing was changed: " + ", ".join(clash))

    (home / "agents").mkdir(parents=True, exist_ok=True)
    for gone in set(old["files"]) - {str(t) for t in targets} - {str(skill)}:
        Path(gone).unlink(missing_ok=True)  # an agent that left the team
    for target, f in targets.items():
        shutil.copyfile(f, target)
    skill.parent.mkdir(parents=True, exist_ok=True)
    skill.write_text(SKILL.format(folder=folder, product=Path(__file__).resolve().parent.parent,
                                  flag="" if runtime == "codex" else f" --runtime {runtime}"), encoding="utf-8")
    page = home / rt["instructions"]
    before = page.read_text(encoding="utf-8") if page.exists() else ""
    original = old["original"] if "original" in old else (before if page.exists() else None)
    kept = BLOCK.sub("\n\n", before).strip("\n")
    block = f"{START}\n{(folder / 'team' / 'manager.md').read_text(encoding='utf-8').rstrip()}\n{END}\n"
    page.write_text((kept + "\n\n" if kept.strip() else "") + block, encoding="utf-8")
    made = {"installed": time.strftime("%Y-%m-%dT%H:%M:%S"), "runtime": runtime, "folder": str(folder),
            "original": original, "files": [str(t) for t in targets] + [str(skill)]}
    record.write_text(json.dumps(made, indent=2), encoding="utf-8")
    return {"home": str(home), "agents": sorted(f.stem for f in files), "manager": str(page), "kept_their_instructions": bool(kept.strip())}


def uninstall(runtime="codex", home=None) -> dict:
    rt, home = RUNTIMES[runtime], _home(runtime, home)
    record = home / RECORD
    if not record.exists():
        raise FileNotFoundError(f"Apprentice is not installed in {home}")
    old = json.loads(record.read_text(encoding="utf-8"))
    for f in old["files"]:
        Path(f).unlink(missing_ok=True)
    skill = home / "skills" / "apprentice"
    if skill.is_dir() and not any(skill.iterdir()):
        skill.rmdir()
    page = home / rt["instructions"]
    if page.exists():
        rest = BLOCK.sub("\n\n", page.read_text(encoding="utf-8")).strip("\n")
        if old["original"] is not None and rest == old["original"].strip("\n"):
            page.write_text(old["original"], encoding="utf-8")  # untouched since: give back the exact file
        elif rest.strip():
            page.write_text(rest + "\n", encoding="utf-8")  # they edited around the block: keep their edits
        else:
            page.unlink()
    record.unlink()
    return {"home": str(home), "removed": len(old["files"])}


def usage(home=None, since="") -> dict:
    """Which agents really ran, read from Codex's own session records and not from what any answer claims."""
    runs, parents = {}, set()
    for f in sorted(_home("codex", home).glob("sessions/**/*.jsonl")):
        with open(f, encoding="utf-8", errors="ignore") as fh:
            try:
                meta = json.loads(fh.readline()).get("payload", {})
            except ValueError:
                continue
        if meta.get("timestamp", "") < since:
            continue
        spawn = meta["source"].get("subagent", {}) if isinstance(meta.get("source"), dict) else {}
        spawn = spawn.get("thread_spawn") if isinstance(spawn, dict) else None
        if spawn:
            runs.setdefault(spawn["parent_thread_id"], []).append(spawn.get("agent_role") or "unnamed")
        else:
            parents.add(meta.get("id"))
    return {"sessions": len(parents), "handed_over": runs}
