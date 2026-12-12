import os, sys, subprocess, tempfile, json, shutil
here = os.path.dirname(os.path.abspath(__file__))
bs = os.path.join(here, "..", "build_search.py"); ps = os.path.join(here, "..", "patch_search.py")
t = tempfile.mkdtemp()
site = os.path.join(t, "pixinfo.com")
def w(rel, s):
    p = os.path.join(site, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w", encoding="utf-8").write(s)
def mod(slug, title, date, au, ex, kind="11"):
    return ('<div class="td_module_%s td_module_wrap"><div class="td-module-thumb"><a href="../../2026/06/15/%s/index.html"><img alt="" class="entry-thumb" height="235" src="../../../wp-content/uploads/%s.jpg" width="324"></a></div>'
            '<div class="item-details"><h3 class="entry-title td-module-title"><a href="../../2026/06/15/%s/index.html" rel="bookmark">%s</a></h3><div class="td-module-meta-info">'
            '<span class="td-post-author-name"><a href="x">%s</a> <span>-</span></span><span class="td-post-date"><time datetime="%sT10:00:00+00:00">%s</time></span></div>'
            '<div class="td-excerpt">\n   %s\n  </div></div></div>' % (kind, slug, slug, slug, title, au, date, date, ex))
w("hirek/page/2/index.html", "<html><body>" + mod("nikon-z-9", "Nikon Z 9 teszt &amp; ár", "2026-06-15", "Birdie", "Az új Nikon <b>zászlóshajó</b> érkezik.") +
   mod("sony-a7", "Sony Alpha 7 – új", "2025-01-02", "Szerző", "Fényképezőgép árak") + mod("nep", "Népszerű sidebar", "2020-01-01", "x", "y", "10") + "</body></html>")
w("hirek/index.html", "<html><body>" + mod("nikon-z-9", "Nikon Z 9 teszt &amp; ár", "2026-06-15", "Birdie", "dupla") + "</body></html>")
w("cikkek/page/3/index.html", "<html><body>" + mod("objektiv", "Objektív-ajánló", "2024-05-05", "Birdie", "Őszi ÖSSZEÁLLÍTÁS") + "</body></html>")
w("cikkek/page/2/index.html", '<html><body><h1 class="entry-title td-page-title">\n   <span>Archívum</span>\n </h1><p>x</p></body></html>')
w("fenykepezogepek/markak/canon/index.html", '<html><body><h1 class="entry-title td-page-title"><span>Archívum</span></h1></body></html>')
w("index.html", "<html><body>f</body></html>")
r = subprocess.run([sys.executable, "-I", bs, "--root", t], capture_output=True, text=True)
assert r.returncode == 0 and "hirek: 2 bejegyzés" in r.stdout and "cikkek: 1 bejegyzés" in r.stdout, r.stdout + r.stderr
js = open(os.path.join(site, "kereso/index-data.js"), encoding="utf-8").read()
rows = json.loads(js[len("window.__PIXSEARCH="):].rstrip().rstrip(";"))
assert rows[0][0] == "hirek/2026/06/15/nikon-z-9/index.html" and rows[0][1] == "Nikon Z 9 teszt & ár" and rows[0][4] == "Az új Nikon zászlóshajó érkezik." and rows[0][5] == "wp-content/uploads/nikon-z-9.jpg", rows[0]
assert len(rows) == 3 and all("nep" not in x[0] for x in rows), rows                                   # az oldalsáv (module_10) kimarad, a duplikátum egyszer
assert os.path.isfile(os.path.join(site, "kereso.html")) and os.path.isfile(os.path.join(site, "kereso/kereso.js"))
r = subprocess.run([sys.executable, "-I", ps, "--root", t], capture_output=True, text=True)
assert r.returncode == 0 and "átírt cím 2" in r.stdout, r.stdout + r.stderr
c = open(os.path.join(site, "cikkek/page/2/index.html"), encoding="utf-8").read()
assert "<span>Cikkek</span>" in c and 'src="../../../kereso/kereso.js" defer></script></body>' in c, c
assert "<span>Fényképezőgépek</span>" in open(os.path.join(site, "fenykepezogepek/markak/canon/index.html"), encoding="utf-8").read()
assert 'src="kereso/kereso.js" defer' in open(os.path.join(site, "index.html"), encoding="utf-8").read()
r2 = subprocess.run([sys.executable, "-I", ps, "--root", t], capture_output=True, text=True)
assert "átírt cím 0, kereső-szkript beillesztve 0" in r2.stdout, r2.stdout
if shutil.which("node"):                                    # a keresőlogika futtatása Node-dal
    harness = ('const vm=require("vm"),fs=require("fs");const ctx={};ctx.window=ctx;vm.createContext(ctx);'
               'vm.runInContext(fs.readFileSync(%s,"utf8"),ctx);vm.runInContext(fs.readFileSync(%s,"utf8"),ctx);'
               'const P=ctx.PixSearch;P.prep(ctx.__PIXSEARCH);const out={a:P.search("ár nikon").map(d=>d[0]),b:P.search("objektiv").length,c:P.search("osszeallitas").length,d:P.search("nincs ilyen").length,e:P.search("zaszloshajo").length,f:P.search("2025").length};console.log(JSON.stringify(out));'
               % (json.dumps(os.path.join(site, "kereso/kereso.js")), json.dumps(os.path.join(site, "kereso/index-data.js"))))
    o = subprocess.run(["node", "-e", harness], capture_output=True, text=True)
    assert o.returncode == 0, o.stderr
    res = json.loads(o.stdout)
    assert res == {"a": ["hirek/2026/06/15/nikon-z-9/index.html"], "b": 1, "c": 1, "d": 0, "e": 1, "f": 1}, res
print("ok")
