import sqlite3
import re as _re
DB = "agent.db"
APPLIED = ("submitted", "needs_review", "manual_applied", "emailed")  # statuses that count as "already applied"
HIDDEN = APPLIED + ("rejected",)     


def _fp(company, title):
    n = lambda s: _re.sub(r"[^a-z0-9]+", "", (s or "").lower())
    return n(company) + "|" + n(title)

def hidden():
    q = ",".join("?" * len(HIDDEN))
    r = rows(f"SELECT a.job_id, j.company, j.title FROM applications a LEFT JOIN jobs j ON j.id=a.job_id WHERE a.status IN ({q})", HIDDEN)
    return {x["job_id"] for x in r}, {_fp(x["company"], x["title"]) for x in r if x["title"]}

def is_hidden(job, hidden_pair):
    ids, fps = hidden_pair
    return job["id"] in ids or _fp(job.get("company"), job.get("title")) in fps                                 # never shown in search / jobs lists

def conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS resumes(id INTEGER PRIMARY KEY, path TEXT, name TEXT, email TEXT,
            phone TEXT, profile TEXT);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, source TEXT, title TEXT, company TEXT,
            location TEXT, salary_min REAL, salary_max REAL, url TEXT, posted TEXT, description TEXT,
            score REAL, resume_id INTEGER, company_domain TEXT);
        CREATE TABLE IF NOT EXISTS applications(id INTEGER PRIMARY KEY, job_id TEXT, resume_id INTEGER,
            status TEXT, detail TEXT, applied_at TEXT DEFAULT CURRENT_TIMESTAMP, method TEXT,
            UNIQUE(job_id, resume_id));
        CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, job_id TEXT, resume_id INTEGER,
            event TEXT, detail TEXT, at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS contacts(id INTEGER PRIMARY KEY, domain TEXT, email TEXT, name TEXT,
            position TEXT, source TEXT, confidence INTEGER, UNIQUE(domain, email));
        CREATE TABLE IF NOT EXISTS lookups(domain TEXT PRIMARY KEY, at TEXT DEFAULT CURRENT_TIMESTAMP);
        """)
        for stmt in ("ALTER TABLE applications ADD COLUMN method TEXT",   # upgrade older DBs
                     "ALTER TABLE jobs ADD COLUMN company_domain TEXT"):
            try: c.execute(stmt)
            except sqlite3.OperationalError: pass

def rows(sql, args=()):
    with conn() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]

def log(job_id, resume_id, event, detail=""):
    with conn() as c:
        c.execute("INSERT INTO history(job_id,resume_id,event,detail) VALUES(?,?,?,?)",
                  (job_id, resume_id, event, detail))

def set_application(job_id, resume_id, status, detail, method):
    with conn() as c:
        c.execute("""INSERT INTO applications(job_id,resume_id,status,detail,method) VALUES(?,?,?,?,?)
                     ON CONFLICT(job_id,resume_id) DO UPDATE SET status=excluded.status,
                     detail=excluded.detail, method=excluded.method, applied_at=CURRENT_TIMESTAMP""",
                  (job_id, resume_id, status, detail, method))

def _ids(resume_id, statuses):
    q = ",".join("?" * len(statuses))
    return {r["job_id"] for r in rows(
        f"SELECT job_id FROM applications WHERE resume_id=? AND status IN ({q})", (resume_id, *statuses))}

def applied_ids(resume_id): return _ids(resume_id, APPLIED)
def hidden_ids(resume_id): return _ids(resume_id, HIDDEN)
