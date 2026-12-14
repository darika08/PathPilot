from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pathlib import Path
import sqlite3, hashlib, secrets, json, re, os
from ml import rank_careers
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("PATHPILOT_DB", str(ROOT / "pathpilot.db")))
DB.parent.mkdir(parents=True, exist_ok=True)
CAREERS = json.loads((ROOT / "careers.json").read_text(encoding="utf-8"))
app=FastAPI(title="PathPilot API",version="1.0.0")
app.add_middleware(CORSMiddleware,allow_origins=os.environ.get("PATHPILOT_CORS_ORIGINS","http://localhost:5173,http://127.0.0.1:5173").split(","),allow_methods=["*"],allow_headers=["*"])
@contextmanager
def conn():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; c.execute("PRAGMA foreign_keys=ON")
 try:
  yield c; c.commit()
 except Exception:
  c.rollback(); raise
 finally: c.close()
def init():
 with conn() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE NOT NULL,password_hash TEXT NOT NULL,token TEXT);
  CREATE TABLE IF NOT EXISTS profiles(user_id INTEGER PRIMARY KEY REFERENCES users(id),name TEXT DEFAULT '',education TEXT DEFAULT '',goal TEXT DEFAULT '');
  CREATE TABLE IF NOT EXISTS skills(id INTEGER PRIMARY KEY,name TEXT UNIQUE NOT NULL);
  CREATE TABLE IF NOT EXISTS student_skills(user_id INTEGER REFERENCES users(id),skill_id INTEGER REFERENCES skills(id),PRIMARY KEY(user_id,skill_id));
  CREATE TABLE IF NOT EXISTS student_interests(user_id INTEGER REFERENCES users(id),interest TEXT,PRIMARY KEY(user_id,interest));
  CREATE TABLE IF NOT EXISTS career_paths(id TEXT PRIMARY KEY,title TEXT,category TEXT,description TEXT);
  CREATE TABLE IF NOT EXISTS career_skill_requirements(career_id TEXT REFERENCES career_paths(id),skill_id INTEGER REFERENCES skills(id),PRIMARY KEY(career_id,skill_id));
  CREATE TABLE IF NOT EXISTS milestones(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),career_id TEXT REFERENCES career_paths(id),title TEXT,stage TEXT,done INTEGER DEFAULT 0,UNIQUE(user_id,career_id,title));
  CREATE TABLE IF NOT EXISTS analyses(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),filename TEXT,summary TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
  CREATE TABLE IF NOT EXISTS interview_sessions(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),career_id TEXT REFERENCES career_paths(id),question TEXT,answer TEXT,feedback TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);''')
  for career in CAREERS:
   c.execute("INSERT OR IGNORE INTO career_paths(id,title,category,description) VALUES(?,?,?,?)",(career['id'],career['title'],career['category'],career['description']))
   for skill in career['skills']:
    c.execute("INSERT OR IGNORE INTO skills(name) VALUES(?)",(skill,)); sid=c.execute("SELECT id FROM skills WHERE name=?",(skill,)).fetchone()[0]
    c.execute("INSERT OR IGNORE INTO career_skill_requirements(career_id,skill_id) VALUES(?,?)",(career['id'],sid))
init()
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
  with conn() as c: cur=c.execute("INSERT INTO users(email,password_hash,token) VALUES(?,?,?)",(email,passhash(a.password),token)); c.execute("INSERT INTO profiles(user_id) VALUES(?)",(cur.lastrowid,))
 except sqlite3.IntegrityError: raise HTTPException(409,"An account with this email already exists")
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
   c.execute("INSERT OR IGNORE INTO skills(name) VALUES(?)",(name,)); sid=c.execute("SELECT id FROM skills WHERE name=?",(name,)).fetchone()[0]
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
  total=c.execute("SELECT COUNT(*) n FROM milestones WHERE user_id=?",(u['id'],)).fetchone()['n']; done=c.execute("SELECT COUNT(*) n FROM milestones WHERE user_id=? AND done=1",(u['id'],)).fetchone()['n']; acts=c.execute("SELECT filename,created FROM analyses WHERE user_id=? ORDER BY id DESC LIMIT 3",(u['id'],)).fetchall()
 return {"profile":p,"completion":completion*20,"recommendations":recs[:3],"milestones":{"done":done,"total":total},"activities":[dict(x) for x in acts]}
@app.get('/api/roadmap/{career_id}')
def roadmap(career_id:str,u=Depends(current)):
 career=next((x for x in CAREERS if x['id']==career_id),None)
 if not career: raise HTTPException(404,"Career not found")
 tasks=[('Explore',f"Learn {career['skills'][0]}"),('Build foundations',f"Learn {career['skills'][1]}"),('Build foundations',f"Learn {career['skills'][2]}"),('Practice',f"Learn {career['skills'][3]}"),('Practice',f"Learn {career['skills'][4]}"),('Showcase',career['projects'][0]),('Showcase',career['projects'][1])]; rows=[]
 with conn() as c:
  for stage,title in tasks:
   c.execute("INSERT OR IGNORE INTO milestones(user_id,career_id,title,stage) VALUES(?,?,?,?)",(u['id'],career_id,title,stage))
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
