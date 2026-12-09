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
