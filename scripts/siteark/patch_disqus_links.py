#!/usr/bin/env python3
"""Kész kimenet utólagos javítása: a Disqus-hozzászólásokban maradt disq.us/url?url=… átirányító linkek kicsomagolása a tényleges célra.
Utána a patch_links.py --site <webhely> a testvér-webhelyekre mutatókat relatívra írja.

Használat (a siteark.py-nak ugyanabban a mappában kell lennie; csak a Python szabványos könyvtára kell):
  python3 patch_disqus_links.py --root /Volumes/T7/pixinfo/fotozz-out [--only pixinfo.com] [--dry]
"""
import argparse, html, os, re, sys
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import siteark as sa

_ATTR = re.compile(r'(\bhref\s*=\s*)(["\'])(https?://disq\.us/url\?[^"\']*)\2', re.I)


def _patch(args):
    path, dry = args
    try:
        data = open(path, "rb").read()
        if b"disq.us/url" not in data:
            return 0, 0
        text = data.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return 0, 0
    n = bad = 0

    def sub(m):
        nonlocal n, bad
        raw = html.unescape(m.group(3))
        u = sa.dq_unwrap(raw)
        if u == raw:
            bad += 1
            return m.group(0)
        n += 1
        return m.group(1) + m.group(2) + html.escape(u, quote=False) + m.group(2)

    new = _ATTR.sub(sub, text)
    if n and not dry:
        tmp = path + ".patch"
        with open(tmp, "wb") as f:
            f.write(new.encode("utf-8"))
        os.replace(tmp, path)
    return n, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--only", nargs="*", default=[], help="csak ezek a webhely-mappák a gyökérben (pl. pixinfo.com)")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--dry", action="store_true", help="csak számol, nem ír")
    a = ap.parse_args()
    tops = [os.path.join(a.root, o) for o in a.only] if a.only else [a.root]
    files = []
    for top in tops:
        if not os.path.isdir(top):
            sys.exit(f"nincs ilyen mappa: {top}")
        for dp, _, fs in os.walk(top):
            files += [(os.path.join(dp, f), a.dry) for f in fs if f.lower().endswith((".html", ".htm"))]
    print(f"átnézendő HTML fájl: {len(files)}", flush=True)
    chg = links = bad = 0
    with Pool(a.jobs) as pool:
        for k, (n, b) in enumerate(pool.imap_unordered(_patch, files, chunksize=200), 1):
            chg += 1 if n else 0
            links += n
            bad += b
            if k % 50000 == 0:
                print(f"  {k}/{len(files)}: javított fájl {chg}, kicsomagolt link {links}", flush=True)
    print(f"kész{' (próba, nem írt)' if a.dry else ''}: javított fájl {chg}, kicsomagolt link {links}; nem kicsomagolható disq.us link: {bad}", flush=True)


if __name__ == "__main__":
    main()
