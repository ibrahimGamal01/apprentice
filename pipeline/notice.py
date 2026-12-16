"""Stage 2, notice: sort each of the person's messages into a request, a correction, a standing rule or an
approval, tag the kind of work and what was corrected, and count it all into a mirror.

This is a fast first pass by keyword. It finds where the evidence is; it does not decide what the person
believes. Turning corrections into rules is the curate stage's job, with the person's approval.
"""
import collections
import re

STRONG_REJECT = re.compile(
    r"^\s*(no+|nah|nope|wrong|stop|ugh|wtf|not)\b|\bwhy (did|do|would|are|is|have) (you|we|it)\b|^\s*why\b|\bwhat is this\b"
    r"|\bignor(e|ing) (this|that|it)\b|\bre-?read\b|\bnot (wanting|what|like that|this one)\b"
    r"|\b(that'?s|this is|it'?s|its|that is) (not|wrong|bad|shit|terrible|awful|ugly|off|broken|worse)\b"
    r"|\byou (didn'?t|did not|forgot|missed|ignored|broke|keep|kept|still)\b|\bi (said|told you|already said)\b"
    r"|\bas i (said|told)\b|\bstill (not|doesn'?t|isn'?t|wrong|broken|the same|bad)\b|\bnot what i\b"
    r"|^\s*(shorter|longer|simpler|friendlier|softer|bigger|smaller)\b"
    r"|\btoo (long|short|much|many|few|big|small|harsh|generic|formal|wordy|robotic|salesy)\b|\bsounds? (like )?ai\b|\bnot (good|right) enough\b", re.I)
WEAK_REJECT = re.compile(r"\b(don'?t|do not|never|stop) \w+|\binstead\b|\bshould (be|not|have)\b|\bshouldn'?t\b|\bremove\b"
                         r"|\bget rid of\b|\bwrong\b|\bfix\b|\bagain\b", re.I)
STANDING = re.compile(r"^\s*remember\b|\b(from now on|going forward|from today|every time|whenever you|as a rule|these are the rules|"
                      r"remember (this|that|to)|for all future|in (all|every) (future )?(projects?|chats?|sessions?)|"
                      r"never ever|always remember)\b", re.I)
# Delegation: the person hands over a decision or a go-ahead. Counted apart from praise for a result.
GO_AHEAD = re.compile(r"^\s*(go ahead|go on|do it|do (it )?all|do all that|approve(d)? all|yes( please)?|yep|sure|ok(ay)?|"
                      r"confirm(ed)?|i confirm|proceed|continue|run it( all)?|ship it|allowed it|granted)\b|\bdo all that (u|you) need\b", re.I)
# Nudges: the agent stalled, failed or went quiet, and the person had to push or ask.
NUDGE = re.compile(r"^\s*(try again|again|check (now|again)|retry|update(s)?( please| pleaase)?|status|any updates?|still waiting|"
                   r"reconnected|go on|what happened|are you (there|done|stuck))\b|\b(slept|stuck|frozen|timed out)\b", re.I)
APPROVAL = re.compile(r"^\s*(perfect|great|amazing|excellent|love (it|this|that)|exactly|good job|well done|nice|approved|"
                      r"this is it|beautiful|brilliant|wow|that'?s it|works)\b", re.I)

THEMES = {
    "dashes and punctuation": r"em dash|en dash|\u2014|hyphen",
    "too long or padded": r"too long|shorter|shorten|cut it|too much text|less words|fewer words|concise|wordy|padding|repetit",
    "sounds like AI": r"sounds? (like )?ai|ai[- ]?(generated|patterns?|sounding|detect)|robotic|no soul|chatgpt|human(ly)? written",
    "invented or wrong facts": r"invent|made up|make up|hallucinat|\bfake\b|not true|\bfalse\b|\blie\b|fabricat|wrong (date|number|name|fact)",
    "not checked or tested": r"verif|double[- ]check|did you (check|test|run)|test (it|this)|\bproof\b|\bprove\b|not working|doesn'?t work|broken|error",
    "didn't follow what I said": r"\bi (said|told|asked)\b|as i said|read (my|the) (message|instructions)|you ignored|didn'?t listen|again\b",
    "asks too much, just do it": r"don'?t ask|just do|stop asking|do it all|without asking|do all that|handle it",
    "looks and design": r"ugly|looks? (bad|off|shit|cheap|weird)|layout|spacing|\bfont\b|colou?r|not the same|pixel|design",
    "tone and strength": r"harsh|\btone\b|too (formal|casual|soft)|\bflex|overdo|low ?ball|humble|arrogant|weak|strong(er)?\b",
    "scope: touched what I didn't ask": r"i didn'?t ask|don'?t (change|touch)|nothing else|out of scope|only (the|this)|leave (it|that)",
    "speed and waiting": r"\bslow\b|faster|hurry|taking (so )?long|asap|\bquick(ly)?\b|stuck|slept",
    "privacy and safety": r"secret|password|\btoken\b|credential|privacy|private|do not send|don'?t send|don'?t publish|don'?t push",
}
THEMES = {k: re.compile(v, re.I) for k, v in THEMES.items()}

AREAS = {
    "software and systems": r"\b(code|bug|api|server|deploy|python|script|function|docker|build|error|git|database|sql|endpoint|"
                            r"backend|frontend|react|node|test(s)?|repo|ssh|gpu|cpu|kubernetes|azure|aws|vercel|hook|plugin|mcp)\b",
    "writing and letters": r"\b(letter|email|e-mail|statement|essay|rewrite|draft|paragraph|tone|cv|resume|cover letter|sop|"
                           r"linkedin|post|wording|sentence|reply|message to)\b",
    "design and web pages": r"\b(design|ui|ux|layout|logo|figma|css|mockup|website|landing|page|hero|section|font|colou?r|3d|animation)\b",
    "research and papers": r"\b(paper|study|experiment|literature|dataset|results|hypothes\w+|journal|cite|citation|manuscript|"
                           r"reviewer|conference|ieee|arxiv|phd|professor)\b",
    "images and video": r"\b(image|photo|video|crop|thumbnail|render|frame|ffmpeg|png|jpe?g|banner|poster|picture|screenshot)\b",
    "data and numbers": r"\b(csv|excel|spreadsheet|chart|metrics?|analysis|dashboard|statistics|numbers|table)\b",
    "applications and admin": r"\b(application|apply|portal|deadline|form|submit|visa|university|scholarship|fee|waiver|referee|"
                              r"recommendation|admission)\b",
    "marketing and clients": r"\b(ads|seo|campaign|marketing|google ads|keywords?|client|customer|leads?|brand|competitor)\b",
}
AREAS = {k: re.compile(v, re.I) for k, v in AREAS.items()}


def classify(ev: dict) -> dict:
    text, reacting = ev["text"], bool(ev.get("prev_agent"))
    head = text[:400]
    strong, weak = bool(STRONG_REJECT.search(head)), len(WEAK_REJECT.findall(head))
    if STANDING.search(text):
        kind = "standing rule"
    elif reacting and (strong or weak >= 2):
        kind = "correction"
    elif reacting and APPROVAL.search(head) and not strong:
        kind = "approval"
    elif reacting and NUDGE.search(head[:120]):
        kind = "nudge"
    elif reacting and GO_AHEAD.search(head[:160]):
        kind = "go-ahead"
    else:
        kind = "request"
    # Masking labels like [long-secret] must not count as the person talking about secrets.
    said = re.sub(r"\[(masked|long-secret|api-key|jwt|email|phone|card|private-key|url-credentials)\]", " ", text)
    themes = [k for k, rx in THEMES.items() if rx.search(said)] if kind in ("correction", "standing rule") else []
    areas = [k for k, rx in AREAS.items() if rx.search(text + " " + ev.get("prev_agent", "")[:300])]
    return {"id": ev["id"], "kind": kind, "themes": themes, "areas": areas or ["other"]}


def mirror(events: list, notes: list) -> dict:
    by_id = {e["id"]: e for e in events}
    month = collections.defaultdict(collections.Counter)
    tools, themes, areas_all, areas_fix, projects = (collections.Counter() for _ in range(5))
    for n in notes:
        e = by_id[n["id"]]
        m = (e["time"] or "unknown")[:7]
        month[m]["messages"] += 1
        month[m][n["kind"]] += 1
        tools[e["source"]] += 1
        projects[e["project"]] += 1
        for a in n["areas"]:
            areas_all[a] += 1
            if n["kind"] in ("correction", "standing rule"):
                areas_fix[a] += 1
        for t in n["themes"]:
            themes[t] += 1
    kinds = collections.Counter(n["kind"] for n in notes)
    months = []
    for m in sorted(month):
        c = month[m]
        fixes = c["correction"] + c["standing rule"]
        months.append({"month": m, "messages": c["messages"], "corrections": c["correction"], "standing_rules": c["standing rule"],
                       "approvals": c["approval"], "go_aheads": c["go-ahead"], "nudges": c["nudge"], "fix_rate_pct": round(100 * fixes / c["messages"], 1) if c["messages"] else 0})
    return {"messages": len(notes), "sessions": len({(e["source"], e["session"]) for e in events}), "kinds": dict(kinds),
            "by_tool": dict(tools), "months": months, "themes": themes.most_common(),
            "areas": [{"area": a, "messages": n, "fixes": areas_fix[a], "fix_rate_pct": round(100 * areas_fix[a] / n, 1)}
                      for a, n in areas_all.most_common()],
            "projects": projects.most_common(12)}
