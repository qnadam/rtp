import os, sys, json, tempfile, types
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import siteark as a

site = dict(a.SITES["pixinfo"])
assert site.get("disqus") == "pixinfo"
tmp = tempfile.mkdtemp()
B = "https://pixinfo.com"

def post(i, parent, who, txt, link, t="2012-06-06T11:02:30", likes=0):
    return {"id": str(i), "parent": parent, "author": {"name": who}, "createdAt": t, "message": txt, "likes": likes, "isDeleted": False, "isSpam": False,
            "thread": {"id": "9", "link": link, "title": "T", "identifiers": ["56479 " + link]}}
L = B + "/galeriak/x/"
pages = [
    {"code": 0, "response": [post(1, None, "Béla", '<p>Szép <a href="http://x.hu/">kép</a><script>alert(1)</script></p>', L, likes=2),
                             post(2, 1, "Anna", "<p>Köszi</p>", L, t="2012-06-07T08:00:00")], "cursor": {"hasNext": True, "next": "c2"}},
    {"code": 0, "response": [post(3, None, "Cecil", "<p>Újabb</p>", L, t="2012-07-01T00:00:00"),
                             dict(post(4, None, "Spam", "x", L), isDeleted=True)], "cursor": {"hasNext": False, "next": None}},
]
calls = []
def fake_get(self, url, params=None, timeout=None):
    calls.append(dict(params))
    r = mock.Mock(); r.status_code = 200; r.json.return_value = pages[len(calls) - 1]
    return r
import requests
with mock.patch.object(requests.Session, "get", fake_get):
    a.cmd_disqus(site, tmp, types.SimpleNamespace(disqus_key="K", disqus_delay=0))
assert len(calls) == 2 and calls[0]["forum"] == "pixinfo" and calls[0]["related"] == "thread" and calls[1]["cursor"] == "c2", calls
rows = [json.loads(l) for l in open(os.path.join(tmp, "disqus", "posts.jsonl"), encoding="utf-8")]
assert [r["id"] for r in rows] == ["1", "2", "3"], rows          # a törölt kimarad
# a megszakadt futás folytatása nem duplikál
calls.clear()
with mock.patch.object(requests.Session, "get", fake_get):
    pages[0]["cursor"] = {"hasNext": False}
    a.cmd_disqus(site, tmp, types.SimpleNamespace(disqus_key="K", disqus_delay=0))
assert len(open(os.path.join(tmp, "disqus", "posts.jsonl"), encoding="utf-8").read().splitlines()) == 3

d, orph = a.load_disqus(site, tmp)
assert list(d) == [L] and not orph, (d, orph)
# régi, gyökérszintű cím -> slug alapján a cikkek közül
row = post(9, None, "Dóra", "<p>régi</p>", B + "/regi-cikk/")
row["thread"]["id"] = "77"
rown = post(10, None, "Nincs", "<p>x</p>", B + "/sehol-sincs/"); rown["thread"]["id"] = "78"
import json as _j
with open(os.path.join(tmp, "disqus", "posts.jsonl"), "a", encoding="utf-8") as f:
    for r_ in (row, rown):
        f.write(_j.dumps({"id": r_["id"], "parent": None, "author": "Dóra", "createdAt": r_["createdAt"], "message": r_["message"], "likes": 0, "thread": {"id": r_["thread"]["id"], "link": r_["thread"]["link"], "title": "T", "identifiers": []}}) + "\n")
d2, orph2 = a.load_disqus(site, tmp, {B + "/cikkek/regi-cikk/", B + "/galeriak/x/", B + "/hirek/2015/01/01/regi-cikk/"})
assert B + "/cikkek/regi-cikk/" in d2 and len(d2[B + "/cikkek/regi-cikk/"]) == 1, d2          # cikkek > hirek prioritás
assert orph2 == [(B + "/sehol-sincs/", 1)], orph2
os.remove(os.path.join(tmp, "disqus", "posts.jsonl"))
with mock.patch.object(requests.Session, "get", fake_get):
    calls.clear(); pages[0]["cursor"] = {"hasNext": True, "next": "c2"}
    open(os.path.join(tmp, "disqus", "cursor.txt"), "w").write("")
    a.cmd_disqus(site, tmp, types.SimpleNamespace(disqus_key="K", disqus_delay=0))

embed = ('<div id="disqus_thread"></div><script defer>var disqus_config=function(){};(function(){var s=document.createElement("script");'
         's.src="https://pixinfo.disqus.com/embed.js";})();</script><noscript>Please enable JavaScript to view comments powered by Disqus.</noscript>'
         '<script id="dsq-count-scr" src="https://pixinfo.disqus.com/count.js"></script>')
def page(t): return ("<html><body><article>" + t + "</article>" + embed + "</body></html>").encode()
F = {"/galeriak/x/": page("<p>van</p>"), "/galeriak/y/": page("<p>nincs</p>")}
mir = os.path.join(tmp, "mirror")
db = a.DB(os.path.join(tmp, "s.sqlite"))
for path, data in F.items():
    url = B + path; rel = a.local_path(url, "text/html")
    os.makedirs(os.path.dirname(os.path.join(mir, rel)), exist_ok=True)
    open(os.path.join(mir, rel), "wb").write(data)
    db.c.execute("INSERT INTO urls(url,kind,status,ctype,path) VALUES(?,?,?,?,?)", (url, "page", "done", "text/html", rel))
db.c.commit()
out = os.path.join(tmp, "out")
a.cmd_rewrite(site, db, a.Store(mir, None), tmp, out, jobs=1)
hx = open(os.path.join(out, "pixinfo.com/galeriak/x/index.html"), encoding="utf-8").read()
hy = open(os.path.join(out, "pixinfo.com/galeriak/y/index.html"), encoding="utf-8").read()
assert "Hozzászólások (3)" in hx and "Béla" in hx and "Anna" in hx and "Köszi" in hx and "Cecil" in hx, hx
assert "<script" not in hx and "disqus" not in hx.lower().replace("hozzászólások", "") , hx
assert "alert" not in hx and 'href="http://x.hu/"' in hx
assert hx.index("Béla") < hx.index("Anna")                           # a válasz a szülő alatt
assert "Hozzászólások" not in hy and "<script" not in hy and "disqus" not in hy.lower()
print("ok")
