#!/usr/bin/env python3
"""A fotóoldalak ELŐZŐ KÉP / KÖVETKEZŐ KÉP gombjainak javítása:
 - a szomszéd fotó képnézőjére (_kep.html?f=foto/_NNN000/ID-original.jpg) mutató gomb a fotó oldalára mutat, ha az létezik;
 - ha a célfotónak nincs oldala (és a holt, sima szöveggé alakult gomboknál sem tudjuk a célt), a gomb a legközelebbi kisebb
   (ELŐZŐ) vagy nagyobb (KÖVETKEZŐ) azonosítójú, a kimenetben létező fotóoldalra mutat. Ez tipp (a lista sorrendje néha eltér).

  python3 patch_photo_nav.py --root $OUT --site fotozz.hu [--dry]

Csak a Python szabványos könyvtárát használja; idempotens."""
import argparse, bisect, os, re
from multiprocessing import Pool

BTN = re.compile(r'<a class="button" href="(?:\.\./)*_kep\.html\?f=foto/_(\d{6})/(\d+)-original\.jpg">(ELŐZŐ\s+KÉP|KÖVETKEZŐ\s+KÉP)</a>')
SPAN = re.compile(r'<span class="button" title="a hivatkozott oldal nincs a mentésben">(ELŐZŐ\s+KÉP|KÖVETKEZŐ\s+KÉP)</span>')
_G = {}


def d(i):
    return "_%06d" % (i // 1000 * 1000)


def rel(frm, to):
    return f"{to}.html" if d(frm) == d(to) else f"../{d(to)}/{to}.html"


def _init(ids):
    _G["set"] = ids
    _G["ids"] = sorted(ids)


def near(own, prev):
    """A legközelebbi létező fotóoldal azonosítója az adott irányban (ELŐZŐ: kisebb, KÖVETKEZŐ: nagyobb), vagy None."""
    ids = _G["ids"]
    k = bisect.bisect_left(ids, own)
    if prev:
        return ids[k - 1] if k > 0 else None
    k = k + 1 if k < len(ids) and ids[k] == own else k
    return ids[k] if k < len(ids) else None


def fix(args):
    path, own, dry = args
    try:
        text = open(path, encoding="utf-8").read()
    except (OSError, UnicodeDecodeError):
        return 0
    if "_kep.html?f=foto/" not in text and "nincs a mentésben" not in text:
        return 0
    n = 0

    def link(label, tid):
        nonlocal n
        if tid is None or tid == own:
            return None
        n += 1
        return '<a class="button" href="%s">%s</a>' % (rel(own, tid), label)

    def sub(m):
        tid = int(m.group(2))
        if tid == own:
            return m.group(0)
        if tid not in _G["set"]:
            tid = near(own, m.group(3).startswith("ELŐZŐ"))
        return link(m.group(3), tid) or m.group(0)

    def sub_span(m):
        return link(m.group(1), near(own, m.group(1).startswith("ELŐZŐ"))) or m.group(0)

    new = SPAN.sub(sub_span, BTN.sub(sub, text))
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
