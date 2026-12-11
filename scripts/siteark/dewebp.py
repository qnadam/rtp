#!/usr/bin/env python3
"""A WebP Express által készített másolatok (wp-content/webp-express/webp-images/doc-root/…/kep.jpg.webp) kiváltása az eredeti képpel
a kész kimeneten: a hivatkozások az eredeti (kep.jpg) fájlra mutatnak, a felesleges .webp másolatok törölhetők.

  python3 dewebp.py --root /a/web/gyökér --site milc.hu [--only milc.hu pixinfo.com] [--urlmap …/milc/urlmap.tsv] [--delete] [--dry]

Csak azokat a .webp fájlokat váltja ki, amelyeknek az eredetije megvan a kimenetben; a többit nem bántja.
Újrafuttatható. Csak a Python szabványos könyvtárát használja (a mellette lévő relocate.py kell hozzá)."""
import argparse, os, sys
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import relocate as rl

PFX = "wp-content/webp-express/webp-images/doc-root/"
_M = {}


def find_map(root, site):
    base = os.path.join(root, site, PFX)
    m, saved, orphan = {}, 0, 0
    for dp, _, fs in os.walk(base):
        for f in fs:
            if not f.endswith(".webp"):
                continue
            rel = os.path.relpath(os.path.join(dp, f), root).replace(os.sep, "/")
            tail = rel[len(site) + 1 + len(PFX):-len(".webp")]
            orig = site + "/" + tail
            if os.path.exists(os.path.join(root, orig)):
                m[rel] = orig
                saved += os.path.getsize(os.path.join(root, rel))
            else:
                orphan += 1
    return m, saved, orphan


def _init(m, dry, root):
    _M.update(m=m, dry=dry, root=root)
    rl.newpath = lambda rel, site, into: _M["m"].get(rel, rel)
    rl._G.update(site="", into="")


def _do(p):
    path = os.path.join(_M["root"], p)
    try:
        text = open(path, "rb").read().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return 0, 0
    new, n = rl.convert(text, p, p)
    if n and not _M["dry"] and new != text:
        tmp = path + ".dewebp"
        with open(tmp, "wb") as f:
            f.write(new.encode("utf-8"))
        os.replace(tmp, path)
    return int(n > 0), n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--site", required=True, help="a webhely mappája, amelyben a webp-express mappa van (pl. milc.hu)")
    ap.add_argument("--only", nargs="*", default=None, help="mely mappák oldalait írja át (alapért.: csak a --site)")
    ap.add_argument("--urlmap")
    ap.add_argument("--delete", action="store_true", help="a kiváltott .webp fájlok törlése")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    if not os.path.isdir(os.path.join(a.root, a.site)):
        sys.exit("nincs ilyen mappa")
    m, saved, orphan = find_map(a.root, a.site)
    print(f".webp másolat, amelynek megvan az eredetije: {len(m)} ({saved / 1e6:.0f} MB); eredeti nélküli (marad): {orphan}", flush=True)
    files = []
    for d in (a.only or [a.site]):
        for dp, _, fs in os.walk(os.path.join(a.root, d)):
            rel = os.path.relpath(dp, a.root).replace(os.sep, "/")
            if rel.startswith(f"{a.site}/{PFX}"):
                continue
            files += [rel + "/" + f for f in fs if f.lower().endswith((".html", ".htm", ".css"))]
    chg = links = 0
    with Pool(a.jobs, initializer=_init, initargs=(m, a.dry, a.root)) as pool:
        for k, (c, n) in enumerate(pool.imap_unordered(_do, files, chunksize=200), 1):
            chg += c; links += n
            if k % 50000 == 0:
                print(f"  {k}/{len(files)}", flush=True)
    print(f"átírt fájl: {chg}, átírt hivatkozás: {links}{' (próba, nem írt)' if a.dry else ''}", flush=True)
    if a.urlmap and os.path.exists(a.urlmap) and not a.dry:
        out = []
        for l in open(a.urlmap, encoding="utf-8").read().split("\n"):
            u, _, t = l.partition("\t")
            out.append(u + "\t" + m.get(t, t) if t else l)
        open(a.urlmap, "w", encoding="utf-8").write("\n".join(out))
        print("url-térkép frissítve", flush=True)
    if a.delete and not a.dry:
        for rel in m:
            try:
                os.remove(os.path.join(a.root, rel))
            except OSError:
                pass
        for dp, _, _ in os.walk(os.path.join(a.root, a.site, PFX), topdown=False):
            try:
                os.rmdir(dp)
            except OSError:
                pass
        print(f"törölt .webp fájl: {len(m)} ({saved / 1e6:.0f} MB)", flush=True)
    elif m and not a.delete:
        print("(a .webp fájlok megmaradtak; törlés: --delete)", flush=True)


if __name__ == "__main__":
    main()
