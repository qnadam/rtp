"""Lapozás kibontása az "utolsó" linkből: python tests/test_paging.py"""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import siteark as a

site = dict(a.SITES["test"])
site.update(strip_query=False, paging={"/lista": "oldal"})
db = a.DB(os.path.join(tempfile.mkdtemp(), "s.sqlite"))
H = "http://localhost:8765"
a.classify(site, db, f"{H}/lista?x=7&oldal=5", "page", None, None)             # az "utolsó" link
urls = {u: src for u, src in db.c.execute("SELECT url,src FROM urls")}
assert len(urls) == 5, urls                                                    # oldal=1..5
assert all(f"{H}/lista?oldal={i}&x=7" in urls for i in range(1, 6)), urls
assert sum(1 for s in urls.values() if s == "paging") == 4
a.classify(site, db, f"{H}/lista?oldal=3&x=7", "page", None, None)             # ismétlődő/kisebb: nincs új
assert db.c.execute("SELECT COUNT(*) FROM urls").fetchone()[0] == 5
a.classify(site, db, f"{H}/lista?oldal=8&x=7", "page", None, None)             # nagyobb: csak a hiányzók
assert db.c.execute("SELECT COUNT(*) FROM urls").fetchone()[0] == 8
a.classify(site, db, f"{H}/lista?oldal=3&x=9", "page", None, None)             # másik csoport (más paraméter): külön
assert db.c.execute("SELECT COUNT(*) FROM urls").fetchone()[0] == 8 + 3
a.classify(site, db, f"{H}/mas?oldal=9", "page", None, None)                   # nem szabályozott útvonal: nincs kibontás
assert db.c.execute("SELECT COUNT(*) FROM urls").fetchone()[0] == 12
a.classify(site, db, f"{H}/lista?oldal=999999", "page", None, None)            # észszerűtlen érték: nincs kibontás
assert db.c.execute("SELECT COUNT(*) FROM urls").fetchone()[0] == 13
print("minden teszt rendben")
