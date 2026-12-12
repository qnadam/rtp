import os, sys, subprocess, tempfile
here = os.path.dirname(os.path.abspath(__file__))
script = os.path.join(here, "..", "patch_pager.py")
t = tempfile.mkdtemp()
def w(rel, s=""):
    p = os.path.join(t, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w", encoding="utf-8").write(s)
pager = ('<div class="page-nav"><a class="facetwp-page page" data-page="1"><i></i></a><a class="facetwp-page page" data-page="1">1</a>'
         '<span class="current">2</span><a class="facetwp-page page" data-page="3">3</a><a class="facetwp-page page" data-page="240">240</a></div>')
w("pixinfo.com/cikkek/index.html", pager.replace('current">2', 'current">1'))
w("pixinfo.com/cikkek/page/2/index.html", pager)
w("pixinfo.com/cikkek/page/3/index.html", "<p>3</p>")
r = subprocess.run([sys.executable, "-I", script, "--root", t, "--only", "pixinfo.com", "--jobs", "2"], capture_output=True, text=True)
assert r.returncode == 0, r.stderr
p2 = open(os.path.join(t, "pixinfo.com/cikkek/page/2/index.html")).read()
assert p2.count('href="../../index.html"') == 2 and 'href="../3/index.html"' in p2, p2         # 1. oldal = az alap; 240 nincs meg -> marad
assert 'data-page="240">' in p2 and 'data-page="240" href' not in p2, p2
r0 = open(os.path.join(t, "pixinfo.com/cikkek/index.html")).read()
assert 'href="page/3/index.html"' in r0, r0
r2 = subprocess.run([sys.executable, "-I", script, "--root", t, "--only", "pixinfo.com"], capture_output=True, text=True)
assert "javított fájl 0" in r2.stdout, r2.stdout
print("ok")
