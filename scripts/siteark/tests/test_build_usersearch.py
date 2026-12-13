import os, subprocess, sys, tempfile, json
sc = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build_usersearch.py")
d = tempfile.mkdtemp()
os.makedirs(f"{d}/fotozz.hu/html/_90"); os.makedirs(f"{d}/fotozz.hu/html/_aa")
row = lambda h, n, c: f'<tr>\n<td class="name">\n<a href="{h}"> {n}</a>\n</td>\n<td class="number">\n  {c}\n</td>\n<td class="number">0/0</td></tr>\n'
page = lambda rows: '<form></form>\n<table cellspacing="0" class="users" summary="x">\n<tr><th>NÉV</th></tr>\n' + rows + '</table>'
open(f"{d}/fotozz.hu/html/_90/felhasznalok_listaja.html", "w", encoding="utf-8").write(page(row("../_8c/Árpi.html", "Árpi &amp; Co", 5) + row("../_06/Bela.html", "Béla", 0)))
open(f"{d}/fotozz.hu/html/_aa/felhasznalok_listaja__q_felhasznalok_oldal=1.html", "w", encoding="utf-8").write(page(row("../_01/Cili.html", "Cili", 2)))
open(f"{d}/fotozz.hu/html/_aa/felhasznalok_listaja__q_betu=B_felhasznalok_oldal=0.html", "w", encoding="utf-8").write(page(row("../_06/Bela.html", "Béla", 0)))
for dry in ("--dry", ""):
    subprocess.check_call([sys.executable, sc, "--root", d] + ([dry] if dry else []))
p = open(f"{d}/fotozz.hu/html/_90/felhasznalok_listaja.html", encoding="utf-8").read()
assert p.count('id="usersearch"') == 1 and p.index('id="usersearch"') < p.index('class="users"'), p
b = open(f"{d}/fotozz.hu/html/_aa/felhasznalok_listaja__q_betu=B_felhasznalok_oldal=0.html", encoding="utf-8").read()
assert 'id="usersearch"' in b
subprocess.check_call([sys.executable, sc, "--root", d])        # újrafuttatás: nem duplikál
assert open(f"{d}/fotozz.hu/html/_90/felhasznalok_listaja.html", encoding="utf-8").read().count('id="usersearch"') == 1
js = open(f"{d}/fotozz.hu/_users.js", encoding="utf-8").read()
data = json.loads(js[len("window.USERSEARCH="):-2])
assert data == [["Árpi & Co", "html/_8c/Árpi.html", 5], ["Béla", "html/_06/Bela.html", 0], ["Cili", "html/_01/Cili.html", 2]], data
assert os.path.exists(f"{d}/fotozz.hu/_usersearch.js")
print("ok")
