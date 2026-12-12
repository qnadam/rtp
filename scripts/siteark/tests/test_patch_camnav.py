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
w(s + "kategoria/tukros/index.html", "<html><head><title>Tükrös - Pixinfo.com</title></head><body></body></html>")
r = subprocess.run([sys.executable, "-I", script, "--root", t, "--jobs", "2"], capture_output=True, text=True)
assert r.returncode == 0 and "javított oldal 4" in r.stdout and "Márkák: 2" in r.stdout, r.stdout + r.stderr
a = open(os.path.join(t, s, "index.html"), encoding="utf-8").read()
assert 'href="markak/canon/index.html">Canon</a>' in a and 'href="markak/nikon/index.html">Nikon &amp; Co</a>' in a and 'href="kategoria/tukros/index.html">Tükrös</a>' in a, a
assert "ures" not in a and "pixinfo-facets" not in a, a
d = open(os.path.join(t, s, "markak/canon/page/8/index.html"), encoding="utf-8").read()
assert 'href="../../../nikon/index.html">' in d and 'href="../../../../kategoria/tukros/index.html">' in d, d
r2 = subprocess.run([sys.executable, "-I", script, "--root", t], capture_output=True, text=True)
assert "javított oldal 0" in r2.stdout, r2.stdout
print("ok")
