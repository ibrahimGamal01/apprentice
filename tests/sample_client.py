#!/usr/bin/env python3
"""Make a home folder for an invented bakery owner with 16 past Codex sessions, to try Apprentice without anyone's real work.

Usage: python3 tests/sample_client.py DIR
Then sign Codex in for that folder (CODEX_HOME=DIR/.codex codex login) and run: HOME=DIR ./apprentice organize --name Lina
Everything here is made up.
"""
import json
import sys
from pathlib import Path

SESSIONS = [
    ("recipes", "2026-11-02", ["work out what one tray of 24 cinnamon rolls costs me if flour is 0.62 a kilo and butter 7.80 a kilo, recipe attached",
                               "add labour, 35 minutes at 14 an hour", "no, per roll not per tray. I always price per piece"]),
    ("social", "2026-11-03", ["write three instagram captions for the pumpkin croissant launch on friday",
                              "too many emojis. one at most, and it should sound like me talking over the counter"]),
    ("recipes", "2026-11-05", ["scale the rye loaf from 8 to 30 loaves and keep hydration at 78 percent", "round the weights to 5 grams, my scale cant do less"]),
    ("suppliers", "2026-11-06", ["write to the dairy supplier, the last two butter deliveries came at 11 and not 6, I need them before we open"]),
    ("social", "2026-11-09", ["plan two weeks of instagram posts for november, we have the pumpkin croissant, the stollen and the advent box",
                              "just a table. day, photo, caption"]),
    ("staff", "2026-11-10", ["make a rota for 5 people, open 7 days, two people from 5am, nobody works more than 5 days",
                             "Mia cant do sundays. also show the hours per person"]),
    ("recipes", "2026-11-12", ["stollen: compare the cost of making it with bought marzipan and with our own", "put the result first please, then the numbers"]),
    ("suppliers", "2026-11-13", ["compare these two flour offers, 0.58 with 600 kilo minimum or 0.62 with no minimum, we use about 90 kilo a week and have little storage"]),
    ("staff", "2026-11-16", ["christmas week rota, we open at 5 on the 24th and close at 1, closed 25 and 26", "same format as last time, with the hours"]),
    ("social", "2026-11-18", ["caption for the advent box, 24 small cookies, 32 euro, pre-order until the 28th",
                              "shorter. and dont say handcrafted with love, everybody says that"]),
    ("website", "2026-11-19", ["I need a simple page for advent box pre orders, name, phone, pickup day, how many", "it has to work on phones first, nobody orders from a laptop"]),
    ("recipes", "2026-11-20", ["which of my 9 products makes the most money per hour of oven time, the list with prices and bake times is here",
                               "from now on always say which number is a guess"]),
    ("staff", "2026-11-23", ["write a short note for the team about the new allergen labels, simple words, two of them are still learning german"]),
    ("suppliers", "2026-11-24", ["friendly reminder to the cafe on the corner, invoice of october 212 euro is still open", "friendlier, she is a regular"]),
    ("website", "2026-11-26", ["add sold out to the advent box page when 80 are ordered"]),
    ("social", "2026-11-27", ["answer this review, 3 stars, says the croissants were sold out at 9 on sunday"]),
]


def make(home: Path) -> int:
    root = home / ".codex" / "sessions" / "2026" / "11"
    root.mkdir(parents=True, exist_ok=True)
    (home / "bakery").mkdir(exist_ok=True)
    for i, (folder, day, messages) in enumerate(SESSIONS, 1):
        rows = [{"type": "session_meta", "timestamp": f"{day}T06:00:00Z", "payload": {
            "id": f"sample-{i}", "cwd": str(home / "bakery" / folder), "originator": "codex_cli_rs", "source": "cli", "timestamp": f"{day}T06:00:00Z"}}]
        for k, text in enumerate(messages):
            rows.append({"type": "event_msg", "timestamp": f"{day}T06:{10 + k * 5}:00Z", "payload": {"type": "user_message", "message": text}})
            rows.append({"type": "event_msg", "timestamp": f"{day}T06:{12 + k * 5}:00Z", "payload": {"type": "agent_message", "message": "Here is a first version."}})
        (root / f"rollout-{i:02d}.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    (home / ".codex" / "AGENTS.md").write_text("# My rules\n\nPrices in euro.\n", encoding="utf-8")
    return len(SESSIONS)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(f"{make(Path(sys.argv[1]).resolve())} sessions made in {sys.argv[1]}")
