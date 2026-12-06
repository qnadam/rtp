"""Csatolmány-azonosítók felderítése és a galéria-shortcode visszaállítása: python tests/test_attachments.py"""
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
args = argparse.Namespace(rps=500, workers=3, limit=0, max_id=6, min_id=0, stop_after=20)
a.cmd_attachments(site, db, args)
kinds = dict(db.c.execute("SELECT id,kind FROM att"))
assert kinds[1] == kinds[2] == kinds[3] == "file" and kinds[4] == "page" and kinds[5] == "none", kinds
st = dict(db.c.execute("SELECT url,src FROM urls"))
assert st["http://localhost:8765/wp-content/uploads/galleries/9/pic1.png"] == "attachment"
assert "http://localhost:8765/wp-content/uploads/galleries/9/pic1-150x150.png" in st      # bélyegkép is
assert st["http://localhost:8765/galeria/"] == "attachment"                               # ismeretlen oldal
n_att = db.c.execute("SELECT COUNT(*) FROM att").fetchone()[0]
a.cmd_attachments(site, db, args)                                                         # folytatás: nem kezdi elölről
assert db.c.execute("SELECT MIN(id) FROM att").fetchone()[0] == 1
assert db.c.execute("SELECT COUNT(*) FROM att").fetchone()[0] >= n_att

mirror = os.path.join(tmp, "m")
a._crawl(site, db, mirror, argparse.Namespace(rps=500, workers=3, limit=0), None)
for i in (1, 2, 3):                                  # a bélyegkép nem létezik a kamu szerveren? (png-t ad) -> done
    assert db.c.execute("SELECT status FROM urls WHERE url=?", (f"http://localhost:8765/wp-content/uploads/galleries/9/pic{i}.png",)).fetchone()[0] == "done"
store = a.Store(mirror, os.path.join(tmp, "packs"))
assert a.gallery_ids(site, db, store) == set(), "csak /galeriak/ alatti oldalból gyűjt"
db.c.execute("UPDATE urls SET url=REPLACE(url,'/galeria/','/galeriak/x/') WHERE url LIKE '%/galeria/'")
assert a.gallery_ids(site, db, store) == {9, 77}, a.gallery_ids(site, db, store)      # görbe idézőjellel is
db.c.execute("UPDATE urls SET url=REPLACE(url,'/galeriak/x/','/galeria/') WHERE url LIKE '%/galeriak/x/'")
outdir = os.path.join(tmp, "o")
a.cmd_rewrite(site, db, store, outdir)
html = open(os.path.join(outdir, "site", "localhost_8765", "galeria", "index.html"), encoding="utf-8").read()
assert html.count("siteark-gallery") == 1, html                 # a 9-es galéria kicserélve (görbe idézőjellel is)
assert "pic1.png" in html and "pic3.png" in html and 'loading="lazy"' in html
assert "[envira-gallery-dynamic id=\"77\"]" in html            # ismeretlen galéria érintetlen marad
print("minden teszt rendben")
srv.shutdown()
