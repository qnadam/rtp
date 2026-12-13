#!/usr/bin/env python3
"""A feltöltők képlistájának utolsó oldalán lévő "törölt kép" bejegyzések közül azok eltávolítása, amelyek célja azóta
valódi fotóoldal (a törölt-fotó pótoldal helyére a valódi oldal került). A rács 4 oszlopos soraiba újrarendezi a maradékot.

  python3 patch_deleted_list.py --root $OUT --site fotozz.hu [--dry]

Csak a Python szabványos könyvtárát használja; idempotens."""
import argparse, os, re, urllib.parse as up
from multiprocessing import Pool

TR = re.compile(r"<tr>\s*(?:<td class=\"photoCell[^\"]*\">.*?</td>\s*){4}</tr>\s*<tr>\s*(?:<td class=\"dataCell[^\"]*\">.*?</td>\s*){4}</tr>", re.S)
TRB = re.compile(r"<tr>.*?</tr>", re.S)
TD = re.compile(r"<td class=\"(?:photoCell|dataCell)[^\"]*\">(.*?)</td>", re.S)
HREF = re.compile(r'<s>|href="([^"]*)"')
_G = {}


def is_fake(path):
    """A pótoldal ("Törölt kép" felirat) vagy hiányzó fájl: a bejegyzés maradhat."""
    if path not in _G["cache"]:
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                t = f.read()
            _G["cache"][path] = "font-weight:bold;margin:8px 0 0\">Törölt kép</p>" in t
        except OSError:
            _G["cache"][path] = True
    return _G["cache"][path]


_CUR = re.compile(r'name="fotok_oldal"\s+type="hidden"\s+value="(\d+)"')
_N = re.compile(r"""chk_lapozo\(this,\s*'fotok',\s*(\d+)\)|ugras\(this,\s*"[^"]*",\s*(\d+),""")


def not_last(text):
    """True, ha a lista lapozója szerint ez NEM az utolsó oldal (a törölt fotók csak az utolsón szerepelhetnek)."""
    c, n = _CUR.search(text), _N.search(text)
    if not (c and n):
        return False
    return int(c.group(1)) < int(n.group(1) or n.group(2)) - 1


def fix(args):
    path, dry = args
    _G.setdefault("cache", {})
    try:
        text = open(path, encoding="utf-8").read()
    except (OSError, UnicodeDecodeError):
        return path, 0, 0
    if "törölt kép</li>" not in text:
        return path, 0, 0
    drop_all = not_last(text)               # nem az utolsó lap: az összes törölt bejegyzés itt hiba (a rewrite mindenhová kitette)
    trs = list(TRB.finditer(text))
    pairs = [(trs[i - 1], trs[i]) for i in range(1, len(trs)) if "törölt kép</li>" in trs[i].group(0)]
    if not pairs:
        return path, 0, 0
    kept, removed = [], 0
    for pr, dr in pairs:
        ph, dt = TD.findall(pr.group(0)), TD.findall(dr.group(0))
        for p_, d_ in zip(ph, dt):
            if "törölt kép</li>" not in d_:
                continue                       # üres kitöltő cella
            h = re.search(r'href="([^"]*)"', d_)
            tgt = os.path.normpath(os.path.join(os.path.dirname(path), up.unquote(h.group(1).split("#")[0]))) if h else None
            if drop_all or (tgt and not is_fake(tgt)):
                removed += 1
                continue
            kept.append((p_, d_))
    if not removed:
        return path, 0, 0
    start, end = pairs[0][0].start(), pairs[-1][1].end()
    if not kept:
        new = text[:start] + text[end:]
        if not dry:
            tmp = path + ".patch"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(new)
            os.replace(tmp, path)
        return path, removed, 1
    new_rows = []
    for i in range(0, len(kept), 4):
        part = kept[i:i + 4] + [("", "")] * (4 - len(kept[i:i + 4]))
        pc = ["photoCell photoMiddleCell"] * 3 + ["photoCell"]
        dc = ["dataCell dataMiddleCell"] * 3 + ["dataCell"]
        new_rows.append("<tr>" + "".join('<td class="%s">%s</td>' % (pc[k], part[k][0]) for k in range(4)) + "</tr>")
        new_rows.append("<tr>" + "".join('<td class="%s">%s</td>' % (dc[k], part[k][1]) for k in range(4)) + "</tr>")
    new = text[:start] + "".join(new_rows) + text[end:]
    if not dry:
        tmp = path + ".patch"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(new)
        os.replace(tmp, path)
    return path, removed, 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--site", default="fotozz.hu")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    top = os.path.join(a.root, a.site)
    files = [(os.path.join(dp, f), a.dry) for dp, _, fs in os.walk(top) for f in fs if f.endswith(".html")]
    print(f"átnézendő oldal: {len(files)}", flush=True)
    rem = pages = 0
    with Pool(a.jobs) as pool:
        for p, r, c in pool.imap_unordered(fix, files, chunksize=500):
            rem += r
            pages += c
            if r and pages <= 10:
                print("  javítva:", os.path.relpath(p, a.root), r)
    print(f"kész{' (próba)' if a.dry else ''}: javított lista-oldal {pages}, eltávolított 'törölt kép' bejegyzés {rem}")


if __name__ == "__main__":
    main()
