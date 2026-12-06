"""Méretkorlát: a nagy fájlok csak listába kerülnek, külön körben tölthetők le: python tests/test_big.py"""
import os, sys, tempfile, threading, time, argparse
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ["NO_PROXY"] = "localhost,127.0.0.1"
import siteark as a, fake_server
from http.server import HTTPServer

srv = HTTPServer(("localhost", 8765), fake_server.H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(0.3)
site = dict(a.SITES["test"])
tmp = tempfile.mkdtemp()
db = a.DB(os.path.join(tmp, "s.sqlite"))
U = "http://localhost:8765/wp-content/uploads/"
for n in ("big-cl.png", "big-nocl.png", "kicsi.png"):
    db.add(U + n, "asset", "t")
mirror = os.path.join(tmp, "m")
ns = argparse.Namespace(rps=500, workers=2, limit=0, max_mb=1000 / 1048576, big=False)     # ~1000 bájt a korlát
a.cmd_crawl(site, db, mirror, ns, None)
st = {u.rsplit("/", 1)[1]: (s, b) for u, s, b in db.c.execute("SELECT url,status,bytes FROM urls")}
assert st["kicsi.png"][0] == "done", st
assert st["big-cl.png"] == ("big", 5000), st                    # Content-Length alapján, a törzs letöltése nélkül
assert st["big-nocl.png"][0] == "big", st                       # Content-Length nélkül menet közben derül ki
assert not os.path.exists(os.path.join(mirror, "localhost_8765", "wp-content", "uploads", "big-cl.png"))
a.cmd_big(site, db, tmp, argparse.Namespace(max_mb=1000 / 1048576, big=False))
lst = open(os.path.join(tmp, "big.txt"), encoding="utf-8").read()
assert "big-cl.png" in lst and "big-nocl.png" in lst and "kicsi" not in lst, lst
# külön kör: korlát nélkül
a.cmd_crawl(site, db, mirror, argparse.Namespace(rps=500, workers=2, limit=0, max_mb=None, big=True), None)
st = {u.rsplit("/", 1)[1]: s for u, s in db.c.execute("SELECT url,status FROM urls")}
assert st["big-cl.png"] == st["big-nocl.png"] == "done", st
assert os.path.getsize(os.path.join(mirror, "localhost_8765", "wp-content", "uploads", "big-cl.png")) == 5000
# korlát nélküli (0) beállítás
assert a.size_limit({"max_mb": 3}, argparse.Namespace(max_mb=0, big=False)) is None
assert a.size_limit({"max_mb": 3}, argparse.Namespace(max_mb=None, big=False)) == 3 * 1048576
print("minden teszt rendben")
srv.shutdown()
