import os, sys, tempfile, threading, http.server
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import resolve_missing as r


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/old":
            self.send_response(301); self.send_header("Location", "/new"); self.end_headers()
        elif self.path == "/new":
            self.send_response(200); self.end_headers(); self.wfile.write(b"x")
        else:
            self.send_response(404); self.end_headers()

    def log_message(self, *a):
        pass


s = http.server.HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=s.serve_forever, daemon=True).start()
b = "http://127.0.0.1:%d" % s.server_port
assert r.resolve(b + "/old") == b + "/new"
assert r.resolve(b + "/nincs") is None
d = tempfile.mkdtemp()
f = os.path.join(d, "l.txt")
open(f, "w", encoding="utf-8").write("3\thttp://pixinfo.com/fgep/A\n1\thttp://pixinfo.com/fgep/A\nhttps://x.hu/b\n")
assert r.parse_list(f) == ["http://pixinfo.com/fgep/A", "https://x.hu/b"]
assert r.site_of("http://pixinfo.com/fgep/A")[0] == "pixinfo" and r.site_of("https://x.hu/b")[0] is None
print("ok")
