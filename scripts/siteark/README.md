# siteark – pixinfo.com és fotozz.hu mentése

Folytatható, udvarias (alapból 3 kérés/mp) archiváló. Az állapot SQLite-ban van, bármikor leállítható
és újraindítható, onnan folytatja. A nyers letöltések változatlanul a `mirror/` alá kerülnek, a
linkátírt, offline böngészhető változat külön, a `site/` alá (az átírás bármikor újrafuttatható).

## Futtatás Dockerrel (a docker hoston)

    docker build -t siteark .
    alias ark='docker run --rm -v /SZERVER/UTVONAL/ark:/app/data siteark'
    # (vagy simán: pip install -r requirements.txt && python siteark.py ...)

    ark pixinfo discover            # sitemap + WordPress REST API -> URL-lista, JSON-mentés
    ark pixinfo crawl --limit 100   # PILOT: csak 100 URL
    ark pixinfo verify              # ellenőrzés, robbanás-figyelő
    ark pixinfo crawl               # teljes futás (tmux/screen alatt, Ctrl-C után folytatható)
    ark pixinfo attachments         # rejtett csatolmányok (galéria-képek stb.) felderítése ?attachment_id=N alapján
    ark pixinfo retry && ark pixinfo crawl    # sikertelenek újra
    ark pixinfo rewrite             # offline böngészhető változat: data/pixinfo/site/

    ark fotozz discover
    ark fotozz crawl --limit 100
    ark fotozz stats                # nézd meg, nem robban-e szét valamelyik útvonal
    ...

Kapcsolók: `--rps 3` (összes kérés/mp), `--workers 3`, `--limit N`, `--data data`.

## Amit a futtatás után nézz meg
- `stats`: az "útvonal-előtagok" listája. Ha egy előtag több tízezer URL-re hízik (pl. fotozz
  lapozó/rendező paraméterek), állítsd le, és vedd fel a paramétert a `drop_params`-ba vagy az útvonalat
  a `deny`-ba a `siteark.py` elején.
- "kihagyott külső asset hostok": ha a képek CDN-ről jönnek, vedd fel az `asset_hosts`-ba.
- `verify`: sitemap-URL-ek közül hány hiányzik, API-darabszám (X-WP-Total), 404-ek, sikertelenek.
- `rewrite` után `unresolved.txt`: belső linkek, amelyekhez nincs letöltött fájl.

## Ismert hiányok
- Disqus-kommentek (JS-ből töltődnek) nincsenek benne; külön lépés lesz (Mac, Chromium).
- A fotozz.hu lapozása és a fotozz.hu-n belüli oldalszerkezet még nem ismert, az első pilot után finomítjuk.
- WARC nincs; a nyers fájlok és az SQLite-jegyzék (url, státusz, sha256) van.
- Az oldalakat valódi webhelyen még nem próbáltam, csak helyi kamu-oldalon (tests/fake_server.py).


## Csomagolt mód (`--pack`)

Sok kis fájl esetén (fotozz.hu: több százezer) a hálózati megosztás fájlonként lassú. A `--pack` kapcsolóval a
letöltések az SSD-n (stage) ~1 GB-os ZIP-csomagokba kerülnek, és a megosztásra egyetlen nagy fájlként másolódnak
(`<adatmappa>/<oldal>/packs/000001.zip, 000002.zip, ...`). A JPG/PNG-k tömörítetlenül (store), a HTML/CSS tömörítve
kerül a csomagba; a fájlok neve a korábbi mappa-útvonal. Ha ugyanaz a fájl több csomagban van, a későbbi nyer.
A crawl induláskor a korábban szétszórt fájlokat is csomagba teszi (és a szétszórtakat törli, a csomag ellenőrzése után).

A kész statikus fa a csomagokból bármikor kibontható, akár másik gépen (helyi lemezre):

    python siteark.py fotozz rewrite --data <adatmappa> --state <state> --pack --site-out /valahova/site

A runtipi appban a "Csomagolt mod" mező (SITEARK_PACK) adja meg, mely oldalak menjenek így (alap: fotozz).

### Meglévő szétszórt fájlok csomagolása a fájlszerveren

A `tools/pack_loose.py` (csak a Python standard könyvtárát használja) a lemezhez közvetlenül, SMB nélkül csomagol:

    python3 pack_loose.py /mnt/.../siteark/fotozz --dry-run   # csak számol
    python3 pack_loose.py /mnt/.../siteark/fotozz

Futtatás előtt állítsd le a siteark konténert. A fájlokat csak a CRC-ellenőrzött csomag elkészülte után törli.

## Méretkorlát és a nagy fájlok köre

A pixinfo-n a 3 MB-nál nagyobb fájlokat (RAW-ok, teljes felbontású tesztfotók) a főkörben nem tölti le: a fejlécből
(Content-Length) látja a méretet, a törzset nem kéri le, a fájl `status='big'` jelölést kap. A lista a `big` paranccsal
(`<adatmappa>/<oldal>/big.txt`, méret<TAB>URL) és a `verify` kimenetében látszik. A korlát átállítható (`--max-mb`,
`SITEARK_MAX_MB`; 0 = nincs korlát). A kihagyottak külön körben tölthetők le: `crawl --big` (vagy `SITEARK_BIG=1`).
A korlát előtt már letöltött nagy fájlok megmaradnak.


## Rejtett/törölt fotók képei (fotozz `ghost`)

A fotóoldal nélküli azonosítókra (törölt vagy rejtett fotók) a képfájlt közvetlenül kérjük (`/r/original|thumbnail/fotozz_<ID>.jpg`; a middle/normal az eredetiből előállítható).

    siteark.py fotozz ghost --limit 300 ...   # mintavétel: méretenként hány kép létezik, a becsült összes
    siteark.py fotozz ghost ...               # a teljes lista sorba tétele (eredeti méret)
    siteark.py fotozz crawl ...               # letöltés
    siteark.py fotozz ghost ...               # 2. kör: ahol bármelyik méret megvan, a többi is sorba kerül
    siteark.py fotozz crawl ...

## Törölt fotók rekonstrukciója a véleményoldalakról (fotozz `deleted`)

A `felhasznalo_velemenyei` oldalak minden bejegyzése tartalmazza a fotó azonosítóját, címét, átlagát (ahogy az oldalon áll),
vékonyképét, a véleményező (az oldal tulajdonosa) szövegét és a feltöltő válaszát ("<név> válasza:").

    siteark.py fotozz deleted ...              # deleted_photos.json az outdir-ben; a hiányzó vékonyképek sorba kerülnek
    siteark.py fotozz deleted --limit 300 ...  # + mintavétel: meglévő fotóoldalak véleményei megvannak-e a véleményoldalakon

Nem számol átlagot, nem jelöl hiányzó pontszámot: csak az olvasható szöveg kerül át. Az oldal UTF-8-at küld, de a meta tag
iso-8859-2-t ír; a felhasználónevek útvonalai Latin-2 %XX-szel kódoltak, ezeket az URL-normalizálás bájtpontosan megtartja.
