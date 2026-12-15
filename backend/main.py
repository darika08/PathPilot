from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pathlib import Path
import sqlite3, hashlib, secrets, json, re, os, threading
from ml import rank_careers
from contextlib import contextmanager, asynccontextmanager

try:
    import psycopg
    from psycopg.rows import dict_row
    INTEGRITY_ERRORS = (sqlite3.IntegrityError, psycopg.IntegrityError)
except ImportError:
    psycopg = None
    dict_row = None
    INTEGRITY_ERRORS = (sqlite3.IntegrityError,)

ROOT = Path(__file__).resolve().parent
CAREERS = json.loads((ROOT / "careers.json").read_text(encoding="utf-8"))
_INIT_LOCK = threading.Lock()
_INITIALIZED_TARGET: str | None = None


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return url


def _db_target() -> str:
    url = _database_url()
    if url:
        return f"pg:{url}"
    return f"sqlite:{os.environ.get('PATHPILOT_DB', str(ROOT / 'pathpilot.db'))}"


class _Conn:
    """Thin DB-API wrapper normalizing `?` placeholders across SQLite and PostgreSQL."""

    def __init__(self, raw, is_postgres: bool):
        self._raw = raw
        self._is_postgres = is_postgres

    def execute(self, sql: str, params=()):
        if self._is_postgres:
            sql = sql.replace("?", "%s")
        return self._raw.execute(sql, params)


@contextmanager
def _raw_conn():
    url = _database_url()
    if url:
        if psycopg is None:
            raise RuntimeError("PostgreSQL support requires psycopg[binary]. Install backend requirements.")
        kwargs = {"row_factory": dict_row, "connect_timeout": 10}
        if "sslmode=" not in url and "localhost" not in url and "127.0.0.1" not in url:
            kwargs["sslmode"] = "require"
        raw = psycopg.connect(url, **kwargs)
        is_postgres = True
    else:
        db_path = Path(os.environ.get("PATHPILOT_DB", str(ROOT / "pathpilot.db")))
        db_path.parent.mkdir(parents=True, exist_ok=True)
        raw = sqlite3.connect(db_path)
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA foreign_keys=ON")
        is_postgres = False
    try:
        yield _Conn(raw, is_postgres), is_postgres
        raw.commit()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()


@contextmanager
def conn():
    """Yield an initialized database connection wrapped in a transaction."""
    ensure_init()
    with _raw_conn() as (c, _):
        yield c


def init():
    """Create schema tables and seed catalog careers idempotently."""
    with _raw_conn() as (c, is_postgres):
        pk = "SERIAL PRIMARY KEY" if is_postgres else "INTEGER PRIMARY KEY"
        ts = "TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP" if is_postgres else "TEXT DEFAULT CURRENT_TIMESTAMP"
        ddl = [
            f"CREATE TABLE IF NOT EXISTS users(id {pk},email TEXT UNIQUE NOT NULL,password_hash TEXT NOT NULL,token TEXT)",
            "CREATE TABLE IF NOT EXISTS profiles(user_id INTEGER PRIMARY KEY REFERENCES users(id),name TEXT DEFAULT '',education TEXT DEFAULT '',goal TEXT DEFAULT '')",
            f"CREATE TABLE IF NOT EXISTS skills(id {pk},name TEXT UNIQUE NOT NULL)",
            "CREATE TABLE IF NOT EXISTS student_skills(user_id INTEGER REFERENCES users(id),skill_id INTEGER REFERENCES skills(id),PRIMARY KEY(user_id,skill_id))",
            "CREATE TABLE IF NOT EXISTS student_interests(user_id INTEGER REFERENCES users(id),interest TEXT,PRIMARY KEY(user_id,interest))",
            "CREATE TABLE IF NOT EXISTS career_paths(id TEXT PRIMARY KEY,title TEXT,category TEXT,description TEXT)",
            "CREATE TABLE IF NOT EXISTS career_skill_requirements(career_id TEXT REFERENCES career_paths(id),skill_id INTEGER REFERENCES skills(id),PRIMARY KEY(career_id,skill_id))",
            f"CREATE TABLE IF NOT EXISTS milestones(id {pk},user_id INTEGER REFERENCES users(id),career_id TEXT REFERENCES career_paths(id),title TEXT,stage TEXT,done INTEGER DEFAULT 0,UNIQUE(user_id,career_id,title))",
            f"CREATE TABLE IF NOT EXISTS analyses(id {pk},user_id INTEGER REFERENCES users(id),filename TEXT,summary TEXT,created {ts})",
            f"CREATE TABLE IF NOT EXISTS interview_sessions(id {pk},user_id INTEGER REFERENCES users(id),career_id TEXT REFERENCES career_paths(id),question TEXT,answer TEXT,feedback TEXT,created {ts})",
        ]
        for stmt in ddl:
            c.execute(stmt)
        for career in CAREERS:
            c.execute(
                "INSERT INTO career_paths(id,title,category,description) VALUES(?,?,?,?) ON CONFLICT (id) DO NOTHING",
                (career["id"], career["title"], career["category"], career["description"]),
            )
            for skill in career["skills"]:
                c.execute("INSERT INTO skills(name) VALUES(?) ON CONFLICT (name) DO NOTHING", (skill,))
                sid = c.execute("SELECT id FROM skills WHERE name=?", (skill,)).fetchone()["id"]
                c.execute(
                    "INSERT INTO career_skill_requirements(career_id,skill_id) VALUES(?,?) ON CONFLICT DO NOTHING",
                    (career["id"], sid),
                )


def ensure_init():
    """Initialize schema once per active database target in a thread-safe manner."""
    global _INITIALIZED_TARGET
    target = _db_target()
    if _INITIALIZED_TARGET == target:
        return
    with _INIT_LOCK:
        target = _db_target()
        if _INITIALIZED_TARGET == target:
            return
        init()
        _INITIALIZED_TARGET = target


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_init()
    yield


app = FastAPI(title="PathPilot API", version="1.0.0", lifespan=lifespan)
_cors_origins = [
    origin.strip().rstrip("/")
    for origin in os.environ.get("PATHPILOT_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if origin.strip()
]
app.add_middleware(CORSMiddleware, allow_origins=_cors_origins, allow_methods=["*"], allow_headers=["*"])
class Auth(BaseModel): email:str; password:str=Field(min_length=8)
class Profile(BaseModel): name:str=''; education:str=''; goal:str=''; skills:list[str]=[]; interests:list[str]=[]
class Interview(BaseModel): career_id:str; question:str; answer:str=Field(min_length=5)
def current(authorization:str|None=Header(default=None)):
 if not authorization: raise HTTPException(401,"Please sign in")
 token=authorization.removeprefix("Bearer ")
 with conn() as c: row=c.execute("SELECT id,email FROM users WHERE token=?",(token,)).fetchone()
 if not row: raise HTTPException(401,"Session expired. Sign in again.")
 return dict(row)
def passhash(p):
 salt=secrets.token_bytes(16)
 derived=hashlib.pbkdf2_hmac('sha256',p.encode(),salt,310000)
 return f"pbkdf2_sha256$310000${salt.hex()}${derived.hex()}"
def verify_password(p,stored):
 try:
  scheme,iterations,salt,expected=stored.split('$'); actual=hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(salt),int(iterations)).hex()
  return scheme=='pbkdf2_sha256' and secrets.compare_digest(actual,expected)
 except (ValueError,TypeError): return False
@app.get('/api/health')
def health(): return {"status":"ok"}
@app.post('/api/register')
def register(a:Auth):
 email=a.email.strip().lower()
 if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email): raise HTTPException(422,"Enter a valid email address")
 token=secrets.token_urlsafe(32)
 try:
  with conn() as c:
   user_id=c.execute("INSERT INTO users(email,password_hash,token) VALUES(?,?,?) RETURNING id",(email,passhash(a.password),token)).fetchone()["id"]
   c.execute("INSERT INTO profiles(user_id) VALUES(?)",(user_id,))
 except INTEGRITY_ERRORS: raise HTTPException(409,"An account with this email already exists")
 return {"token":token,"email":email}
@app.post('/api/login')
def login(a:Auth):
 with conn() as c:
  row=c.execute("SELECT * FROM users WHERE email=?",(a.email.strip().lower(),)).fetchone()
  if not row or not verify_password(a.password,row['password_hash']): raise HTTPException(401,"Email or password is incorrect")
  token=secrets.token_urlsafe(32); c.execute("UPDATE users SET token=? WHERE id=?",(token,row['id']))
 return {"token":token,"email":row['email']}
@app.post('/api/logout')
def logout(u=Depends(current)):
 with conn() as c: c.execute("UPDATE users SET token=NULL WHERE id=?",(u['id'],))
 return {"logged_out":True}
@app.get('/api/me')
def me(u=Depends(current)):
 with conn() as c:
  p=c.execute("SELECT * FROM profiles WHERE user_id=?",(u['id'],)).fetchone()
  skill_rows=c.execute("SELECT s.name FROM skills s JOIN student_skills ss ON ss.skill_id=s.id WHERE ss.user_id=? ORDER BY s.name",(u['id'],)).fetchall()
  interest_rows=c.execute("SELECT interest FROM student_interests WHERE user_id=? ORDER BY interest",(u['id'],)).fetchall()
 result=dict(p); result['skills']=[x['name'] for x in skill_rows]; result['interests']=[x['interest'] for x in interest_rows]; result['email']=u['email']; return result
@app.put('/api/profile')
def save_profile(p:Profile,u=Depends(current)):
 with conn() as c:
  c.execute("UPDATE profiles SET name=?,education=?,goal=? WHERE user_id=?",(p.name[:80],p.education[:120],p.goal[:120],u['id']))
  c.execute("DELETE FROM student_skills WHERE user_id=?",(u['id'],)); c.execute("DELETE FROM student_interests WHERE user_id=?",(u['id'],))
  for name in dict.fromkeys(s.strip() for s in p.skills if s.strip()):
   c.execute("INSERT INTO skills(name) VALUES(?) ON CONFLICT (name) DO NOTHING",(name,)); sid=c.execute("SELECT id FROM skills WHERE name=?",(name,)).fetchone()["id"]
   c.execute("INSERT INTO student_skills(user_id,skill_id) VALUES(?,?)",(u['id'],sid))
  for interest in dict.fromkeys(s.strip()[:80] for s in p.interests if s.strip()): c.execute("INSERT INTO student_interests(user_id,interest) VALUES(?,?)",(u['id'],interest))
 return {"saved":True}
@app.get('/api/careers')
def careers(): return CAREERS
def recommendations(skills, interests):
 return rank_careers(skills, interests)
@app.get('/api/recommendations')
def get_recommendations(u=Depends(current)):
 p=me(u)
 return recommendations(p['skills'],p['interests'])
@app.get('/api/dashboard')
def dashboard(u=Depends(current)):
 p=me(u); recs=recommendations(p['skills'],p['interests']); completion=sum(bool(p[x]) for x in ['name','education','goal','skills','interests'])
 with conn() as c:
  total=c.execute("SELECT COUNT(*) AS n FROM milestones WHERE user_id=?",(u['id'],)).fetchone()['n']; done=c.execute("SELECT COUNT(*) AS n FROM milestones WHERE user_id=? AND done=1",(u['id'],)).fetchone()['n']; acts=c.execute("SELECT filename,created FROM analyses WHERE user_id=? ORDER BY id DESC LIMIT 3",(u['id'],)).fetchall()
 return {"profile":p,"completion":completion*20,"recommendations":recs[:3],"milestones":{"done":done,"total":total},"activities":[dict(x) for x in acts]}
@app.get('/api/roadmap/{career_id}')
def roadmap(career_id:str,u=Depends(current)):
 career=next((x for x in CAREERS if x['id']==career_id),None)
 if not career: raise HTTPException(404,"Career not found")
 tasks=[('Explore',f"Learn {career['skills'][0]}"),('Build foundations',f"Learn {career['skills'][1]}"),('Build foundations',f"Learn {career['skills'][2]}"),('Practice',f"Learn {career['skills'][3]}"),('Practice',f"Learn {career['skills'][4]}"),('Showcase',career['projects'][0]),('Showcase',career['projects'][1])]; rows=[]
 with conn() as c:
  for stage,title in tasks:
   c.execute("INSERT INTO milestones(user_id,career_id,title,stage) VALUES(?,?,?,?) ON CONFLICT (user_id,career_id,title) DO NOTHING",(u['id'],career_id,title,stage))
  for row in c.execute("SELECT id,title,stage,done FROM milestones WHERE user_id=? AND career_id=? ORDER BY id",(u['id'],career_id)): rows.append(dict(row))
 return {"career":career,"milestones":rows}
@app.patch('/api/milestones/{mid}')
def toggle(mid:int,u=Depends(current)):
 with conn() as c:
  row=c.execute("SELECT done FROM milestones WHERE id=? AND user_id=?",(mid,u['id'])).fetchone()
  if not row: raise HTTPException(404,"Milestone not found")
  done=1-row['done']; c.execute("UPDATE milestones SET done=? WHERE id=?",(done,mid))
 return {"done":bool(done)}
@app.post('/api/resume')
async def resume(file:UploadFile=File(...),u=Depends(current)):
 if file.content_type!='application/pdf' or not file.filename.lower().endswith('.pdf'): raise HTTPException(415,"Upload a PDF file")
 data=await file.read(5_000_001)
 if len(data)>5_000_000: raise HTTPException(413,"PDF must be smaller than 5 MB")
 try:
  import pymupdf
  doc=pymupdf.open(stream=data,filetype='pdf'); text=' '.join(page.get_text() for page in doc)
 except ImportError: raise HTTPException(503,"PDF parsing needs PyMuPDF. Install backend requirements and restart.")
 except Exception: raise HTTPException(422,"This PDF could not be read")
 if not text.strip(): raise HTTPException(422,"No selectable text found. Try a text-based PDF.")
 found=[s for s in sorted({s for c in CAREERS for s in c['skills']},key=len,reverse=True) if re.search(r'(?<!\w)'+re.escape(s)+r'(?!\w)',text,re.I)]
 target=recommendations(found,[])[0]; report={"skills":found,"word_count":len(text.split()),"best_match":target['title'],"score":target['score'],"missing":target['missing']}
 with conn() as c: c.execute("INSERT INTO analyses(user_id,filename,summary) VALUES(?,?,?)",(u['id'],file.filename[:180],json.dumps(report)))
 return report
@app.post('/api/interview')
def interview(a:Interview,u=Depends(current)):
 career=next((x for x in CAREERS if x['id']==a.career_id),None)
 if not career or a.question not in career['questions']: raise HTTPException(422,"Choose a question from this career")
 words=len(a.answer.split()); terms=['because','for example','I ','we ']; points=sum(t.lower() in a.answer.lower() for t in terms)
 feedback=("Strong start: your answer includes useful detail. Add a concrete result or example." if words>=35 and points>=1 else "Add context, the action you took, and the result. Aim for a specific example in 3–5 sentences.")
 with conn() as c: c.execute("INSERT INTO interview_sessions(user_id,career_id,question,answer,feedback) VALUES(?,?,?,?,?)",(u['id'],a.career_id,a.question,a.answer,feedback))
 return {"feedback":feedback,"word_count":words,"tip":"Use a clear situation → action → result structure."}
