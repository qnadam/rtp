"""Egységtesztek a fotozz-specifikus részekhez (nincs hálózat): python tests/test_fotozz.py"""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import siteark as a

site = a.SITES["fotozz"]
n = lambda u: a.norm(site, u)

# normalizálás: meret/sz kiesik, paraméterek rendezve
assert n("https://www.fotozz.hu/fotot_megmutat?meret=k&Foto_ID=5") == "https://fotozz.hu/fotot_megmutat?Foto_ID=5"
# a fotólistán csak a lapozó paraméter engedett
assert not a.denied(site, n("https://fotozz.hu/fotok_listaja?fotok_oldal=3"))
assert a.denied(site, n("https://fotozz.hu/fotok_listaja?fotok_oldal=3&rendez=atlag"))
assert a.denied(site, n("https://fotozz.hu/fotok_listaja?szuro=24h"))
assert not a.denied(site, n("https://fotozz.hu/teljes_kepet_mutat?Foto_ID=7"))
assert a.denied(site, n("https://fotozz.hu/feltolt"))

# üres oldal felismerése + valódi oldal mentése
tmp = tempfile.mkdtemp()
db = a.DB(os.path.join(tmp, "s.sqlite"))
mir = os.path.join(tmp, "m")
def res(url, title):
    body = f"<html><head><title>{title}</title></head><body><a href='/fotot_megmutat?Foto_ID=9'>x</a></body></html>".encode()
    return dict(url=url, http=200, final=url, body=body, enc="utf-8", ctype="text/html", hdr={})
u_real, u_shell = n("https://fotozz.hu/fotot_megmutat?Foto_ID=8"), n("https://fotozz.hu/fotot_megmutat?Foto_ID=1")
for u in (u_real, u_shell):
    db.add(u, "page", "t")
a.handle(site, db, mir, res(u_real, "vércse - FOTÓZZ!hu"))
a.handle(site, db, mir, res(u_shell, "FOTÓZZ!hu"))
st = dict(db.c.execute("SELECT url,status FROM urls"))
assert st[u_real] == "done" and st[u_shell] == "gone", st
assert n("https://fotozz.hu/fotot_megmutat?Foto_ID=9") in st       # a valódi oldal linkjét felvette
assert not os.path.exists(os.path.join(mir, a.local_path(u_shell, "text/html")))

# ismeretlen ID-k: a legnagyobb 'done' ID-ig, a már látottak nélkül
assert a.unseen_ids(site, db) == [2, 3, 4, 5, 6, 7], a.unseen_ids(site, db)
print("minden teszt rendben")
