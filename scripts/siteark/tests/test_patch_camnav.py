import os, sys, subprocess, tempfile
here = os.path.dirname(os.path.abspath(__file__))
script = os.path.join(here, "..", "patch_camnav.py")
t = tempfile.mkdtemp()
def w(rel, s):
    p = os.path.join(t, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w", encoding="utf-8").write(s)
fac = '<div class="pixinfo-facets"><div class="facetwp-facet facetwp-facet-brands" data-name="brands"></div><div class="facetwp-sort"></div></div>'
s = "pixinfo.com/fenykepezogepek/"
w(s + "index.html", "<html><head><title>Fényképezőgépek - Pixinfo.com</title></head><body>" + fac + "</body></html>")
w(s + "page/2/index.html", "<html><body>" + fac + "</body></html>")
w(s + "markak/canon/index.html", "<html><head><title>Canon - Oldal 1 a 5-ből - Pixinfo.com</title></head><body>" + fac + "</body></html>")
w(s + "markak/canon/page/8/index.html", "<html><body>" + fac + "</body></html>")
w(s + "markak/nikon/index.html", "<html><head><title>Nikon &amp; Co - Pixinfo.com</title></head><body></body></html>")
w(s + "markak/ures/x.html", "<p>nincs index</p>")
w(s + "kategoria/belepo-szintu/index.html", "<html><body></body></html>")
w(s + "kategoria/fenykepezogepek/index.html", "<html><body></body></html>")
w(s + "felbontasok/12/index.html", "<html><body></body></html>")
import json as _j
fj = {"preload_data": {"facets": {"brands": '<div class="facetwp-checkbox" data-value="canon"><span class="facetwp-display-value">Canon</span><span class="facetwp-counter">(544)</span></div><div class="facetwp-checkbox" data-value="nikon"><span class="facetwp-display-value">Nikon &amp; Co</span></div>', "categories": '<div class="facetwp-checkbox" data-value="belepo-szintu"><span class="facetwp-display-value">Belépő szintű</span></div>'}}}
open(os.path.join(t, "fp.html"), "w", encoding="utf-8").write("<script>\nwindow.FWP_JSON = " + _j.dumps(fj) + ";\n</script>")
r = subprocess.run([sys.executable, "-I", script, "--root", t, "--facets", os.path.join(t, "fp.html"), "--jobs", "2"], capture_output=True, text=True)
assert r.returncode == 0 and "javított oldal 4" in r.stdout and "szűrő-felirat: brands: 2" in r.stdout, r.stdout + r.stderr
a = open(os.path.join(t, s, "index.html"), encoding="utf-8").read()
assert 'href="markak/canon/index.html">Canon</a>' in a and 'href="markak/nikon/index.html">Nikon &amp; Co</a>' in a and 'href="kategoria/belepo-szintu/index.html">Belépő szintű</a>' in a, a
assert "ures" not in a and "pixinfo-facets" not in a and "felbontasok" not in a, a
d = open(os.path.join(t, s, "markak/canon/page/8/index.html"), encoding="utf-8").read()
assert 'href="../../../nikon/index.html">' in d and 'href="../../../../kategoria/belepo-szintu/index.html">' in d, d
assert '<a class="cur" href="../../index.html">Canon</a>' in d and '<a href="../../../nikon/index.html">' in d, d      # a lapozott oldalon is a Canon a kiemelt
assert a.count('class="cur"') == 1 and '<a class="cur" href="index.html">Összes</a>' in a, a                                                                                                       # a főoldalon nincs aktuális elem
assert 'Összes</a>' in a and 'href="index.html">Összes</a>' in a and "Fenykepezogepek" not in a, a              # az összes pont a gyökérre mutat, a kategóriák között nincs
assert a.index("Összes") < a.index("Kategóriák"), a                                                                          # a márkák sorában, a végén
assert '<a class="cur" href="../../index.html">Összes</a>' in open(os.path.join(t, s, "page/2/index.html"), encoding="utf-8").read()
r2 = subprocess.run([sys.executable, "-I", script, "--root", t, "--facets", os.path.join(t, "fp.html")], capture_output=True, text=True)
assert "javított oldal 0" in r2.stdout, r2.stdout
print("ok")
