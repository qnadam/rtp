# Siteark

A bezáró **pixinfo.com** és **fotozz.hu** teljes statikus mentése.

## Használat
1. Telepítéskor add meg az **Adatmappát** (a hoszton lévő abszolút útvonal).
2. Első körben a **Pilot limit** mezőbe írj 100-at, indítsd el, és nézd meg a naplót (`stats`, `verify` kimenet).
3. Ha jónak látszik, állítsd a limitet 0-ra (vagy üresre), és indítsd újra: a teljes mentés folytatható, újraindítás után onnan megy tovább.
4. Kész állapotban a naplóban `KESZ` jelenik meg. A böngészhető másolat: `<adatmappa>/<oldal>/site/`, a nyers letöltés: `<adatmappa>/<oldal>/mirror/`.

A program forrása: `scripts/siteark/` a repóban (a konténer induláskor onnan tölti le).
