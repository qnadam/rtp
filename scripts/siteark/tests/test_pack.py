"""Csomagolt mód: ZIP-ek az SSD-n, nagy fájlként a megosztásra; olvasás és rewrite csomagból: python tests/test_pack.py"""
import os, sys, tempfile, threading, time, argparse, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ["NO_PROXY"] = "localhost,127.0.0.1"
import siteark as a, fake_server
from http.server import HTTPServer

tmp = tempfile.mkdtemp()
stage, mirror, packs = (os.path.join(tmp, d) for d in ("stage", "mirror", "packs"))
for d in (stage, mirror):
    os.makedirs(d)

def put(root, rel, data):
    p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(data)

# 1) stage -> egyetlen csomag
for i in range(50):
    put(stage, f"h/r/original/fotozz_{i}.jpg", os.urandom(1000))
    put(stage, f"h/fotot_megmutat__q_Foto_ID={i}.html", b"<html>" + b"x" * 500 + b"</html>")
sg = a.Stager(stage, mirror, limit_mb=10, every_min=999, jobs=2, pack_dir=packs)
sg.flush()
zs = sorted(os.listdir(packs)); assert zs == ["000001.zip"], zs
z = zipfile.ZipFile(os.path.join(packs, "000001.zip"))
assert len(z.namelist()) == 100 and "h/r/original/fotozz_3.jpg" in z.namelist()
assert z.getinfo("h/r/original/fotozz_3.jpg").compress_type == zipfile.ZIP_STORED           # jpg: nincs újratömörítés
assert z.getinfo("h/fotot_megmutat__q_Foto_ID=3.html").compress_type == zipfile.ZIP_DEFLATED
assert not [f for r, _, fs in os.walk(stage) for f in fs], "a stage kiürült"
assert not os.listdir(mirror), "a megosztáson nincs szétszórt fájl"

# 2) korábban szétszórt fájlok csomagolása; a későbbi csomag nyer
put(mirror, "h/regi/a.html", b"regi")
put(mirror, "h/fotot_megmutat__q_Foto_ID=3.html", b"<html>ujabb</html>")
sg = a.Stager(stage, mirror, limit_mb=10, every_min=999, pack_dir=packs)
sg.pack_loose()
assert sorted(os.listdir(packs)) == ["000001.zip", "000002.zip"]
assert not [f for r, _, fs in os.walk(mirror) for f in fs]
st = a.Store(mirror, packs)
assert st.read("h/regi/a.html") == b"regi" and st.read("h/fotot_megmutat__q_Foto_ID=3.html") == b"<html>ujabb</html>"
assert st.has("h/r/original/fotozz_7.jpg") and not st.has("nincs/ilyen")
dst = os.path.join(tmp, "x", "f.jpg"); os.makedirs(os.path.dirname(dst)); st.extract("h/r/original/fotozz_7.jpg", dst)
assert os.path.getsize(dst) == 1000

# 3) végigfutás kamu szerverrel csomagolt módban + rewrite a csomagokból
srv = HTTPServer(("localhost", 8765), fake_server.H)
threading.Thread(target=srv.serve_forever, daemon=True).start(); time.sleep(0.3)
site = dict(a.SITES["test"])
tmp2 = tempfile.mkdtemp()
stage2, mirror2, packs2 = (os.path.join(tmp2, d) for d in ("stage", "mirror", "packs"))
os.makedirs(stage2); os.makedirs(mirror2)
db = a.DB(os.path.join(tmp2, "s.sqlite"))
a.cmd_discover(site, db, tmp2, argparse.Namespace(rps=500))
sg = a.Stager(stage2, mirror2, limit_mb=10, every_min=999, pack_dir=packs2)
a.cmd_crawl(site, db, stage2, argparse.Namespace(rps=500, workers=3, limit=0), sg)
assert os.listdir(packs2) and not [f for r, _, fs in os.walk(mirror2) for f in fs]
store = a.Store(mirror2, packs2)
out = os.path.join(tmp2, "site")
a.cmd_rewrite(site, db, store, tmp2, out)
assert os.path.exists(os.path.join(out, "localhost_8765", "cikkek", "egy", "index.html"))
assert open(os.path.join(out, "localhost_8765", "cikkek", "egy", "index.html"), encoding="utf-8").read().count("href") >= 1
# párhuzamos átírás: ugyanaz a kimenet, mint egy folyamattal
out2 = os.path.join(tmp2, "site_par")
a.cmd_rewrite(site, db, a.Store(mirror2, packs2), tmp2, out2, jobs=2)
def _tree(root):
    return {os.path.relpath(os.path.join(r, f), root): open(os.path.join(r, f), "rb").read() for r, _, fs in os.walk(root) for f in fs}
assert _tree(out) == _tree(out2) and _tree(out)
# mappák szétosztása: kis határral minden hivatkozásnak a szétosztott útvonalra kell mutatnia
_old = a.build_layout.__defaults__
a.build_layout.__defaults__ = (2,)
out3 = os.path.join(tmp2, "site_shard")
a.cmd_rewrite(site, db, a.Store(mirror2, packs2), tmp2, out3, jobs=2)
a.build_layout.__defaults__ = _old
import json as _json
assert _json.load(open(os.path.join(out3, "_layout.json"))), "nincs szétosztott mappa"
t3 = _tree(out3)
assert len(t3) == len(_tree(out))              # ugyanannyi fájl, csak más mappákban
import re as _re
checked = 0
for rel_, data_ in t3.items():
    if rel_.endswith(".html"):
        for h_ in _re.findall(rb'href="([^"#:/][^"#:]*)"', data_):
            tgt_ = os.path.normpath(os.path.join(os.path.dirname(os.path.join(out3, rel_)), h_.decode()))
            if not h_.startswith(b"http") and os.path.exists(os.path.dirname(tgt_)):
                assert os.path.exists(tgt_), (rel_, h_)
                checked += 1
assert checked, "nem ellenőriztünk hivatkozást"
print("minden teszt rendben")
srv.shutdown()
