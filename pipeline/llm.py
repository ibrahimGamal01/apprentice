"""The one door to a model. Every call goes through here, is logged, and stops at the person's budget.

Model work runs on the Codex CLI. APPRENTICE_CODEX_HOME picks the Codex home (a clean one keeps the
person's own global instructions out of tests); APPRENTICE_MAX_WEEKLY_PCT is the share of the weekly
allowance at which every call refuses to start. The usage figure comes from Codex's own app server.
"""
import json
import os
import selectors
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

# The Codex inside the ChatGPT app is kept current; a codex elsewhere on PATH can carry a stale model list.
APP_CODEX = "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"
CODEX = os.environ.get("APPRENTICE_CODEX") or (APP_CODEX if os.path.exists(APP_CODEX) else shutil.which("codex") or "codex")
# Use the account's current default unless APPRENTICE_MODEL names one.
# The model that actually answered is read back from each run's log.
MODEL = os.environ.get("APPRENTICE_MODEL", "")
CAP = float(os.environ.get("APPRENTICE_MAX_WEEKLY_PCT", "80"))
LOG = Path(os.environ.get("APPRENTICE_LLM_LOG", Path(tempfile.gettempdir()) / "apprentice-llm-log.jsonl"))
# On a Mac, Codex's minimal rules leave the shared temp folder readable, so it is closed too. On Linux it is already hidden,
# and closing it there would hide the call's own folder as well.
ASK_ONLY = dict({":minimal": "read", ":project_roots": {".": "read"}}, **({"/private/tmp": "deny", "/tmp": "deny"} if sys.platform == "darwin" else {}))
_lock, _usage = threading.Lock(), {"t": 0.0, "pct": None}


class BudgetStop(RuntimeError):
    pass


def _env(home=None) -> dict:
    home = home or os.environ.get("APPRENTICE_CODEX_HOME")
    return dict(os.environ, CODEX_HOME=home) if home else dict(os.environ)


def _app_server(method: str, params=None, timeout=30):
    """One request to Codex's app server, the source of truth for this account's models and usage."""
    p = subprocess.Popen([CODEX, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, env=_env())
    try:
        for msg in ({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"clientInfo": {"name": "apprentice", "version": "0"}}},
                    {"jsonrpc": "2.0", "method": "initialized"},
                    {"jsonrpc": "2.0", "id": 2, "method": method, "params": params or {}}):
            p.stdin.write((json.dumps(msg) + "\n").encode())
            p.stdin.flush()
        deadline, pending = time.monotonic() + timeout, b""
        # readline can block forever, even when a deadline was checked before it.
        with selectors.DefaultSelector() as ready:
            ready.register(p.stdout, selectors.EVENT_READ)
            while time.monotonic() < deadline:
                if not ready.select(max(0, deadline - time.monotonic())):
                    return None
                chunk = os.read(p.stdout.fileno(), 65536)
                if not chunk:
                    return None
                pending += chunk
                while b"\n" in pending:
                    line, pending = pending.split(b"\n", 1)
                    m = json.loads(line)
                    if m.get("id") == 2:
                        return m.get("result")
    finally:
        p.kill()
        p.wait()
        p.stdin.close()
        p.stdout.close()
    return None


def _model() -> list:
    """The model named in APPRENTICE_MODEL, else the account's current default (the CLI's own fallback can be retired)."""
    if not _usage.get("model"):
        name = MODEL
        if not name:
            try:
                found = (_app_server("model/list") or {}).get("data") or []
                name = next((m["model"] for m in found if m.get("isDefault")), "")
            except (OSError, ValueError, KeyError):
                name = ""
        _usage["model"] = name
    return ["-m", _usage["model"]] if _usage["model"] else []


def weekly_used_pct(max_age=120.0):
    """Percent of the weekly Codex allowance used, read from the app server; None if it can't be read."""
    with _lock:
        if _usage["pct"] is not None and time.time() - _usage["t"] < max_age:
            return _usage["pct"]
        try:
            result = _app_server("account/rateLimits/read") or {}
            limits = result.get("rateLimits") or {}
            pct = next((w["usedPercent"] for key in ("primary", "secondary")
                        if isinstance(w := limits.get(key), dict) and w.get("windowDurationMins") == 7 * 24 * 60), None)
        except (OSError, ValueError, KeyError, TypeError):
            pct = None
        _usage.update(t=time.time(), pct=pct)
        return pct


def guard(purpose: str) -> None:
    pct = weekly_used_pct()
    if pct is not None and pct >= CAP:
        raise BudgetStop(f"weekly Codex use is {pct}%, at or above the {CAP}% cap; stopped before {purpose}")


def _log(**row) -> None:
    row["time"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    with _lock, open(LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")


def _run(cmd, prompt, cwd, timeout, purpose, home=None):
    guard(purpose)
    started = time.time()
    with open(Path(cwd) / "codex.log", "w") as fh:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=fh, stderr=subprocess.STDOUT, text=True, env=_env(home), cwd=cwd)
        try:
            proc.communicate(prompt, timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            _log(purpose=purpose, outcome="timeout", seconds=round(time.time() - started, 1))
            raise
    seconds = round(time.time() - started, 1)
    model = next((ln.split(":", 1)[1].strip() for ln in open(Path(cwd) / "codex.log", errors="ignore") if ln.startswith("model:")), "")
    _log(purpose=purpose, outcome="ok" if proc.returncode == 0 else f"exit {proc.returncode}", seconds=seconds, model=model)
    return proc.returncode, seconds


def _permit(rules: dict) -> list:
    """Codex flags that replace its usual sandbox with these file rules; commands the agent runs can open nothing else."""
    def toml(v):
        return "{" + ", ".join(f"{json.dumps(k)} = {toml(x)}" for k, x in v.items()) + "}" if isinstance(v, dict) else json.dumps(v)
    return ["-c", 'default_permissions="apprentice"', "-c", "permissions.apprentice.filesystem=" + toml(rules)]


def work_rules(locked=()) -> dict:
    return dict({":root": "read", ":tmpdir": "write", ":project_roots": {".": "write"}}, **{str(p): "deny" for p in locked})


def files_are_closed(secret: Path) -> bool:
    """Prove it instead of assuming it: with the rules every sorting call runs under, a command can read its own folder and not `secret`."""
    secret = secret.expanduser().resolve(strict=True)
    if not secret.is_file():
        raise ValueError("The privacy check needs an existing file outside its test folder")
    with tempfile.TemporaryDirectory() as box:
        (Path(box) / "own").write_text("own")
        run = lambda f: subprocess.run([CODEX, "sandbox"] + _permit(ASK_ONLY) + ["--", "/bin/cat", str(f)], cwd=box, env=_env(),
                                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        return run("own").stdout == "own" and run(secret).returncode != 0


def ask_json(prompt: str, schema: dict, purpose: str, effort="medium", timeout=1200, model=None) -> dict:
    """One call whose final answer must match the JSON schema. It sees the prompt and an empty folder, and no other file."""
    box = Path(tempfile.mkdtemp(prefix="apprentice-ask-"))
    (box / "schema.json").write_text(json.dumps(schema))
    out = box / "answer.json"
    cmd = [CODEX, "exec", "--ephemeral", "--skip-git-repo-check", "-C", str(box)] + _permit(ASK_ONLY) + (["-m", model] if model else _model()) + \
          ["-c", f'model_reasoning_effort="{effort}"', "--output-schema", str(box / "schema.json"), "-o", str(out), "-"]
    code, _ = _run(cmd, prompt, box, timeout, purpose)
    if code != 0 or not out.exists():
        raise RuntimeError(f"{purpose}: codex exited {code}; see the log in {box}")
    try:
        result = json.loads(out.read_text(encoding="utf-8"))
    except ValueError as e:
        raise RuntimeError(f"{purpose}: answer was not valid JSON; see {box}") from e
    shutil.rmtree(box, ignore_errors=True)
    return result


def work(box: Path, prompt: str, purpose: str, effort="high", search=True, timeout=2700, home=None, locked=()):
    """One working run inside a folder copy, as our tests ran: it may write files in the box and search. home: run as
    that Codex home, with whatever is installed there, and keep its session records so usage() can say which agents ran.
    locked: folders no command of this run may open, the box itself excepted."""
    out = box / "answer.md"
    cmd = [CODEX] + (["--search"] if search else []) + ["exec"] + ([] if home else ["--ephemeral"]) + ["--skip-git-repo-check", "-C", str(box)] + \
          _permit(work_rules(locked)) + _model() + \
          ["-c", f'model_reasoning_effort="{effort}"', "-o", str(out), "-"]
    code, seconds = _run(cmd, prompt, box, timeout, purpose, home)
    text = out.read_text(encoding="utf-8").strip() if out.exists() else ""
    return text, seconds, code
