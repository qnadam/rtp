import os, sys, subprocess, tempfile
here = os.path.dirname(os.path.abspath(__file__)); script = os.path.join(here, "..", "yt_links.py")
t = tempfile.mkdtemp(); d = os.path.join(t, "pixinfo.com", "c"); os.makedirs(d)
p = os.path.join(d, "index.html")
open(p, "w", encoding="utf-8").write('<p>a</p><iframe width="696" src="https://www.youtube.com/embed/BZ-fSm9LyOs?feature=oembed" frameborder="0" allowfullscreen></iframe>'
    '<iframe src="//www.youtube-nocookie.com/embed/videoseries?list=PLx1"></iframe><iframe src="https://example.com/embed/x"></iframe>')
cmd = [sys.executable, "-I", script, "--root", t]
r = subprocess.run(cmd, capture_output=True, text=True); assert r.returncode == 0, r.stderr
h = open(p, encoding="utf-8").read()
assert h.count("sa-yt") == 2 and 'href="https://www.youtube.com/watch?v=BZ-fSm9LyOs"' in h and 'href="https://www.youtube.com/playlist?list=PLx1"' in h, h
assert h.count("<iframe") == 3 and "kiegészített oldal: 1, hivatkozás: 2" in r.stdout, r.stdout
r2 = subprocess.run(cmd, capture_output=True, text=True); assert "kiegészített oldal: 0" in r2.stdout, r2.stdout
print("ok")
