import os, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__))
sc = os.path.join(here, "..", "patch_userpager.py")
d = tempfile.mkdtemp(); os.makedirs(f"{d}/fotozz.hu/html/_dd"); os.makedirs(f"{d}/maps/fotozz"); os.makedirs(f"{d}/fotozz.hu/html/_aa")
open(f"{d}/maps/fotozz/urlmap.tsv", "w").write(
    "https://fotozz.hu/felhasznalo_oldala?Felhasznalo_ID=70098\tfotozz.hu/html/_aa/felhasznalo_oldala__q_Felhasznalo_ID=70098.html\n"
    "https://fotozz.hu/felhasznalo_oldala?Felhasznalo_ID=70098&fotok_oldal=1\tfotozz.hu/html/_bb/felhasznalo_oldala__q_Felhasznalo_ID=70098_fotok_oldal=1.html\n"
    "https://fotozz.hu/felhasznalo_oldala?Felhasznalo_ID=70098&fotok_oldal=8\tfotozz.hu/html/_cc/felhasznalo_oldala__q_Felhasznalo_ID=70098_fotok_oldal=8.html\n")
D = '<span class="button" title="a hivatkozott oldal nincs a mentésben">%s</span>'
open(f"{d}/fotozz.hu/html/_dd/Az_r.html", "w").write(
    '<a href="../_54/felhasznalo_adatai__q_Felhasznalo_ID%3D70098.html">ADATOK</a>'
    '<form onsubmit="return chk_lapozo(this,\'fotok\',9)"><input name="fotok_oldal" type="hidden" value="0"/>'
    + D % "KÖVETKEZŐ" + D % "UTOLSÓ" + "</form>")
subprocess.check_call([sys.executable, sc, "--root", d, "--maps", f"{d}/maps"])
o = open(f"{d}/fotozz.hu/html/_dd/Az_r.html").read()
assert 'href="../_bb/felhasznalo_oldala__q_Felhasznalo_ID%3D70098_fotok_oldal%3D1.html">KÖVETKEZŐ</a>' in o.replace("=", "%3D") or "_bb/" in o, o
assert "_cc/" in o and "nincs a mentésben" not in o, o
before = o
subprocess.check_call([sys.executable, sc, "--root", d, "--maps", f"{d}/maps"])
assert open(f"{d}/fotozz.hu/html/_dd/Az_r.html").read() == before
open(f"{d}/fotozz.hu/html/_dd/kat.html", "w").write(open(f"{d}/fotozz.hu/html/_dd/Az_r.html").read().replace("nincs", "nincs").replace('<a href=', '<a href=', 1))
k = f"{d}/fotozz.hu/html/_dd/felhasznalo_oldala__q_Felhasznalo_ID=70098_Kategoria_ID=19.html"
open(k, "w").write('<a href="../_54/felhasznalo_adatai__q_Felhasznalo_ID%3D70098.html">ADATOK</a><form onsubmit="return chk_lapozo(this,\'fotok\',9)"><input name="fotok_oldal" type="hidden" value="0"/>' + D % "KÖVETKEZŐ" + "</form>")
subprocess.check_call([sys.executable, sc, "--root", d, "--maps", f"{d}/maps"])
assert "nincs a mentésben" in open(k).read()
print("ok")
