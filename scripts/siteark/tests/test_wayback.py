import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import siteark as sa

assert sa.wb_url("http://fotomutermek.hu/x") == "http://fotomutermek.hu/x"      # alapból nincs átírás
sa._WB["ts"], sa._WB["hosts"] = "20210801094919", {"fotomutermek.hu"}
assert sa.wb_url("http://fotomutermek.hu/x/") == "https://web.archive.org/web/20210801094919id_/http://fotomutermek.hu/x/"
assert sa.wb_url("http://other.com/x") == "http://other.com/x"
assert sa.wb_orig("https://web.archive.org/web/20210305id_/http://fotomutermek.hu/a") == "http://fotomutermek.hu/a"

seen = []
class R:
    status_code = 200
    headers = {"content-type": "text/html; charset=utf-8"}
    encoding = "utf-8"
    content = b"<html><a href='/b'>b</a></html>"
    url = "https://web.archive.org/web/20210305id_/http://fotomutermek.hu/a"
    def iter_content(self, n): yield self.content
    def close(self): pass
class S:
    def get(self, u, **k): seen.append(u); return R()
sa._tl.s = S()
class L:
    def wait(self): pass
r = sa._fetch(L(), "http://fotomutermek.hu/a")
assert seen == ["https://web.archive.org/web/20210801094919id_/http://fotomutermek.hu/a"], seen
assert r["url"] == "http://fotomutermek.hu/a" and r["final"] == "http://fotomutermek.hu/a", r
site = sa.SITES["fotomutermek"]
assert sa.norm(site, "/b", r["final"]) == "http://fotomutermek.hu/b"
for k in ("photoexpo", "nyarifotofesztival"):
    assert k in sa.SITES
print("ok")
nf = sa.SITES["nyarifotofesztival"]
assert sa.norm(nf, "http://www.fotofeszt.hu/galeria/") == "https://nyarifotofesztival.hu/galeria/"
print("ok2")
