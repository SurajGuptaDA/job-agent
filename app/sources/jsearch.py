"""JSearch (RapidAPI) aggregates Google-for-Jobs, which includes LinkedIn, Indeed, Naukri, Glassdoor etc.
Each result carries the original portal name and its apply link."""
import os, re, httpx
from ..emails import domain_of

def _bucket(days):
    if not days: return "all"
    return "today" if days <= 1 else "3days" if days <= 3 else "week" if days <= 7 else "month"

async def search(query, location, days_old, min_salary, limit):
    key = os.getenv("RAPIDAPI_KEY")
    if not key: raise RuntimeError("RAPIDAPI_KEY not set")
    q = f"{query} in {location}" if location else query
    p = {"query": q, "page": 1, "num_pages": max(1, limit // 10), "date_posted": _bucket(days_old),
         "country": os.getenv("JSEARCH_COUNTRY", "in")}
    h = {"X-RapidAPI-Key": key, "X-RapidAPI-Host": os.getenv("JSEARCH_HOST", "jsearch.p.rapidapi.com")}
    # JSearch has been renamed/moved between endpoints; try the configured one, then the others.
    first = os.getenv("JSEARCH_ENDPOINT", "/search-v2")
    paths = [first] + [x for x in ("/search-v2", "/search") if x != first]
    last = None
    async with httpx.AsyncClient(timeout=30) as c:
        for path in paths:
            r = await c.get(f"https://{h['X-RapidAPI-Host']}{path}", params=p, headers=h)
            if r.status_code != 404:
                break
            last = f"404 on {path}: {r.text[:120]}"
        if r.status_code in (401, 403):
            raise RuntimeError(f"RapidAPI rejected the key (HTTP {r.status_code}): subscribe to JSearch's free plan with this key's app. {r.text[:120]}")
        if r.status_code == 404:
            raise RuntimeError(f"JSearch endpoint not found. Open the API's Endpoints tab on RapidAPI, copy the search path and host, and set JSEARCH_ENDPOINT / JSEARCH_HOST in .env. Last: {last}")
        r.raise_for_status()
    data = r.json().get("data", [])
    if isinstance(data, dict): data = data.get("jobs") or data.get("results") or []
    out = []
    for j in data:
        lo, hi = j.get("job_min_salary"), j.get("job_max_salary")
        if min_salary and hi and hi < min_salary: continue
        loc = ", ".join(x for x in [j.get("job_city"), j.get("job_state"), j.get("job_country")] if x)
        out.append({"id": "jsearch:" + re.sub(r"[^A-Za-z0-9_=-]", "_", j["job_id"]), "source": (j.get("job_publisher") or "jsearch").lower(),
                    "title": j["job_title"], "company": j.get("employer_name"), "location": loc,
                    "salary_min": lo, "salary_max": hi, "url": j.get("job_apply_link"),
                    "posted": j.get("job_posted_at_datetime_utc"), "company_domain": domain_of(j.get("employer_website")), "description": j.get("job_description")})
    return out
