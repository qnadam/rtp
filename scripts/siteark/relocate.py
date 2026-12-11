#!/usr/bin/env python3
"""Kész kimenet átrendezése helyben: egy webhely gyökerében lévő szétosztó mappák (_00 … _ff) egy közös almappába (pl. html/) kerülnek,
és az ÖSSZES relatív hivatkozás (a webhely oldalain és a mellette lévő többi webhelyén is) átíródik az új helyekre.

  python3 relocate.py --root /a/web/gyökér --site fotozz.hu --into html [--urlmap /Volumes/shr/minden/siteark/fotozz/urlmap.tsv] [--dry]

--root    a kimenet gyökere (benne a <webhely> mappák egymás mellett)
--site    az átrendezendő webhely mappája (pl. fotozz.hu)
--into    az új almappa a webhely mappáján belül (alapért.: html)
--only    mely webhely-mappák oldalait nézze át hivatkozásokért (alapért.: a gyökér összes mappája); gyorsítás: csak a helyi mappák
--urlmap  a webhely urlmap.tsv-je: útvonalai ugyanígy átíródnak (a testvér-webhelyek későbbi átírásához / patch_links.py-hoz)
Állapotfüggetlen és újrafuttatható: ami már az új helyen van, azt nem bántja; a megszakadt futás folytatható.
Csak a Python szabványos könyvtárát használja."""
import argparse, os, re, sys
import urllib.parse as up
from multiprocessing import Pool

_G = {}
BUCKET = re.compile(r"^_[0-9a-f]{2,3}$")
ATTR = re.compile(r"""(\b(?:href|src|data-src|poster|action)\s*=\s*)(["'])(.*?)\2""", re.I | re.S)
SRCSET = re.compile(r"""(\bsrcset\s*=\s*)(["'])(.*?)\2""", re.I | re.S)
CSSURL = re.compile(r"""(url\(\s*)(["']?)([^)"']+)\2(\s*\))""", re.I)


def newpath(rel, site, into):
    """Egy útvonal (a gyökérhez képest, / jelekkel) új helye."""
    parts = rel.split("/")
    if len(parts) >= 2 and parts[0] == site and BUCKET.match(parts[1]):
        return "/".join([site, into] + parts[1:])
    return rel


def relocate_ref(ref, p_old, p_new):
    """Egy hivatkozás átírása; None, ha nem kell változtatni."""
    s = ref.strip()
    if not s or s.startswith(("#", "/", "data:", "javascript:", "mailto:", "tel:")) or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", s):
        return None
    m = re.match(r"^([^?#]*)(.*)$", s, re.S)
    path, tail = m.group(1), m.group(2)
    if not path:
        return None
    tgt_old = os.path.normpath(os.path.join(os.path.dirname(p_old), up.unquote(path))).replace(os.sep, "/")
    tgt_new = newpath(tgt_old, _G["site"], _G["into"])
    if tgt_new == tgt_old and p_new == p_old:
        return None
    out = up.quote(os.path.relpath(tgt_new, os.path.dirname(p_new)).replace(os.sep, "/"))
    if path.endswith("/") and not out.endswith("/"):
        out += "/"
    return out + tail


def convert(text, p_old, p_new):
    n = 0

    def one(ref):
        nonlocal n
        r = relocate_ref(ref, p_old, p_new)
        if r is None:
            return ref
        n += 1
        return r

    def a(m):
        return m.group(1) + m.group(2) + one(m.group(3)) + m.group(2)

    def ss(m):
        items = []
        for it in m.group(3).split(","):
            bits = it.strip().split(None, 1)
            items.append(" ".join([one(bits[0])] + bits[1:]) if bits else it)
        return m.group(1) + m.group(2) + ", ".join(items) + m.group(2)

    def c(m):
        return m.group(1) + m.group(2) + one(m.group(3)) + m.group(2) + m.group(4)
    text = ATTR.sub(a, text)
    text = SRCSET.sub(ss, text)
    text = CSSURL.sub(c, text)
    return text, n


def _init(root, site, into, dry):
    _G.update(root=root, site=site, into=into, dry=dry)


def _do(p_old):
    root, site, into, dry = _G["root"], _G["site"], _G["into"], _G["dry"]
    p_new = newpath(p_old, site, into)
    src = os.path.join(root, p_old)
    dst = os.path.join(root, p_new)
    moved = p_new != p_old
    n = 0
    if p_old.lower().endswith((".html", ".htm", ".css")):
        try:
            text = open(src, "rb").read().decode("utf-8")
        except (OSError, UnicodeDecodeError):
            text = None
        if text is not None:
            new, n = convert(text, p_old, p_new)
            if (n or moved) and not dry:
                if moved:
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                tmp = dst + ".relocate"
                with open(tmp, "wb") as f:
                    f.write(new.encode("utf-8"))
                os.replace(tmp, dst)
                if moved:
                    os.remove(src)
            return int(moved), int(n > 0), n
    if moved and not dry:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.replace(src, dst)
    return int(moved), 0, 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--site", required=True)
    ap.add_argument("--into", default="html")
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--urlmap")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    top = os.path.join(a.root, a.site)
    if not os.path.isdir(top):
        sys.exit(f"nincs ilyen mappa: {top}")
    if os.path.exists(os.path.join(top, a.into)) and not os.path.isdir(os.path.join(top, a.into)):
        sys.exit("az új almappa neve foglalt")
    dirs = a.only if a.only else sorted(d for d in os.listdir(a.root) if os.path.isdir(os.path.join(a.root, d)))
    if a.site not in dirs:
        dirs.append(a.site)
    files, buckets = [], 0
    for d in dirs:
        for dp, dn, fs in os.walk(os.path.join(a.root, d)):
            rel = os.path.relpath(dp, a.root).replace(os.sep, "/")
            if rel == f"{a.site}/{a.into}" or rel.startswith(f"{a.site}/{a.into}/"):
                continue            # már az új helyen: a hivatkozásaik rendben vannak
            if rel.count("/") == 1 and rel.startswith(a.site + "/") and BUCKET.match(rel.split("/")[1]):
                buckets += 1
            for f in fs:
                if f.endswith(".relocate"):
                    continue
                files.append(rel + "/" + f if rel != "." else f)
    print(f"szétosztó mappa az új helyre: {buckets}; átnézendő fájl: {len(files)}{' (próba, nem ír)' if a.dry else ''}", flush=True)
    mv = chg = links = 0
    with Pool(a.jobs, initializer=_init, initargs=(a.root, a.site, a.into, a.dry)) as pool:
        for k, (m, c, n) in enumerate(pool.imap_unordered(_do, files, chunksize=200), 1):
            mv += m; chg += c; links += n
            if k % 50000 == 0:
                print(f"  {k}/{len(files)}: áthelyezett {mv}, átírt fájl {chg}, hivatkozás {links}", flush=True)
    if not a.dry:
        for dp, dn, fs in os.walk(top, topdown=False):       # az üres régi mappák
            if os.path.dirname(dp) == top and BUCKET.match(os.path.basename(dp)):
                try:
                    os.rmdir(dp)
                except OSError:
                    pass
    if a.urlmap and os.path.exists(a.urlmap) and not a.dry:
        lines = open(a.urlmap, encoding="utf-8").read().split("\n")
        out = []
        for l in lines:
            u, _, t = l.partition("\t")
            out.append(u + "\t" + newpath(t, a.site, a.into) if t else l)
        open(a.urlmap, "w", encoding="utf-8").write("\n".join(out))
        print(f"url-térkép frissítve: {a.urlmap}", flush=True)
    print(f"kész{' (próba)' if a.dry else ''}: áthelyezett fájl {mv}, átírt fájl {chg}, átírt hivatkozás {links}", flush=True)


if __name__ == "__main__":
    main()
