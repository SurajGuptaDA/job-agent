import os, re, json, shutil, hashlib
from typing import Optional
from dotenv import load_dotenv
from fastapi.responses import FileResponse
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from pydantic import BaseModel
load_dotenv()
from . import db, resume as rp, matcher, applier, portals, emails, mailer
from .sources import search_all

app = FastAPI(title="Job Agent API")
db.init()
os.makedirs("uploads", exist_ok=True)

@app.get("/", include_in_schema=False)
def home():
    return FileResponse(os.path.join(os.path.dirname(__file__), "static", "index.html"))

@app.get("/resumes")
def list_resumes():
    return [{"id": r["id"], "name": r["name"], "email": r["email"],
             "skills": json.loads(r["profile"]).get("skills", []), "titles": json.loads(r["profile"]).get("titles", [])}
            for r in db.rows("SELECT * FROM resumes ORDER BY id")]

@app.post("/resume")
async def upload_resume(file: UploadFile = File(...), name: str = Form(...),
                        email: Optional[str] = Form(None), phone: Optional[str] = Form(None)):
    path = f"uploads/{file.filename}"
    with open(path, "wb") as f: shutil.copyfileobj(file.file, f)
    prof = rp.parse(path)
    with db.conn() as c:
        cur = c.execute("INSERT INTO resumes(path,name,email,phone,profile) VALUES(?,?,?,?,?)",
                        (path, name, email or prof["email"], phone or prof["phone"], json.dumps(prof)))
    return {"resume_id": cur.lastrowid, "skills": prof["skills"], "titles": prof["titles"]}

class SearchReq(BaseModel):
    resume_id: int
    query: Optional[str] = None          # overrides detected job title
    location: Optional[str] = None
    days_old: Optional[int] = 7
    min_salary: Optional[float] = None
    sources: Optional[list[str]] = None  # adzuna, remotive, ats
    min_score: float = 20
    limit: int = 30
    include_applied: bool = False  # show jobs you already applied to

def _resume(rid):
    r = db.rows("SELECT * FROM resumes WHERE id=?", (rid,))
    if not r: raise HTTPException(404, "resume not found")
    r = r[0]; r["profile"] = json.loads(r["profile"]); return r

@app.post("/search")
async def search(req: SearchReq):
    r = _resume(req.resume_id)
    query = req.query or (r["profile"]["titles"] or ["software engineer"])[0]
    jobs, errors = await search_all(query, req.location, req.days_old, req.min_salary, req.sources, req.limit)
    applied, kept, hidden = db.hidden(), [], 0
    for j in jobs:
        j["score"] = matcher.score(r["profile"], j)
        if j["score"] < req.min_score: continue
        if db.is_hidden(j, applied) and not req.include_applied:
            hidden += 1; continue
        is_new = not db.rows("SELECT 1 FROM jobs WHERE id=?", (j["id"],))
        with db.conn() as c:
            c.execute("""INSERT INTO jobs(id,source,title,company,location,salary_min,salary_max,url,posted,description,score,resume_id,company_domain)
                      VALUES(:id,:source,:title,:company,:location,:salary_min,:salary_max,:url,:posted,:description,:score,:rid,:company_domain)
                      ON CONFLICT(id) DO UPDATE SET source=excluded.source,title=excluded.title,company=excluded.company,
                      location=excluded.location,salary_min=excluded.salary_min,salary_max=excluded.salary_max,url=excluded.url,
                      posted=excluded.posted,description=excluded.description,score=excluded.score,resume_id=excluded.resume_id,
                      company_domain=COALESCE(excluded.company_domain,jobs.company_domain)""",
                      {"company_domain": None, **j, "rid": req.resume_id})
        if is_new: db.log(j["id"], req.resume_id, "found", f"{j['source']} score={j['score']}")
        j["already_applied"] = db.is_hidden(j, applied)
        j.pop("description", None); kept.append(j)
    return {"query": query, "count": len(kept), "hidden_already_applied": hidden, "errors": errors,
            "portal_links": portals.links(query, req.location, req.days_old),
            "jobs": sorted(kept, key=lambda x: -x["score"])}

@app.get("/portal-links")
def portal_links(query: str, location: Optional[str] = None, days_old: Optional[int] = None):
    """Ready-made filtered searches on LinkedIn, Indeed, Naukri and Foundit."""
    return portals.links(query, location, days_old)

@app.get("/jobs")
def list_jobs(resume_id: int, min_score: float = 0, source: Optional[str] = None, include_applied: bool = False):
    """Stored jobs with details + link, for manual applying. Applied jobs are hidden by default."""
    sql = "SELECT id,source,title,company,location,salary_min,salary_max,posted,score,url FROM jobs WHERE resume_id=? AND score>=?"
    args = [resume_id, min_score]
    if source: sql += " AND source=?"; args.append(source)
    out = db.rows(sql + " ORDER BY score DESC", tuple(args))
    applied = db.hidden()
    return [j for j in out if include_applied or not db.is_hidden(j, applied)]

class ApplyReq(BaseModel):
    resume_id: int
    job_ids: Optional[list[str]] = None   # omit to apply to all stored jobs >= min_score
    min_score: float = 40
    dry_run: bool = True                  # flip to false to really submit

@app.post("/apply")
async def apply(req: ApplyReq):
    r = _resume(req.resume_id)
    if req.job_ids:
        jobs = [j for i in req.job_ids for j in db.rows("SELECT * FROM jobs WHERE id=?", (i,))]
    else:
        jobs = db.rows("SELECT * FROM jobs WHERE resume_id=? AND score>=?", (req.resume_id, req.min_score))
    applied, results = db.hidden(), []
    for j in jobs:
        if db.is_hidden(j, applied): continue  # never double-apply (auto or manual)
        prev = db.rows("SELECT status FROM applications WHERE job_id=? AND resume_id=?", (j["id"], req.resume_id))
        status, detail = await applier.apply(j, r, req.dry_run)
        db.set_application(j["id"], req.resume_id, status, detail, "auto")
        if not prev or prev[0]["status"] != status:
            db.log(j["id"], req.resume_id, f"auto_{status}", detail)
        results.append({"job_id": j["id"], "title": j["title"], "company": j["company"],
                        "url": j["url"], "status": status, "detail": detail})
    return {"processed": len(results), "results": results}

class ManualReq(BaseModel):
    resume_id: int
    job_id: Optional[str] = None
    job_ids: Optional[list[str]] = None   # mark several at once
    # for a job found outside the API (e.g. via a portal link), give these instead of job_id:
    title: Optional[str] = None
    company: Optional[str] = None
    url: Optional[str] = None
    source: str = "manual"
    note: Optional[str] = None

@app.post("/applications/manual")
def mark_manual(req: ManualReq):
    """Record that YOU applied by hand. The job then stops appearing in /search and /jobs."""
    _resume(req.resume_id)
    ids = list(req.job_ids or []) + ([req.job_id] if req.job_id else [])
    if not ids:
        if not (req.url and req.title): raise HTTPException(422, "give job_id(s), or title + url")
        jid = "manual:" + hashlib.md5(req.url.encode()).hexdigest()[:12]
        with db.conn() as c:
            c.execute("INSERT OR IGNORE INTO jobs(id,source,title,company,url,resume_id) VALUES(?,?,?,?,?,?)",
                      (jid, req.source, req.title, req.company, req.url, req.resume_id))
        ids = [jid]
    missing = [i for i in ids if not db.rows("SELECT 1 FROM jobs WHERE id=?", (i,))]
    if missing: raise HTTPException(404, f"unknown job ids: {missing}")
    for i in ids:
        db.set_application(i, req.resume_id, "manual_applied", req.note or "", "manual")
        db.log(i, req.resume_id, "manual_applied", req.note or "")
    return {"marked": ids}

@app.delete("/applications/manual/{job_id}")
def unmark_manual(job_id: str, resume_id: int):
    """Undo a manual mark (job will show up in searches again)."""
    with db.conn() as c:
        n = c.execute("DELETE FROM applications WHERE job_id=? AND resume_id=? AND status='manual_applied'",
                      (job_id, resume_id)).rowcount
    if not n: raise HTTPException(404, "not marked as manually applied")
    db.log(job_id, resume_id, "manual_unmarked")
    return {"unmarked": job_id}

@app.get("/applications")
def applications(resume_id: Optional[int] = None, status: Optional[str] = None, method: Optional[str] = None):
    """Current state of every job you have touched. method: auto | manual."""
    sql = """SELECT a.job_id, a.status, a.method, a.detail, a.applied_at, j.title, j.company, j.source, j.url, j.score
             FROM applications a JOIN jobs j ON j.id=a.job_id WHERE 1=1"""
    args = []
    for col, v in (("a.resume_id", resume_id), ("a.status", status), ("a.method", method)):
        if v is not None: sql += f" AND {col}=?"; args.append(v)
    if status is None: sql += " AND a.status!='rejected'"   # rejected jobs have their own tab
    return db.rows(sql + " ORDER BY a.applied_at DESC", tuple(args))

@app.get("/history")
def history(resume_id: Optional[int] = None, job_id: Optional[str] = None,
            event: Optional[str] = None, limit: int = 200):
    """Full timeline: found, auto_* attempts, manual_applied, manual_unmarked."""
    sql = """SELECT h.at, h.event, h.detail, h.job_id, j.title, j.company, j.source, j.url
             FROM history h LEFT JOIN jobs j ON j.id=h.job_id WHERE 1=1"""
    args = []
    for col, v in (("h.resume_id", resume_id), ("h.job_id", job_id), ("h.event", event)):
        if v is not None: sql += f" AND {col}=?"; args.append(v)
    return db.rows(sql + " ORDER BY h.id DESC LIMIT ?", (*args, limit))


# ---------------- HR contacts + email ----------------
def _job(job_id):
    j = db.rows("SELECT * FROM jobs WHERE id=?", (job_id,))
    if not j: raise HTTPException(404, "job not found")
    return j[0]

@app.get("/contacts")
def job_contacts(job_id: str):
    """Emails written in the job post itself (suggestions only; you type the address you want to use)."""
    job = _job(job_id)
    return {"company": job["company"], "contacts": emails.from_text(job["description"])}

@app.get("/email-draft")
def email_draft(job_id: str, resume_id: int):
    r, job = _resume(resume_id), _job(job_id)
    skills = ", ".join(r["profile"]["skills"][:6])
    lines = [f"Hello,", "",
             f"I am writing to express my strong interest in the {job['title']} position at {job['company'] or 'your company'}" + ". With my background in data analysis, problem-solving, and leverage of data-driven insights, I am eager to contribute to your team's success.", ""]
    lines += [f"I have attached my resume for your review, which details my technical skills, experience, and relevant projects. I would welcome the opportunity to discuss how my qualifications align with the needs of {job['company'] or 'your company'}.", "",
              "Thank you for your time and consideration. I look forward to hearing from you.", "", "Best regards,", r["name"]]
    contact = " | ".join(x for x in [r["email"], r["phone"]] if x)
    if contact: lines.append(contact)
    return {"subject": f"Application for {job['title']} Position", "body": "\n".join(lines)}

EMAIL_OK = re.compile(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+")

class EmailReq(BaseModel):
    job_id: str
    resume_id: int
    to: str
    subject: str
    body: str
    dry_run: bool = True
    force: bool = False   # send even if this job was already emailed

@app.post("/email")
def send_email(req: EmailReq):
    """Email one HR contact with the resume attached. One recipient per call, daily cap in EMAIL_DAILY_LIMIT."""
    r, job = _resume(req.resume_id), _job(req.job_id)
    to = req.to.strip()
    if not EMAIL_OK.fullmatch(to): raise HTTPException(422, "Enter one valid email address.")
    if "\n" in req.subject or "\r" in req.subject: raise HTTPException(422, "Subject must be one line.")
    prev = db.rows("SELECT status FROM applications WHERE job_id=? AND resume_id=?", (req.job_id, req.resume_id))
    if prev and prev[0]["status"] == "emailed" and not req.force:
        raise HTTPException(409, "You already emailed HR for this job.")
    if req.dry_run:
        return {"sent": False, "preview": {"to": to, "subject": req.subject, "attachment": os.path.basename(r["path"])}}
    limit = int(os.getenv("EMAIL_DAILY_LIMIT", "20"))
    today = db.rows("SELECT COUNT(*) n FROM history WHERE event='emailed' AND date(at)=date('now')")[0]["n"]
    if today >= limit: raise HTTPException(429, f"Daily email limit of {limit} reached. Change EMAIL_DAILY_LIMIT in .env if needed.")
    ext = os.path.splitext(r["path"])[1]
    try:
        mailer.send(to, req.subject, req.body, r["path"], f"{r['name'].replace(' ', '_')}_Resume{ext}", r["name"], r["email"])
    except mailer.NotConfigured as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"Email failed: {e}")
    db.set_application(req.job_id, req.resume_id, "emailed", f"to {to}", "email")
    db.log(req.job_id, req.resume_id, "emailed", to)
    return {"sent": True, "to": to}

# ---------------- reject ----------------
class RejectReq(BaseModel):
    resume_id: int
    job_ids: list[str]
    reason: Optional[str] = None

@app.post("/jobs/reject")
def reject(req: RejectReq):
    """Not interested: hide these jobs from search and lists. Reversible from the Rejected tab."""
    _resume(req.resume_id)
    done = []
    for i in req.job_ids:
        if not db.rows("SELECT 1 FROM jobs WHERE id=?", (i,)): continue
        db.set_application(i, req.resume_id, "rejected", req.reason or "", "reject")
        db.log(i, req.resume_id, "rejected", req.reason or ""); done.append(i)
    return {"rejected": done}

class RestoreReq(BaseModel):
    resume_id: int
    job_id: str

@app.post("/jobs/restore")
def restore(req: RestoreReq):
    with db.conn() as c:
        n = c.execute("DELETE FROM applications WHERE job_id=? AND resume_id=? AND status='rejected'",
                      (req.job_id, req.resume_id)).rowcount
    if not n: raise HTTPException(404, "job is not rejected")
    db.log(req.job_id, req.resume_id, "restored")
    return {"restored": req.job_id}
