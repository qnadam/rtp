import os, sys, json, subprocess, tempfile
here = os.path.dirname(os.path.abspath(__file__))
script = os.path.join(here, "..", "patch_pager.py")
t = tempfile.mkdtemp()
def w(rel, s=""):
    p = os.path.join(t, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w", encoding="utf-8").write(s)
def page(cur):
    pager = ('<div class="page-nav"><a class="facetwp-page page" data-page="1"><i class="ic"></i></a><a class="facetwp-page page" data-page="1">1</a>'
             '<span class="current">%d</span><a class="facetwp-page page" data-page="3">3</a><a class="facetwp-page page" data-page="240">240</a></div>' % cur)
    j = json.dumps({"prefix": "fwp_", "preload_data": {"facets": {}, "pager": pager}})
    return ('<html><head><script src="/wp/facetwp/assets/js/dist/front.min.js"></script><script>\nwindow.FWP_JSON = %s;\nwindow.FWP_HTTP = {"get":[]};\n</script></head>'
            '<body><div class="pixinfo-facets"></div><div class="facetwp-pager"></div><div class="facetwp-template"><h3 class="entry-title">x</h3></div></body></html>' % j)
w("pixinfo.com/cikkek/index.html", page(1))
w("pixinfo.com/cikkek/page/2/index.html", page(2))
w("pixinfo.com/cikkek/page/3/index.html", "<p>3</p>")
r = subprocess.run([sys.executable, "-I", script, "--root", t, "--only", "pixinfo.com", "--jobs", "2"], capture_output=True, text=True)
assert r.returncode == 0, r.stderr
p2 = open(os.path.join(t, "pixinfo.com/cikkek/page/2/index.html")).read()
assert p2.count('href="../../index.html"') == 2 and 'href="../3/index.html"' in p2, p2
assert "data-page=\"240\"" not in p2 and ">240<" in p2, p2                      # a hiányzó cél: sima szöveg
assert "FWP_JSON" not in p2 and "FWP_HTTP" not in p2 and "front.min.js" not in p2 and ".pixinfo-facets,.facetwp-sort" in p2, p2
assert 'class="facetwp-template"><h3 class="entry-title">x</h3>' in p2, p2         # a lista megmarad
assert 'href="page/3/index.html"' in open(os.path.join(t, "pixinfo.com/cikkek/index.html")).read()
r2 = subprocess.run([sys.executable, "-I", script, "--root", t, "--only", "pixinfo.com"], capture_output=True, text=True)
assert "javított oldal 0" in r2.stdout, r2.stdout
print("ok")
