#!/usr/bin/env python3
"""Kész kimenet utólagos javítása (egy menetben):
  1. a kereső betöltése minden oldalra: <script src=".../kereso/kereso.js" defer> a </body> elé (a fejléc nyalóka-keresője így helyben működik;
     az indexet a build_search.py építi),
  2. a hírek, cikkek és fényképezőgépek oldalainak "Archívum" nagy címe: Hírek / Cikkek / Fényképezőgépek.

Használat (csak a Python szabványos könyvtára kell):
  python3 patch_search.py --root /Volumes/T7/pixinfo/fotozz-out [--site pixinfo.com] [--dry]
"""
import argparse, os, re, sys
from multiprocessing import Pool

TITLES = {"hirek": "Hírek", "cikkek": "Cikkek", "fenykepezogepek": "Fényképezőgépek"}
_H1 = re.compile(r'(<h1 class="entry-title td-page-title">\s*<span>)Archívum(</span>)')
_G = {}


def _init(site):
    _G["site"] = site


def _patch(args):
    path, dry = args
    try:
        text = open(path, "rb").read().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return 0, 0
    site = _G["site"]
    rel = os.path.relpath(path, site).replace(os.sep, "/")
    new, t, s = text, 0, 0
    sec = rel.split("/")[0]
    if sec in TITLES:
        new, t = _H1.subn(lambda m: m.group(1) + TITLES[sec] + m.group(2), new)
    if "kereso/kereso.js" not in new and "</body>" in new:
        up = os.path.relpath(site, os.path.dirname(path)).replace(os.sep, "/")
        src = ("" if up == "." else up + "/") + "kereso/kereso.js"
        i = new.rfind("</body>")
        new = new[:i] + '<script src="%s" defer></script>' % src + new[i:]
        s = 1
    if (t or s) and not dry:
        tmp = path + ".patch"
        with open(tmp, "wb") as f:
            f.write(new.encode("utf-8"))
        os.replace(tmp, path)
    return t, s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--site", default="pixinfo.com")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    site = os.path.join(a.root, a.site)
    if not os.path.isdir(site):
        sys.exit(f"nincs ilyen mappa: {site}")
    files = []
    for dp, _, fs in os.walk(site):
        files += [(os.path.join(dp, f), a.dry) for f in fs if f.lower().endswith(".html")]
    print(f"átnézendő HTML fájl: {len(files)}", flush=True)
    tit = scr = 0
    with Pool(a.jobs, initializer=_init, initargs=(site,)) as pool:
        for t, s in pool.imap_unordered(_patch, files, chunksize=200):
            tit += t
            scr += s
    print(f"kész{' (próba, nem írt)' if a.dry else ''}: átírt cím {tit}, kereső-szkript beillesztve {scr} oldalba", flush=True)


if __name__ == "__main__":
    main()
