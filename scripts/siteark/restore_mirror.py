#!/usr/bin/env python3
"""A pack_sources.py kimenetéből (sources.tar.* + media_map.tsv) és a kész projektből ($OUT) helyreállítja egy webhely
siteark-adatmappáját, hogy a `siteark.py <webhely> rewrite` újra le tudjon futni:
  <dest>/<webhely>/mirror/<csomagbeli név>   szöveges fájlok: kicsomagolva; média: szimbolikus link a kész projekt fájljára
  <dest>/<webhely>/urlmap.tsv, redirects.tsv, ...  az archív _meta/ mappájából
  <dest>/state/<webhely>/state.sqlite         az állapot-adatbázis (ha az archívban van)
Használat:
  python3 restore_mirror.py --archive /Volumes/shr/minden/siteark/archive --site fotozz --root $OUT --dest /Volumes/T7/rebuild
  python3 siteark.py fotozz rewrite --data /Volumes/T7/rebuild --state /Volumes/T7/rebuild/state --site-out /Volumes/T7/rebuild/out
"""
import argparse, os, shutil, subprocess, sys, tarfile


def open_tar(fn):
    if fn.endswith(".zst"):
        p = subprocess.Popen(["zstd", "-d", "--long=27", "-q", "-c", fn], stdout=subprocess.PIPE)
        return tarfile.open(fileobj=p.stdout, mode="r|"), p
    return tarfile.open(fn, mode="r|*"), None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--archive", required=True)
    ap.add_argument("--site", required=True)
    ap.add_argument("--root", required=True, help="a kész projekt ($OUT), amelyben a média van")
    ap.add_argument("--dest", required=True)
    ap.add_argument("--copy", action="store_true", help="szimbolikus link helyett másolja a médiát")
    a = ap.parse_args()
    ad = os.path.join(a.archive, a.site)
    src = [f for f in sorted(os.listdir(ad)) if f.startswith("sources.tar")]
    if not src:
        raise SystemExit("nincs sources.tar.* az archívumban: " + ad)
    sd = os.path.join(a.dest, a.site)
    mirror = os.path.join(sd, "mirror")
    os.makedirs(mirror, exist_ok=True)
    tf, proc = open_tar(os.path.join(ad, src[0]))
    n = 0
    for m in tf:
        if not m.isfile():
            continue
        if m.name.startswith("_meta/"):
            rel = m.name[len("_meta/"):]
            dst = os.path.join(a.dest, "state", a.site, "state.sqlite") if rel == "state.sqlite" else os.path.join(sd, rel)
        else:
            dst = os.path.join(mirror, m.name)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with tf.extractfile(m) as i, open(dst, "wb") as o:
            shutil.copyfileobj(i, o)
        n += 1
    if proc:
        proc.wait()
    print(f"kicsomagolt szöveges fájl: {n}", flush=True)
    ok = miss = unm = 0
    ex = os.path.join(ad, "extras.tar")
    if os.path.exists(ex):                       # a kész projektben nem megőrzött média: kicsomagolva
        with tarfile.open(ex) as et:
            et.extractall(mirror)
        print(f"extras.tar kicsomagolva", flush=True)
    for l in open(os.path.join(ad, "media_map.tsv"), encoding="utf-8"):
        rel, size, crc, zf, sha, outp, st, dims = (l.rstrip("\n").split("\t") + [""] * 8)[:8]
        if st == "helyettesítve" and dims and not os.path.lexists(os.path.join(mirror, rel)):
            w, h = map(int, dims.split("x"))              # csak a méret számít: minimális JPEG-csonk SOF jelölővel
            stub = b"\xff\xd8\xff\xc0\x00\x0b\x08" + h.to_bytes(2, "big") + w.to_bytes(2, "big") + b"\x01\x01\x11\x00\xff\xd9"
            d = os.path.join(mirror, rel)
            os.makedirs(os.path.dirname(d), exist_ok=True)
            with open(d, "wb") as o:
                o.write(stub)
            continue
        if st not in ("ok", "?") or not outp:
            unm += st != "ok" and not os.path.lexists(os.path.join(mirror, rel))
            continue
        if not outp:
            unm += 1
            continue
        s = os.path.join(a.root, outp)
        if not os.path.exists(s):
            miss += 1
            continue
        d = os.path.join(mirror, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        if os.path.lexists(d):
            os.remove(d)
        if a.copy:
            shutil.copy2(s, d)
        else:
            os.symlink(s, d)
        ok += 1
    print(f"média: {ok} fájl a mirror-ban; hiányzik a kész projektből: {miss}; térkép nélküli: {unm}", flush=True)


if __name__ == "__main__":
    main()
