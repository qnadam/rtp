#!/usr/bin/env python3
"""A siteark csomagjaiból (packs/*.zip) egy webhely FORRÁSAI egyetlen tömörített archívumba, a MÉDIA (képek, videók, nyers
fájlok) pedig csak a kész projektben marad; a kettő térképe (media_map.tsv) alapján az egész újjáépíthető (restore_mirror.py).
Semmit nem töröl és nem módosít a bemeneten.

Kimenet (<out>/<webhely>/):
  sources.tar.zst | .xz   a szöveges fájlok (html, css, js, json, xml, txt...) a csomagbeli mappastruktúrával, névsorban;
                          ha egy név több csomagban van, a később írt csomag nyer (mint a siteark Store-ban);
                          _meta/ alatt: urlmap.tsv, redirects.tsv, unresolved*.txt, deleted_photos.json, big.txt, api/, disqus/,
                          wpcomments/ és (ha megadod) az állapot-adatbázis (--state)
  media_map.tsv           a csomagok nem szöveges fájljai: csomagbeli név, méret, crc32, csomag, sha256, a kész projektbeli hely, állapot
                          (ok = a kész projektben azonos tartalommal megvan; csak --verify-vel; egyébként "?")
  extras.tar              (--verify) azok a média-fájlok, amelyek tartalma NINCS meg a kész projektben (pl. a kimenetből
                          kihagyott másodlagos változatok): így semmi nem vész el, ha a zipeket töröled
Használat:
  python3 pack_sources.py --data /Volumes/shr/minden/siteark --site fotozz --out /Volumes/shr/minden/siteark/archive \
      [--state /Volumes/shr/minden/siteark/fotozz-state-copy.sqlite] [--root $OUT] [--compress auto|zstd|xz|none] [--dry]
"""
import argparse, io, os, shutil, sqlite3, subprocess, sys, tarfile, time, unicodedata, zipfile, zlib


def nfc(x):
    return unicodedata.normalize("NFC", x)


def raise_fd_limit():
    """a macOS alapból 256 nyitott fájlt enged; a ~350 csomag egyszerre nyitva marad"""
    try:
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        want = 8192 if hard == resource.RLIM_INFINITY else min(8192, hard)
        if soft < want:
            resource.setrlimit(resource.RLIMIT_NOFILE, (want, hard))
    except (ImportError, ValueError, OSError):
        pass

TEXT = {".html", ".htm", ".css", ".js", ".json", ".xml", ".txt", ".csv", ".map", ".svg", ".php", ".rss", ".atom", ".md", ".tsv"}
META = ["urlmap.tsv", "redirects.tsv", "unresolved.txt", "unresolved_javitas.txt", "deleted_photos.json", "big.txt"]
META_DIRS = ["api", "disqus", "wpcomments"]


def is_text(name):
    return os.path.splitext(name)[1].lower() in TEXT


def jpeg_size(b):
    """JPEG bájtokból (szélesség, magasság) a SOF jelölőből, vagy None (a siteark.py-éval azonos)."""
    if b[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 < len(b):
        if b[i] != 0xFF:
            i += 1
            continue
        m = b[i + 1]
        if m == 0xFF:
            i += 1
            continue
        if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
            i += 2
            continue
        if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            return int.from_bytes(b[i + 7:i + 9], "big"), int.from_bytes(b[i + 5:i + 7], "big")
        i += 2 + int.from_bytes(b[i + 2:i + 4], "big")
    return None


class Loose:
    """szétszórt (mirror/) fájl: ZipInfo-szerű leíró"""
    def __init__(self, name, path):
        st = os.stat(path)
        self.filename, self.path, self.file_size, self.compress_size = name, path, st.st_size, st.st_size
        t = time.localtime(st.st_mtime)
        self.date_time = (max(t.tm_year, 1980), t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec)

    @property
    def CRC(self):
        c = 0
        with open(self.path, "rb") as g:
            for b in iter(lambda: g.read(1 << 22), b""):
                c = zlib.crc32(b, c)
        return c


class LooseOpener:
    def open(self, info):
        return open(info.path, "rb")


def collect(packs, mirror=None):
    """név -> (zip, ZipInfo); a később írt (névsorban hátrébb álló) csomag nyer; a csomagokban nem szereplő szétszórt
    (mirror/) fájlok is bekerülnek ("" csomagnévvel)"""
    idx, zips = {}, {}
    if os.path.isdir(packs):
        for f in sorted(os.listdir(packs)):
            if not f.endswith(".zip"):
                continue
            z = zips[f] = zipfile.ZipFile(os.path.join(packs, f))
            for i in z.infolist():
                if not i.is_dir():
                    idx[i.filename] = (f, i)
    if mirror and os.path.isdir(mirror):
        zips[""] = LooseOpener()
        for r, _, fs in os.walk(mirror):
            for fn in fs:
                p = os.path.join(r, fn)
                n = os.path.relpath(p, mirror)
                if n not in idx and not fn.startswith("."):
                    idx[n] = ("", Loose(n, p))
    return idx, zips


def compressor(mode, out):
    """(folyam, lezáró, kiterjesztés): a tar adatfolyam a tömörítő bemenetére megy"""
    if mode == "auto":
        mode = "zstd" if shutil.which("zstd") else ("xz" if shutil.which("xz") else "pyxz")
    if mode == "none":
        f = open(out + ".tar.part", "wb")
        return f, f.close, ".tar", out + ".tar"
    if mode == "pyxz":
        import lzma
        f = lzma.open(out + ".tar.xz.part", "wb", preset=9)
        return f, f.close, ".tar.xz", out + ".tar.xz"
    cmd = ["zstd", "-19", "--long=27", "-T0", "-q", "-c"] if mode == "zstd" else ["xz", "-9", "-T0", "-c"]
    ext = ".tar.zst" if mode == "zstd" else ".tar.xz"
    fo = open(out + ext + ".part", "wb")
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=fo)

    def close():
        p.stdin.close()
        if p.wait() != 0:
            raise SystemExit("a tömörítő hibával állt le")
        fo.close()
    return p.stdin, close, ext, out + ext


def add_bytes(tf, name, data, mtime=None):
    ti = tarfile.TarInfo(name)
    ti.size, ti.mode, ti.mtime = len(data), 0o644, mtime or time.time()
    tf.addfile(ti, io.BytesIO(data))


def add_file(tf, name, path):
    with open(path, "rb") as fh:
        add_bytes(tf, name, fh.read(), os.path.getmtime(path))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--site", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--state", help="az állapot-adatbázis (sqlite): a media_map-ba kerül a sha256 és a kész projektbeli hely")
    ap.add_argument("--root", help="a kész projekt gyökere ($OUT): a hely és a méret ellenőrzéséhez")
    ap.add_argument("--verify", action="store_true", help="a kész projekt fájljainak crc32-ellenőrzése (lassú: minden médiafájlt végigolvas); extras.tar készül a nem megőrzöttekről")
    ap.add_argument("--skip-aliased", action="store_true", help="az extras.tar-ba nem kerülnek azok a fájlok, amelyek helyett a kész projektben egy MÁSIK, megőrzött fájl áll (pl. a fotozz köztes méretei helyett az original): az újjáépítéshez nem kellenek")
    ap.add_argument("--only-map", action="store_true", help="a forrásarchívumot nem írja újra (már megvan): csak a media_map.tsv és az extras.tar készül")
    ap.add_argument("--compress", default="auto", choices=["auto", "zstd", "xz", "pyxz", "none"])
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    raise_fd_limit()
    sd = os.path.join(a.data, a.site)
    idx, zips = collect(os.path.join(sd, "packs"), os.path.join(sd, "mirror"))
    texts = sorted(n for n in idx if is_text(n))
    media = sorted(n for n in idx if not is_text(n))
    tsz = sum(idx[n][1].file_size for n in texts)
    msz = sum(idx[n][1].file_size for n in media)
    print(f"{a.site}: szöveges {len(texts)} fájl, {tsz/1e9:.2f} GB (zipben {sum(idx[n][1].compress_size for n in texts)/1e9:.2f} GB); "
          f"média {len(media)} fájl, {msz/1e9:.2f} GB", flush=True)
    od = os.path.join(a.out, a.site)
    if a.dry:
        print("kész (próba, nem írt)")
        return
    os.makedirs(od, exist_ok=True)
    if not a.only_map:
        out = os.path.join(od, "sources")
        stream, close, ext, final = compressor(a.compress, out)
        t0 = time.time()
        with tarfile.open(fileobj=stream, mode="w|") as tf:
            for k, n in enumerate(texts, 1):
                zf, i = idx[n]
                ti = tarfile.TarInfo(n)
                ti.size, ti.mode = i.file_size, 0o644
                ti.mtime = time.mktime(i.date_time + (0, 0, -1))
                with zips[zf].open(i) as src:
                    tf.addfile(ti, src)
                if k % 50000 == 0:
                    print(f"  {k}/{len(texts)} fájl, {time.time()-t0:.0f} mp", flush=True)
            for fn in META:
                p = os.path.join(sd, fn)
                if os.path.isfile(p):
                    add_file(tf, "_meta/" + fn, p)
            for dn in META_DIRS:
                for r, _, fs in os.walk(os.path.join(sd, dn)):
                    for f in fs:
                        p = os.path.join(r, f)
                        add_file(tf, "_meta/" + os.path.relpath(p, sd), p)
            if a.state:
                add_file(tf, "_meta/state.sqlite", a.state)
        close()
        os.replace(out + ext + ".part", final)
        print(f"-> {final}: {os.path.getsize(final)/1e6:.1f} MB, {time.time()-t0:.0f} mp", flush=True)
    # média-térkép
    info = {}
    if a.state:
        import tempfile
        tmp = tempfile.mkdtemp()                      # hálózati megosztáson a csak olvasható megnyitás (wal/shm) hibázhat: helyi másolat
        for suf in ("", "-wal", "-shm"):
            if os.path.exists(a.state + suf):
                shutil.copy2(a.state + suf, os.path.join(tmp, "st.sqlite" + suf))
        c = sqlite3.connect(os.path.join(tmp, "st.sqlite"))
        for url, path, sha in c.execute("SELECT url,path,sha FROM urls WHERE status='done' AND path IS NOT NULL"):
            info.setdefault(nfc(path), (url, sha))
    um = {}
    f = os.path.join(sd, "urlmap.tsv")
    if os.path.exists(f):
        for l in open(f, encoding="utf-8"):
            u, _, t = l.rstrip("\n").partition("\t")
            if t:
                um[u] = t
    miss = bad = nomap = ok = 0
    extras, rows = [], []
    t1 = time.time()
    if True:
        for k, n in enumerate(media, 1):
            zf, i = idx[n]
            url, sha = info.get(nfc(n), ("", ""))
            outp = um.get(url, "") if url else ""
            st = "?"
            pp = os.path.join(a.root, outp) if (a.root and outp) else None
            if pp and not os.path.exists(pp):
                miss += 1; st = "hiányzik"
            elif pp and os.path.getsize(pp) != i.file_size:
                bad += 1; st = "eltérő"
            elif a.verify:
                if not pp:
                    nomap += 1; st = "nincs térkép"
                else:
                    c = 0
                    with open(pp, "rb") as g:
                        for b in iter(lambda: g.read(1 << 22), b""):
                            c = zlib.crc32(b, c)
                    if c == i.CRC:
                        ok += 1; st = "ok"
                    else:
                        bad += 1; st = "eltérő"
            elif a.state and not outp:
                nomap += 1
            rows.append((n, i, zf, sha, outp, st))
            if a.verify and k % 20000 == 0:
                print(f"  ellenőrzés {k}/{len(media)}, {time.time()-t1:.0f} mp", flush=True)
    okout = {r[4] for r in rows if r[5] == "ok"}
    nal = sal = 0
    with open(os.path.join(od, "media_map.tsv") + ".part", "w", encoding="utf-8") as fh:
        for n, i, zf, sha, outp, st in rows:
            if st == "eltérő" and outp in okout:               # a kész projektben egy másik, megőrzött fájl áll a helyén
                st = "helyettesítve"
                nal += 1
                sal += i.file_size
            if a.verify and st != "ok" and not (a.skip_aliased and st == "helyettesítve"):
                extras.append(n)
            dims = ""
            if st == "helyettesítve" and n.lower().endswith((".jpg", ".jpeg")):     # az újjáépítéshez a méret kell (a HTML width/height-ja)
                try:
                    with zips[zf].open(i) as g:
                        wh = jpeg_size(g.read(262144))
                    dims = "%dx%d" % wh if wh else ""
                except Exception:
                    dims = ""
            fh.write(f"{n}\t{i.file_size}\t{i.CRC:08x}\t{zf}\t{sha or ''}\t{outp}\t{st}\t{dims}\n")
    os.replace(os.path.join(od, "media_map.tsv") + ".part", os.path.join(od, "media_map.tsv"))
    if nal:
        print(f"ebből másik fájllal helyettesítve a kész projektben: {nal} fájl, {sal/1e6:.0f} MB" + (" (az extras.tar-ból kihagyva)" if a.skip_aliased else ""), flush=True)
    print(f"media_map.tsv: {len(media)} sor" + (f"; a kész projektben azonos: {ok}, hiányzik: {miss}, eltérő: {bad}, térkép nélküli: {nomap}" if a.state else ""), flush=True)
    if a.verify:
        ex = os.path.join(od, "extras.tar")
        with tarfile.open(ex + ".part", "w") as tf:
            for n in extras:
                zf, i = idx[n]
                ti = tarfile.TarInfo(n)
                ti.size, ti.mode, ti.mtime = i.file_size, 0o644, time.mktime(i.date_time + (0, 0, -1))
                with zips[zf].open(i) as src:
                    tf.addfile(ti, src)
        os.replace(ex + ".part", ex)
        print(f"extras.tar: {len(extras)} fájl, {os.path.getsize(ex)/1e6:.1f} MB (a kész projektben nem megőrzött média)", flush=True)


if __name__ == "__main__":
    main()
