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
# azonosító alapú illesztés: a szál címe semmilyen oldalra nem illik, de az azonosító száma igen
with open(os.path.join(tmp, "disqus", "posts.jsonl"), "a", encoding="utf-8") as f:
    f.write(_j.dumps({"id": "50", "parent": None, "author": "Emil", "createdAt": "2016-08-07T10:00:00", "message": "<p>id alapú</p>", "likes": 0,
                      "thread": {"id": "555", "link": B + "/semmi-koze/", "title": "T", "identifiers": ["123 " + B + "/?post_type=news&#038p=123"]}}) + "\n")
d3, orph3 = a.load_disqus(site, tmp, {B + "/cikkek/uj/"}, {"123": B + "/cikkek/uj/"})
assert [p_["author"] for p_ in d3[B + "/cikkek/uj/"]] == ["Emil"], d3
d4, orph4 = a.load_disqus(site, tmp, {B + "/cikkek/uj/"}, {})
assert B + "/cikkek/uj/" not in d4 and (B + "/semmi-koze/", 1) in orph4, (d4, orph4)
assert a._POSTID_RX.search('<body class="single postid-72398 wp-theme">').group(1) == "72398"
# főoldal-hivatkozású szál: az azonosító dönt, azonosító nélkül nem a főoldalra kerül
with open(os.path.join(tmp, "disqus", "posts.jsonl"), "a", encoding="utf-8") as f:
    f.write(_j.dumps({"id": "60", "parent": None, "author": "Fanni", "createdAt": "2018-03-01T10:00:00", "message": "<p>főoldali</p>", "likes": 0,
                      "thread": {"id": "600", "link": B + "/", "title": "T", "identifiers": ["321 " + B + "/?p=321"]}}) + "\n")
d5, o5 = a.load_disqus(site, tmp, {B + "/", B + "/cikkek/f/"}, {"321": B + "/cikkek/f/"})
assert [x["author"] for x in d5[B + "/cikkek/f/"]] == ["Fanni"] and B + "/" not in d5, d5
d6, o6 = a.load_disqus(site, tmp, {B + "/", B + "/cikkek/f/"}, {})
assert B + "/" not in d6 and any(l == B + "/" for l, _ in o6), (d6, o6)
os.remove(os.path.join(tmp, "disqus", "posts.jsonl"))
with mock.patch.object(requests.Session, "get", fake_get):
    calls.clear(); pages[0]["cursor"] = {"hasNext": True, "next": "c2"}
    open(os.path.join(tmp, "disqus", "cursor.txt"), "w").write("")
    a.cmd_disqus(site, tmp, types.SimpleNamespace(disqus_key="K", disqus_delay=0))

embed = ('<div id="disqus_thread"></div><script defer>var disqus_config=function(){};(function(){var s=document.createElement("script");'
         's.src="https://pixinfo.disqus.com/embed.js";})();</script><noscript>Please enable JavaScript to view comments powered by Disqus.</noscript>'
         '<script id="dsq-count-scr" src="https://pixinfo.disqus.com/count.js"></script>')
def page(t): return ("<html><body><article>" + t + "</article>" + embed + "</body></html>").encode()
F = {"/galeriak/x/": page("<p>van</p>"), "/galeriak/y/": page("<p>nincs</p>"),
     "/cikkek/idpage/": ('<html><body class="single postid-777"><article><p>id-s</p></article>' + embed + '</body></html>').encode()}
with open(os.path.join(tmp, "disqus", "posts.jsonl"), "a", encoding="utf-8") as f:
    f.write(_j.dumps({"id": "90", "parent": None, "author": "Ildi", "createdAt": "2017-01-01T10:00:00", "message": "<p>azonosítós hozzászólás</p>", "likes": 0,
                      "thread": {"id": "901", "link": B + "/regi-cim-ami-nincs/", "title": "T", "identifiers": ["777 " + B + "/?p=777"]}}) + "\n")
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
hid = open(os.path.join(out, "pixinfo.com/cikkek/idpage/index.html"), encoding="utf-8").read()
assert "Ildi" in hid and "azonosítós hozzászólás" in hid, hid
assert "Hozzászólások" not in hy and "<script" not in hy and "disqus" not in hy.lower()

# --- avatar + profil
AU = "https://c.disquscdn.com/uploads/users/1/2/avatar92.jpg?1"
tmp2 = tempfile.mkdtemp()
pg = [{"code": 0, "response": [dict(post(1, None, "Béla", "<p>x</p>", L), author={"name": "Béla", "username": "bela", "isAnonymous": False,
        "profileUrl": "https://disqus.com/by/bela/", "avatar": {"permalink": AU}}),
       dict(post(2, None, "Vendég", "<p>y</p>", L), author={"name": "Vendég", "isAnonymous": True, "profileUrl": "https://disqus.com/by/x/", "avatar": {"permalink": AU}})],
       "cursor": {"hasNext": False}}]
n_ = []
def fake_get2(self, url, params=None, timeout=None):
    n_.append(url)
    r = mock.Mock(); r.status_code = 200
    if "api" in url or "disqus.com/api" in url:
        r.json.return_value = pg[0]
    else:
        r.content = b"IMG"; r.headers = {"content-type": "image/jpeg"}
    return r
with mock.patch.object(requests.Session, "get", fake_get2):
    a.cmd_disqus(site, tmp2, types.SimpleNamespace(disqus_key="K", disqus_delay=0))
rows2 = [json.loads(l) for l in open(os.path.join(tmp2, "disqus", "posts.jsonl"), encoding="utf-8")]
assert rows2[0]["au"] == {"u": "bela", "p": "https://disqus.com/by/bela/", "a": AU} and rows2[1]["au"]["p"] == "", rows2
fav = a._dq_avfile(AU)
assert os.path.exists(os.path.join(tmp2, "disqus", "avatars", fav)) and sum(1 for u in n_ if "disquscdn" in u) == 1, n_
html_ = a.disqus_block(rows2, ("../../kulso/disqus/avatars", {fav}))
assert 'href="https://disqus.com/by/bela/"' in html_ and 'src="../../kulso/disqus/avatars/%s"' % fav in html_ and html_.count("sa-av\"") == 2, html_
assert 'disqus.com/by/x' not in html_
assert "<img" not in a.disqus_block(rows2, ("../x", set())) and "<img" not in a.disqus_block(rows2)
# újralekérés: régi fájl .bak, az újban megvan minden
with mock.patch.object(requests.Session, "get", fake_get2):
    a.cmd_disqus(site, tmp2, types.SimpleNamespace(disqus_key="K", disqus_delay=0, disqus_refetch=True))
assert os.path.exists(os.path.join(tmp2, "disqus", "posts.jsonl.bak")) and len(open(os.path.join(tmp2, "disqus", "posts.jsonl")).read().splitlines()) == 2

print("ok")


def test_html_soup_browser_like_nesting():
    import siteark
    try:
        import html5lib  # noqa: F401
    except ImportError:
        return
    t = '<html><body><div class="row"><div class="main"><p>x<div>y</div></p></div><div class="side">s</div></div></body></html>'
    soup = siteark.html_soup(t)
    assert soup.select_one(".side").parent.get("class") == ["row"]


def test_dq_unwrap():
    import siteark
    h = "http://disq.us/url?url=http%3A%2F%2Flensbuyersguide.com%2Fhu%2Flens%2Fshow%2FTamron%2F28-75mm_f2.8_Di_III_RXD%23sample-photos%3Asyb-nANLnbabJj_vZQZ-EMvgAfs&cuid=5385121"
    assert siteark.dq_unwrap(h) == "http://lensbuyersguide.com/hu/lens/show/Tamron/28-75mm_f2.8_Di_III_RXD#sample-photos", siteark.dq_unwrap(h)
    assert siteark.dq_unwrap("http://disq.us/url?url=http%3A%2F%2Fa.hu%2Fx%3Ay_Abc123def456ghi789jk&cuid=1") == "http://a.hu/x"
    assert siteark.dq_unwrap("https://example.com/") == "https://example.com/"
    assert 'href="http://a.hu/x"' in siteark._dq_clean('<a href="http://disq.us/url?url=http%3A%2F%2Fa.hu%2Fx%3Ay_Abc123def456ghi789jk&amp;cuid=1">l</a>')


sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
test_html_soup_browser_like_nesting()
test_dq_unwrap()
print("ok2")
