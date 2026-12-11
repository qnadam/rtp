import os, sys, json, sqlite3, tempfile, types
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import siteark as a
import requests

site = dict(a.SITES["pixinfo"])
tmp = tempfile.mkdtemp()
B = "https://pixinfo.com"
U = B + "/hirek/2018/02/02/cikk/"
page = '<html><body class="single postid-77"><a href="%s#comments">3</a></body></html>' % U
lst = ('<html><body><a href="%s#comments">3</a> <a href="%s#comments" class="x">0</a> <a href="/hirek/2018/01/01/masik/#respond">0</a></body></html>'
       % (U, B + "/hirek/2018/01/02/nulla/"))
class St:
    def read(self, rel): return {"a.html": page.encode(), "b.html": lst.encode()}[rel]
c = sqlite3.connect(":memory:")
c.execute("create table urls(url, status, ctype, path)")
c.executemany("insert into urls values(?,?,?,?)", [(U, "done", "text/html", "a.html"), (B + "/hirek/page/2/", "done", "text/html", "b.html")])
db = types.SimpleNamespace(c=c)

def item(cid, who, body, when):
    return ("<item><link>%s#comment-%d</link><dc:creator><![CDATA[%s]]></dc:creator><pubDate>%s</pubDate>"
            "<content:encoded><![CDATA[%s]]></content:encoded></item>") % (U, cid, who, when, body)
def feed(items):
    return ('<?xml version="1.0"?><rss xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:content="http://purl.org/rss/1.0/modules/content/">'
            '<channel>%s</channel></rss>' % "".join(items)).encode()
F1 = feed([item(930, "Péter", "<p>Első vélemény</p>", "Tue, 06 Feb 2018 14:00:00 +0000"),
           item(932, "Anna", "<p>Új, csak a WP-ben</p>", "Tue, 06 Feb 2018 14:30:00 +0000"),
           item(933, "Birdie", '<p>Válaszként erre: <a href="%s#comment-930">Péter</a></p>\n<p>Lemaradtam</p>' % U, "Tue, 06 Feb 2018 15:05:14 +0000")])
urls = []
def fake_get(self, url, params=None, timeout=None):
    urls.append(url)
    r = mock.Mock(); r.status_code = 200
    r.content = F1 if url == U + "feed/" else feed([])
    return r
with mock.patch.object(requests.Session, "get", fake_get):
    a.cmd_wpcomments(site, db, St(), tmp, types.SimpleNamespace(wp_delay=0))
assert urls == [U + "feed/", U + "feed/?paged=2"], urls            # csak a cikk, a lista nem; a lapozás üresnél megáll
rows = [json.loads(l) for l in open(os.path.join(tmp, "wpcomments", "posts.jsonl"), encoding="utf-8")]
assert [r["wp"] for r in rows] == [930, 932, 933] and rows[2]["parent"] == 930 and "Válaszként" not in rows[2]["message"], rows
assert rows[0]["createdAt"] == "2018-02-06T14:00:00"
# folytatható: nincs új kérés
urls.clear()
with mock.patch.object(requests.Session, "get", fake_get):
    a.cmd_wpcomments(site, db, St(), tmp, types.SimpleNamespace(wp_delay=0))
assert urls == []
# egyesítés: a Disqusban már meglévő (péter) kimarad, a válasz arra mutat
os.makedirs(os.path.join(tmp, "disqus"), exist_ok=True)
with open(os.path.join(tmp, "disqus", "posts.jsonl"), "w", encoding="utf-8") as f:
    f.write(json.dumps({"id": "D1", "parent": None, "author": "pét", "createdAt": "2018-02-06T14:00:00", "message": "<p>Első vélemény</p>", "likes": 0,
                        "thread": {"id": "T", "link": U, "title": "t", "identifiers": ["77 " + U]}}) + "\n")
d, orph = a.load_disqus(site, tmp, {U}, {"77": U})
ps = {p["id"]: p for p in d[U]}
assert set(ps) == {"D1", "wp932", "wp933"} and ps["wp933"]["parent"] == "D1" and ps["wp932"]["parent"] is None, ps
assert a._WP_STAT == {"uj": 2, "dup": 1}, a._WP_STAT
assert ps["D1"]["author"] == "Péter", ps["D1"]      # a csonkolt név teljesre cserélve
html = a.disqus_block(d[U])
assert "Új, csak a WP-ben" in html and "Hozzászólások (3)" in html
print("ok")
