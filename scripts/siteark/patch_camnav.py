#!/usr/bin/env python3
"""Kész kimenet utólagos javítása: a fenykepezogepek/ oldalain a (rejtett, AJAX-os) szűrők helyére statikus navigációs blokk.

A blokk a mappaszerkezetből épül: <alap>/markak/<x>/index.html, kategoria/<x>/…, bajonettek/… (csak a közvetlen gyerekmappák,
amelyekben van index.html). A feliratot a --facets fájlokból veszi: az élő oldal mentett forrása, amelyben a window.FWP_JSON a szűrők listáját
(brands, categories, mounts) tartalmazza (data-value = mappanév, facetwp-display-value = felirat). Ami nincs benne, annak a mappanévből képzett felirat
(kötőjelek helyett szóköz, nagy kezdőbetű) jut. A linkek relatívak az adott oldaltól.

Használat (csak a Python szabványos könyvtára kell):
  curl -sL https://pixinfo.com/fenykepezogepek/ -o /tmp/fp.html; curl -sL https://pixinfo.com/fenykepezogep-kereso/ -o /tmp/fk.html
  python3 patch_camnav.py --root /Volumes/T7/pixinfo/fotozz-out --facets /tmp/fp.html /tmp/fk.html [--site pixinfo.com] [--section fenykepezogepek] [--dry]
"""
import argparse, html, json, os, re, sys
from multiprocessing import Pool

GROUPS = [("markak", "Márkák", "brands"), ("kategoria", "Kategóriák", "categories"), ("bajonettek", "Bajonettek", "mounts")]
_FAC = re.compile(r'<div class="pixinfo-facets">.*?<div class="facetwp-sort">\s*</div>\s*</div>|<nav class="pixinfo-camnav">.*?</nav>', re.S)
_G = {}


def load_facets(files):
    """-> {facet-név: {data-value: felirat}} az élő oldalak window.FWP_JSON.preload_data.facets mezőiből"""
    out = {}
    for f in files:
        t = open(f, encoding="utf-8", errors="replace").read()
        i = t.find("window.FWP_JSON")
        if i < 0:
            print(f"figyelem: nincs FWP_JSON: {f}", flush=True)
            continue
        try:
            obj, _ = json.JSONDecoder().raw_decode(t, t.find("{", i))
        except ValueError:
            print(f"figyelem: nem olvasható FWP_JSON: {f}", flush=True)
            continue
        for name, h in ((obj.get("preload_data") or {}).get("facets") or {}).items():
            d = out.setdefault(name, {})
            for m in re.finditer(r'data-value="([^"]*)"[^>]*>.*?<span class="facetwp-display-value">(.*?)</span>', h or "", re.S):
                d.setdefault(m.group(1), html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip())
    return out


def _pretty(slug):
    return " ".join(w.capitalize() for w in slug.replace("_", "-").split("-"))


def scan(sect, facets):
    out = []
    for d, title, fname in GROUPS:
        base = os.path.join(sect, d)
        if not os.path.isdir(base):
            continue
        lab = facets.get(fname, {})
        items = []
        for n in sorted(os.listdir(base)):
            if os.path.isfile(os.path.join(base, n, "index.html")):
                items.append((n, lab.get(n) or _pretty(n)))
        if items:
            out.append((d, title, sorted(items, key=lambda x: x[1].lower())))
    # az "összes" pont: a fenykepezogepek kategória a márkák végére kerül, a lista gyökerére mutat (n = "" -> a szekció gyökere)
    cat = next((g for g in out if g[0] == "kategoria"), None)
    brands = next((g for g in out if g[0] == "markak"), None)
    if cat and any(n == "fenykepezogepek" for n, _ in cat[2]):
        cat[2][:] = [(n, l) for n, l in cat[2] if n != "fenykepezogepek"]
        if brands:
            brands[2].append(("", "Összes"))
    return [g for g in out if g[2]]


def _init(sect, groups):
    _G["sect"], _G["groups"] = sect, groups


def _patch(args):
    path, dry = args
    try:
        text = open(path, "rb").read().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return 0
    if 'class="pixinfo-facets"' not in text and 'class="pixinfo-camnav"' not in text:
        return 0
    here = os.path.dirname(path)
    sect, groups = _G["sect"], _G["groups"]
    parts = ['<nav class="pixinfo-camnav"><style>.pixinfo-camnav{margin:0 0 24px;font-size:13px;line-height:1.9}.pixinfo-camnav b{margin-right:6px;font-size:13px;font-weight:600}'
             '.pixinfo-camnav a{display:inline-block;margin:0 10px 0 0;white-space:nowrap}.pixinfo-camnav a.cur{font-weight:600}</style>']
    for d, title, items in groups:
        ls = []
        for n, lbl in items:
            if n == "":                                                # "Összes": a szekció gyökere (és annak lapozott oldalai)
                td = sect
                cur = here == sect or here.startswith(os.path.join(sect, "page") + os.sep)
            else:
                td = os.path.join(sect, d, n)
                cur = here == td or here.startswith(td + os.sep)           # az aktuális elem (vagy annak lapozott oldala): félkövér
            ls.append('<a%s href="%s">%s</a>' % (' class="cur"' if cur else "", os.path.relpath(os.path.join(td, "index.html"), here).replace(os.sep, "/"),
                                              html.escape(lbl, quote=False)))
        links = " ".join(ls)
        parts.append("<div><b>%s:</b> %s</div>" % (title, links))
    parts.append("</nav>")
    block = "".join(parts)
    new, n = _FAC.subn(lambda m: block, text, count=1)
    if not n or new == text:
        return 0
    if not dry:
        tmp = path + ".patch"
        with open(tmp, "wb") as f:
            f.write(new.encode("utf-8"))
        os.replace(tmp, path)
    return 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--site", default="pixinfo.com")
    ap.add_argument("--section", default="fenykepezogepek")
    ap.add_argument("--facets", nargs="*", default=[], help="az élő oldal(ak) mentett forrása a feliratokhoz")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    sect = os.path.join(a.root, a.site, a.section)
    if not os.path.isdir(sect):
        sys.exit(f"nincs ilyen mappa: {sect}")
    facets = load_facets(a.facets)
    for k, v in facets.items():
        print(f"szűrő-felirat: {k}: {len(v)}", flush=True)
    groups = scan(sect, facets)
    for d, title, items in groups:
        print(f"{title}: {len(items)} (pl. {items[0][1]!r})", flush=True)
    files = []
    for dp, _, fs in os.walk(sect):
        files += [(os.path.join(dp, f), a.dry) for f in fs if f.lower().endswith(".html")]
    print(f"átnézendő HTML fájl: {len(files)}", flush=True)
    chg = 0
    with Pool(a.jobs, initializer=_init, initargs=(sect, groups)) as pool:
        for n in pool.imap_unordered(_patch, files, chunksize=100):
            chg += n
    print(f"kész{' (próba, nem írt)' if a.dry else ''}: javított oldal {chg}", flush=True)


if __name__ == "__main__":
    main()
