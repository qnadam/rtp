#!/usr/bin/env python3
"""A fotóoldalak ELŐZŐ KÉP / KÖVETKEZŐ KÉP gombjai közül azoknak a javítása, amelyek a szomszéd fotó képnézőjére
(_kep.html?f=foto/_NNN000/ID-original.jpg) mutatnak, miközben a fotó oldala már létezik a kimenetben (a rewrite idején még
nem volt oldala, csak képe; azóta pótlódott). Az ilyen gomb a fotó oldalára mutat.

  python3 patch_photo_nav.py --root $OUT --site fotozz.hu [--dry]

Csak a Python szabványos könyvtárát használja; idempotens."""
import argparse, os, re
from multiprocessing import Pool

BTN = re.compile(r'<a class="button" href="(?:\.\./)*_kep\.html\?f=foto/_(\d{6})/(\d+)-original\.jpg">(ELŐZŐ\s+KÉP|KÖVETKEZŐ\s+KÉP)</a>')
_G = {}


def d(i):
    return "_%06d" % (i // 1000 * 1000)


def rel(frm, to):
    return f"{to}.html" if d(frm) == d(to) else f"../{d(to)}/{to}.html"


def _init(ids):
    _G["ids"] = ids


def fix(args):
    path, own, dry = args
    try:
        text = open(path, encoding="utf-8").read()
    except (OSError, UnicodeDecodeError):
        return 0
    if "_kep.html?f=foto/" not in text:
        return 0
    n = 0

    def sub(m):
        nonlocal n
        tid = int(m.group(2))
        if tid == own or tid not in _G["ids"]:
            return m.group(0)
        n += 1
        return '<a class="button" href="%s">%s</a>' % (rel(own, tid), m.group(3))

    new = BTN.sub(sub, text)
    if n and not dry:
        tmp = path + ".patch"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(new)
        os.replace(tmp, path)
    return n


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
    ids = set(paths)
    print(f"fotóoldal a kimenetben: {len(ids)}", flush=True)
    pages = btns = 0
    with Pool(a.jobs, initializer=_init, initargs=(ids,)) as pool:
        for n in pool.imap_unordered(fix, [(p, i, a.dry) for i, p in paths.items()], chunksize=500):
            if n:
                pages += 1
                btns += n
    print(f"kész{' (próba)' if a.dry else ''}: javított oldal {pages}, átirányított gomb {btns}")


if __name__ == "__main__":
    main()
