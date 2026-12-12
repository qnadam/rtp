import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import siteark as sa

site = sa.SITES["fotozz"]
# cím nélküli fotó: a cím csak "FOTÓZZ!hu", de a kép neve szerepel az oldalon -> nem üres
body = '<html><title>FOTÓZZ!hu</title><img src="/r/normal/fotozz_137336.jpg"></html>'.encode("utf-8")
u = "https://fotozz.hu/fotot_megmutat?Foto_ID=137336"
assert not sa.is_shell(site, u, body, "utf-8")
assert sa.is_shell(site, u, b"<html><title>FOTZZ!hu</title></html>", "utf-8")

db = sa.DB(os.path.join(tempfile.mkdtemp(), "s.sqlite"))
def add(url, status, err=None):
    db.c.execute("INSERT INTO urls(url,kind,src,status,err) VALUES(?,?,?,?,?)", (url, "page", "t", status, err))
add("https://fotozz.hu/fotot_megmutat?Foto_ID=137336", "gone", "ures oldal")          # van képe -> sorba
add("https://fotozz.hu/r/original/fotozz_137336.jpg", "done")
add("https://fotozz.hu/fotot_megmutat?Foto_ID=5", "gone", "ures oldal")               # nincs képe -> marad
add("https://fotozz.hu/fotot_megmutat?Foto_ID=7", "gone", "ures oldal v2")            # már ellenőrzött -> marad
add("https://fotozz.hu/r/original/fotozz_7.jpg", "done")
db.c.commit()
sa.requeue_old_shells(site, db)
st = dict(db.c.execute("SELECT url,status FROM urls"))
assert st["https://fotozz.hu/fotot_megmutat?Foto_ID=137336"] == "pending", st
assert st["https://fotozz.hu/fotot_megmutat?Foto_ID=5"] == "gone"
assert st["https://fotozz.hu/fotot_megmutat?Foto_ID=7"] == "gone"
print("ok")
