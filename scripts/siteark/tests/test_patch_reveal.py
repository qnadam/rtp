import base64, os, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__))
sc = os.path.join(here, "..", "patch_reveal.py")
d = tempfile.mkdtemp()
os.makedirs(f"{d}/fotozz.hu/foto/_278000"); os.makedirs(f"{d}/maps/fotozz")
open(f"{d}/maps/fotozz/urlmap.tsv", "w").write(
    "https://fotozz.hu/h.rom\tfotozz.hu/html/_aa/h.rom.html\nhttps://fotozz.hu/Ibolya+N%E9meth+\tfotozz.hu/html/_bb/Ibolya_Nemeth.html\n")
jpg = base64.b64encode(b"\xff\xd8JPEG").decode()
open(f"{d}/fotozz.hu/foto/_278000/1.html", "w").write('''<div class="header">
<div class="right average">
</div>
<div class="right username">
   A név csak értékelés után látható
</div>
<span>K</span></div>
<div class="opinion">
<div class="header">
<div class="point"> </div>
<strong>2026. november 25.</strong> |
 11:51 |
 <i><strong>Értékelésig rejtve</strong></i>
</div>
<div class="text">
<p>
 Szia. A...
</p>
<div class="clear"></div>
</div>
</div>
<p>vége</p>''')
open(f"{d}/src.html", "w").write(f'''<div class="right average">
 <strong>-</strong> </div>
 <div class="right username short">
 <a href=https://fotozz.hu/Ibolya+N%E9meth+>Ibolya Németh </a>
 </div>
<div class=opinion>
 <div class=header>
 <div class=point> </div>
 <strong>2026. november 25.</strong> |
 11:51 |
 <strong><a href=https://fotozz.hu/h.rom>h.rom</a>
 </strong>
 </div>
 <div class=text>
 <p>
 <a href=https://fotozz.hu/h.rom class=avatar style=background-image:url(data:image/jpeg;base64,{jpg})></a>
 Szia. A színek szépek, de a kép minősége borzalmas.
 </p>
 <div class=clear></div>
 </div>
 </div>
 <div id=x></div>''')
cmd = [sys.executable, sc, "--root", d, "--maps", f"{d}/maps", "--page", "foto/_278000/1.html", "--src", f"{d}/src.html"]
subprocess.check_call(cmd)
out = open(f"{d}/fotozz.hu/foto/_278000/1.html").read()
assert "Értékelésig rejtve" not in out and "A név csak" not in out, out
assert 'href="../../html/_bb/Ibolya_Nemeth.html">Ibolya Németh' in out, out
assert 'href="../../html/_aa/h.rom.html">h.rom</a>' in out and "minősége borzalmas." in out and "<p>vége</p>" in out, out
assert "<strong>-</strong>" in out and 'url("1-avatar.jpg")' in out, out
assert open(f"{d}/fotozz.hu/foto/_278000/1-avatar.jpg", "rb").read() == b"\xff\xd8JPEG"
assert out.count('class="opinion"') == 1
before = out
subprocess.check_call(cmd)                 # idempotens
assert open(f"{d}/fotozz.hu/foto/_278000/1.html").read() == before
print("ok")
