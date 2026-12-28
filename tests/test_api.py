import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
DB = os.path.join(ROOT, "test_api.db")
for f in (DB, DB + "-wal", DB + "-shm"):
    if os.path.exists(f): os.remove(f)
os.environ["SECRET_KEY"] = "test-secret"
os.environ["DATABASE_URL"] = "sqlite:///" + DB
os.environ["DEMO_MODE"] = "true"
os.environ["DISABLE_SCHEDULER"] = "1"

from fastapi.testclient import TestClient
from backend.main import app
from backend.db import init_db
init_db()
c = TestClient(app)

def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + ((" :: "+str(extra)) if extra and not cond else ""))
    assert cond, name

r = c.post("/api/auth/register", json={"email":"a@b.com","password":"secret123","name":"A"})
check("register", r.status_code==200, r.text)
r = c.get("/api/auth/me"); check("me", r.status_code==200 and r.json()["email"]=="a@b.com", r.text)
r = c.get("/api/state"); check("state", r.status_code==200 and "capabilities" in r.json(), r.text[:200])
r = c.get("/api/accounts"); check("accounts empty", r.status_code==200 and r.json()["accounts"]==[], r.text)
r = c.post("/api/demo/seed"); check("demo seed", r.status_code==200 and r.json()["seeded"], r.text)
r = c.post("/api/trends/refresh"); check("trends refresh", r.status_code==200, r.text)
r = c.get("/api/trends"); check("trends list", r.status_code==200 and len(r.json()["trends"])>0, r.text[:200])
r = c.post("/api/ideas/generate"); check("ideas generate", r.status_code==200 and len(r.json()["ideas"])==5, r.text[:200])
ideas = r.json()["ideas"]; check("idea chosen", any(i["chosen"] for i in ideas))
r = c.post("/api/hooks/generate", json={"topic":"horror story"}); check("hooks", r.status_code==200 and len(r.json()["hooks"])==5, r.text[:200])
r = c.get("/api/videos"); check("videos list", r.status_code==200 and len(r.json()["videos"])>0, r.text[:200])
vid = r.json()["videos"][0]["id"]
r = c.post(f"/api/viral/analyze/{vid}"); check("viral analyze", r.status_code==200 and "scores" in r.json()["report"], r.text[:200])
rep = r.json()["report"]; check("report has evidence+hypotheses", bool(rep["evidence"]) and bool(rep["hypotheses"]))
r = c.get("/api/viral/dna"); check("viral dna", r.status_code==200, r.text[:100])
r = c.get("/api/reports/weekly"); check("weekly report", r.status_code==200 and "total_views" in r.json(), r.text[:100])
r = c.post("/api/voice/command", json={"text":"aaj Instagram par kya trending hai"}); check("voice trends", r.status_code==200 and r.json()["intent"]=="trends", r.text[:200])
r = c.post("/api/voice/command", json={"text":"aaj ki reel upload kar do"}); check("voice publish blocked", r.status_code==200 and r.json()["intent"]=="publish" and r.json()["data"].get("blocked"), r.text[:200])
r = c.post("/api/voice/command", json={"text":"mujhe pichle 30 din ki growth batao"}); check("voice growth", r.status_code==200 and r.json()["intent"]=="growth_report", r.text[:200])
r = c.get("/api/reels"); check("reels list", r.status_code==200, r.text[:200])
# build a reel via API
r = c.post("/api/reels/build", json={}); check("reels build", r.status_code==200 and r.json()["reel"]["status"]=="ready", r.text[:300])
reel = r.json()["reel"]
check("reel has video_url", bool(reel["video_url"]))
r = c.post(f"/api/reels/{reel['id']}/approve", json={"platforms":["youtube"],"content_hash":"WRONG","note":""})
check("stale hash rejected", r.status_code==400, r.text[:200])
r = c.post(f"/api/reels/{reel['id']}/edit", json={"caption":"new caption"})
check("edit resets approval", r.status_code==200 and r.json()["reel"]["content_hash"]!=reel["content_hash"], r.text[:200])
r = c.post(f"/api/reels/{reel['id']}/reject", json={"note":"no"}); check("reject", r.status_code==200, r.text[:200])
r = c.get("/api/version"); check("version", r.status_code==200, r.text)
r = c.get("/"); check("frontend served", r.status_code==200 and "VIRALMIND" in r.text, r.text[:100])
r = c.get("/app.js"); check("app.js served", r.status_code==200, str(r.status_code))
print("ALL API TESTS PASSED")
