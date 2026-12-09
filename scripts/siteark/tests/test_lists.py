import os, re, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import siteark as S
from bs4 import BeautifulSoup

site = S.SITES["fotozz"]
base = "https://fotozz.hu/"
PAGER = """<form action="#" method="GET" onsubmit="return chk_lapozo(this,'fotok',586)"><table class="pager"><tr>
<td class="left"><a class="button" href="/kategoria_oldala?Kategoria_ID=7&amp;fotok_oldal=0">ELSŐ</a></td>
<td class="center"><input name="fotok_oldal" type="hidden" value="570"/>571/586 |
<label>Oldal:<input class="pagenum" name="fotok_ugras" value=""/></label><input class="button" name="fotok_ok" type="submit" value="UGRÁS"/></td></tr></table></form>"""
html = """<html><body><div id="center-content"><form action="" method="GET"><div class="fPageHeader">
<select class="drop" name="Kategoria_ID" onchange="form.submit();"><option value="1">absztrakt</option><option selected="" value="7">portré</option><option value="99">nincs</option></select>
<input class="button" name="ok" type="submit" value="MEHET"/></div></form>
<table width="100%"><tr><td><form action="" method="GET"><div class="orderBox"><select name="ri"><option value="dc">x</option></select></div></form></td>
<td><form action="" method="GET"><div class="filterBox"><select name="szures"></select></div></form></td></tr></table>
""" + PAGER + "</div></body></html>"

pm = {S.norm(site, "/kategoria_oldala?Kategoria_ID=7&fotok_oldal=0", base): "fotozz.hu/_f4/kategoria_oldala__q_Kategoria_ID=7_fotok_oldal=0.html",
      S.norm(site, "/kategoria_oldala?Kategoria_ID=7", base): "fotozz.hu/_aa/kategoria_oldala__q_Kategoria_ID=7.html",
      S.norm(site, "/kategoria_oldala?Kategoria_ID=1", base): "fotozz.hu/_bb/kategoria_oldala__q_Kategoria_ID=1.html"}
soup = BeautifulSoup(html, "html.parser")
n = S.strip_chrome(soup)
assert n["rendezés"] == 1 and n["szűrés"] == 1, n
assert "orderBox" not in str(soup) and "filterBox" not in str(soup) and "<table width" not in str(soup)
c = S.fix_lists(site, pm, soup, base + "kategoria_oldala?Kategoria_ID=7&fotok_oldal=570", "fotozz.hu/_75/x.html", "fotozz.hu/_ugras.js")
out = str(soup)
assert c == 2, c
assert 'onsubmit="return ugras(this,&quot;kategoria_oldala__q_Kategoria_ID=7_fotok_oldal=&quot;,586,&quot;../_ugras.js&quot;)"' in out or \
       "return ugras(this," in out, out
assert 'value="../_bb/kategoria_oldala__q_Kategoria_ID%3D1.html"' in out and 'value="../_aa/kategoria_oldala__q_Kategoria_ID%3D7.html"' in out
assert 'value="" disabled' in out.replace("\n", " ") or 'disabled="disabled"' in out       # a nem mentett kategória tiltott
assert 'name="ok"' not in out and "function ugras" in out
print("ok lists")

# törölt fotók a feltöltő listáján
u_html = """<html><body><div class="fPageHeader"><span>Klubber_ (4,67)</span></div><div class="wideBox"><div class="subheader"><div class="text">A FELHASZNÁLÓ ÁLTAL FELTÖLTÖTT KÉPEK</div></div>
<table class="fourPhotosInRow"><tr><td class="photoCell"><a href="x">k</a></td></tr></table></div></body></html>"""
pm2 = {S.norm(site, "/fotot_megmutat?Foto_ID=9", base): "fotozz.hu/foto/_000000/9.html",
       S.norm(site, "/r/thumbnail/fotozz_9.jpg", base): "fotozz.hu/foto/_000000/9-thumb.jpg"}
by_user = {"klubber_": [(9, "Elveszett <kép>"), (8, "Nincs oldala")]}
sp = BeautifulSoup(u_html, "html.parser")
assert S.add_deleted_to_list(site, pm2, sp, base + "felhasznalo_oldala?Felhasznalo_ID=1", "fotozz.hu/_aa/u.html", by_user) == 1
o = str(sp)
assert "<s>Elveszett &lt;kép&gt;</s>" in o and "../foto/_000000/9-thumb.jpg" in o and "törölt kép" in o and "Nincs oldala" not in o
# nem utolsó lapon nem jelenik meg
m_html = u_html.replace("</table>", "</table><form onsubmit=\"return chk_lapozo(this,'fotok',5)\"><input type=\"hidden\" name=\"fotok_oldal\" value=\"1\"/></form>")
sp2 = BeautifulSoup(m_html, "html.parser")
assert S.add_deleted_to_list(site, pm2, sp2, base, "fotozz.hu/u.html", by_user) == 0
m_html = m_html.replace('value="1"', 'value="4"')
assert S.add_deleted_to_list(site, pm2, BeautifulSoup(m_html, "html.parser"), base, "fotozz.hu/u.html", by_user) == 1
print("ok deleted-in-list")

# kategóriaszűrt felhasználói oldalra nem kerül törölt fotó; az AddThis-gomb elmarad
assert S.add_deleted_to_list(site, pm2, BeautifulSoup(u_html, "html.parser"), base + "felhasznalo_oldala?Felhasznalo_ID=1&Kategoria_ID=8", "fotozz.hu/u.html", by_user) == 0
_s = BeautifulSoup('<div><a href="http://www.addthis.com/bookmark.php?v=250&amp;username=pixinfo">m</a><script src="//s7.addthis.com/js/x.js"></script></div>', "html.parser")
assert S.strip_chrome(_s)["megosztás-gomb"] == 2 and "addthis" not in str(_s)
_s = BeautifulSoup('<td><div class="addthis_toolbox"><a class="addthis_button_x"></a><a href="http://www.addthis.com/b">egyéb</a></div><script>var addthis_config={}</script></td>', "html.parser")
assert S.strip_chrome(_s)["megosztás-gomb"] == 2 and "addthis" not in str(_s) and "egyéb" not in str(_s)
print("ok addthis")

# bal oldali menü: haszontalan pontok elhagyása
_m = BeautifulSoup('<ul id="mainMenu"><li><a href="a">FŐOLDAL</a></li><li><a href="profil">SAJÁT FOTÓK</a></li><li><a href="v">ÚJ VÉLEMÉNYEK</a></li>'
                   '<li><a href="v">ÚJ VÁLASZOK</a></li><li><a href="feltolt">FOTÓK FELTÖLTÉSE</a></li><li><a href="i">SZABÁLYZAT</a></li></ul>', "html.parser")
assert S.strip_chrome(_m)["menüpont"] == 4 and "FŐOLDAL" in str(_m) and "SZABÁLYZAT" in str(_m) and "SAJÁT" not in str(_m) and "FELTÖLT" not in str(_m)
print("ok menu")

# kódolás: figyelmeztetés nélkül, többféle kódolással
import warnings
with warnings.catch_warnings():
    warnings.simplefilter("error")
    assert "árvíz" in S.decode_html("<html>árvíz</html>".encode("utf-8"))
    assert "árvíz" in S.decode_html('<meta charset="iso-8859-2">árvíz'.encode("iso-8859-2"))
    assert "é" in S.decode_html(b"<html>\xe9 \xff\xfe</html>")                   # se nem UTF-8, se nem deklarált: cp1252
    assert S.extract("<a href='/x'>y</a>".encode("utf-8"), "text/html", None, "http://a/") and S.extract(b"<a href='/\xe9'>y</a>", "text/html", None, "http://a/")
print("ok decode")
