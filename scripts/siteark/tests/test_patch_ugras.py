import os, subprocess, sys, tempfile, json
sc = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "patch_ugras.py")
d = tempfile.mkdtemp(); h = f"{d}/fotozz.hu/html"
for b in ("_10", "_20", "_30"):
    os.makedirs(f"{h}/{b}")
w = lambda p, t: open(f"{h}/{p}", "w", encoding="utf-8").write(t)
for i, b in ((0, "_10"), (1, "_20"), (2, "_30")):
    w(f"{b}/felhasznalo_oldala__q_Felhasznalo_ID=7_fotok_oldal={i}.html", "x")
w("_10/felhasznalok_listaja__q_felhasznalok_oldal=0.html", "x"); w("_30/felhasznalok_listaja__q_felhasznalok_oldal=2.html", "x")
van = ('<a href="../_1/Felhasznalo_ID%3D7.html">x</a><form action="#" onsubmit="return chk_lapozo(this,\'fotok\',3)"><input class="pagenum"/></form></body>')
w("_10/Anna.html", van); w("_20/Anna__q_fotok_oldal%3D1_nev%3DAnna.html".replace("%3D", "="), van)
w("_20/Kat.html", van.replace("</form>", '<input name="Kategoria_ID" value="3"/></form>'))
w("_30/Nincs.html", van.replace("Felhasznalo_ID%3D7", "Felhasznalo_ID%3D99"))
subprocess.check_call([sys.executable, sc, "--root", d, "--dry"])
assert not os.path.exists(f"{h}/_ugras.js")
subprocess.check_call([sys.executable, sc, "--root", d])
data = json.loads(open(f"{h}/_ugras.js").read()[len("window.UGRAS="):-2])
assert data["felhasznalo_oldala__q_Felhasznalo_ID=7_fotok_oldal="] == ["_10", "_20", "_30"], data
assert data["felhasznalok_listaja__q_felhasznalok_oldal="] == ["_10", None, "_30"]
a = open(f"{h}/_10/Anna.html", encoding="utf-8").read()
assert "chk_lapozo" not in a and 'ugras(this,"felhasznalo_oldala__q_Felhasznalo_ID=7_fotok_oldal=",3,"../_ugras.js")' in a and a.count("function ugras") == 1
assert "ugras(" in open(f"{h}/_20/Anna__q_fotok_oldal=1_nev=Anna.html", encoding="utf-8").read()
assert "chk_lapozo" in open(f"{h}/_30/Nincs.html", encoding="utf-8").read()      # nincs azonosítós lista: marad
subprocess.check_call([sys.executable, sc, "--root", d])
assert open(f"{h}/_10/Anna.html", encoding="utf-8").read() == a
print("ok")
