import os, sys, subprocess, tempfile
here = os.path.dirname(os.path.abspath(__file__))
script = os.path.join(here, "..", "relocate.py")
t = tempfile.mkdtemp(); root = os.path.join(t, "web")
def w(rel, txt):
    p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w", encoding="utf-8").write(txt)
w("fotozz.hu/index.html", '<a href="_32/a.html">a</a> <a href="foto/_0/1.html">f</a> <img src="r/k.jpg">')
w("fotozz.hu/_32/a.html", '<a href="b.html">b</a> <a href="../_5f/c.html?x=1&amp;y=2#h">c</a> <a href="../foto/_0/1.html">f</a> <img src="../r/k.jpg" srcset="../r/k.jpg 1x, ../r/k2.jpg 2x"> <a href="../">gyökér</a> <a href="https://x.hu/_32/q">ext</a>')
w("fotozz.hu/_32/b.html", "b")
w("fotozz.hu/_5f/c.html", '<link href="../s.css"><a href="../_32/a.html">a</a>')
w("fotozz.hu/foto/_0/1.html", '<a href="../../_32/a.html">a</a> <a href="../../index.html">i</a>')
w("fotozz.hu/s.css", "a{background:url(_32/a.html)} b{background:url(r/k.jpg)}")
w("fotozz.hu/r/k.jpg", "IMG")
w("pixinfo.com/x/index.html", '<a href="../../fotozz.hu/_32/a.html#f">fotozz</a> <a href="../y/">y</a>')
w("pixinfo.com/y/index.html", "y")
um = os.path.join(t, "urlmap.tsv")
open(um, "w").write("https://fotozz.hu/a\tfotozz.hu/_32/a.html\nhttps://fotozz.hu/\tfotozz.hu/index.html\n")
cmd = [sys.executable, "-I", script, "--root", root, "--site", "fotozz.hu", "--urlmap", um, "--jobs", "2"]
r = subprocess.run(cmd + ["--dry"], capture_output=True, text=True); assert r.returncode == 0, r.stderr
assert os.path.exists(os.path.join(root, "fotozz.hu/_32/a.html")), "a próba nem írhat"
r = subprocess.run(cmd, capture_output=True, text=True); assert r.returncode == 0, r.stderr + r.stdout
R = lambda p: open(os.path.join(root, p), encoding="utf-8").read()
assert not os.path.exists(os.path.join(root, "fotozz.hu/_32")) and not os.path.exists(os.path.join(root, "fotozz.hu/_5f"))
assert 'href="html/_32/a.html"' in R("fotozz.hu/index.html") and 'href="foto/_0/1.html"' in R("fotozz.hu/index.html")
a = R("fotozz.hu/html/_32/a.html")
assert 'href="b.html"' in a and 'href="../_5f/c.html?x=1&amp;y=2#h"' in a, a                  # a mappán belüliek változatlanok
assert 'href="../../foto/_0/1.html"' in a and 'src="../../r/k.jpg"' in a and 'srcset="../../r/k.jpg 1x, ../../r/k2.jpg 2x"' in a, a
assert 'href="../../"' in a and 'https://x.hu/_32/q' in a, a
c = R("fotozz.hu/html/_5f/c.html")
assert 'href="../../s.css"' in c and 'href="../_32/a.html"' in c, c
assert 'href="../../html/_32/a.html"' in R("fotozz.hu/foto/_0/1.html") and 'href="../../index.html"' in R("fotozz.hu/foto/_0/1.html")
assert "url(html/_32/a.html)" in R("fotozz.hu/s.css") and "url(r/k.jpg)" in R("fotozz.hu/s.css")
assert 'href="../../fotozz.hu/html/_32/a.html#f"' in R("pixinfo.com/x/index.html") and 'href="../y/"' in R("pixinfo.com/x/index.html")
assert open(um).read().startswith("https://fotozz.hu/a\tfotozz.hu/html/_32/a.html\n") and "fotozz.hu/index.html" in open(um).read()
r2 = subprocess.run(cmd, capture_output=True, text=True)
assert "áthelyezett fájl 0, átírt fájl 0" in r2.stdout, r2.stdout
print("ok")
