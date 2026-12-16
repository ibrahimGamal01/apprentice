"""Phase 2, prove: test challenger setups on the person's later real work, judged blind against what they kept.

Tests come from after a cutoff date: a real request, and as the answer key what the person said next when the
agent got it wrong. Challengers only use rules learned before the cutoff, so no test grades its own homework.
Every setup runs each test several times (one run is partly luck), and the judge reads each pair in both orders;
a win counts only when both readings agree.
"""
import json
import os
import random
import shutil
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import llm
from common import read_jsonl, write_jsonl
from distil import KINDS, moments

LEAD = {
    "folder": "A person sent you the request below. Answer it.",
    "maker": ("You are the maker in a two-agent team that shares this folder. A person sent the request below. Write your "
              "best answer. A second agent, the checker, will review your draft against the folder's rules before the person sees it."),
    "checker": ("You are the checker in a two-agent team that shares this folder. Below are a person's request and the maker's "
                "draft. Read team/checker-duties.md, hold the draft to those duties and the folder's rules, re-run any check you "
                "can, fix anything wrong or missing, and write the final answer for the person (the answer itself, not a review)."),
}
TAIL = "\n\nYou may create and change files inside this folder as the request asks. Your final message is the answer."

TESTS = {"type": "object", "additionalProperties": False, "required": ["tests"], "properties": {"tests": {"type": "array", "items": {
    "type": "object", "additionalProperties": False,
    "required": ["id", "context", "task", "answer_key", "kind_of_work", "why_self_contained"],
    "properties": {"id": {"type": "string"}, "context": {"type": "string"}, "task": {"type": "string"},
                   "answer_key": {"type": "string"}, "kind_of_work": {"type": "string"},
                   "why_self_contained": {"type": "string"}}}}}}
VERDICT = {"type": "object", "additionalProperties": False, "required": ["score_a", "score_b", "winner", "reason"],
           "properties": {"score_a": {"type": "integer", "minimum": 1, "maximum": 10},
                          "score_b": {"type": "integer", "minimum": 1, "maximum": 10},
                          "winner": {"type": "string", "enum": ["A", "B", "tie"]}, "reason": {"type": "string"}}}


def make_tests(profile: Path, cutoff: str, n=6) -> list:
    events = list(read_jsonl(profile / "events.jsonl"))
    notes = list(read_jsonl(profile / "notices.jsonl"))
    later = [m for m in moments(events, notes) if m["date"] >= cutoff and m["kind"] == "correction" and len(m["request"]) >= 40]
    text = "\n\n".join(f"[{m['id']}] {m['date']} project={m['project']}\nREQUEST: {m['request']}\nAGENT (end of reply): ...{m['agent']}\n"
                       f"THEN THE PERSON SAID: {m['said']}" for m in later)
    r = llm.ask_json(
        "Below are real moments where a person asked an AI agent for something and then corrected its reply. Turn up to "
        f"{n} of them into fair tests for a fresh agent that has no access to the person's files, servers, accounts or "
        "earlier chat. Prefer different kinds of work, and skip any moment a fresh agent could not answer well even with "
        "the context you are allowed to give. For each test:\n"
        "- context: at most 100 words that a fresh agent needs, taken only from the REQUEST and AGENT text of that moment "
        "(what is being discussed, the draft or numbers in question). Never from what the person said next, and never invented.\n"
        "- task: the person's request, in their own words.\n"
        "- answer_key: what the person wanted instead, in plain words, from what they said next. Only the judge sees it.\n"
        "- kind_of_work (one of: " + ", ".join(KINDS) + "), why it is self-contained, and the moment's id.\n\n" + text,
        TESTS, "make tests", effort="medium")
    ids = {m["id"]: m for m in later}
    tests = []
    for t in r["tests"]:
        if t["id"] in ids:
            task = (f"Context: {t['context'].strip()}\n\n" if t["context"].strip() else "") + t["task"].strip()
            tests.append(dict(t, task=task, date=ids[t["id"]]["date"]))
    tests = tests[:n]
    write_jsonl(profile / "awareness" / "tests.jsonl", tests)
    return tests


def make_requests(profile: Path, cutoff: str, n=12, pool=150, out_name="requests.jsonl", only=None, seed=7) -> list:
    """Tests from ordinary later requests, not only corrected ones, so a setup is also tried on work that went well before.
    only: keep to requests that touch these kinds of work."""
    events = sorted(read_jsonl(profile / "events.jsonl"), key=lambda e: e["time"])
    notes = {x["id"]: x for x in read_jsonl(profile / "notices.jsonl")}
    kinds = {i: x["kind"] for i, x in notes.items() if not only or set(only) & set(x["areas"])}
    by_session, later = defaultdict(list), {}
    for e in events:
        by_session[(e["source"], e["session"])].append(e)
    for es in by_session.values():
        for e, after in zip(es, es[1:] + [None]):
            if e["time"][:10] >= cutoff and kinds.get(e["id"]) == "request" and len(e["text"]) >= 60:
                later[e["id"]] = dict(e, next=(after or {}).get("text", "")[:300])
    text = "\n\n".join(f"[{e['id']}] {e['time'][:10]} project={e['project']}\nAGENT BEFORE: ...{e['prev_agent'][-300:]}\nREQUEST: {e['text'][:600]}\n"
                       f"THE PERSON'S NEXT MESSAGE: {e['next'] or '(none)'}" for e in sample(later.values(), pool, seed))
    r = llm.ask_json(
        f"Below are real requests one person typed to AI agents. Pick {n} that make fair tests for a fresh agent with web search "
        "and a shell, but no access to the person's files, servers, accounts or earlier chat. Skip anything it could not finish "
        "well, anything about the person's private life, health or money, and anything that only continues earlier work. Spread "
        "them over different kinds of work, and make at least a third of them requests that need more than one kind of work "
        "(for example: research, then a written pitch; code, then an explanation for a client).\n"
        "- context: at most 120 words a fresh agent needs, only from AGENT BEFORE and REQUEST. Never invented.\n"
        "- task: the request in the person's own words, with nothing added.\n"
        "- answer_key: what would make this person satisfied, only if their next message shows it; otherwise an empty string.\n"
        "- kind_of_work (one of: " + ", ".join(KINDS) + "): the main kind. why_self_contained: one line; start it with MIXED when "
        "it needs more than one kind.\n\n" + text, TESTS, "make requests", effort="medium")
    tests = []
    for t in r["tests"]:
        if t["id"] in later:
            task = (f"Context: {t['context'].strip()}\n\n" if t["context"].strip() else "") + t["task"].strip()
            tests.append(dict(t, task=task, date=later[t["id"]]["time"][:10], mixed=t["why_self_contained"].startswith("MIXED")))
    write_jsonl(profile / "awareness" / out_name, tests[:n])
    return tests[:n]


def _box(root: Path, folder: Path, name: str) -> Path:
    box = root / name
    if box.exists():
        shutil.rmtree(box)
    shutil.copytree(folder, box, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
    (box / "workspace").mkdir(exist_ok=True)
    return box


def _files(box: Path, folder=None, limit=6000) -> str:
    """Text files the setup made, so the judge sees the work and not just the message about it."""
    out = ""
    for p in sorted(box.rglob("*")):
        rel = p.relative_to(box)
        if not p.is_file() or p.suffix.lower() not in (".md", ".html", ".css", ".js", ".py", ".svg", ".csv", ".txt", ".json", ".sh", ".yml", ".yaml") \
                or rel.parts[0] in ("workspace", "memory", "checks", "skills", "tools") or any(x.startswith((".", "__")) for x in rel.parts) \
                or rel.name in ("answer.md", "codex.log") or (folder and (folder / rel).exists()):
            continue
        out += f"\n\n[FILE DELIVERED: {rel}]\n" + p.read_text(encoding="utf-8", errors="ignore")[:limit]
    return out[:3 * limit]


def private_folders(profile: Path, home=None) -> list:
    """What no test run may open: the profile (it holds the answer key), past sessions, and every top folder the person works in.
    A setup that knows where the projects live would otherwise read work finished after the request was typed."""
    home = Path(home or Path.home())
    found = {profile.resolve()} | {home / d for d in (".codex", ".claude", ".agents", "Downloads", "Documents", "Desktop") if (home / d).exists()}
    for e in read_jsonl(profile / "events.jsonl"):
        path = Path(e.get("path") or home)
        if home in path.parents:
            found.add(home / path.relative_to(home).parts[0])
    return sorted(found)


def run_arm(arm: dict, test: dict, k: int, root: Path, effort="medium", locked=()) -> dict:
    """One setup answering one test once. A team is a maker run, then a checker run on a copy of the maker's box."""
    tag = f"{arm['name']}/{test['id']}/run{k}"
    started = time.time()
    if not arm.get("team"):  # one Codex session; "home" makes it the person's installed team, no folder makes it plain Codex
        if arm.get("folder"):
            box = _box(root, arm["folder"], tag)
        else:
            box = root / tag
            shutil.rmtree(box, ignore_errors=True)
            box.mkdir(parents=True)
        text, _, code = llm.work(box, f"{LEAD['folder']}\n\n---\n\n{test['task']}\n\n---{TAIL}", f"prove {tag}", effort=effort, home=arm.get("home"), locked=locked)
    else:
        mbox = _box(root, arm["folder"], tag + "-maker")
        draft, _, code = llm.work(mbox, f"{LEAD['maker']}\n\n---\n\n{test['task']}\n\n---{TAIL}", f"prove {tag} maker", effort=effort, locked=locked)
        box = root / tag
        if box.exists():
            shutil.rmtree(box)
        shutil.copytree(mbox, box)
        (box / "answer.md").unlink(missing_ok=True)
        text, _, code = llm.work(box, f"{LEAD['checker']}\n\n---\n\nREQUEST\n\n{test['task']}\n\nMAKER'S DRAFT\n\n{draft}\n\n---{TAIL}",
                                 f"prove {tag} checker", effort=effort, locked=locked)
    text += _files(box, arm.get("folder"))
    return {"arm": arm["name"], "test": test["id"], "run": k, "answer": text, "words": len(text.split()),
            "minutes": round((time.time() - started) / 60, 2), "code": code}


def judge_pair(test: dict, a: str, b: str, tag: str) -> dict:
    prompt = ("Compare two answers to the same request, written by two setups you cannot see. Judge as the person who "
              "asked would. The answer key says what that person actually wanted when an agent got this wrong; weigh it "
              "heavily. Also weigh correctness, completeness, proof shown for claims, and size fitted to the question.\n\n"
              f"REQUEST\n\n{test['task']}\n\nANSWER KEY (what the person wanted)\n\n{test['answer_key'] or '(none recorded: judge on the request itself)'}\n\n"
              f"ANSWER A\n\n{a or '(empty)'}\n\nANSWER B\n\n{b or '(empty)'}")
    return llm.ask_json(prompt, VERDICT, f"judge {tag}", effort="medium", model=os.environ.get("APPRENTICE_JUDGE_MODEL"))


def prove(profile: Path, arms: list, tests: list, runs=3, workers=3, out_name=None, effort="medium", reserve=2.0) -> dict:
    """Round by round: every setup answers every test, then that round is judged, then the next round starts.
    A round starts only while weekly use is at least `reserve` points under the cap, so a budget stop leaves
    complete, judged rounds rather than answers nobody judged."""
    root = profile / "proofs" / (out_name or time.strftime("%Y%m%d-%H%M"))
    root.mkdir(parents=True, exist_ok=True)
    base = arms[0]["name"]
    answers, verdicts, stopped, used, locked = [], [], None, [], private_folders(profile)

    def one(challenger, t, k, got):
        ca, ba = got.get((challenger, t["id"], k)), got.get((base, t["id"], k))
        if not ca or not ba:
            return None
        first = judge_pair(t, ca, ba, f"{challenger}-vs-{base}/{t['id']}/run{k}/order1")
        second = judge_pair(t, ba, ca, f"{challenger}-vs-{base}/{t['id']}/run{k}/order2")
        w1 = {"A": challenger, "B": base}.get(first["winner"], "tie")
        w2 = {"A": base, "B": challenger}.get(second["winner"], "tie")
        return {"pair": f"{challenger} vs {base}", "test": t["id"], "kind": t["kind_of_work"], "run": k,
                "winner": w1 if w1 == w2 else "split", "orders": [w1, w2],
                "scores": {challenger: (first["score_a"] + second["score_b"]) / 2, base: (first["score_b"] + second["score_a"]) / 2},
                "reasons": [first["reason"], second["reason"]]}

    for k in range(1, runs + 1):
        pct = llm.weekly_used_pct(max_age=0)
        used.append(pct)
        if pct is not None and pct >= llm.CAP - reserve:
            stopped = f"round {k} not started: weekly use {pct}% is within {reserve} points of the {llm.CAP}% cap"
            break
        try:
            with ThreadPoolExecutor(workers) as pool:
                got_k = list(pool.map(lambda job: run_arm(job[0], job[1], k, root / "boxes", effort, locked),
                                      [(a, t) for t in tests for a in arms]))
            answers += got_k
            got = {(a["arm"], a["test"], a["run"]): a["answer"] for a in got_k}
            with ThreadPoolExecutor(workers) as pool:
                vs = list(pool.map(lambda job: one(job[0], job[1], k, got), [(c["name"], t) for c in arms[1:] for t in tests]))
            verdicts += [v for v in vs if v]
        except llm.BudgetStop as e:
            stopped = str(e)
            break
        finally:
            write_jsonl(root / "answers.jsonl", answers)
            write_jsonl(root / "verdicts.jsonl", verdicts)
    used.append(llm.weekly_used_pct(max_age=0))
    summary = summarise(verdicts, answers, arms, len({v["run"] for v in verdicts}) or runs)
    summary.update(stopped=stopped, weekly_use_by_round=used, tests=len(tests), effort=effort, folder=str(root))
    (root / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def summarise(verdicts, answers, arms, runs) -> dict:
    out = {"pairs": {}, "cost": {}}
    for a in arms:
        rows = [x for x in answers if x["arm"] == a["name"]]
        if rows:
            mins = sorted(x["minutes"] for x in rows)
            out["cost"][a["name"]] = {"answers": len(rows), "median_minutes": mins[len(mins) // 2],
                                      "words": sum(x["words"] for x in rows)}
    for pair in sorted({v["pair"] for v in verdicts}):
        vs = [v for v in verdicts if v["pair"] == pair]
        challenger = pair.split(" vs ")[0]
        c = Counter("win" if v["winner"] == challenger else "split" if v["winner"] == "split" else "loss" for v in vs)
        by_run = defaultdict(Counter)
        by_kind = defaultdict(Counter)
        for v in vs:
            res = "win" if v["winner"] == challenger else "split" if v["winner"] == "split" else "loss"
            by_run[v["run"]][res] += 1
            by_kind[v["kind"]][res] += 1
        runs_won = sum(1 for r in by_run.values() if r["win"] > r["loss"])
        out["pairs"][pair] = {"win": c["win"], "loss": c["loss"], "split": c["split"], "runs_won": runs_won, "runs": runs,
                              "by_kind": {k: dict(v) for k, v in by_kind.items()},
                              "earns_its_place": c["win"] > c["loss"] and runs_won * 2 > runs}
    return out


def sample(rows, n, seed=7):
    rows = list(rows)
    random.Random(seed).shuffle(rows)
    return rows[:n]


def propose_routing(profile: Path, verdicts: list, challenger="team+rules") -> dict:
    """A proposal only: which shape each kind of work should use, from the verdicts. The live routing changes
    only when the person says yes (review copies it to awareness/routing.json)."""
    areas = {n["id"]: n["areas"] for n in read_jsonl(profile / "notices.jsonl")}
    tally = defaultdict(Counter)
    for v in verdicts:
        if not v["pair"].startswith(challenger + " vs"):
            continue
        res = "win" if v["winner"] == challenger else "split" if v["winner"] == "split" else "loss"
        for a in areas.get(v["test"], ["other"]):
            tally[a][res] += 1
    kinds = {}
    for a, c in sorted(tally.items()):
        shape = "team" if c["win"] > c["loss"] else "folder" if c["loss"] > c["win"] else "undecided"
        kinds[a] = {"shape": shape, "evidence": dict(c)}
    total = Counter()
    for c in tally.values():
        total.update(c)
    return {"status": "proposed", "challenger": challenger, "kinds": kinds,
            "note": "Kinds with fewer than three tests are a direction, not a decision."}
