"""Stage 1, observe: read a person's past AI work sessions and keep only what they typed themselves.

Each kept message becomes an event with the agent's reply just before it, so the next stage can tell a
request from a reaction. Only the person's own words count as evidence about them: task notices, other
sessions, pasted documents, sub-agents, scripted runs and repeated automation prompts are dropped,
because an agent's words or a template are not the person's taste.

Sources: Claude Code transcripts (~/.claude/projects) and Codex sessions (~/.codex/sessions).
Everything is masked by scrub.mask() before it is written.
"""
import collections
import glob
import json
import os
import re
from pathlib import Path

from common import short_id
from scrub import mask

KEEP_CHARS, AGENT_CHARS = 2000, 500
WRAPPED = ("system-reminder", "pasted_content", "artifact-content-authored-by-others", "local-command-stdout",
           "local-command-caveat", "local-command-stderr", "command-name", "command-message", "command-args",
           "task-notification", "scheduled-task", "side-sessions-event", "ci-monitor-event", "user-prompt-submit-hook",
           # Messages between sessions, automation heartbeats, page context, shell output: not typed by the person.
           "cross-session-message", "heartbeat", "artifact-view-context", "bash-input", "bash-stdout", "bash-stderr",
           "external_codex_apps_open_page")
# The person's answer to an agent's question arrives wrapped; the words inside are theirs.
UNWRAP = ("send_user_message_question_reply",)
NOT_TYPED = re.compile(r"^(This session is being continued|\[Request interrupted|Your response above was cut|"
                       r"Base directory for this skill|Another Claude session sent|Caveat:|<environment_context>|"
                       r"<user_instructions>|# AGENTS\.md|<permissions|<INSTRUCTIONS>|\[Image: source:)")


def clean(text: str) -> str:
    for tag in WRAPPED:
        # Closing tags can carry the same id as the opening one: </pasted_content id="2211">.
        text = re.sub(rf"<{tag}(\s[^>]*)?>.*?</{tag}(\s[^>]*)?>", " ", text, flags=re.S)
    for tag in UNWRAP:
        text = re.sub(rf"</?{tag}(\s[^>]*)?>", " ", text)
    text = re.sub(r"\[Image[^\]]{0,200}\]", " ", text)
    return re.sub(r"[ \t]+", " ", re.sub(r"\n{3,}", "\n\n", text)).strip()


def blocks_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") in ("text", "input_text", "output_text"))
    return ""


def event(source, session, cwd, when, text, prev_agent):
    # The id leaves out the session: a resumed session copies earlier messages into its own file, and a copy is one message.
    return {"id": f"{source[:2]}-{short_id(source, when, text[:80])}", "source": source, "session": session,
            "project": os.path.basename(cwd or "") or "unknown", "path": cwd or "", "time": when, "text": mask(text[:KEEP_CHARS]),
            "prev_agent": mask(prev_agent[-AGENT_CHARS:]) if prev_agent else ""}


def claude_code(root: Path):
    for f in sorted(glob.glob(str(root / "*" / "*.jsonl"))):
        last_agent, session = "", Path(f).stem
        with open(f, encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                # The record's own "type" comes after the message body, so look for the message role near the start.
                head = line[:2000]
                if '"role":"assistant"' in head:
                    try:
                        o = json.loads(line)
                    except ValueError:
                        continue
                    if o.get("type") == "assistant" and not o.get("isSidechain"):
                        t = blocks_text(o.get("message", {}).get("content"))
                        last_agent = t or last_agent
                    continue
                if '"role":"user"' not in head:
                    continue
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if o.get("type") != "user":
                    continue
                # Typed messages: the desktop app marks them promptSource "sdk"; the terminal leaves it out. Notices,
                # messages from other sessions and compaction summaries carry a non-human origin or one of these flags.
                origin = o.get("origin")
                if o.get("isSidechain") or o.get("isMeta") or o.get("isCompactSummary") or o.get("isVisibleInTranscriptOnly") \
                        or o.get("promptSource") not in (None, "sdk") or (origin and origin.get("kind") != "human"):
                    continue
                raw = blocks_text(o.get("message", {}).get("content"))
                if not raw or NOT_TYPED.match(raw.strip()):
                    continue
                text = clean(raw)
                if len(text) < 2:
                    continue
                yield event("claude-code", session, o.get("cwd"), o.get("timestamp", ""), text, last_agent)
                last_agent = ""


def codex(root: Path):
    for f in sorted(glob.glob(str(root / "**" / "*.jsonl"), recursive=True)):
        with open(f, encoding="utf-8", errors="ignore") as fh:
            first = fh.readline()
            # Newer sessions log exactly what was typed as user_message events; older ones only have messages.
            typed = any('"user_message"' in ln[:300] for ln in fh)
        try:
            meta = json.loads(first).get("payload", {})
        except ValueError:
            continue
        # Scripted runs (codex exec) and sub-agents speak for a script or another agent, not the person.
        if meta.get("originator") == "codex_exec" or (isinstance(meta.get("source"), dict) and "subagent" in meta["source"]):
            continue
        session = Path(f).stem
        last_agent = ""
        fh = open(f, encoding="utf-8", errors="ignore")
        for line in fh:
            try:
                o = json.loads(line)
            except ValueError:
                continue
            p = o.get("payload") or {}
            if not isinstance(p, dict):
                continue
            kind, when = (o.get("type"), p.get("type")), o.get("timestamp", "")
            if kind == ("event_msg", "agent_message"):
                last_agent = p.get("message") or last_agent
            elif kind == ("response_item", "message") and p.get("role") == "assistant":
                last_agent = blocks_text(p.get("content")) or last_agent
            elif (typed and kind == ("event_msg", "user_message")) or \
                    (not typed and kind == ("response_item", "message") and p.get("role") == "user"):
                raw = p.get("message") if typed else blocks_text(p.get("content"))
                if not raw or NOT_TYPED.match(raw.strip()):
                    continue
                text = clean(raw)
                if len(text) >= 2:
                    yield event("codex", session, meta.get("cwd"), when, text, last_agent)
                    last_agent = ""
        fh.close()


def left_out(path: str, exclude) -> bool:
    """True when a folder anywhere on the session's path has an excluded name."""
    parts = {p.lower() for p in re.split(r"[\\/]", path) if p}
    return any(x.lower() in parts for x in exclude)


def observe(out: Path, claude_root=None, codex_root=None, sources=("codex", "claude-code"), exclude=()) -> dict:
    claude_root = Path(claude_root or Path.home() / ".claude" / "projects")
    codex_root = Path(codex_root or Path.home() / ".codex" / "sessions")
    rows = []
    if "claude-code" in sources and claude_root.exists():
        rows += list(claude_code(claude_root))
    if "codex" in sources and codex_root.exists():
        rows += list(codex(codex_root))
    found = len(rows)
    rows = [r for r in rows if not left_out(r["path"], exclude)]
    seen, copies = set(), []
    for r in sorted(rows, key=lambda r: r["time"]):
        if r["id"] not in seen:
            seen.add(r["id"])
            copies.append(r)
    # A long text sent three or more times is a template or an automation prompt. Short ones ("yes",
    # "approve all") repeat naturally and are real reactions.
    repeats = collections.Counter(r["text"] for r in copies)
    unique = [r for r in copies if len(r["text"]) < 150 or repeats[r["text"]] < 3]
    from common import write_jsonl
    write_jsonl(out, unique)
    return {"read": len(rows), "copies_from_resumed_sessions": len(rows) - len(copies), "kept": len(unique),
            "left_out": found - len(rows), "by_source": dict(collections.Counter(r["source"] for r in unique)),
            "dropped_as_templates": len(copies) - len(unique),
            "sessions": len({(r["source"], r["session"]) for r in unique})}
