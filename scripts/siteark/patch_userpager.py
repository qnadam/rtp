#!/usr/bin/env python3
"""A felhasználók névvel elért képlistáin (pl. /Azúr) a lapozó ELSŐ/ELŐZŐ/KÖVETKEZŐ/UTOLSÓ gombjai nem működnek, ha a
névvel elért lapok nincsenek a mentésben (ékezetes nevek). Ugyanezt a listát a felhasznalo_oldala?Felhasznalo_ID=… lapok is
tartalmazzák: a holt gombokat ezekre a lapokra irányítja (az azonosítót az oldal ADATOK linkje adja).

  python3 patch_deleted_list.py ... (előbb) majd:
  python3 patch_userpager.py --root $OUT --maps /Volumes/shr/minden/siteark [--site fotozz] [--dry]

Csak a Python szabványos könyvtárát és a mellette lévő siteark.py-t használja; idempotens."""
import argparse, os, re, sys, urllib.parse as up
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import siteark as sa

DEAD = re.compile(r'<span class="button" title="a hivatkozott oldal nincs a mentésben">(ELSŐ|ELŐZŐ|KÖVETKEZŐ|UTOLSÓ)</span>')
CUR = re.compile(r'name="fotok_oldal"\s+type="hidden"\s+value="(\d+)"')
NPG = re.compile(r"""chk_lapozo\(this,\s*'fotok',\s*(\d+)\)|ugras\(this,\s*"[^"]*",\s*(\d+),""")
UID = re.compile(r"felhasznalo_adatai__q_Felhasznalo_ID(?:%3D|=)(\d+)")
_G = {}


def _init(maps, site):
    st = sa.SITES[site]
    m = {}
    for l in open(os.path.join(maps, site, "urlmap.tsv"), encoding="utf-8"):
        if "felhasznalo_oldala" in l:
            u, _, t = l.rstrip("\n").partition("\t")
            if t:
                m[u] = t
    _G.update(site=st, map=m)


def target(uid, n):
    st, m = _G["site"], _G["map"]
    q = f"/felhasznalo_oldala?Felhasznalo_ID={uid}" + (f"&fotok_oldal={n}" if n else "")
    for cand in ([q] if n else [q, q + "&fotok_oldal=0"]):
        t = m.get(sa.norm(st, "https://%s%s" % (st["canon"], cand)))
        if t:
            return t
    return None


def fix(args):
    path, root, dry = args
    try:
        text = open(path, encoding="utf-8").read()
    except (OSError, UnicodeDecodeError):
        return path, 0, 0
    if "a hivatkozott oldal nincs a mentésben" not in text:
        return path, 0, 0
    if "Kategoria_ID" in os.path.basename(path) or 'name="Kategoria_ID"' in text:
        return path, 0, 0                      # kategóriaszűrt lista: más oldalakra mutat, nem javítjuk
    c, n, u = CUR.search(text), NPG.search(text), UID.search(text)
    if not (c and n and u):
        why = "nincs oldalszám (fotok_oldal)" if not c else "nincs oldalszám-összesítő (chk_lapozo/ugras)" if not n else "nincs ADATOK/azonosító link"
        return path, 0, why
    cur, total, uid = int(c.group(1)), int(n.group(1) or n.group(2)), u.group(1)
    want = {"ELSŐ": 0, "ELŐZŐ": cur - 1, "KÖVETKEZŐ": cur + 1, "UTOLSÓ": total - 1}
    here = os.path.dirname(os.path.relpath(path, root))
    done = 0

    def sub(m):
        nonlocal done
        k = want[m.group(1)]
        if k < 0 or k >= total:
            return m.group(0)
        t = target(uid, k)
        if not t:
            return m.group(0)
        done += 1
        return '<a class="button" href="%s">%s</a>' % (up.quote(os.path.relpath(t, here)), m.group(1))

    new = DEAD.sub(sub, text)
    if done and not dry:
        tmp = path + ".patch"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(new)
        os.replace(tmp, path)
    return path, done, ("a cél nincs a térképen" if not done else 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--maps", required=True)
    ap.add_argument("--site", default="fotozz")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    top = os.path.join(a.root, sa.SITES[a.site]["canon"])
    files = [(os.path.join(dp, f), a.root, a.dry) for dp, _, fs in os.walk(top) for f in fs if f.endswith(".html")]
    print(f"átnézendő oldal: {len(files)}", flush=True)
    btn = pages = unk = 0
    why = {}
    with Pool(a.jobs, initializer=_init, initargs=(a.maps, a.site)) as pool:
        for p, d, bad in pool.imap_unordered(fix, files, chunksize=500):
            if d:
                btn += d
                pages += 1
                if pages <= 5:
                    print("  javítva:", os.path.relpath(p, a.root), d)
            if bad:
                unk += 1
                why.setdefault(bad, []).append(os.path.relpath(p, a.root))
    for k, v in sorted(why.items(), key=lambda x: -len(x[1])):
        print(f"  nem javítható: {k}: {len(v)} oldal; pl. " + "; ".join(v[:3]))
    print(f"kész{' (próba)' if a.dry else ''}: javított oldal {pages}, újra működő gomb {btn}; nem javítható (holt gomb marad): {unk}")


if __name__ == "__main__":
    main()
