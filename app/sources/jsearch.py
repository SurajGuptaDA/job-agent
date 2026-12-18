"""JSearch (RapidAPI) aggregates Google-for-Jobs, which includes LinkedIn, Indeed, Naukri, Glassdoor etc.
Each result carries the original portal name and its apply link."""
import os, httpx

def _bucket(days):
    if not days: return "all"
    return "today" if days <= 1 else "3days" if days <= 3 else "week" if days <= 7 else "month"

async def search(query, location, days_old, min_salary, limit):
    key = os.getenv("RAPIDAPI_KEY")
    if not key: raise RuntimeError("RAPIDAPI_KEY not set")
    q = f"{query} in {location}" if location else query
    p = {"query": q, "page": 1, "num_pages": max(1, limit // 10), "date_posted": _bucket(days_old),
         "country": os.getenv("JSEARCH_COUNTRY", "in")}
    h = {"X-RapidAPI-Key": key, "X-RapidAPI-Host": "jsearch.p.rapidapi.com"}
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get("https://jsearch.p.rapidapi.com/search", params=p, headers=h)
        r.raise_for_status()
    out = []
    for j in r.json().get("data", []):
        lo, hi = j.get("job_min_salary"), j.get("job_max_salary")
        if min_salary and hi and hi < min_salary: continue
        loc = ", ".join(x for x in [j.get("job_city"), j.get("job_state"), j.get("job_country")] if x)
        out.append({"id": f"jsearch:{j['job_id']}", "source": (j.get("job_publisher") or "jsearch").lower(),
                    "title": j["job_title"], "company": j.get("employer_name"), "location": loc,
                    "salary_min": lo, "salary_max": hi, "url": j.get("job_apply_link"),
                    "posted": j.get("job_posted_at_datetime_utc"), "description": j.get("job_description")})
    return out
