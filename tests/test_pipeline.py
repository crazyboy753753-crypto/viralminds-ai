"""End-to-end pipeline test: seed -> ideas -> build real reel (ffmpeg) -> quality -> approval."""
import os, json, time, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DB = os.path.join(ROOT, "test_pipeline.db")
for f in (DB, DB + "-wal", DB + "-shm"):
    if os.path.exists(f):
        os.remove(f)
os.environ["SECRET_KEY"] = "test-secret"
os.environ["DATABASE_URL"] = "sqlite:///" + DB
os.environ["DEMO_MODE"] = "true"
os.environ["DISABLE_SCHEDULER"] = "1"

sys.path.insert(0, ROOT)
from backend.db import init_db, SessionLocal, User, Reel
from backend.security import hash_password
from backend.demo import seed_demo
from backend.engines import strategy, daily
from backend.providers.trends import demo_trends

init_db()
db = SessionLocal()
user = User(email="test@example.com", name="Test", password_hash=hash_password("secret123"))
db.add(user); db.commit()

print("1) seed demo:", seed_demo(db, user))
print("2) trends stored:", daily.store_trends(db, demo_trends()))
ideas = strategy.generate_ideas(db, user.id, n=3)
print("3) ideas:", [(i.topic[:40], i.score, i.generated_by) for i in ideas])
chosen = next(i for i in ideas if i.chosen)
reel = daily.create_reel_from_idea(db, user.id, chosen)
t0 = time.time()
res = daily.build_reel(db, reel)
print("4) BUILD OK in %.1fs" % (time.time() - t0), "| duration", res["duration_sec"], "| quality", res["quality"]["score"])
print("   checks:", [(c["name"], c["status"]) for c in res["quality"]["checks"]])
r = db.get(Reel, reel.id)
assert r.status == "ready" and os.path.exists(res["video_path"]) and os.path.exists(res["thumb_path"])
print("5) reel status:", r.status, "| content_hash:", r.content_hash[:12])
print("PIPELINE TEST PASSED")
