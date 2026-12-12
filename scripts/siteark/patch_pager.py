#!/usr/bin/env python3
"""Kész kimenet utólagos javítása: a FacetWP-lapozó (<a class="facetwp-page" data-page="N">, href nélkül, AJAX-os) valódi relatív linkekre cserélése.

A cél: <alap>/page/N/index.html (az 1. oldal: <alap>/index.html), ha létezik a lemezen. Az <alap> az oldal saját mappája, vagy ha az oldal
.../page/M/index.html, akkor a "page" mappa szülője. Ahol a cél nincs meg, a link marad változatlan.

Használat (csak a Python szabványos könyvtára kell):
  python3 patch_pager.py --root /Volumes/T7/pixinfo/fotozz-out [--only pixinfo.com] [--dry]
"""
import argparse, os, re, sys
from multiprocessing import Pool

_A = re.compile(r'<a\b([^>]*\bclass="[^"]*\bfacetwp-page\b[^"]*"[^>]*)>', re.I)
_DP = re.compile(r'\bdata-page="(\d+)"')


def _base(path):
    d = os.path.dirname(path)
    m = re.match(r"^(.*)[/\\]page[/\\](\d+)$", d)
    return (m.group(1) if m else d)


def _patch(args):
    path, dry = args
    try:
        data = open(path, "rb").read()
        if b"facetwp-page" not in data:
            return 0, 0
        text = data.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return 0, 0
    base = _base(path)
    here = os.path.dirname(path)
    n = miss = 0

    def sub(m):
        nonlocal n, miss
        a = m.group(1)
        if re.search(r"\bhref=", a):
            return m.group(0)
        k = _DP.search(a)
        if not k:
            return m.group(0)
        pg = int(k.group(1))
        tgt = os.path.join(base, "index.html") if pg <= 1 else os.path.join(base, "page", str(pg), "index.html")
        if not os.path.isfile(tgt):
            miss += 1
            return m.group(0)
        n += 1
        rel = os.path.relpath(tgt, here).replace(os.sep, "/")
        return '<a%s href="%s" onclick="event.stopPropagation()">' % (a, rel)

    new = _A.sub(sub, text)
    if n and not dry:
        tmp = path + ".patch"
        with open(tmp, "wb") as f:
            f.write(new.encode("utf-8"))
        os.replace(tmp, path)
    return n, miss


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
            chg += 1 if n else 0
            links += n
            miss += mi
            if k % 100000 == 0:
                print(f"  {k}/{len(files)}: javított fájl {chg}, link {links}", flush=True)
    print(f"kész{' (próba, nem írt)' if a.dry else ''}: javított fájl {chg}, lapozó-link {links}; célfájl nélkül maradt: {miss}", flush=True)


if __name__ == "__main__":
    main()
