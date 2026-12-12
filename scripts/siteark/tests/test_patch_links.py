import os, sys, subprocess, tempfile
here = os.path.dirname(os.path.abspath(__file__))
script = os.path.join(here, "..", "patch_links.py")
t = tempfile.mkdtemp()
maps = os.path.join(t, "maps"); root = os.path.join(t, "web")
os.makedirs(os.path.join(maps, "pixinfo")); os.makedirs(os.path.join(maps, "milc"))
open(os.path.join(maps, "pixinfo", "urlmap.tsv"), "w").write("https://pixinfo.com/cikkek/x/\tpixinfo.com/cikkek/x/index.html\nhttps://pixinfo.com/cikkek/nos\tpixinfo.com/cikkek/nos.html\n")
open(os.path.join(maps, "milc", "urlmap.tsv"), "w").write("https://milc.hu/kep.jpg\tmilc.hu/uploads/kep.jpg\n")
open(os.path.join(maps, "pixinfo", "redirects.tsv"), "w").write("http://pixinfo.com/hirek/2013-06-21_1\thttps://pixinfo.com/cikkek/x///\n")
d = os.path.join(root, "fotozz.hu", "foto", "_0")
os.makedirs(d)
open(os.path.join(d, "1.html"), "w", encoding="utf-8").write(
    '<a href="http://www.pixinfo.com/cikkek/x/?utm=1#k">pix</a> szöveg http://pixinfo.com/cikkek/x/ <img src="https://milc.hu/kep.jpg">'
    ' <a href="https://pixinfo.com/nincs/">nincs</a> <a href="https://fotozz.hu/a">saját</a> <a href="https://pixinfo.com/cikkek/nos/">perjel</a> <a href="http://pixinfo.com/hirek/2013-06-21_1">régi</a>')
open(os.path.join(root, "fotozz.hu", "s.css"), "w").write("a{background:url(https://milc.hu/kep.jpg)}")
r = subprocess.run([sys.executable, "-I", script, "--site", "fotozz", "--root", root, "--maps", maps, "--jobs", "2"], capture_output=True, text=True)
assert r.returncode == 0, r.stderr + r.stdout
h = open(os.path.join(d, "1.html"), encoding="utf-8").read()
assert 'href="../../../pixinfo.com/cikkek/x/index.html#k"' in h, h
assert 'src="../../../milc.hu/uploads/kep.jpg"' in h and "szöveg http://pixinfo.com/cikkek/x/ " in h, h     # a szöveg nem változik
assert 'href="https://pixinfo.com/nincs/"' in h and 'href="https://fotozz.hu/a"' in h, h
assert 'href="../../../pixinfo.com/cikkek/nos.html"' in h, h
assert 'href="../../../pixinfo.com/cikkek/x/index.html"' in h and "2013-06-21_1" not in h, h
assert "url(../milc.hu/uploads/kep.jpg)" in open(os.path.join(root, "fotozz.hu", "s.css")).read()
assert "https://pixinfo.com/nincs/" in open(os.path.join(root, "patch_links_nem_talalt.txt")).read()
# újrafuttatás: nincs változás
r2 = subprocess.run([sys.executable, "-I", script, "--site", "fotozz", "--root", root, "--maps", maps], capture_output=True, text=True)
assert "javított fájl 0" in r2.stdout, r2.stdout
print("ok")
# --- tartalék keresések: %xx-írásmód, megjelenítési paraméterek (a pixinfo hivatkozik a fotozz/milc felé)
os.makedirs(os.path.join(maps, "fotozz"))
open(os.path.join(maps, "fotozz", "urlmap.tsv"), "w").write("https://fotozz.hu/kategoria_oldala?Kategoria_ID=73\tfotozz.hu/html/_7c/k73.html\nhttps://fotozz.hu/a(b)\tfotozz.hu/ab.html\n")
d2 = os.path.join(root, "pixinfo.com", "x"); os.makedirs(d2)
open(os.path.join(d2, "2.html"), "w").write('<a href="http://fotozz.hu/a%28b%29">a</a><a href="http://fotozz.hu/kategoria_oldala?Kategoria_ID=73&ri=dn&fotok_new_tetel=80">b</a><a href="http://fotozz.hu/kategoria_oldala?Kategoria_ID=74&ri=dn">c</a>')
r3 = subprocess.run([sys.executable, "-I", script, "--site", "pixinfo", "--root", root, "--maps", maps], capture_output=True, text=True)
h2 = open(os.path.join(d2, "2.html")).read()
assert 'href="../../fotozz.hu/ab.html"' in h2 and 'href="../../fotozz.hu/html/_7c/k73.html"' in h2 and 'href="http://fotozz.hu/kategoria_oldala?Kategoria_ID=74&ri=dn"' in h2, h2 + r3.stdout + r3.stderr
print("ok2")
open(os.path.join(maps, "fotozz", "urlmap.tsv"), "a").write("https://fotozz.hu/KirRoyal\tfotozz.hu/html/_6d/KirRoyal.html\n")
open(os.path.join(d2, "3.html"), "w").write('<a href="http://fotozz.hu/kirroyal">k</a><a href="http://www.fotozz.hu/kirroyal/">k2</a><a href="http://fotozz.hu/nincs/mar">n</a>')
subprocess.run([sys.executable, "-I", script, "--site", "pixinfo", "--root", root, "--maps", maps], capture_output=True, text=True)
h3 = open(os.path.join(d2, "3.html")).read()
assert h3.count('href="../../fotozz.hu/html/_6d/KirRoyal.html"') == 2 and 'href="http://fotozz.hu/nincs/mar"' in h3, h3
print("ok3")
open(os.path.join(maps, "fotozz", "urlmap.tsv"), "a").write("https://fotozz.hu/Pr%C3%BCcsi\tfotozz.hu/p.html\nhttps://fotozz.hu/Sotto%20Voce\tfotozz.hu/sv.html\n")
open(os.path.join(d2, "4.html"), "w").write('<a href="http://fotozz.hu/Prücsi">p</a><a href="http://fotozz.hu/sotto%20voce">s</a>')
subprocess.run([sys.executable, "-I", script, "--site", "pixinfo", "--root", root, "--maps", maps], capture_output=True, text=True)
h4 = open(os.path.join(d2, "4.html")).read()
assert 'href="../../fotozz.hu/p.html"' in h4 and 'href="../../fotozz.hu/sv.html"' in h4, h4
print("ok4")
