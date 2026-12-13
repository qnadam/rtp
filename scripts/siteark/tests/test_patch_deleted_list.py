import os, subprocess, sys, tempfile
sc = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "patch_deleted_list.py")
d = tempfile.mkdtemp(); os.makedirs(f"{d}/fotozz.hu/html/_aa"); os.makedirs(f"{d}/fotozz.hu/foto/_1000")
real = '<html><body><div class="image"><a>x</a></div></body></html>'
fake = '<html><p style="color:#c00;font-weight:bold;margin:8px 0 0">Törölt kép</p></html>'
open(f"{d}/fotozz.hu/foto/_1000/1.html", "w").write(real)      # már valódi oldal -> kikerül
open(f"{d}/fotozz.hu/foto/_1000/2.html", "w").write(fake)      # még pótoldal -> marad
def cell(i):
    h = f"../../foto/_1000/{i}.html"
    return (f'<a href="{h}"><img class="imageThumb" src="t{i}.jpg" alt=""/></a>',
            f'<ul class="photoData"><li><strong><a href="{h}"><s>T{i}</s></a></strong></li><li style="color:#c00;font-weight:bold">törölt kép</li></ul>')
cs = [cell(1), cell(2)]
pc = ["photoCell photoMiddleCell"] * 3 + ["photoCell"]; dc = ["dataCell dataMiddleCell"] * 3 + ["dataCell"]
part = cs + [("", "")] * 2
rows = "<tr>" + "".join('<td class="%s">%s</td>' % (pc[k], part[k][0]) for k in range(4)) + "</tr>" + \
       "<tr>" + "".join('<td class="%s">%s</td>' % (dc[k], part[k][1]) for k in range(4)) + "</tr>"
normal = "<tr>" + "".join('<td class="%s"><a href="n%d.html"><img src="n.jpg"/></a></td>' % (pc[k], k) for k in range(4)) + "</tr>" + \
         "<tr>" + "".join('<td class="%s"><ul><li>N%d</li></ul></td>' % (dc[k], k) for k in range(4)) + "</tr>"
open(f"{d}/fotozz.hu/html/_aa/user.html", "w").write(f"<html><table class=\"fourPhotosInRow\">{normal}{rows}</table><p>vége</p></html>")
subprocess.check_call([sys.executable, sc, "--root", d])
out = open(f"{d}/fotozz.hu/html/_aa/user.html").read()
assert "T1<" not in out and "T2<" in out and "<p>vége</p>" in out, out
assert out.count("törölt kép</li>") == 1 and "N0" in out and "N3" in out and out.count("<tr>") == 4, out
subprocess.check_call([sys.executable, sc, "--root", d])     # idempotens
assert open(f"{d}/fotozz.hu/html/_aa/user.html").read() == out
# nem utolsó lap: az összes törölt bejegyzés kikerül, a normál sorok maradnak
pg = f'<html><form onsubmit="return chk_lapozo(this,\'fotok\',4)"><input name="fotok_oldal" type="hidden" value="1"/></form><table class="fourPhotosInRow">{normal}{rows}</table></html>'
open(f"{d}/fotozz.hu/html/_aa/mid.html", "w").write(pg)
subprocess.check_call([sys.executable, sc, "--root", d])
m = open(f"{d}/fotozz.hu/html/_aa/mid.html").read()
assert "törölt kép" not in m and "N0" in m and m.count("<tr>") == 2, m
print("ok")
