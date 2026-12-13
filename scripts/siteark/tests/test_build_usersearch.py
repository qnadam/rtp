import os, subprocess, sys, tempfile, json
sc = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build_usersearch.py")
d = tempfile.mkdtemp()
os.makedirs(f"{d}/fotozz.hu/html/_90"); os.makedirs(f"{d}/fotozz.hu/html/_aa")
row = lambda h, n, c: f'<tr>\n<td class="name">\n<a href="{h}"> {n}</a>\n</td>\n<td class="number">\n  {c}\n</td>\n<td class="number">0/0</td></tr>\n'
page = lambda rows: '<form><td class="center">\n 1/5\n\n   |\n   <label for="felhasznalok_ugras">Oldal:<input name="felhasznalok_ugras" value=""/></label>\n<input class="button" name="felhasznalok_ok" type="submit" value="UGRÁS"/>\n</td></form>\n<table cellspacing="0" class="users" summary="x">\n<tr><th>NÉV</th></tr>\n' + rows + '</table>'
open(f"{d}/fotozz.hu/html/_90/felhasznalok_listaja.html", "w", encoding="utf-8").write(page(row("../_8c/Árpi.html", "Árpi &amp; Co", 5) + row("../_06/Bela.html", "Béla", 0)))
open(f"{d}/fotozz.hu/html/_aa/felhasznalok_listaja__q_felhasznalok_oldal=1.html", "w", encoding="utf-8").write(page(row("../_01/Cili.html", "Cili", 2)))
open(f"{d}/fotozz.hu/html/_aa/felhasznalok_listaja__q_betu=B_felhasznalok_oldal=0.html", "w", encoding="utf-8").write(page(row("../_06/Bela.html", "Béla", 0)))
for dry in ("--dry", ""):
    subprocess.check_call([sys.executable, sc, "--root", d] + ([dry] if dry else []))
p = open(f"{d}/fotozz.hu/html/_90/felhasznalok_listaja.html", encoding="utf-8").read()
assert p.count('id="usersearch"') == 1 and p.index('id="usersearch"') < p.index('class="users"'), p
b = open(f"{d}/fotozz.hu/html/_aa/felhasznalok_listaja__q_betu=B_felhasznalok_oldal=0.html", encoding="utf-8").read()
assert 'id="usersearch"' in b
os.makedirs(f"{d}/fotozz.hu/html/_5a")
open(f"{d}/fotozz.hu/html/_5a/Marla_Singer.html", "w", encoding="utf-8").write("<html><head><title>Marla_Singer fotói - FOTÓZZ!hu</title></head></html>")
open(f"{d}/fotozz.hu/html/_5a/felhasznalo_oldala__q_Felhasznalo_ID=6822.html", "w", encoding="utf-8").write("<html><head><title>Marla_Singer fotói - FOTÓZZ!hu</title></head></html>")
open(f"{d}/fotozz.hu/html/_5a/felhasznalo_oldala__q_Felhasznalo_ID=77.html", "w", encoding="utf-8").write("<html><head><title>Csak Azonosito fotói - FOTÓZZ!hu</title></head></html>")
subprocess.check_call([sys.executable, sc, "--root", d])        # újrafuttatás: nem duplikál
assert open(f"{d}/fotozz.hu/html/_90/felhasznalok_listaja.html", encoding="utf-8").read().count('id="usersearch"') == 1
js = open(f"{d}/fotozz.hu/_users.js", encoding="utf-8").read()
data = json.loads(js[len("window.USERSEARCH="):-2])
assert data == [["Árpi & Co", "html/_8c/Árpi.html", 5], ["Béla", "html/_06/Bela.html", 0], ["Cili", "html/_01/Cili.html", 2],
                ["Csak Azonosito", "html/_5a/felhasznalo_oldala__q_Felhasznalo_ID=77.html", None], ["Marla_Singer", "html/_5a/Marla_Singer.html", None]], data
assert "&nbsp;Felhasználó keresése" in open(f"{d}/fotozz.hu/html/_90/felhasznalok_listaja.html", encoding="utf-8").read()
assert os.path.exists(f"{d}/fotozz.hu/_usersearch.js")
pf = f"{d}/fotozz.hu/html/_aa/felhasznalok_listaja__q_felhasznalok_oldal=1.html"
old = open(pf, encoding="utf-8").read().replace("&nbsp;Felhasználó", "Felhasználó")
open(pf, "w", encoding="utf-8").write(old)
subprocess.check_call([sys.executable, sc, "--root", d])        # a régi doboz frissül
x = open(pf, encoding="utf-8").read()
assert "&nbsp;Felhasználó" in x and x.count('id="usersearch"') == 1
assert "UGRÁS" not in x and "felhasznalok_ugras" not in x and "1/5" in x, x
print("ok")
