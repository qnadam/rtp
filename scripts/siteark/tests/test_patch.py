import os, sys, json, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import siteark as a

site = dict(a.SITES["pixinfo"])
tmp = tempfile.mkdtemp(); mir = os.path.join(tmp, "mirror")
B = "https://pixinfo.com"
U = "/wp-content/uploads"
def page(*body): return ("<html><body>" + "".join(body) + "</body></html>").encode()
F = {  # url -> (adat, ctype)
    "/cikkek/teszt-x/": (page('<img src="%s/news/2015/a.jpg">' % U, '<a href="%s/news/2015/b.jpg"><img srcset="%s/news/2015/b-300x200.jpg 300w, %s/news/2015/b.jpg 600w"></a>' % (U, U, U),
                              '<img src="%s/articles/a.jpg">' % U, '<img src="%s/2016/shared.jpg">' % U, '<link href="/wp-content/themes/x/style.css">',
                              '[envira-gallery-dynamic id="7"]', '<a href="/cikkek/teszt-x/2/">tovább</a>'), "text/html"),
    "/cikkek/teszt-x/2/": (page('<img src="%s/news/2015/c.jpg">' % U), "text/html"),
    "/cikkek/masik/": (page('<img src="%s/2016/shared.jpg">' % U, '<img src="%s/news/2016/a.jpg">' % U), "text/html"),
    "/hirek/2015/02/12/egy-hir/": (page('<img src="%s/news/2015/h.jpg">' % U), "text/html"),
    "/cimke/teszt/": (page('<img src="%s/news/2015/a.jpg">' % U, '<a href="/cikkek/teszt-x/">cikk</a>'), "text/html"),
    "/cikkek/page/2/": (page("lista"), "text/html"),
    "/wp-content/themes/x/style.css": (b"body{background:url(bg.png)}", "text/css"),
    "/wp-content/themes/x/bg.png": (b"BG", "image/png"),
}
for n, d in [("news/2015/a.jpg", b"A1"), ("articles/a.jpg", b"A2"), ("news/2016/a.jpg", b"A3"), ("news/2015/b.jpg", b"B"), ("news/2015/b-300x200.jpg", b"Bs"),
             ("news/2015/c.jpg", b"C"), ("news/2015/h.jpg", b"H"), ("2016/shared.jpg", b"S"), ("news/2015/arva.jpg", b"ORPHAN"),
             ("galleries/7/g1.jpg", b"G1"), ("galleries/7/g1-150x150.jpg", b"G1t")]:
    F[U + "/" + n] = (d, "image/jpeg")
packs = os.path.join(tmp, "packs"); os.makedirs(packs)
LATE = "news/2015/h.jpg"
db = a.DB(os.path.join(tmp, "s.sqlite"))
for path, (data, ct) in F.items():
    url = B + path
    rel = a.local_path(url, ct)
    if not path.endswith(LATE):          # a késői fájl a DB-ben done, de a tárban még nincs
        os.makedirs(os.path.dirname(os.path.join(mir, rel)), exist_ok=True)
        open(os.path.join(mir, rel), "wb").write(data)
    db.c.execute("INSERT INTO urls(url,kind,status,ctype,path) VALUES(?,?,?,?,?)", (url, "page" if ct == "text/html" else "asset", "done", ct, rel))
db.c.commit()

assert a.unit_of(site, B + "/cikkek/x/2/") == ("cikkek/x", 2, None) and a.unit_of(site, B + "/cikkek/page/2/") is None and a.unit_of(site, B + "/cikkek/") is None
assert a.unit_of(site, B + "/hirek/2015/02/12/s/") == ("hirek/2015/02/12/s", 1, None) and a.unit_of(site, B + "/hirek/page/2/") is None and a.unit_of(site, B + "/termekek/x/") is None


import zipfile
out = os.path.join(tmp, "out")
a.cmd_rewrite(site, db, a.Store(mir, packs), tmp, out, jobs=1)
hr = os.path.join(out, "pixinfo.com/hirek/2015/02/12/egy-hir")
assert not os.path.exists(os.path.join(hr, "h.jpg"))
# a hiányzó fájl utólag megérkezik egy új zipben
rel = a.local_path(B + "/wp-content/uploads/" + LATE, "image/jpeg")
with zipfile.ZipFile(os.path.join(packs, "000002.zip"), "w") as z:
    z.writestr(rel, b"H")
db.c.execute("UPDATE urls SET referrer=? WHERE url=?", (B + "/hirek/2015/02/12/egy-hir/", B + "/wp-content/uploads/" + LATE)); db.c.commit()
idx_t = os.path.getmtime(os.path.join(out, "pixinfo.com/cikkek/masik/index.html"))
a.cmd_rewrite(site, db, a.Store(mir, packs), tmp, out, jobs=1, patch=["000002.zip"])
assert open(os.path.join(hr, "h.jpg"), "rb").read() == b"H"
assert os.path.exists(os.path.join(tmp, "unresolved_javitas.txt"))
assert os.path.getmtime(os.path.join(out, "pixinfo.com/cikkek/masik/index.html")) == idx_t       # az érintetlen oldalt nem írta újra
print("ok")
