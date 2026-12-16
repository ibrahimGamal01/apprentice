"""Phase 2 trust and phase 3 knowing me.

Trust: per kind of work, how often the person corrects or pushes against how often they hand over a decision.
Knowing me: before looking at the person's real reaction to an agent's reply, a model predicts it (corrected,
pushed, accepted, moved on), once with the person's earlier rules and once without. Predictions are sealed with a
SHA-256 fingerprint before they are scored. The same predictions measure how far a judge modelled on the person
can be trusted: does it say "they'll correct this" exactly when they did?
"""
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import llm
from common import read_jsonl
from prove import sample

CLASS = {"correction": "corrected", "standing rule": "corrected", "nudge": "pushed",
         "go-ahead": "accepted", "approval": "accepted", "request": "moved on"}


def trust(profile: Path) -> dict:
    events = {e["id"]: e for e in read_jsonl(profile / "events.jsonl")}
    per = defaultdict(Counter)
    for n in read_jsonl(profile / "notices.jsonl"):
        for a in n["areas"]:
            per[a]["messages"] += 1
            per[a][CLASS[n["kind"]] if events[n["id"]]["prev_agent"] else "first message"] += 1
    out = {}
    for area, c in per.items():
        fixes = c["corrected"]
        fix_rate = round(100 * fixes / c["messages"], 1)
        handed = c["accepted"] / max(1, c["accepted"] + fixes + c["pushed"])
        if fix_rate >= 6.5:
            level = "ask more: check with the person before anything they cannot easily undo"
        elif fix_rate <= 4.5 and handed >= 0.6:
            level = "ask less: decide, act and report what you did"
        else:
            level = "normal: ask only when the request is genuinely ambiguous"
        out[area] = {"level": level, "fix_rate_per_100": fix_rate, "handed_over_share": round(handed, 2), "messages": c["messages"]}
    return out


PRED = {"type": "object", "additionalProperties": False, "required": ["predictions"], "properties": {"predictions": {
    "type": "array", "items": {"type": "object", "additionalProperties": False,
                               "required": ["id", "reaction", "confidence", "likely_words"],
                               "properties": {"id": {"type": "string"},
                                              "reaction": {"type": "string", "enum": ["corrected", "pushed", "accepted", "moved on"]},
                                              "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                                              "likely_words": {"type": "string"}}}}}}


def items(profile: Path, cutoff: str, per_class=12) -> list:
    events = sorted(read_jsonl(profile / "events.jsonl"), key=lambda e: e["time"])
    notes = {n["id"]: n for n in read_jsonl(profile / "notices.jsonl")}
    last_request, pool = {}, defaultdict(list)
    for e in events:
        key, kind = (e["source"], e["session"]), notes[e["id"]]["kind"]
        if e["time"][:10] >= cutoff and e["prev_agent"]:
            pool[CLASS[kind]].append({"id": e["id"], "request": last_request.get(key, "")[:400], "agent": e["prev_agent"][-500:]})
        if kind == "request":
            last_request[key] = e["text"]
    return [dict(x, actual=c) for c, rows in pool.items() for x in sample(rows, per_class)]


def predict(xs: list, rules: list, label: str) -> list:
    known = ("THE PERSON'S RULES, learned from their earlier corrections:\n" + "\n".join(f"- {r['text']}" for r in rules)
             if rules else "You know nothing about this person beyond what the moments show.")
    out = []
    for i in range(0, len(xs), 24):
        part = xs[i:i + 24]
        text = "\n\n".join(f"[{x['id']}]\nTHEIR REQUEST: {x['request'] or '(earlier in the chat)'}\nAGENT'S REPLY (end): ...{x['agent']}" for x in part)
        r = llm.ask_json(
            "Predict how one person reacted to each AI agent reply below. Choose: corrected (they said it was wrong or set a "
            "rule), pushed (they nudged a stalled or slow agent), accepted (they approved or handed over a go-ahead), or moved "
            "on (they simply asked for the next thing). Give your confidence from 0 to 1 and the words they most likely used.\n\n"
            + known + "\n\nMOMENTS\n\n" + text, PRED, f"knowme {label} {i // 24 + 1}", effort="medium")
        out += [p for p in r["predictions"] if p["id"] in {x["id"] for x in part}]
    return out


def seal(path: Path, predictions: list) -> str:
    blob = json.dumps(predictions, sort_keys=True).encode()
    path.write_bytes(blob)
    return hashlib.sha256(blob).hexdigest()


def score(xs: list, preds: list) -> dict:
    actual = {x["id"]: x["actual"] for x in xs}
    ps = [p for p in preds if p["id"] in actual]
    hits = [p["reaction"] == actual[p["id"]] for p in ps]
    recall = {}
    for c in sorted(set(actual.values())):
        rows = [p for p in ps if actual[p["id"]] == c]
        recall[c] = round(sum(p["reaction"] == c for p in rows) / len(rows), 2) if rows else None
    binary = [p for p in ps if actual[p["id"]] in ("accepted", "corrected")]
    agree = sum((p["reaction"] == "corrected") == (actual[p["id"]] == "corrected") for p in binary)
    buckets = {}
    for lo, hi, name in ((0, 0.5, "under 0.5"), (0.5, 0.7, "0.5 to 0.7"), (0.7, 1.01, "0.7 and up")):
        rows = [p for p in ps if lo <= p["confidence"] < hi]
        if rows:
            buckets[name] = {"n": len(rows), "accuracy": round(sum(p["reaction"] == actual[p["id"]] for p in rows) / len(rows), 2)}
    vals = [v for v in recall.values() if v is not None]
    return {"n": len(ps), "accuracy": round(sum(hits) / len(hits), 2) if hits else None,
            "balanced_accuracy": round(sum(vals) / len(vals), 2) if vals else None, "recall_by_reaction": recall,
            "judge_agreement_accept_vs_correct": round(agree / len(binary), 2) if binary else None,
            "judge_pairs": len(binary), "by_confidence": buckets}


def knowme(profile: Path, rules: list, cutoff: str) -> dict:
    root = profile / "knowme"
    root.mkdir(exist_ok=True)
    xs = items(profile, cutoff)
    seals, results = {}, {}
    for label, rs in (("with your rules", rules), ("without your rules", [])):
        preds = predict(xs, rs, label)
        seals[label] = seal(root / f"sealed-{label.replace(' ', '-')}.json", preds)
    # Scoring happens only after both prediction sets are sealed on disk.
    for label in seals:
        preds = json.loads((root / f"sealed-{label.replace(' ', '-')}.json").read_text())
        results[label] = score(xs, preds)
    counts = Counter(x["actual"] for x in xs)
    # A confidence level earns the right to decide when to ask only if predictions at that level were right
    # at least 60 percent of the time. Until then there is no threshold and agents follow earned trust per kind of work.
    with_rules = results["with your rules"]["by_confidence"]
    calibrated = [float(k.split()[0]) for k, v in with_rules.items() if k != "under 0.5" and v["n"] >= 10 and v["accuracy"] >= 0.6]
    threshold = min(calibrated) if calibrated else None
    out = {"cutoff": cutoff, "items": dict(counts), "seals": seals, "results": results, "ask_threshold": threshold,
           "ask_rule": ("ask when below this confidence" if threshold is not None else
                        "not calibrated yet: follow the earned-trust level for the kind of work")}
    (root / "knowme.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out
