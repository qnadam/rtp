#!/usr/bin/env python3
"""Felhasználókereső a fotozz.hu "FELHASZNÁLÓK" listaoldalaira: a lapozógombok és a lista közé egy keresődoboz kerül.
A névindex: <root>/<site>/_users.js (adat), _usersearch.js (felület). Az index forrásai: (1) a mentett listaoldalak
(felhasznalok_listaja*.html: név + feltöltött képek száma), (2) minden mentett felhasználói oldal ("<név> fotói - FOTÓZZ!hu"
címmel, névvel vagy azonosítóval elérhető), mert az élő lista nem sorolja fel az összes felhasználót.
A nem működő "Oldal: __ UGRÁS" lapozórészt is kiveszi a listaoldalakról. Az oldalakba csak egy doboz és egy <script> kerül; újrafuttatható (a meglévő dobozt frissíti, az indexet újraépíti).

Használat (csak a Python szabványos könyvtára kell):
  python3 build_usersearch.py --root $OUT --site fotozz.hu [--dry]
"""
import argparse, html, json, os, re, unicodedata

BOX = ('<div id="usersearch" style="margin:10px 0 14px 0"><label>&nbsp;Felhasználó keresése: '
       '<input id="usersearch_q" type="text" autocomplete="off" placeholder="név vagy névrészlet" style="width:260px"/></label> '
       '<span id="usersearch_n" style="color:#666"></span><ul id="usersearch_r" style="list-style:none;margin:4px 0 0 0;padding:0"></ul></div>\n'
       '<script src="../../_usersearch.js"></script>\n')
MARK = 'id="usersearch"'
OLD = re.compile(r'<div id="usersearch".*?_usersearch\.js"></script>\n', re.S)
TITLE = re.compile(r'<title>(.*?) fotói - FOTÓZZ!hu</title>', re.S)
UGR = re.compile(r'\s*\|\s*<label for="felhasznalok_ugras">.*?</label>\s*<input class="button" name="felhasznalok_ok" type="submit" value="UGRÁS"/>', re.S)
USERP = re.compile(r'^(?!.*__q_).*\.html$|^felhasznalo_oldala__q_Felhasznalo_ID=\d+\.html$')
ROW = re.compile(r'<td class="name">\s*<a href="([^"]+)">(.*?)</a>\s*</td>\s*<td class="number">\s*(\d+)\s*</td>', re.S)
TABLE = re.compile(r'<table[^>]*class="users"')
NAME = re.compile(r'^felhasznalok_listaja(__q_.*)?\.html$')
BASE = re.compile(r'^felhasznalok_listaja(__q_felhasznalok_oldal=\d+)?\.html$')

JS = r"""(function () {
  var me = document.currentScript, root = me.src.replace(/_usersearch\.js[^\/]*$/, ''), data = null, loading = false;
  var q = document.getElementById('usersearch_q'), out = document.getElementById('usersearch_r'), info = document.getElementById('usersearch_n');
  if (!q) return;
  function norm(s) { return s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, ''); }
  function load(cb) {
    if (data) return cb();
    if (loading) { setTimeout(function () { load(cb); }, 100); return; }
    loading = true; info.textContent = 'index betöltése…';
    var s = document.createElement('script'); s.src = root + '_users.js';
    s.onload = function () {
      data = window.USERSEARCH.map(function (r) { return [r[0], norm(r[0]), r[1], r[2]]; });
      info.textContent = data.length + ' felhasználó'; cb();
    };
    s.onerror = function () { info.textContent = 'az index nem tölthető be'; loading = false; };
    document.head.appendChild(s);
  }
  function show() {
    var t = norm(q.value.trim()); out.textContent = '';
    if (t.length < 1 || !data) return;
    var a = [], b = [];
    for (var i = 0; i < data.length && a.length < 40; i++) {
      var p = data[i][1].indexOf(t);
      if (p === 0) a.push(data[i]); else if (p > 0) b.push(data[i]);
    }
    var res = a.concat(b).slice(0, 25);
    info.textContent = res.length ? res.length + (a.length + b.length > 25 ? '+' : '') + ' találat' : 'nincs találat';
    res.forEach(function (r) {
      var li = document.createElement('li'), l = document.createElement('a');
      l.href = root + r[2]; l.textContent = r[0].trim() + (r[3] === null ? '' : ' (' + r[3] + ' kép)'); l.style.display = 'block'; l.style.padding = '2px 0';
      li.appendChild(l); out.appendChild(li);
    });
  }
  q.addEventListener('focus', function () { load(show); });
  q.addEventListener('input', function () { load(show); });
  q.addEventListener('keydown', function (e) {
    var links = out.getElementsByTagName('a'), cur = document.activeElement, k = -1;
    for (var i = 0; i < links.length; i++) if (links[i] === cur) k = i;
    if (e.key === 'Enter' && links.length) { e.preventDefault(); location.href = links[0].href; }
    else if (e.key === 'ArrowDown' && links.length) { e.preventDefault(); links[0].focus(); }
  });
  out.addEventListener('keydown', function (e) {
    var links = out.getElementsByTagName('a'), k = Array.prototype.indexOf.call(links, document.activeElement);
    if (e.key === 'ArrowDown' && k < links.length - 1) { e.preventDefault(); links[k + 1].focus(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); (k > 0 ? links[k - 1] : q).focus(); }
  });
})();
"""


def list_pages(site_dir):
    hd = os.path.join(site_dir, "html")
    for b in sorted(os.listdir(hd)):
        d = os.path.join(hd, b)
        if not os.path.isdir(d):
            continue
        for n in os.listdir(d):
            if NAME.match(n):
                yield os.path.join(d, n), n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--site", default="fotozz.hu")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    sd = os.path.join(a.root, a.site)
    users, seen, pages = [], set(), []
    for p, n in list_pages(sd):
        pages.append(p)
        if not BASE.match(n):
            continue                                  # a betűszűrt lista részhalmaz: az index a szűretlen listából épül
        t = open(p, encoding="utf-8").read()
        for href, name, cnt in ROW.findall(t):
            if href in seen or not href.startswith("../"):
                continue
            seen.add(href)
            nm = html.unescape(re.sub(r"\s+", " ", name)).strip()
            if nm:
                users.append([nm, "html/" + href[3:], int(cnt)])
    have = {u[0].lower() for u in users}
    hd = os.path.join(sd, "html")
    extra = {}
    for b in sorted(os.listdir(hd)):
        d = os.path.join(hd, b)
        if not os.path.isdir(d):
            continue
        for n in os.listdir(d):
            if NAME.match(n) or not USERP.match(n):
                continue
            try:
                with open(os.path.join(d, n), encoding="utf-8", errors="replace") as fh:
                    m = TITLE.search(fh.read(3000))
            except OSError:
                continue
            if not m:
                continue
            nm = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip()
            k = nm.lower()
            if not nm or k in have:
                continue
            if k not in extra or ("__q_" in extra[k][1] and "__q_" not in n):     # a névvel elért oldal az elsőbbséges
                extra[k] = [nm, "html/%s/%s" % (b, n), None]
    users += list(extra.values())
    print(f"ebből csak a felhasználói oldalakból: {len(extra)}", flush=True)
    users.sort(key=lambda r: unicodedata.normalize("NFD", r[0].lower()).encode("ascii", "ignore").decode() or r[0])
    print(f"felhasználó az indexben: {len(users)}; listaoldal: {len(pages)}", flush=True)
    if not users:
        raise SystemExit("nem találtam felhasználót a listaoldalakban")
    n = 0
    for p in pages:
        t = open(p, encoding="utf-8").read()
        m = TABLE.search(t)
        if not m:
            continue
        t2 = UGR.sub("", t)                                    # a nem működő "Oldal: __ UGRÁS" rész kivétele
        if MARK in t2:
            new = OLD.sub(lambda _: BOX, t2, count=1)           # a meglévő dobozt frissíti
        else:
            m = TABLE.search(t2)
            new = t2[:m.start()] + BOX + t2[m.start():]
        if new == t:
            continue
        n += 1
        if not a.dry:
            open(p + ".patch", "w", encoding="utf-8").write(new)
            os.replace(p + ".patch", p)
    print(f"{'kész (próba, nem írt)' if a.dry else 'kész'}: javított oldal {n}", flush=True)
    if not a.dry:
        for fn, c in (("_users.js", "window.USERSEARCH=" + json.dumps(users, ensure_ascii=False, separators=(",", ":")) + ";\n"),
                      ("_usersearch.js", JS)):
            f = os.path.join(sd, fn)
            open(f + ".patch", "w", encoding="utf-8").write(c)
            os.replace(f + ".patch", f)


if __name__ == "__main__":
    main()
