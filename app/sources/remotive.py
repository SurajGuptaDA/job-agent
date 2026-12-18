import httpx
from datetime import datetime, timezone, timedelta

async def search(query, location, days_old, min_salary, limit):
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get("https://remotive.com/api/remote-jobs", params={"search": query, "limit": limit})
        r.raise_for_status()
    out = []
    cutoff = datetime.now(timezone.utc) - timedelta(days=days_old) if days_old else None
    for j in r.json().get("jobs", []):
        posted = j.get("publication_date")
        if cutoff and posted:
            if datetime.fromisoformat(posted).replace(tzinfo=timezone.utc) < cutoff: continue
        out.append({"id": f"remotive:{j['id']}", "source": "remotive", "title": j["title"],
                    "company": j["company_name"], "location": j.get("candidate_required_location"),
                    "salary_min": None, "salary_max": None, "url": j["url"], "posted": posted,
                    "description": j.get("description")})
    return out
