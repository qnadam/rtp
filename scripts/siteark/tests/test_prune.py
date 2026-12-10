import os, sys, tempfile, zipfile, argparse
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import siteark as a

tmp = tempfile.mkdtemp()
mirror, packs = os.path.join(tmp, "mirror"), os.path.join(tmp, "packs")
os.makedirs(mirror); os.makedirs(packs)
site = dict(a.SITES["lensbuyersguide"], max_mb=3)
MB = 1048576
BIG = b"B" * (4 * MB)
with zipfile.ZipFile(os.path.join(packs, "000001.zip"), "w") as z:
    z.writestr("h/kicsi.jpg", b"k" * 100)
    z.writestr("h/nagy1.jpg", BIG)
with zipfile.ZipFile(os.path.join(packs, "000002.zip"), "w") as z:
    z.writestr("h/nagy2.jpg", BIG)                        # csak nagy -> a csomag megszűnik
os.makedirs(os.path.join(mirror, "h"))
open(os.path.join(mirror, "h/nagy3.jpg"), "wb").write(BIG)        # szétszórt nagy
open(os.path.join(mirror, "h/kicsi2.jpg"), "wb").write(b"x")
db = a.DB(os.path.join(tmp, "state.sqlite"))
for name, size in [("kicsi", 100), ("nagy1", 4 * MB), ("nagy2", 4 * MB), ("nagy3", 4 * MB), ("kicsi2", 1), ("hianyzik", 5 * MB)]:
    db.c.execute("INSERT INTO urls(url,kind,status,path,bytes) VALUES(?,?,?,?,?)", ("http://x/" + name, "asset", "done", "h/%s.jpg" % name, size))
db.c.commit()
ns = argparse.Namespace(max_mb=None, big=False, yes=False)
st = a.Store(mirror, packs)
a.cmd_prune(site, db, st, mirror, packs, ns)                  # szimuláció: semmi sem változik
assert os.path.exists(os.path.join(mirror, "h/nagy3.jpg")) and len(os.listdir(packs)) == 2
assert db.c.execute("SELECT COUNT(*) FROM urls WHERE status='done'").fetchone()[0] == 6
ns.yes = True
a.cmd_prune(site, db, a.Store(mirror, packs), mirror, packs, ns)
assert not os.path.exists(os.path.join(mirror, "h/nagy3.jpg")) and os.path.exists(os.path.join(mirror, "h/kicsi2.jpg"))
assert os.listdir(packs) == ["000001.zip"], os.listdir(packs)
with zipfile.ZipFile(os.path.join(packs, "000001.zip")) as z:
    assert z.namelist() == ["h/kicsi.jpg"] and z.read("h/kicsi.jpg") == b"k" * 100 and z.testzip() is None
stt = dict(db.c.execute("SELECT substr(url,10), status FROM urls").fetchall())
assert stt == {"kicsi": "done", "nagy1": "big", "nagy2": "big", "nagy3": "big", "kicsi2": "done", "hianyzik": "done"}, stt   # a hiányzó marad (nem hazudunk)
print("ok prune")
