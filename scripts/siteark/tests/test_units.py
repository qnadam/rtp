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
db = a.DB(os.path.join(tmp, "s.sqlite"))
for path, (data, ct) in F.items():
    url = B + path
    rel = a.local_path(url, ct)
    os.makedirs(os.path.dirname(os.path.join(mir, rel)), exist_ok=True)
    open(os.path.join(mir, rel), "wb").write(data)
    db.c.execute("INSERT INTO urls(url,kind,status,ctype,path) VALUES(?,?,?,?,?)", (url, "page" if ct == "text/html" else "asset", "done", ct, rel))
db.c.commit()

assert a.unit_of(site, B + "/cikkek/x/2/") == ("cikkek/x", 2, None) and a.unit_of(site, B + "/cikkek/page/2/") is None and a.unit_of(site, B + "/cikkek/") is None
assert a.unit_of(site, B + "/hirek/2015/02/12/s/") == ("hirek/2015/02/12/s", 1, None) and a.unit_of(site, B + "/hirek/page/2/") is None and a.unit_of(site, B + "/termekek/x/") is None

out = os.path.join(tmp, "out")
a.cmd_rewrite(site, db, a.Store(mir, None), tmp, out, jobs=1)
d = os.path.join(out, "pixinfo.com/cikkek/teszt-x")
ls = sorted(os.listdir(d))
assert ls == ["2", "a.jpg", "b-300x200.jpg", "b.jpg", "c.jpg", "g1-150x150.jpg", "g1.jpg", "index.html"] or \
       sorted(x for x in ls if not x.endswith("_a.jpg")) == ["2", "a.jpg", "b-300x200.jpg", "b.jpg", "c.jpg", "g1-150x150.jpg", "g1.jpg", "index.html"] , ls
assert len([x for x in ls if x.endswith("_a.jpg")]) == 1, ls                  # a második a.jpg (más helyről) ütközés miatt előtagot kap
assert sorted(open(os.path.join(d, x), "rb").read() for x in ls if x.endswith("a.jpg")) == [b"A1", b"A2"]       # mindkét a.jpg megvan, egyik előtaggal
h = open(os.path.join(d, "index.html"), encoding="utf-8").read()
assert 'src="a.jpg"' in h or 'src="' in h and "_a.jpg" in h
assert 'href="b.jpg"' in h and "b-300x200.jpg 300w" in h, h
assert "../../wp-content/uploads/2016/shared.jpg" in h or "wp-content/uploads/2016/shared.jpg" in h          # a közös kép a helyén
assert os.path.exists(os.path.join(out, "pixinfo.com/wp-content/uploads/2016/shared.jpg"))
assert os.path.exists(os.path.join(out, "pixinfo.com/wp-content/uploads/news/2015/arva.jpg"))                # a hivatkozatlan a helyén
assert not os.path.exists(os.path.join(out, "pixinfo.com/wp-content/uploads/news/2015/a.jpg"))              # a mappába költözött
assert os.path.exists(os.path.join(out, "pixinfo.com/wp-content/themes/x/bg.png"))                         # az arculat közös
assert "g1.jpg" in h                                                                                         # a galéria képrácsa a mappa képeire mutat
p2 = open(os.path.join(d, "2/index.html"), encoding="utf-8").read()
assert 'src="../c.jpg"' in p2, p2
m = os.path.join(out, "pixinfo.com/cikkek/masik")
assert sorted(os.listdir(m)) == ["a.jpg", "index.html"] and open(os.path.join(m, "a.jpg"), "rb").read() == b"A3"
hr = os.path.join(out, "pixinfo.com/hirek/2015/02/12/egy-hir")
assert sorted(os.listdir(hr)) == ["h.jpg", "index.html"]
lst = open(os.path.join(out, "pixinfo.com/cimke/teszt/index.html"), encoding="utf-8").read()
import re
assert re.search(r'src="\.\./\.\./cikkek/teszt-x/(?:[0-9a-f]{6}_)?a\.jpg"', lst) and 'href="../../cikkek/teszt-x/index.html"' in lst, lst   # a listaoldal az új helyre mutat
print("ok units")

out2 = os.path.join(tmp, "out2")
a.cmd_rewrite(site, db, a.Store(mir, None), tmp, out2, jobs=1, limit=1)
assert os.path.exists(os.path.join(out2, "pixinfo.com/wp-content/themes/x/bg.png"))
n = sum(1 for r, _, fs in os.walk(out2) for f in fs if f == "index.html")
assert n <= 6, n                                                                                           # típusonként 1 egység (a lapozott részekkel)
print("ok units sample")
