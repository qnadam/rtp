"""Átirányítási hurok és külső hostok visszatétele (helyi kamu-szerverrel): python tests/test_redirects.py"""
import os, sys, tempfile, threading, time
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
u = "http://localhost:8765/loop"
db.add(u, "page", "t")
t0 = time.time()
res = a.fetch(a.Limiter(50), u)
assert res.get("permanent"), res
assert time.time() - t0 < 5, "nem szabad újrapróbálkoznia"
a.handle(site, db, os.path.join(tmp, "m"), res)
assert db.c.execute("SELECT status FROM urls WHERE url=?", (u,)).fetchone()[0] == "gone"

# külső host visszatétele
db.add("https://tar.hu/img/x.jpg", "asset", "ref", None, "external")
db.add("https://ads.example.com/b.gif", "asset", "ref", None, "external")
site["asset_hosts"] = {"tar.hu"}
a.promote_external(site, db)
st = dict(db.c.execute("SELECT url,status FROM urls"))
assert st["https://tar.hu/img/x.jpg"] == "pending" and st["https://ads.example.com/b.gif"] == "external"
print("minden teszt rendben")
srv.shutdown()
