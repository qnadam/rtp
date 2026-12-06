"""Kamu WordPress-szerű oldal a teszteléshez (localhost:8765)."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")
PAGES = {
    "/": '<html><head><link rel="stylesheet" href="/wp-content/themes/t/style.css?ver=1"><link rel="canonical" href="http://localhost:8765/"></head>'
         '<body><a href="/cikkek/egy/">Egy</a> <a href="/hirek/2026/12/02/ketto/#x">Ketto</a>'
         '<a href="/wp-content/uploads/a-full.png"><img src="/wp-content/uploads/a-300x200.png" srcset="/wp-content/uploads/a-300x200.png 300w, /wp-content/uploads/a-full.png 600w"></a>'
         '<a href="/wp-admin/">admin</a><a href="https://example.org/ki">ki</a></body></html>',
    "/cikkek/egy/": '<html><body style="background:url(/wp-content/uploads/bg.png)"><a href="/">vissza</a><a href="/missing/">m</a></body></html>',
    "/hirek/2026/12/02/ketto/": '<html><body>hír <a href="/cikkek/egy/">egy</a></body></html>',
    "/galeria/": '<html><body><h1>Galéria</h1><p>[envira-gallery-dynamic id=&#8221;9&#8243;]</p><p>[envira-gallery-dynamic id="77"]</p></body></html>',
    "/csak-sitemap/": "<html><body>csak a sitemapben</body></html>",
}
CSS = "body{background:url('../img/bg.png')} @import url(other.css);"
SM_INDEX = '<?xml version="1.0"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap><loc>http://localhost:8765/post-sitemap.xml</loc></sitemap></sitemapindex>'
SM_POST = '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>http://localhost:8765/csak-sitemap/</loc></url><url><loc>http://localhost:8765/cikkek/egy/</loc></url></urlset>'


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path, _, q = self.path.partition("?")
        if q.startswith("attachment_id="):             # a WordPress átirányít a fájlra / szülőoldalra
            n = int(q.split("=")[1])
            if 1 <= n <= 3:
                return self.send(301, b"", "text/plain", {"Location": f"http://localhost:8765/wp-content/uploads/galleries/9/pic{n}.png"})
            if n == 4:
                return self.send(301, b"", "text/plain", {"Location": "http://localhost:8765/galeria/"})
            return self.send(404, b"", "text/plain")
        if path == "/loop":
            return self.send(302, b"", "text/plain", {"Location": "/loop"})
        if path in PAGES:
            return self.send(200, PAGES[path].encode(), "text/html; charset=utf-8")
        if path == "/wp-content/uploads/big-cl.png":       # Content-Length-tel
            return self.send(200, b"B" * 5000, "image/png", {"Content-Length": "5000"})
        if path == "/wp-content/uploads/big-nocl.png":     # Content-Length nélkül (a kapcsolat zárásáig)
            return self.send(200, b"C" * 5000, "image/png")
        if path.endswith(".png"):
            return self.send(200, PNG, "image/png")
        if path.endswith("style.css"):
            return self.send(200, CSS.encode(), "text/css")
        if path.endswith("other.css"):
            return self.send(200, b"", "text/css")
        if path == "/wp-sitemap.xml":
            return self.send(200, SM_INDEX.encode(), "application/xml")
        if path == "/post-sitemap.xml":
            return self.send(200, SM_POST.encode(), "application/xml")
        if path == "/wp-json/wp/v2/types":
            return self.send(200, json.dumps({"post": {"rest_base": "posts"}, "attachment": {"rest_base": "media"}}).encode(), "application/json")
        if path == "/wp-json/wp/v2/taxonomies":
            return self.send(200, b"{}", "application/json")
        if path == "/wp-json/wp/v2/posts":
            items = [{"id": 1, "link": "http://localhost:8765/hirek/2026/12/02/ketto/"}]
            return self.send(200, json.dumps(items).encode(), "application/json", {"X-WP-Total": "1", "X-WP-TotalPages": "1"})
        if path == "/wp-json/wp/v2/media":
            n = int(dict(x.split("=") for x in q.split("&")).get("page", "1"))
            if n > 3:
                return self.send(400, b"{}", "application/json")
            if n == 2 and not getattr(H, "failed_once", False):
                H.failed_once = True
                return self.send(503, b"hiba", "text/plain")
            items = [{"id": 10 + n, "source_url": f"http://localhost:8765/wp-content/uploads/api-{n}.png"}]
            return self.send(200, json.dumps(items).encode(), "application/json", {"X-WP-Total": "3", "X-WP-TotalPages": "3"})
        return self.send(404, b"nincs", "text/plain")


if __name__ == "__main__":
    HTTPServer(("localhost", 8765), H).serve_forever()
