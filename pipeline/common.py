"""Paths and small helpers shared by every stage."""
import hashlib
import json
import os
from pathlib import Path

PRODUCT = Path(__file__).resolve().parent.parent


POINTER = Path.home() / ".config" / "apprentice" / "profile"


def profile_path(arg=None) -> Path:
    """Where the person's private folder is: --profile, then $APPRENTICE_PROFILE, then the path written in
    ~/.config/apprentice/profile, then ~/Apprentice/me. Creates nothing, so the hook can call it on every message."""
    if not arg and not os.environ.get("APPRENTICE_PROFILE") and POINTER.is_file():
        arg = POINTER.read_text(encoding="utf-8").strip()
    return Path(arg or os.environ.get("APPRENTICE_PROFILE") or Path.home() / "Apprentice" / "me").expanduser().resolve()


def profile_dir(arg=None) -> Path:
    """The person's private folder, created if missing. Nothing in it is ever uploaded by the pipeline."""
    p = profile_path(arg)
    p.mkdir(parents=True, exist_ok=True)
    return p


def short_id(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:12]


def write_jsonl(path: Path, rows) -> int:
    n = 0
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    return n


def read_jsonl(path: Path):
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                yield json.loads(line)
