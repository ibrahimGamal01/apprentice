"""Phase 1, review: the person decides. Only rules they approve ever reach their live folder.

Each decision is kept with its date in awareness/decisions.jsonl, so the record shows who decided what and when.
A rejected rule stays rejected when Distil runs again.
"""
import json
import time
from pathlib import Path

from build import conflicts, rung
from common import read_jsonl, write_jsonl

LADDER = {"check": "a script check that blocks the answer", "checker": "a duty the Checker enforces",
          "guide": "a line in the guide for its kind of work"}


def rules_path(profile: Path) -> Path:
    return profile / "awareness" / "rules.jsonl"


def pending(profile: Path) -> list:
    path = rules_path(profile)
    return [r for r in read_jsonl(path) if r["status"] == "proposed"] if path.exists() else []


def show(profile: Path, limit=None) -> str:
    rules = list(read_jsonl(rules_path(profile)))
    todo = [r for r in rules if r["status"] == "proposed"]
    todo.sort(key=lambda r: (-len(r["evidence"]), r["kind_of_work"]))
    clash = conflicts([r for r in rules if r["status"] != "rejected"])
    lines = [f"{len(todo)} rules wait for your decision ({sum(r['status'] == 'approved' for r in rules)} approved, "
             f"{sum(r['status'] == 'rejected' for r in rules)} rejected so far).", ""]
    for r in todo[:limit]:
        seen = r["first_seen"] if r["first_seen"] == r["last_seen"] else f"{r['first_seen']} to {r['last_seen']}"
        lines.append(f"{r['id']}  [{r['kind_of_work']}; {r['scope']}]  {r['text']}")
        lines.append(f"      why: {r['why']}  |  seen {len(r['evidence'])} times, {seen}  |  "
                     f"would become {LADDER[rung(r)]}  |  {r['in_folder']}")
    if clash:
        lines += ["", "These pairs may pull against each other; approve at most one of each, or edit one:"]
        lines += [f"  {a} and {b}" for a, b in clash]
    return "\n".join(lines)


def decide(profile: Path, approve=(), reject=(), edits=None, who="the person", rescope=None, reasons=None) -> dict:
    """Record decisions. edits maps a rule id to new text; an edited rule counts as approved in its new words.
    rescope maps a rule id to the project or client it belongs to ("everywhere" for all work). reasons maps a
    rule id to one line saying why, kept in the decision log so the person can check any choice later."""
    path = rules_path(profile)
    rules = list(read_jsonl(path))
    by_id = {r["id"]: r for r in rules}
    edits, rescope, reasons = edits or {}, rescope or {}, reasons or {}
    unknown = [i for i in list(approve) + list(reject) + list(edits) + list(rescope) if i not in by_id]
    if unknown:
        raise KeyError(f"no such rule: {', '.join(unknown)}")
    both = set(approve) & set(reject)
    if both:
        raise ValueError(f"approved and rejected at once: {', '.join(sorted(both))}")
    today, log = time.strftime("%Y-%m-%d"), []
    for i, scope in rescope.items():
        log.append({"rule": i, "decision": "moved", "before": by_id[i]["scope"], "after": scope})
        by_id[i]["scope"] = scope
    for i in approve:
        by_id[i].update(status="approved", decided=today)
        log.append({"rule": i, "decision": "approved"})
    for i in reject:
        by_id[i].update(status="rejected", decided=today)
        log.append({"rule": i, "decision": "rejected"})
    for i, text in edits.items():
        log.append({"rule": i, "decision": "edited and approved", "before": by_id[i]["text"], "after": text})
        if text != by_id[i]["text"]:
            # The matcher describes the previous wording, not the person's replacement.
            by_id[i]["violation_regex"] = None
        by_id[i].update(text=text, status="approved", decided=today, edited=True)
    write_jsonl(path, rules)
    with open(profile / "awareness" / "decisions.jsonl", "a", encoding="utf-8") as fh:
        for row in log:
            if row["rule"] in reasons:
                row["reason"] = reasons[row["rule"]]
            fh.write(json.dumps(dict(row, date=today, by=who), ensure_ascii=False) + "\n")
    return {"approved": len(set(approve) | set(edits)), "rejected": len(reject),
            "still_waiting": sum(r["status"] == "proposed" for r in rules)}


def weekly(profile: Path) -> dict:
    """The number the person watches: corrections per 100 messages, week by week."""
    when = {e["id"]: e["time"][:10] for e in read_jsonl(profile / "events.jsonl")}
    by_week = {}
    for n in read_jsonl(profile / "notices.jsonl"):
        week = time.strftime("%G-W%V", time.strptime(when[n["id"]], "%Y-%m-%d"))
        w = by_week.setdefault(week, {"messages": 0, "corrections": 0})
        w["messages"] += 1
        w["corrections"] += n["kind"] in ("correction", "standing rule")
    for w in by_week.values():
        w["per_100"] = round(100 * w["corrections"] / w["messages"], 1)
    return dict(sorted(by_week.items()))


def accept_routing(profile: Path, who="the person") -> dict:
    """The person's yes to the routing proposal from prove. Only then does build route work to the team."""
    proposed = profile / "awareness" / "routing-proposed.json"
    if not proposed.exists():
        raise FileNotFoundError("no routing proposal yet; run prove first")
    routing = json.loads(proposed.read_text(encoding="utf-8"))
    routing.update(status="approved", decided=time.strftime("%Y-%m-%d"), by=who)
    (profile / "awareness" / "routing.json").write_text(json.dumps(routing, indent=2), encoding="utf-8")
    with open(profile / "awareness" / "decisions.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"routing": {k: v["shape"] for k, v in routing["kinds"].items()}, "decision": "approved",
                             "date": routing["decided"], "by": who}) + "\n")
    return routing
