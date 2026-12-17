#!/usr/bin/env python3
"""Apprentice: the setup that grows from your work.

Every day:
  organize [--name NAME] [--exclude FOLDER ...] [--sources codex claude-code]
                  read your past sessions, map your projects and create your team. Shows what it reads and sends first
  review          see the rules found in your corrections
                  say yes or no: review --approve r001 r004 --reject r002. Reword one: review --edit r003 "new words"
  build           rebuild your folder and team after a review
  install         put the team into your Codex (or --runtime claude for Claude Code)
  evolve          once a week: learn from new sessions, see who joined or left the team
  uninstall       take it all out and give back what was there
  doctor          check that this computer is ready

For testing and for people who set this up for others:
  observe, notice, mirror, distil [--before DAY]        the steps inside organize, one at a time
  prove --base DIR --cutoff DAY [--tests N] [--runs N]  try setups on later real work, judged blind
  knowme --cutoff DAY, trust                            how well it predicts the person, and how much it should ask
  export --folder DIR --out DIR --person NAME           versions for Claude Code, Codex, Foundry and Buzz
  onboard --name NAME --about TEXT --out DIR            an empty first folder for someone with no history yet

Everything it learns stays in a private folder on this computer: --profile DIR, or Apprentice/me in your home folder.
It stops before weekly Codex use passes APPRENTICE_MAX_WEEKLY_PCT (80 unless you set it).
"""
import argparse
import contextlib
import io
import json
import os
import shlex
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PRODUCT, profile_dir, read_jsonl, write_jsonl  # noqa: E402
from doctor import agreed  # noqa: E402


def _setup(p: Path, **new) -> dict:
    """The profile's setup.json: the person's name, their folders, and what they chose to leave out."""
    f = p / "setup.json"
    known = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    if new:
        known.update(new)
        f.write_text(json.dumps(known, indent=2), encoding="utf-8")
    return known


def _by_source(p: Path) -> dict:
    f = p / "observe.json"
    return json.loads(f.read_text())["by_source"] if f.exists() else {}


def cmd_observe(p: Path) -> None:
    from observe import observe
    t, known = time.time(), _setup(p)
    stats = observe(p / "events.jsonl", sources=known.get("sources", ["codex", "claude-code"]), exclude=known.get("exclude", []))
    stats["seconds"] = round(time.time() - t)
    (p / "observe.json").write_text(json.dumps(stats, indent=2))
    print(json.dumps(stats))


def cmd_notice(p: Path) -> None:
    from notice import classify, mirror
    events = list(read_jsonl(p / "events.jsonl"))
    notes = [classify(e) for e in events]
    write_jsonl(p / "notices.jsonl", notes)
    m = mirror(events, notes)
    (p / "mirror.json").write_text(json.dumps(m, indent=2, ensure_ascii=False))
    print(json.dumps({"messages": m["messages"], "kinds": m["kinds"]}))


def cmd_mirror(p: Path) -> None:
    m = json.loads((p / "mirror.json").read_text())
    k = m["kinds"]
    print(f"{m['messages']} messages you typed across {m['sessions']} sessions ({m['by_tool']}).")
    print(f"Corrections {k.get('correction', 0)}, standing rules {k.get('standing rule', 0)}, nudges {k.get('nudge', 0)}, "
          f"go-aheads {k.get('go-ahead', 0)}, approvals {k.get('approval', 0)}.")
    print("\nBy month (fix rate = corrections and standing rules per 100 messages):")
    for r in m["months"]:
        print(f"  {r['month']}: {r['messages']:5d} messages, {r['corrections']:4d} corrections, {r['standing_rules']:3d} rules, "
              f"{r['nudges']:3d} nudges, {r['go_aheads']:3d} go-aheads, {r['approvals']:3d} approvals, fix rate {r['fix_rate_pct']}")
    print("\nWhat you correct most:")
    for t, n in m["themes"][:12]:
        print(f"  {n:5d}  {t}")
    print("\nKinds of work:")
    for a in m["areas"]:
        print(f"  {a['messages']:5d} messages, {a['fixes']:4d} fixes ({a['fix_rate_pct']}%)  {a['area']}")


def cmd_distil(p: Path, a) -> None:
    from distil import distil
    base = Path(a.base) if a.base else PRODUCT / "starter"
    print(json.dumps(distil(p, base, before=a.before)))


def cmd_review(p: Path, a) -> None:
    from review import accept_routing, decide, show
    edits = dict(a.edit or [])
    if a.accept_routing:
        r = accept_routing(p)
        print("Routing approved: " + "; ".join(f"{k}: {v['shape']}" for k, v in r["kinds"].items()))
    elif a.approve or a.reject or edits:
        try:
            r = decide(p, a.approve or [], a.reject or [], edits)
        except (KeyError, ValueError) as e:
            sys.exit(f"Nothing was saved: {e.args[0]}")
        print(f"Approved {r['approved']}, dropped {r['rejected']}, {r['still_waiting']} still waiting. "
              "To put approved rules to work: ./apprentice build, then ./apprentice install")
    else:
        print(show(p))


def cmd_build(p: Path, a) -> None:
    from build import build, select
    from knowme import trust
    routing_file = p / "awareness" / "routing.json"
    routing = json.loads(routing_file.read_text()) if routing_file.exists() else None
    # A preview shows what the folder would become if every waiting rule were approved. It is for the person to
    # look at during review, never for live work.
    if a.preview and _setup(p).get("folder"):
        live, out = Path(_setup(p)["folder"]).expanduser().resolve(), Path(a.out).expanduser().resolve()
        if out == live or out in live.parents or live in out.parents:
            raise ValueError("A preview must use a separate folder, outside your live folder")
    rules = select(p, "preview" if a.preview else "approved")
    m = build(p, Path(a.base), Path(a.out), rules, routing=routing, trust=trust(p), label="preview, not approved" if a.preview else "live")
    team_file = p / "awareness" / "team.json"
    if team_file.exists():  # the build replaced the folder, so the team goes back in every time
        from team import write_team
        write_team(json.loads(team_file.read_text()), Path(a.out), _person(p, a), rules, trust(p))
    print(f"Built {a.out} from {len(rules)} approved rules." if not a.preview else f"Built a preview in {a.out} from {len(rules)} rules, not all approved.")
    for x, y in m["conflicts"]:
        print(f"  {x} and {y} seem to disagree; reword or drop one in review.")


def _person(p: Path, a) -> str:
    return a.person or a.name or _setup(p).get("person") or "the person"


def cmd_doctor(p: Path, a=None) -> bool:
    from doctor import doctor
    rows = doctor(p)
    for ok, what, fix in rows:
        print({True: "  ok    ", False: "  FIX   ", None: "  note  "}[ok] + what + (f": {fix}" if ok is False else ""))
    return all(ok is not False for ok, _, _ in rows)


def cmd_organize(p: Path, a) -> None:
    """Everything up to, but not including, touching the person's Codex: install is a separate yes."""
    from build import onboard
    from doctor import consent
    from team import design
    if not cmd_doctor(p):
        sys.exit("\nFix the lines marked FIX, then run this again.")
    if a.sources is not None or a.exclude is not None:
        _setup(p, **{k: v for k, v in (("sources", a.sources), ("exclude", a.exclude)) if v is not None})
    known = _setup(p)
    name = a.name or known.get("person") or (input("\nYour first name: ").strip() if sys.stdin.isatty() else "")
    if not name:
        sys.exit("organize needs a name: add --name")
    _setup(p, person=name)
    t, quiet = time.time(), contextlib.redirect_stdout(io.StringIO())
    print("\nReading your past sessions on this computer...")
    with quiet:
        cmd_observe(p)
    counts = _by_source(p)
    if not counts:
        sys.exit("No past sessions found, so there is nothing to build a team from yet. Use Codex for a week or two and run this again.")
    print()
    if not consent(p, counts, list(counts), known.get("exclude", []), a.yes):
        sys.exit(1)
    print("\nWorking out your projects and your team. This takes a few minutes...")
    with quiet:
        cmd_notice(p)
    team = design(p)
    if not a.base or not a.out:  # first time: their folder starts from the person-free starter, inside their private profile
        base, a.out = p / "folder-start", str(p / "folder")
        a.base = str(base)
        if not base.exists():
            onboard(PRODUCT / "starter", base, name, team["about"].replace("They ", f"{name}: they ", 1))
        _setup(p, base=a.base, folder=a.out)
    if not (p / "awareness" / "rules.jsonl").exists():
        with quiet:
            cmd_distil(p, a)
    with quiet:
        cmd_build(p, a)
    print(f"\nYour team, from {team['sessions_read']} past sessions ({round((time.time() - t) / 60, 1)} minutes):")
    print("  manager: the one you talk to")
    for x in team["agents"]:
        print(f"  {x['name']}: {x['title']} ({x['sessions']} sessions, {x['messages']} messages)")
    print("  checker: holds their drafts to your own corrections")
    for word in ("joined", "left"):
        if team.get(word):
            print(f"Since last time, {word}: {', '.join(team[word])}")
    from review import pending
    print(f"{len(team['projects'])} projects mapped in {a.out}/WORK-MAP.md")
    waiting = len(pending(p))
    if waiting:
        print(f"{waiting} rules from your own corrections wait for your yes or no: ./apprentice review. They count only once you approve them.")
    print("To put the team into your Codex: ./apprentice install")


def cmd_install(p: Path, a) -> None:
    from install import install
    if not (a.folder or a.out):
        sys.exit("There is no team yet. Run ./apprentice organize first.")
    try:
        r = install(Path(a.folder or a.out), a.runtime, a.home, profile=p)
    except (FileExistsError, FileNotFoundError) as e:
        sys.exit(f"Not installed: {e}")
    app = {"codex": "Codex", "claude": "Claude Code"}[a.runtime]
    print(f"Your team is in {app}: {', '.join(r['agents'])}, and the manager you talk to.")
    if r["kept_their_instructions"]:
        print(f"Your own instructions in {r['manager']} are still there, unchanged, above the team's part.")
    undo = ["./apprentice", "uninstall", "--profile", str(p), "--runtime", a.runtime]
    if a.home:
        undo.extend(["--home", str(Path(a.home).expanduser().resolve())])
    print(f"Open a new {app} session and ask for something the way you always do. To take it all out: " + shlex.join(undo))


def cmd_uninstall(p: Path, a) -> None:
    from install import uninstall
    try:
        r = uninstall(a.runtime, a.home)
    except FileNotFoundError as e:
        sys.exit(str(e))
    print(f"Taken out of {r['home']}. Your own instructions and agents are as they were. What Apprentice learned is still in {p}; delete that folder to remove it too.")


def cmd_prove(p: Path, a) -> None:
    from build import build, select
    from prove import make_tests, prove
    from common import read_jsonl as rj
    tests_file = p / "awareness" / "tests.jsonl"
    tests = list(rj(tests_file)) if tests_file.exists() and not a.new_tests else make_tests(p, a.cutoff, a.tests)
    rules_file = p / "awareness" / f"rules-before-{a.cutoff}.jsonl"
    rules = [r for r in rj(rules_file) if r["in_folder"] != "already covered"] if rules_file.exists() else select(p, "test-safe", a.cutoff)
    shadow = p / "proofs" / "shadow"
    build(p, Path(a.base), shadow / "learned", rules, label=f"shadow, rules before {a.cutoff}")
    arms = [{"name": "folder", "folder": Path(a.base)},
            {"name": "folder+rules", "folder": shadow / "learned"},
            {"name": "team+rules", "folder": shadow / "learned", "team": True}]
    summary = prove(p, arms, tests, runs=a.runs, workers=a.workers)
    print(json.dumps(summary, indent=2))
    write_routing_proposal(p, summary["folder"])


def write_routing_proposal(p: Path, proof_dir) -> None:
    from prove import propose_routing
    from common import read_jsonl as rj
    proposal = propose_routing(p, list(rj(Path(proof_dir) / "verdicts.jsonl")))
    (p / "awareness" / "routing-proposed.json").write_text(json.dumps(proposal, indent=2))
    print("Routing proposal (needs your yes): " + "; ".join(f"{k}: {v['shape']}" for k, v in proposal["kinds"].items()))


def cmd_knowme(p: Path, a) -> None:
    from knowme import knowme
    from common import read_jsonl as rj
    rules = list(rj(p / "awareness" / f"rules-before-{a.cutoff}.jsonl"))
    print(json.dumps(knowme(p, rules, a.cutoff), indent=2))


def cmd_trust(p: Path, a) -> None:
    from knowme import trust
    print(json.dumps(trust(p), indent=2))


def cmd_evolve(p: Path, a) -> None:
    """One turn of the weekly loop. It never approves anything: it only proposes and rebuilds from what was approved."""
    from doctor import consent
    from review import pending, weekly
    quiet, team = contextlib.redirect_stdout(io.StringIO()), {}
    with quiet:
        cmd_observe(p)
    counts = _by_source(p)
    if not consent(p, counts, list(counts), _setup(p).get("exclude", []), a.yes):  # asks only when it would read more than they agreed to
        sys.exit(1)
    print("Reading your new sessions and checking the team still fits. This takes a few minutes...")
    with quiet:
        cmd_notice(p)
        cmd_distil(p, a)
        if (p / "awareness" / "team.json").exists():
            from team import design
            team = design(p)
        cmd_build(p, a)
    for word in ("joined", "left"):
        if team.get(word):
            print(f"Since last time, {word}: {', '.join(team[word])}")
    if team and not (team.get("joined") or team.get("left")):
        print("Same team as before: " + ", ".join(x["name"] for x in team["agents"]))
    w = weekly(p)
    last = list(w.items())[-4:]
    print("Corrections per 100 messages, last four weeks: " + ", ".join(f"{k} {v['per_100']}" for k, v in last))
    print(f"{len(pending(p))} rules wait for your yes or no: ./apprentice review")
    print("To put this week's version into your Codex: ./apprentice install")


def cmd_export(p: Path, a) -> None:
    from export import export, share_card
    print(json.dumps(export(Path(a.folder), Path(a.out), a.person), indent=2))
    proofs = sorted((p / "proofs").glob("2*/summary.json"))
    routing = p / "awareness" / "routing-proposed.json"
    if proofs and routing.exists():
        card = share_card(json.loads(proofs[-1].read_text()), json.loads(routing.read_text()), Path(a.out) / "setup-card.json",
                          p / "events.jsonl")
        print("Setup card written (counts only, checked against your messages): " + json.dumps(card["shapes"]))


def cmd_onboard(p: Path, a) -> None:
    from build import onboard
    folder = Path(a.out).expanduser().resolve()
    onboard(PRODUCT / "starter", folder, a.name, a.about)
    setup = _setup(p, base=str(folder), folder=str(folder) + "-live", person=a.name)
    print(f"Folder ready at {folder}; builds go to {setup['folder']}. Profile: {p}")


def main() -> None:
    ap = argparse.ArgumentParser(prog="apprentice", usage="./apprentice COMMAND [options]", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=["observe", "notice", "mirror", "distil", "review", "build", "prove", "knowme",
                                      "trust", "evolve", "export", "onboard", "doctor", "organize", "install", "uninstall"])
    ap.add_argument("--profile")
    ap.add_argument("--base", help="the folder to build on")
    ap.add_argument("--out")
    ap.add_argument("--before")
    ap.add_argument("--cutoff")
    ap.add_argument("--tests", type=int, default=6)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--new-tests", action="store_true")
    ap.add_argument("--preview", action="store_true", help="build: include rules still waiting for review")
    ap.add_argument("--approve", nargs="*")
    ap.add_argument("--reject", nargs="*")
    ap.add_argument("--edit", nargs=2, action="append", metavar=("ID", "TEXT"))
    ap.add_argument("--accept-routing", action="store_true", help="review: say yes to the routing proposal from prove")
    ap.add_argument("--folder")
    ap.add_argument("--person")
    ap.add_argument("--name")
    ap.add_argument("--about")
    ap.add_argument("--sources", nargs="+", choices=["codex", "claude-code"], help="organize: whose sessions to read")
    ap.add_argument("--exclude", nargs="*", metavar="FOLDER", help="organize: never read sessions from folders with these names")
    ap.add_argument("--yes", action="store_true", help="organize: you have read the notice and agree")
    ap.add_argument("--runtime", choices=["codex", "claude"], default="codex")
    ap.add_argument("--home", help="install: the Codex or Claude Code home to use instead of the usual one")
    a = ap.parse_args()
    if a.preview and a.stage != "build":
        ap.error("--preview is only available for build")
    p = profile_dir(a.profile)
    # setup.json in the profile names the folder to build on and the live folder, so commands need no paths.
    known = _setup(p)
    a.base = a.base or known.get("base")
    a.out = a.out or (str(p / "preview-folder") if a.preview else known.get("folder"))
    if a.stage in ("distil", "prove", "knowme") and not agreed(p, _by_source(p), known.get("exclude", [])):
        sys.exit("This sends parts of your sessions to a model, so it needs your yes first: run ./apprentice organize.")
    needs = {"review": "awareness/rules.jsonl", "mirror": "mirror.json", "notice": "events.jsonl", "trust": "notices.jsonl"}.get(a.stage)
    if (a.stage in ("build", "evolve") and not (a.base and a.out)) or (needs and not (p / needs).exists()):
        sys.exit("Nothing has been learned from your sessions yet. Run ./apprentice organize first.")
    simple = {"observe": cmd_observe, "notice": cmd_notice, "mirror": cmd_mirror}
    try:
        if a.stage in simple:
            simple[a.stage](p)
        else:
            globals()[f"cmd_{a.stage}"](p, a)
    except KeyboardInterrupt:
        sys.exit("\nStopped. Nothing in your Codex changed.")
    except (RuntimeError, ValueError, OSError) as e:  # budget reached, no connection, too few sessions: say it, don't dump code at them
        if os.environ.get("APPRENTICE_DEBUG"):
            raise
        sys.exit(f"Stopped: {e}\nIt's safe to run the same command again. For the technical details, put APPRENTICE_DEBUG=1 in front of it.")


if __name__ == "__main__":
    main()
