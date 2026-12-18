import os, httpx

async def search(query, location, days_old, min_salary, limit):
    app_id, key = os.getenv("ADZUNA_APP_ID"), os.getenv("ADZUNA_APP_KEY")
    if not app_id: raise RuntimeError("ADZUNA_APP_ID/KEY not set")
    country = os.getenv("ADZUNA_COUNTRY", "in")
    p = {"app_id": app_id, "app_key": key, "what": query, "results_per_page": min(limit, 50),
         "sort_by": "date", "content-type": "application/json"}
    if location: p["where"] = location
    if days_old: p["max_days_old"] = days_old
    if min_salary: p["salary_min"] = min_salary
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get(f"https://api.adzuna.com/v1/api/jobs/{country}/search/1", params=p)
        r.raise_for_status()
    return [{"id": f"adzuna:{j['id']}", "source": "adzuna", "title": j["title"],
             "company": j.get("company", {}).get("display_name"),
             "location": j.get("location", {}).get("display_name"),
             "salary_min": j.get("salary_min"), "salary_max": j.get("salary_max"),
             "url": j["redirect_url"], "posted": j.get("created"),
             "description": j.get("description")} for j in r.json().get("results", [])]
