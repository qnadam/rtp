#!/usr/bin/env python3
"""Kész kimenet utólagos javítása: a testvér-webhelyekre mutató abszolút hivatkozások (href/src, CSS url()) relatív útvonalra cserélése.

Használat (a siteark.py-nak ugyanabban a mappában kell lennie; csak a Python szabványos könyvtára kell):
  python3 patch_links.py --site fotozz --root /ide/ahol/a/fotozz.hu/mappa/van --maps /Volumes/shr/minden/siteark [--dry]

--site   a javítandó webhely kulcsa (pixinfo, fotozz, milc, lensbuyersguide)
--root   a kimenet gyökere: az a mappa, amelyben a <webhely>.hu / .com mappák egymás mellett lesznek
--maps   a mappa, amelyben a <webhely>/urlmap.tsv fájlok vannak (a siteark adatmappája)
"""
import argparse, html, os, re, sys
import urllib.parse as up
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import siteark as sa

_G = {}


def _load(maps, me):
    sib = []
    for name, st in sa.SITES.items():
        if name == me or name == "test":
            continue
        f = os.path.join(maps, name, "urlmap.tsv")
        if not os.path.exists(f):
            print(f"figyelem: nincs térkép: {f} (a {st['canon']} hivatkozásai nem javíthatók)", flush=True)
            continue
        m = {}
        for l in open(f, encoding="utf-8"):
            u, _, t = l.rstrip("\n").partition("\t")
            if t:
                m[u] = t
        nr = sa.apply_redirects(st, m, os.path.join(maps, name, "redirects.tsv"))
        sib.append((st, m))
        print(f"térkép: {st['canon']}: {len(m)} url" + (f" (+{nr} átirányított cím)" if nr else ""), flush=True)
    return sib


def _init(maps, me):
    _G["sib"] = _load_quiet(maps, me)
    hosts = sorted({h for st, _ in _G["sib"] for h in st["hosts"]}, key=len, reverse=True)
    h = "|".join(re.escape(x) for x in hosts)
    _G["attr"] = re.compile(r'(\b(?:href|src)\s*=\s*)(["\'])(https?://(?:%s)(?::\d+)?[^"\'\s]*)\2' % h, re.I)
    _G["css"] = re.compile(r'(url\(\s*)(["\']?)(https?://(?:%s)(?::\d+)?[^"\')\s]*)\2(\s*\))' % h, re.I)


def _load_quiet(maps, me):
    import io, contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        return _load(maps, me)


def _target(raw):
    r = html.unescape(raw)
    base, _, frag = r.partition("#")
    for st, m in _G["sib"]:
        host = (up.urlsplit(base).hostname or "").lower()
        if host in st["hosts"]:
            u = sa.norm(st, base)
            t = m.get(u) if u else None
            if not t and u:                       # záró perjellel / nélküle mentett cím
                t = m.get(u[:-1] if u.endswith("/") and len(up.urlsplit(u).path) > 1 else u + "/")
            return t, frag, st["canon"]
    return None, "", ""


def _patch(args):
    root, rel, dry = args
    path = os.path.join(root, rel)
    try:
        data = open(path, "rb").read()
        text = data.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return rel, 0, []
    miss, n = [], 0
    here = os.path.dirname(rel)

    def rp(raw):
        nonlocal n
        t, frag, _ = _target(raw)
        if not t:
            miss.append(html.unescape(raw))
            return None
        n += 1
        return up.quote(os.path.relpath(t, here)) + ("#" + frag if frag else "")

    def sub_attr(m):
        r = rp(m.group(3))
        return m.group(0) if r is None else m.group(1) + m.group(2) + html.escape(r, quote=False) + m.group(2)

    def sub_css(m):
        r = rp(m.group(3))
        return m.group(0) if r is None else m.group(1) + m.group(2) + r + m.group(2) + m.group(4)

    new = _G["attr"].sub(sub_attr, text) if not rel.endswith(".css") else text
    new = _G["css"].sub(sub_css, new)
    if n and not dry and new != text:
        tmp = path + ".patch"
        with open(tmp, "wb") as f:
            f.write(new.encode("utf-8"))
        os.replace(tmp, path)
    return rel, n, miss


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--maps", required=True)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--dry", action="store_true", help="csak számol, nem ír")
    a = ap.parse_args()
    site = sa.SITES[a.site]
    top = os.path.join(a.root, site["canon"])
    if not os.path.isdir(top):
        sys.exit(f"nincs ilyen mappa: {top}")
    _load(a.maps, a.site)
    files = []
    for dp, _, fs in os.walk(top):
        for f in fs:
            if f.lower().endswith((".html", ".htm", ".css")):
                files.append((a.root, os.path.relpath(os.path.join(dp, f), a.root), a.dry))
    print(f"átnézendő HTML/CSS fájl: {len(files)}", flush=True)
    chg = links = 0
    missing = {}
    with Pool(a.jobs, initializer=_init, initargs=(a.maps, a.site)) as pool:
        for k, (rel, n, miss) in enumerate(pool.imap_unordered(_patch, files, chunksize=200), 1):
            if n:
                chg += 1
                links += n
            for u in miss:
                missing[u] = missing.get(u, 0) + 1
            if k % 20000 == 0:
                print(f"  {k}/{len(files)}: javított fájl {chg}, hivatkozás {links}", flush=True)
    out = os.path.join(a.root, "patch_links_nem_talalt.txt")
    with open(out, "w", encoding="utf-8") as f:
        for u, c in sorted(missing.items(), key=lambda x: -x[1]):
            f.write("%d\t%s\n" % (c, u))
    print(f"kész{' (próba, nem írt)' if a.dry else ''}: javított fájl {chg}, átírt hivatkozás {links}; "
          f"testvér-webhelyre mutató, de a térképen nem szereplő: {len(missing)} különböző URL (lista: {out})", flush=True)


if __name__ == "__main__":
    main()
