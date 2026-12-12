#!/usr/bin/env python3
"""Egy fotóoldal (pl. 30 napnál fiatalabb, még "rejtett" nevű/véleményű) kiegészítése egy később, böngészőből mentett
(SingleFile) példány alapján: a feltöltő neve, az átlag, a vélemény írója + teljes szövege + avatarja.

Használat (a siteark.py-nak ugyanabban a mappában kell lennie; csak a Python szabványos könyvtára kell):
  python3 patch_reveal.py --root $OUT --maps /Volumes/shr/minden/siteark \\
      --page foto/_278000/278730.html --src ~/Downloads/Webpage.html [--dry]

--page a fotozz.hu mappán belüli útvonal. A script idempotens (ha már nincs "rejtett" jelzés, nem nyúl az oldalhoz).
"""
import argparse, base64, html, os, re, sys
import urllib.parse as up

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import siteark as sa

_USER = re.compile(r'<div class="?right username[^">]*"?>\s*<a href=("[^"]*"|\S+?)>([^<]*)</a>', re.I)
_AVG = re.compile(r'<div class="?right average"?>\s*<strong>([^<]*)</strong>', re.I)
_OP = re.compile(r'<div class="?opinion"?>(.*?)<div class="?clear"?></div>\s*</div>\s*</div>', re.S | re.I)
_OPH = re.compile(r'<strong>([^<]*)</strong>\s*\|\s*([\d:]+)\s*\|\s*<strong>\s*<a href=("[^"]*"|\S+?)>([^<]*)</a>', re.S)
_OPT = re.compile(r'<p>\s*<a href=("[^"]*"|\S+?) class="?avatar"? style="?background-image:\s*url\(["\']?([^)"\']*)["\']?\)"?></a>(.*?)</p>', re.S)
_L_USER = re.compile(r'<div class="right username[^"]*">.*?</div>', re.S)
_L_AVG = re.compile(r'<div class="right average">.*?</div>', re.S)
_L_OP = re.compile(r'<div class="opinion">.*?<div class="clear"></div>\s*</div>\s*</div>', re.S)


def _u(x):
    return html.unescape(x.strip('"'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--maps", required=True)
    ap.add_argument("--page", required=True)
    ap.add_argument("--src", required=True)
    ap.add_argument("--site", default="fotozz")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    site = sa.SITES[a.site]
    rel = f"{site['canon']}/{a.page}"
    path = os.path.join(a.root, rel)
    here = os.path.dirname(rel)
    cur = open(path, encoding="utf-8").read()
    if "Értékelésig rejtve" not in cur and "A név csak értékelés után látható" not in cur:
        print("nincs rejtett állapot az oldalon, nincs teendő")
        return
    src = open(a.src, encoding="utf-8").read()
    mu, ma, mo = _USER.search(src), _AVG.search(src), _OP.search(src)
    if not (mu and ma and mo):
        sys.exit("a csatolt oldalon nem található a név/átlag/vélemény blokk")
    spm = {}
    for l in open(os.path.join(a.maps, a.site, "urlmap.tsv"), encoding="utf-8"):
        u, _, t = l.rstrip("\n").partition("\t")
        if t:
            spm[u] = t
    sa.apply_redirects(site, spm, os.path.join(a.maps, a.site, "redirects.tsv"))

    def link(url):
        t = sa.sib_lookup(spm, sa.norm(site, _u(url)))
        return up.quote(os.path.relpath(t, here)) if t else None

    def anchor(url, text, cls=""):
        h = link(url)
        text = html.escape(text, quote=False)
        if not h:
            print("figyelem: nincs mentett oldal ehhez:", _u(url))
            return text
        return f'<a{cls} href="{html.escape(h)}">{text}</a>'

    new = cur
    name = anchor(mu.group(1), mu.group(2))
    new = _L_USER.sub(lambda m: f'<div class="right username short">\n{name}\n</div>', new, 1)
    new = _L_AVG.sub(lambda m: f'<div class="right average">\n<strong>{html.escape(ma.group(1))}</strong> </div>', new, 1)
    body = mo.group(1)
    h, t = _OPH.search(body), _OPT.search(body)
    if not (h and t):
        sys.exit("a vélemény szerkezete nem ismert")
    stem = os.path.splitext(os.path.basename(a.page))[0]
    av = ""
    m = re.match(r"data:image/(\w+);base64,(.*)", t.group(2), re.S)
    if m:
        fn = f"{stem}-avatar.{'jpg' if m.group(1) == 'jpeg' else m.group(1)}"
        av = fn
        if not a.dry:
            with open(os.path.join(os.path.dirname(path), fn), "wb") as f:
                f.write(base64.b64decode(m.group(2)))
    text = re.sub(r"\s+", " ", t.group(3)).strip()
    avatar = (f'<a class="avatar" href="{html.escape(link(t.group(1)) or "#")}" '
              f'style=\'background-image: url("{av or "../../img/noprofile.jpg"}");\'></a>')
    op = ('<div class="opinion">\n<div class="header">\n<div class="point"> </div>\n'
          f'<strong>{html.escape(h.group(1), quote=False)}</strong> |\n{h.group(2)} |\n'
          f'<strong>{anchor(h.group(3), h.group(4))}\n</strong>\n</div>\n<div class="text">\n<p>\n{avatar}\n{text}\n</p>\n'
          '<div class="clear"></div>\n</div>\n</div>')
    if not _L_OP.search(new):
        sys.exit("a helyi oldalon nincs vélemény blokk")
    new = _L_OP.sub(lambda m: op, new, 1)
    print(("próba: " if a.dry else "") + f"javítva: {rel}; feltöltő: {mu.group(2).strip()}; vélemény: {h.group(4)} ({len(text)} karakter)")
    if not a.dry:
        tmp = path + ".patch"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(new)
        os.replace(tmp, path)


if __name__ == "__main__":
    main()
