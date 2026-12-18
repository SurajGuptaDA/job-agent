"""Public Greenhouse / Lever job boards for companies you list in .env."""
import os, httpx
from datetime import datetime, timezone, timedelta

def _csv(k): return [x.strip() for x in os.getenv(k, "").split(",") if x.strip()]

async def search(query, location, days_old, min_salary, limit):
    out, q = [], query.lower().split()
    cutoff = datetime.now(timezone.utc) - timedelta(days=days_old) if days_old else None
    async with httpx.AsyncClient(timeout=20) as c:
        for b in _csv("GREENHOUSE_BOARDS"):
            r = await c.get(f"https://boards-api.greenhouse.io/v1/boards/{b}/jobs", params={"content": "true"})
            if r.status_code != 200: continue
            for j in r.json().get("jobs", []):
                if not any(w in j["title"].lower() for w in q): continue
                posted = j.get("updated_at")
                if cutoff and posted and datetime.fromisoformat(posted).astimezone(timezone.utc) < cutoff: continue
                out.append({"id": f"gh:{b}:{j['id']}", "source": "greenhouse", "title": j["title"], "company": b,
                            "location": (j.get("location") or {}).get("name"), "salary_min": None,
                            "salary_max": None, "url": j["absolute_url"], "posted": posted,
                            "description": j.get("content")})
        for co in _csv("LEVER_COMPANIES"):
            r = await c.get(f"https://api.lever.co/v0/postings/{co}", params={"mode": "json"})
            if r.status_code != 200: continue
            for j in r.json():
                if not any(w in j["text"].lower() for w in q): continue
                posted = datetime.fromtimestamp(j["createdAt"] / 1000, timezone.utc)
                if cutoff and posted < cutoff: continue
                out.append({"id": f"lever:{co}:{j['id']}", "source": "lever", "title": j["text"], "company": co,
                            "location": (j.get("categories") or {}).get("location"), "salary_min": None,
                            "salary_max": None, "url": j["hostedUrl"], "posted": posted.isoformat(),
                            "description": j.get("descriptionPlain")})
    return out[:limit]
