#!/usr/bin/env python3
"""A patch_links_nem_talalt.txt URL-jeinek (testvér-webhelyre mutató, de a térképen nem szereplő linkek) feloldása az élő oldalon:
ha a régi cím ma átirányít egy olyan címre, amely megvan a mentésben (urlmap.tsv), a <maps>/<webhely>/redirects.tsv-be kerül
a "régi URL <TAB> mai URL" sor. Utána a patch_links.py ezeket is relatívra írja át (a redirects.tsv-t ő olvassa).

Használat (a siteark.py-nak ugyanabban a mappában kell lennie):
  python3 resolve_missing.py --list $OUT/patch_links_nem_talalt.txt --maps /Volumes/shr/minden/siteark [--dry] [--delay 0.5]
"""
import argparse, os, sys, time, urllib.request, urllib.parse as up

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import siteark as sa


def parse_list(path):
    """-> egyedi URL-ek a listából (sorok: "<db>\\t<url>" vagy csak "<url>")"""
    seen, res = set(), []
    for l in open(path, encoding="utf-8"):
        u = l.rstrip("\n").split("\t")[-1].strip()
        if u.startswith("http") and u not in seen:
            seen.add(u)
            res.append(u)
    return res


def site_of(url):
    h = (up.urlsplit(url).hostname or "").lower()
    for name, st in sa.SITES.items():
        if name != "test" and h in st["hosts"]:
            return name, st
    return None, None


def resolve(url, timeout=30):
    """Az URL végső címe az átirányítások után (None: hiba / 4xx)."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (siteark resolve)"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.geturl()
    except Exception:
        return None


def load_map(maps, name):
    m = {}
    f = os.path.join(maps, name, "urlmap.tsv")
    if os.path.exists(f):
        for l in open(f, encoding="utf-8"):
            u, _, t = l.rstrip("\n").partition("\t")
            if t:
                m[u] = t
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", required=True)
    ap.add_argument("--maps", required=True)
    ap.add_argument("--delay", type=float, default=0.5)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    maps = {}
    new = {}
    stat = {"feloldva": 0, "nincs a mentésben": 0, "nem változott/hiba": 0}
    urls = parse_list(a.list)
    for i, u in enumerate(urls, 1):
        name, st = site_of(u)
        if not st:
            continue
        if name not in maps:
            maps[name] = load_map(a.maps, name)
        fin = resolve(u)
        time.sleep(a.delay)
        if not fin or sa.norm(st, fin) == sa.norm(st, u):
            stat["nem változott/hiba"] += 1
            continue
        nf = sa.norm(st, fin)
        if nf and sa.sib_lookup(maps[name], nf):
            new.setdefault(name, []).append((u, fin))
            stat["feloldva"] += 1
        else:
            stat["nincs a mentésben"] += 1
        if i % 20 == 0:
            print(f"  {i}/{len(urls)} {stat}", flush=True)
    for name, rows in new.items():
        f = os.path.join(a.maps, name, "redirects.tsv")
        have = set()
        if os.path.exists(f):
            have = {l.split("\t")[0] for l in open(f, encoding="utf-8")}
        add = [(o, n) for o, n in rows if o not in have]
        for o, n in add[:5]:
            print(f"  példa: {o} -> {n}")
        if not a.dry and add:
            with open(f, "a", encoding="utf-8") as fh:
                for o, n in add:
                    fh.write(f"{o}\t{n}\n")
        print(f"{name}: {len(add)} új sor{' (próba, nem írt)' if a.dry else ' -> ' + f}")
    print(stat)


if __name__ == "__main__":
    main()
