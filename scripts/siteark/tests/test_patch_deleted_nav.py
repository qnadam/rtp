import os, subprocess, sys, tempfile
sc = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "patch_deleted_nav.py")
d = tempfile.mkdtemp()
real = '<div class="header"></div><table class="pager"><tr><td>ELŐZŐ KÉP</td></tr></table><div class="image">x</div>'
fake = '<div class="header"></div><div class="image"><p style="color:#c00;font-weight:bold;margin:8px 0 0">Törölt kép</p></div>'
def w(i, t):
    p = f"{d}/fotozz.hu/foto/_%06d" % (i // 1000 * 1000); os.makedirs(p, exist_ok=True)
    open(f"{p}/{i}.html", "w").write(t)
w(999, real); w(1000, fake); w(1003, real); w(1005, fake); w(2500, real)
subprocess.check_call([sys.executable, sc, "--root", d])
a = open(f"{d}/fotozz.hu/foto/_001000/1000.html").read()
assert 'href="../_000000/999.html">ELŐZŐ KÉP' in a and 'href="1003.html">KÖVETKEZŐ KÉP' in a, a
b = open(f"{d}/fotozz.hu/foto/_001000/1005.html").read()
assert 'href="1003.html">ELŐZŐ KÉP' in b and 'href="../_002000/2500.html">KÖVETKEZŐ KÉP' in b, b
assert b.index("pager") < b.index('<div class="image">')
assert "KÖVETKEZŐ" not in open(f"{d}/fotozz.hu/foto/_000000/999.html").read()
before = a
subprocess.check_call([sys.executable, sc, "--root", d])
assert open(f"{d}/fotozz.hu/foto/_001000/1000.html").read() == before
print("ok")
