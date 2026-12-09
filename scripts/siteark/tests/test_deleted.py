"""Törölt fotók a véleményoldalakról: parserek a valódi oldalak (levágott) mintáin + a deleted parancs."""
import os, sys, tempfile, types
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import siteark as a

fx = lambda n: a.page_text(open(os.path.join(os.path.dirname(__file__), "fixtures", n), "rb").read())

owner, ents = a.parse_user_opinions(fx("velemenyei_12185.html"))
assert owner == {"id": 12185, "name": "_Azazella_"}, owner
assert [e["foto_id"] for e in ents] == [128463, 96742], ents
e = ents[0]
assert e["title"] == "Moha" and e["avg_text"] == "2,2" and e["thumb"] == "/r/thumbnail/fotozz_128463.jpg"
assert e["text"].startswith("Valóban túl van exponálva") and e["reply_by"] == "easy" and e["reply_by_path"] == "easy"
assert e["reply"].startswith("Köszönöm!") and e["point"] is None
assert ents[1]["reply_by"] == "jekkel" and ents[1]["avg_text"] == "4,99"

pg = a.parse_photo_page(fx("foto_178255.html"))
assert pg["title"] == "1435 mm" and pg["uploader"] == "qnadam" and pg["avg_text"] == "4,8", pg
ops = pg["opinions"]
assert [o["rater"] for o in ops] == ["Fruzs", "M4RCI", "Morten_", "Klaaar"], [o["rater"] for o in ops]
assert ops[0]["point"] is None and ops[2]["point"] == "5" and ops[0]["date"] == "2008. október  8." and ops[0]["time"] == "20:26"
assert ops[0]["text"].startswith("Jó a cím") and ops[0]["reply_by"] == "qnadam" and ops[0]["reply"] == "köszönöm :)"
assert "villamos-alagút" in ops[3]["reply"] and "\n" in ops[3]["reply"]      # <br> -> sortörés

# a véleményoldal a szöveg végére írja a pontszámot: külön mezőbe kerül, szó szerint
assert a.split_point("Grat hozzá.\nA képre adott pontszám: 5") == ("Grat hozzá.", "5")
assert a.split_point("Szép!\nA képre adott pontszám: 4,9") == ("Szép!", "4,9")
assert a.split_point("Nincs pontszám, csak szöveg.") == ("Nincs pontszám, csak szöveg.", None)
assert a.split_point("A képre adott pontszám: 3 volt az elején, aztán...") == ("A képre adott pontszám: 3 volt az elején, aztán...", None)

# latin-2 kódolású oldal is olvasható
assert a.page_text("ő".encode("iso-8859-2")) == "ő"

# norm: a Latin-2 %E1 az URL-ben nem sérülhet
site = a.SITES["fotozz"]
n = lambda u: a.norm(site, u)
assert n("https://fotozz.hu/felhasznalok_listaja?betu=%E1&felhasznalok_oldala=2").count("%E1") == 1
assert "%EF%BF%BD" not in n("https://fotozz.hu/felhasznalok_listaja?betu=%E1")
assert n("https://fotozz.hu/felhasznalok_listaja?betu=%C3%A1") == "https://fotozz.hu/felhasznalok_listaja?betu=%C3%A1"

# deleted parancs: a 128463-as fotóoldal hiányzik -> jelölt; a 96742-es megvan -> nem jelölt
tmp = tempfile.mkdtemp()
mir = os.path.join(tmp, "m")
db = a.DB(os.path.join(tmp, "s.sqlite"))
u_op = n("https://fotozz.hu/felhasznalo_velemenyei?Felhasznalo_ID=12185")
rel_op = a.local_path(u_op, "text/html")
os.makedirs(os.path.dirname(os.path.join(mir, rel_op)), exist_ok=True)
open(os.path.join(mir, rel_op), "wb").write(open(os.path.join(os.path.dirname(__file__), "fixtures", "velemenyei_12185.html"), "rb").read())
db.add(u_op, "page", "t")
db.c.execute("UPDATE urls SET status='done', path=?, ctype='text/html' WHERE url=?", (rel_op, u_op))
u_ph = n("https://fotozz.hu/fotot_megmutat?Foto_ID=96742")
db.add(u_ph, "page", "t")
db.c.execute("UPDATE urls SET status='done', path='x.html', ctype='text/html' WHERE url=?", (u_ph,))
db.c.commit()
a.cmd_deleted(site, db, a.Store(mir, None), os.path.join(tmp, "out"), types.SimpleNamespace(limit=0))
import json
d = json.load(open(os.path.join(tmp, "out", "deleted_photos.json"), encoding="utf-8"))
assert list(d["photos"]) == ["128463"], d["photos"].keys()
ph = d["photos"]["128463"]
assert ph["title"] == "Moha" and ph["uploaders"] == ["easy"] and ph["opinions"][0]["rater"] == "_Azazella_"
assert dict(db.c.execute("SELECT url,status FROM urls"))[n("https://fotozz.hu/r/thumbnail/fotozz_128463.jpg")] == "pending"
# ugyanaz a véleményező kétszer ugyanazzal a szöveggel: mindkettő megmarad; azonos tartalmú második oldal (vel_oldal=0) egyszer számít
raw = open(os.path.join(os.path.dirname(__file__), "fixtures", "velemenyei_12185.html"), encoding="utf-8").read()
i0 = raw.index('<div class="header"><span><a')
i1 = raw.index('<div class="header"><span><a', i0 + 10)
twice = raw[:i1] + raw[i0:i1] + raw[i1:]                       # az első bejegyzés kétszer
u_a, u_b = n("https://fotozz.hu/felhasznalo_velemenyei?Felhasznalo_ID=555"), n("https://fotozz.hu/felhasznalo_velemenyei?Felhasznalo_ID=555&vel_oldal=0")
for u in (u_a, u_b):
    r_ = a.local_path(u, "text/html")
    os.makedirs(os.path.dirname(os.path.join(mir, r_)), exist_ok=True)
    open(os.path.join(mir, r_), "w", encoding="utf-8").write(twice.replace("Felhasznalo_ID=12185", "Felhasznalo_ID=555"))
    db.add(u, "page", "t")
    db.c.execute("UPDATE urls SET status='done', path=?, ctype='text/html' WHERE url=?", (r_, u))
db.c.commit()
ph2, us2, pg2, _ = a.collect_user_opinions(site, db, a.Store(mir, None))
ops555 = [o for o in ph2[128463]["opinions"] if o["rater_id"] == 555]
assert len(ops555) == 2, len(ops555)                           # a két azonos hozzászólás megmarad, a másolat-oldal nem duplázza

# mintavétel (--limit): a meglévő fotóoldal véleményeit összeveti a véleményoldalakkal; hamis véleményoldal-egyezés: a 12185-ös felhasználó
# "Fruzs"-ként is szerepel az egyik véleményben -> egyezés-osztályok (azonos, egyik a másik eleje, eltérő) számolása
u_ph2 = n("https://fotozz.hu/fotot_megmutat?Foto_ID=178255")
rel_ph2 = a.local_path(u_ph2, "text/html")
os.makedirs(os.path.dirname(os.path.join(mir, rel_ph2)), exist_ok=True)
open(os.path.join(mir, rel_ph2), "wb").write(open(os.path.join(os.path.dirname(__file__), "fixtures", "foto_178255.html"), "rb").read())
db.add(u_ph2, "page", "t")
db.c.execute("UPDATE urls SET status='done', path=?, ctype='text/html' WHERE url=?", (rel_ph2, u_ph2))
db.c.commit()
import io, contextlib
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    a.cmd_deleted(site, db, a.Store(mir, None), os.path.join(tmp, "out"), types.SimpleNamespace(limit=5))
assert "lefedettség (mintában 1 fotóoldal, 4 vélemény): véleményoldalon megvan 0" in buf.getvalue(), buf.getvalue()
print("minden teszt rendben")

# moderátor kivonta a pontot
assert a.split_withdrawn("Felföldi úr asszisztálása kiváló ,fotónak gyenge .\nPont kivonva!") == ("Felföldi úr asszisztálása kiváló ,fotónak gyenge .", True)
assert a.split_withdrawn("Szép kép.") == ("Szép kép.", False)
_h = ('<div class="header"><span><a href="fotot_megmutat?Foto_ID=5">Cím</a></span> (0)</div><div class="opinionphoto"><img src="/r/thumbnail/fotozz_5.jpg"></div>'
      '<div class="opiniontoevaluate">Gyenge kép.<br><span style="color:red">Pont kivonva!</span></div>')
_e = a.parse_user_opinions(_h)[1][0]
assert _e["text"] == "Gyenge kép." and _e["point"] is None and _e["point_withdrawn"] is True, _e
print("ok withdrawn")

_h3 = _h.replace("Gyenge kép.", "<11 Szia, jó kép")
assert a.parse_user_opinions(_h3)[1][0]["text"].startswith("<11 Szia"), a.parse_user_opinions(_h3)[1][0]["text"]
print("ok lt")

_o = lambda pt=None, rp=None, tx="Ütős.", rid=1: {"rater_id": rid, "rater": "L", "text": tx, "point": pt, "point_withdrawn": False, "reply_by": "m" if rp else None, "reply": rp}
_m, _r = a.merge_dup_opinions([_o(), _o(), _o("5"), _o("5", "Köszi!"), _o(tx="Más."), _o(tx="Ütős.", rid=2)])
assert _r == 3 and len(_m) == 3 and _m[0]["point"] == "5" and _m[0]["reply"] == "Köszi!", (_r, _m)
_m, _r = a.merge_dup_opinions([_o("4"), _o("5")])      # ellentmondó pontszám: marad külön
assert _r == 0 and len(_m) == 2
print("ok merge")

# pótoldal (nyers, az eredeti oldal alakjában)
_site = a.SITES["fotozz"]
_B = "https://fotozz.hu/"
_pm = {a.norm(_site, p, _B): "x" for p in ("/r/thumbnail/fotozz_5.jpg", "/alma", "/medpress")}
_ph = {"title": "Cím <b>", "avg_text": "4,98", "thumb": None, "uploaders": ["medpress"], "opinions": [
    {"rater_id": 2, "rater": "Zed", "text": "Jó.\nSzép.", "point": "5", "point_withdrawn": False, "reply_by": "medpress", "reply": "Köszi!"},
    {"rater_id": 1, "rater": "alma", "text": "Gyenge.", "point": None, "point_withdrawn": True, "reply_by": None, "reply": None}]}
_raw = a.deleted_page_raw(_site, 5, _ph, _pm)
assert "Cím &lt;b&gt;" in _raw and 'class="right average"><strong>4,98' in _raw
assert '<a href="/medpress">medpress</a>' in _raw and "Zed" in _raw                    # a feltöltő linkje
assert '<a href="/alma">alma</a>' in _raw
assert _raw.index(">alma<") < _raw.index(">Zed<")                                        # véleményezők név szerint
assert "adott pontszám: <strong>5</strong>" in _raw and "Pont kivonva!" in _raw and "Jó.<br />" in _raw
assert 'src="/r/thumbnail/fotozz_5.jpg"' in _raw and ">Törölt kép</p>" in _raw and "<span>Törölt kép</span>" not in _raw and 'class="message"' not in _raw
assert "KÖZEPES" not in _raw                                                            # original nélkül nincs mit megnyitni
_pm_o = dict(_pm); _pm_o[a.norm(_site, "/r/original/fotozz_5.jpg", _B)] = "y"
_raw_o = a.deleted_page_raw(_site, 5, _ph, _pm_o)
assert "KÖZEPES" in _raw_o and "EREDETI" in _raw_o and 'src="/r/original/fotozz_5.jpg"' in _raw_o and _raw_o.count('target="_blank"') == 3
_tpl = open(os.path.join(os.path.dirname(__file__), "fixtures", "foto_178255.html"), encoding="utf-8").read()
_raw2 = a.deleted_page_raw(_site, 5, _ph, _pm, _tpl)
assert 'id="center-content"' in _raw2 and "Fruzs" not in _raw2 and "<title>Cím &lt;b&gt; - FOTÓZZ!hu</title>" in _raw2
print("ok page")

# elrendezés
_paths = ["d/fotozz_%d.jpg" % i for i in range(1, 5001)] + ["d/x.html", "kicsi/a.html"]
_lay, _sch = a.build_layout(_paths + ["d/index.html"], limit=2000)
assert "d/index.html" not in _lay                                              # a főoldal marad a mappa gyökerében
_lay, _sch = a.build_layout(_paths, limit=2000)
assert _sch == {"d": "md5-2"} or _sch == {"d": "ezres"}, _sch                # x.html szám nélkül -> md5
assert "kicsi/a.html" not in _lay and _lay["d/fotozz_69.jpg"].endswith("/fotozz_69.jpg")
_lay, _sch = a.build_layout(["d/fotozz_%d.jpg" % i for i in range(1, 5001)], limit=2000)
assert _sch == {"d": "ezres"} and _lay["d/fotozz_69.jpg"] == "d/_000000/fotozz_69.jpg" and _lay["d/fotozz_4500.jpg"] == "d/_004000/fotozz_4500.jpg"
print("ok layout")

# JPEG méret és köztes méretek helyettesítése
import struct as _st
_jpg = b"\xff\xd8" + b"\xff\xe0" + _st.pack(">H", 16) + b"JFIF\x00" + b"\x01\x01\x00\x00\x01\x00\x01\x00\x00" \
       + b"\xff\xc0" + _st.pack(">HBHHB", 11, 8, 480, 640, 3) + b"\x00" * 20
assert a.jpeg_size(_jpg) == (640, 480), a.jpeg_size(_jpg)
assert a.jpeg_size(b"nem jpeg") is None
_h = "https://fotozz.hu"
_p = {_h + "/r/normal/fotozz_1.jpg": "n1", _h + "/r/original/fotozz_1.jpg": "o1", _h + "/r/normal/fotozz_2.jpg": "n2",
      _h + "/r/thumbnail/fotozz_1.jpg": "t1"}
_al = a.plan_aliases(a.SITES["fotozz"], _p)
assert _al == {_h + "/r/normal/fotozz_1.jpg": ("n1", _h + "/r/original/fotozz_1.jpg")}, _al      # a 2-esnek nincs original: marad a normal
assert a.plan_aliases(a.SITES["pixinfo"], _p) == {}
print("ok alias")

# végponttól végpontig: fotónként egy mappa, normal helyett original, nézőoldal
import tempfile
_tmp = tempfile.mkdtemp()
_mir = os.path.join(_tmp, "mirror")
_site = dict(a.SITES["fotozz"])
_u = lambda p: a.norm(_site, p, "https://fotozz.hu/")
_page = open(os.path.join(os.path.dirname(__file__), "fixtures", "foto_178255.html"), encoding="utf-8").read()
assert "</body>" in _page
_page = _page.replace("</body>", '<a class="at" href="http://www.addthis.com/bookmark.php?v=250&amp;username=pixinfo">megosztás</a>'
                      '<a href="/fotot_megmutat?Foto_ID=777">HIANYZO</a><a href="fotot_megmutat?Foto_ID=888">SZELLEM</a></body>').encode("utf-8")
_files = {
    "fotozz.hu/fotot_megmutat__q_Foto_ID=178255.html": (_u("/fotot_megmutat?Foto_ID=178255"), _page, "text/html"),
    "fotozz.hu/teljes_kepet_mutat__q_Foto_ID=178255.html": (_u("/teljes_kepet_mutat?Foto_ID=178255"), b"<html><body>teljes</body></html>", "text/html"),
    "fotozz.hu/r/normal/fotozz_178255.jpg": (_u("/r/normal/fotozz_178255.jpg"), _jpg, "image/jpeg"),
    "fotozz.hu/r/original/fotozz_178255.jpg": (_u("/r/original/fotozz_178255.jpg"), b"ORIG1", "image/jpeg"),
    "fotozz.hu/r/thumbnail/fotozz_178255.jpg": (_u("/r/thumbnail/fotozz_178255.jpg"), b"T1", "image/jpeg"),
    "fotozz.hu/r/thumbnail/fotozz_9.jpg": (_u("/r/thumbnail/fotozz_9.jpg"), b"T9", "image/jpeg"),
    "fotozz.hu/r/original/fotozz_888.jpg": (_u("/r/original/fotozz_888.jpg"), b"ORIG888", "image/jpeg"),
    "fotozz.hu/felhasznalo_oldala__q_Felhasznalo_ID=5.html": (_u("/felhasznalo_oldala?Felhasznalo_ID=5"),
        '<html><body><div class="fPageHeader"><span>Fruzs (4,1)</span></div><div class="wideBox"><div class="subheader"><div class="text">A FELHASZNÁLÓ ÁLTAL FELTÖLTÖTT KÉPEK</div></div>'
        '<table class="fourPhotosInRow"><tr><td class="photoCell">x</td></tr></table></div></body></html>'.encode("utf-8"), "text/html"),
    "fotozz.hu/Fruzs.html": (_u("/Fruzs"), b"<html><body>Fruzs</body></html>", "text/html"),
}
_db = a.DB(os.path.join(_tmp, "state.sqlite"))
for rel, (u, data, ct) in _files.items():
    os.makedirs(os.path.dirname(os.path.join(_mir, rel)), exist_ok=True)
    open(os.path.join(_mir, rel), "wb").write(data)
    _db.c.execute("INSERT INTO urls(url,kind,status,ctype,path) VALUES(?,?,?,?,?)", (u, "page", "done", ct, rel))
_db.c.commit()
os.makedirs(os.path.join(_tmp), exist_ok=True)
open(os.path.join(_tmp, "deleted_photos.json"), "w", encoding="utf-8").write(json.dumps({"users": {}, "photos": {"9": {
    "title": "Törölt", "avg_text": "3,5", "thumb": None, "uploaders": ["Fruzs"], "opinions": [
        {"rater_id": 1, "rater": "Fruzs", "text": "Szép.", "point": "5", "point_withdrawn": False, "reply_by": None, "reply": None}]}}}))
_out = os.path.join(_tmp, "out")
a.cmd_rewrite(_site, _db, a.Store(_mir, None), _tmp, _out, jobs=1)
_dir = os.path.join(_out, "fotozz.hu/foto/_178000")
assert sorted(os.listdir(_dir)) == ["178255-original.jpg", "178255-thumb.jpg", "178255.html"], os.listdir(_dir)      # oldal + képek egymás mellett
assert not os.path.exists(os.path.join(_out, "fotozz.hu/r/normal")) and not os.path.exists(os.path.join(_out, "fotozz.hu/teljes_kepet_mutat__q_Foto_ID=178255.html"))
_h = open(os.path.join(_dir, "178255.html"), encoding="utf-8").read()
assert 'src="178255-original.jpg"' in _h and 'width="640"' in _h and "onclick" not in _h.lower() and "window.open" not in _h, _h
assert "addthis" not in _h and "megosztás" not in _h                       # a megosztás-gomb elmarad
assert "<a" in _h and ">HIANYZO</a>" not in _h and "<span" in _h and ">HIANYZO</span>" in _h     # nem létező cél: sima szöveg
assert "Foto_ID=777" not in _h and 'title="a hivatkozott oldal nincs a mentésben"' in _h
assert "foto/_000000/888-original.jpg" in _h, _h                       # a fotó nélküli, de eredetit őrző hivatkozás a nézegetőre mutat
assert _h.count("_kep.html?f=") == 4, _h                                   # kép, KÖZEPES, EREDETI + a fotó nélküli, de eredetit őrző hivatkozás
assert "../../_kep.html?f=foto/_178000/178255-original.jpg&amp;w=640" in _h or "../../_kep.html?f=foto/_178000/178255-original.jpg&w=640" in _h, _h
assert 'href="../../_kep.html?f=foto/_178000/178255-original.jpg"' in _h
assert _h.count('target="_blank"') >= 3                                  # EREDETI: teljes méret
assert os.path.exists(os.path.join(_out, "fotozz.hu/_kep.html")) and "URLSearchParams" in open(os.path.join(_out, "fotozz.hu/_kep.html")).read()
_ul = open(os.path.join(_out, "fotozz.hu/felhasznalo_oldala__q_Felhasznalo_ID=5.html"), encoding="utf-8").read()
assert '<a href="foto/_000000/9.html"><s>Törölt</s></a>' in _ul and 'src="foto/_000000/9-thumb.jpg"' in _ul, _ul      # a törölt fotó a feltöltő listáján, élő linkkel
assert "<span" not in _ul.split("fourPhotosInRow")[1]
_d = os.path.join(_out, "fotozz.hu/foto/_000000")
assert sorted(os.listdir(_d)) == ["888-original.jpg", "9-thumb.jpg", "9.html"], os.listdir(_d)                              # a törölt fotó oldala is ott van
_dh = open(os.path.join(_d, "9.html"), encoding="utf-8").read()
assert "Törölt" in _dh and 'src="9-thumb.jpg"' in _dh and "Szép." in _dh and "Törölt kép" in _dh
assert 'href="../../Fruzs.html"' in _dh, _dh                              # a feltöltő linkje
print("ok e2e alias")

# a statikus archívumban értelmetlen elemek
_pg = ("<html><body><div id='left'><div class='box'><h2>BELÉPÉS</h2><form><input name='n'><input type='password' name='p'></form>"
       "<a href='/regisztral'>REGISZTRÁCIÓ</a></div><div class='box'><a href='/'>Főoldal</a></div></div>"
       "<div id='center-content'><div class='message'>A képek értékeléséhez be kell lépnie! <a href='/belep'>BELÉPÉS</a></div>"
       "<div class='message'>Ez a fotó törölve lett.</div><div class='opinion'>Szép.</div></div>"
       "<div id='right'><div>hirdetés</div><div class='fb'><a href='https://www.facebook.com/fotozz'>Lájkold</a></div><p>marad</p></div></body></html>")
_s = a.BeautifulSoup(_pg, "html.parser")
_n = a.strip_chrome(_s)
_o = str(_s)
assert "BELÉPÉS" not in _o and "password" not in _o and "REGISZTRÁCIÓ" not in _o, _o        # belépődoboz + a felhívás
assert "Főoldal" in _o                                                                   # a menü marad
assert "be kell lépnie" not in _o and "Ez a fotó törölve lett." in _o and "Szép." in _o   # a saját megjegyzés marad
assert "facebook" not in _o and "hirdetés" not in _o and "<p>marad</p>" in _o
assert _n == {"belépésfelhívás": 1, "belépődoboz": 1, "hirdetés": 1, "facebook": 1}, _n
_s2 = a.BeautifulSoup("<div id='left'><div class='box loginbox'><form>x</form></div><ul id='mainMenu'><li>FŐOLDAL</li></ul></div>"
                      "<div id='center-content'><div class='wideBox'><div id='div-gpt-ad-1-0'><script>googletag.display('x')</script></div>"
                      "<div class='opinion'>Szép.</div></div></div><script src='//securepubads.g.doubleclick.net/tag/js/gpt.js'></script>", "html.parser")
_n2 = a.strip_chrome(_s2)
_o2 = str(_s2)
assert "loginbox" not in _o2 and "FŐOLDAL" in _o2 and "div-gpt-ad" not in _o2 and "doubleclick" not in _o2 and "Szép." in _o2, _o2
assert _n2 == {"belépődoboz": 1, "hirdetés": 2}, _n2                      # hirdetési hely + szkript
print("ok strip")

# minta: csak a törölt fotó oldala és képei
_out_s = os.path.join(_tmp, "out_sample")
a.cmd_rewrite(_site, _db, a.Store(_mir, None), _tmp, _out_s, jobs=1, limit=1)
assert os.path.exists(os.path.join(_out_s, "fotozz.hu/foto/_000000/9.html"))
assert os.path.exists(os.path.join(_out_s, "fotozz.hu/foto/_000000/9-thumb.jpg"))
assert sorted(os.listdir(os.path.join(_out_s, "fotozz.hu/foto/_178000"))) == ["178255-original.jpg", "178255-thumb.jpg", "178255.html"]   # a nem törölt is bekerül
print("ok sample")

_s3 = a.BeautifulSoup("<body><div id='pnlinkbar'><a href='http://milc.hu/'>MILC rendszerek</a></div><div id='layout'>Tartalom</div></body>", "html.parser")
assert a.strip_chrome(_s3) == {"felső sáv": 1} and "MILC" not in str(_s3) and "Tartalom" in str(_s3)
print("ok topbar")

# kódolás: UTF-8 törzs hibás iso-8859-2 meta mellett -> a kimenet UTF-8, helyes ékezetekkel
_enc = ('<html><head><meta http-equiv="Content-Type" content="text/html; charset=iso-8859-2"><title>Főoldal</title></head>'
        '<body><p>Fotók, ŐŰ őű</p></body></html>').encode("utf-8")
_tmp2 = tempfile.mkdtemp()
_mir2 = os.path.join(_tmp2, "mirror")
os.makedirs(os.path.join(_mir2, "fotozz.hu"))
open(os.path.join(_mir2, "fotozz.hu/enc.html"), "wb").write(_enc)
_db2 = a.DB(os.path.join(_tmp2, "state.sqlite"))
_db2.c.execute("INSERT INTO urls(url,kind,status,ctype,path) VALUES(?,?,?,?,?)", (a.norm(_site, "/enc", "https://fotozz.hu/"), "page", "done", "text/html", "fotozz.hu/enc.html"))
_db2.c.commit()
a.cmd_rewrite(_site, _db2, a.Store(_mir2, None), _tmp2, os.path.join(_tmp2, "o"), jobs=1)
_eh = open(os.path.join(_tmp2, "o/fotozz.hu/enc.html"), encoding="utf-8").read()
assert "Fotók, ŐŰ őű" in _eh and "<title>Főoldal</title>" in _eh and "iso-8859-2" not in _eh and '<meta charset="utf-8"/>' in _eh, _eh
print("ok enc")

# a szövegben álló hivatkozás megmarad
_r = a.rich_text('Tetszik. <a href="http://x.hu/a?b=1&amp;c=2" target="_blank">itt megtekinthető</a>.<br/>Köszi!<br>A képre adott pontszám: 4,5')
assert _r == 'Tetszik. <a href="http://x.hu/a?b=1&amp;c=2">itt megtekinthető</a>.<br />Köszi!', _r
assert a.rich_text("Szép.<br>Pont kivonva!") == "Szép." and a.rich_text("<b>kövér</b> <script>x</script>") == "kövér x"
_ents = a.parse_user_opinions('<div class="header"><span><a href="fotot_megmutat?Foto_ID=5">C</a></span> (0)</div>'
                              '<div class="opinionphoto"><img src="/r/thumbnail/fotozz_5.jpg"></div>'
                              '<div class="opiniontoevaluate">Feldolgoztam: <a href="/valaki">itt</a></div>')[1]
assert _ents[0]["html"] == 'Feldolgoztam: <a href="/valaki">itt</a>' and _ents[0]["text"] == "Feldolgoztam: itt"
_ph2 = dict(_ph); _ph2["opinions"] = [dict(_ph["opinions"][0], html='Nézd: <a href="/alma">itt</a>')]
assert 'Nézd: <a href="/alma">itt</a>' in a.deleted_page_raw(_site, 5, _ph2, _pm)
print("ok links")
