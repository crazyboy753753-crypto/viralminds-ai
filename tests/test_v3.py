"""v3 feature tests: profile, DNA, chat history, studio + render job, analytics, calendar, CSV."""
import os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
DB = os.path.join(ROOT, "test_v3.db")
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
    print(("PASS " if cond else "FAIL ") + name + ((" :: " + str(extra)) if extra and not cond else ""))
    assert cond, name

# auth + onboarding profile
r = c.post("/api/auth/register", json={"email": "v3@b.com", "password": "secret123", "name": "V3"})
check("register", r.status_code == 200, r.text)
r = c.get("/api/profile"); check("profile get", r.status_code == 200 and r.json()["onboarding_done"] is False, r.text)
r = c.put("/api/profile", json={"language": "hi", "niche": "cooking", "brand_name": "Chef", "default_duration": 30})
check("profile put", r.status_code == 200 and r.json()["niche"] == "cooking", r.text)
r = c.post("/api/profile/onboarding-complete"); check("onboarding complete", r.json()["profile"]["onboarding_done"] is True)

# demo data -> analytics + dna
r = c.post("/api/demo/seed"); check("demo seed", r.status_code == 200 and r.json()["seeded"], r.text)
r = c.get("/api/analytics/overview?days=30"); o = r.json()
check("analytics overview", r.status_code == 200 and o["has_data"] and o["totals"]["views"] > 0, r.text[:200])
check("analytics platforms", len(o["platforms"]) >= 2, o.get("platforms"))
r = c.get("/api/dna"); d = r.json()["dna"]
check("dna built", r.status_code == 200 and d["confidence"] > 0 and d["sample_size"] > 0, str(d)[:200])
check("dna evidence", len(d["evidence"]) >= 2)
r = c.put("/api/dna", json={"brand_voice": "warm and direct"}); check("dna edit", r.json()["dna"]["brand_voice"] == "warm and direct")
r = c.post("/api/dna/rebuild"); check("dna rebuild", r.status_code == 200)

# chat history
r = c.post("/api/chat", json={"text": "aaj kya trending hai?"}); check("chat send", r.status_code == 200 and r.json()["intent"] == "trends", r.text[:200])
r = c.get("/api/chat"); check("chat history persisted", len(r.json()["messages"]) >= 2, r.text[:200])
r = c.delete("/api/chat"); check("chat clear", r.status_code == 200)

# studio project + scenes + render job
r = c.post("/api/studio/projects", json={"topic": "passport photo tips", "duration": 20})
check("studio create", r.status_code == 200 and r.json()["project"]["scenes"], r.text[:200])
pid = r.json()["project"]["id"]
proj = r.json()["project"]
scenes = proj["scenes"]
scenes[0]["text"] = "Hook changed"
r = c.put(f"/api/studio/projects/{pid}/scenes", json={"scenes": scenes})
check("studio save scenes", r.status_code == 200 and r.json()["project"]["scenes"][0]["text"] == "Hook changed", r.text[:200])
r = c.post(f"/api/studio/projects/{pid}/hook"); check("studio hook", r.status_code == 200 and r.json()["variants"], r.text[:200])
r = c.post(f"/api/studio/projects/{pid}/duration", json={"seconds": 15})
check("studio duration", r.status_code == 200 and 12 <= r.json()["project"]["duration_sec"] <= 30, r.text[:200])
r = c.post(f"/api/studio/projects/{pid}/render"); check("studio render start", r.status_code == 200 and r.json()["job"]["status"] == "queued", r.text[:200])
job = None
for _ in range(60):
    time.sleep(1)
    r = c.get(f"/api/studio/projects/{pid}/job"); job = r.json()["job"]
    if job and job["status"] in ("completed", "failed"): break
check("studio render completed", job and job["status"] == "completed", str(job)[:200])
r = c.get(f"/api/studio/projects/{pid}"); check("studio video url", bool(r.json()["project"]["video_url"]))
check("studio quality", r.json()["project"]["quality"]["passed"] is True)

# calendar + csv
r = c.get("/api/calendar"); check("calendar", r.status_code == 200 and len(r.json()["items"]) >= 1, r.text[:200])
r = c.get("/api/reports/weekly.csv"); check("weekly csv", r.status_code == 200 and "metric" in r.text, r.text[:100])
r = c.post("/api/auth/change-password", json={"current_password": "secret123", "new_password": "newpass123"})
check("change password", r.status_code == 200, r.text)

print("ALL V3 TESTS PASSED")
