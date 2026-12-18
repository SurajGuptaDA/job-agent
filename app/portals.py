"""Pre-filtered search links for portals without a usable API (opened by you, in your own logged-in browser)."""
from urllib.parse import quote_plus

def _slug(s): return "-".join((s or "").lower().split())

def links(query: str, location: str | None = None, days_old: int | None = None) -> dict:
    q, l = quote_plus(query), quote_plus(location or "")
    li = f"https://www.linkedin.com/jobs/search/?keywords={q}&location={l}&sortBy=DD"
    if days_old: li += f"&f_TPR=r{days_old * 86400}"
    ind = f"https://in.indeed.com/jobs?q={q}&l={l}&sort=date" + (f"&fromage={days_old}" if days_old else "")
    nk = f"https://www.naukri.com/{_slug(query)}-jobs" + (f"-in-{_slug(location)}" if location else "")
    if days_old: nk += f"?jobAge={days_old}"
    fresh = next((d for d in (1, 3, 7, 15, 30) if days_old and days_old <= d), None)
    fd = f"https://www.foundit.in/srp/results?query={q}&locations={l}" + (f"&jobFreshness={fresh}" if fresh else "")
    return {"linkedin": li, "indeed": ind, "naukri": nk, "foundit": fd}
