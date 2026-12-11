#!/usr/bin/env python3
"""YouTube-beágyazások mellé közvetlen hivatkozás a kész kimeneten.

A beágyazott lejátszó file:// címről megnyitva "Hiba: 153" (videólejátszó konfigurációs hiba) üzenetet ad, mert a YouTube
a beágyazáshoz HTTP-hivatkozót (Referer) vár; http(s)-en kiszolgálva működik. Ez a szkript minden beágyazás után egy
"Videó megnyitása a YouTube-on" hivatkozást tesz, így helyi megnyitáskor is elérhető a videó. A beágyazás megmarad.

  python3 yt_links.py --root /a/web/gyökér [--only pixinfo.com milc.hu] [--dry]
Újrafuttatható (a már kiegészítettet nem bántja). Csak a Python szabványos könyvtárát használja."""
import argparse, os, re, sys
from multiprocessing import Pool

IFR = re.compile(r"""<iframe\b[^>]*?\bsrc\s*=\s*(["'])(https?:)?//(?:www\.)?youtube(?:-nocookie)?\.com/embed/([^"'?/]+)(\?[^"']*)?\1[^>]*>\s*</iframe>""", re.I | re.S)
MARK = "sa-yt"


def link(m):
    vid, q = m.group(3), m.group(4) or ""
    if vid == "videoseries":
        lm = re.search(r"list=([\w-]+)", q)
        if not lm:
            return m.group(0)
        url = "https://www.youtube.com/playlist?list=" + lm.group(1)
    else:
        url = "https://www.youtube.com/watch?v=" + vid
    return m.group(0) + '<p class="%s"><a href="%s" rel="noopener">▶ Videó megnyitása a YouTube-on</a></p>' % (MARK, url)


def conv(text):
    out, pos, n = [], 0, 0
    for m in IFR.finditer(text):
        out.append(text[pos:m.end()])
        pos = m.end()
        if MARK in text[m.end():m.end() + 200]:
            continue
        add = link(m)[len(m.group(0)):]
        if add:
            out.append(add)
            n += 1
    out.append(text[pos:])
    return "".join(out), n


_G = {}


def _init(dry):
    _G["dry"] = dry


def _do(path):
    try:
        text = open(path, "rb").read().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return 0
    if "youtube" not in text.lower():
        return 0
    new, n = conv(text)
    if n and not _G["dry"]:
        tmp = path + ".yt"
        with open(tmp, "wb") as f:
            f.write(new.encode("utf-8"))
        os.replace(tmp, path)
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    dirs = a.only or sorted(d for d in os.listdir(a.root) if os.path.isdir(os.path.join(a.root, d)))
    files = [os.path.join(dp, f) for d in dirs for dp, _, fs in os.walk(os.path.join(a.root, d)) for f in fs if f.lower().endswith((".html", ".htm"))]
    print(f"átnézendő HTML: {len(files)}", flush=True)
    pages = links = 0
    with Pool(a.jobs, initializer=_init, initargs=(a.dry,)) as pool:
        for n in pool.imap_unordered(_do, files, chunksize=200):
            if n:
                pages += 1; links += n
    print(f"kiegészített oldal: {pages}, hivatkozás: {links}{' (próba, nem írt)' if a.dry else ''}", flush=True)


if __name__ == "__main__":
    main()
