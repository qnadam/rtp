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

# teljes képes oldal: a valódi címe is csak "FOTÓZZ!hu", a kép neve dönt (korábbi hiba: mindet üresnek vette)
def res_full(url, with_img, fid):
    img = f"<img src='/r/original/fotozz_{fid}.jpg'>" if with_img else ""
    body = f"<html><head><title>FOTÓZZ!hu</title></head><body bgcolor='#999999'>{img}</body></html>".encode()
    return dict(url=url, http=200, final=url, body=body, enc="utf-8", ctype="text/html", hdr={})
f_real, f_shell = n("https://fotozz.hu/teljes_kepet_mutat?Foto_ID=8"), n("https://fotozz.hu/teljes_kepet_mutat?Foto_ID=1")
for u in (f_real, f_shell):
    db.add(u, "page", "t")
a.handle(site, db, mir, res_full(f_real, True, 8))
a.handle(site, db, mir, res_full(f_shell, False, 1))
st = dict(db.c.execute("SELECT url,status FROM urls"))
assert st[f_real] == "done" and st[f_shell] == "gone", st
assert n("https://fotozz.hu/r/original/fotozz_8.jpg") in st                     # az eredeti kép linkje bekerült
# a tévesen 'gone'-ra állított létező fotó teljes képes oldala visszakerül a sorba, a valódi üres marad
db.c.execute("UPDATE urls SET status='gone', err='ures oldal' WHERE url=?", (f_real,))
a.requeue_wrong_shells(site, db)
st = dict(db.c.execute("SELECT url,status FROM urls"))
assert st[f_real] == "pending" and st[f_shell] == "gone", st                    # az 1-es fotóoldal 'gone' volt, annak az oldala marad
# tiltott (rendezési) változatok kihagyása a sorból
v_ok, v_bad = n("https://fotozz.hu/kategoria_oldala?Kategoria_ID=1&fotok_oldal=3"), n("https://fotozz.hu/kategoria_oldala?Kategoria_ID=1&fotok_oldal=3&irany=1&rend=2&ri=3")
db.add(v_ok, "page", "t"); db.add(v_bad, "page", "t")
a.prune_denied(site, db)
st = dict(db.c.execute("SELECT url,status FROM urls"))
assert st[v_ok] == "pending" and st[v_bad] == "skipped", st

# szóközös útvonal: kanonikus alakra kerül
assert n("https://fotozz.hu/fotot_megmutat ?Foto_ID=5") == n("https://fotozz.hu/fotot_megmutat?Foto_ID=5")
bad = "https://fotozz.hu/fotot_megmutat ?Foto_ID=77"
db.c.execute("INSERT INTO urls(url,kind,src,status) VALUES(?,?,?,?)", (bad, "page", "t", "pending"))
a.fix_space_paths(site, db)
st = dict(db.c.execute("SELECT url,status FROM urls"))
assert st[bad] == "skipped" and st[n("https://fotozz.hu/fotot_megmutat?Foto_ID=77")] == "pending", st

# rejtett/törölt fotók képei: fotóoldal nélküli azonosítókra a képfájl kérése, 2. körben a többi méret
site["ghost_images"] = ["https://fotozz.hu/r/original/fotozz_{id}.jpg", "https://fotozz.hu/r/thumbnail/fotozz_{id}.jpg"]
gi = a.ghost_ids(site, db)
assert 1 in gi and 8 not in gi, gi
n_all, f1, m1 = a.ghost_enqueue(site, db)
assert n_all == len(gi) and f1 > 0 and m1 == 0, (n_all, f1, m1)
first = n("https://fotozz.hu/r/original/fotozz_2.jpg")
assert dict(db.c.execute("SELECT url,status FROM urls"))[first] == "pending"
db.c.execute("UPDATE urls SET status='done' WHERE url=?", (first,))
_, f2, m2 = a.ghost_enqueue(site, db)
assert f2 == 0 and m2 == 1 and dict(db.c.execute("SELECT url,status FROM urls")).get(n("https://fotozz.hu/r/thumbnail/fotozz_2.jpg")) == "pending"
# ahol az eredeti nincs meg (404 -> gone), a vékonykép akkor is sorba kerül (csak az maradt meg)
db.c.execute("UPDATE urls SET status='gone' WHERE url=?", (n("https://fotozz.hu/r/original/fotozz_3.jpg"),))
_, f3, m3 = a.ghost_enqueue(site, db)
assert f3 == 0 and m3 == 1 and dict(db.c.execute("SELECT url,status FROM urls")).get(n("https://fotozz.hu/r/thumbnail/fotozz_3.jpg")) == "pending"
# még függő eredetinél a vékonykép nem kerül sorba
assert n("https://fotozz.hu/r/thumbnail/fotozz_4.jpg") not in dict(db.c.execute("SELECT url,status FROM urls"))

# a felhasználó kategóriánkénti listája redundáns -> tiltott; a kategória nélküli (lapozott) lista marad
assert a.denied(site, n("https://fotozz.hu/felhasznalo_oldala?Felhasznalo_ID=9095&Kategoria_ID=5&fotok_oldal=1"))
assert not a.denied(site, n("https://fotozz.hu/felhasznalo_oldala?Felhasznalo_ID=9095&fotok_oldal=1"))
assert not a.denied(site, n("https://fotozz.hu/felhasznalo_oldala?Felhasznalo_ID=9095"))

# Latin-2 ékezetes felhasználónevek: külön fájlok, nem "_" (korábban ütköztek)
pa, pb = a.local_path(n("https://fotozz.hu/Amat%E1r"), "text/html"), a.local_path(n("https://fotozz.hu/Amat%F5r"), "text/html")
assert pa == "fotozz.hu/Amatár.html" and pb == "fotozz.hu/Amatőr.html", (pa, pb)
assert a.local_path(n("https://fotozz.hu/Amat%C3%A1r"), "text/html") == pa             # UTF-8 alak ugyanaz
c1, c2 = n("https://fotozz.hu/Amat%E1r"), n("https://fotozz.hu/Amat%F5r")
for u in (c1, c2):
    db.c.execute("INSERT INTO urls(url,kind,src,status,path,ctype) VALUES(?,?,?,?,?,?)", (u, "page", "t", "done", "fotozz.hu/Amat_r.html", "text/html"))
a.fix_path_collisions(db)
st = dict(db.c.execute("SELECT url,status FROM urls"))
assert st[c1] == "pending" and st[c2] == "pending", st

# névalapú felhasználói oldal lekérdezéssel redundáns (a felhasznalo_oldala másolata); önmagában marad; ismert útvonalak szabadok
assert a.denied(site, n("https://fotozz.hu/h.rom?fotok_oldal=5"))
assert a.denied(site, n("https://fotozz.hu/Amat%E1r?Kategoria_ID=3&fotok_oldal=1"))
assert not a.denied(site, n("https://fotozz.hu/h.rom"))
assert not a.denied(site, n("https://fotozz.hu/archiv_ertekelok?Felhasznalo_ID=3"))
assert not a.denied(site, n("https://fotozz.hu/cikkek_listaja?oldal=2"))
assert not a.denied(site, n("https://fotozz.hu/fotok_listaja?fotok_oldal=5"))

# kisbetűs "ping..." felhasználói útvonal: 403 -> a nagybetűs alak próbálkozik, az eredeti URL alatt mentve
calls = []
def fake(limiter, url, tries=4, max_bytes=None):
    calls.append(url)
    if url.endswith("/pingwin"):
        return dict(url=url, http=403, final=url, body=b"", enc=None, ctype="text/html", hdr={})
    return dict(url=url, http=200, final=url, body=b"<html>Pingwin</html>", enc="utf-8", ctype="text/html", hdr={})
real_fetch = a._fetch
a._fetch = fake
try:
    r = a.fetch(None, "https://fotozz.hu/pingwin", alt_case=True)
    assert r["http"] == 200 and r["url"] == "https://fotozz.hu/pingwin" and calls[-1] == "https://fotozz.hu/Pingwin", (r, calls)
    assert a.fetch(None, "https://fotozz.hu/pingwin")["http"] == 403                      # alt_case nélkül nincs próbálkozás
    calls.clear()
    assert a.fetch(None, "https://fotozz.hu/pingwin?x=1", alt_case=True)["http"] == 200 and calls == ["https://fotozz.hu/pingwin?x=1"]
finally:
    a._fetch = real_fetch
vf = n("https://fotozz.hu/pingike")
db.c.execute("INSERT INTO urls(url,kind,src,status,http) VALUES(?,?,?,?,?)", (vf, "page", "t", "failed", 403))
site["vanity_case_retry"] = True
a.requeue_vanity_403(site, db)
assert dict(db.c.execute("SELECT url,status FROM urls"))[vf] == "pending"

# ismeretlen ID-k: a legnagyobb 'done' ID-ig, a már látottak nélkül
assert a.unseen_ids(site, db) == [2, 3, 4, 5, 6, 7], a.unseen_ids(site, db)
print("minden teszt rendben")
