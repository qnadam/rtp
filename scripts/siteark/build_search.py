#!/usr/bin/env python3
"""Helyben (file://) működő kereső a hírekre és cikkekre: index (cím, dátum, szerző, kivonat, bélyegkép) a már kész lista-oldalakból.

Kimenet (a <root>/<site>/ alatt):
  kereso/index-data.js   az index (window.__PIXSEARCH = [[útvonal, cím, dátum, szerző, kivonat, bélyegkép], ...]) — <script>-tel tölthető, fetch nélkül
  kereso/kereso.js       a keresőlogika + a fejléc kereső-dobozának bekötése (minden oldal betölti, lásd patch_search.py)
  kereso.html            a teljes találati oldal (?q=...)

Használat (csak a Python szabványos könyvtára kell):
  python3 build_search.py --root /Volumes/T7/pixinfo/fotozz-out [--site pixinfo.com] [--sections hirek cikkek]
"""
import argparse, html, json, os, re, sys

KERESO_JS = r'''(function (W) {
  "use strict";
  function norm(s) { return String(s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, ""); }
  var DATA = null, HAY = null;
  function prep(data) {
    DATA = data; HAY = new Array(data.length);
    for (var i = 0; i < data.length; i++) { var d = data[i]; HAY[i] = [norm(d[1]), norm(d[1] + " " + d[4] + " " + d[3] + " " + d[2])]; }
  }
  function search(q, limit) {
    var terms = norm(q).split(/\s+/).filter(Boolean), out = [];
    if (!terms.length || !DATA) return out;
    for (var i = 0; i < DATA.length; i++) {
      var t = HAY[i][0], h = HAY[i][1], sc = 0, ok = true;
      for (var k = 0; k < terms.length; k++) {
        var term = terms[k], p = t.indexOf(term);
        if (p >= 0) sc += (p === 0 || t.charAt(p - 1) === " ") ? 4 : 3;
        else if (h.indexOf(term) >= 0) sc += 1;
        else { ok = false; break; }
      }
      if (ok) out.push([sc, i]);
    }
    out.sort(function (a, b) { return b[0] - a[0] || (DATA[a[1]][2] < DATA[b[1]][2] ? 1 : DATA[a[1]][2] > DATA[b[1]][2] ? -1 : 0); });
    var r = []; for (var j = 0; j < out.length && j < (limit || 1e9); j++) r.push(DATA[out[j][1]]);
    r.total = out.length; return r;
  }
  W.PixSearch = { norm: norm, prep: prep, search: search };
  if (!W.document || !W.document.addEventListener) return;
  var doc = W.document, me = doc.currentScript, base = me && me.src ? me.src.replace(/kereso\/kereso\.js[^\/]*$/, "") : "";
  var loading = false, waiters = [];
  function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
  function load(cb) {
    if (DATA) return cb();
    waiters.push(cb); if (loading) return; loading = true;
    var s = doc.createElement("script"); s.src = base + "kereso/index-data.js";
    s.onload = function () { prep(W.__PIXSEARCH || []); var w = waiters; waiters = []; w.forEach(function (f) { f(); }); };
    s.onerror = function () { loading = false; };
    (doc.head || doc.documentElement).appendChild(s);
  }
  W.PixSearch.load = load; W.PixSearch.base = base;
  function row(d, thumb) {
    return '<a class="pxs-r" href="' + esc(base + d[0]) + '">' + (thumb && d[5] ? '<img src="' + esc(base + d[5]) + '" alt="" loading="lazy">' : "") +
      '<span class="pxs-t">' + esc(d[1]) + '</span><span class="pxs-m">' + esc(d[2]) + (d[3] ? " · " + esc(d[3]) : "") + "</span></a>";
  }
  W.PixSearch.row = row;
  var css = doc.createElement("style");
  css.textContent = ".pxs-box{background:#fff;border:1px solid #e5e5e5;max-height:70vh;overflow:auto}.pxs-r{display:block;padding:8px 12px;border-bottom:1px solid #eee;color:#222;text-decoration:none;font-size:13px;line-height:1.4}" +
    ".pxs-r:hover{background:#f6f6f6}.pxs-t{display:block;font-weight:600}.pxs-m{display:block;color:#888;font-size:11px}.pxs-all{display:block;padding:8px 12px;font-size:12px;font-weight:600}.pxs-none{padding:10px 12px;font-size:13px;color:#888}";
  (doc.head || doc.documentElement).appendChild(css);
  function holder(input) {
    var w = input.closest(".td-drop-down-search, .td-search-wrap-mob") || input.parentNode;
    var h = w.querySelector("[id^=td-aj-search]");
    if (!h) { h = doc.createElement("div"); w.appendChild(h); }
    return h;
  }
  function inSearch(e) { var t = e.target; return t && t.tagName === "INPUT" && t.name === "s" && t.closest && t.closest(".td-search-form"); }
  function go(q) { W.location.href = base + "kereso.html?q=" + encodeURIComponent(q); }
  ["input", "keyup", "keydown", "keypress"].forEach(function (ev) {
    doc.addEventListener(ev, function (e) {
      if (!inSearch(e)) return;
      e.stopImmediatePropagation();                                  // a téma AJAX-os keresője offline nem működik
      if (ev === "keydown" && e.key === "Enter") { e.preventDefault(); if (e.target.value.trim()) go(e.target.value.trim()); return; }
      if (ev !== "input") return;
      var input = e.target, q = input.value.trim(), h = holder(input);
      if (!q) { h.innerHTML = ""; return; }
      load(function () {
        var r = search(q, 8);
        h.innerHTML = '<div class="pxs-box">' + (r.length ? r.map(function (d) { return row(d, true); }).join("") +
          '<a class="pxs-all" href="' + esc(base + "kereso.html?q=" + encodeURIComponent(q)) + '">Összes találat (' + r.total + ")</a>" : '<div class="pxs-none">Nincs találat.</div>') + "</div>";
      });
    }, true);
  });
  doc.addEventListener("submit", function (e) {
    var f = e.target; if (!f || !f.classList || !f.classList.contains("td-search-form")) return;
    e.preventDefault(); e.stopImmediatePropagation();
    var i = f.querySelector("input[name=s]"); if (i && i.value.trim()) go(i.value.trim());
  }, true);
})(typeof window !== "undefined" ? window : globalThis);
'''

PAGE_JS = r'''(function () {
  var P = window.PixSearch, q = (new URLSearchParams(location.search).get("q") || ""), shown = 0, res = [], STEP = 50;
  var inp = document.getElementById("pxq"), list = document.getElementById("pxlist"), info = document.getElementById("pxinfo"), more = document.getElementById("pxmore");
  inp.value = q;
  function render(reset) {
    if (reset) { list.innerHTML = ""; shown = 0; }
    var part = res.slice(shown, shown + STEP);
    list.insertAdjacentHTML("beforeend", part.map(function (d) { return P.row(d, true); }).join(""));
    shown += part.length; more.style.display = shown < res.length ? "block" : "none";
  }
  function run() {
    q = inp.value.trim(); history.replaceState(null, "", "?q=" + encodeURIComponent(q));
    P.load(function () { res = P.search(q); info.textContent = q ? (res.length ? res.length + " találat" : "Nincs találat.") : ""; render(true); });
  }
  inp.addEventListener("input", run); more.addEventListener("click", function () { render(false); });
  if (q) run();
})();
'''

PAGE = '''<!DOCTYPE html>
<html lang="hu"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Keresés - Pixinfo.com</title>
<style>body{font-family:Verdana,Geneva,sans-serif;margin:0;background:#fff;color:#222}.wrap{max-width:860px;margin:0 auto;padding:24px 16px}
h1{font-size:28px;margin:0 0 16px}h1 a{color:#222;text-decoration:none}input{width:100%;box-sizing:border-box;font-size:18px;padding:10px 12px;border:1px solid #ccc}
#pxinfo{color:#888;font-size:13px;margin:10px 0}.pxs-r{display:flex;flex-wrap:wrap;gap:0 14px;align-items:center}.pxs-r img{width:96px;height:70px;object-fit:cover;flex:none}
.pxs-r .pxs-t{flex:1 1 60%}.pxs-r .pxs-m{flex:1 0 100%;margin-left:110px}#pxmore{display:none;margin:14px 0;padding:10px;text-align:center;background:#f3f3f3;cursor:pointer}</style></head>
<body><div class="wrap"><h1><a href="index.html">PIXINFO.com</a> – Keresés</h1>
<input id="pxq" type="search" placeholder="Keresés a hírek és cikkek között…" autofocus autocomplete="off">
<div id="pxinfo"></div><div id="pxlist"></div><div id="pxmore">Továbbiak</div></div>
<script src="kereso/kereso.js"></script><script>@@JS@@</script></body></html>
'''

_MOD = re.compile(r'<div class="td_module_11\b')
_TIT = re.compile(r'<h3 class="entry-title td-module-title">\s*<a href="([^"]+)"[^>]*>(.*?)</a>', re.S)
_DAT = re.compile(r'datetime="(\d{4}-\d\d-\d\d)')
_AUT = re.compile(r'td-post-author-name">\s*<a[^>]*>(.*?)</a>', re.S)
_EXC = re.compile(r'<div class="td-excerpt">\s*(.*?)\s*</div>', re.S)
_IMG = re.compile(r'<img\b[^>]*entry-thumb[^>]*>', re.S)
_SRC = re.compile(r'\bsrc="([^"]+)"')


def _txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s or ""))).strip()


def parse_list(text, here, site):
    """-> [(útvonal a webhely gyökeréhez, cím, dátum, szerző, kivonat, bélyegkép)]"""
    out = []
    starts = [m.start() for m in _MOD.finditer(text)]
    for k, a in enumerate(starts):
        chunk = text[a:(starts[k + 1] if k + 1 < len(starts) else a + 6000)][:6000]
        t = _TIT.search(chunk)
        if not t:
            continue
        p = os.path.normpath(os.path.join(here, t.group(1).split("#")[0]))
        rel = os.path.relpath(p, site).replace(os.sep, "/")
        if rel.startswith(".."):
            continue
        d, au, ex = _DAT.search(chunk), _AUT.search(chunk), _EXC.search(chunk)
        th = ""
        im = _IMG.search(chunk)
        if im and _SRC.search(im.group(0)):
            tp = os.path.normpath(os.path.join(here, _SRC.search(im.group(0)).group(1)))
            tr = os.path.relpath(tp, site).replace(os.sep, "/")
            th = "" if tr.startswith("..") else tr
        out.append((rel, _txt(t.group(2)), d.group(1) if d else "", _txt(au.group(1)) if au else "", _txt(ex.group(1)) if ex else "", th))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--site", default="pixinfo.com")
    ap.add_argument("--sections", nargs="*", default=["hirek", "cikkek"])
    a = ap.parse_args()
    site = os.path.join(a.root, a.site)
    if not os.path.isdir(site):
        sys.exit(f"nincs ilyen mappa: {site}")
    seen, rows = {}, []
    nfiles = 0
    for sec in a.sections:
        base = os.path.join(site, sec)
        files = [os.path.join(base, "index.html")]
        pg = os.path.join(base, "page")
        if os.path.isdir(pg):
            files += [os.path.join(pg, n, "index.html") for n in os.listdir(pg)]
        n0 = len(rows)
        for f in files:
            if not os.path.isfile(f):
                continue
            nfiles += 1
            text = open(f, encoding="utf-8", errors="replace").read()
            for r in parse_list(text, os.path.dirname(f), site):
                if r[0] not in seen:
                    seen[r[0]] = 1
                    rows.append(r)
        print(f"{sec}: {len(rows) - n0} bejegyzés", flush=True)
    rows.sort(key=lambda r: r[2], reverse=True)
    out = os.path.join(site, "kereso")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "index-data.js"), "w", encoding="utf-8") as f:
        f.write("window.__PIXSEARCH=" + json.dumps([list(r) for r in rows], ensure_ascii=False, separators=(",", ":")) + ";\n")
    with open(os.path.join(out, "kereso.js"), "w", encoding="utf-8") as f:
        f.write(KERESO_JS)
    with open(os.path.join(site, "kereso.html"), "w", encoding="utf-8") as f:
        f.write(PAGE.replace("@@JS@@", PAGE_JS))
    print(f"kész: {len(rows)} bejegyzés {nfiles} lista-oldalból; index: {os.path.getsize(os.path.join(out, 'index-data.js')) // 1024} KB", flush=True)


if __name__ == "__main__":
    main()
