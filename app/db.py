import sqlite3
DB = "agent.db"
APPLIED = ("submitted", "needs_review", "manual_applied")  # statuses that count as "already applied"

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
            score REAL, resume_id INTEGER);
        CREATE TABLE IF NOT EXISTS applications(id INTEGER PRIMARY KEY, job_id TEXT, resume_id INTEGER,
            status TEXT, detail TEXT, applied_at TEXT DEFAULT CURRENT_TIMESTAMP, method TEXT,
            UNIQUE(job_id, resume_id));
        CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY, job_id TEXT, resume_id INTEGER,
            event TEXT, detail TEXT, at TEXT DEFAULT CURRENT_TIMESTAMP);
        """)
        try: c.execute("ALTER TABLE applications ADD COLUMN method TEXT")  # upgrade older DBs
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

def applied_ids(resume_id):
    q = ",".join("?" * len(APPLIED))
    return {r["job_id"] for r in rows(
        f"SELECT job_id FROM applications WHERE resume_id=? AND status IN ({q})", (resume_id, *APPLIED))}
