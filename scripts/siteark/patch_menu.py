#!/usr/bin/env python3
"""Kész kimenet utólagos javítása: egy menüpont (a felirata alapján azonosított hivatkozás) célmappájának cseréje.

Pl. a pixinfo főmenü „Fényképezőgépek" pontja a (offline nem használható, AJAX-os) fenykepezogep-kereso oldalra mutat;
ezt a fenykepezogepek oldalra irányítjuk. A relatív előtag változatlan marad, csak a mappa neve cserélődik. Csak az a <a> változik,
amelynek a látható felirata pontosan a --label.

Használat (csak a Python szabványos könyvtára kell):
  python3 patch_menu.py --root /Volumes/T7/pixinfo/fotozz-out --only pixinfo.com --from fenykepezogep-kereso --to fenykepezogepek --label "Fényképezőgépek" [--dry]
"""
import argparse, os, re, sys
from multiprocessing import Pool

_G = {}


def _init(frm, to, label):
    _G["rx"] = re.compile(r'(<a\b[^>]*\bhref=")((?:\.\./)*)%s(/index\.html"[^>]*>(?:\s*<[^>]*>)*\s*)%s(?=\s*(?:<|$))' % (re.escape(frm), re.escape(label)), re.S)
    _G["to"], _G["label"] = to, label


def _patch(args):
    path, dry = args
    try:
        text = open(path, "rb").read().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return 0
    new, cnt = _G["rx"].subn(lambda m: m.group(1) + m.group(2) + _G["to"] + m.group(3) + _G["label"], text)
    if cnt and not dry:
        tmp = path + ".patch"
        with open(tmp, "wb") as f:
            f.write(new.encode("utf-8"))
        os.replace(tmp, path)
    return cnt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--only", nargs="*", default=[])
    ap.add_argument("--from", dest="frm", required=True)
    ap.add_argument("--to", required=True)
    ap.add_argument("--label", required=True)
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
    chg = links = 0
    with Pool(a.jobs, initializer=_init, initargs=(a.frm, a.to, a.label)) as pool:
        for n in pool.imap_unordered(_patch, files, chunksize=200):
            chg += 1 if n else 0
            links += n
    print(f"kész{' (próba, nem írt)' if a.dry else ''}: javított fájl {chg}, átírt menülink {links}", flush=True)


if __name__ == "__main__":
    main()
