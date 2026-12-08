"""Adagolt átvitel (SSD stage -> hálózat): python tests/test_stage.py"""
import os, subprocess, sys, tempfile, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ["NO_PROXY"] = "localhost,127.0.0.1"
import siteark as a, fake_server
from http.server import HTTPServer

# 1) Stager egységteszt
tmp = tempfile.mkdtemp(); st, mi = os.path.join(tmp, "st"), os.path.join(tmp, "mi")
os.makedirs(os.path.join(st, "h/x")); os.makedirs(mi)
for n, body in (("h/x/a.jpg", b"A" * 1000), ("h/b.html", b"B" * 500)):
    open(os.path.join(st, n), "wb").write(body)
open(os.path.join(st, "h/c.part"), "wb").write(b"felkesz")            # félkész fájlt nem visz át
sg = a.Stager(st, mi, limit_mb=0.001, every_min=999)                # limit ~1048 bájt
assert sg.bytes == 1500 and sg.due()
sg.flush()
assert open(os.path.join(mi, "h/x/a.jpg"), "rb").read() == b"A" * 1000
assert open(os.path.join(mi, "h/b.html"), "rb").read() == b"B" * 500
assert not os.path.exists(os.path.join(st, "h/x/a.jpg")) and os.path.exists(os.path.join(st, "h/c.part"))
assert sg.bytes == 0 and not sg.due()
# a számláló elcsúszása (nem mentett válaszok) nem válthat ki méret-triggert: a lemezhez igazodik
ph = a.Stager(tempfile.mkdtemp(), tempfile.mkdtemp(), limit_mb=1, every_min=999)
ph.added(50_000_000)
assert ph.bytes >= ph.limit and not ph.due() and ph.bytes == 0
sg2 = a.Stager(st, mi, limit_mb=1024, every_min=0); sg2.added(10)   # idő alapú indítás
assert sg2.due()

# 1b) háttérátvitel, párhuzamosan; közben érkező új fájl nem vész el
import threading as _t
tmp2 = tempfile.mkdtemp(); st2, mi2 = os.path.join(tmp2, "st"), os.path.join(tmp2, "mi")
os.makedirs(st2); os.makedirs(mi2)
for i in range(200):
    os.makedirs(os.path.join(st2, f"d{i % 7}"), exist_ok=True)
    open(os.path.join(st2, f"d{i % 7}", f"f{i}.bin"), "wb").write(os.urandom(2000))
sg = a.Stager(st2, mi2, limit_mb=0.0001, every_min=999, jobs=6)
assert sg.due()
sg.start(); assert not sg.due()                          # fut: újabb adag nem indul
os.makedirs(os.path.join(st2, "d1"), exist_ok=True)
open(os.path.join(st2, "d1", "ujabb.bin"), "wb").write(b"x" * 10)   # közben érkezett fájl
sg.added(10)
sg.flush()                                               # megvárja, majd mindent átvisz
assert not [f for r, _, fs in os.walk(st2) for f in fs]
assert sum(len(fs) for _, _, fs in os.walk(mi2)) == 201
assert sg.bytes == 0, sg.bytes
# 2) végigfutás kamu-szerverrel --stage kapcsolóval
srv = HTTPServer(("localhost", 8765), fake_server.H)
threading.Thread(target=srv.serve_forever, daemon=True).start(); time.sleep(0.3)
data, state, stage = (os.path.join(tmp, x) for x in ("d", "s", "g"))
base = [sys.executable, "-I", os.path.join(os.path.dirname(__file__), "..", "siteark.py"), "test"]
opt = ["--data", data, "--state", state, "--stage", stage, "--rps", "50"]
env = dict(os.environ)
subprocess.run(base[:4] + ["discover"] + opt, check=True, capture_output=True, env=env)
r = subprocess.run(base[:4] + ["crawl"] + opt, check=True, capture_output=True, text=True, env=env)
print(r.stdout.strip().splitlines()[-2:])
mirror = os.path.join(data, "test", "mirror")
found = [os.path.join(rr, f) for rr, _, fs in os.walk(mirror) for f in fs]
assert len(found) >= 8, found
left = [os.path.join(rr, f) for rr, _, fs in os.walk(stage) for f in fs]
assert not left, left                                              # a stage a végére kiürült
r = subprocess.run(base[:4] + ["rewrite"] + opt, check=True, capture_output=True, text=True, env=env)
assert os.path.exists(os.path.join(data, "test", "site", "localhost_8765", "index.html"))
print("minden teszt rendben"); srv.shutdown()
