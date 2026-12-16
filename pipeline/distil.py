"""Phase 1, distil: turn the person's corrections and standing rules into proposed working rules.

A model reads each moment (what they asked, the end of the agent's reply, what they said next) and
proposes general rules with the evidence that supports them. A second pass merges duplicates and marks
what the person's current folder already covers. Every rule starts as "proposed": nothing counts until
the person approves it in review.
"""
import json
import re
from collections import defaultdict
from pathlib import Path

import llm
from common import read_jsonl, write_jsonl
from notice import AREAS

KINDS = sorted(AREAS) + ["other"]
RULE = {
    "type": "object", "additionalProperties": False,
    "required": ["text", "why", "kind_of_work", "scope", "evidence", "violation_regex", "confidence"],
    "properties": {
        "text": {"type": "string"}, "why": {"type": "string"},
        "kind_of_work": {"type": "string", "enum": KINDS},
        "scope": {"type": "string"},
        "evidence": {"type": "array", "items": {"type": "string"}},
        "violation_regex": {"type": ["string", "null"]},
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
    },
}
MERGED = dict(RULE, required=RULE["required"] + ["in_folder", "same_as"],
              properties=dict(RULE["properties"], same_as={"type": ["string", "null"]}, in_folder={"type": "string", "enum": ["new", "already covered", "sharpens an existing rule"]}))

BRIEF = """You are helping a person turn their own corrections of AI agents into working rules for future agents.

Below are moments from their history. Each shows what they asked (REQUEST), the end of the agent's reply (AGENT),
and what they said next (SAID), which was a correction or a standing rule. Only SAID and REQUEST are the person's
words. The agent's words are context, never the person's taste. Values like [masked] or [email] were removed on purpose.

Write rules a future agent could follow:
- In plain words, as an instruction, at most 30 words, general enough to apply again. Not one-off fixes about a
  specific file, server, typo or outage.
- "why": at most 20 words, grounded in what the person said.
- "evidence": the ids of every moment that supports the rule. Never an id you were not given.
- "scope": "everywhere", or the single project or client it belongs to when it only makes sense there.
- "violation_regex": a Python regular expression that matches a VIOLATION in a written answer, only when a plain
  script could check the rule reliably (a banned character or phrase). Otherwise null.
- "confidence": how sure you are that this is a lasting preference rather than a passing reaction.
Skip moments you cannot turn into a lasting rule. Never invent a preference the moments do not show.
"""


def moments(events, notes):
    """Each correction or standing rule with the request before it in the same session."""
    by_session, kinds = defaultdict(list), {n["id"]: n for n in notes}
    for e in sorted(events, key=lambda e: e["time"]):
        by_session[(e["source"], e["session"])].append(e)
    out = []
    for rows in by_session.values():
        for i, e in enumerate(rows):
            n = kinds[e["id"]]
            if n["kind"] not in ("correction", "standing rule"):
                continue
            req = next((r for r in reversed(rows[:i]) if kinds[r["id"]]["kind"] == "request"), None)
            out.append({"id": e["id"], "date": e["time"][:10], "project": e["project"], "kind": n["kind"],
                        "areas": n["areas"], "request": (req or {}).get("text", "")[:500],
                        "agent": e["prev_agent"][-400:], "said": e["text"][:1200]})
    return out


def render(ms):
    return "\n\n".join(f"[{m['id']}] {m['date']} project={m['project']} ({m['kind']})\nREQUEST: {m['request'] or '(none)'}\n"
                       f"AGENT: ...{m['agent']}\nSAID: {m['said']}" for m in ms)


def folder_summary(folder: Path, limit=9000) -> str:
    """What the person's current folder already says, so the merge can mark duplicates."""
    parts = []
    agents = folder / "AGENTS.md"
    if agents.exists():
        parts.append(agents.read_text(encoding="utf-8"))
    for f in sorted(folder.glob("skills/*/*.md")):
        text = f.read_text(encoding="utf-8")
        names = re.findall(r"^- \*\*([^*]+)\*\*", text, re.M)
        parts.append(f"{f.relative_to(folder)}: " + "; ".join(names))
    return "\n\n".join(parts)[:limit]


def distil(profile: Path, folder: Path, batch=35, before=None) -> dict:
    """Learn rules from corrections. A re-run learns only from new ones: rules that exist keep their id, words and the person's
    decision, and a new correction that repeats one is added to it as evidence.
    before: start from nothing and only use moments dated before this day (YYYY-MM-DD), for honest tests on later work."""
    events = list(read_jsonl(profile / "events.jsonl"))
    notes = list(read_jsonl(profile / "notices.jsonl"))
    path = profile / "awareness" / (f"rules-before-{before}.jsonl" if before else "rules.jsonl")
    seen_file = profile / "awareness" / "moments-read.json"
    rules = list(read_jsonl(path)) if path.exists() and not before else []
    when = {e["id"]: e["time"][:10] for e in events}
    ms = [m for m in moments(events, notes) if not before or m["date"] < before]
    if not before:
        if seen_file.exists():
            read = set(json.loads(seen_file.read_text(encoding="utf-8")))
        else:  # a profile from before this record existed: everything up to its newest rule has been read
            newest = max((r["last_seen"] for r in rules), default="")
            read = {m["id"] for m in ms if m["date"] <= newest}
        everything = read | {m["id"] for m in ms}
        ms = [m for m in ms if m["id"] not in read]
    ids, drafts, added, strengthened = {m["id"] for m in ms}, [], 0, 0
    for i in range(0, len(ms), batch):
        r = llm.ask_json(BRIEF + "\nKinds of work: " + ", ".join(KINDS) + "\n\nMOMENTS\n\n" + render(ms[i:i + batch]),
                         {"type": "object", "additionalProperties": False, "required": ["rules"],
                          "properties": {"rules": {"type": "array", "items": RULE}}},
                         f"distil batch {i // batch + 1}")
        drafts += r["rules"]
    merged = llm.ask_json(
        "Merge these proposed working rules for one person. Combine duplicates into one rule and keep the union of "
        "their evidence ids. Keep every field. Then compare each rule with the person's current folder below and set "
        "in_folder to 'already covered', 'sharpens an existing rule' or 'new'. Set same_as to the id of the existing rule that "
        "already says the same thing, or null when none does. Do not add rules.\n\nPROPOSED\n\n"
        + "\n".join(f"- {d}" for d in drafts) + "\n\nEXISTING RULES\n\n"
        + ("\n".join(f"{r['id']}: {r['text']}" for r in rules) or "(none)") + "\n\nCURRENT FOLDER\n\n" + folder_summary(folder),
        {"type": "object", "additionalProperties": False, "required": ["rules"],
         "properties": {"rules": {"type": "array", "items": MERGED}}}, "distil merge")["rules"] if drafts else []
    by_id = {r["id"]: r for r in rules}
    number = max((int(r["id"][1:]) for r in rules), default=0)
    for r in merged:
        ev = [x for x in dict.fromkeys(r["evidence"]) if x in ids]  # never keep an id the model made up
        if not ev:
            continue
        old = by_id.get(r.pop("same_as", None))
        if old:
            old["evidence"] = list(dict.fromkeys(old["evidence"] + ev))
            old["last_seen"] = max([old["last_seen"]] + [when[x] for x in ev])
            strengthened += 1
            continue
        if r["violation_regex"]:
            try:
                re.compile(r["violation_regex"])
            except re.error:
                r["violation_regex"] = None
        dates, number = sorted(when[x] for x in ev), number + 1
        rules.append(dict(r, id=f"r{number:03d}", evidence=ev, first_seen=dates[0], last_seen=dates[-1], status="proposed"))
        added += 1
    write_jsonl(path, rules)
    if not before:
        seen_file.write_text(json.dumps(sorted(everything)), encoding="utf-8")
    return {"moments": len(ms), "drafts": len(drafts), "rules": len(rules), "added": added, "strengthened": strengthened}
