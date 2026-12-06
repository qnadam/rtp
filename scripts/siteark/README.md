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
