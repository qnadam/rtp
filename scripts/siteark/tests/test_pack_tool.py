"""A fájlszerveren futtatható csomagoló script: python tests/test_pack_tool.py"""
import os, subprocess, sys, tempfile, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import siteark as a

tool = os.path.join(os.path.dirname(__file__), "..", "tools", "pack_loose.py")
site = tempfile.mkdtemp()
data = {}
for i in range(120):
    for rel, blob in ((f"h/r/original/fotozz_{i}.jpg", os.urandom(3000)), (f"h/fotot_megmutat__q_Foto_ID={i}.html", b"<html>" + bytes([65 + i % 20]) * 800)):
        p = os.path.join(site, "mirror", rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(blob); data[rel] = blob
open(os.path.join(site, "mirror", "h", "kesz.part"), "wb").write(b"fel")                      # befejezetlen fájlt nem csomagol

def run(*args):
    return subprocess.run([sys.executable, "-I", tool, site, *args], capture_output=True, text=True, check=True).stdout

assert "240 szétszórt" in run("--dry-run")
assert os.path.exists(os.path.join(site, "mirror", "h", "r", "original", "fotozz_0.jpg")), "dry-run nem törölhet"
out = run("--batch-mb", "0.2")                                                                  # több csomagra bontva
packs = sorted(os.listdir(os.path.join(site, "packs")))
assert len(packs) >= 2 and all(p.endswith(".zip") for p in packs), (packs, out)
st = a.Store(os.path.join(site, "mirror"), os.path.join(site, "packs"))                       # a crawler olvasója is érti
for rel, blob in data.items():
    assert st.read(rel) == blob, rel
left = [f for r, _, fs in os.walk(os.path.join(site, "mirror")) for f in fs]
assert left == ["kesz.part"], left
assert zipfile.ZipFile(os.path.join(site, "packs", packs[0])).getinfo(next(n for n in zipfile.ZipFile(os.path.join(site, "packs", packs[0])).namelist() if n.endswith(".jpg"))).compress_type == zipfile.ZIP_STORED
out2 = run()                                                                                    # újrafuttatva nincs mit tenni
assert "0 szétszórt" in out2, out2
# zár: friss packing.lock mellett a csomagoló nem indul; a crawl vár
put_p = os.path.join(site, "mirror", "x", "uj.txt"); os.makedirs(os.path.dirname(put_p), exist_ok=True); open(put_p, "wb").write(b"uj")
open(os.path.join(site, "packing.lock"), "w").write("x")
p = subprocess.run([sys.executable, "-I", tool, site], capture_output=True, text=True)
assert p.returncode != 0 and "már fut" in (p.stderr + p.stdout), p
os.remove(os.path.join(site, "packing.lock"))
import time, threading
lock = os.path.join(site, "packing.lock"); open(lock, "w").write("x")
threading.Timer(1.5, lambda: os.remove(lock)).start()
t0 = time.time(); a.wait_for_lock(site, poll=0.2)
assert 1.0 < time.time() - t0 < 10, "megvárta a zár megszűnését"
assert os.path.exists(put_p), "zár mellett a csomagoló nem nyúlt a fájlokhoz"
print("minden teszt rendben")
