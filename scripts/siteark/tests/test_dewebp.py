import os, sys, subprocess, tempfile
here = os.path.dirname(os.path.abspath(__file__))
script = os.path.join(here, "..", "dewebp.py")
t = tempfile.mkdtemp(); root = os.path.join(t, "web")
def w(rel, txt):
    p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w", encoding="utf-8").write(txt)
W = "milc.hu/wp-content/webp-express/webp-images/doc-root/wp-content/uploads/2019/03/"
w(W + "a.jpg.webp", "WEBP"); w("milc.hu/wp-content/uploads/2019/03/a.jpg", "JPG")
w(W + "b.jpg.webp", "WEBP2")                                    # eredeti nélkül: marad
w("milc.hu/cikk/index.html", '<img src="../' + W[len("milc.hu/"):] + 'a.jpg.webp" srcset="../' + W[len("milc.hu/"):] + 'a.jpg.webp 600w, ../x.jpg 1x"> <img src="../' + W[len("milc.hu/"):] + 'b.jpg.webp">')
w("pixinfo.com/p/index.html", '<img src="../../' + W + 'a.jpg.webp">')
um = os.path.join(t, "urlmap.tsv"); open(um, "w").write("https://milc.hu/wp-content/webp-express/webp-images/doc-root/wp-content/uploads/2019/03/a.jpg.webp\t" + W + "a.jpg.webp\n")
cmd = [sys.executable, "-I", script, "--root", root, "--site", "milc.hu", "--only", "milc.hu", "pixinfo.com", "--urlmap", um, "--jobs", "2"]
r = subprocess.run(cmd + ["--dry"], capture_output=True, text=True); assert r.returncode == 0, r.stderr
assert "megvan az eredetije: 1" in r.stdout and "eredeti nélküli (marad): 1" in r.stdout, r.stdout
r = subprocess.run(cmd + ["--delete"], capture_output=True, text=True); assert r.returncode == 0, r.stderr
R = lambda p: open(os.path.join(root, p), encoding="utf-8").read()
h = R("milc.hu/cikk/index.html")
assert 'src="../wp-content/uploads/2019/03/a.jpg"' in h and 'srcset="../wp-content/uploads/2019/03/a.jpg 600w, ../x.jpg 1x"' in h, h
assert "b.jpg.webp" in h                                                       # eredeti nélküli marad
assert 'src="../../milc.hu/wp-content/uploads/2019/03/a.jpg"' in R("pixinfo.com/p/index.html")
assert not os.path.exists(os.path.join(root, W + "a.jpg.webp")) and os.path.exists(os.path.join(root, W + "b.jpg.webp"))
assert "\tmilc.hu/wp-content/uploads/2019/03/a.jpg" in open(um).read()
print("ok")
