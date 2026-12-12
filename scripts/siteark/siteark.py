#!/usr/bin/env python3
"""siteark - folytatható, udvarias oldal-archiváló (pixinfo.com / fotozz.hu).

Parancsok:  discover | attachments | crawl | stats | verify | rewrite | retry
Példa:      python siteark.py pixinfo discover
            python siteark.py pixinfo crawl --limit 100      # pilot
            python siteark.py pixinfo crawl                  # teljes (folytatható)
"""
from html import escape as html_escape, unescape as html_unescape
from collections import Counter
import argparse, hashlib, json, os, random, re, shutil, sqlite3, sys, threading, time, zipfile
import urllib.parse as up
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:        # a patch_links.py csak a norm()-ot használja: ezek nélkül is betölthető
    requests = BeautifulSoup = None

UA = "siteark/0.1 (personal archive of a closing site)"
HTML = ("text/html", "application/xhtml+xml")
ASSET_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".ico", ".avif", ".bmp",
             ".tif", ".tiff", ".css", ".js", ".woff", ".woff2", ".ttf", ".otf", ".eot",
             ".mp3", ".mp4", ".webm", ".ogg", ".pdf", ".zip", ".rar", ".7z", ".json", ".txt"}
REL_SKIP = {"canonical", "alternate", "shortlink", "dns-prefetch", "preconnect",
            "pingback", "profile", "https://api.w.org/", "edituri", "wlwmanifest"}

SITES = {
    "pixinfo": dict(
        hosts={"pixinfo.com", "www.pixinfo.com"}, canon="pixinfo.com", scheme="https",
        start=["https://pixinfo.com/"],
        sitemaps=["https://pixinfo.com/wp-sitemap.xml"],
        strip_ads=True,                                  # Google-hirdetések
        asset_group=r"/wp-content/uploads/galleries/(\d+)/", unit_assets="/wp-content/uploads/",
        article_dirs=True,   # cikkek, hírek, galériák: minden egységnek saját mappa, benne a hozzá tartozó (csak azt kiszolgáló) képek
        disqus="pixinfo",    # a Disqus-fórum neve: a hozzászólások statikusan kerülnek az oldalakra
        ext_dir="kulso",     # a külső gépekről mentett fájlok a pixinfo.com/kulso/<gép>/ alá kerülnek
        api="https://pixinfo.com/wp-json", attach_ids=True, max_mb=3,   # a 3 MB-nál nagyobb fájlok csak listába kerülnek
        strip_query=True, drop_params=set(), asset_hosts={"fonts.googleapis.com", "fonts.gstatic.com", "secure.gravatar.com",
                     "fotozz.hu", "tar.hu", "www.tar.hu", "farm9.staticflickr.com"},
        deny=[r"^/wp-admin", r"^/wp-login", r"^/wp-json", r"/feed/?$", r"^/xmlrpc",
              r"^/wp-comments", r"replytocom", r"^/\?s=", r"/(login|regisztracio|jelszo)"],
    ),
    "fotozz": dict(
        hosts={"fotozz.hu", "www.fotozz.hu"}, canon="fotozz.hu", scheme="https",
        start=["https://fotozz.hu/", "https://fotozz.hu/fotok_listaja",
               "https://fotozz.hu/cikkek_listaja", "https://fotozz.hu/kategoriak_listaja",
               "https://fotozz.hu/felhasznalok_listaja", "https://fotozz.hu/geptipusok_listaja",
               "https://fotozz.hu/velemenyek"],
        # a fotók listája 0-tól számozott lapokra van bontva (a hozzájuk tartozó fotóoldalakat a crawl követi)
        seed_ranges=[("https://fotozz.hu/fotok_listaja?fotok_oldal={n}", 0, 8399)],
        sitemaps=[], api=None,
        strip_query=False, drop_params={"sz", "meret"},
        asset_hosts=set(),
        # a fotók listáján csak a lapozó paraméter engedett (a rendezés/szűrés a 6x2x4-szeresére duzzasztaná)
        allow_keys={r"^/fotok_listaja$": {"fotok_oldal"},
                    r"^/fotot_megmutat$": {"Foto_ID"},
                    r"^/teljes_kepet_mutat$": {"Foto_ID"},
                    # a kategória/géptípus/felhasználó listák rendezési és időszűrő változatai (irany, rend, ri)
                    # ugyanazokat a fotókat mutatják, de sokszorosára duzzasztanák a sort
                    r"^/kategoria_oldala$": {"Kategoria_ID", "fotok_oldal"},
                    r"^/geptipus_oldala$": {"GepTipus_ID", "fotok_oldal"},
                    # a felhasználó kategóriánkénti fotólistái redundánsak: az összes fotót a kategória nélküli lista tartalmazza,
                    # a kategória pedig a fotóoldalon is megvan
                    r"^/felhasznalo_oldala$": {"Felhasznalo_ID", "fotok_oldal"},
                    r"^/felhasznalo_velemenyei$": {"Felhasznalo_ID", "vel_oldal"},
                    r"^/felhasznalok_listaja$": {"betu", "felhasznalok_oldal"},
                    r"^/felhasznalo_adatai$": {"Felhasznalo_ID"},
                    # a "/felhasznalonev?fotok_oldal=3" alakú oldalak a felhasznalo_oldala másolatai: lekérdezéssel tiltottak
                    # (maga a "/felhasznalonev" oldal marad); az ismert útvonalak kivételek
                    r"^/(?!(?:fotok_listaja|fotot_megmutat|teljes_kepet_mutat|kategoria_oldala|geptipus_oldala|felhasznalo_oldala|"
                    r"felhasznalo_velemenyei|felhasznalo_adatai|felhasznalok_listaja|cikket_megmutat|archiv_ertekelok|kategoriak_listaja|"
                    r"geptipusok_listaja|cikkek_listaja|velemenyek|ismerteto)$)[^/]+$": set(),
                    r"^/cikket_megmutat$": {"cikk_ID"}},
        # nem létező Foto_ID-ra a szerver 200-as "üres" oldalt ad; ezt nem mentjük
        shell_paths=("/fotot_megmutat", "/teljes_kepet_mutat"),
        # a felhasználók véleményei lapozva vannak ("következő"/"utolsó" linkkel, számozott linkek nélkül):
        # az "utolsó" oldal számából az összes közbülső oldalt azonnal felvesszük
        paging={"/felhasznalo_velemenyei": "vel_oldal", "/felhasznalo_oldala": "fotok_oldal",
                "/kategoria_oldala": "fotok_oldal", "/geptipus_oldala": "fotok_oldal"},
        # a valódi teljes képes oldal címe is csak "FOTÓZZ!hu" (nincs benne " - "): ott a kép neve (fotozz_<ID>) dönt;
        # a kulcs a teljes képes oldal, az érték a hozzá tartozó fotóoldal (ha az megvan, a fotó létezik)
        shell_by_image={"/teljes_kepet_mutat": "/fotot_megmutat"},
        id_url="https://fotozz.hu/fotot_megmutat?Foto_ID={id}",
        vanity_case_retry=True,
        # rejtett/törölt fotók képei: a fotóoldal nélküli azonosítókra közvetlenül kérjük a képfájlt
        # a middle/normal méret az eredetiből előállítható, ezért nem kérjük
        ghost_images=["https://fotozz.hu/r/original/fotozz_{id}.jpg", "https://fotozz.hu/r/thumbnail/fotozz_{id}.jpg"],
        strip_chrome=True,                    # rewrite: belépés/Facebook/hirdetés elemek elhagyása (a statikus archívumban értelmetlenek)
        photo_dirs=True,                      # rewrite: fotónként egy mappa (oldal + képek egymás mellett), nézőoldal a gombokhoz
        alias_sizes=("normal", "middle"),     # rewrite: ezek helyett az original kerül a kimenetbe (HTML-ben méretezve)
        deny=[r"^/(feltolt|profil|kilep|belep|regisztral|regisztracio|elfelejtett_jelszo|jelszo)"],
    ),
    "milc": dict(
        hosts={"milc.hu", "www.milc.hu"}, canon="milc.hu", scheme="https",
        start=["https://milc.hu/"],
        sitemaps=["https://milc.hu/sitemap.xml"],
        api="https://milc.hu/wp-json",
        strip_query=True, drop_params=set(), asset_hosts=set(),
        deny=[r"^/wp-admin", r"^/wp-login", r"^/wp-json", r"/feed/?$", r"^/xmlrpc",
              r"^/wp-comments", r"replytocom", r"^/\?s="],
    ),
    "lensbuyersguide": dict(
        hosts={"lensbuyersguide.com", "www.lensbuyersguide.com"}, canon="lensbuyersguide.com",
        scheme="http",                               # nincs méretkorlát: a nagy képek objektívtesztek (kb. 138 GB)
        start=["http://lensbuyersguide.com/" + l for l in
               ("ro", "en", "hu", "zh", "fr", "de", "es", "pl", "cs", "ru", "uk", "ko")],
        sitemaps=["https://lensbuyersguide.com/sitemap"],
        api=None,
        strip_query=False, drop_params=set(), asset_hosts=set(),
        deny=[],
        strip_ads=True,                              # a Google-hirdetések (üres, de fix méretű dobozai tolják le az oldalsávot)
        article_dirs=True, keep_langs={"en", "hu"},   # objektívenként egy mappa (en.html, hu.html + a képei); a többi nyelv oldala kimarad
        asset_group=r"/gallery/(\d+)/",               # a galéria képei a mappája szerint ahhoz az objektívhez tartoznak, amelyik hivatkozik rájuk
    ),
    "photoexpo": dict(
        hosts={"photoexpo.hu", "www.photoexpo.hu"}, canon="photoexpo.hu", scheme="https",
        start=["https://photoexpo.hu/"], sitemaps=["https://photoexpo.hu/wp-sitemap.xml"],
        api="https://photoexpo.hu/wp-json",
        strip_query=True, drop_params=set(), asset_hosts=set(),
        deny=[r"^/wp-admin", r"^/wp-login", r"^/wp-json", r"/feed/?$", r"^/xmlrpc",
              r"^/wp-comments", r"replytocom", r"^/\?s="],
    ),
    "nyarifotofesztival": dict(
        hosts={"nyarifotofesztival.hu", "www.nyarifotofesztival.hu", "fotofeszt.hu", "www.fotofeszt.hu"},   # a fotofeszt.hu ugyanaz az oldal másik néven
        canon="nyarifotofesztival.hu", scheme="https",
        start=["https://nyarifotofesztival.hu/"], sitemaps=["https://nyarifotofesztival.hu/wp-sitemap.xml"],
        api="https://nyarifotofesztival.hu/wp-json",
        strip_query=True, drop_params=set(), asset_hosts=set(),
        deny=[r"^/wp-admin", r"^/wp-login", r"^/wp-json", r"/feed/?$", r"^/xmlrpc",
              r"^/wp-comments", r"replytocom", r"^/\?s="],
    ),
    # már csak az Internet Archive-ban él: minden kérés a megadott időpont legközelebbi pillanatképére megy
    # (az "id_" változat az eredeti, át nem írt tartalmat adja, így a linkek az eredeti címek maradnak)
    "fotomutermek": dict(
        hosts={"fotomutermek.hu", "www.fotomutermek.hu"}, canon="fotomutermek.hu", scheme="http",
        wayback="20210801094919",
        start=["http://fotomutermek.hu/"], sitemaps=[], api=None,
        strip_query=True, drop_params=set(), asset_hosts=set(),
        deny=[r"^/wp-admin", r"^/wp-login", r"^/wp-json", r"/feed/?$", r"^/xmlrpc", r"^/wp-comments", r"replytocom"],
    ),
    # csak teszteléshez
    "test": dict(
        hosts={"localhost"}, canon="localhost", scheme="http",
        start=["http://localhost:8765/"],
        sitemaps=["http://localhost:8765/wp-sitemap.xml"],
        api="http://localhost:8765/wp-json", attach_ids=True,
        strip_query=True, drop_params=set(), asset_hosts=set(), deny=[r"^/wp-admin"],
    ),
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS urls(
  url TEXT PRIMARY KEY, kind TEXT, src TEXT, status TEXT DEFAULT 'pending',
  http INTEGER, ctype TEXT, path TEXT, sha TEXT, bytes INTEGER, err TEXT,
  tries INTEGER DEFAULT 0, referrer TEXT);
CREATE INDEX IF NOT EXISTS i_status ON urls(status);
CREATE TABLE IF NOT EXISTS att(id INTEGER PRIMARY KEY, kind TEXT, target TEXT);
CREATE TABLE IF NOT EXISTS api(endpoint TEXT PRIMARY KEY, total INTEGER, got INTEGER);
"""


# ---------------------------------------------------------------- URL-ek
def norm(site, url, base=None):
    try:
        return _norm(site, url, base)
    except ValueError:                  # pl. "Invalid IPv6 URL" egy hibás linkre
        return None


def _norm(site, url, base=None):
    url = url.strip()
    if not url or url.startswith(("#", "data:", "javascript:", "mailto:", "tel:")):
        return None
    if base:
        url = up.urljoin(base, url)
    p = up.urlsplit(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return None
    host = p.hostname.lower()
    canon = host in site["hosts"]
    if canon:
        host = site["canon"]
    netloc = host + (f":{p.port}" if p.port and p.port not in (80, 443) else "")
    path = re.sub(r"/{2,}", "/", p.path or "/")
    if canon:                           # elgépelt linkek ("/fotot_megmutat ?Foto_ID=1"): a záró szóköz nem része az útvonalnak
        path = re.sub(r"(?:\s|%20)+$", "", path) or "/"
    q = ""
    if p.query and not (canon and site["strip_query"]):
        try:        # bájtpontos: a nem UTF-8 (pl. Latin-2) %XX értékek változatlanul maradnak
            items = [(k, v) for k, v in up.parse_qsl(p.query, keep_blank_values=True, encoding="latin-1")
                     if k not in site["drop_params"]]
            q = up.urlencode(sorted(items), encoding="latin-1")
        except UnicodeError:
            items = [(k, v) for k, v in up.parse_qsl(p.query, keep_blank_values=True)
                     if k not in site["drop_params"]]
            q = up.urlencode(sorted(items))
    scheme = site["scheme"] if canon else p.scheme
    return up.urlunsplit((scheme, netloc, path, q, ""))


def local_path(url, ctype):
    p = up.urlsplit(url)
    raw = up.unquote_to_bytes(p.path)
    try:                                # a felhasználónevek útvonalai Latin-2 %XX-szel kódoltak: ne váljanak egyformává ("_")
        path = raw.decode("utf-8")
    except UnicodeDecodeError:
        path = raw.decode("iso-8859-2", "replace")
    if path.endswith("/") or not path:
        path += "index.html"
    if p.query:
        root, ext = os.path.splitext(path)
        path = f"{root}__q_{re.sub(r'[^\w=,.-]', '_', p.query)}{ext}"
    if ctype in HTML and not path.lower().endswith((".html", ".htm")):
        path += ".html"
    parts = []
    for seg in path.split("/"):
        if seg in ("", ".", ".."):
            continue
        seg = re.sub(r"[^\w.\-~=,@+ ]", "_", seg)
        if len(seg.encode()) > 150:
            root, ext = os.path.splitext(seg)
            seg = hashlib.sha1(seg.encode()).hexdigest()[:16] + ext[:10]
        parts.append(seg)
    return "/".join([re.sub(r"[^\w.\-]", "_", p.netloc)] + parts)


# ---------------------------------------------------------------- DB
class DB:
    def __init__(self, path):
        self.c = sqlite3.connect(path, timeout=300)
        try:
            self.c.execute("PRAGMA journal_mode=WAL")      # a párhuzamos (docker exec) olvasók ne akasszák meg az írót
        except sqlite3.DatabaseError:
            pass
        self.c.executescript(SCHEMA)

    def add(self, url, kind, src, ref=None, status="pending"):
        self.c.execute("INSERT OR IGNORE INTO urls(url,kind,src,referrer,status) VALUES(?,?,?,?,?)",
                       (url, kind, src, ref, status))

    def pending(self, n):
        return [r[0] for r in self.c.execute(
            "SELECT url FROM urls WHERE status='pending' ORDER BY rowid LIMIT ?", (n,))]


def denied(site, url):
    p = up.urlsplit(url)
    s = p.path + ("?" + p.query if p.query else "")
    if any(re.search(rx, s) for rx in site["deny"]):
        return True
    keys = {k for k, _ in up.parse_qsl(p.query, keep_blank_values=True)}
    return any(re.search(rx, p.path) and keys - set(ok)
               for rx, ok in site.get("allow_keys", {}).items())


_PAGED = {}


def expand_paging(site, db, u, ref):
    """Ha egy lapozott oldal címében az oldalszám N, a 1..N-1 közötti oldalakat is sorba tesszük
    (csak a site["paging"]-ben megadott útvonalakra; a lánc a "következő" linkeken lassan haladna, és megszakadhatna)."""
    rules = site.get("paging")
    if not rules:
        return
    p = up.urlsplit(u)
    key = rules.get(p.path)
    if not key:
        return
    items = up.parse_qsl(p.query, keep_blank_values=True)
    val = dict(items).get(key, "")
    if not val.isdigit() or not 2 <= int(val) <= 20000:
        return
    n, rest = int(val), tuple(sorted((k, v) for k, v in items if k != key))
    g = (p.path, rest)
    start = max(1, _PAGED.get(g, 0) + 1)
    if start >= n:
        return
    for i in range(start, n):
        q = up.urlencode(sorted(rest + ((key, str(i)),)))
        v = norm(site, up.urlunsplit((p.scheme, p.netloc, p.path, q, "")))
        if v:
            db.add(v, "page", "paging", ref)
    _PAGED[g] = n


def classify(site, db, raw, kind, base, ref, src="link"):
    u = norm(site, raw, base)
    if not u:
        return
    p = up.urlsplit(u)
    if p.hostname == site["canon"]:
        ext = os.path.splitext(p.path)[1].lower()
        if kind == "page" and ext not in ASSET_EXT:
            if not denied(site, u):
                db.add(u, "page", src, ref)
                expand_paging(site, db, u, ref)
        else:
            db.add(u, "asset", src if src != "link" else "ref", ref)
    elif kind == "asset":
        status = "pending" if p.hostname in site["asset_hosts"] else "external"
        db.add(u, "asset", "ref", ref, status)


# ---------------------------------------------------------------- HTML/CSS bejárás
CSS_URL = re.compile(r"""url\(\s*(['"]?)(.*?)\1\s*\)|@import\s+(['"])(.*?)\3""", re.I)


def css_sub(text, fn):
    def rep(m):
        raw = m.group(2) if m.group(2) is not None and m.group(0).lower().startswith("url") else m.group(4)
        new = fn(raw, "asset") if raw else None
        if new is None:
            return m.group(0)
        return f'url("{new}")' if m.group(0).lower().startswith("url") else f'@import "{new}"'
    return CSS_URL.sub(rep, text)


def srcset_sub(val, fn):
    out = []
    for ent in [e.strip() for e in val.split(",") if e.strip()]:
        parts = ent.split(None, 1)
        new = fn(parts[0], "asset")
        out.append(" ".join([new or parts[0]] + parts[1:]))
    return ", ".join(out)


def walk(soup, fn):
    """fn(url, kind) -> új url vagy None. Egyszerre szolgál kinyerésre és átírásra."""
    def sub(tag, attr, kind):
        v = tag.get(attr)
        if isinstance(v, str) and v.strip():
            new = fn(v, kind)
            if new is not None:
                tag[attr] = new
    for tag in soup.find_all(True):
        n = tag.name
        if n in ("a", "area"):
            sub(tag, "href", "page")
        elif n == "link":
            rel = tag.get("rel") or []
            rel = {r.lower() for r in (rel if isinstance(rel, list) else [rel])}
            if not rel & REL_SKIP:
                sub(tag, "href", "page" if rel & {"next", "prev"} else "asset")
        elif n in ("img", "source", "video", "audio", "script", "embed"):
            for a in ("src", "data-src", "data-lazy-src", "poster"):
                sub(tag, a, "asset")
            for a in ("srcset", "data-srcset", "data-lazy-srcset"):
                v = tag.get(a)
                if isinstance(v, str) and v.strip():
                    tag[a] = srcset_sub(v, fn)
        elif n == "meta" and (tag.get("property") or tag.get("name") or "").lower() in (
                "og:image", "twitter:image"):
            sub(tag, "content", "asset")
        if isinstance(tag.get("style"), str):
            tag["style"] = css_sub(tag["style"], fn)
        if n == "style" and tag.string:
            tag.string.replace_with(css_sub(str(tag.string), fn))


def decode_html(body, enc=None):
    """HTML bájtok szöveggé alakítása a BeautifulSoup találgatása (és "Some characters could not be decoded" figyelmeztetése) nélkül:
    a fejlécben/meta-ban jelzett kódolás, UTF-8, majd cp1252; végső esetben UTF-8 cseréléssel."""
    cands = ["utf-8"]                           # az érvényes UTF-8 gyakorlatilag mindig az (a meta tag és a requests alapértelmezése hibázhat)
    m = re.search(rb"<meta[^>]+charset=[\"']?\s*([\w.:-]+)", body[:4096], re.I)
    if m:
        cands.append(m.group(1).decode("ascii", "replace"))
    if enc:
        cands.append(enc)
    cands.append("cp1252")
    for c in cands:
        try:
            return body.decode(c)
        except (LookupError, UnicodeDecodeError):
            continue
    return body.decode("utf-8", "replace")


def extract(body, ctype, enc, base):
    found = []
    def fn(u, k):
        found.append((u, k))
        return None
    if ctype in HTML:
        walk(BeautifulSoup(decode_html(body, enc), "html.parser"), fn)
    elif ctype == "text/css":
        css_sub(body.decode(enc or "utf-8", "replace"), fn)
    return found


# ---------------------------------------------------------------- letöltés
class Stager:
    """Az SSD-re (stage) gyűjti a letöltött fájlokat, és adagokban viszi át a hálózati megosztásra (mirror).

    Egy adag akkor indul, ha a gyűjtött méret eléri a limitet VAGY letelt az időköz. Az átvitel a
    HÁTTÉRBEN, több szálon fut (a hálózati megosztáson a fájlonkénti többletköltség a lassú, nem a
    sávszélesség), a letöltés közben megy tovább. Minden fájl .part néven íródik, majd átnevezés;
    a forrást csak akkor töröljük, ha az átvitel alatt nem változott. Ami nem ment át, a stage-ben
    marad, és a következő adagban újrapróbáljuk.
    """

    def __init__(self, stage, mirror, limit_mb, every_min, jobs=4, pack_dir=None):
        self.stage, self.mirror, self.jobs, self.pack_dir = stage, mirror, jobs, pack_dir
        self._own = f".{os.getpid()}.part"                 # csak a saját töredékeinket kezeljük (a külső csomagolóét soha)
        if pack_dir and os.path.isdir(pack_dir):
            for f in os.listdir(pack_dir):               # korábbi saját futásból maradt töredékek
                if re.fullmatch(r"\d+\.zip\.\d+\.part", f):
                    try:
                        os.remove(os.path.join(pack_dir, f))
                    except OSError:
                        pass
        self.limit, self.every = int(limit_mb * 1024 * 1024), every_min * 60
        self.lock, self.thread, self.last = threading.Lock(), None, time.time()
        self.bytes = self._scan()

    def _files(self):
        out = []
        for r, _, fs in os.walk(self.stage):
            out += [os.path.join(r, f) for f in fs if not f.endswith(".part")]
        return sorted(out)                                   # könyvtár szerint rendezve

    def _scan(self):
        total = 0
        for f in self._files():
            try:
                total += os.path.getsize(f)
            except OSError:
                pass
        return total

    def added(self, n):
        with self.lock:
            self.bytes += n

    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def due(self):
        if self.running():
            return False
        if self.bytes >= self.limit:
            # A számláló a letöltött válaszokat számolja (a nem mentetteket is: 404, üres oldal, ismétlés),
            # ezért idővel elcsúszik felfelé. A lemez az igazság: a méret-triggert csak valódi tartalom váltja ki.
            with self.lock:
                self.bytes = self._scan()
        return self.bytes > 0 and (self.bytes >= self.limit or time.time() - self.last >= self.every)

    def _resync(self):
        with self.lock:
            self.bytes = self._scan()

    def start(self):
        """Háttérszálon indít egy adagot (ha már fut egy, nem csinál semmit)."""
        if not self.running():
            ok = "méret" if self.bytes >= self.limit else "idő"
            print(f"{time.strftime('%H:%M:%S')} flush indul ({ok} miatt): {self.bytes / 1e6:.0f} MB gyűlt, "
                  f"{(time.time() - self.last) / 60:.0f} perce volt az utolsó", flush=True)
            self.thread = threading.Thread(target=self._flush, daemon=False)
            self.thread.start()

    def flush(self):
        """Szinkron: megvárja a háttérátvitelt, majd mindent átvisz, és takarít."""
        if self.thread:
            self.thread.join()
        self._flush()
        for r, ds, _ in os.walk(self.stage, topdown=False):  # kiürült könyvtárak (csak itt, mert nincs párhuzamos írás)
            for d in ds:
                try:
                    os.rmdir(os.path.join(r, d))
                except OSError:
                    pass

    # ---- csomagolt mód: ZIP-ek (az SSD-n épülnek, a megosztásra egyetlen nagy fájlként kerülnek)
    def _next_pack(self):
        nums = [int(f[:-4]) for f in os.listdir(self.pack_dir) if re.fullmatch(r"\d+\.zip", f)]
        return max(nums, default=0) + 1

    def _chunks(self, files):
        cur, size = [], 0
        for f in files:
            try:
                sz = os.path.getsize(f)
            except OSError:
                continue
            cur.append(f)
            size += sz
            if size >= max(self.limit, 1) or len(cur) >= 50000:
                yield cur
                cur, size = [], 0
        if cur:
            yield cur

    def _pack_batch(self, files, base, account):
        """A fájlokból egy ZIP lesz; a forrást csak a sikeres, ellenőrzött csomag után töröljük."""
        os.makedirs(self.pack_dir, exist_ok=True)
        tmpdir = os.path.join(os.path.dirname(os.path.abspath(self.stage)), "_packtmp-" + os.path.basename(os.path.abspath(self.stage)))
        os.makedirs(tmpdir, exist_ok=True)
        tmp, stats = os.path.join(tmpdir, "batch.zip"), {}
        with zipfile.ZipFile(tmp, "w", allowZip64=True, strict_timestamps=False) as z:
            for f in files:
                try:
                    st = os.stat(f)
                    comp = zipfile.ZIP_STORED if os.path.splitext(f)[1].lower() in STORE_EXT else zipfile.ZIP_DEFLATED
                    z.write(f, os.path.relpath(f, base).replace(os.sep, "/"), compress_type=comp)
                    stats[f] = (st.st_size, st.st_mtime_ns)
                except OSError:
                    continue
        if not stats:
            os.remove(tmp)
            return 0, 0
        dst = os.path.join(self.pack_dir, f"{self._next_pack():06d}.zip")
        part = dst + self._own
        shutil.copyfile(tmp, part)
        with zipfile.ZipFile(part) as z:                             # ellenőrzés: a központi könyvtár olvasható és teljes
            ok = len(z.namelist()) == len(stats) and os.path.getsize(part) == os.path.getsize(tmp)
        if not ok or os.path.exists(dst):                           # meglévő csomagot soha nem írunk felül
            os.remove(part)
            raise OSError(f"hibás vagy már létező csomag: {dst}")
        os.replace(part, dst)
        os.remove(tmp)
        total = 0
        for f, (size, mt) in stats.items():
            try:
                st = os.stat(f)
                if (st.st_size, st.st_mtime_ns) == (size, mt):       # közben újra letöltött fájlt nem törlünk
                    os.remove(f)
                    total += size
                    if account:
                        with self.lock:
                            self.bytes -= size
            except OSError:
                pass
        print(f"{time.strftime('%H:%M:%S')} csomag: {os.path.basename(dst)}, {len(stats)} fájl, "
              f"{os.path.getsize(dst) / 1e6:.0f} MB", flush=True)
        return len(stats), total

    def pack_loose(self):
        """A korábban szétszórt (nem csomagolt) fájlok a megosztáson -> csomagok."""
        files = []
        for r, _, fs in os.walk(self.mirror):
            files += [os.path.join(r, f) for f in fs if not f.endswith(".part")]
        if files:
            print(f"{len(files)} szétszórt fájl csomagolása", flush=True)
        for chunk in self._chunks(sorted(files)):
            self._pack_batch(chunk, self.mirror, account=False)
        for r, ds, _ in os.walk(self.mirror, topdown=False):
            for d in ds:
                try:
                    os.rmdir(os.path.join(r, d))
                except OSError:
                    pass

    def _flush_pack(self):
        t0, n, tot = time.time(), 0, 0
        for chunk in self._chunks(self._files()):
            c, b = self._pack_batch(chunk, self.stage, account=True)
            n, tot = n + c, tot + b
        self.last = time.time()
        self._resync()
        if n:
            print(f"{time.strftime('%H:%M:%S')} flush: {n} fájl csomagolva, {tot / 1e6:.0f} MB, {time.time() - t0:.0f} mp", flush=True)

    def _flush(self):
        if self.pack_dir:
            return self._flush_pack()
        files, made, mlock, t0 = self._files(), set(), threading.Lock(), time.time()
        done = [0, 0]

        def move(src):
            dst = os.path.join(self.mirror, os.path.relpath(src, self.stage))
            try:
                st = os.stat(src)
                d = os.path.dirname(dst)
                with mlock:
                    if d not in made:
                        os.makedirs(d, exist_ok=True)
                        made.add(d)
                shutil.copyfile(src, dst + ".part")
                os.replace(dst + ".part", dst)
                st2 = os.stat(src)
                if (st2.st_size, st2.st_mtime_ns) == (st.st_size, st.st_mtime_ns):
                    os.remove(src)                           # közben újra letöltött fájlt nem töröljük
                with self.lock:
                    self.bytes -= st.st_size
                    done[0] += 1
                    done[1] += st.st_size
            except OSError as e:
                print(f"flush hiba ({os.path.basename(src)}): {e}", flush=True)

        with ThreadPoolExecutor(self.jobs) as ex:
            list(ex.map(move, files))
        self.last = time.time()
        self._resync()
        if done[0]:
            dt = max(time.time() - t0, 1)
            print(f"{time.strftime('%H:%M:%S')} flush: {done[0]} fájl, {done[1] / 1e6:.0f} MB átvive a hálózatra, {dt:.0f} mp "
                  f"({done[1] / 1e6 / dt:.1f} MB/s, {done[0] / dt:.0f} fájl/s)", flush=True)


STORE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".mp3", ".mp4", ".webm", ".ogg", ".zip", ".rar", ".7z", ".woff2"}


class Store:
    """A mentett fájlok olvasása: szétszórt fájl vagy a csomagokból (a később írt csomag nyer)."""

    def __init__(self, mirror, pack_dir):
        self.mirror, self.pack_dir, self._idx, self._open = mirror, pack_dir, None, {}

    def _index(self):
        if self._idx is None:
            self._idx = {}
            if self.pack_dir and os.path.isdir(self.pack_dir):
                for f in sorted(os.listdir(self.pack_dir)):
                    if f.endswith(".zip"):
                        with zipfile.ZipFile(os.path.join(self.pack_dir, f)) as z:
                            for n in z.namelist():
                                self._idx[n] = f
        return self._idx

    def _zip(self, f):
        if f not in self._open:
            self._open[f] = zipfile.ZipFile(os.path.join(self.pack_dir, f))
        return self._open[f]

    def has(self, rel):
        return rel in self._index() or os.path.exists(os.path.join(self.mirror, rel))

    def read(self, rel):
        f = self._index().get(rel)
        if f:
            return self._zip(f).read(rel)
        with open(os.path.join(self.mirror, rel), "rb") as fh:
            return fh.read()

    def extract(self, rel, dst):
        f = self._index().get(rel)
        if f:
            with self._zip(f).open(rel) as i, open(dst + ".part", "wb") as o:
                shutil.copyfileobj(i, o)
            os.replace(dst + ".part", dst)      # félbemaradt fájl így sosem marad a végleges néven
            return
        src = os.path.join(self.mirror, rel)
        if not os.path.exists(src):          # a hálózati megosztás a név végi szóközt/pontot elhagyhatta
            alt = os.path.join(os.path.dirname(src), os.path.basename(src).rstrip(" ."))
            if alt != src and os.path.exists(alt):
                src = alt
        try:
            os.link(src, dst)
        except OSError:
            shutil.copy2(src, dst)


class Limiter:
    def __init__(self, rps):
        self.iv, self.t, self.l = 1.0 / rps, 0.0, threading.Lock()

    def wait(self):
        with self.l:
            now = time.monotonic()
            self.t = max(self.t + self.iv, now)
            w = self.t - now
        if w > 0:
            time.sleep(w)


_tl = threading.local()


def session():
    if not hasattr(_tl, "s"):
        _tl.s = requests.Session()
        _tl.s.headers["User-Agent"] = UA
    return _tl.s


_VANITY_RX = re.compile(r"^/[a-z][^/]*$")


def fetch(limiter, url, tries=4, max_bytes=None, alt_case=False):
    """Letöltés. alt_case: a "/pingwin" jellegű, kisbetűvel kezdődő felhasználói útvonal 403-ánál (a szerver a kisbetűs
    "ping" kezdetű utakat tiltja) a nagybetűs alakot is megpróbálja - a felhasználónév-keresés kis-nagybetű független -
    és a választ az eredeti URL alatt adja vissza."""
    res = _fetch(limiter, url, tries, max_bytes)
    if alt_case and res.get("http") == 403:
        p = up.urlsplit(url)
        if _VANITY_RX.match(p.path) and not p.query:
            alt = up.urlunsplit((p.scheme, p.netloc, "/" + p.path[1].upper() + p.path[2:], "", ""))
            r2 = _fetch(limiter, alt, tries, max_bytes)
            if r2.get("http") == 200 and r2.get("ctype") in HTML:
                r2["url"] = url
                r2["final"] = url
                return r2
    return res


_STAT = {"bytes": 0, "active": 0, "left": "?"}          # az összes szál közös számlálója (sebességmérő naplóhoz)
_STAT_LOCK = threading.Lock()


def _stat(db_=0, act=0):
    with _STAT_LOCK:
        _STAT["bytes"] += db_
        _STAT["active"] += act


def _speed_reporter(t0, stop, every=30):
    """Háttérszál: 'every' másodpercenként egy sor az összes szál összesített letöltési sebességével."""
    last_t, last_b = time.time(), _STAT["bytes"]
    while not stop.wait(every):
        now, b = time.time(), _STAT["bytes"]
        mbs = (b - last_b) / (now - last_t) / 1048576
        avg = b / max(now - t0, 1) / 1048576
        left = _STAT.get("left", "?")
        print(f"  sebesség: {mbs:.1f} MB/s (átlag {avg:.1f}), összesen {b / 1e9:.2f} GB, {_STAT['active']} aktív letöltés, "
              f"{left} várakozik", flush=True)
        last_t, last_b = now, b


_WB = {"ts": None, "hosts": set()}      # Internet Archive mód (a SITES "wayback" kulcsa): időbélyeg + a mentett gépek
_WB_RX = re.compile(r"^https?://web\.archive\.org/web/\d+(?:[a-z]{2}_)?/", re.I)


def wb_url(url):
    """Az eredeti cím helyett az Internet Archive nyers (id_) pillanatképének címe, ha az archív mód be van kapcsolva."""
    if _WB["ts"] and up.urlsplit(url).hostname in _WB["hosts"]:
        return f"https://web.archive.org/web/{_WB['ts']}id_/{url}"
    return url


def wb_orig(url):
    return _WB_RX.sub("", url) if _WB["ts"] else url


def _fetch(limiter, url, tries=4, max_bytes=None):
    """Egy letöltés újrapróbálkozással. max_bytes fölött a törzset nem töltjük le: {"big": a méret, ha ismert} jön vissza."""
    if _WB["ts"] and wb_url(url) != url:
        r = _fetch_raw(limiter, wb_url(url), tries, max_bytes)
        r["url"] = url
        if r.get("final"):
            r["final"] = wb_orig(r["final"])
        return r
    return _fetch_raw(limiter, url, tries, max_bytes)


def _fetch_raw(limiter, url, tries=4, max_bytes=None):
    last = None
    for i in range(tries):
        limiter.wait()
        try:
            _stat(0, 1)
            try:
                r = session().get(url, timeout=(10, 60), allow_redirects=True, stream=True)
                body = None
                if r.status_code == 200:
                    cl = r.headers.get("Content-Length")
                    if max_bytes and cl and cl.isdigit() and int(cl) > max_bytes:
                        r.close()
                        return dict(url=url, http=200, final=r.url, big=int(cl))
                    chunks, got = [], 0
                    for ch in r.iter_content(65536):
                        chunks.append(ch)
                        got += len(ch)
                        _stat(len(ch))
                        if max_bytes and got > max_bytes:    # nincs Content-Length: menet közben derül ki
                            r.close()
                            return dict(url=url, http=200, final=r.url, big=got)
                    body = b"".join(chunks)
            finally:
                _stat(0, -1)
        except requests.TooManyRedirects:
            return dict(url=url, err="redirect-hurok (a szerver végtelen átirányítást ad)", permanent=True)
        except requests.RequestException as e:
            last = str(e)[:200]
            time.sleep(2 ** i)
            continue
        if r.status_code == 429 or r.status_code >= 500:
            last = f"HTTP {r.status_code}"
            time.sleep(30 if r.status_code == 429 else 2 ** i)
            continue
        return dict(url=url, http=r.status_code, final=r.url, body=r.content if body is None else body,
                    enc=r.encoding, hdr=r.headers,
                    ctype=r.headers.get("content-type", "").split(";")[0].strip().lower())
    return dict(url=url, err=last or "ismeretlen hiba")


def is_shell(site, url, body, enc):
    """Nem létező azonosítóra a szerver 200-as "üres" oldalt ad; ezt nem mentjük."""
    p = up.urlsplit(url)
    if p.path not in site.get("shell_paths", ()):
        return False
    if p.path in site.get("shell_by_image", {}):
        # a valódi teljes képes oldal címe is csak "FOTÓZZ!hu", de a kép neve (fotozz_<ID>) csak a valódin szerepel
        m = re.search(r"Foto_ID=(\d+)", p.query)
        return not (m and f"fotozz_{m.group(1)}".encode() in body)
    m = re.search(rb"<title[^>]*>(.*?)</title>", body[:30000], re.S | re.I)
    title = m.group(1).decode(enc or "utf-8", "replace") if m else ""
    if " - " in title:                  # valódi fotóoldal címe "<cím> - FOTÓZZ!hu"; az üres oldalé csak "FOTÓZZ!hu"
        return False
    mi = re.search(r"Foto_ID=(\d+)", p.query)
    return not (mi and f"fotozz_{mi.group(1)}".encode() in body)    # üres cím esetén a kép neve dönt


def requeue_wrong_shells(site, db):
    """Korábbi hiba: a valódi teljes képes oldalakat a címük alapján üresnek vette a program (status='gone').
    A létező fotók (megvan a fotóoldal) teljes képes oldalait visszatesszük a sorba."""
    n = 0
    for full, twin in site.get("shell_by_image", {}).items():
        n += db.c.execute(
            """UPDATE urls SET status='pending', err=NULL, http=NULL
               WHERE status='gone' AND err='ures oldal' AND url LIKE ?
                 AND REPLACE(url, ?, ?) IN (SELECT url FROM urls WHERE status='done' AND url LIKE ?)""",
            (f"%{full}?%", full, twin, f"%{twin}?%")).rowcount
    db.c.commit()
    if n:
        print(f"{n} tévesen üresnek vett oldal visszatéve a sorba")


def requeue_old_shells(site, db):
    """Korábbi hiba: a cím nélküli fotók oldalát (a cím csak "FOTÓZZ!hu", " - " nélkül) üresnek vette a program ('ures oldal').
    Az ilyen oldalakat, ha a fotó képe megvan (nem létező azonosítóra nincs kép), visszatesszük a sorba; az újabb
    ellenőrzés az eredményt 'ures oldal v2' jelzéssel tárolja, így nem kerül újra sorba."""
    gi = site.get("ghost_images")
    paths = [p for p in site.get("shell_paths", ()) if p not in site.get("shell_by_image", {})]
    if not gi or not paths:
        return
    probe = gi[0].split("{id}")[0]
    have = {u for (u,) in db.c.execute("SELECT url FROM urls WHERE status='done' AND url LIKE ?", (probe + "%",))}
    n = 0
    for p in paths:
        rows = db.c.execute("SELECT url FROM urls WHERE status='gone' AND err='ures oldal' AND url LIKE ?",
                            (f"%{p}?%",)).fetchall()
        for (u,) in rows:
            m = re.search(r"Foto_ID=(\d+)", u)
            if m and gi[0].format(id=m.group(1)) in have:
                db.c.execute("UPDATE urls SET status='pending',err=NULL,http=NULL WHERE url=?", (u,))
                n += 1
    db.c.commit()
    if n:
        print(f"{n} tévesen üresnek vett (cím nélküli) fotóoldal visszatéve a sorba")


def fix_space_paths(site, db):
    """Korábban felvett, szóközzel végződő útvonalú linkek átvitele a kanonikus (szóköz nélküli) alakra."""
    rows = db.c.execute("SELECT url, kind, src FROM urls WHERE status='pending'").fetchall()
    n = 0
    for u, kind, src in rows:
        path = u.split("?", 1)[0]
        if " " not in path and "%20" not in path:
            continue
        c = norm(site, u)
        if c and c != u:
            db.add(c, kind, src)
            db.c.execute("UPDATE urls SET status='skipped', err='szokoz az utvonalban' WHERE url=?", (u,))
            n += 1
    db.c.commit()
    if n:
        print(f"{n} szóközös útvonalú link átvéve a kanonikus alakra")


def requeue_vanity_403(site, db):
    """A kisbetűs ("/pingwin") felhasználói útvonalak korábbi 403-ait újra sorba tesszük: most a nagybetűs alak is próbálkozik."""
    if not site.get("vanity_case_retry"):
        return
    n = 0
    for (u,) in db.c.execute("SELECT url FROM urls WHERE status='failed' AND http=403").fetchall():
        p = up.urlsplit(u)
        if _VANITY_RX.match(p.path) and not p.query:
            db.c.execute("UPDATE urls SET status='pending', err=NULL, http=NULL, tries=0 WHERE url=?", (u,))
            n += 1
    db.c.commit()
    if n:
        print(f"{n} kisbetűs felhasználói útvonal 403-a újra sorba téve")


def fix_path_collisions(db):
    """Korábbi hiba: a Latin-2 ékezetes útvonalak ('/Amat%E1r', '/Amat%F5r') ugyanarra a fájlra képződtek le, így az egyik
    felülírta a másikat. Az ütköző sorokat újra sorba tesszük; az új útvonal már különbözik."""
    rows = db.c.execute("""SELECT url, ctype FROM urls WHERE status='done' AND path IN
                           (SELECT path FROM urls WHERE status='done' AND path IS NOT NULL GROUP BY path HAVING COUNT(*)>1)""").fetchall()
    n = 0
    for url, ctype in rows:
        r = db.c.execute("SELECT path FROM urls WHERE url=?", (url,)).fetchone()
        if r and local_path(url, ctype) != r[0]:
            db.c.execute("UPDATE urls SET status='pending', err=NULL, http=NULL WHERE url=?", (url,))
            n += 1
    db.c.commit()
    if n:
        print(f"{n} ütköző fájlútú oldal újra sorba téve")


def prune_denied(site, db):
    """A (később szigorított) szabályok szerint már tiltott, de sorban álló oldalak kihagyása."""
    rows = db.c.execute("SELECT url FROM urls WHERE status='pending' AND kind='page'").fetchall()
    bad = [(u,) for (u,) in rows if denied(site, u)]
    db.c.executemany("UPDATE urls SET status='skipped' WHERE url=?", bad)
    db.c.commit()
    if bad:
        print(f"{len(bad)} tiltott változat kihagyva a sorból")


def handle(site, db, mirror, res):
    url = res["url"]
    if res.get("permanent"):
        db.c.execute("UPDATE urls SET status='gone',err=? WHERE url=?", (res["err"], url))
        return
    if "err" in res:
        db.c.execute("UPDATE urls SET status='failed',err=?,tries=tries+1 WHERE url=?", (res["err"], url))
        return
    if res.get("big") is not None:                 # túl nagy: csak a listába (status='big'), a letöltés külön körben
        db.c.execute("UPDATE urls SET status='big',http=200,bytes=? WHERE url=?", (res["big"], url))
        return
    code = res["http"]
    if code in (404, 410):
        db.c.execute("UPDATE urls SET status='gone',http=? WHERE url=?", (code, url))
        return
    if code != 200:
        db.c.execute("UPDATE urls SET status='failed',http=?,err=?,tries=tries+1 WHERE url=?",
                     (code, f"HTTP {code}", url))
        return
    if up.urlsplit(res["final"]).hostname not in (site["hosts"] | site["asset_hosts"]):
        db.c.execute("UPDATE urls SET status='failed',err=? WHERE url=?", ("külső átirányítás: " + res["final"], url))
        return
    if res["ctype"] in HTML and is_shell(site, url, res["body"], res["enc"]):
        db.c.execute("UPDATE urls SET status='gone',http=200,err='ures oldal v2' WHERE url=?", (url,))
        return
    rel = local_path(url, res["ctype"])
    full = os.path.join(mirror, rel)
    try:
        os.makedirs(os.path.dirname(full), exist_ok=True)
        tmp = full + ".part"
        with open(tmp, "wb") as f:
            f.write(res["body"])
        os.replace(tmp, full)
    except OSError as e:
        db.c.execute("UPDATE urls SET status='failed',err=? WHERE url=?", (f"írási hiba: {e}", url))
        return
    db.c.execute("UPDATE urls SET status='done',http=200,ctype=?,path=?,sha=?,bytes=?,err=NULL WHERE url=?",
                 (res["ctype"], rel, hashlib.sha256(res["body"]).hexdigest(), len(res["body"]), url))
    try:
        refs = extract(res["body"], res["ctype"], res["enc"], res["final"])
    except Exception as e:                # hibás HTML/CSS: az oldal el van mentve, csak a linkjeit nem gyűjtjük
        db.c.execute("UPDATE urls SET err=? WHERE url=?", (f"link-kinyeres: {e}"[:200], url))
        return
    for raw, kind in refs:
        try:
            classify(site, db, raw, kind, res["final"], url)
        except Exception:
            continue


def cmd_crawl(site, db, mirror, a, stager=None):
    try:
        _crawl(site, db, mirror, a, stager)
    finally:                      # kilépéskor (vége, Ctrl-C, SIGTERM) a gyűjtött fájlok átvitele
        if stager:
            stager.flush()


def size_limit(site, a):
    """Bájtban; None = nincs korlát (a --big kör, vagy --max-mb 0)."""
    if getattr(a, "big", False):
        return None
    mb = a.max_mb if getattr(a, "max_mb", None) is not None else site.get("max_mb")
    return int(mb * 1024 * 1024) if mb else None


def _crawl(site, db, mirror, a, stager):
    limiter, n = Limiter(a.rps), 0
    requeue_wrong_shells(site, db)
    requeue_old_shells(site, db)
    fix_space_paths(site, db)
    fix_path_collisions(db)
    requeue_vanity_403(site, db)
    prune_denied(site, db)
    max_bytes = size_limit(site, a)
    if getattr(a, "big", False):
        k = db.c.execute("UPDATE urls SET status='pending' WHERE status='big'").rowcount
        db.c.commit()
        print(f"nagy fájlok köre: {k} fájl visszatéve a sorba")
    elif max_bytes:
        print(f"méretkorlát: {max_bytes / 1048576:g} MB fölött csak listába tesz (később: crawl --big)")
    t0 = time.time()
    if stager:
        stager.flush()            # az előző futásból maradt fájlok
        if stager.pack_dir:
            stager.pack_loose()   # a korábban szétszórt fájlok is csomagba
    stop = threading.Event()
    threading.Thread(target=_speed_reporter, args=(t0, stop), daemon=True).start()
    try:
        _crawl_loop(site, db, mirror, a, stager, limiter, max_bytes, t0)
    finally:
        stop.set()


def _crawl_loop(site, db, mirror, a, stager, limiter, max_bytes, t0):
    n = 0
    with ThreadPoolExecutor(a.workers) as ex:
        while not (a.limit and n >= a.limit):
            batch = db.pending(min(a.workers * 8, (a.limit - n) if a.limit else 10**9))
            if not batch:
                break
            for res in ex.map(lambda u: fetch(limiter, u, max_bytes=max_bytes, alt_case=site.get("vanity_case_retry", False)), batch):
                try:
                    handle(site, db, mirror, res)
                except Exception as e:
                    try:
                        db.c.execute("UPDATE urls SET status='failed',err=?,tries=tries+1 WHERE url=?",
                                     (f"feldolgozasi hiba: {e}"[:200], res["url"]))
                    except sqlite3.OperationalError:     # zárolt adatbázis: az oldal pending marad, a következő kör újra próbálja
                        print("adatbázis zárolt, az oldal később újra próbálkozik:", res["url"])
                if stager:
                    stager.added(len(res.get("body") or b""))
                n += 1
            db.c.commit()
            if stager and stager.due():
                stager.start()                               # háttérben: a letöltés közben megy tovább
            if n % 200 < len(batch):
                left = _STAT["left"] = db.c.execute("SELECT COUNT(*) FROM urls WHERE status='pending'").fetchone()[0]
                print(f"{n} kész, {left} várakozik, {n / (time.time() - t0):.1f} url/s", flush=True)
    db.c.commit()
    print(f"kész: {n} url feldolgozva")


# ---------------------------------------------------------------- felderítés
def get(limiter, url):
    limiter.wait()
    return session().get(url, timeout=(10, 60))


def promote_external(site, db):
    n = 0
    for host in site["asset_hosts"]:
        n += db.c.execute("UPDATE urls SET status='pending' WHERE status='external' AND url LIKE ?",
                          (f"%://{host}/%",)).rowcount
    if n:
        print(f"{n} korábban kihagyott külső asset visszatéve a sorba")


def cmd_discover(site, db, outdir, a):
    lim = Limiter(a.rps)
    promote_external(site, db)
    for u in site["start"]:
        db.add(norm(site, u), "page", "seed")
    for pat, a0, a1 in site.get("seed_ranges", []):
        for n in range(a0, a1 + 1):
            db.add(norm(site, pat.format(n=n)), "page", "seed")
    seen, todo = set(), list(site["sitemaps"])
    while todo:
        sm = todo.pop()
        if sm in seen:
            continue
        seen.add(sm)
        r = get(lim, sm)
        if r.status_code != 200:
            print("sitemap nem elérhető:", sm, r.status_code)
            continue
        root = ET.fromstring(r.content)
        for el in root:
            tag = el.tag.split("}")[-1]
            for ch in el:
                ct = ch.tag.split("}")[-1]
                if ct == "loc" and tag == "sitemap":
                    todo.append(ch.text.strip())
                elif ct == "loc" and tag == "url":
                    classify(site, db, ch.text, "page", sm, sm, src="sitemap")
                elif ct == "image":
                    for im in ch:
                        if im.tag.split("}")[-1] == "loc" and im.text:
                            classify(site, db, im.text, "asset", sm, sm, src="sitemap")
        print("sitemap:", sm)
    db.c.commit()
    if site["api"]:
        wpapi(site, db, lim, outdir)
    db.c.commit()
    cmd_stats(site, db, None)


def wpapi(site, db, lim, outdir):
    base = site["api"]
    r = get(lim, base + "/wp/v2/types")
    if r.status_code != 200:
        print("REST API nem elérhető:", r.status_code)
        return
    bases = {v["rest_base"] for v in r.json().values() if "rest_base" in v}
    tx = get(lim, base + "/wp/v2/taxonomies")
    if tx.status_code == 200:
        bases |= {v["rest_base"] for v in tx.json().values() if "rest_base" in v}
    bases |= {"users", "comments"}
    bases = {b for b in bases if not re.search(r"[()\[\]?<>]", b)}  # regexes útvonalak (pl. font-faces) kihagyva
    for rb in sorted(bases):
        d = os.path.join(outdir, "api", rb)
        meta_f = os.path.join(d, "meta.json")
        url1 = f"{base}/wp/v2/{rb}?per_page=100&page=1"
        total = pages = None
        page, got, fails, missing = 1, 0, 0, []
        if os.path.exists(meta_f):                          # folytatás: az összoldalszám el van mentve
            with open(meta_f, encoding="utf-8") as f:
                m = json.load(f)
            total, pages = m["total"], m["pages"]
        elif os.path.exists(os.path.join(d, "00001.json")):  # régebbi futásból maradt oldalak, fejléc nélkül
            res = fetch(lim, url1, tries=6)
            if res.get("http") == 200:
                total = int(res["hdr"].get("X-WP-Total", 0))
                pages = int(res["hdr"].get("X-WP-TotalPages", 1))
                with open(meta_f, "w", encoding="utf-8") as f:
                    json.dump({"total": total, "pages": pages}, f)
        while True:
            fpath = os.path.join(d, f"{page:05d}.json")
            if os.path.exists(fpath):                      # ez az oldal már megvan
                with open(fpath, encoding="utf-8") as f:
                    items = json.load(f)
                fails = 0
            else:
                res = fetch(lim, f"{base}/wp/v2/{rb}?per_page=100&page={page}", tries=6)
                code = res.get("http")
                if code == 200:
                    items = json.loads(res["body"])
                    total = int(res["hdr"].get("X-WP-Total", total or 0))
                    pages = int(res["hdr"].get("X-WP-TotalPages", pages or 1))
                    os.makedirs(d, exist_ok=True)
                    with open(fpath + ".part", "w", encoding="utf-8") as f:
                        json.dump(items, f, ensure_ascii=False)
                    os.replace(fpath + ".part", fpath)
                    with open(meta_f, "w", encoding="utf-8") as f:
                        json.dump({"total": total, "pages": pages}, f)
                    fails = 0
                elif code == 400 and page > 1:              # a WP így jelzi: nincs több oldal
                    break
                elif page == 1 and code in (400, 401, 403, 404):
                    print(f"  api/{rb}: HTTP {code}, kihagyva")
                    break
                else:                                       # átmeneti hiba: ugorjuk át, jegyezzük fel
                    fails += 1
                    missing.append(page)
                    print(f"  api/{rb}: {page}. oldal hiba ({res.get('err') or code}), átlépve", flush=True)
                    if fails >= 5 or (pages is not None and page >= pages):
                        break
                    page += 1
                    continue
            for it in items:
                got += 1
                if rb == "media":
                    if it.get("source_url"):
                        classify(site, db, it["source_url"], "asset", None, "api", src="api")
                elif it.get("link"):
                    classify(site, db, it["link"], "page", None, "api", src="api")
            if page % 50 == 0:
                print(f"  api/{rb}: {page}/{pages} oldal ({got}/{total})", flush=True)
            db.c.commit()
            if pages is not None and page >= pages:
                break
            page += 1
        if got or missing:
            db.c.execute("INSERT OR REPLACE INTO api VALUES(?,?,?)", (rb, total or 0, got))
            note = "  (a szerver a nem nyilvános elemeket nem adja ki)" if total and got < total else ""
            print(f"  api/{rb}: {got}/{total}" + (f"  HIÁNYZÓ oldalak: {missing}" if missing else "") + note)


# ---------------------------------------------------------------- jelentések
def cmd_stats(site, db, a):
    c = db.c
    print("\nstátusz / fajta:")
    for r in c.execute("SELECT status,kind,COUNT(*) FROM urls GROUP BY 1,2 ORDER BY 1,2"):
        print("  ", *r)
    print("legnagyobb útvonal-előtagok (robbanás-figyelő):")
    cnt = Counter()
    for (u,) in c.execute("SELECT url FROM urls WHERE kind='page'"):
        p = up.urlsplit(u)
        cnt[(p.path.strip("/").split("/") or [""])[0] + ("?" if p.query else "")] += 1
    for k, v in cnt.most_common(12):
        print(f"  /{k}: {v}")
    qk = Counter()
    for (u,) in c.execute("SELECT url FROM urls WHERE kind='page' AND url LIKE '%?%'"):
        p = up.urlsplit(u)
        qk[(p.path, ",".join(sorted({k for k, _ in up.parse_qsl(p.query, keep_blank_values=True)})))] += 1
    if qk:
        print("lekérdezés-paraméterek útvonalanként (ha valami szokatlan nő, tiltsd az allow_keys-szel):")
        for (path, keys), v in qk.most_common(12):
            print(f"  {path}?{keys}: {v}")
    ext = Counter(up.urlsplit(u).hostname for (u,) in c.execute("SELECT url FROM urls WHERE status='external'"))
    if ext:
        print("kihagyott külső asset hostok (ha fontos, vedd fel az asset_hosts-ba):")
        for k, v in ext.most_common(10):
            print(f"  {k}: {v}")


def cmd_big(site, db, outdir, a):
    """A méretkorlát miatt kihagyott fájlok listája (big.txt: méret<TAB>URL), a mérettel együtt."""
    c = db.c
    rows = c.execute("SELECT bytes,url FROM urls WHERE status='big' ORDER BY bytes DESC").fetchall()
    with open(os.path.join(outdir, "big.txt"), "w", encoding="utf-8") as f:
        for b, u in rows:
            f.write(f"{b or 0}\t{u}\n")
    tot = sum(b or 0 for b, _ in rows)
    print(f"kihagyott nagy fájl: {len(rows)}, összesen legalább {tot / 1e9:.2f} GB (lista: big.txt)")
    lim = size_limit(site, a)
    if lim:
        n, sz = c.execute("SELECT COUNT(*),COALESCE(SUM(bytes),0) FROM urls WHERE status='done' AND bytes>?", (lim,)).fetchone()
        print(f"a korlát előtt már letöltött, korlát fölötti fájl: {n} db, {sz / 1e9:.2f} GB (ezek megmaradnak)")


def _rewrite_pack(path, drop):
    """A csomagot újraírja a `drop` nevű bejegyzések nélkül (ideiglenes fájlba, majd csere). -> (megtartott, elhagyott bájt)"""
    tmp, kept, freed = path + ".prune", 0, 0
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", allowZip64=True) as zout:
        for info in zin.infolist():
            if info.filename in drop:
                freed += info.file_size
                continue
            zi = zipfile.ZipInfo(info.filename, info.date_time)
            zi.compress_type, zi.external_attr = info.compress_type, info.external_attr
            with zin.open(info) as i, zout.open(zi, "w", force_zip64=True) as o:
                shutil.copyfileobj(i, o, 1 << 20)
            kept += 1
    if kept:
        os.replace(tmp, path)
    else:
        os.remove(tmp)
        os.remove(path)
    return kept, freed


def cmd_prune(site, db, store, mirror, packdir, a):
    """A méretkorlát fölötti, már letöltött fájlok eltávolítása (csomagokból és szétszórt fájlok közül), az adatbázisban
    'big' állapotra téve (a méret megmarad). Alapból csak szimulál; --yes kell a végrehajtáshoz. A crawlt állítsd le előtte."""
    lim = size_limit(site, a)
    if not lim:
        print("nincs méretkorlát: add meg a --max-mb értéket (vagy az oldalnak legyen max_mb-je)")
        return
    rows = db.c.execute("SELECT url,path,bytes FROM urls WHERE status='done' AND bytes>? AND path IS NOT NULL", (lim,)).fetchall()
    rels = {p for _, p, _ in rows}
    loose = [(u, p) for u, p, _ in rows if os.path.exists(os.path.join(mirror, p))]
    packs = []
    if packdir and os.path.isdir(packdir):
        for f in sorted(os.listdir(packdir)):
            if f.endswith(".zip"):
                with zipfile.ZipFile(os.path.join(packdir, f)) as z:
                    hit = rels.intersection(z.namelist())
                if hit:
                    packs.append((f, hit))
    in_packs = set().union(*[h for _, h in packs]) if packs else set()
    missing = [r for r in rows if r[1] not in in_packs and not os.path.exists(os.path.join(mirror, r[1]))]
    tot = sum(b or 0 for _, _, b in rows)
    print(f"korlát: {lim / 1048576:g} MB; korlát fölötti, letöltött fájl: {len(rows)} db, {tot / 1e9:.2f} GB "
          f"(szétszórt: {len(loose)}, csomagban: {len(in_packs)} / {len(packs)} csomag, sehol sem található: {len(missing)})")
    if not a.yes:
        print("szimuláció: semmi sem változott; a végrehajtáshoz add meg a --yes kapcsolót")
        return
    freed = 0
    for u, p in loose:
        try:
            freed += os.path.getsize(os.path.join(mirror, p))
            os.remove(os.path.join(mirror, p))
        except OSError as e:
            print("nem törölhető:", p, e)
    for f, hit in packs:
        kept, fr = _rewrite_pack(os.path.join(packdir, f), hit)
        freed += fr
        print(f"{f}: {len(hit)} fájl elhagyva, {kept} marad", flush=True)
    gone_paths = {p for _, p, _ in missing}
    for u, p, _ in rows:
        if p not in gone_paths:
            db.c.execute("UPDATE urls SET status='big' WHERE url=?", (u,))
    db.c.commit()
    print(f"kész: {freed / 1e9:.2f} GB szabadult fel; az érintett fájlok 'big' állapotúak (crawl --big letöltheti őket)")


def cmd_verify(site, db, a):
    c = db.c
    nb, sb = c.execute("SELECT COUNT(*),COALESCE(SUM(bytes),0) FROM urls WHERE status='big'").fetchone()
    if nb:
        print(f"méretkorlát miatt kihagyva: {nb} fájl, legalább {sb / 1e9:.2f} GB (crawl --big tölti le)")
    cmd_stats(site, db, a)
    print("\nAPI darabszámok:")
    for ep, total, got in c.execute("SELECT * FROM api"):
        print(f"  {ep}: {got}/{total}")
    bad = c.execute("SELECT COUNT(*) FROM urls WHERE src='sitemap' AND status NOT IN ('done')").fetchone()[0]
    allsm = c.execute("SELECT COUNT(*) FROM urls WHERE src='sitemap'").fetchone()[0]
    print(f"\nsitemap URL-ek: {allsm}, ebből nincs meg: {bad}")
    print("sikertelen (első 30):")
    for r in c.execute("SELECT url,http,err FROM urls WHERE status='failed' LIMIT 30"):
        print("  ", *r)
    print("404/410 (első 15):")
    for r in c.execute("SELECT url,referrer FROM urls WHERE status='gone' LIMIT 15"):
        print("  ", *r)
    dup = c.execute("SELECT path,COUNT(*) FROM urls WHERE path IS NOT NULL GROUP BY path HAVING COUNT(*)>1 LIMIT 10").fetchall()
    if dup:
        print("ütköző fájlutak:", dup)
    size = c.execute("SELECT SUM(bytes) FROM urls WHERE status='done'").fetchone()[0] or 0
    print(f"letöltve: {size / 1e9:.2f} GB")


def unseen_ids(site, db):
    """Foto_ID-k 1..legnagyobb talált között, amelyeket még nem kértünk le."""
    seen, top = set(), 0
    for u, st in db.c.execute("SELECT url,status FROM urls WHERE url LIKE '%Foto_ID=%'"):
        m = re.search(r"Foto_ID=(\d+)", u)
        if m:
            n = int(m.group(1))
            seen.add(n)
            if st == "done":
                top = max(top, n)
    return [i for i in range(1, top + 1) if i not in seen]


def cmd_sample(site, db, mirror, a):
    """Véletlen mintát kér le a még nem látott Foto_ID-kból -> becslés, mennyi maradt ki."""
    import random
    todo = unseen_ids(site, db)
    n = min(a.limit or 300, len(todo))
    if not n:
        print("nincs ismeretlen ID")
        return
    pick = random.sample(todo, n)
    urls = [norm(site, site["id_url"].format(id=i)) for i in pick]
    for u in urls:
        db.add(u, "page", "sample")
    db.c.commit()                      # ne tartsuk az írási zárat a lekérések alatt (a crawl párhuzamosan is futhat)
    limiter = Limiter(a.rps)
    with ThreadPoolExecutor(a.workers) as ex:
        for res in ex.map(lambda u: fetch(limiter, u), urls):
            handle(site, db, mirror, res)
            db.c.commit()
    db.c.commit()
    # "valódi" = az oldalon hivatkozva van a kép is (a képtelen, törölt rekordoknak csak a címe él)
    real = 0
    for u in urls:
        row = db.c.execute("SELECT status,path FROM urls WHERE url=?", (u,)).fetchone()
        if row and row[0] == "done" and row[1]:
            m = re.search(r"Foto_ID=(\d+)", u)
            try:
                with open(os.path.join(mirror, row[1]), "rb") as f:
                    if m and f"fotozz_{m.group(1)}".encode() in f.read():
                        real += 1
            except OSError:
                pass
    print(f"ismeretlen ID-k: {len(todo)}; mintában {n}-ből valódi fotóoldal: {real}")
    print(f"becsült kimaradt fotó: ~{round(real / n * len(todo))} (a mintában talált oldalak el lettek mentve)")


def cmd_enum(site, db, a):
    """Az összes még nem látott Foto_ID-t sorba teszi (a crawl az üres oldalakat eldobja)."""
    todo = unseen_ids(site, db)
    for i in todo:
        db.add(norm(site, site["id_url"].format(id=i)), "page", "enum")
    db.c.commit()
    print(f"{len(todo)} ID sorba téve; futtasd a crawl-t")


# ---------------------------------------------------------------- törölt fotók a véleményoldalakról
import html as _html


def page_text(body):
    """Az oldal szövege: a szerver UTF-8-at küld, de a meta tag tévesen iso-8859-2-t ír. Ha az oldal maga is UTF-8-at jelez, de egy
    bájtja érvénytelen, akkor is UTF-8-ként olvassuk (csak az a bájt cserélődik), nem Latin-2-ként az egész oldalt."""
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError:
        if re.search(rb"charset\s*=\s*[\"']?utf-?8", body[:4096], re.I):
            return body.decode("utf-8", "replace")
        return body.decode("iso-8859-2", "replace")


def _txt(s):
    s = re.sub(r"<br\s*/?>", "\n", s or "", flags=re.I)
    s = re.sub(r"<\/?[A-Za-z!][^>]*>", "", s)
    s = _html.unescape(s).replace("\xa0", " ")
    return "\n".join(re.sub(r"[ \t]+", " ", ln).strip() for ln in s.strip().splitlines())


def _point(s):
    m = re.search(r"adott pontsz[^<]*<strong>([^<]*)</strong>", s or "", re.S)
    return m.group(1).strip() if m else None


_PT_SUFFIX = re.compile(r"\s*A képre adott pontsz\S*:\s*([0-9][0-9.,]*)\s*$")


def split_point(text):
    """A véleményoldal a szöveg végére írja: 'A képre adott pontszám: 5'. -> (szöveg nélküle, pontszám szövegesen vagy None).
    A pontszámot úgy tartjuk meg, ahogy az oldalon áll (nem számolunk, nem alakítunk át)."""
    m = _PT_SUFFIX.search(text or "")
    if not m:
        return text, None
    return text[:m.start()].rstrip(), m.group(1)


def rich_text(fragment):
    """Az értékelés szövege, a hivatkozásokat (<a href>) és a sortöréseket megtartva, minden más jelölés nélkül (HTML-biztos).
    Az oldal végén álló 'A képre adott pontszám: N' és 'Pont kivonva!' sorokat levágja."""
    soup = BeautifulSoup(fragment or "", "html.parser")
    out = []

    def rec(node):
        for c in node.children:
            if isinstance(c, str):
                out.append(_html.escape(str(c).replace("\xa0", " ")))
            elif c.name == "br":
                out.append("<br />")
            elif c.name == "a" and c.get("href"):
                out.append('<a href="%s">' % _html.escape(c["href"], quote=True))
                rec(c)
                out.append("</a>")
            else:
                rec(c)
    rec(soup)
    h = "".join(out)
    for _ in range(2):
        h = re.sub(r"(?:\s|<br />)*A képre adott pontsz\S*:\s*[0-9][0-9.,]*\s*$", "", h)
        h = re.sub(r"(?:\s|<br />)*Pont kivonva!\s*$", "", h)
    h = re.sub(r"^(?:\s|<br />)+|(?:\s|<br />)+$", "", h)
    return re.sub(r"[ \t]+", " ", h)


_WD_SUFFIX = re.compile(r"\s*Pont kivonva!\s*$")


def split_withdrawn(text):
    """A moderátor kivonhatja a pontot: a véleményoldal piros 'Pont kivonva!' feliratot ír a szöveg végére.
    -> (szöveg nélküle, True/False). A kivont pontszám értékét nem ismerjük, ezért nem is írunk ki."""
    m = _WD_SUFFIX.search(text or "")
    return (text[:m.start()].rstrip(), True) if m else (text, False)


_OP_HDR = re.compile(r'<div class="header"><span><a\s+href="fotot_megmutat\?Foto_ID=(\d+)">(.*?)</a></span>\s*(?:\(([^)]*)\))?', re.S)


def parse_user_opinions(html):
    """felhasznalo_velemenyei oldal -> (tulajdonos {id,name}, [bejegyzés]).
    Csak azt vesszük át, ami az oldalon szó szerint olvasható (pontszám nincs mindig, átlagot nem számolunk)."""
    html = html.split('<div id="right">')[0]
    mo = re.search(r'<div class="fPageHeader">.*?</span>\s*(.*?)\s*<a\s+href="felhasznalo_adatai\?Felhasznalo_ID=(\d+)"', html, re.S)
    owner = {"id": int(mo.group(2)), "name": _txt(mo.group(1))} if mo else None
    hdrs = list(_OP_HDR.finditer(html))
    out = []
    for i, m in enumerate(hdrs):
        seg = html[m.end(): hdrs[i + 1].start() if i + 1 < len(hdrs) else len(html)]
        th = re.search(r'src="(/r/thumbnail/fotozz_\d+\.jpg)"', seg)
        tx = re.search(r'<div class="opiniontoevaluate">(.*?)</div>', seg, re.S)
        text, wd = split_withdrawn(_txt(tx.group(1)) if tx else "")
        text, point = split_point(text)
        if not wd:
            text, wd = split_withdrawn(text)
        e = {"foto_id": int(m.group(1)), "title": _txt(m.group(2)), "avg_text": (m.group(3) or "").strip() or None,
             "thumb": th.group(1) if th else None, "text": text, "html": rich_text(tx.group(1)) if tx else "",
             "point": point or _point(seg), "point_withdrawn": wd, "reply_by": None, "reply_by_path": None, "reply": None}
        an = re.search(r'<div class="answertoopinion">(.*?)</div>', seg, re.S)
        if an:
            by = re.search(r"<strong>(.*?)\s+v\u00e1lasza:</strong>", an.group(1), re.S)
            hr = re.search(r'<a href="/([^"]+)" class="avatar"', an.group(1))
            rp = re.search(r"v\u00e1lasza:</strong>\s*<br\s*/?>(.*)", an.group(1), re.S)
            e.update(reply_by=_txt(by.group(1)) if by else None, reply_by_path=hr.group(1) if hr else None,
                     reply=_txt(rp.group(1)) if rp else None)
        out.append(e)
    return owner, out


def parse_photo_page(html):
    """fotot_megmutat oldal -> {title, uploader, avg_text, opinions:[{date,time,rater,point,text,reply_by,reply}]}"""
    html = html.split('<div id="right">')[0]
    t = re.search(r"<title>(.*?)</title>", html, re.S)
    title = re.sub(r"\s+-\s+FOT\u00d3ZZ!hu\s*$", "", _txt(t.group(1))) if t else None
    up_ = re.search(r'<div class="right username short">\s*<a href="([^"]+)">([^<]*)</a>', html)
    av = re.search(r'<div class="right average">\s*<strong>([^<]*)</strong>', html)
    ops = []
    for blk in html.split('<div class="opinion">')[1:]:
        d = re.search(r"<strong>([^<]+)</strong>\s*\|\s*(\d\d:\d\d)\s*\|", blk)
        r = re.search(r'<strong>\s*<a\s+href="/([^"]+)">([^<]*)</a>', blk)
        pt = re.search(r'class="point">(.*?)</div>', blk, re.S)
        tx = re.search(r'<div class="text">.*?<p>(.*?)</p>', blk, re.S)
        e = {"date": d.group(1).strip() if d else None, "time": d.group(2) if d else None,
             "rater_path": r.group(1) if r else None, "rater": _txt(r.group(2)) if r else None,
             "point": _point(pt.group(1)) if pt else None, "text": _txt(tx.group(1)) if tx else "",
             "reply_by": None, "reply": None}
        rp = re.search(r'<div class="reply">(.*?)(?:<div class="clear">|\Z)', blk, re.S)
        if rp:
            by = re.search(r'<a href="/[^"]+">([^<]*)</a>\s*v\u00e1lasza:', rp.group(1))
            body = re.search(r"v\u00e1lasza:\s*</strong>\s*<br\s*/?>(.*)", rp.group(1), re.S)
            e["reply_by"] = _txt(by.group(1)) if by else None
            e["reply"] = _txt(body.group(1)) if body else None
        ops.append(e)
    return {"title": title, "uploader": _txt(up_.group(2)) if up_ else None,
            "uploader_path": up_.group(1) if up_ else None, "avg_text": av.group(1).strip() if av else None,
            "opinions": ops}


def collect_user_opinions(site, db, store):
    """Az összes mentett felhasznalo_velemenyei oldal feldolgozása. -> (fotók, felhasználók, oldalak, hibák)
    Egy véleményező ugyanahhoz a fotóhoz többször is szólhat, ezért egy oldalon belül minden bejegyzés megmarad;
    csak az azonos tartalmú oldalak (pl. vel_oldal=0 és az alap oldal) számítanak egyszer."""
    photos, users, pages, bad = {}, {}, 0, 0
    seen = set()
    q = "SELECT url,path FROM urls WHERE status='done' AND url LIKE '%/felhasznalo_velemenyei?%'"
    for url, rel in db.c.execute(q).fetchall():
        try:
            owner, entries = parse_user_opinions(page_text(store.read(rel)))
        except (OSError, KeyError):
            bad += 1
            continue
        pages += 1
        oid = owner["id"] if owner else None
        sig = (oid, tuple((e["foto_id"], e["text"], e["point"], e["point_withdrawn"], e["reply"]) for e in entries))
        if sig in seen:
            continue
        seen.add(sig)
        if owner:
            users[owner["id"]] = owner["name"]
        for e in entries:
            ph = photos.setdefault(e["foto_id"], {"title": e["title"], "avg_text": e["avg_text"], "thumb": e["thumb"],
                                                  "uploaders": [], "opinions": []})
            if e["reply_by"] and e["reply_by"] not in ph["uploaders"]:
                ph["uploaders"].append(e["reply_by"])
            ph["opinions"].append({"rater_id": oid, "rater": owner["name"] if owner else None,
                                   "text": e["text"], "html": e["html"], "point": e["point"], "point_withdrawn": e["point_withdrawn"],
                                   "reply_by": e["reply_by"], "reply": e["reply"]})
    return photos, users, pages, bad


def cmd_deleted(site, db, store, outdir, a):
    """A véleményoldalakról összerakja a fotóoldal nélküli (törölt/rejtett) fotók adatait:
    cím, vékonykép, feltöltő (ha a válaszából látszik), és a véleményezők szövege. Mentés: deleted_photos.json.
    --limit N: mintavétel - N meglévő fotóoldal véleményei megvannak-e a véleményoldalakon (lefedettség)."""
    import json, random
    photos, users, pages, bad = collect_user_opinions(site, db, store)
    have = set()
    for (u,) in db.c.execute("SELECT url FROM urls WHERE status='done' AND url LIKE '%/fotot_megmutat?%Foto_ID=%'"):
        m = re.search(r"Foto_ID=(\d+)", u)
        if m:
            have.add(int(m.group(1)))
    cand = {i: ph for i, ph in photos.items() if i not in have}
    # vékonyképek sorba tétele
    new = 0
    for i, ph in cand.items():
        if ph["thumb"]:
            u = norm(site, "https://fotozz.hu" + ph["thumb"])
            if u and not db.c.execute("SELECT 1 FROM urls WHERE url=?", (u,)).fetchone():
                db.add(u, "asset", "deleted")
                new += 1
    db.c.commit()
    thumb_state = Counter()
    for i, ph in cand.items():
        u = norm(site, "https://fotozz.hu" + ph["thumb"]) if ph["thumb"] else None
        r = db.c.execute("SELECT status FROM urls WHERE url=?", (u,)).fetchone() if u else None
        thumb_state[r[0] if r else "nincs"] += 1
    merged = 0
    for ph in cand.values():
        ph["opinions"], r_ = merge_dup_opinions(ph["opinions"])
        merged += r_
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "deleted_photos.json"), "w", encoding="utf-8") as f:
        json.dump({"users": users, "photos": {str(i): ph for i, ph in sorted(cand.items())}}, f, ensure_ascii=False)
    total_ops = sum(len(ph["opinions"]) for ph in cand.values())
    print(f"  oldal-hiba miatt többször listázott azonos hozzászólás egybevonva: {merged}")
    n_users = db.c.execute("SELECT COUNT(*) FROM urls WHERE url LIKE '%/felhasznalo_velemenyei?%' AND url NOT LIKE '%vel_oldal%'").fetchone()[0]
    print(f"feldolgozott véleményoldal: {pages} (hiba: {bad}); felhasználó: {len(users)} (ismert véleményoldalú: {n_users})")
    print(f"véleményoldalakon szereplő fotó: {len(photos)}; ebből fotóoldal nélküli: {len(cand)} ({total_ops} vélemény)")
    # ellenőrzés: egy fotónál egy véleményezőnek legfeljebb az első hozzászólásán lehet pontszám
    multi = 0
    several = 0
    mex = []
    for fid_, ph in cand.items():
        by = {}
        for o in ph["opinions"]:
            by.setdefault(o["rater_id"], []).append(o)
        for lst in by.values():
            if len(lst) > 1:
                several += 1
                if sum(1 for o in lst if o["point"]) > 1:
                    multi += 1
                    if len(mex) < 5:
                        mex.append((fid_, lst[0]["rater"], [(o["point"], o["text"][:25]) for o in lst]))
    print(f"  többször hozzászóló (fotó, véleményező) párok: {several}; ebből több pontszámos: {multi} (várt: 0)")
    for e in mex:
        print("   ", e)
    print(f"  feltöltő ismert (válaszból): {sum(1 for p in cand.values() if p['uploaders'])}; "
          f"vékonykép: {dict(thumb_state)}; újonnan sorba téve: {new}")
    if a.limit:
        done = [(u, p) for u, p in db.c.execute(
            "SELECT url,path FROM urls WHERE status='done' AND url LIKE '%/fotot_megmutat?%Foto_ID=%'")]
        random.shuffle(done)
        tot = found = same = pref = 0
        p_both = p_same = 0
        checked = 0
        def norm_t(t):
            # a két oldal ugyanazt másképp írja: nyers tag, kétszeres entitás -> csak az összehasonlításhoz egységesítjük
            t = t or ""
            for _ in range(3):
                t = _html.unescape(t)
            t = re.sub(r"<\/?[A-Za-z!][^>]*>", "", t)
            return re.sub(r"\s+", " ", t).strip()
        ex = []
        pex = []
        dup_extra = 0
        dex = []
        for u, rel in done:
            if checked >= a.limit:
                break
            try:
                pg = parse_photo_page(page_text(store.read(rel)))
            except (OSError, KeyError):
                continue
            if not pg["opinions"]:
                continue
            checked += 1
            fid = int(re.search(r"Foto_ID=(\d+)", u).group(1))
            fid0 = int(re.search(r"Foto_ID=(\d+)", u).group(1))
            c_ph = Counter((o["rater"], norm_t(o["text"])) for o in pg["opinions"])
            raters = {o["rater"] for o in pg["opinions"]}
            c_my = Counter((o["rater"], norm_t(o["text"])) for o in photos.get(fid0, {}).get("opinions", [])
                           if o["rater"] in raters)
            for k_, n_ in c_my.items():
                if n_ > c_ph.get(k_, 0):
                    dup_extra += n_ - c_ph.get(k_, 0)
                    if len(dex) < 5:
                        dex.append(("többlet", fid0, k_[0], "nálam:", n_, "fotóoldalon:", c_ph.get(k_, 0)))
            mine = {}                   # véleményező -> az összes hozzászólása (többször is szólhat)
            for o in photos.get(fid, {}).get("opinions", []):
                mine.setdefault(o["rater"], []).append(o)
            for o in pg["opinions"]:
                tot += 1
                cands = mine.get(o["rater"], [])
                if not cands:
                    continue
                found += 1
                y = norm_t(o["text"])
                best = next((m for m in cands if norm_t(m["text"]) == y), None)
                if best:
                    same += 1
                    if o["point"] and best["point"]:
                        p_both += 1
                        p_same += int(o["point"].replace(",", ".") == best["point"].replace(",", "."))
                        if o["point"].replace(",", ".") != best["point"].replace(",", ".") and len(pex) < 8:
                            pex.append(("pont", fid, o["rater"], "fotóoldal:", o["point"],
                                        "véleményoldal:", [m["point"] for m in cands]))
                elif any(y and norm_t(m["text"]) and (norm_t(m["text"]).startswith(y) or y.startswith(norm_t(m["text"]))) for m in cands):
                    pref += 1
                    if len(ex) < 3:
                        ex.append(("előtag", fid, o["rater"], [len(norm_t(m["text"])) for m in cands], len(y)))
                elif len(ex) < 6:
                    ex.append(("eltér", fid, o["rater"], [norm_t(m["text"])[:70] for m in cands], y[:70]))
        print(f"lefedettség (mintában {checked} fotóoldal, {tot} vélemény): véleményoldalon megvan {found} "
              f"({found / max(tot, 1) * 100:.1f}%); a szöveg azonos {same} ({same / max(tot, 1) * 100:.1f}%), "
              f"az egyik a másik eleje {pref}, egyéb eltérés {found - same - pref}")
        print(f"pontszám: mindkét oldalon megvan {p_both}, ebből azonos {p_same}")
        print(f"azonos (véleményező, szöveg) többlet a fotóoldalakhoz képest: {dup_extra}")
        for e in ex + pex + dex:
            print("  ", e)


def merge_dup_opinions(ops):
    """Az oldal néha többször listázza ugyanazt a hozzászólást (azonos véleményező és szöveg), a pontszám és a válasz
    pedig csak némelyik példány mellett áll. Ezeket egybe vonjuk, a pontszámot/választ attól a példánytól véve, amelyik mellett
    szó szerint áll. Ha a példányok pontszáma vagy válasza ellentmond, nem vonunk egybe. -> (lista, megszűnt példányok száma)"""
    groups, order = {}, []
    for o in ops:
        k = (o["rater_id"], o["text"])
        if k not in groups:
            groups[k] = []
            order.append(k)
        groups[k].append(o)
    out, removed = [], 0
    for k in order:
        g = groups[k]
        pts = {o["point"] for o in g if o["point"]}
        reps = {(o["reply_by"], o["reply"]) for o in g if o["reply"]}
        if len(g) == 1 or len(pts) > 1 or len(reps) > 1:
            out.extend(g)
            continue
        m = dict(g[0])
        for o in g[1:]:
            for f in ("point", "reply_by", "reply"):
                m[f] = m[f] or o[f]
            m["point_withdrawn"] = m.get("point_withdrawn") or o.get("point_withdrawn")
        out.append(m)
        removed += len(g) - 1
    return out, removed


def ghost_ids(site, db):
    """Azok az azonosítók 1..legnagyobb között, amelyeknek nincs mentett fotóoldaluk (törölt vagy rejtett fotók)."""
    have, top = set(), 0
    for (u,) in db.c.execute("SELECT url FROM urls WHERE status='done' AND url LIKE '%/fotot_megmutat?%Foto_ID=%'"):
        m = re.search(r"Foto_ID=(\d+)", u)
        if m:
            have.add(int(m.group(1)))
            top = max(top, int(m.group(1)))
    return [i for i in range(1, top + 1) if i not in have]


def ghost_urls(site, i):
    return [norm(site, t.format(id=i)) for t in site["ghost_images"]]


def ghost_enqueue(site, db):
    """1. kör: minden fotóoldal nélküli azonosítóra az első méret (eredeti) kerül a sorba.
    2. kör (ugyanez a parancs újra): ahol az első kérés lezárult (megvan vagy nincs), a többi méret is."""
    ids = ghost_ids(site, db)
    first = new_first = new_more = 0
    for i in ids:
        urls = ghost_urls(site, i)
        row = db.c.execute("SELECT 1 FROM urls WHERE url=?", (urls[0],)).fetchone()
        if not row:
            db.add(urls[0], "asset", "ghost")
            new_first += 1
        # a többi méret akkor kerül sorba, ha az első kérés lezárult: megvan (done) vagy nincs (gone, 404) -
        # utóbbinál azért, mert előfordul, hogy csak a vékonykép maradt meg
        found = db.c.execute("SELECT 1 FROM urls WHERE status IN ('done','gone') AND url=?", (urls[0],)).fetchone()
        if found:
            for u in urls[1:]:
                if not db.c.execute("SELECT 1 FROM urls WHERE url=?", (u,)).fetchone():
                    db.add(u, "asset", "ghost")
                    new_more += 1
    db.c.commit()
    return len(ids), new_first, new_more


def cmd_ghost(site, db, mirror, a):
    """--limit N: N véletlen fotóoldal nélküli azonosító mindkét méretben (eredeti, vékonykép) kipróbálva (mintavétel).
    Nélküle: a teljes lista sorba tétele; utána crawl; a parancsot másodszor is futtatni kell a többi méretért."""
    import random
    from collections import Counter
    if a.limit:
        ids = ghost_ids(site, db)
        pick = random.sample(ids, min(a.limit, len(ids)))
        urls = [(i, k, u) for i in pick for k, u in enumerate(ghost_urls(site, i))]
        for _, _, u in urls:
            db.add(u, "asset", "ghost-sample")
        db.c.commit()                  # ne tartsuk az írási zárat a lekérések alatt (a crawl párhuzamosan is futhat)
        limiter = Limiter(a.rps)
        with ThreadPoolExecutor(a.workers) as ex:
            for res in ex.map(lambda t: fetch(limiter, t[2]), urls):
                handle(site, db, mirror, res)
                db.c.commit()
        db.c.commit()
        hit, sizes, shas = Counter(), Counter(), Counter()
        for i, k, u in urls:
            row = db.c.execute("SELECT status,sha,bytes FROM urls WHERE url=?", (u,)).fetchone()
            if row and row[0] == "done":
                hit[k] += 1
                shas[row[1]] += 1
                sizes[k] += row[2] or 0
        names = [t.split("/r/")[1].split("/")[0] for t in site["ghost_images"]]
        print(f"fotóoldal nélküli azonosítók: {len(ids)}; mintában: {len(pick)}")
        for k, nm in enumerate(names):
            print(f"  {nm}: {hit[k]} megvan ({hit[k] / len(pick) * 100:.1f}%), átlag {sizes[k] / max(hit[k], 1) / 1024:.0f} KB; "
                  f"becsült ~{round(hit[k] / len(pick) * len(ids))} kép")
        dup = [(c, h) for h, c in shas.most_common(3) if c > 3]
        if dup:
            print("  FIGYELEM: ugyanaz a fájl többször (helyettesítő kép?):", dup)
        return
    n, f, m = ghost_enqueue(site, db)
    print(f"{n} fotóoldal nélküli azonosító; sorba téve: {f} eredeti, {m} további méret; futtasd a crawl-t")


# ---------------------------------------------------------------- csatolmány-azonosítók
def _probe(limiter, site, i, tries=4):
    """Egy ?attachment_id=N kérés átirányítás nélkül. -> (kind, target): file|page|none"""
    url = f"{site['start'][0].rstrip('/')}/?attachment_id={i}"
    last = None
    for k in range(tries):
        limiter.wait()
        try:
            r = session().get(url, timeout=(10, 60), allow_redirects=False, stream=True)
            code, loc = r.status_code, r.headers.get("Location")
            r.close()
        except requests.RequestException as e:
            last = str(e)[:100]
            time.sleep(2 ** k)
            continue
        if code == 429 or code >= 500:
            last = f"HTTP {code}"
            time.sleep(30 if code == 429 else 2 ** k)
            continue
        if code in (301, 302, 303, 307, 308) and loc:
            tgt = norm(site, loc, url)
            if not tgt:
                return "none", None
            if up.urlsplit(tgt).hostname == site["canon"] and "/wp-content/uploads/" in tgt:
                return "file", tgt
            return "page", tgt
        return "none", None
    raise RuntimeError(last or "ismeretlen hiba")


def gallery_ids(site, db, store):
    """A /galeriak/ oldalakba kicsomagolatlanul beégett [envira-gallery...id=N] azonosítók (N = az oldal saját azonosítója)."""
    ids = set()
    if not store:
        return ids
    for rel, ctype in db.c.execute("SELECT path,ctype FROM urls WHERE status='done' AND url LIKE '%/galeriak/%'").fetchall():
        if ctype not in HTML:
            continue
        try:
            txt = store.read(rel).decode("utf-8", "replace")
        except (OSError, KeyError):
            continue
        for m in GAL_RX.finditer(txt):
            nums = re.findall(r"\d+", re.sub(r"&#?\w+;", "", m.group(0)))
            if nums:
                ids.add(int(nums[-1]))
    return ids


def cmd_attachments(site, db, a, store=None):
    """A WordPress a rejtett (nem nyilvános szülőhöz tartozó) csatolmányokat nem adja ki az API-n,
    de a ?attachment_id=N cím átirányít a fájlra. Végigmegyünk az azonosítókon, és a fájlokat
    (valamint az ismeretlen oldalakat) sorba tesszük; a galériák bélyegképeit is."""
    if not site.get("attach_ids"):
        print("ennél az oldalnál nincs szükség azonosító-felderítésre")
        return
    lim, c = Limiter(a.rps), db.c
    done_max = c.execute("SELECT MAX(id) FROM att").fetchone()[0]
    if done_max:
        start = done_max + 1
    else:
        gids = gallery_ids(site, db, store)
        start = a.min_id or (min(gids) if gids else 1)     # a galéria képei nem lehetnek az oldal azonosítója alatt
        if gids:
            print(f"{len(gids)} galéria-azonosító; a legkisebb: {min(gids)}")
    hint = a.max_id
    if not hint:
        try:
            r = get(lim, site["api"] + "/wp/v2/media?per_page=1&orderby=id&order=desc&_fields=id")
            hint = r.json()[0]["id"]
        except Exception:
            hint = 0
    print(f"csatolmány-azonosítók felderítése: {start}-től, becsült felső határ ~{hint}")
    cnt, none_run, t0, done = Counter(), 0, time.time(), 0
    with ThreadPoolExecutor(a.workers) as ex:
        i = start
        while True:
            ids = list(range(i, i + a.workers * 8))
            try:
                res = list(ex.map(lambda n: _probe(lim, site, n), ids))
            except RuntimeError as e:
                print("hiba, megszakítom (a folytatás onnan megy, ahol abbamaradt):", e)
                break
            for n, (kind, tgt) in zip(ids, res):
                c.execute("INSERT OR REPLACE INTO att VALUES(?,?,?)", (n, kind, tgt))
                cnt[kind] += 1
                none_run = none_run + 1 if kind == "none" else 0
                if kind == "file":
                    db.add(tgt, "asset", "attachment")
                    if "/uploads/galleries/" in tgt:                 # a galériaoldalhoz a bélyegkép is kell
                        root, ext = os.path.splitext(tgt)
                        db.add(f"{root}-150x150{ext}", "asset", "attachment-thumb")
                elif kind == "page":
                    classify(site, db, tgt, "page", None, None, src="attachment")
            c.commit()
            done += len(ids)
            if done % 1000 < len(ids):
                print(f"id {ids[-1]}: {cnt['file']} fájl, {cnt['page']} oldal, {cnt['none']} üres, "
                      f"{done / (time.time() - t0):.1f} id/s", flush=True)
            i += len(ids)
            if ids[-1] > hint and none_run >= a.stop_after:
                break
    c.commit()
    print(f"kész: {cnt['file']} fájl, {cnt['page']} oldal, {cnt['none']} üres azonosító; futtasd a crawl-t")


def cmd_retry(site, db, a):
    db.c.execute("UPDATE urls SET status='pending' WHERE status='failed'")
    db.c.commit()
    print("sikertelenek visszatéve a sorba")


GAL_RX = re.compile(r"\[envira-gallery(?:-dynamic)?\b[^\]]*\]")
THUMB_RX = re.compile(r"-\d+x\d+(\.\w+)$")


def gallery_html(site, pm, galleries, gid, page_rel):
    """A kicsomagolatlan [envira-gallery-dynamic id=N] helyére képrácsot tesz a mentett fájlokból."""
    files = galleries.get(gid)
    if not files:
        return None
    base = os.path.dirname(page_rel)
    items = []
    for u in sorted(files):
        root, ext = os.path.splitext(u)
        th = pm.get(f"{root}-150x150{ext}") or pm[u]
        name = html_escape(os.path.basename(up.unquote(u)))
        items.append(f'<a href="{up.quote(os.path.relpath(pm[u], base))}" title="{name}">'
                     f'<img src="{up.quote(os.path.relpath(th, base))}" loading="lazy" alt="{name}"></a>')
    return ('<div class="siteark-gallery" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:6px">'
            + "".join(items) + "</div>")


DEL_CSS = ("body{font-family:Arial,sans-serif;max-width:760px;margin:20px auto;padding:0 12px;color:#222}"
           ".note{background:#fff6d6;border:1px solid #e0c870;padding:8px 12px;margin:12px 0;font-size:90%}"
           "h1{font-size:1.3em}.rater{margin-top:22px;border-bottom:1px solid #ccc;font-weight:bold}"
           ".op{background:#eee;padding:8px 12px;margin:8px 0}.pt{text-align:right;font-size:90%}"
           ".wd{text-align:right;color:#c00;font-size:90%}.reply{margin:4px 0 12px 40px}"
           ".opinion{background:#eee;padding:8px 12px;margin:8px 0}.opinion .header{font-weight:bold}.message{background:#fff6d6;border:1px solid #e0c870;padding:8px 12px;margin:12px 0;font-size:90%}")


def _vanity(site, pm, name, base):
    """A felhasználó /<név> útvonala, ha az oldal a mentésben megvan (Latin-2 és UTF-8 kódolású alak is)."""
    for c in ("/" + up.quote((name or "").encode("iso-8859-2", "replace")), "/" + up.quote(name or "")):
        if name and norm(site, c, base) in pm:
            return c
    return None


def deleted_page_raw(site, fid, ph, pm, template=None):
    """Törölt/rejtett fotó pótoldala az eredeti oldal nyers formájában (az átírás ugyanúgy dolgozza fel, mint a többit).
    Csak az szerepel rajta, ami a véleményoldalakon szó szerint olvasható; a hozzászólások dátuma ismeretlen,
    ezért véleményezők szerint csoportosítva állnak. A külalak a nem törölt fotóoldalakat követi (template: egy valódi oldal)."""
    E = lambda t: _html.escape(t or "").replace("\n", "<br />\n")
    base = "https://%s/" % site["canon"]
    has = lambda path: norm(site, path, base) in pm
    A = lambda name, k=None: ('<a href="%s">%s</a>' % (_html.escape(_vanity(site, pm, name, base) or "", quote=True), E(name))
                              if _vanity(site, pm, name, base) else
                              ('<a href="/felhasznalo_oldala?Felhasznalo_ID=%s">%s</a>' % (k, E(name))
                               if k is not None and has("/felhasznalo_oldala?Felhasznalo_ID=%s" % k) else E(name)))
    orig, thumb = "/r/original/fotozz_%d.jpg" % fid, "/r/thumbnail/fotozz_%d.jpg" % fid
    h = ['<div class="wideBox" style="max-width: 507px; margin: 0 auto;"><div class="header">']
    if ph.get("avg_text"):
        h.append('<div class="right average"><strong>%s</strong></div>' % E(ph["avg_text"]))
    if ph.get("uploaders"):
        h.append('<div class="right username short">%s</div>' % ", ".join(A(n) for n in ph["uploaders"]))
    h.append("</div>")
    h.append('<div class="image">')
    if has(orig):
        h.append('<a href="teljes_kepet_mutat?Foto_ID=%d" target="_blank"><img src="%s" class="kepkeret" border="0" alt="%s" style="max-width:100%%"></a><br />'
                 '<a href="?Foto_ID=%d&amp;meret=k" target="_blank" class="button">KÖZEPES</a> '
                 '<a href="teljes_kepet_mutat?Foto_ID=%d" target="_blank" class="button">EREDETI</a>' % (fid, orig, E(ph["title"]), fid, fid))
    elif has(thumb):
        h.append('<img src="%s" class="kepkeret" border="0" alt="%s">' % (thumb, E(ph["title"])))
    h.append('<p style="color:#c00;font-weight:bold;margin:8px 0 0">Törölt kép</p>')
    h.append('</div><div class="image-data"><div class="image-data-container"><div class="image-title"><strong>%s</strong>'
             "</div></div></div>" % E(ph["title"]))
    h.append('<div style="clear: both; height: 5px;"></div></div><div class="wideBox">')
    by, order = {}, []
    for o in ph["opinions"]:
        if o["rater_id"] not in by:
            by[o["rater_id"]] = []
            order.append(o["rater_id"])
        by[o["rater_id"]].append(o)
    for k in sorted(order, key=lambda k: (by[k][0]["rater"] or "").lower()):
        for o in by[k]:
            pt = ""
            if o.get("point"):
                pt = "adott pontszám: <strong>%s</strong>" % E(o["point"])
            if o.get("point_withdrawn"):
                pt += ' <span style="color:#c00">Pont kivonva!</span>'
            av = '<a href="%s" class="avatar" style="background-image: url(\'img/noprofile.jpg\');"></a>'
            vh = _vanity(site, pm, o["rater"], base)
            h.append('<div class="opinion"><div class="header"><div class="point">%s</div><strong>%s</strong></div>'
                     '<div class="text"><p>%s%s</p><div class="clear"></div></div>' % (
                         pt, A(o["rater"], k), (av % _html.escape(vh, quote=True)) if vh else "",
                         o["html"] if o.get("html") else E(o["text"])))
            if o.get("reply"):
                rh = _vanity(site, pm, o["reply_by"], base)
                h.append('<div class="reply"><p>%s<strong>%s válasza:</strong><br />%s<div class="clear"></div></p></div>' % (
                    (av % _html.escape(rh, quote=True)) if rh else "", A(o["reply_by"]), E(o["reply"])))
            h.append("</div>")
    h.append("</div>")
    inner = "".join(h)
    title = "%s - FOTÓZZ!hu" % ph["title"]
    if template:
        soup = BeautifulSoup(template, "html.parser")
        cc = soup.find(id="center-content")
        if cc is not None:
            cc.clear()
            cc.append(BeautifulSoup(inner, "html.parser"))
            if soup.title:
                soup.title.string = title
            return str(soup)
    return ('<!DOCTYPE html><html lang="hu"><head><meta charset="utf-8"><title>%s</title><style>%s</style></head>'
            '<body><div id="center-content">%s</div></body></html>' % (_html.escape(title), DEL_CSS, inner))


def add_deleted_pages(site, outdir, pm):
    """A deleted_photos.json-ból pótoldalakat ad a hivatkozás-feloldáshoz; -> {rel: photo, ...}"""
    fp = os.path.join(outdir, "deleted_photos.json")
    if not os.path.exists(fp):
        return {}
    with open(fp, encoding="utf-8") as f:
        data = json.load(f)
    base = "https://%s/" % site["canon"]
    gen = {}
    for sfid, ph in data["photos"].items():
        u = norm(site, "/fotot_megmutat?Foto_ID=%s" % sfid, base)
        if u in pm:                     # van valódi mentett oldal
            continue
        rel = local_path(u, "text/html")
        pm[u] = rel
        gen[rel] = (int(sfid), ph)
    return gen


def build_layout(paths, limit=2000):
    """A kimeneti fa mappáinak szétosztása: ahol egy mappában több mint `limit` fájl lenne, alkönyvtárakba kerülnek.
    Számot tartalmazó nevekhez az első szám ezres tartománya adja a mappát (_000000, _123000), egyébként a név md5-jének eleje.
    -> ({rel: kimeneti rel}, {mappa: séma})  Csak a kimenet elrendezése, a nyers mentés útvonalai nem változnak."""
    bydir = {}
    for p in set(paths):
        bydir.setdefault(os.path.dirname(p), []).append(p)
    layout, schemes = {}, {}
    for d, lst in bydir.items():
        if len(lst) <= limit:
            continue
        def num(p):
            m = re.search(r"\d+", os.path.basename(p))
            return "_%06d" % (int(m.group()) // 1000 * 1000) if m else None
        nb = Counter(num(p) for p in lst)
        if None not in nb and max(nb.values()) <= limit * 1.5 and len(nb) <= 5000:
            key, schemes[d] = num, "ezres"
        else:
            hexlen = 2 if len(lst) / 256 <= limit * 1.5 else 3
            key = lambda p, n=hexlen: "_" + hashlib.md5(os.path.basename(p).encode()).hexdigest()[:n]
            schemes[d] = "md5-%d" % hexlen
        for p in lst:
            if os.path.basename(p) == "index.html":         # a főoldal a mappa gyökerében marad (ne kelljen almappában keresni)
                continue
            layout[p] = "/".join(x for x in (d, key(p), os.path.basename(p)) if x)
    return layout, schemes


_UNIT_RX = re.compile(r"^/((?:hirek/\d{4}/\d{2}/\d{2}|cikkek|galeriak)/[^/]+)(?:/(\d+))?/?$")
_UNIT_SKIP = {"page", "kategoria", "cimke", "tag"}
_REF_ATTR = {"src", "href", "srcset", "data-src", "data-srcset", "data-large_image", "data-lazy-src", "data-full-url",
             "data-thumb", "poster", "content"}
_REF_RX = re.compile(r"""([\w-]+)\s*=\s*(["'])(.*?)\2|url\(\s*["']?([^)"']+)""", re.I | re.S)


_LENS_RX = re.compile(r"^/([a-z]{2})/lens/show/([^/]+)/([^/]+?)/?$")
_LANG_RX = re.compile(r"^/([a-z]{2})(?:/|$)")


def lang_dropped(site, url):
    """Kimaradó nyelvi változat oldala (keep_langs: csak az itt felsorolt nyelvek maradnak)."""
    keep = site.get("keep_langs")
    if not keep:
        return False
    p = up.urlsplit(url)
    m = _LANG_RX.match(p.path)
    return bool(m and m.group(1) not in keep)


def unit_of(site, url):
    """Az oldal cikk/hír/galéria/objektív-egysége: (kulcs, oldalszám, nyelv) vagy None. A lapozott részek (…/2/) ugyanahhoz az egységhez tartoznak."""
    p = up.urlsplit(url)
    if p.query:
        return None
    if site.get("keep_langs"):
        m = _LENS_RX.match(p.path)
        return ("lens/%s/%s" % (m.group(2), m.group(3)), 1, m.group(1)) if m and m.group(1) in site["keep_langs"] else None
    m = _UNIT_RX.match(p.path)
    if not m or m.group(1).rsplit("/", 1)[-1] in _UNIT_SKIP:
        return None
    return m.group(1), int(m.group(2) or 1), None


def page_refs(text):
    """Az oldal szövegéből a hivatkozott URL-ek (gyors, reguláris kifejezéses; a hiányzó hivatkozás csak annyit jelent, hogy a kép
    nem kerül az egység mappájába, a link attól még jó marad)."""
    out = []
    for m in _REF_RX.finditer(text):
        if m.group(4):
            out.append(m.group(4))
        elif m.group(1).lower() in _REF_ATTR:
            v = _html.unescape(m.group(3))
            out += [t for t in re.split(r"[\s,]+", v) if t] if m.group(1).lower().endswith("srcset") else [v.strip()]
    return out


_POSTID_RX = re.compile(r"\bpostid-(\d+)\b")   # a WordPress-bejegyzés azonosítója a body osztályában


def plan_units(site, store, pm, page_urls, html_all=(), pids=None):
    """Cikkenként/hírenként/galériánként/objektívenként saját mappa: a mappában az oldal(ak) mellett ott vannak azok a fájlok, amelyeket
    CSAK ez az egység használ (a több egység által használt kép, valamint az arculat a helyén marad).
    pm: url -> mentett útvonal. -> ({mentett útvonal: kimeneti útvonal}, {egység: [(sorszám, oldal URL)]}, {egység: {hivatkozott fájl URL-ek}}, statisztika)"""
    pages, lang = {}, {}
    for u in page_urls:
        k = unit_of(site, u)
        if k:
            pages.setdefault(k[0], []).append((k[1], u))
            lang[u] = k[2]
    prefix, grx = site.get("unit_assets"), re.compile(site["asset_group"]) if site.get("asset_group") else None
    gal, groups = {}, {}
    for u in pm:
        m = re.search(r"/wp-content/uploads/galleries/(\d+)/", u)
        if m:
            gal.setdefault(m.group(1), []).append(u)
        m = grx.search(u) if grx else None
        if m:
            groups.setdefault(m.group(1), []).append(u)
    skip_ext = (".css", ".js", ".woff", ".woff2", ".ttf", ".otf", ".eot", ".html", ".htm")
    ok = lambda t: t in pm and t not in html_all and not t.split("?")[0].lower().endswith(skip_ext) and (not prefix or prefix in t)
    owners, refs = {}, {}
    tot_p, done_p, t_p = sum(len(v) for v in pages.values()), 0, time.time()
    print("egységek tervezése: %d oldal beolvasása..." % tot_p, flush=True)
    for key, lst in pages.items():
        mine = refs.setdefault(key, set())
        for _, u in sorted(lst):
            done_p += 1
            if done_p % 20000 == 0:
                print("  beolvasva %d/%d oldal (%.0f oldal/mp)" % (done_p, tot_p, done_p / max(time.time() - t_p, 1)), flush=True)
            try:
                text = page_text(store.read(pm[u]))
            except (OSError, KeyError):
                continue
            if pids is not None:
                m_ = _POSTID_RX.search(text)
                if m_:
                    pids[u] = m_.group(1)
            for raw in page_refs(text):
                t = norm(site, raw, u)
                if t and ok(t):
                    mine.add(t)
            for gm in GAL_RX.finditer(text):
                ids = re.findall(r"\d+", re.sub(r"&#?\w+;", "", gm.group(0)))
                if ids:
                    mine.update(gal.get(ids[-1], ()))
    if grx:                                  # egy galéria mappa mindegyik képe ahhoz az egységhez tartozik, amelyik a galériából bármit használ
        gun = {}
        for key, mine in refs.items():
            for t in mine:
                m = grx.search(t)
                if m:
                    gun.setdefault(m.group(1), set()).add(key)
        for gid, ks in gun.items():
            if len(ks) == 1:
                refs[next(iter(ks))].update(t for t in groups.get(gid, ()) if ok(t))
    for key, mine in refs.items():
        for t in mine:
            owners.setdefault(t, set()).add(key)
    layout, used, unitdir = {}, {}, {}
    for key, lst in pages.items():
        if site.get("keep_langs"):           # a nyelvi oldalak az egység mappájába kerülnek: <nyelv>.html
            r0 = pm[sorted(lst)[0][1]]
            m = re.search(r"/lens/show/(.+?)(?:\.html)?$", r0)
            unitdir[key] = "%s/lens/%s" % (r0.split("/")[0], m.group(1) if m else key.split("/", 1)[1])
            for _, u in lst:
                layout[pm[u]] = "%s/%s.html" % (unitdir[key], lang[u])
        else:
            main = [u for n, u in sorted(lst) if n == 1]
            unitdir[key] = os.path.dirname(pm[main[0]]) if main else os.path.dirname(os.path.dirname(pm[sorted(lst)[0][1]]))
    moved = shared = 0
    for t, o in sorted(owners.items()):
        if len(o) != 1:
            shared += 1
            continue
        key = next(iter(o))
        base = os.path.basename(pm[t])
        d = unitdir[key]
        names = used.setdefault(d, {"index.html", "en.html", "hu.html"})
        name = base
        if name in names or re.fullmatch(r"\d+", name):
            name = hashlib.sha1(t.encode()).hexdigest()[:6] + "_" + base
        names.add(name)
        layout[pm[t]] = d + "/" + name
        moved += 1
    stats = dict(units=len(pages), pages=sum(len(v) for v in pages.values()), moved=moved, shared=shared)
    return layout, pages, refs, stats


# ---------------------------------------------------------------- Disqus: hozzászólások mentése és beillesztése
DISQUS_API = "https://disqus.com/api/3.0/forums/listPosts.json"


def cmd_disqus(site, outdir, a):
    """A fórum összes (jóváhagyott) hozzászólása a Disqus API-ból -> <adat>/disqus/posts.jsonl (folytatható, kurzorral).
    Kell: nyilvános API-kulcs (--disqus-key vagy DISQUS_KEY), a fórum neve a SITES-ban ('disqus')."""
    import requests
    forum, key = site.get("disqus"), a.disqus_key or os.environ.get("DISQUS_KEY")
    if not forum or not key:
        sys.exit("disqus: a webhelyhez nincs 'disqus' fórum beállítva, vagy hiányzik a --disqus-key / DISQUS_KEY")
    d = os.path.join(outdir, "disqus")
    os.makedirs(d, exist_ok=True)
    final = os.path.join(d, "posts.jsonl")
    refetch = bool(getattr(a, "disqus_refetch", False))     # újralekérés (pl. új mezők: avatar, profil) külön fájlba, a végén cserélünk
    fpost = final + ".new" if refetch else final
    fcur = os.path.join(d, "cursor_new.txt" if refetch else "cursor.txt")
    cursor = open(fcur).read().strip() if os.path.exists(fcur) else ""
    seen = _disqus_ids(fpost)
    n0 = len(seen)
    if cursor:
        print(f"disqus: folytatás a mentett kurzortól; eddig {n0} hozzászólás", flush=True)
    sess, calls, fails, t0 = requests.Session(), 0, 0, time.time()
    with open(fpost, "a", encoding="utf-8") as out:
        while True:
            prm = dict(api_key=key, forum=forum, limit=100, order="asc", related="thread", cursor=cursor)
            try:
                r = sess.get(DISQUS_API, params=prm, timeout=60)
                j = r.json()
            except (requests.RequestException, ValueError) as e:
                fails += 1
                print(f"disqus: hiba ({e}); újra {fails}/8", flush=True)
                if fails >= 8:
                    sys.exit("disqus: túl sok hiba, a haladás a cursor.txt-ben megvan; futtasd újra")
                time.sleep(30 * fails)
                continue
            if r.status_code == 429 or j.get("code") in (13, 14):        # kérés-korlát: várunk
                print("disqus: kérés-korlát, 10 perc várakozás", flush=True)
                time.sleep(600)
                continue
            if j.get("code") != 0:
                fails += 1
                print(f"disqus: API hiba {j.get('code')}: {j.get('response')}", flush=True)
                if fails >= 3:
                    sys.exit("disqus: az API hibát ad (kulcs? fórum neve?)")
                time.sleep(20)
                continue
            fails = 0
            for p in j["response"]:
                if p["id"] in seen or p.get("isDeleted") or p.get("isSpam"):
                    continue
                th = p.get("thread") or {}
                au = p.get("author") or {}
                row = {"id": p["id"], "parent": str(p["parent"]) if p.get("parent") else None,
                       "author": au.get("name") or "Vendég", "createdAt": p.get("createdAt") or "",
                       "au": {"u": au.get("username") or "", "p": "" if au.get("isAnonymous") else (au.get("profileUrl") or ""),
                              "a": (au.get("avatar") or {}).get("permalink") or ""},
                       "message": p.get("message") or "", "likes": p.get("likes") or 0,
                       "thread": {"id": th.get("id"), "link": th.get("link"), "title": th.get("title"),
                                  "identifiers": th.get("identifiers") or []}}
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
                seen.add(p["id"])
            out.flush()
            calls += 1
            cur = j.get("cursor") or {}
            if calls % 10 == 0:
                print(f"  disqus: {len(seen)} hozzászólás ({calls} kérés, {time.time() - t0:.0f} mp)", flush=True)
            if not cur.get("hasNext"):
                break
            cursor = cur["next"]
            open(fcur, "w").write(cursor)
            time.sleep(a.disqus_delay)
    open(fcur, "w").write("")
    if refetch:                                  # a régi fájl tartalék marad (hálózati megosztáson nem írunk át létező fájlt)
        bak = final + ".bak"
        if os.path.exists(bak):
            os.remove(bak)
        if os.path.exists(final):
            os.rename(final, bak)
        os.rename(fpost, final)
        fpost = final
    ths = {json.loads(l)["thread"]["id"] for l in open(fpost, encoding="utf-8") if l.strip()}
    print(f"disqus kész: {len(seen)} hozzászólás ({len(seen) - n0} új), {len(ths)} szálon -> {fpost}", flush=True)
    dq_avatars(outdir)


_WP_REPLY = re.compile(r"^\s*<p>\s*Válaszként erre:\s*<a [^>]*#comment-(\d+)[^>]*>.*?</a>\s*</p>\s*", re.S)
_WP_SKIP = re.compile(r"/(author|tag|category|kategoria|page|feed|forum|hu|oldimg|wp-[a-z-]+)(/|$)|/\d+/?$|[?#]")


def cmd_wpcomments(site, db, store, outdir, a):
    """A WordPress saját (a Disqus alatt rejtett) hozzászólásai a cikkenkénti hozzászólás-RSS-ből (<cikk>/feed/) -> <adat>/wpcomments/posts.jsonl.
    Csak azokra az oldalakra, ahol a mentett oldal hozzászólás-számlálója (#comments) pozitív. Folytatható."""
    import email.utils, datetime
    d = os.path.join(outdir, "wpcomments")
    os.makedirs(d, exist_ok=True)
    fscan, frows, fdone = (os.path.join(d, n) for n in ("scan.json", "posts.jsonl", "done.txt"))
    if os.path.exists(fscan):
        scan = json.load(open(fscan, encoding="utf-8"))
    else:
        # a cikk-/hírarchívum lapozott listái (…/page/N/ és a lista első lapja): a kivonatokon ott a cikk hozzászólás-számlálója
        lst = re.compile(r"/page/\d+/?$")
        rows = [(u, r) for u, r in db.c.execute("select url, path from urls where status='done' and ctype like 'text/html%' and path is not null")
                if up.urlsplit(u).netloc.endswith(site["canon"]) and not up.urlsplit(u).query
                and (lst.search(up.urlsplit(u).path) or up.urlsplit(u).path.strip("/") in ("", "hirek", "cikkek"))
                and not re.search(r"/(forum|hu|wp-[a-z-]+)(/|$)", up.urlsplit(u).path)]
        print(f"wpcomments: {len(rows)} lista-oldal számlálóinak olvasása…", flush=True)
        scan = {}
        for k, (u, rel) in enumerate(rows, 1):
            try:
                t = store.read(rel).decode("utf-8", "replace")
            except Exception:
                continue
            for href, n in re.findall(r'href="([^"#]+)#comments"[^>]*>\s*(\d+)\s*<', t):
                au_ = up.urljoin(u, html_unescape(href))
                if up.urlsplit(au_).netloc.endswith(site["canon"]) and not lst.search(up.urlsplit(au_).path):
                    scan[au_] = max(scan.get(au_, 0), int(n))
            if k % 1000 == 0:
                print(f"  beolvasva {k}/{len(rows)}", flush=True)
        json.dump(scan, open(fscan, "w", encoding="utf-8"))
    done = set()
    if os.path.exists(fdone):
        done = {l.split("\t")[0] for l in open(fdone, encoding="utf-8") if l.strip()}
    seen = set()
    if os.path.exists(frows):
        seen = {(json.loads(l)["url"], json.loads(l)["wp"]) for l in open(frows, encoding="utf-8") if l.strip()}
    todo = sorted(u for u, n in scan.items() if n > 0 and u not in done)
    print(f"wpcomments: {sum(1 for n in scan.values() if n > 0)} oldalon van számláló; letöltendő feed: {len(todo)}", flush=True)
    sess, tot = requests.Session(), 0
    ns = {"dc": "http://purl.org/dc/elements/1.1/", "c": "http://purl.org/rss/1.0/modules/content/"}
    with open(frows, "a", encoding="utf-8") as fo, open(fdone, "a", encoding="utf-8") as fd:
        for k, u in enumerate(todo, 1):
            base, got = u if u.endswith("/") else u + "/", 0
            for pg in range(1, 40):
                r = None
                for tr in range(3):
                    try:
                        r = sess.get(base + "feed/" + ("?paged=%d" % pg if pg > 1 else ""), timeout=60)
                    except requests.RequestException:
                        r = None
                    if r is not None and r.status_code not in (429, 503):
                        break
                    time.sleep(30)
                if r is None or r.status_code != 200:
                    break
                try:
                    items = ET.fromstring(r.content).findall("./channel/item")
                except ET.ParseError:
                    break
                new = 0
                for it in items:
                    m = re.search(r"#comment-(\d+)", it.findtext("link") or "")
                    if not m or (u, int(m.group(1))) in seen:
                        continue
                    cid = int(m.group(1))
                    seen.add((u, cid))
                    body = it.findtext("c:encoded", namespaces=ns) or it.findtext("description") or ""
                    pm = _WP_REPLY.match(body)
                    try:
                        dt = email.utils.parsedate_to_datetime(it.findtext("pubDate")).astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
                    except (TypeError, ValueError):
                        dt = ""
                    fo.write(json.dumps({"wp": cid, "url": u, "author": (it.findtext("dc:creator", namespaces=ns) or "Vendég").strip(),
                                         "createdAt": dt, "message": body[pm.end():] if pm else body, "parent": int(pm.group(1)) if pm else None},
                                        ensure_ascii=False) + "\n")
                    new += 1
                fo.flush()
                got += new
                if not new:
                    break
                time.sleep(getattr(a, "wp_delay", 0.7))
            tot += got
            fd.write("%s\t%d\n" % (u, got))
            fd.flush()
            if k % 50 == 0:
                print(f"  wpcomments: {k}/{len(todo)} feed, {tot} hozzászólás", flush=True)
    print(f"wpcomments kész: {tot} új hozzászólás -> {frows}", flush=True)


def _wp_norm(t):
    return re.sub(r"\W+", " ", BeautifulSoup(t or "", "html.parser").get_text(" ").lower()).strip()


_WP_STAT = {"uj": 0, "dup": 0}


def _merge_wp(site, fwp, by, base, pages):
    """A WordPress-hozzászólások egyesítése a Disqusból jöttekkel: ami szerző+szöveg alapján már megvan, kimarad; a többi új elem
    (azonosító 'wp<N>'); a válasz-kapcsolat a már meglévő (Disqus) megfelelőre mutat."""
    import difflib
    rows = {}
    for l in open(fwp, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            rows.setdefault(norm(site, r["url"], base), []).append(r)
    _WP_STAT.update(uj=0, dup=0)
    for key, lst in rows.items():
        if pages is not None and key not in pages:
            continue
        have = by.setdefault(key, [])
        cache = {id(p): _wp_norm(p["message"]) for p in have}
        wpmap = {}
        for w in sorted(lst, key=lambda x: x["wp"]):
            nw = _wp_norm(w["message"])
            hit = next((p for p in have if cache[id(p)] == nw or (p["author"].strip().lower() == w["author"].lower()
                                                                  and difflib.SequenceMatcher(None, cache[id(p)], nw).ratio() >= 0.85)), None)
            if hit is not None:
                if len(w["author"]) > len(hit["author"]) and w["author"].lower().startswith(hit["author"].strip().lower()):
                    hit["author"] = w["author"]            # a Disqus az importált nevet 20 karakterre vágta; a WP-ben a teljes név van
                wpmap[w["wp"]] = hit["id"]
                _WP_STAT["dup"] += 1
                continue
            par = wpmap.get(w["parent"]) if w["parent"] else None
            if w["parent"] and not par:
                par = "wp%d" % w["parent"]
            p = {"id": "wp%d" % w["wp"], "parent": par, "author": w["author"], "createdAt": w["createdAt"], "message": w["message"], "likes": 0}
            have.append(p)
            cache[id(p)] = nw
            wpmap[w["wp"]] = p["id"]
            _WP_STAT["uj"] += 1


def _dq_avfile(url):
    ext = os.path.splitext(up.urlsplit(url).path)[1].lower()
    return hashlib.sha1(url.encode()).hexdigest()[:16] + (ext if ext in (".jpg", ".jpeg", ".png", ".gif", ".webp") else ".jpg")


def dq_avatars(outdir):
    """A hozzászólók avatarjai -> <adat>/disqus/avatars/<sha1>.<kit> (folytatható: ami megvan, kimarad)."""
    d = os.path.join(outdir, "disqus")
    av = os.path.join(d, "avatars")
    os.makedirs(av, exist_ok=True)
    urls = set()
    for l in open(os.path.join(d, "posts.jsonl"), encoding="utf-8"):
        if l.strip():
            u = (json.loads(l).get("au") or {}).get("a") or ""
            if u:
                urls.add("https:" + u if u.startswith("//") else u)
    todo = [u for u in sorted(urls) if not os.path.exists(os.path.join(av, _dq_avfile(u)))]
    sess = requests.Session()

    def get(u):
        try:
            r = sess.get(u, timeout=30)
            if r.status_code == 200 and r.content and r.headers.get("content-type", "").startswith("image/"):
                tmp = os.path.join(av, _dq_avfile(u) + ".tmp")
                with open(tmp, "wb") as f:
                    f.write(r.content)
                os.rename(tmp, os.path.join(av, _dq_avfile(u)))
                return True
        except requests.RequestException:
            pass
        return False
    with ThreadPoolExecutor(6) as ex:
        ok = sum(ex.map(get, todo))
    print(f"disqus avatar: {len(urls)} különböző; új: {ok}, sikertelen: {len(todo) - ok}", flush=True)


def _disqus_ids(fpost):
    ids = set()
    if os.path.exists(fpost):
        for l in open(fpost, encoding="utf-8"):
            if l.strip():
                try:
                    ids.add(json.loads(l)["id"])
                except (ValueError, KeyError):
                    pass
    return ids


def load_disqus(site, outdir, pages=None, ids=None):
    """-> ({oldal URL: [hozzászólás, ...]}, [(szál hivatkozása, hozzászólás-szám) oldal nélkül]).
    A szálat először a WordPress-azonosító (ids: {azonosító: oldal URL}), majd a hivatkozása (link), végül a slug köti az oldalhoz (a főoldal címe nem számít); ha az nem mentett oldal (a Disqus a régi, gyökérszintű
    címet tárolja), az utolsó útvonal-elem (slug) alapján a cikkek/hírek/galériák közül keresünk."""
    fpost = os.path.join(outdir, "disqus", "posts.jsonl")
    if not site.get("disqus") or not os.path.exists(fpost):
        return {}, []
    base, by, seen, bythread = "https://%s/" % site["canon"], {}, set(), {}
    for l in open(fpost, encoding="utf-8"):
        if not l.strip():
            continue
        p = json.loads(l)
        if p["id"] in seen:
            continue
        seen.add(p["id"])
        bythread.setdefault(p["thread"]["id"], []).append(p)
    slugs = {}
    if pages:
        rank = {"cikkek": 0, "hirek": 1, "galeriak": 2}
        for u in sorted(pages, key=lambda x: (rank.get(up.urlsplit(x).path.strip("/").split("/")[0], 3), x)):
            parts = up.urlsplit(u).path.strip("/").split("/")
            if parts and parts[-1] and not parts[-1].isdigit():
                slugs.setdefault(parts[-1], []).append(u)
    orphans = []
    for tid, ps in bythread.items():
        th = ps[0]["thread"]
        cands = [th.get("link") or ""] + [m.group(0) for i in th.get("identifiers", []) for m in [re.search(r"https?://\S+", i)] if m]
        keys = [k for k in (norm(site, c, base) for c in cands if c) if k and up.urlsplit(k).path.strip("/")]   # a főoldal címe nem illesztés
        key = None
        if ids:                                        # 1. a WordPress-bejegyzés azonosítója (az azonosító elején álló szám) az oldal body osztályából
            for i_ in th.get("identifiers", []):
                m_ = re.match(r"\s*(\d+)\b", i_)
                if m_ and m_.group(1) in ids:
                    key = ids[m_.group(1)]
                    break
        if key is None:                                # 2. a szál hivatkozása, ha az mentett oldal
            key = next((k for k in keys if pages is None or k in pages), None)
        if key is None and slugs:                      # 3. az utolsó útvonal-elem (slug) alapján
            for k in keys:
                last = up.urlsplit(k).path.strip("/").split("/")[-1]
                if last in slugs:
                    key = slugs[last][0]
                    break
        if key:
            by.setdefault(key, []).extend(ps)
        else:
            orphans.append((th.get("link") or (th.get("identifiers") or ["?"])[0], len(ps)))
    fwp = os.path.join(outdir, "wpcomments", "posts.jsonl")
    if os.path.exists(fwp):
        _merge_wp(site, fwp, by, base, pages)
    return by, orphans


_DQ_OK = {"a", "p", "br", "b", "strong", "i", "em", "u", "s", "blockquote", "code", "pre", "ul", "ol", "li", "span"}


def dq_unwrap(h):
    """disq.us/url?url=<kódolt cél>:<aláírás>&cuid=… -> a tényleges cél (a Disqus csak átirányítóként ékelődik be)"""
    m = re.match(r"(?i)\s*https?://disq\.us/url\?(.*)$", h or "")
    if not m:
        return h
    q = up.parse_qs(m.group(1)).get("url")
    if not q:
        return h
    u = re.sub(r":[A-Za-z0-9_-]{16,}$", "", q[0])
    return u if re.match(r"(?i)https?://", u) else h


def _dq_clean(msg):
    soup = BeautifulSoup(msg or "", "html.parser")
    for t in list(soup.find_all(True)):
        if t.decomposed:
            continue
        if t.name in ("script", "style", "iframe", "object", "embed"):
            t.decompose()
        elif t.name not in _DQ_OK:
            t.unwrap()
        else:
            h = dq_unwrap(t.get("href", "")) if t.name == "a" else ""
            t.attrs = {"href": h, "rel": "nofollow noopener"} if h and re.match(r"(?i)\s*(https?:|mailto:)", h) else {}
    return str(soup)


def disqus_block(posts, av=None):
    """av = (az avatar-mappa relatív útja az oldaltól, a ténylegesen meglévő avatar-fájlok halmaza) vagy None"""
    ids = {p["id"] for p in posts}
    kids = {}
    for p in posts:
        kids.setdefault(p["parent"] if p["parent"] in ids else None, []).append(p)

    def render(pid):
        items = []
        for p in sorted(kids.get(pid, []), key=lambda x: (x["createdAt"], x["id"])):
            lk = ' <span class="sa-l">+%d</span>' % p["likes"] if p.get("likes") else ""
            au = p.get("au") or {}
            name = html_escape(p["author"])
            if re.match(r"https://disqus\.com/by/[^/\s\"'<>]+/?$", au.get("p") or ""):
                name = '<a href="%s" rel="nofollow noopener">%s</a>' % (html_escape(au["p"]), name)
            img = ""
            u_ = au.get("a") or ""
            f_ = _dq_avfile("https:" + u_ if u_.startswith("//") else u_) if u_ else ""
            if av and f_ in av[1]:
                img = '<img class="sa-av" src="%s" alt="" width="40" height="40" loading="lazy">' % html_escape(av[0] + "/" + f_)
            items.append('<li class="sa-c">%s<div class="sa-b"><div class="sa-h"><b>%s</b> <span class="sa-d">%s</span>%s</div><div class="sa-m">%s</div></div>%s</li>'
                         % (img, name, html_escape(p["createdAt"].replace("T", " ")[:16]), lk, _dq_clean(p["message"]), render(p["id"])))
        return "<ul>" + "".join(items) + "</ul>" if items else ""
    css = ("<style>.sa-cm ul{list-style:none;margin:0;padding-left:22px}.sa-cm>ul{padding-left:0}.sa-c{margin:10px 0;padding:8px 12px;border-left:3px solid #ddd}"
           ".sa-h{font-size:90%}.sa-d,.sa-l{color:#888}.sa-m{margin-top:4px}"
           ".sa-av{float:left;width:40px;height:40px;border-radius:4px;margin:0 10px 4px 0;object-fit:cover}.sa-b{overflow:hidden}.sa-c>ul{clear:both}</style>")
    return '<section class="sa-cm">%s<h3>Hozzászólások (%d)</h3>%s</section>' % (css, len(posts), render(None))


def disqus_apply(soup, posts, av=None):
    """A Disqus-beágyazás helyére a mentett hozzászólások kerülnek (ha vannak); a betöltő szkriptek mindenképp elmaradnak.
    -> eltávolított/lecserélt elemek száma"""
    n = 0
    for sc in soup.find_all("script"):
        txt = (sc.get("src") or "") + (sc.string or sc.get_text() or "")
        if "disqus" in txt.lower():
            sc.decompose()
            n += 1
    for ns in soup.find_all("noscript"):
        if "disqus" in ns.get_text().lower():
            ns.decompose()
    div = soup.find(id="disqus_thread")
    if div is not None:
        if posts:
            div.clear()
            div.append(BeautifulSoup(disqus_block(posts, av), "html.parser"))
            del div["id"]
        else:
            div.decompose()
        n += 1
    return n


_AD_SCRIPT = re.compile(r"adsbygoogle|googlesyndication|doubleclick|google-analytics|googletagmanager|gtag\(|ga\(\s*['\"]create", re.I)


def strip_ads(soup):
    """A Google-hirdetések (ins.adsbygoogle + a betöltő/követő szkriptek) elhagyása; a hirdetést tartó, ezután üres div is megy.
    -> eltávolított elemek száma"""
    n = 0
    for ins in soup.find_all("ins", class_="adsbygoogle"):
        par = ins.parent
        ins.decompose()
        n += 1
        if par is not None and par.name == "div" and not any(t.strip() for t in par.find_all(string=True) if type(t).__name__ == "NavigableString" and t.parent.name not in ("script", "style")) and not par.find(["img", "a", "iframe", "table", "form", "input"]):
            for sc in par.find_all("script"):               # a div-ben maradt (hirdetést indító) szkript is megy
                sc.decompose()
            if not par.find(True):
                par.decompose()
    for sc in soup.find_all("script"):
        if _AD_SCRIPT.search((sc.get("src") or "") + (sc.string or sc.get_text() or "")):
            sc.decompose()
            n += 1
    return n


def jpeg_size(b):
    """JPEG bájtokból (szélesség, magasság) a SOF jelölőből, vagy None."""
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


def plan_aliases(site, pm):
    """A köztes méretek (normal/middle) helyett az original kerül a kimenetbe, ha az megvan.
    -> {köztes URL: (az eredeti mentett útvonala, az original URL-je)}"""
    sizes = site.get("alias_sizes")
    if not sizes:
        return {}
    rx = re.compile(r"/r/(%s)/(fotozz_\d+\.jpg)$" % "|".join(sizes))
    out = {}
    for u, rel in pm.items():
        m = rx.search(u)
        if m:
            o = u[:m.start()] + "/r/original/" + m.group(2)
            if o in pm:
                out[u] = (rel, o)
    return out


_PH_IMG = re.compile(r"/r/(original|normal|middle|thumbnail)/fotozz_(\d+)\.jpg$")
_PH_PAGE = re.compile(r"/fotot_megmutat\?Foto_ID=(\d+)$")
_PH_FULL = re.compile(r"/teljes_kepet_mutat\?Foto_ID=(\d+)$")
_PH_MID = re.compile(r"/fotot_megmutat\?Foto_ID=(\d+)&meret=k$")

VIEWER_HTML = """<!DOCTYPE html>
<html lang="hu"><head><meta charset="utf-8"><title>Kép</title>
<style>body{margin:0;background:#222;text-align:center}img{display:block;margin:0 auto;cursor:pointer;max-width:100%;max-height:100vh;width:auto;height:auto}</style></head>
<body><img id="i" alt="" title="kattintásra bezárul"><script>
var q = new URLSearchParams(location.search), i = document.getElementById("i"), w = q.get("w");
i.src = q.get("f") || "";
if (w) { i.style.maxWidth = "min(" + w + "px, 100%)"; }
i.onclick = function () { window.close(); setTimeout(function () { if (history.length > 1) history.back(); }, 150); };
</script></body></html>
"""


def photo_layout(site, pm, skip=()):
    """Az ezres tartományonkénti mappában (foto/_178000/) egymás mellett az oldal és a képei:
    178255.html, 178255-original.jpg, 178255-thumb.jpg. -> {mentett útvonal: kimeneti útvonal}"""
    if not site.get("photo_dirs"):
        return {}
    host = re.sub(r"[^\w.\-]", "_", site["canon"])
    out = {}
    for u, rel in pm.items():
        if u in skip:
            continue
        m = _PH_IMG.search(u)
        if m:
            fid = int(m.group(2))
            name = "%d-%s.jpg" % (fid, "thumb" if m.group(1) == "thumbnail" else m.group(1))
        else:
            m = _PH_PAGE.search(u)
            if not m:
                continue
            fid = int(m.group(1))
            name = "%d.html" % fid
        out[rel] = "%s/foto/_%06d/%s" % (host, fid // 1000 * 1000, name)
    return out


_AD_RX = re.compile(r"googletag|adsbygoogle|doubleclick|googlesyndication", re.I)


_MENU_DROP = {"saját fotók", "új vélemények", "új válaszok", "fotók feltöltése"}


def strip_chrome(soup):
    """Az archívumban értelmetlen elemek elhagyása: a 'lépj be' felhívás az értékelések előtt, a bal oldali belépődoboz,
    a jobb oldali Facebook-felhívás és hirdetés. -> {elem: darab}"""
    n = Counter()
    for d in soup.find_all("div", class_="message"):
        if d.find("a", href=re.compile(r"(^|/)belep$")) or "be kell lépnie" in d.get_text():
            d.decompose()
            n["belépésfelhívás"] += 1
    bar = soup.find(id="pnlinkbar")     # a legfelső sáv (MILC rendszerek, fényképezőgép tesztek...)
    if bar is not None:
        bar.decompose()
        n["felső sáv"] += 1
    lb = soup.find(class_="loginbox")
    if lb is not None:
        lb.decompose()
        n["belépődoboz"] += 1
    pw = soup.find("input", attrs={"type": "password"})
    if pw is not None:                  # a doboz: felmegyünk, amíg a szülő már a menüt (Főoldal...) is tartalmazza
        node = pw
        while node.parent is not None and node.parent.name not in ("body", "html", "[document]") \
                and "főoldal" not in node.parent.get_text().lower():
            node = node.parent
        if node is not pw and node.name != "body":
            node.decompose()
            n["belépődoboz"] += 1
    right = soup.find(id="right")
    if right is not None:
        def marked(t):
            h = str(t)
            return "facebook.com" in h or bool(_AD_RX.search(h)) or t.get_text().strip().lower() == "hirdetés"
        cand = [t for t in right.find_all(True) if marked(t)]
        ids = {id(t) for t in cand}
        outer = [t for t in cand if not any(id(a_) in ids for a_ in t.parents if a_ is not right)]   # csak a legkülsők
        for t in outer:
            n["facebook" if "facebook.com" in str(t) else "hirdetés"] += 1
        for t in outer:
            t.decompose()
    for cls, label in (("orderBox", "rendezés"), ("filterBox", "szűrés")):    # a szerver oldali rendezés/szűrés statikusan nem működik
        for box in soup.find_all(class_=cls):
            node = box.find_parent("form") or box
            holder = node.parent
            node.decompose()
            n[label] += 1
            while holder is not None and holder.name in ("td", "tr", "tbody", "table") \
                    and not holder.get_text(strip=True) and not holder.find(["img", "a", "input", "form", "select"]):
                up_ = holder.parent
                holder.decompose()
                holder = up_
    for li in soup.select("#mainMenu li"):                                      # a bal oldali menü olyan pontjai, amelyek archívumban értelmetlenek
        if not li.decomposed and li.get_text(" ", strip=True).casefold() in _MENU_DROP:
            li.decompose()
            n["menüpont"] += 1
    for t in soup.find_all(class_="addthis_toolbox"):                           # megosztás-gombok (AddThis): a doboz egészen
        t.decompose()
        n["megosztás-gomb"] += 1
    for t in soup.find_all(["a", "script", "iframe"]):                          # ami még AddThis-re hivatkozik
        if t.decomposed:
            continue
        if "addthis" in (str(t.get("href") or "") + str(t.get("src") or "") + (t.string or "")):
            t.decompose()
            n["megosztás-gomb"] += 1
    slots = soup.find_all(id=re.compile(r"^div-gpt-ad"))                       # hirdetési helyek bárhol az oldalon
    slot_ids = {id(x) for x in slots}
    scripts = [t for t in soup.find_all("script") if _AD_RX.search(str(t.get("src") or "") + (t.string or ""))
               and not any(id(a_) in slot_ids for a_ in t.parents)]
    for t in slots + scripts:
        n["hirdetés"] += 1
    for t in slots + scripts:
        t.decompose()
    return n


_JUMP_JS = """<script>function ugras(f,stem,total,js){var i=f.querySelector("input.pagenum"),n=parseInt(i&&i.value,10);
if(!(n>=1&&n<=total)){alert("Az oldalszám 1 és "+total+" között lehet.");return false;}
var s=document.createElement("script");s.src=js;
s.onload=function(){var a=window.UGRAS&&window.UGRAS[stem],d=a&&a[n-1];
if(d==null){alert("Ez az oldal nincs a mentésben.");return;}
location.href=new URL((d?d+"/":"")+encodeURI(stem+(n-1)+".html"),s.src).href;};
document.head.appendChild(s);return false;}</script>"""
_PAGE_BASE = re.compile(r"^(.*?(?:fotok_oldal|vel_oldal|felhasznalok_oldal)=)(\d+)\.html$")
_CHK = re.compile(r"chk_lapozo\(this,\s*'\w+',\s*(\d+)\)")


def fix_lists(site, pm, soup, url, orel, jump_rel):
    """Listaoldalak kezelőszervei statikus környezetben: az 'UGRÁS' mező JS-sel az ugras-táblából keresi a célfájlt,
    a kategória/géptípus-választó a mentett oldalra navigál. -> darabszám"""
    done = 0
    here = os.path.dirname(orel)
    for form in soup.find_all("form", onsubmit=_CHK):
        m = _CHK.search(form["onsubmit"])
        stem = None
        for a in form.find_all("a", class_="button"):
            tgt = pm.get(norm(site, a.get("href") or "", url))
            mm = _PAGE_BASE.match(os.path.basename(tgt)) if tgt else None
            if mm:
                stem = mm.group(1)
                break
        if not stem or not jump_rel:
            continue
        js = up.quote(os.path.relpath(jump_rel, here))
        form["onsubmit"] = "return ugras(this,%s,%s,%s)" % (json.dumps(stem), m.group(1), json.dumps(js))
        done += 1
    for sel in soup.find_all("select", attrs={"name": re.compile(r"^(Kategoria_ID|GepTipus_ID)$")}):
        path = "/kategoria_oldala" if sel["name"] == "Kategoria_ID" else "/geptipus_oldala"
        for opt in sel.find_all("option"):
            tgt = pm.get(norm(site, "%s?%s=%s" % (path, sel["name"], opt.get("value", "")), url))
            if tgt:
                opt["value"] = up.quote(os.path.relpath(tgt, here))
            else:
                opt["value"] = ""
                opt["disabled"] = "disabled"
        sel["onchange"] = "if(this.value)location.href=this.value"
        frm = sel.find_parent("form")
        if frm is not None:
            frm.attrs.pop("onsubmit", None)
            for b in frm.find_all("input", attrs={"type": "submit"}):
                b.decompose()
        done += 1
    if done and soup.body is not None and "function ugras" not in str(soup):
        soup.body.append(BeautifulSoup(_JUMP_JS, "html.parser"))
    return done


def add_deleted_to_list(site, pm, soup, url, orel, by_user):
    """A feltöltő képlistájának legutolsó oldalára kerülnek a törölt/rejtett fotói (áthúzott címmel).
    A nevet a lap fejlécéből olvassuk; csak a fotólistás felhasználói oldalakra és csak az utolsó lapra. -> darabszám"""
    if not by_user or "Kategoria_ID=" in url:                 # csak a szűretlen lista (a kategóriaszűrt változatokra nem)
        return 0
    head = soup.find(class_="fPageHeader")
    sub = soup.find(class_="subheader")
    table = soup.find("table", class_="fourPhotosInRow")
    if head is None or table is None or sub is None or "FELTÖLTÖTT KÉPEK" not in sub.get_text():
        return 0
    name = re.sub(r"\s*\([\d,.]+\)\s*$", "", (head.find("span") or head).get_text(" ", strip=True)).strip()
    items = by_user.get(name.lower())
    if not items:
        return 0
    form = soup.find("form", onsubmit=_CHK)
    if form is not None:                                    # nem az utolsó lapon nem tesszük ki
        h = form.find("input", attrs={"type": "hidden", "name": re.compile(r"oldal$")})
        try:
            if int(h["value"]) < int(_CHK.search(form["onsubmit"]).group(1)) - 1:
                return 0
        except (TypeError, ValueError, KeyError):
            pass
    here = os.path.dirname(orel)
    cells = []
    for fid, title in items:
        pg = pm.get(norm(site, "/fotot_megmutat?Foto_ID=%d" % fid, url))
        if not pg:
            continue
        th = pm.get(norm(site, "/r/thumbnail/fotozz_%d.jpg" % fid, url))
        href = up.quote(os.path.relpath(pg, here))
        img = ('<a href="%s"><img class="imageThumb" src="%s" alt=""/></a>' % (href, up.quote(os.path.relpath(th, here)))) if th else ""
        cells.append((img, '<ul class="photoData"><li><strong><a href="%s"><s>%s</s></a></strong></li>'
                           '<li style="color:#c00;font-weight:bold">törölt kép</li></ul>' % (href, _html.escape(title or "(cím nélkül)"))))
    rows = []
    for i in range(0, len(cells), 4):
        part = cells[i:i + 4]
        part += [("", "")] * (4 - len(part))
        pc = ["photoCell photoMiddleCell"] * 3 + ["photoCell"]
        dc = ["dataCell dataMiddleCell"] * 3 + ["dataCell"]
        rows.append("<tr>" + "".join('<td class="%s">%s</td>' % (pc[k], part[k][0]) for k in range(4)) + "</tr>")
        rows.append("<tr>" + "".join('<td class="%s">%s</td>' % (dc[k], part[k][1]) for k in range(4)) + "</tr>")
    if rows:
        table.append(BeautifulSoup("".join(rows), "html.parser"))
    return len(cells)


def html_soup(text):
    """Böngésző-hű HTML-fa (html5lib): a bs4 'html.parser' a rendetlen régi oldalaknál
    (pl. <p> blokkelemekkel) másképp ágyazza a divet, mint a böngésző, és ettől az
    oldalsáv kiesik a sorból. html5lib nélkül visszaesik html.parser-re."""
    try:
        import html5lib  # noqa: F401
        return BeautifulSoup(text, "html5lib")
    except ImportError:
        return BeautifulSoup(text, "html.parser")


def force_utf8(soup):
    """A kimenetet UTF-8-ban írjuk: a (tévesen iso-8859-2-t jelző) meta tagek helyére <meta charset="utf-8"> kerül."""
    for m in soup.find_all("meta"):
        if m.get("charset") is not None or (m.get("http-equiv") or "").lower() == "content-type":
            m.decompose()
    head = soup.find("head")
    tag = soup.new_tag("meta", charset="utf-8")
    if head is not None:
        head.insert(0, tag)
    else:
        soup.insert(0, tag)


_RW = {}


def _rw_html(site, pm, galleries, store, out, url, rel, ctype, unresolved, body=None):
    """Egy HTML/CSS fájl átírása: a belső hivatkozások a mentett fájlok relatív útvonalára mutatnak."""
    orel = _RW["layout"].get(rel, rel)          # kimeneti útvonal (szétosztott mappák); olvasni az eredeti útvonalról olvasunk
    dst = os.path.join(out, orel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)

    dead = set()                                    # a mentésben nem szereplő belső oldalak hivatkozásai

    def fn(raw, kind):
        if raw.strip().startswith("#"):
            return None
        if _RW.get("sib"):
            st_ = sib_target(_RW["sib"], raw, url)
            if st_:                                 # testvér-webhely (pl. ../fotozz.hu/…)
                unresolved["#sib"] += 1
                fr_ = up.urlsplit(raw).fragment
                return up.quote(os.path.relpath(st_, os.path.dirname(orel))) + ("#" + fr_ if fr_ else "")
        u = norm(site, raw, url)
        if not u:
            return None
        vw = _RW.get("viewer")
        mid = False
        if vw and "meret=k" in raw:                 # a norm() eldobja a meret paramétert: a nyers hivatkozásból ismerjük fel
            rq = up.urlsplit(raw)
            mm = re.search(r"Foto_ID=(\d+)", rq.query)
            if mm and rq.path in ("", "fotot_megmutat", "/fotot_megmutat") and _PH_PAGE.search(u):
                mid = True
        vm = (_PH_FULL.search(u) or (_PH_PAGE.search(u) if mid else None)) if vw else None
        if vm:                                      # "EREDETI"/"KÖZEPES": a nézőoldal (JS) jeleníti meg a képet
            fid = int(vm.group(1))
            ot = pm.get(norm(site, "/r/original/fotozz_%d.jpg" % fid, url))
            if ot:
                q = "f=" + up.quote(os.path.relpath(ot, os.path.dirname(vw)), safe="/")
                if mid:
                    q += "&w=640"                          # a közepes méret: 640 képpont széles
                return up.quote(os.path.relpath(vw, os.path.dirname(orel))) + "?" + q
        tgt = pm.get(u)
        if tgt is None:
            if up.urlsplit(u).hostname == site["canon"]:
                pv = _PH_PAGE.search(u)
                ot = pm.get(norm(site, "/r/original/fotozz_%s.jpg" % pv.group(1), url)) if pv and vw else None
                if ot:                              # a fotó oldala hiányzik, de az eredeti képe megvan: a nézegető mutatja
                    return up.quote(os.path.relpath(vw, os.path.dirname(orel))) + "?f=" + up.quote(os.path.relpath(ot, os.path.dirname(vw)), safe="/")
                dead.add(raw)
                if not denied(site, u) and not lang_dropped(site, u):
                    unresolved[u] += 1
            return None
        r = os.path.relpath(tgt, os.path.dirname(orel))
        frag = up.urlsplit(raw).fragment
        return up.quote(r) + ("#" + frag if frag else "")

    if body is None:
        body = store.read(rel)
    if ctype == "text/css":
        data = css_sub(body.decode("utf-8", "replace"), fn).encode("utf-8")
    else:
        soup = html_soup(body if isinstance(body, str) else page_text(body))
        force_utf8(soup)
        if site.get("strip_ads"):
            unresolved["#strip:hirdetés (Google)"] += strip_ads(soup)
        if site.get("disqus"):
            dq_ = _RW.get("disqus", {}).get(url)
            av_ = (up.quote(os.path.relpath("%s/%s/disqus/avatars" % (site["canon"], site.get("ext_dir") or "kulso"), os.path.dirname(orel))), _RW.get("dq_have") or set()) if dq_ else None
            unresolved["#strip:Disqus beágyazás"] += disqus_apply(soup, dq_, av_)
            if dq_:
                unresolved["#strip:oldal statikus hozzászólással"] += 1
        if site.get("strip_chrome"):
            for k_, v_ in strip_chrome(soup).items():
                unresolved["#strip:" + k_] += v_
        if site.get("strip_chrome"):
            unresolved["#strip:lista-kezelő"] += fix_lists(site, pm, soup, url, orel, _RW.get("jump"))
        if _RW.get("viewer"):                       # a window.open-os gombok: a link a címre mutasson, az onClick maradjon el
            for tag in soup.find_all("a", onclick=True):
                m = re.search(r"window\.open\(\s*'([^']*)'", tag.get("onclick") or "")
                if m:
                    tag["href"] = _html.unescape(m.group(1))
                    del tag["onclick"]
                    tag["target"] = "_blank"                # új lap, mint az eredeti felugró ablak
        alias = _RW.get("alias")
        if alias:                                   # a normal méretű kép helyett az original: a HTML a normal méretére szabja
            for img in soup.find_all("img"):
                src = img.get("src")
                u = norm(site, src, url) if src else None
                if u in alias and not (img.get("width") or img.get("height")):
                    try:
                        wh = jpeg_size(store.read(alias[u]))
                    except Exception:
                        wh = None
                    if wh:
                        img["width"], img["height"] = str(wh[0]), str(wh[1])
        walk(soup, fn)
        if dead and (site.get("strip_chrome") or site.get("keep_langs") or site.get("dead_text")):         # a nem létező célú hivatkozás ne mutasson sehova: sima szöveg marad
            for a_ in soup.find_all("a", href=True):
                if a_["href"] in dead:
                    a_.name = "span"
                    for k_ in ("href", "target", "onclick"):
                        a_.attrs.pop(k_, None)
                    a_["title"] = "a hivatkozott oldal nincs a mentésben"
        if site.get("strip_chrome") and _RW.get("by_user"):     # a walk() UTÁN: az itt beírt linkek már kimeneti (relatív) útvonalak
            unresolved["#strip:törölt fotó a feltöltő listáján"] += add_deleted_to_list(site, pm, soup, url, orel, _RW["by_user"])
        if galleries and "[envira-gallery" in str(soup):
            for tg in soup.find_all(True):          # a rácsot csak a törzsszövegbe tesszük; attribútumban (meta leírás), fejlécben, szkriptben a rövidkód egyszerűen elmarad
                for k_, v_ in list(tg.attrs.items()):
                    if isinstance(v_, str) and "[envira-gallery" in v_:
                        tg.attrs[k_] = GAL_RX.sub("", v_).strip()
                if tg.name in ("script", "style", "title", "noscript") and tg.string and "[envira-gallery" in tg.string:
                    tg.string = GAL_RX.sub("", tg.string)
        text = str(soup)
        if galleries and "[envira-gallery" in text:
            def sub(m):
                ids = re.findall(r"\d+", re.sub(r"&#?\w+;", "", m.group(0)))   # az entitások (&#8221;) számjegyei nem azonosítók
                return (gallery_html(site, pm, galleries, ids[-1], orel) if ids else None) or m.group(0)
            text = GAL_RX.sub(sub, text)
        data = text.encode("utf-8")
    with open(dst, "wb") as f:
        f.write(data)


def _rw_init():
    # minden folyamat saját Store-t kap (a megnyitott ZIP-fájlok nem oszthatók meg folyamatok között)
    _RW["store"] = Store(_RW["mirror"], _RW["pack_dir"])


def _rw_chunk(rows):
    unresolved, n = Counter(), 0
    for url, rel, ctype in rows:
        try:
            body = None
            if ctype == "gen":                      # törölt fotó pótoldala
                fid, ph = _RW["gen"][rel]
                body = deleted_page_raw(_RW["site"], fid, ph, _RW["pm"], _RW.get("template"))
                ctype = "text/html"
            _rw_html(_RW["site"], _RW["pm"], _RW["galleries"], _RW["store"], _RW["out"], url, rel, ctype, unresolved, body)
            n += 1
        except Exception as e:                      # egy rossz oldal ne állítsa le az egészet
            unresolved["!hiba %s: %s" % (rel, e)] += 1
    return n, unresolved


def write_urlmap(site, outdir, pm, skip_views, base_):
    """URL -> kimeneti útvonal (a kimenet gyökeréhez képest, a <canon>/… -tal kezdve) a testvér-webhelyek hivatkozásaihoz."""
    m = dict(pm)
    for u in skip_views:                       # az "eredeti kép" oldala helyett az eredeti kép
        mm = _PH_FULL.search(u)
        ot = pm.get(norm(site, "/r/original/fotozz_%s.jpg" % mm.group(1), base_)) if mm else None
        if ot:
            m[u] = ot
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "urlmap.tsv"), "w", encoding="utf-8") as f:
        for u, t in m.items():
            f.write("%s\t%s\n" % (u, t))
    return len(m)


def apply_redirects(st, spm, f):
    """<webhely>/redirects.tsv (régi URL <TAB> mai URL): a régi címek is a mai cím kimeneti útvonalára mutatnak. -> hozzáadott címek száma"""
    n = 0
    if not os.path.exists(f):
        return 0
    for l in open(f, encoding="utf-8"):
        o, _, nw = l.rstrip("\n").partition("\t")
        a_, b_ = norm(st, o), norm(st, nw)
        if not a_ or not b_ or a_ in spm:
            continue
        t = spm.get(b_) or spm.get(b_[:-1] if b_.endswith("/") else b_ + "/")
        if t:
            spm[a_] = t
            n += 1
    return n


def load_siblings(site, outdir):
    """A testvér-webhelyek (mellette tárolt, kész) térképei: [(webhely-beállítás, {url: útvonal})]; csak ami létezik."""
    me = [k for k, v in SITES.items() if v is site or v["canon"] == site["canon"]]
    res = []
    for name, st in SITES.items():
        if name in me or name == "test":
            continue
        f = os.path.join(os.path.dirname(outdir), name, "urlmap.tsv")
        if not os.path.exists(f):
            continue
        spm = {}
        for l in open(f, encoding="utf-8"):
            u, _, t = l.rstrip("\n").partition("\t")
            if t:
                spm[u] = t
        nr = apply_redirects(st, spm, os.path.join(os.path.dirname(outdir), name, "redirects.tsv"))
        res.append((st, spm))
        print(f"testvér-webhely: {st['canon']}: {len(spm)} url a térképen" + (f" (+{nr} átirányított cím)" if nr else ""), flush=True)
    return res


def urlsplit_path_len(u):
    return len(up.urlsplit(u).path)


_SIB_DROP_Q = {"fotok_new_tetel", "ri"}         # csak megjelenítést (darabszám, rendezés) állító paraméterek: nélkülük is ugyanaz az oldal


def sib_lookup(spm, u):
    """A normalizált URL kimeneti útvonala a testvér-térképben: pontos egyezés, záró perjel nélkül/vele, %xx-dekódolt írásmód,
    végül a csak megjelenítést állító lekérdezés-paraméterek nélkül. Nem találat: None."""
    def one(x):
        t = spm.get(x)
        if not t and urlsplit_path_len(x) > 1 and x.endswith("/"):
            t = spm.get(x[:-1])
        elif not t and not x.endswith("/") and "?" not in x:
            t = spm.get(x + "/")
        return t
    cands = [u]
    d = up.unquote(u)
    if d != u:
        cands.append(d)
    sp = up.urlsplit(u)
    if sp.query:
        keep = [kv for kv in sp.query.split("&") if kv.split("=")[0] not in _SIB_DROP_Q]
        if len(keep) != len(sp.query.split("&")):
            q = u.split("?")[0] + ("?" + "&".join(keep) if keep else "")
            cands += [q, up.unquote(q)]
    for c in cands:
        t = one(c)
        if t:
            return t
    ci = _sib_ci(spm).get(up.unquote_plus(u.split("?")[0].split("#")[0]).rstrip("/").lower())      # a felhasználói oldalak (/Név) címe kis-/nagybetűtől független
    return ci


_CI = {}


def _sib_ci(spm):
    """Az egyszegmenses, lekérdezés nélküli címek kisbetűs indexe (id(spm) szerint egyszer építve)."""
    k = id(spm)
    if k not in _CI:
        d = {}
        for u, t in spm.items():
            if "?" in u:
                continue
            sp = up.urlsplit(u)
            if sp.path.strip("/") and "/" not in sp.path.strip("/"):
                d.setdefault(up.unquote_plus(u).rstrip("/").lower(), t)
        _CI[k] = d
    return _CI[k]


def sib_target(sb, raw, base):
    """Ha a hivatkozás egy testvér-webhely mentett fájlját jelöli: annak kimeneti útvonala, különben None."""
    try:
        h = (up.urlsplit(up.urljoin(base, raw.strip()) if base else raw.strip()).hostname or "").lower()
    except ValueError:
        return None
    for st, spm in sb:
        if h in st["hosts"]:
            u = norm(st, raw, base)
            t = sib_lookup(spm, u) if u else None
            if t:
                return t
    return None


def cmd_rewrite(site, db, store, outdir, out=None, jobs=4, keep_sizes=False, limit=0, patch=(), patch_hosts=(), sample_units=(), map_only=False):
    out = out or os.path.join(outdir, "site")
    pm = {u: p for u, p in db.c.execute("SELECT url,path FROM urls WHERE status='done'")}
    galleries = {}                      # galéria-azonosító -> az eredeti (nem átméretezett) képek URL-jei
    for u in pm:
        m = re.search(r"/wp-content/uploads/galleries/(\d+)/[^/]+$", u)
        if m and not THUMB_RX.search(u):
            galleries.setdefault(m.group(1), []).append(u)
    gen = add_deleted_pages(site, outdir, pm) if site.get("ghost_images") else {}
    dropped = {u for u in pm if lang_dropped(site, u)}             # a kimaradó nyelvek oldalai: a rájuk mutató hivatkozás sima felirat lesz
    for u in dropped:
        del pm[u]
    if dropped:
        print(f"kimaradó nyelvi oldal: {len(dropped)} (megmaradó nyelvek: {', '.join(sorted(site['keep_langs']))})", flush=True)
    pm0 = dict(pm)
    alias = {} if keep_sizes else plan_aliases(site, pm)
    alias_src = {u: v[0] for u, v in alias.items()}           # a köztes méret eredeti (mentett) útvonala: ebből olvassuk a méretét
    for u, (rel_, o) in alias.items():
        pm[u] = pm[o]                                          # a hivatkozások az original fájlra mutatnak
    base_ = "https://%s/" % site["canon"]
    skip_views = set()
    if site.get("photo_dirs"):                      # az EREDETI oldalak helyett a nézőoldal: ha az original megvan, az oldal nem kell
        skip_views = {u for u in pm0 if _PH_FULL.search(u) and norm(site, "/r/original/fotozz_%s.jpg" % _PH_FULL.search(u).group(1), base_) in pm0}
    lay1 = photo_layout(site, pm0, skip=set(alias))
    lay_u, unit_pages, unit_refs = {}, {}, {}
    pid_map = {}
    if site.get("article_dirs"):
        store._index()
        html_all = {u for u, ct in db.c.execute("SELECT url,ctype FROM urls WHERE status='done'") if ct in HTML}
        html_urls = [u for u in html_all if u not in dropped]
        t_u = time.time()
        lay_u, unit_pages, unit_refs, ust = plan_units(site, store, pm0, html_urls, html_all, pid_map)
        print(f"egységek (cikk/hír/galéria): {ust['units']} ({ust['pages']} oldal); a mappájukba kerülő fájl: {ust['moved']}; "
              f"több egység által használt (a helyén marad): {ust['shared']}; {time.time() - t_u:.0f} mp", flush=True)
    lay2, schemes = build_layout([p for p in set(pm.values()) if p not in lay1 and p not in lay_u])
    layout = {**lay2, **lay_u, **lay1}
    if site.get("ext_dir"):                      # a külső gépekről mentett fájlok (betűtípus, külső képek) a fő mappa alá: <canon>/<ext_dir>/<gép>/...
        for rel_ in set(pm0.values()):
            top_ = rel_.split("/", 1)[0]
            if top_ != site["canon"] and not top_.startswith("_") and rel_ not in layout:
                layout[rel_] = "%s/%s/%s" % (site["canon"], site["ext_dir"], rel_)
    pm = {u: layout.get(p, p) for u, p in pm.items()}         # a hivatkozások a szétosztott útvonalakra mutatnak
    n_map = write_urlmap(site, outdir, pm, skip_views, base_)
    print(f"url-térkép: {n_map} url -> {os.path.join(outdir, 'urlmap.tsv')}", flush=True)
    if map_only:
        return
    sb = load_siblings(site, outdir)
    view_rel = None
    if site.get("photo_dirs"):
        view_rel = "%s/_kep.html" % re.sub(r"[^\w.\-]", "_", site["canon"])
    rows = db.c.execute("SELECT url,path,ctype FROM urls WHERE status='done'").fetchall()
    html_rows = [r for r in rows if (r[2] in HTML or r[2] == "text/css") and r[0] not in skip_views and r[0] not in dropped]
    asset_rows = [r for r in rows if not (r[2] in HTML or r[2] == "text/css") and r[0] not in alias]
    if sb:                                                   # ami a testvér-webhelyen megvan, azt nem másoljuk ide (oda mutat a hivatkozás)
        n0_ = len(html_rows) + len(asset_rows)
        html_rows = [r for r in html_rows if sib_target(sb, r[0], None) is None]
        asset_rows = [r for r in asset_rows if sib_target(sb, r[0], None) is None]
        print(f"a testvér-webhelyeken megvan, nem másoljuk: {n0_ - len(html_rows) - len(asset_rows)} fájl", flush=True)
    sample_ids = None
    if (limit or sample_units) and site.get("article_dirs"):       # minta: típusonként (hír, cikk, galéria) N egység a fájljaival + az arculat
        by_type = {}
        for k_ in sorted(unit_pages):
            by_type.setdefault(k_.split("/")[0], []).append(k_)
        pick = []
        if sample_units:                          # megadott egységek (URL vagy kulcs, pl. hirek/2016/08/07/slug)
            for su_ in sample_units:
                key_ = up.urlsplit(su_).path.strip("/") if "://" in su_ else su_.strip("/")
                cand_ = [key_] if key_ in unit_pages else sorted(k for k in unit_pages if k.endswith("/" + key_))
                if cand_:
                    pick.append(cand_[0])
                else:
                    print(f"nincs ilyen egység: {su_}", flush=True)
        else:
            for t_, ks in sorted(by_type.items()):
                pick += random.Random(7).sample(ks, min(limit, len(ks)))
        keep_pages = {u_ for k_ in pick for _, u_ in unit_pages[k_]}
        keep_assets = {t_ for k_ in pick for t_ in unit_refs.get(k_, ())}
        html_rows = [r for r in html_rows if r[2] == "text/css" or r[0] in keep_pages]
        theme = set()                       # arculat: csak amit a mintaoldalak (és a CSS-ek) tényleg használnak
        for r in html_rows:
            if r[2] == "text/css" or r[0] in keep_pages:
                try:
                    txt = page_text(store.read(r[1]))
                except (OSError, KeyError):
                    continue
                for raw in page_refs(txt):
                    t_ = norm(site, raw, r[0])
                    if t_:
                        theme.add(t_)
        asset_rows = [r for r in asset_rows if r[0] in keep_assets or (r[0] in theme and "/wp-content/uploads/" not in r[0])]
        for k_ in pick:
            print("minta: %s -> %s/%s/" % (k_, out, os.path.dirname(layout.get(pm0[unit_pages[k_][0][1]], pm0[unit_pages[k_][0][1]]))), flush=True)
    elif limit:                                       # minta: N törölt és N nem törölt fotó oldala, a képeikkel és az oldal külalakjához kellő fájlokkal
        has = lambda path: norm(site, path, base_) in pm0
        live = []
        for r in html_rows:
            m_ = _PH_PAGE.search(r[0])
            if m_ and has("/r/original/fotozz_%s.jpg" % m_.group(1)) and has("/r/normal/fotozz_%s.jpg" % m_.group(1)):
                live.append((r, int(m_.group(1))))
        live = random.Random(7).sample(live, min(limit, len(live)))

        def rank(it):
            fid, ph = it[1]
            return (has("/r/original/fotozz_%d.jpg" % fid), has("/r/thumbnail/fotozz_%d.jpg" % fid),
                    bool(ph.get("uploaders")), any(o["reply"] for o in ph["opinions"]), any(o["point"] for o in ph["opinions"]),
                    len(ph["opinions"]))
        gen = dict(sorted(gen.items(), key=rank, reverse=True)[:limit])
        sample_ids = {str(fid) for fid, _ in gen.values()} | {str(fid) for _, fid in live}
        html_rows = [r for r in html_rows if r[2] == "text/css"] + [r for r, _ in live]
        asset_rows = [r for r in asset_rows if "/r/" not in r[0] or "/r/felhasznalok/" in r[0]
                      or (re.search(r"fotozz_(\d+)\.jpg", r[0]) or [0, None])[1] in sample_ids]
        for rel_, (fid_, ph_) in gen.items():
            print("minta (törölt): %d (%s) -> %s/foto/_%06d/%d.html" % (fid_, ph_["title"], out, fid_ // 1000 * 1000, fid_), flush=True)
        for _, fid_ in live:
            print("minta (nem törölt): %d -> %s/foto/_%06d/%d.html" % (fid_, out, fid_ // 1000 * 1000, fid_), flush=True)
    if patch or patch_hosts:          # javítás: csak a megadott zip(ek)ben lévő (utólag letöltött) fájlok és az őket hivatkozó oldalak
        newp = set()
        for z_ in patch:
            with zipfile.ZipFile(os.path.join(store.pack_dir, z_)) as zf_:
                newp.update(zf_.namelist())
        new_urls = {u for u, p_ in pm0.items() if p_ in newp}
        pages_ = set(new_urls)
        for h_ in patch_hosts:                   # az adott gép (pl. tar.hu) bármilyen állapotú URL-jeit hivatkozó oldalak is újra íródnak
            for (ref_,) in db.c.execute("SELECT DISTINCT referrer FROM urls WHERE referrer IS NOT NULL AND url LIKE ?", ("%" + h_ + "%",)):
                pages_.add(ref_)
        for (ref_,) in db.c.execute("SELECT referrer FROM urls WHERE referrer IS NOT NULL AND url IN (%s)" % ",".join("?" * len(new_urls)), list(new_urls)) if new_urls else ():
            pages_.add(ref_)
        for k_, refs_ in unit_refs.items():
            if refs_ & new_urls:
                pages_.update(u_ for _, u_ in unit_pages.get(k_, ()))
        html_rows = [r for r in html_rows if r[0] in pages_ and r[2] != "text/css"]
        asset_rows = [r for r in asset_rows if r[0] in new_urls]
        print(f"javítás: {len(new_urls)} új fájl; az őket hivatkozó/érintett oldal: {len(html_rows)}", flush=True)
    gen_rows = [(norm(site, "/fotot_megmutat?Foto_ID=%d" % fid, base_), rel, "gen") for rel, (fid, ph) in gen.items()]
    if not (patch or patch_hosts):      # javításkor a pótoldalak (törölt fotók) már készen vannak: nem írjuk újra
        html_rows += gen_rows
    del rows
    store._index()                      # a szálak előtt építjük fel (nem szálbiztos)
    print(f"átírandó HTML/CSS: {len(html_rows)}; kicsomagolandó fájl: {len(asset_rows)}; pótoldal: {len(gen)}; "
          f"kihagyott köztes méret (az original helyettesíti): {len(alias)}; folyamat: {jobs}", flush=True)

    def put_asset(row):
        dst = os.path.join(out, layout.get(row[1], row[1]))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not os.path.exists(dst):
            try:
                store.extract(row[1], dst)
            except (OSError, KeyError, zipfile.BadZipFile) as e:   # egy hibás fájl ne állítsa le az egész átírást
                bad_assets.append((row[0], row[1], repr(e)))

    bad_assets = []
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "_layout.json"), "w", encoding="utf-8") as f:
        json.dump(schemes, f, ensure_ascii=False, indent=1, sort_keys=True)
    if schemes:
        big = Counter(os.path.dirname(v) for v in layout.values())
        print(f"szétosztott mappa: {len(schemes)} (_layout.json); új mappa: {len(big)}; a legnagyobb: {max(big.values())} fájl", flush=True)
    template = None
    if gen:                                         # egy valódi mentett fotóoldal adja a törölt fotók oldalainak külalakját
        for (u_,) in db.c.execute("SELECT path FROM urls WHERE status='done' AND url LIKE '%/fotot_megmutat?Foto_ID=%' LIMIT 50"):
            try:
                t_ = page_text(store.read(u_))
            except (OSError, KeyError):
                continue
            if 'id="center-content"' in t_:
                template = t_
                break
        print("pótoldalak külalakja: %s" % ("valódi fotóoldal alapján" if template else "egyszerű sablon (nincs valódi fotóoldal)"), flush=True)
    jump_rel = None
    if site.get("strip_chrome"):                    # lapozott listák: oldalszám -> mappa (az UGRÁS mezőhöz)
        fam = {}
        for _, rel_, ct_ in html_rows:
            mm = _PAGE_BASE.match(os.path.basename(rel_)) if ct_ != "gen" else None
            if mm:
                o_ = layout.get(rel_, rel_)
                sub = os.path.relpath(os.path.dirname(o_), os.path.dirname(rel_))
                arr = fam.setdefault(mm.group(1), [])
                k = int(mm.group(2))
                arr.extend([None] * (k + 1 - len(arr)))
                arr[k] = "" if sub == "." else sub
        jump_rel = "%s/_ugras.js" % re.sub(r"[^\w.\-]", "_", site["canon"])
        os.makedirs(os.path.dirname(os.path.join(out, jump_rel)), exist_ok=True)
        with open(os.path.join(out, jump_rel), "w", encoding="utf-8") as f:
            f.write("window.UGRAS=" + json.dumps(fam, ensure_ascii=False, separators=(",", ":")) + ";\n")
        print(f"ugrás-tábla: {len(fam)} lista, {sum(len(v) for v in fam.values())} oldal", flush=True)
    if view_rel:
        os.makedirs(os.path.dirname(os.path.join(out, view_rel)), exist_ok=True)
        with open(os.path.join(out, view_rel), "w", encoding="utf-8") as f:
            f.write(VIEWER_HTML)
    t0 = time.time()
    by_user = {}
    for rel_, (fid_, ph_) in gen.items():
        for nm in ph_.get("uploaders") or []:
            by_user.setdefault(nm.lower(), []).append((fid_, ph_.get("title")))
    for v_ in by_user.values():
        v_.sort(key=lambda x: -x[0])
    id_to_url = {}
    for k_, lst_ in unit_pages.items():                  # bejegyzés-azonosító -> az egység első oldala
        for n_, u_ in sorted(lst_):
            if n_ == 1 and u_ in pid_map:
                id_to_url.setdefault(pid_map[u_], u_)
    dq_data, dq_orph = load_disqus(site, outdir, html_all if site.get("article_dirs") else None, id_to_url)
    if dq_data or dq_orph:
        print(f"disqus: {sum(len(v) for v in dq_data.values())} hozzászólás, {len(dq_data)} oldalhoz; oldal nélkül: {len(dq_orph)} szál, "
              f"{sum(n for _, n in dq_orph)} hozzászólás (lista: disqus/oldal_nelkul.txt)", flush=True)
        with open(os.path.join(outdir, "disqus", "oldal_nelkul.txt"), "w", encoding="utf-8") as f_:
            for l_, n_ in sorted(dq_orph, key=lambda x: -x[1]):
                f_.write("%d\t%s\n" % (n_, l_))
        if _WP_STAT["uj"] or _WP_STAT["dup"]:
            print(f"wp-hozzászólás: {_WP_STAT['uj']} új (a Disqusban nem volt meg), {_WP_STAT['dup']} már megvolt", flush=True)
    dq_have = set()
    av_src = os.path.join(outdir, "disqus", "avatars")
    if dq_data and os.path.isdir(av_src):            # a használt avatarok a <canon>/kulso/disqus/avatars alá
        av_dst = os.path.join(out, site["canon"], site.get("ext_dir") or "kulso", "disqus", "avatars")
        os.makedirs(av_dst, exist_ok=True)
        for ps_ in dq_data.values():
            for p_ in ps_:
                u_ = (p_.get("au") or {}).get("a") or ""
                f_ = _dq_avfile("https:" + u_ if u_.startswith("//") else u_) if u_ else ""
                if f_ and f_ not in dq_have and os.path.exists(os.path.join(av_src, f_)):
                    shutil.copyfile(os.path.join(av_src, f_), os.path.join(av_dst, f_))
                    dq_have.add(f_)
        print(f"disqus avatar: {len(dq_have)} fájl -> {av_dst}", flush=True)
    _RW.update(sib=sb, dq_have=dq_have, by_user=by_user, site=site, pm=pm, layout=layout, alias=alias_src, gen=gen, template=template, viewer=view_rel, jump=jump_rel, galleries=galleries, out=out, mirror=store.mirror, pack_dir=store.pack_dir, disqus=dq_data)
    chunks = [html_rows[i:i + 100] for i in range(0, len(html_rows), 100)]
    pool = None
    if jobs > 1 and len(chunks) > 1:        # a folyamatokat a szálak indítása ELŐTT hozzuk létre (szálak mellett a fork nem biztonságos)
        import multiprocessing as mp
        pool = mp.get_context("fork").Pool(jobs, initializer=_rw_init)
    unresolved, n = Counter(), 0
    try:
        with ThreadPoolExecutor(8) as ex:
            asset_f = ex.submit(lambda: list(ex.map(put_asset, asset_rows)))   # a képek szálakon, a HTML közben folyamatokon
            if pool:
                for k, (c, un) in enumerate(pool.imap_unordered(_rw_chunk, chunks), 1):
                    n += c
                    unresolved.update(un)
                    if k % 50 == 0:
                        print(f"  átírva {n}/{len(html_rows)} ({n / max(time.time() - t0, 1):.1f} fájl/mp)", flush=True)
            else:
                _rw_init()
                for ch in chunks:
                    c, un = _rw_chunk(ch)
                    n += c
                    unresolved.update(un)
            asset_f.result()
    finally:
        if pool:
            pool.close()
            pool.join()
    if bad_assets:
        with open(os.path.join(out, "_nem_irhato.txt"), "w", encoding="utf-8") as f:
            for u_, r_, e_ in bad_assets:
                f.write("%s\t%s\t%s\n" % (u_, r_, e_))
        print("nem kiírható fájl: %d (lista: _nem_irhato.txt)" % len(bad_assets), flush=True)
    nsib = unresolved.pop("#sib", 0)
    if nsib:
        print(f"testvér-webhelyre átírt hivatkozás: {nsib}", flush=True)
    stripped = {k[7:]: unresolved.pop(k) for k in [k for k in unresolved if k.startswith("#strip:")]}
    if stripped:
        print("elhagyott elem (oldalak száma): " + ", ".join("%s: %d" % kv for kv in sorted(stripped.items())), flush=True)
    errs = [k for k in unresolved if k.startswith("!hiba")]
    with open(os.path.join(out if limit else outdir, "unresolved_javitas.txt" if patch else "unresolved.txt"), "w", encoding="utf-8") as f:
        for u, k in unresolved.most_common():
            f.write(f"{k}\t{u}\n")
    print(f"átírt fájl: {n}; kicsomagolt: {len(asset_rows)}; hibás oldal: {len(errs)}; "
          f"fel nem oldott belső hivatkozás: {len(unresolved) - len(errs)} (lásd unresolved.txt)")
    print("kimenet:", out)


def wait_for_lock(outdir, poll=60):
    """A külső csomagoló (tools/pack_loose.py) packing.lock fájlt tart; amíg friss, ehhez az oldalhoz nem nyúlunk."""
    lock, shown = os.path.join(outdir, "packing.lock"), False
    while os.path.exists(lock) and time.time() - os.path.getmtime(lock) < 1800:
        if not shown:
            print(f"{outdir}: külső csomagolás fut (packing.lock), várok...", flush=True)
            shown = True
        time.sleep(poll)


def raise_nofile():
    """Sok csomagfájl van nyitva egyszerre; a macOS alapértelmezett 256-os korlátja kevés."""
    try:
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        want = 10240 if hard == resource.RLIM_INFINITY else min(hard, 10240)
        if soft == resource.RLIM_INFINITY or soft < want:
            resource.setrlimit(resource.RLIMIT_NOFILE, (want, hard))
    except (ImportError, ValueError, OSError):
        pass


def main():
    raise_nofile()
    ap = argparse.ArgumentParser()
    ap.add_argument("site", choices=SITES)
    ap.add_argument("cmd", choices=["discover", "crawl", "stats", "verify", "rewrite", "retry", "sample", "enum", "ghost", "deleted", "flush", "attachments", "big", "prune", "disqus", "wpcomments"])
    ap.add_argument("--data", default="data")
    ap.add_argument("--state", default=None,
                    help="az SQLite állapotfájl helye (hálózati megosztáson nem megbízható, helyi lemezre tedd)")
    ap.add_argument("--stage", default=None,
                    help="helyi (SSD) gyűjtőmappa: a letöltések ide kerülnek, és adagokban mennek át a --data alá")
    ap.add_argument("--flush-mb", type=float, default=1024, help="ekkora gyűjtött méretnél indul az átvitel")
    ap.add_argument("--flush-min", type=float, default=30, help="ennyi percenként mindenképp átvisz")
    ap.add_argument("--flush-jobs", type=int, default=4, help="párhuzamos fájlmásolások száma az átvitelnél")
    ap.add_argument("--pack", action="store_true",
                    help="a fájlokat ~1 GB-os ZIP-csomagokba rakja a --data/<oldal>/packs alá (kevés, nagy fájl a megosztáson)")
    ap.add_argument("--site-out", default=None, help="rewrite: ide írja a kész fát (csomagolt módban kötelező)")
    ap.add_argument("--patch-packs", nargs="+", default=[], help="rewrite: csak a megadott zip(ek)ben lévő fájlokat és az őket hivatkozó oldalakat írja (utólagos pótlás), pl. 000349.zip")
    ap.add_argument("--patch-hosts", nargs="+", default=[], help="rewrite (javítás): az ilyen gépre (pl. tar.hu) hivatkozó oldalak újraírása")
    ap.add_argument("--disqus-key", default="", help="disqus: nyilvános API-kulcs (vagy DISQUS_KEY környezeti változó)")
    ap.add_argument("--disqus-refetch", action="store_true", help="disqus: az összes hozzászólás újralekérése (új mezőkhöz); a régi fájl posts.jsonl.bak lesz")
    ap.add_argument("--wp-delay", type=float, default=0.7, help="wpcomments: várakozás két feed-kérés között (mp)")
    ap.add_argument("--disqus-delay", type=float, default=4.0, help="disqus: várakozás két kérés között (mp); az API óránként ~1000 kérést enged")
    ap.add_argument("--sample-unit", nargs="+", default=[], help="rewrite: csak a megadott egység(ek) (cikk/hír/galéria URL-je vagy kulcsa) a --site-out mappába, mintának")
    ap.add_argument("--map-only", action="store_true", help="rewrite: csak az url-térképet (urlmap.tsv) írja ki a testvér-webhelyek hivatkozásaihoz, átírás nélkül")
    ap.add_argument("--rewrite-jobs", type=int, default=4, help="rewrite: párhuzamos folyamatok száma a HTML átírásához")
    ap.add_argument("--keep-sizes", action="store_true",
                    help="rewrite: a köztes képméreteket (normal/middle) is kicsomagolja, nem az original helyettesíti őket")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--rps", type=float, default=3.0, help="kérés/másodperc összesen")
    ap.add_argument("--limit", type=int, default=0, help="rewrite: csak ennyi törölt fotó oldalát írja ki (minta); más parancsoknál: mintaméret")
    ap.add_argument("--stop-after", type=int, default=3000, help="attachments: ennyi egymás utáni üres azonosító után megáll")
    ap.add_argument("--max-mb", type=float, default=None,
                    help="ennél nagyobb fájlt nem tölt le, csak listába teszi (alap: az oldal beállítása; 0 = nincs korlát)")
    ap.add_argument("--yes", action="store_true", help="prune: végrehajtja a törlést (különben csak szimulál)")
    ap.add_argument("--big", action="store_true", help="crawl: a méretkorlát miatt kihagyott fájlok letöltése (korlát nélkül)")
    ap.add_argument("--min-id", type=int, default=0, help="attachments: ettől az azonosítótól indul (alapból a legkisebb galériaoldalé)")
    ap.add_argument("--max-id", type=int, default=0, help="attachments: becsült legnagyobb azonosító (különben az API-ból)")
    a = ap.parse_args()
    site = SITES[a.site]
    if site.get("wayback"):
        _WB["ts"], _WB["hosts"] = site["wayback"], set(site["hosts"])
    outdir = os.path.join(a.data, a.site)
    mirror = os.path.join(outdir, "mirror")
    os.makedirs(mirror, exist_ok=True)
    statedir = os.path.join(a.state or a.data, a.site)
    os.makedirs(statedir, exist_ok=True)
    db = DB(os.path.join(statedir, "state.sqlite"))
    packdir = os.path.join(outdir, "packs")
    wait_for_lock(outdir)
    store = Store(mirror, packdir)
    stager, wroot = None, mirror
    if a.stage:
        wroot = os.path.join(a.stage, a.site)
        os.makedirs(wroot, exist_ok=True)
        stager = Stager(wroot, mirror, a.flush_mb, a.flush_min, a.flush_jobs,
                        pack_dir=packdir if a.pack else None)
    if stager and a.cmd in ("rewrite", "flush", "prune"):
        stager.flush()
    {"discover": lambda: cmd_discover(site, db, outdir, a),
     "flush": lambda: None,
     "disqus": lambda: cmd_disqus(site, outdir, a),
     "wpcomments": lambda: cmd_wpcomments(site, db, store, outdir, a),
     "crawl": lambda: cmd_crawl(site, db, wroot, a, stager),
     "stats": lambda: cmd_stats(site, db, a),
     "verify": lambda: cmd_verify(site, db, a),
     "retry": lambda: cmd_retry(site, db, a),
     "sample": lambda: cmd_sample(site, db, wroot, a),
     "enum": lambda: cmd_enum(site, db, a),
     "ghost": lambda: cmd_ghost(site, db, wroot, a),
     "deleted": lambda: cmd_deleted(site, db, store, outdir, a),
     "attachments": lambda: cmd_attachments(site, db, a, store),
     "big": lambda: cmd_big(site, db, outdir, a),
     "prune": lambda: cmd_prune(site, db, store, mirror, packdir, a),
     "rewrite": lambda: (print("csomagolt mód: a fa kibontásához add meg a --site-out mappát")
                         if a.pack and not a.site_out and not a.map_only else cmd_rewrite(site, db, store, outdir, a.site_out, a.rewrite_jobs, a.keep_sizes, a.limit or (1 if a.sample_unit else 0), a.patch_packs, a.patch_hosts, a.sample_unit, a.map_only))}[a.cmd]()


if __name__ == "__main__":
    main()
