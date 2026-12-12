import os, sys, subprocess, tempfile
here = os.path.dirname(os.path.abspath(__file__))
script = os.path.join(here, "..", "patch_disqus_links.py")
t = tempfile.mkdtemp()
d = os.path.join(t, "pixinfo.com", "hirek")
os.makedirs(d)
os.makedirs(os.path.join(t, "milc.hu"))
L = "http://disq.us/url?url=http%3A%2F%2Flensbuyersguide.com%2Fhu%2Flens%2Fshow%2FTamron%2F28-75mm_f2.8_Di_III_RXD%23sample-photos%3Asyb-nANLnbabJj_vZQZ-EMvgAfs&amp;cuid=5385121"
open(os.path.join(d, "a.html"), "w", encoding="utf-8").write('<p><a href="%s" rel="nofollow">l</a> <a href="http://disq.us/t/abc">rövid</a> <a href="https://x.hu/">x</a></p>' % L)
open(os.path.join(t, "milc.hu", "b.html"), "w", encoding="utf-8").write('<a href="%s">l</a>' % L)
r = subprocess.run([sys.executable, "-I", script, "--root", t, "--only", "pixinfo.com", "--jobs", "2"], capture_output=True, text=True)
assert r.returncode == 0, r.stderr + r.stdout
h = open(os.path.join(d, "a.html"), encoding="utf-8").read()
assert 'href="http://lensbuyersguide.com/hu/lens/show/Tamron/28-75mm_f2.8_Di_III_RXD#sample-photos"' in h, h
assert 'href="http://disq.us/t/abc"' in h and 'href="https://x.hu/"' in h, h
assert "disq.us/url" in open(os.path.join(t, "milc.hu", "b.html")).read()          # a --only miatt nem nyúl hozzá
assert "kicsomagolt link 1;" in r.stdout and "nem kicsomagolható disq.us link: 0" in r.stdout, r.stdout
r2 = subprocess.run([sys.executable, "-I", script, "--root", t, "--only", "pixinfo.com"], capture_output=True, text=True)
assert "javított fájl 0" in r2.stdout, r2.stdout
print("ok")
