import os, sys, subprocess, tempfile
here = os.path.dirname(os.path.abspath(__file__))
script = os.path.join(here, "..", "patch_menu.py")
t = tempfile.mkdtemp()
def w(rel, s):
    p = os.path.join(t, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w", encoding="utf-8").write(s)
menu = ('<li><a href="../../fenykepezogep-kereso/index.html"><span class="x"></span>Fényképezőgépek</a></li>'
        '<li><a href="../../fenykepezogep-kereso/index.html">Kereső</a></li>'
        '<li><a href="../../hirek/index.html">Hírek</a></li>')
w("pixinfo.com/cikkek/a/index.html", menu)
w("pixinfo.com/index.html", menu.replace("../../", ""))
r = subprocess.run([sys.executable, "-I", script, "--root", t, "--only", "pixinfo.com", "--from", "fenykepezogep-kereso", "--to", "fenykepezogepek", "--label", "Fényképezőgépek", "--jobs", "2"], capture_output=True, text=True)
assert r.returncode == 0 and "javított fájl 2, átírt menülink 2" in r.stdout, r.stdout + r.stderr
a = open(os.path.join(t, "pixinfo.com/cikkek/a/index.html"), encoding="utf-8").read()
assert '<a href="../../fenykepezogepek/index.html"><span class="x"></span>Fényképezőgépek</a>' in a, a
assert '../../fenykepezogep-kereso/index.html">Kereső<' in a and 'hirek/index.html">Hírek' in a, a          # a többi link marad
r2 = subprocess.run([sys.executable, "-I", script, "--root", t, "--only", "pixinfo.com", "--from", "fenykepezogep-kereso", "--to", "fenykepezogepek", "--label", "Fényképezőgépek"], capture_output=True, text=True)
assert "javított fájl 0" in r2.stdout, r2.stdout
print("ok")
