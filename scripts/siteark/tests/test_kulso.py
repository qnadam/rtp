import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import siteark as a

site = dict(a.SITES["pixinfo"])
assert site.get("ext_dir") == "kulso"
tmp = tempfile.mkdtemp(); mir = os.path.join(tmp, "mirror")
F = {
    "https://pixinfo.com/cikkek/x/": (b'<html><head><link rel="stylesheet" href="https://fonts.googleapis.com/css?family=Open+Sans"></head><body><img src="http://fotozz.hu/r/a.jpg"></body></html>', "text/html"),
    "https://fonts.googleapis.com/css?family=Open+Sans": (b"@font-face{src:url(https://fonts.gstatic.com/s/o.woff2)}", "text/css"),
    "https://fonts.gstatic.com/s/o.woff2": (b"FONT", "font/woff2"),
    "http://fotozz.hu/r/a.jpg": (b"IMG", "image/jpeg"),
    "https://pixinfo.com/wp-content/uploads/2016/01/logo.png": (b"L", "image/png"),
}
db = a.DB(os.path.join(tmp, "s.sqlite"))
for url, (data, ct) in F.items():
    rel = a.local_path(url, ct)
    os.makedirs(os.path.dirname(os.path.join(mir, rel)), exist_ok=True)
    open(os.path.join(mir, rel), "wb").write(data)
    db.c.execute("INSERT INTO urls(url,kind,status,ctype,path) VALUES(?,?,?,?,?)", (url, "page" if ct == "text/html" else "asset", "done", ct, rel))
db.c.commit()
out = os.path.join(tmp, "out")
a.cmd_rewrite(site, db, a.Store(mir, None), tmp, out, jobs=1)
top = sorted(os.listdir(out))
assert "pixinfo.com" in top and not [t for t in top if t in ("fonts.googleapis.com", "fonts.gstatic.com", "fotozz.hu")], top
k = os.path.join(out, "pixinfo.com", "kulso")
assert sorted(os.listdir(k)) == ["fonts.googleapis.com", "fonts.gstatic.com", "fotozz.hu"], os.listdir(k)
assert os.path.exists(os.path.join(out, "pixinfo.com/wp-content/uploads/2016/01/logo.png"))
h = open(os.path.join(out, "pixinfo.com/cikkek/x/index.html"), encoding="utf-8").read()
assert "../../kulso/fonts.googleapis.com/" in h and "../../kulso/fotozz.hu/r/a.jpg" in h, h
css = [os.path.join(d, f) for d, _, fs in os.walk(os.path.join(k, "fonts.googleapis.com")) for f in fs]
c = open(css[0], encoding="utf-8").read()
assert "../fonts.gstatic.com/s/o.woff2" in c, c
print("ok")

# mintának megadott egység
out2 = os.path.join(tmp, "out2")
a.cmd_rewrite(site, db, a.Store(mir, None), tmp, out2, jobs=1, limit=1, sample_units=["https://pixinfo.com/cikkek/x/"])
assert os.path.exists(os.path.join(out2, "pixinfo.com/cikkek/x/index.html"))
print("ok2")
