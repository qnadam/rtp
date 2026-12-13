#!/usr/bin/env python3
"""A törölt fotók pótoldalaira ELŐZŐ KÉP / KÖVETKEZŐ KÉP gombot tesz (mint a valódi fotóoldalakon): a legközelebbi kisebb és
nagyobb azonosítójú, a kimenetben létező fotóoldalra (valódi vagy törölt) mutat.

  python3 patch_deleted_nav.py --root $OUT --site fotozz.hu [--dry]

Csak a Python szabványos könyvtárát használja; idempotens."""
import argparse, bisect, os, re
from multiprocessing import Pool

MARK = 'font-weight:bold;margin:8px 0 0">Törölt kép</p>'
IMG = re.compile(r'<div class="image">')
_G = {}


def rel(frm, to):
    d = lambda i: "_%06d" % (i // 1000 * 1000)
    return f"{to}.html" if d(frm) == d(to) else f"../{d(to)}/{to}.html"


def _init(ids):
    _G["ids"] = ids


def fix(args):
    path, i, dry = args
    ids = _G["ids"]
    try:
        text = open(path, encoding="utf-8").read()
    except (OSError, UnicodeDecodeError):
        return 0
    if MARK not in text or "ELŐZŐ KÉP" in text or "KÖVETKEZŐ KÉP" in text:
        return 0
    k = bisect.bisect_left(ids, i)
    prev = ids[k - 1] if k > 0 else None
    nxt = ids[k + 1] if k + 1 < len(ids) and ids[k] == i else (ids[k] if k < len(ids) and ids[k] != i else None)
    left = f'<a class="button" href="{rel(i, prev)}">ELŐZŐ KÉP</a>' if prev else ""
    right = f'<a class="button" href="{rel(i, nxt)}">KÖVETKEZŐ KÉP</a>' if nxt else ""
    nav = ('<table cellspacing="0" class="pager" summary="lapozó"><tr><td class="left">%s</td><td class="center"></td>'
           '<td class="right">%s</td></tr></table>' % (left, right))
    m = IMG.search(text)
    if not m:
        return 0
    new = text[:m.start()] + nav + text[m.start():]
    if not dry:
        tmp = path + ".patch"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(new)
        os.replace(tmp, path)
    return 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--site", default="fotozz.hu")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    top = os.path.join(a.root, a.site, "foto")
    paths = {}
    for dp, _, fs in os.walk(top):
        for f in fs:
            m = re.fullmatch(r"(\d+)\.html", f)
            if m:
                paths[int(m.group(1))] = os.path.join(dp, f)
    ids = sorted(paths)
    print(f"fotóoldal a kimenetben: {len(ids)}", flush=True)
    work = [(p, i, a.dry) for i, p in paths.items()]
    n = 0
    with Pool(a.jobs, initializer=_init, initargs=(ids,)) as pool:
        for r in pool.imap_unordered(fix, work, chunksize=500):
            n += r
    print(f"kész{' (próba)' if a.dry else ''}: gombot kapott törölt oldal: {n}")


if __name__ == "__main__":
    main()
