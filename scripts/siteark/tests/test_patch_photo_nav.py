import os, subprocess, sys, tempfile
sc = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "patch_photo_nav.py")
d = tempfile.mkdtemp()
def w(i, t):
    p = f"{d}/fotozz.hu/foto/_%06d" % (i // 1000 * 1000); os.makedirs(p, exist_ok=True)
    open(f"{p}/{i}.html", "w").write(t)
w(137326, "<html>valódi</html>")
w(137327, '<a class="button" href="../../_kep.html?f=foto/_137000/137326-original.jpg">ELŐZŐ KÉP</a>'
          '<a class="button" href="137328.html">KÖVETKEZŐ KÉP</a>'
          '<a class="button" href="../../_kep.html?f=foto/_137000/137327-original.jpg">EREDETI</a>'
          '<a class="button" href="../../_kep.html?f=foto/_137000/137399-original.jpg">KÖVETKEZŐ\r\n   KÉP</a>')
w(138000, '<a class="button" href="../../_kep.html?f=foto/_137000/137326-original.jpg">ELŐZŐ KÉP</a>')
subprocess.check_call([sys.executable, sc, "--root", d])
a = open(f"{d}/fotozz.hu/foto/_137000/137327.html").read()
assert 'href="137326.html">ELŐZŐ KÉP' in a, a
assert "137327-original.jpg\">EREDETI" in a          # a saját EREDETI gomb marad
assert "137399-original.jpg" in a                    # nem létező oldal: nem változik
b = open(f"{d}/fotozz.hu/foto/_138000/138000.html").read()
assert 'href="../_137000/137326.html">ELŐZŐ KÉP' in b, b
subprocess.check_call([sys.executable, sc, "--root", d])
assert open(f"{d}/fotozz.hu/foto/_137000/137327.html").read() == a
print("ok")
