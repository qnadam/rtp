#!/usr/bin/env python3
"""Kész kimenet utólagos javítása: a fenykepezogepek/ oldalain a (rejtett, AJAX-os) szűrők helyére statikus navigációs blokk.

A blokk a mappaszerkezetből épül: <alap>/markak/<x>/index.html, kategoria/<x>/…, bajonettek/…, felbontasok/…, termekcsaladok/… 
(csak a közvetlen gyerekmappák, amelyekben van index.html). A feliratot az oldal <title>-jéből veszi (a " - Pixinfo.com" végződés nélkül),
ennek hiányában a mappa nevét. A linkek relatívak az adott oldaltól.

Használat (csak a Python szabványos könyvtára kell):
  python3 patch_camnav.py --root /Volumes/T7/pixinfo/fotozz-out [--site pixinfo.com] [--section fenykepezogepek] [--dry]
"""
import argparse, html, os, re, sys
from multiprocessing import Pool

GROUPS = [("markak", "Márkák"), ("kategoria", "Kategóriák"), ("bajonettek", "Bajonettek"), ("felbontasok", "Felbontások"), ("termekcsaladok", "Termékcsaládok")]
_FAC = re.compile(r'<div class="pixinfo-facets">.*?<div class="facetwp-sort">\s*</div>\s*</div>', re.S)
_TITLE = re.compile(r"<title>(.*?)</title>", re.S | re.I)
_G = {}


def _label(path, fallback):
    try:
        t = _TITLE.search(open(path, encoding="utf-8", errors="replace").read(200000))
    except OSError:
        t = None
    s = html.unescape(t.group(1)).strip() if t else ""
    s = re.sub(r"\s+-\s+Pixinfo\.com\s*$", "", s)
    s = re.sub(r"\s+-\s+Oldal\s+\d+.*$", "", s)
    return s or fallback


def scan(sect):
    out = []
    for d, title in GROUPS:
        base = os.path.join(sect, d)
        if not os.path.isdir(base):
            continue
        items = []
        for n in sorted(os.listdir(base)):
            idx = os.path.join(base, n, "index.html")
            if os.path.isfile(idx):
                items.append((n, _label(idx, n)))
        if items:
            out.append((d, title, items))
    return out


def _init(sect, groups):
    _G["sect"], _G["groups"] = sect, groups


def _patch(args):
    path, dry = args
    try:
        text = open(path, "rb").read().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return 0
    if 'class="pixinfo-facets"' not in text:
        return 0
    here = os.path.dirname(path)
    sect, groups = _G["sect"], _G["groups"]
    parts = ['<nav class="pixinfo-camnav"><style>.pixinfo-camnav{margin:0 0 24px;font-size:13px;line-height:1.9}.pixinfo-camnav b{margin-right:6px}'
             '.pixinfo-camnav a{display:inline-block;margin:0 10px 0 0;white-space:nowrap}</style>']
    for d, title, items in groups:
        links = " ".join('<a href="%s">%s</a>' % (os.path.relpath(os.path.join(sect, d, n, "index.html"), here).replace(os.sep, "/"), html.escape(lbl, quote=False))
                         for n, lbl in items)
        parts.append("<div><b>%s:</b> %s</div>" % (title, links))
    parts.append("</nav>")
    block = "".join(parts)
    new, n = _FAC.subn(lambda m: block, text, count=1)
    if not n:
        return 0
    if not dry:
        tmp = path + ".patch"
        with open(tmp, "wb") as f:
            f.write(new.encode("utf-8"))
        os.replace(tmp, path)
    return 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--site", default="pixinfo.com")
    ap.add_argument("--section", default="fenykepezogepek")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    sect = os.path.join(a.root, a.site, a.section)
    if not os.path.isdir(sect):
        sys.exit(f"nincs ilyen mappa: {sect}")
    groups = scan(sect)
    for d, title, items in groups:
        print(f"{title}: {len(items)} (pl. {items[0][1]!r})", flush=True)
    files = []
    for dp, _, fs in os.walk(sect):
        files += [(os.path.join(dp, f), a.dry) for f in fs if f.lower().endswith(".html")]
    print(f"átnézendő HTML fájl: {len(files)}", flush=True)
    chg = 0
    with Pool(a.jobs, initializer=_init, initargs=(sect, groups)) as pool:
        for n in pool.imap_unordered(_patch, files, chunksize=100):
            chg += n
    print(f"kész{' (próba, nem írt)' if a.dry else ''}: javított oldal {chg}", flush=True)


if __name__ == "__main__":
    main()
