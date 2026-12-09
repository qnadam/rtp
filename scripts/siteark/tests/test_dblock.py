"""Két folyamat/kapcsolat egyszerre írja az állapotadatbázist (crawl + docker exec ghost/sample): nem lehet zárolási hiba."""
import importlib.util, os, sys, tempfile, threading, time

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("a", os.path.join(here, "..", "siteark.py"))
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)

p = os.path.join(tempfile.mkdtemp(), "s.sqlite")
db1 = a.DB(p)
for i in range(50):
    db1.add(f"https://x/{i}", "page", "t")
db1.c.commit()
errs = []

def other():
    db2 = a.DB(p)                       # külön kapcsolat, mint a docker exec indította második folyamatban
    for i in range(50):
        try:
            db2.c.execute("UPDATE urls SET status='done' WHERE url=?", (f"https://x/{i}",))
            db2.c.commit()
            time.sleep(0.01)
        except Exception as e:
            errs.append(e)

t = threading.Thread(target=other)
t.start()
for i in range(50, 150):
    db1.add(f"https://x/{i}", "page", "t")
    db1.c.commit()
    time.sleep(0.005)
t.join()
assert not errs, errs[:2]
assert db1.c.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
n_done = db1.c.execute("SELECT COUNT(*) FROM urls WHERE status='done'").fetchone()[0]
assert n_done == 50, n_done
print("minden teszt rendben")
