import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import siteark as a

site = dict(a.SITES["lensbuyersguide"])
tmp = tempfile.mkdtemp(); mir = os.path.join(tmp, "mirror")
B = "http://lensbuyersguide.com"
def page(*b): return ("<html><body>" + "".join(b) + "</body></html>").encode()
lang = lambda l: '<a href="/ko/lens/show/Sigma/X1">ko</a><a href="/en/lens/show/Sigma/X1">en</a><a href="/hu/lens/show/Sigma/X1">hu</a>'
F = {
    "/en/lens/show/Sigma/X1": (page('<div style="text-align: center;"><!-- LBG side --><ins class="adsbygoogle" style="display:inline-block;width:300px;height:600px"></ins><script>(adsbygoogle = window.adsbygoogle || []).push({});</script></div>',
                                    '<script async src="//pagead2.googlesyndication.com/pagead/js/adsbygoogle.js"></script><p>marad</p>', lang("en"), '<img src="/img/logo.png"><img src="/gallery/1/1/a.jpg"><a href="/gallery/1/1/b.jpg">b</a>'), "text/html"),
    "/hu/lens/show/Sigma/X1": (page(lang("hu"), '<img src="/img/logo.png"><img src="/gallery/1/1/a.jpg">'), "text/html"),
    "/ko/lens/show/Sigma/X1": (page("koreai", '<img src="/img/logo.png">'), "text/html"),
    "/en/lens/show/Sigma/X2": (page('<img src="/img/logo.png"><img src="/gallery/2/1/z.jpg">'), "text/html"),
    "/en/lens/brand/Sigma": (page('<img src="/img/logo.png"><a href="/en/lens/show/Sigma/X1">X1</a><a href="/ko/lens/brand/Sigma">ko</a>'), "text/html"),
    "/ko/lens/brand/Sigma": (page("ko lista"), "text/html"),
    "/img/logo.png": (b"LOGO", "image/png"),
    "/gallery/1/1/a.jpg": (b"A", "image/jpeg"), "/gallery/1/1/b.jpg": (b"B", "image/jpeg"),
    "/gallery/1/2/c.jpg": (b"C", "image/jpeg"),        # nincs hivatkozva, de ugyanabban a galériában van
    "/gallery/2/1/z.jpg": (b"Z", "image/jpeg"),
}
db = a.DB(os.path.join(tmp, "s.sqlite"))
for path, (data, ct) in F.items():
    url = B + path; rel = a.local_path(url, ct)
    os.makedirs(os.path.dirname(os.path.join(mir, rel)), exist_ok=True)
    open(os.path.join(mir, rel), "wb").write(data)
    db.c.execute("INSERT INTO urls(url,kind,status,ctype,path) VALUES(?,?,?,?,?)", (url, "page" if ct == "text/html" else "asset", "done", ct, rel))
db.c.commit()
out = os.path.join(tmp, "out")
a.cmd_rewrite(site, db, a.Store(mir, None), tmp, out, jobs=1)
h = os.path.join(out, "lensbuyersguide.com")
d = os.path.join(h, "lens/Sigma/X1")
assert sorted(os.listdir(d)) == ["a.jpg", "b.jpg", "c.jpg", "en.html", "hu.html"], os.listdir(d)       # oldalak + a galéria összes képe
assert sorted(os.listdir(os.path.join(h, "lens/Sigma/X2"))) == ["en.html", "z.jpg"]
assert not os.path.exists(os.path.join(h, "ko")) and not os.path.exists(os.path.join(h, "en/lens/show"))   # a ko oldalak nincsenek, a régi hely üres
assert os.path.exists(os.path.join(h, "img/logo.png"))                                                  # az arculat közös
e = open(os.path.join(d, "en.html"), encoding="utf-8").read()
assert 'src="a.jpg"' in e and 'href="b.jpg"' in e and 'href="hu.html"' in e and 'href="en.html"' in e, e
assert "<span" in e and ">ko</span>" in e and 'href="/ko' not in e and "ko/lens" not in e, e         # a nem mentett nyelv: sima felirat
assert 'src="../../../img/logo.png"' in e, e
l = open(os.path.join(h, "en/lens/brand/Sigma.html"), encoding="utf-8").read()
assert 'href="../../../lens/Sigma/X1/en.html"' in l and ">ko</span>" in l, l
assert "adsbygoogle" not in e and "googlesyndication" not in e and "<ins" not in e and "<p>marad</p>" in e and "text-align" not in e, e   # a hirdetés és a doboza elmarad
un = open(os.path.join(tmp, "unresolved.txt"), encoding="utf-8").read()
assert "/ko/" not in un, un                                                                          # a kimaradó nyelv nem számít hibának
print("ok lbg units")
