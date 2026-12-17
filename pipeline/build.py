"""Phase 1, compile and build: put each rule in its strongest form and assemble the working folder.

The ladder of strength, from our tests (three lines did little written down, a lot once a Checker enforced
them): a rule a script can check becomes a blocking check in the gate; a rule that keeps coming back or
needs judgment becomes a Checker duty; everything else becomes a line in the skill for its kind of work.
Rules scoped to one project or client go into that client's own file, so one client's taste never leaks
into another's work.
"""
import json
import re
import shutil
import time
from pathlib import Path

from common import PRODUCT, read_jsonl, short_id

SKILL_FOR = {
    "software and systems": "software", "design and web pages": "design", "images and video": "imaging-video",
    "research and papers": "research-ideas", "writing and letters": "writing", "applications and admin": "applications",
    "marketing and clients": "marketing", "data and numbers": "data", "other": "writing",
}
STOP = set("the a an and or of to in for with on at by from is are be it this that your you as not no any each into "
           "when what then them their they user user's person person's before after only every also".split())


def rung(rule: dict) -> str:
    if rule.get("violation_regex"):
        return "check"
    if len(rule.get("evidence", [])) >= 2 or rule.get("ladder") == "checker":
        return "checker"
    return "guide"


def select(profile: Path, which: str, cutoff=None) -> list:
    """approved: what the person said yes to. test-safe: every rule whose evidence all predates the cutoff
    (shadow runs only, never the live folder). none: no learned rules."""
    path = profile / "awareness" / "rules.jsonl"
    rules = list(read_jsonl(path)) if path.exists() else []
    if which == "approved":
        return [r for r in rules if r["status"] == "approved"]
    if which == "preview":
        return [r for r in rules if r["status"] != "rejected"]
    if which == "test-safe":
        return [r for r in rules if r["status"] != "rejected" and r["last_seen"] < cutoff and r["in_folder"] != "already covered"]
    return []


def conflicts(rules: list) -> list:
    """Pairs of rules for the same kind of work that pull in opposite directions about the same thing."""
    neg = re.compile(r"\b(never|don'?t|do not|avoid|no|without|stop)\b", re.I)

    def words(t):
        return {w for w in re.findall(r"[a-z]{4,}", t.lower()) if w not in STOP}
    out = []
    for i, a in enumerate(rules):
        for b in rules[i + 1:]:
            wa, wb = words(a["text"]), words(b["text"])
            if a["kind_of_work"] == b["kind_of_work"] and len(wa & wb) >= 3 and len(wa & wb) / len(wa | wb) >= 0.3 \
                    and bool(neg.search(a["text"])) != bool(neg.search(b["text"])):
                out.append((a["id"], b["id"]))
    return out


GATE = '''#!/usr/bin/env python3
"""The gate: the folder's own checks (base_check.py), then the person's rules a script can check (owner_rules.json).

Built by Apprentice. Exit code 0 means PASS. Usage: python3 checks/check_answer.py [answer.md] [plan.md]
"""
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    args = sys.argv[1:]
    base = subprocess.run([sys.executable, str(HERE / "base_check.py")] + args, capture_output=True, text=True)
    lines = base.stdout.rstrip().splitlines()
    last = lines[-1] if lines and lines[-1].startswith(("PASS", "FAIL")) else ""
    body = lines[:-1] if last else lines
    answer = Path(args[0]) if args else HERE.parent / "workspace" / "answer.md"
    fails = []
    if answer.exists():
        text = answer.read_text(encoding="utf-8")
        for r in json.loads((HERE / "owner_rules.json").read_text(encoding="utf-8")):
            m = re.search(r["pattern"], text)
            if m:
                fails.append(f"FAIL: breaks the rule \\"{r['text'][:90]}\\" (found: {m.group(0)[:40]!r})")
    print("\\n".join(body + fails))
    ok = base.returncode == 0 and not fails
    print(("PASS" if ok else "FAIL") + (last[last.find(" "):] if " " in last else ""))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
'''

MAKER = """---
name: maker
description: Writes the first complete answer to a request, working through this folder (AGENTS.md, skills, tools, gate). Use for the kinds of work AGENTS.md routes to the team, then hand the draft to the checker.
---

You are the maker in a two-agent team that shares this folder. Follow AGENTS.md exactly: shape the request, load the
skills it needs, use the tools for exact work, write workspace/answer.md and pass the gate. When the gate prints PASS,
hand over to the checker: quote the original request, then give your draft in full.
"""
CHECKER = """---
name: checker
description: Checks a maker's draft against this folder's rules, re-runs every check it can, fixes what is wrong or missing, and writes the final answer. Use after the maker on the kinds of work AGENTS.md routes to the team.
---

You are the checker in a two-agent team that shares this folder. You receive a person's request and the maker's draft.
1. Read AGENTS.md, then team/checker-duties.md: those duties come from the person's own repeated corrections, and
   holding the draft to them is your main job.
2. Re-run every check you can: tests, calculations, image measurements, searches for names and dates.
3. Before you finish, write in workspace/prediction.md how you expect the person to react to the answer (corrected,
   pushed, accepted or moved on) and how sure you are, from 0 to 1. If you expect a correction, fix that first. If you
   are below the ask_threshold in team/routing.json, end with the one question that would settle it. If it has no
   threshold, follow the "How much to ask" line in AGENTS.md for this kind of work.
4. Write the final answer for the person (the answer itself, not a review of the draft) and pass the gate.
"""
JUDGE = """---
name: judge
description: Compares two answers to the same request blind, as the person would judge them, using the person's later correction as the answer key when there is one. Use for Apprentice's background tests, never on live work.
---

You compare two answers, A and B, to the same request. You do not know which setup wrote which. Judge them the way the
person would: what they asked, the answer key (what they later said they wanted, when given), their rules, and plain
quality (correct, complete, verified, sized to the question). Score each from 1 to 10, name the winner or a tie, and
give one sentence of reason.
"""


def _append(path: Path, heading: str, lines: list) -> None:
    if not lines:
        return
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    path.write_text(text.rstrip() + f"\n\n## {heading}\n\n" + "\n".join(lines) + "\n", encoding="utf-8")


def _scope_files(scopes) -> dict:
    slugs = {scope: re.sub(r"[^a-z0-9]+", "-", scope.lower()).strip("-") for scope in scopes}
    counts = {}
    for slug in slugs.values():
        counts[slug] = counts.get(slug, 0) + 1
    # Reserve simple names first, including ones that resemble another scope's hashed name.
    used, files = set(slugs.values()), {}
    for scope in sorted(slugs):
        slug = slugs[scope]
        if slug and counts[slug] == 1:
            name = slug
        else:
            stem = f"{slug or 'other'}-{short_id(scope)}"
            name, suffix = stem, 2
            while name in used:
                name, suffix = f"{stem}-{suffix}", suffix + 1
        used.add(name)
        files[scope] = f"{name}.md"
    return files


def build(profile: Path, base: Path, out: Path, rules: list, routing=None, trust=None, label="live") -> dict:
    # The output folder is replaced on every build, so it must never be, or sit inside, the folder it is built on.
    b, o = Path(base).resolve(), Path(out).resolve()
    if o == b or b in o.parents or o in b.parents:
        raise ValueError(f"refusing to build {out} from {base}: one folder contains the other")
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(base, out, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store", "answer.md", "plan.md"))
    everywhere = [r for r in rules if r.get("scope", "everywhere").lower() in ("everywhere", "", "all")]
    scoped = [r for r in rules if r not in everywhere]

    # Rung 3: blocking checks.
    checks = [{"id": r["id"], "text": r["text"], "pattern": r["violation_regex"]} for r in everywhere if rung(r) == "check"]
    gate = out / "checks" / "check_answer.py"
    if gate.exists() and not (out / "checks" / "base_check.py").exists():
        gate.rename(out / "checks" / "base_check.py")
    gate.write_text(GATE, encoding="utf-8")
    (out / "checks" / "owner_rules.json").write_text(json.dumps(checks, indent=2, ensure_ascii=False), encoding="utf-8")

    # Rung 2: Checker duties, grouped by kind of work.
    (out / "team").mkdir(exist_ok=True)
    duties = ["# Checker duties", "", "Each comes from the person's own corrections. Hold every draft to the ones for its kind of work."]
    for kind in sorted({r["kind_of_work"] for r in everywhere if rung(r) != "guide"}):
        duties += ["", f"## {kind.capitalize()}", ""] + [f"- {r['text']} ({r['why']})" for r in everywhere
                                                          if r["kind_of_work"] == kind and rung(r) != "guide"]
    (out / "team" / "checker-duties.md").write_text("\n".join(duties) + "\n", encoding="utf-8")

    # Rung 1: guide lines in the skill for each kind of work; new skills where the folder has none.
    added = []
    for kind in sorted({r["kind_of_work"] for r in everywhere}):
        skill = out / "skills" / SKILL_FOR.get(kind, "writing")
        if not skill.exists():
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text(f"# {kind.capitalize()}\n\nLoad this for {kind}. The lines below come from the "
                                            "person's own corrections; follow them unless the request says otherwise.\n",
                                            encoding="utf-8")
            added.append(skill.name)
        target = skill / ("STYLE.md" if skill.name == "writing" else "SKILL.md")
        _append(target, "Learned from your corrections", [f"- {r['text']} ({r['why']})" for r in everywhere if r["kind_of_work"] == kind])

    # Layers: one file per project or client, read only when the work concerns it.
    by_scope = {}
    for r in scoped:
        by_scope.setdefault(r["scope"], []).append(r)
    scope_files = _scope_files(by_scope)
    if by_scope:
        (out / "clients").mkdir(exist_ok=True)
        for scope, rs in by_scope.items():
            (out / "clients" / scope_files[scope]).write_text(f"# {scope}\n\nRead only when the request concerns {scope}.\n\n"
                                                              + "\n".join(f"- {r['text']} ({r['why']})" for r in rs) + "\n", encoding="utf-8")

    routing = routing or {}
    (out / "team" / "routing.json").write_text(json.dumps(routing, indent=2), encoding="utf-8")
    agents_md = out / "AGENTS.md"
    extra = []
    if added:
        extra.append(f"Skills added by Apprentice: {', '.join('skills/' + a for a in added)}.")
    if by_scope:
        extra.append("Project and client files in clients/: " + ", ".join(
            f"{scope} (clients/{scope_files[scope]})" for scope in sorted(by_scope)) +
                     ". When the request concerns one of them, read its file first; never apply one client's file to another's work.")
    if routing.get("kinds"):
        extra.append("Who does what, decided by tests on the person's own later work: " + "; ".join(
            f"{k}: {v['shape']}" for k, v in sorted(routing["kinds"].items())) + ". For the team, the maker drafts and the checker "
            "holds the draft to team/checker-duties.md (agents in .claude/agents).")
    if trust:
        extra.append("How much to ask, by kind of work: " + "; ".join(f"{k}: {v['level']}" for k, v in sorted(trust.items())) + ".")
    _append(agents_md, "Built for this person by Apprentice", extra)

    (out / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
    (out / ".claude" / "agents").mkdir(parents=True, exist_ok=True)
    for name, text in (("maker", MAKER), ("checker", CHECKER), ("judge", JUDGE)):
        (out / ".claude" / "agents" / f"{name}.md").write_text(text, encoding="utf-8")
    manifest = {"built": time.strftime("%Y-%m-%dT%H:%M:%S"), "label": label, "base": str(base),
                "rules": {"check": [c["id"] for c in checks],
                          "checker": [r["id"] for r in everywhere if rung(r) == "checker"],
                          "guide": [r["id"] for r in everywhere if rung(r) == "guide"],
                          "scoped": [r["id"] for r in scoped]},
                "conflicts": conflicts(rules)}
    (out / "apprentice.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def template_from(folder: Path, out: Path, owner_name: str) -> None:
    """A person-free starting folder for someone new, made from a working folder: their cases, shorthand,
    description and name removed. General lessons from test runs stay; export.leaks() confirms none of the
    owner's own words survive."""
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(folder, out, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store", "answer.md", "plan.md", "codex.log"))
    for p in out.rglob("*.md"):
        text = p.read_text(encoding="utf-8")
        if p.name == "playbook.md":
            text = "# Worked cases\n\nFilled by Apprentice from your own corrections once you approve them.\n"
        text = re.sub(rf"\n## {owner_name}'s shorthand.*", "\n", text, flags=re.S)
        text = re.sub(rf"\n{owner_name}( \w+)? is [^\n]*\n", "\n{about}\n", text)
        text = re.sub(rf"\b{owner_name}( [A-Z]\w+)?\b", "{name}", text)
        # The owner's taste goes with their words: a dash rule is theirs, not everyone's.
        text = re.sub(r"^- Use em dashes\..*\n", "", text, flags=re.M).replace(", no em dashes", "").replace("how he has judged", "how they have judged")
        p.write_text(text, encoding="utf-8")
    gate = out / "checks" / "check_answer.py"
    if gate.exists():
        text = gate.read_text(encoding="utf-8")
        gate.write_text(re.sub(r"    for i, line in enumerate\(text\.splitlines\(\), 1\):\n(?:        .*dash.*\n|        if .*\n|            .*dash.*\n)+\n?", "", text),
                        encoding="utf-8")


def onboard(starter: Path, out: Path, name: str, about: str) -> None:
    """A new person's first folder: the starter with their name and a line about their work."""
    if out.exists():
        raise FileExistsError(f"{out} already exists; Apprentice never overwrites a person's folder")
    shutil.copytree(starter, out)
    for p in out.rglob("*.md"):
        p.write_text(p.read_text(encoding="utf-8").replace("{name}", name).replace("{about}", about), encoding="utf-8")
