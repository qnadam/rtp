import os, sys, threading, http.server, socketserver, io, contextlib, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import siteark as a

DATA = os.urandom(3 * 1048576)
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/404":
            self.send_response(404); self.end_headers(); return
        self.send_response(200); self.send_header("Content-Length", str(len(DATA))); self.end_headers(); self.wfile.write(DATA)
    def log_message(self, *x): pass
srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H); srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % srv.server_address[1]
lim = a.Limiter(1000)

b0 = a._STAT["bytes"]
r = a._fetch(lim, base + "/x.jpg", max_bytes=None)
assert r["http"] == 200 and r["body"] == DATA and a._STAT["bytes"] - b0 == len(DATA) and a._STAT["active"] == 0
r = a._fetch(lim, base + "/x.jpg", max_bytes=1048576)                 # korlát fölött: nem tölti le
assert r.get("big") == len(DATA) and "body" not in r
assert a._fetch(lim, base + "/404")["http"] == 404 and a._STAT["active"] == 0
buf = io.StringIO(); stop = threading.Event()
t = threading.Thread(target=a._speed_reporter, args=(time.time(), stop, 0.2), daemon=True)
with contextlib.redirect_stdout(buf):
    t.start(); a._fetch(lim, base + "/y.jpg"); time.sleep(0.5); stop.set(); t.join()
assert "sebesség:" in buf.getvalue() and "MB/s" in buf.getvalue(), buf.getvalue()
print("ok speed")
