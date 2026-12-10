import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import siteark as a
good = '<meta http-equiv="Content-Type" content="text/html; charset=UTF-8" /><p>Objektív kiegészítők ő ű</p>'.encode("utf-8")
assert a.page_text(good) == good.decode("utf-8")
bad = good.replace(b"</p>", b"\xff</p>")                                  # egy érvénytelen bájt az UTF-8 oldalban
t = a.page_text(bad)
assert "Objektív kiegészítők ő ű" in t and "Ă" not in t, t                # nem lesz dupla kódolású
lat = '<meta http-equiv="Content-Type" content="text/html; charset=iso-8859-2" /><p>őű</p>'.encode("iso-8859-2")
assert "őű" in a.page_text(lat)                                            # valódi Latin-2 oldal változatlanul jó
print("ok enc")
