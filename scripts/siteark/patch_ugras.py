#!/usr/bin/env python3
"""A lapozók "Oldal: __ UGRÁS" részének működővé tétele a fotozz.hu mentésén.
1) <root>/<site>/html/_ugras.js: a lapozott listaoldalak ("...oldal=N.html" nevű fájlok) oldalszám -> mappa táblázata
   (a felhasználók listája, a felhasználók képlistái és véleménylistái; az oldalakban lévő ugras(...) hívás ezt tölti be).
2) A névvel elért felhasználói képlisták (chk_lapozo, ami statikus oldalon nem működik) ugrása az azonosítós
   (Felhasznalo_ID) képlista azonos tartalmú oldalaira mutat; az oldalba bekerül a közös ugras() függvény is.
Újrafuttatható. Használat:  python3 patch_ugras.py --root $OUT --site fotozz.hu [--dry]
"""
import argparse, json, os, re

PG = re.compile(r"^([A-Za-z0-9_=.\-]*oldal=)(\d+)\.html$")
FORM = re.compile(r"""onsubmit="return chk_lapozo\(this,'fotok',(\d+)\)\"""")
UID = re.compile(r"Felhasznalo_ID(?:%3D|=)(\d+)")
FUNC = ('<script>function ugras(f,stem,total,js){var i=f.querySelector("input.pagenum"),n=parseInt(i&&i.value,10);\n'
        'if(!(n>=1&&n<=total)){alert("Az oldalszám 1 és "+total+" között lehet.");return false;}\n'
        'var s=document.createElement("script");s.src=js;\n'
        's.onload=function(){var a=window.UGRAS&&window.UGRAS[stem],d=a&&a[n-1];\n'
        'if(d==null){alert("Ez az oldal nincs a mentésben.");return;}\n'
        'location.href=new URL((d?d+"/":"")+encodeURI(stem+(n-1)+".html"),s.src).href;};\n'
        'document.head.appendChild(s);return false;}</script>')


def buckets(hd):
    for b in sorted(os.listdir(hd)):
        d = os.path.join(hd, b)
        if os.path.isdir(d):
            yield b, d


def build_data(hd):
    stems = {}
    for b, d in buckets(hd):
        for n in os.listdir(d):
            m = PG.match(n)
            if m:
                a = stems.setdefault(m.group(1), {})
                a[int(m.group(2))] = b
    data = {}
    for st, a in stems.items():
        data[st] = [a.get(i) for i in range(max(a) + 1)]
    return data


def vanity_fix(t, data):
    m = FORM.search(t)
    if not m or "Kategoria_ID" in t[max(0, m.start() - 600):m.start() + 1200]:
        return None
    uid = UID.search(t)
    if not uid:
        return None
    stem = "felhasznalo_oldala__q_Felhasznalo_ID=%s_fotok_oldal=" % uid.group(1)
    total = int(m.group(1))
    if stem not in data or len(data[stem]) < 2:
        return None
    new = FORM.sub(lambda _: 'onsubmit=\'return ugras(this,"%s",%d,"../_ugras.js")\'' % (stem, total), t)
    if "function ugras" not in new:
        i = new.rfind("</body>")
        new = new[:i] + FUNC + "\n" + new[i:] if i >= 0 else new + FUNC
    return new


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--site", default="fotozz.hu")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    hd = os.path.join(a.root, a.site, "html")
    data = build_data(hd)
    print(f"lapozott listák: {len(data)}; oldal: {sum(sum(1 for x in v if x) for v in data.values())}", flush=True)
    n = chk = 0
    for b, d in buckets(hd):
        for nm in os.listdir(d):
            if not nm.endswith(".html") or ("__q_" in nm and "_nev=" not in nm):
                continue
            p = os.path.join(d, nm)
            t = open(p, encoding="utf-8", errors="replace").read()
            if "chk_lapozo(this,'fotok'" not in t:
                continue
            chk += 1
            new = vanity_fix(t, data)
            if new:
                n += 1
                if not a.dry:
                    open(p + ".patch", "w", encoding="utf-8").write(new)
                    os.replace(p + ".patch", p)
    print(f"névvel elért képlista: {chk}, ebből átállított ugrás: {n}", flush=True)
    if not a.dry:
        f = os.path.join(hd, "_ugras.js")
        with open(f + ".patch", "w", encoding="utf-8") as fh:
            fh.write("window.UGRAS=" + json.dumps(data, separators=(",", ":")) + ";\n")
        os.replace(f + ".patch", f)
        print(f"-> {f}", flush=True)
    print("kész (próba, nem írt)" if a.dry else "kész")


if __name__ == "__main__":
    main()
