import io, os, sqlite3, subprocess, sys, tarfile, tempfile, zipfile
sc = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pack_sources.py")
d = tempfile.mkdtemp(); sd = f"{d}/data/s"; os.makedirs(f"{sd}/packs"); os.makedirs(f"{d}/root/s.hu/img"); os.makedirs(f"{sd}/api/x")
def pk(name, files):
    with zipfile.ZipFile(f"{sd}/packs/{name}", "w") as z:
        for n, b in files.items():
            z.writestr(n, b)
pk("000001.zip", {"s.hu/index.html": b"<html>old</html>", "s.hu/img/a.jpg": b"JPEGDATA", "s.hu/s.css": b"a{}"})
pk("000002.zip", {"s.hu/index.html": b"<html>new</html>", "s.hu/img/b.jpg": b"JPEGDATA2"})
open(f"{d}/root/s.hu/img/a.jpg", "wb").write(b"JPEGDATA"); open(f"{d}/root/s.hu/img/b.jpg", "wb").write(b"XX")
open(f"{sd}/urlmap.tsv", "w").write("http://s.hu/img/a.jpg\ts.hu/img/a.jpg\nhttp://s.hu/img/b.jpg\ts.hu/img/b.jpg\n")
open(f"{sd}/api/x/1.json", "w").write("{}")
os.makedirs(f"{sd}/mirror/s.hu"); open(f"{sd}/mirror/s.hu/loose.html", "w").write("<p/>"); open(f"{sd}/mirror/s.hu/index.html", "w").write("MIRROR")
c = sqlite3.connect(f"{d}/st.sqlite"); c.execute("CREATE TABLE urls(url TEXT PRIMARY KEY, path TEXT, status TEXT, sha TEXT)")
c.executemany("INSERT INTO urls VALUES(?,?,?,?)", [("http://s.hu/img/a.jpg", "s.hu/img/a.jpg", "done", "aa"), ("http://s.hu/img/b.jpg", "s.hu/img/b.jpg", "done", "bb")]); c.commit(); c.close()
for mode in ("none", "xz", "pyxz"):
    out = f"{d}/arch_{mode}"
    subprocess.check_call([sys.executable, sc, "--data", f"{d}/data", "--site", "s", "--out", out, "--state", f"{d}/st.sqlite", "--root", f"{d}/root", "--compress", mode])
    fn = [f for f in os.listdir(f"{out}/s") if f.startswith("sources")][0]
    with tarfile.open(f"{out}/s/{fn}") as tf:
        names = tf.getnames()
        assert tf.extractfile("s.hu/index.html").read() == b"<html>new</html>"            # a később írt csomag nyer
    assert names[:3] == ["s.hu/index.html", "s.hu/loose.html", "s.hu/s.css"] and "_meta/urlmap.tsv" in names and "_meta/api/x/1.json" in names and "_meta/state.sqlite" in names, names
    assert not any(n.endswith(".jpg") for n in names)
    mm = open(f"{out}/s/media_map.tsv").read().splitlines()
    assert len(mm) == 2 and mm[0].split("\t")[0] == "s.hu/img/a.jpg" and mm[0].split("\t")[4:6] == ["aa", "s.hu/img/a.jpg"], mm
r = subprocess.run([sys.executable, sc, "--data", f"{d}/data", "--site", "s", "--out", f"{d}/x", "--state", f"{d}/st.sqlite", "--root", f"{d}/root", "--compress", "none"], capture_output=True, text=True)
assert "eltérő: 1" in r.stdout, r.stdout
r = subprocess.run([sys.executable, sc, "--data", f"{d}/data", "--site", "s", "--out", f"{d}/y", "--state", f"{d}/st.sqlite", "--root", f"{d}/root", "--compress", "none", "--verify"], capture_output=True, text=True)
assert "azonos: 1" in r.stdout and "extras.tar: 1 fájl" in r.stdout, r.stdout
with tarfile.open(f"{d}/y/s/extras.tar") as et:
    assert et.getnames() == ["s.hu/img/b.jpg"] and et.extractfile("s.hu/img/b.jpg").read() == b"JPEGDATA2"                                              # b.jpg mérete nem egyezik
# ékezetes név: a zipben szétbontott (NFD), az adatbázisban összetett (NFC) írásmóddal
import unicodedata as ud
d2 = tempfile.mkdtemp(); sd2 = f"{d2}/data/s"; os.makedirs(f"{sd2}/packs"); os.makedirs(f"{d2}/root/s.hu")
nm = "s.hu/Ildikó.jpg"
with zipfile.ZipFile(f"{sd2}/packs/000001.zip", "w") as z:
    z.writestr(ud.normalize("NFD", nm), b"J")
open(f"{d2}/root/s.hu/Ildikó.jpg", "wb").write(b"J")
open(f"{sd2}/urlmap.tsv", "w").write(f"http://s.hu/Ildikó.jpg\t{nm}\n")
c = sqlite3.connect(f"{d2}/st.sqlite"); c.execute("CREATE TABLE urls(url TEXT PRIMARY KEY, path TEXT, status TEXT, sha TEXT)")
c.execute("INSERT INTO urls VALUES(?,?,?,?)", ("http://s.hu/Ildikó.jpg", ud.normalize("NFC", nm), "done", "x")); c.commit(); c.close()
r = subprocess.run([sys.executable, sc, "--data", f"{d2}/data", "--site", "s", "--out", f"{d2}/o", "--state", f"{d2}/st.sqlite", "--root", f"{d2}/root", "--compress", "none", "--verify"], capture_output=True, text=True)
assert "azonos: 1" in r.stdout and "extras.tar: 0 fájl" in r.stdout, r.stdout + r.stderr
r = subprocess.run([sys.executable, sc, "--data", f"{d}/data", "--site", "s", "--out", f"{d}/y", "--state", f"{d}/st.sqlite", "--root", f"{d}/root", "--compress", "none", "--verify", "--only-map"], capture_output=True, text=True)
assert r.returncode == 0 and "azonos: 1" in r.stdout and "-> " not in r.stdout, r.stdout + r.stderr
# helyettesített köztes méret: a méret a térképbe kerül, az extras-ból kimarad, a restore JPEG-csonkot ír
import struct
d3 = tempfile.mkdtemp(); sd3 = f"{d3}/data/s"; os.makedirs(f"{sd3}/packs"); os.makedirs(f"{d3}/root/s.hu")
jpg = b"\xff\xd8\xff\xc0\x00\x0b\x08" + (30).to_bytes(2, "big") + (40).to_bytes(2, "big") + b"\x01\x01\x11\x00" + b"\xff\xd9"
with zipfile.ZipFile(f"{sd3}/packs/000001.zip", "w") as z:
    z.writestr("s.hu/n.jpg", jpg + b"xxxx"); z.writestr("s.hu/o.jpg", b"ORIGINAL")
open(f"{d3}/root/s.hu/o.jpg", "wb").write(b"ORIGINAL")
open(f"{sd3}/urlmap.tsv", "w").write("http://s.hu/n.jpg\ts.hu/o.jpg\nhttp://s.hu/o.jpg\ts.hu/o.jpg\n")
c = sqlite3.connect(f"{d3}/st.sqlite"); c.execute("CREATE TABLE urls(url TEXT PRIMARY KEY, path TEXT, status TEXT, sha TEXT)")
c.executemany("INSERT INTO urls VALUES(?,?,?,?)", [("http://s.hu/n.jpg", "s.hu/n.jpg", "done", "x"), ("http://s.hu/o.jpg", "s.hu/o.jpg", "done", "y")]); c.commit(); c.close()
r = subprocess.run([sys.executable, sc, "--data", f"{d3}/data", "--site", "s", "--out", f"{d3}/o", "--state", f"{d3}/st.sqlite", "--root", f"{d3}/root", "--compress", "none", "--verify", "--skip-aliased"], capture_output=True, text=True)
assert "helyettesítve a kész projektben: 1 fájl" in r.stdout and "extras.tar: 0 fájl" in r.stdout, r.stdout + r.stderr
assert "helyettesítve\t40x30" in open(f"{d3}/o/s/media_map.tsv").read()
rs = os.path.join(os.path.dirname(sc), "restore_mirror.py")
subprocess.check_call([sys.executable, rs, "--archive", f"{d3}/o", "--site", "s", "--root", f"{d3}/root", "--dest", f"{d3}/re"])
stub = open(f"{d3}/re/s/mirror/s.hu/n.jpg", "rb").read()
sys.path.insert(0, os.path.dirname(sc)); import pack_sources as ps
assert ps.jpeg_size(stub) == (40, 30)
print("ok")
