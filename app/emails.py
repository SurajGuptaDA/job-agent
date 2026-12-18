import re
from urllib.parse import urlparse

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
BAD = re.compile(r"(no-?reply|do-?not-?reply|donotreply|@example\.|sentry|\.(png|jpe?g|gif|svg|webp)$)", re.I)

def domain_of(url):
    if not url: return None
    host = urlparse(url if "//" in url else "//" + url).netloc.lower().split(":")[0]
    host = host[4:] if host.startswith("www.") else host
    return host or None

def from_text(text):
    """Emails written in the job post itself (most reliable source)."""
    seen, out = set(), []
    for m in EMAIL_RE.findall(text or ""):
        e = m.strip(".").lower()
        if e in seen or BAD.search(e): continue
        seen.add(e)
        out.append({"email": e, "name": None, "position": None, "source": "job post", "confidence": None})
    return out
