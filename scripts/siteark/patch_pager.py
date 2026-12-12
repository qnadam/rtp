#!/usr/bin/env python3
"""Kész kimenet utólagos javítása: a FacetWP-lapozó statikussá tétele.

A FacetWP az archívumoldalakon a lapozót (és a szűrőket) JavaScriptből tölti fel: a mentett HTML-ben a <div class="facetwp-pager"></div> üres,
a kész lapozó a window.FWP_JSON.preload_data.pager mezőben van. Ez a patch
  - a lapozó <a data-page="N"> elemeit valódi relatív linkekre cseréli (<alap>/page/N/index.html; az 1. oldal: <alap>/index.html),
    ahol a céloldal létezik a lemezen (egyébként az elem sima szöveg lesz),
  - beírja az üres facetwp-pager helyére,
  - eltávolítja a FacetWP szkripteket (FWP_JSON, FWP_HTTP, a bővítmény JS-e), különben betöltéskor felülírnák a lapozót,
  - elrejti a (statikusan nem működő) márka/kategória-szűrőt és a rendezést.
Az <alap> az oldal saját mappája, vagy ha az oldal .../page/M/index.html, akkor a "page" mappa szülője.

Használat (csak a Python szabványos könyvtára kell):
  python3 patch_pager.py --root /Volumes/T7/pixinfo/fotozz-out [--only pixinfo.com] [--dry]
"""
import argparse, json, os, re, sys
from multiprocessing import Pool

_A = re.compile(r'<a\b([^>]*\bclass="[^"]*\bfacetwp-page\b[^"]*"[^>]*)>(.*?)</a>', re.S | re.I)
_DP = re.compile(r'\bdata-page="(\d+)"')
_SCR = re.compile(r'<script\b[^>]*>(?:(?!</script>).)*?\bwindow\.FWP_(?:JSON|HTTP)\s*=.*?</script>', re.S | re.I)
_EXT = re.compile(r'<script\b[^>]*\bsrc="[^"]*facetwp[^"]*"[^>]*>\s*</script>', re.S | re.I)
_EMPTY = re.compile(r'<div class="facetwp-pager">\s*</div>', re.I)
_CSS = '<style>.pixinfo-facets,.facetwp-sort,.facetwp-facet{display:none}</style>'


def _base(path):
    d = os.path.dirname(path)
    m = re.match(r"^(.*)[/\\]page[/\\](\d+)$", d)
    return m.group(1) if m else d


def _pager_html(text):
    i = text.find("window.FWP_JSON")
    if i < 0:
        return None
    j = text.find("{", i)
    try:
        obj, _ = json.JSONDecoder().raw_decode(text, j)
        return (obj.get("preload_data") or {}).get("pager") or ""
    except ValueError:
        return None


def _patch(args):
    path, dry = args
    try:
        data = open(path, "rb").read()
        if b"FWP_JSON" not in data:
            return 0, 0
        text = data.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return 0, 0
    pager = _pager_html(text)
    if pager is None:
        return 0, 0
    base, here = _base(path), os.path.dirname(path)
    n = miss = 0

    def sub(m):
        nonlocal n, miss
        k = _DP.search(m.group(1))
        pg = int(k.group(1)) if k else 0
        tgt = os.path.join(base, "index.html") if pg <= 1 else os.path.join(base, "page", str(pg), "index.html")
        if not k or not os.path.isfile(tgt):
            miss += 1
            return m.group(2)                       # a cél nincs meg: sima szöveg / ikon
        n += 1
        return '<a%s href="%s">%s</a>' % (m.group(1), os.path.relpath(tgt, here).replace(os.sep, "/"), m.group(2))

    static = _A.sub(sub, pager)
    new = _SCR.sub("", text)
    new = _EXT.sub("", new)
    new = _EMPTY.sub(lambda m: '<div class="facetwp-pager">%s</div>' % static, new, count=1)
    if "</head>" in new and _CSS not in new:
        new = new.replace("</head>", _CSS + "</head>", 1)
    if not dry:
        tmp = path + ".patch"
        with open(tmp, "wb") as f:
            f.write(new.encode("utf-8"))
        os.replace(tmp, path)
    return n + 1, miss


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--only", nargs="*", default=[])
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    tops = [os.path.join(a.root, o) for o in a.only] if a.only else [a.root]
    files = []
    for top in tops:
        if not os.path.isdir(top):
            sys.exit(f"nincs ilyen mappa: {top}")
        for dp, _, fs in os.walk(top):
            files += [(os.path.join(dp, f), a.dry) for f in fs if f.lower().endswith(".html")]
    print(f"átnézendő HTML fájl: {len(files)}", flush=True)
    chg = links = miss = 0
    with Pool(a.jobs) as pool:
        for k, (n, mi) in enumerate(pool.imap_unordered(_patch, files, chunksize=200), 1):
            if n:
                chg += 1
                links += n - 1
            miss += mi
            if k % 100000 == 0:
                print(f"  {k}/{len(files)}: javított oldal {chg}, lapozó-link {links}", flush=True)
    print(f"kész{' (próba, nem írt)' if a.dry else ''}: javított oldal {chg}, lapozó-link {links}; célfájl nélküli lapozó-elem: {miss}", flush=True)


if __name__ == "__main__":
    main()
