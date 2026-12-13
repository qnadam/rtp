import os, sqlite3, subprocess, sys, tempfile, zipfile
here = os.path.dirname(os.path.abspath(__file__))
ps, rs = os.path.join(here, "..", "pack_sources.py"), os.path.join(here, "..", "restore_mirror.py")
d = tempfile.mkdtemp(); sd = f"{d}/data/s"; os.makedirs(f"{sd}/packs"); os.makedirs(f"{d}/root/s.hu/img")
with zipfile.ZipFile(f"{sd}/packs/000001.zip", "w") as z:
    z.writestr("s.hu/index.html", "<html/>"); z.writestr("s.hu/img/a.jpg", "JPEG")
open(f"{d}/root/s.hu/img/a.jpg", "wb").write(b"JPEG")
open(f"{sd}/urlmap.tsv", "w").write("http://s.hu/img/a.jpg\ts.hu/img/a.jpg\n")
c = sqlite3.connect(f"{d}/st.sqlite"); c.execute("CREATE TABLE urls(url TEXT PRIMARY KEY, path TEXT, status TEXT, sha TEXT)")
c.execute("INSERT INTO urls VALUES('http://s.hu/img/a.jpg','s.hu/img/a.jpg','done','aa')"); c.commit(); c.close()
subprocess.check_call([sys.executable, ps, "--data", f"{d}/data", "--site", "s", "--out", f"{d}/arch", "--state", f"{d}/st.sqlite", "--root", f"{d}/root", "--compress", "pyxz", "--verify"])
subprocess.check_call([sys.executable, rs, "--archive", f"{d}/arch", "--site", "s", "--root", f"{d}/root", "--dest", f"{d}/re"])
m = f"{d}/re/s/mirror"
assert open(f"{m}/s.hu/index.html").read() == "<html/>"
assert os.path.islink(f"{m}/s.hu/img/a.jpg") and open(f"{m}/s.hu/img/a.jpg").read() == "JPEG"
assert os.path.exists(f"{d}/re/s/urlmap.tsv") and os.path.exists(f"{d}/re/state/s/state.sqlite")
assert os.path.exists(f"{d}/arch/s/extras.tar")
print("ok")
