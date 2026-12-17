"""Phase 4: one folder, every runtime, and a setup card that can be shared without anyone's words.

Claude Code and Codex read the folder itself (CLAUDE.md imports AGENTS.md; .claude/agents holds the team).
Foundry gets agent definitions with instructions and knowledge files. Buzz gets the Maker and Checker roles for
an ACP bridge. The setup card says which shape won for which kind of work, with counts only; share_card() refuses
to write it if any run of the person's own words could be found inside it.
"""
import json
import re
import shlex
from pathlib import Path

from common import read_jsonl


def export(folder: Path, out: Path, person: str) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    agents_md = (folder / "AGENTS.md").read_text(encoding="utf-8")
    style = folder / "skills" / "writing" / "STYLE.md"
    duties = folder / "team" / "checker-duties.md"
    knowledge = sorted(str(p.relative_to(folder)) for p in folder.glob("skills/*/*.md")) + \
        sorted(str(p.relative_to(folder)) for p in folder.glob("clients/*.md"))
    targets = {}

    (out / "claude-code.md").write_text(
        f"Open {folder} in Claude Code. CLAUDE.md imports AGENTS.md, and .claude/agents holds the maker, checker and judge.\n"
        f"To load its instructions from another project, run: CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD=1 claude --add-dir {shlex.quote(str(folder))}\n", encoding="utf-8")
    targets["claude-code"] = str(out / "claude-code.md")

    (out / "codex.md").write_text(f"Run Codex with the folder as its working root: codex -C {shlex.quote(str(folder))}\nCodex reads AGENTS.md itself.\n",
                                  encoding="utf-8")
    targets["codex"] = str(out / "codex.md")

    foundry = {"agents": [
        {"name": f"{person}-maker", "instructions": agents_md + ("\n\n" + style.read_text(encoding="utf-8") if style.exists() else ""),
         "knowledge_files": knowledge, "tools": ["code_interpreter", "file_search"]},
        {"name": f"{person}-checker", "instructions": (duties.read_text(encoding="utf-8") if duties.exists() else "") +
         "\n\nCheck the maker's draft against these duties and the folder's rules, fix it, and write the final answer.",
         "knowledge_files": knowledge, "tools": ["code_interpreter", "file_search"]}]}
    team_file = folder / "team" / "team.json"
    if team_file.exists():  # an organized folder: the whole team, with the manager calling the others
        from team import read_back
        made = read_back(folder)
        foundry = {"agents": [{"name": f"{person}-{n}", "description": a["description"], "instructions": a["instructions"],
                               "knowledge_files": knowledge, "tools": ["code_interpreter", "file_search"]} for n, a in made["agents"].items()]
                   + [{"name": f"{person}-manager", "instructions": made["manager"], "connected_agents": [f"{person}-{n}" for n in made["agents"]]}]}
    (out / "foundry-agents.json").write_text(json.dumps(foundry, indent=2, ensure_ascii=False), encoding="utf-8")
    targets["foundry"] = str(out / "foundry-agents.json")

    buzz = {"bridge": "any ACP bridge that runs Codex in the folder", "folder": str(folder),
            "agents": [{"name": "Maker", "role": "maker"}, {"name": "Checker", "role": "checker"}]}
    (out / "buzz-agents.json").write_text(json.dumps(buzz, indent=2), encoding="utf-8")
    targets["buzz"] = str(out / "buzz-agents.json")
    return targets


def leaks(card_text: str, events_path: Path, span=6) -> list:
    """Any run of `span` consecutive words from the person's messages that appears in the card."""
    card = " ".join(re.findall(r"[a-z0-9']+", card_text.lower()))
    found = []
    for e in read_jsonl(events_path):
        words = re.findall(r"[a-z0-9']+", e["text"].lower())
        for i in range(0, max(0, len(words) - span + 1)):
            piece = " ".join(words[i:i + span])
            if piece in card:
                found.append(piece)
                break
    return found


def share_card(summary: dict, routing: dict, out: Path, events_path: Path) -> dict:
    card = {"what": "Which setup won for which kind of work, for one person, from blind tests on their own later work. "
                    "Counts only: no rules, no messages, no names.",
            "shapes": {k: v["shape"] for k, v in routing.get("kinds", {}).items()},
            "tests": {pair: {k: v[k] for k in ("win", "loss", "split", "runs", "runs_won")} for pair, v in summary.get("pairs", {}).items()},
            "cost": summary.get("cost", {})}
    text = json.dumps(card, indent=2)
    bad = leaks(text, events_path)
    if bad:
        raise ValueError(f"the setup card would contain the person's words ({len(bad)} matches); not written")
    out.write_text(text, encoding="utf-8")
    return card
