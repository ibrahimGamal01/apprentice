"""Mask secrets and personal contact details before anything is stored.

Everything the pipeline keeps passes through mask() first, so the profile folder never holds a key,
token, password or private key, even when one was pasted into a chat. The patterns err on the side
of masking: a lost number in a quote costs little, a leaked key costs a lot.
"""
import re

PATTERNS = [
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S)),
    ("api-key", re.compile(r"\b(sk-(ant-|proj-)?[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
                           r"|xox[abposr]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}|glpat-[A-Za-z0-9_-]{20,})\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    # "password: x", "the password is x", "pin was x", "token = x": the word stays, the value goes.
    ("bearer", re.compile(r"(?i)\b(bearer|token|apikey|api_key|api-key|secret|password|passwd|pwd|passcode|pass ?phrase|pin|"
                          r"login code|verification code|otp)\b(\s+(?:is|was|are|=|:)\s*|\s*[:=]\s*|\s+)[\"']?[^\s\"']{4,}")),
    ("url-credentials", re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^\s/:@]+:[^\s/@]+@")),
    ("long-secret", re.compile(r"\b(?=[A-Za-z0-9+/_-]*[0-9])(?=[A-Za-z0-9+/_-]*[A-Za-z])[A-Za-z0-9+/_-]{40,}={0,2}")),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("phone", re.compile(r"(?<![\w.])\+\d[\d ()-]{8,}\d\b")),
    ("card", re.compile(r"\b(?:\d[ -]?){13,19}\b")),
]


def mask(text: str) -> str:
    if not text:
        return text
    for name, rx in PATTERNS:
        if name == "bearer":
            text = rx.sub(lambda m: f"{m.group(1)}{m.group(2)}[masked]", text)
        elif name == "url-credentials":
            text = rx.sub(lambda m: f"{m.group(1)}[masked]@", text)
        else:
            text = rx.sub(f"[{name}]", text)
    return text


# Files the document adapter never opens, whatever the person points it at.
NEVER_READ = re.compile(r"(^|/)(\.env[^/]*|auth\.json|credentials?[^/]*|.*\.pem|.*\.key|id_[rd]sa[^/]*|.*keychain[^/]*"
                        r"|secrets?[^/]*|\.netrc|\.npmrc|\.pypirc)$", re.I)
