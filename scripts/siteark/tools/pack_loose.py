#!/usr/bin/env python3
"""A siteark által szétszórtan lementett fájlok (<oldal>/mirror) csomagolása ZIP-ekbe (<oldal>/packs).

Azért külön script, hogy a fájlszerveren, a lemezhez közvetlenül (nem SMB-n át) lehessen futtatni;
csak a Python standard könyvtárát használja. A formátum megegyezik a siteark --pack módjával:
000001.zip, 000002.zip, ... ; a JPG/PNG tömörítetlenül (store), a többi deflate; a fájlnév a mirror alatti útvonal.

Használat (a siteark konténert előtte állítsd le!):
    python3 pack_loose.py /mnt/storage/shr/.../siteark/fotozz [--batch-mb 1024] [--dry-run]
A megadott mappában ott kell lennie a mirror/ almappának; a csomagok a packs/ alá kerülnek.
Egy fájlt csak akkor töröl, ha a csomagja elkészült, a CRC-ellenőrzésen átment, és a fájl közben nem változott.
"""
import argparse, atexit, os, re, sys, time, zipfile

STORE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".mp3", ".mp4", ".webm", ".ogg", ".zip", ".rar", ".7z", ".woff2"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("site_dir", help="az oldal mappája (benne: mirror/)")
    ap.add_argument("--batch-mb", type=float, default=1024)
    ap.add_argument("--dry-run", action="store_true", help="csak megszámolja, mit csomagolna")
    a = ap.parse_args()
    mirror, packs = os.path.join(a.site_dir, "mirror"), os.path.join(a.site_dir, "packs")
    if not os.path.isdir(mirror):
        sys.exit(f"nincs ilyen mappa: {mirror}")
    files, total = [], 0
    for r, _, fs in os.walk(mirror):
        for f in fs:
            p = os.path.join(r, f)
            if f.endswith(".part") or os.path.islink(p):
                continue
            files.append(p)
            total += os.path.getsize(p)
    files.sort()
    print(f"{len(files)} szétszórt fájl, {total / 1e9:.2f} GB")
    if a.dry_run or not files:
        return
    os.makedirs(packs, exist_ok=True)
    lock = os.path.join(a.site_dir, "packing.lock")              # a siteark crawl ezt látva vár (lásd siteark.py, wait_for_lock)
    if os.path.exists(lock) and time.time() - os.path.getmtime(lock) < 1800:
        sys.exit(f"már fut egy csomagolás ({lock}); ha biztosan nem, töröld a fájlt")
    open(lock, "w").write(f"{os.getpid()}\n")
    atexit.register(lambda: os.path.exists(lock) and os.remove(lock))
    owner = os.stat(mirror)
    for f in os.listdir(packs):                                  # megszakadt futás töredékei
        if f.endswith(".part"):
            os.remove(os.path.join(packs, f))
    nums = [int(f[:-4]) for f in os.listdir(packs) if re.fullmatch(r"\d+\.zip", f)]
    nxt, limit, t0, done_n = max(nums, default=0) + 1, int(a.batch_mb * 1024 * 1024), time.time(), 0

    def batches():
        cur, size = [], 0
        for p in files:
            cur.append(p)
            size += os.path.getsize(p)
            if size >= limit or len(cur) >= 50000:
                yield cur
                cur, size = [], 0
        if cur:
            yield cur

    for chunk in batches():
        os.utime(lock)                                           # életjel
        while os.path.exists(os.path.join(packs, f"{nxt:06d}.zip")):
            nxt += 1                                             # meglévő csomagot soha nem írunk felül
        dst = os.path.join(packs, f"{nxt:06d}.zip")
        stats = {}
        with zipfile.ZipFile(dst + ".part", "w", allowZip64=True, strict_timestamps=False) as z:
            for p in chunk:
                try:
                    st = os.stat(p)
                    comp = zipfile.ZIP_STORED if os.path.splitext(p)[1].lower() in STORE_EXT else zipfile.ZIP_DEFLATED
                    z.write(p, os.path.relpath(p, mirror).replace(os.sep, "/"), compress_type=comp)
                    stats[p] = (st.st_size, st.st_mtime_ns)
                except OSError as e:
                    print("kihagyva:", p, e)
        with zipfile.ZipFile(dst + ".part") as z:               # teljes CRC-ellenőrzés, mielőtt bármit törölnénk
            bad = z.testzip()
            if bad or len(z.namelist()) != len(stats):
                sys.exit(f"HIBÁS csomag ({bad or 'darabszám'}): {dst}.part; semmit nem töröltem ebből az adagból")
        if os.path.exists(dst):
            sys.exit(f"közben létrejött {dst}; leállok, semmit nem töröltem ebből az adagból")
        os.replace(dst + ".part", dst)
        try:
            os.chown(dst, owner.st_uid, owner.st_gid)
            os.chown(packs, owner.st_uid, owner.st_gid)
        except (OSError, AttributeError):
            pass
        os.chmod(dst, 0o664)
        removed = 0
        for p, (size, mt) in stats.items():
            try:
                st = os.stat(p)
                if (st.st_size, st.st_mtime_ns) == (size, mt):
                    os.remove(p)
                    removed += 1
            except OSError:
                pass
        done_n += len(stats)
        print(f"{time.strftime('%H:%M:%S')} {os.path.basename(dst)}: {len(stats)} fájl, {os.path.getsize(dst) / 1e6:.0f} MB, "
              f"törölve {removed}; összesen {done_n}/{len(files)}", flush=True)
        nxt += 1
    for r, ds, _ in os.walk(mirror, topdown=False):             # kiürült mappák
        for d in ds:
            try:
                os.rmdir(os.path.join(r, d))
            except OSError:
                pass
    print(f"kész: {done_n} fájl, {time.time() - t0:.0f} mp")


if __name__ == "__main__":
    main()
