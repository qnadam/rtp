import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import siteark as a

site = dict(a.SITES["pixinfo"])
a.SITES["pixinfo"] = site
root = tempfile.mkdtemp()
data = os.path.join(root, "data"); tmp = os.path.join(data, "pixinfo")
os.makedirs(tmp)
B = "https://pixinfo.com"
# a fotozz testvér térképe (a saját normalizálása szerinti kulcsokkal)
os.makedirs(os.path.join(data, "fotozz"))
open(os.path.join(data, "fotozz", "urlmap.tsv"), "w", encoding="utf-8").write(
    "https://fotozz.hu/fotot_megmutat?Foto_ID=5\tfotozz.hu/foto/_000000/5.html\n"
    "https://fotozz.hu/r/thumbnail/fotozz_5.jpg\tfotozz.hu/foto/_000000/fotozz_5_th.jpg\n")
os.makedirs(os.path.join(data, "milc"))
open(os.path.join(data, "milc", "urlmap.tsv"), "w", encoding="utf-8").write("https://milc.hu/cikk/\tmilc.hu/cikk/index.html\n")
sb = a.load_siblings(site, tmp)
assert {s["canon"] for s, _ in sb} == {"fotozz.hu", "milc.hu"}, sb
assert a.sib_target(sb, "http://www.fotozz.hu/fotot_megmutat?Foto_ID=5&sz=1", "https://pixinfo.com/x/") == "fotozz.hu/foto/_000000/5.html"
assert a.sib_target(sb, "/kulso", "https://pixinfo.com/x/") is None and a.sib_target(sb, "https://fotozz.hu/nincs", None) is None

page = ('<html><body><article><p>Lásd <a href="https://fotozz.hu/fotot_megmutat?Foto_ID=5">fotó</a>, '
        '<img src="http://fotozz.hu/r/thumbnail/fotozz_5.jpg"> és <a href="https://milc.hu/cikk/#r">milc</a>, '
        '<a href="https://fotozz.hu/nincs/ilyen">hiányzó</a></p></article></body></html>').encode()
mir = os.path.join(tmp, "mirror")
db = a.DB(os.path.join(tmp, "s.sqlite"))
for url, ct, data_ in [(B + "/cikkek/c/", "text/html", page), ("http://fotozz.hu/r/thumbnail/fotozz_5.jpg", "image/jpeg", b"IMG"),
                       ("https://fotozz.hu/nincs/kep.jpg", "image/jpeg", b"IMG2")]:
    rel = a.local_path(url, ct)
    os.makedirs(os.path.dirname(os.path.join(mir, rel)), exist_ok=True)
    open(os.path.join(mir, rel), "wb").write(data_)
    db.c.execute("INSERT INTO urls(url,kind,status,ctype,path) VALUES(?,?,?,?,?)", (url, "page" if ct == "text/html" else "asset", "done", ct, rel))
db.c.commit()
out = os.path.join(data, "web")
a.cmd_rewrite(site, db, a.Store(mir, None), tmp, out, jobs=1)
h = open(os.path.join(out, "pixinfo.com/cikkek/c/index.html"), encoding="utf-8").read()
assert 'href="../../../fotozz.hu/foto/_000000/5.html"' in h, h
assert 'src="../../../fotozz.hu/foto/_000000/fotozz_5_th.jpg"' in h, h
assert 'href="../../../milc.hu/cikk/index.html#r"' in h, h
assert 'https://fotozz.hu/nincs/ilyen' in h                      # ami a testvéren nincs, marad
assert not os.path.exists(os.path.join(out, "pixinfo.com/kulso/fotozz.hu/r/thumbnail/fotozz_5.jpg"))   # nem másoljuk ide
assert os.path.exists(os.path.join(out, "pixinfo.com/kulso/fotozz.hu/nincs/kep.jpg"))                  # ami nincs a testvéren, megmarad
um = open(os.path.join(tmp, "urlmap.tsv"), encoding="utf-8").read()
assert B + "/cikkek/c/\tpixinfo.com/cikkek/c/index.html" in um, um
# csak térkép
os.remove(os.path.join(tmp, "urlmap.tsv"))
a.cmd_rewrite(site, db, a.Store(mir, None), tmp, os.path.join(data, "web2"), jobs=1, map_only=True)
assert os.path.exists(os.path.join(tmp, "urlmap.tsv")) and not os.path.exists(os.path.join(data, "web2"))
print("ok")
