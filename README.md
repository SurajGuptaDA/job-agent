# Job Agent API

Upload resume -> search jobs (days old, salary, location) -> auto-apply -> track what was applied.

## Run
    pip install -r requirements.txt && playwright install chromium
    cp .env.example .env        # add Adzuna keys
    uvicorn app.main:app --reload   # docs at http://127.0.0.1:8000/docs

## Flow
    curl -F file=@resume.pdf -F name="Suraj Gupta" localhost:8000/resume
    curl -X POST localhost:8000/search -H 'content-type: application/json' \
      -d '{"resume_id":1,"location":"Delhi","days_old":3,"min_salary":600000,"min_score":30}'
    curl -X POST localhost:8000/apply -H 'content-type: application/json' \
      -d '{"resume_id":1,"min_score":40,"dry_run":true}'      # preview
    curl localhost:8000/applications                            # what was applied to

Set "dry_run": false to really submit.

## LinkedIn / Indeed / Naukri / Foundit
- `jsearch` source (needs RAPIDAPI_KEY) returns real listings from these portals with details and the original apply link.
  Each job's `source` shows which portal it came from.
- `/search` also returns `portal_links`: filtered search URLs for all four portals. `GET /portal-links?query=data analyst&location=Delhi&days_old=3` gives them alone.
- `GET /jobs?resume_id=1&min_score=40&source=linkedin` lists stored jobs with links for manual applying.

## Applied tracking & history
- `POST /applications/manual` `{"resume_id":1,"job_ids":["adzuna:123"]}` marks jobs you applied to by hand.
  For a job found via a portal link, send `{"resume_id":1,"title":"Data Analyst","company":"X","url":"https://..."}`.
- Applied jobs (auto or manual) are hidden from `/search` and `/jobs` (`include_applied=true` shows them) and never re-applied.
- `DELETE /applications/manual/{job_id}?resume_id=1` undoes a manual mark.
- `GET /applications?method=manual|auto&status=...` = current state; `GET /history` = full event log
  (found, auto_submitted, auto_manual_required, manual_applied, manual_unmarked...).

## Frontend
Run the server and open http://127.0.0.1:8000/ : upload a resume, set filters, search, select jobs, then
"I applied" (manual) or "Auto-apply". Tabs: Jobs, Applied, History. "Preview only" in the header is on by default;
untick it to really submit (you get a confirmation prompt). The page is a single file: `app/static/index.html`.
