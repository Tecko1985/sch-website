"""„Aktuelle Spiele“ auf der Startseite (index.html, Abschnitt sch-matches).

Zwei Aufgaben:
1. Von Hand:  python3 werkzeuge/spiele.py
   Holt Ergebnisse und kommende Spiele von FuPa und baut die Spielkarten der drei Reiter
   (Männer, 2. Mannschaft, Nachwuchs) neu, mit Stand von heute. Links auf eigene Spielberichte bleiben.
2. Beim Seitenbau (werkzeuge/beitraege.py): verlinke_berichte() gibt der Karte, zu der ein
   Spielbericht aus der Redaktion gehört, Ergebnis und Link „Zum Spielbericht“.
"""
import datetime
import html
import json
import os
import re
import sys
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLUB = "1-sc-1911-heiligenstadt"


def saison(heute=None):
    """Saison-Kürzel wie bei FuPa („2026-27“), Saisonwechsel am 1. Juli (Bugjagd 16.11.2026 H2-4)."""
    h = heute or datetime.date.today()
    j = h.year if h.month >= 7 else h.year - 1
    return f"{j}-{str(j + 1)[2:]}"


SAISON = saison()
LOGO = '<img src="assets/logo.png" alt="" width="827" height="945">'

# Reiter -> FuPa-Mannschaften (Kürzel im FuPa-Teamnamen), Anzahl gespielter / kommender Karten
REITER = {
    "sch-fixtures-men": {"teams": ["m1"], "zurueck": 3, "vor": 3},
    "sch-fixtures-reserve": {"teams": ["m2"], "zurueck": 3, "vor": 3},
    "sch-fixtures-youth": {"teams": ["u19-1", "u17-1", "u17-2", "u15-1", "u13-1", "u12-2", "u11-2"], "zurueck": 5, "vor": 5},
}
# Nachwuchs: Bezeichnung auf der Karte (wie auf der Termine-Seite) und ob es eine zweite Mannschaft ist.
# FuPa „u12-2“ ist auf fussball.de die zweite D-Jugend („U13 II“).
JUGEND = {"u19-1": ("U19", False), "u17-1": ("U17", False), "u17-2": ("U16", True), "u15-1": ("U15", False),
          "u13-1": ("U13", False), "u12-2": ("U13 II", True), "u11-2": ("U11 II", True)}
VORSILBEN = {"fc", "sv", "tsv", "fsv", "sg", "bsv", "jfc", "jsg", "spvgg", "sc", "vfb", "vfl", "ssv", "jfv", "1.", "e.v."}


# ---------------------------------------------------------------- Karten
def wettbewerb(name):
    n = name or ""
    if "pokal" in n.lower():
        return "Thüringenpokal"
    if "KOL" in n or "Kreisoberliga" in n:
        return "Kreisoberliga"
    if "Talente" in n:
        return "Talenteliga"
    if re.search(r"\bKL\b|Kreisliga", n):
        return "Kreisliga"
    if re.search(r"Verbandsliga|\bVL\b|Thüringenliga", n):
        return "Verbandsliga"
    return n


def kuerzel(name, bekannt):
    if name in bekannt:
        return bekannt[name]
    worte = [w for w in re.split(r"[\s/\-]+", name) if w and w.lower() not in VORSILBEN and not w.isdigit()]
    if len(worte) >= 3:
        k = "".join(w[0] for w in worte[:3])
    elif len(worte) == 2:
        k = worte[0][0] + worte[1][:2]
    else:
        k = (worte[0] if worte else name)[:3]
    return k.upper()


def zeit(iso):
    d = datetime.datetime.fromisoformat(iso)
    return d.strftime("%d.%m.%Y | %H:%M Uhr")


def team_html(name, ist_sch, kurz, wappen=None):
    e = html.escape(name)
    if ist_sch:
        return f'<span class="sch-matchteam">{LOGO}<b>SCH</b><span class="sch-teamname">{e}</span></span>'
    if wappen:
        return (f'<span class="sch-matchteam"><img src="{html.escape(wappen)}" alt="" width="200" height="200">'
                f'<b>{html.escape(kurz)}</b><span class="sch-teamname">{e}</span></span>')
    return (f'<span class="sch-matchteam"><span class="sch-teammark" aria-hidden="true">{html.escape(kurz)}</span>'
            f'<b>{html.escape(kurz)}</b><span class="sch-teamname">{e}</span></span>')


def karte(sp, bekannt):
    """sp: dict mit kickoff, meta, heim, gast, heim_sch, tore (h, g) oder None, href, bericht"""
    if sp.get("turnier"):
        return turnier_karte(sp)
    # data-spiel = FuPa-Spiel: daran hängt live.js während des Spiels den Live-Stand und den Ticker-Link
    spiel_attr = f' data-spiel="{html.escape(sp["slug"])}"' if sp.get("slug") else ""
    if sp["tore"]:
        h, g = sp["tore"]
        eigene, fremde = (h, g) if sp["heim_sch"] else (g, h)
        art, wort = ("sch-win", "Sieg") if eigene > fremde else ("sch-loss", "Niederlage") if eigene < fremde else ("sch-draw", "Remis")
        kopf = f'<a class="sch-game sch-finished {art}" href="{html.escape(sp["href"])}"{spiel_attr}><span class="sch-outcome">{wort}</span>'
        stand = f"{h} : {g}"
        link = "Zum Spielbericht" if sp.get("bericht") else "Zur Spielübersicht"
    else:
        kopf = f'<a class="sch-game sch-upcoming" href="{html.escape(sp["href"])}"{spiel_attr}>'
        stand = "–"
        link = "Zum Spielbericht" if sp.get("bericht") else "Zum Spiel"
    heim = team_html(sp["heim"], sp["heim_sch"], kuerzel(sp["heim"], bekannt), sp.get("wappen"))
    gast = team_html(sp["gast"], not sp["heim_sch"], kuerzel(sp["gast"], bekannt), sp.get("wappen"))
    return (f'{kopf}<span class="sch-matchmeta">{html.escape(sp["meta"])}</span>'
            f'<time datetime="{sp["kickoff"]}">{zeit(sp["kickoff"])}</time>'
            f'<span class="sch-gamepair">{heim}<strong class="sch-result">{stand}</strong>{gast}</span>'
            f'<span class="sch-matchlink">{link} <span aria-hidden="true">→</span></span></a>')


POKAL_SVG = ('<svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="2" '
             'stroke-linecap="round" stroke-linejoin="round"><path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0z'
             'M7 6H4a3 3 0 0 0 3 4M17 6h3a3 3 0 0 1-3 4"/></svg>')


def kurzer_ort(ort):
    """„Halle, Salza-Halle Bad Langensalza, Hannoversche Str. 1, 99947 Bad Langensalza“ -> „Salza-Halle Bad Langensalza“."""
    teile = [x.strip() for x in ort.split(",") if x.strip()]
    if len(teile) >= 2 and teile[0] in ("Halle", "Rasenplatz", "Kunstrasenplatz", "Hartplatz", "Kleinfeld"):
        teile = teile[1:]
    if not teile:
        return ""
    name = teile[0]
    stadt = re.sub(r"^\d{5}\s+", "", teile[-1]) if len(teile) > 1 else ""
    if stadt and stadt.split("/")[0].split()[0] not in name:
        name += f", {stadt}"
    return name


def turnier_karte(sp):
    """Nachwuchsturnier (Hallenturnier, Futsal-Spieltag) als eine Karte: Name, Ort, erstes Spiel."""
    e = html.escape
    ort = kurzer_ort(sp["ort"])
    return (f'<a class="sch-game sch-upcoming sch-turnier" href="{e(sp["href"])}">'
            f'<span class="sch-matchmeta">{e(sp["meta"])}</span>'
            f'<time datetime="{sp["kickoff"]}">{e(sp.get("laeuft") or "") or zeit(sp["kickoff"])}</time>'
            f'<span class="sch-gamepair">{team_html(sp["sch_name"], True, "SCH")}<strong class="sch-result">–</strong>'
            f'<span class="sch-matchteam"><span class="sch-teammark sch-pokalmark" aria-hidden="true">{POKAL_SVG}</span>'
            f'<b>Turnier</b><span class="sch-teamname">{e(sp["name"])}</span></span></span>'
            + (f'<span class="sch-turnierort">{e(ort)}</span>' if ort else "")
            + f'<span class="sch-matchlink">Zum Turnier <span aria-hidden="true">→</span></span></a>')


TERMINSEITE = os.path.join(REPO, "seiten", "termine.html")
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]


def kickoff_iso(datum, uhr):
    import zoneinfo
    d = datetime.datetime.fromisoformat(f"{datum}T{uhr}:00").replace(tzinfo=zoneinfo.ZoneInfo("Europe/Berlin"))
    return d.isoformat()


def nachwuchs_termine(heute, pfad=TERMINSEITE):
    """Kommende Nachwuchsspiele von der Termine-Seite (Grundlage fussball.de, mit Freundschafts-, Pokal- und
    Futsalspielen; Turniere schon zu einem Eintrag zusammengefasst). Abgesetzte Spiele fehlen."""
    if not os.path.exists(pfad):
        return []
    t = open(pfad, encoding="utf-8").read()
    aus = []
    for tag, inhalt in re.findall(r'<section class="tm-tag" aria-label="([^"]*)">(.*?)</section>', t, re.S):
        m = re.match(r"\w+, (\d+)\. (\w+) (\d{4})", tag)
        if not m or m.group(2) not in MONATE:
            continue
        datum = f"{m.group(3)}-{MONATE.index(m.group(2)) + 1:02d}-{int(m.group(1)):02d}"
        if datum < heute:
            continue
        for klasse, li in re.findall(r'<li class="tm-spiel ([^"]*)">(.*?)</li>', inhalt, re.S):
            k = klasse.split()
            if "nachwuchs" not in k or "abgesetzt" in k:
                continue
            uhr = re.search(r'<span class="tm-zeit">(\d{2}:\d{2})</span>', li)
            team = re.search(r'<span class="tm-team"><b>([^<]*)</b><small>([^<]*)</small>', li)
            namen = re.findall(r"<span>([^<]*)</span>", re.search(r'<span class="tm-gegner">(.*?)</span></span>', li).group(1) + "</span>")
            ort = re.search(r'<small class="tm-platz">([^<]*)</small>', li)
            link = re.search(r'<a href="([^"]*)"', li)
            if not team or not (uhr or "turnier" in k):  # ein laufendes mehrtägiges Turnier steht ohne Uhrzeit da
                continue
            u = html.unescape
            aus.append({"datum": datum, "zeit": uhr.group(1) if uhr else "", "label": u(team.group(1)), "wettbewerb": u(team.group(2)),
                        "namen": [u(n) for n in namen], "ort": u(ort.group(1)) if ort else "",
                        "link": u(link.group(1)) if link else "", "turnier": "turnier" in k})
    return aus


def nachwuchs_kommend(termine, fupa_kommend, anzahl):
    """Die nächsten Nachwuchsspiele für die Startseite. Spiele, die FuPa auch kennt (gleicher Tag, gleiche
    Uhrzeit, gleicher Gegner), behalten die FuPa-Karte (Wappen, Live-Stand, eigene Spielinfo-Seite)."""
    karten = []
    for r in termine[:anzahl]:
        zweite = r["label"].endswith(" II")
        sch_name = "1. SC Heiligenstadt" + (" II" if zweite else "")
        kickoff = kickoff_iso(r["datum"], r["zeit"] or "00:00")
        if r["turnier"]:
            karten.append({"turnier": True, "kickoff": kickoff, "meta": f'{r["label"]} · {r["namen"][0] if r["namen"] else "Turnier"}',
                           "name": r["namen"][0] if r["namen"] else "Turnier", "ort": r["ort"],
                           "href": r["link"] if r["link"].startswith("http") else "seiten/" + r["link"],
                           "laeuft": "" if r["zeit"] else r["wettbewerb"].replace("Turnier", "läuft", 1),
                           "sch_name": sch_name, "slug": ""})
            continue
        heim, gast = (r["namen"] + ["", ""])[:2]
        heim_sch = "Heiligenstadt" in heim and "SC 1911" in heim
        gegner = gast if heim_sch else heim
        passend = [k for k in fupa_kommend if k["kickoff"][:16] == kickoff[:16]
                   and (_worte(gegner) & (_worte(k["gast"]) | _worte(k["heim"])))]
        if passend:
            k = dict(passend[0])
            k["meta"] = f'{r["label"]} · {k["meta"].split(" · ", 1)[-1]}'
            karten.append(k)
            continue
        if heim_sch:
            heim = sch_name
        else:
            gast = sch_name
        wappen = NAMEN.get(gegner)
        karten.append({"kickoff": kickoff, "meta": f'{r["label"]} · {r["wettbewerb"]}', "heim": heim, "gast": gast,
                       "heim_sch": heim_sch, "tore": None, "href": r["link"] or "seiten/termine.html", "bericht": False,
                       "slug": "", "wappen": f"{WAPPEN_ORDNER}/{wappen}" if wappen else None})
    return karten


# ---------------------------------------------------------------- FuPa
def hole(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (SCH-Webseite)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


WAPPEN_ORDNER = "assets/wappen"


WAPPEN_NAMEN = os.path.join(REPO, WAPPEN_ORDNER, "wappen.json")  # Vereinsname -> Datei, für die Spielbericht-Seiten
NAMEN = {}


def merke_namen(team, datei):
    for n in (teamname(team), (team.get("club") or {}).get("name"), (team.get("name") or {}).get("middle") if isinstance(team.get("name"), dict) else None):
        if n and "heiligenstadt" not in n.lower():
            NAMEN[n] = datei


def lade_wappen(team):
    """Vereinswappen des Gegners von FuPa als PNG (200 x 200) nach assets/wappen/<verein>.png; gibt den Pfad zurück."""
    verein = (team.get("club") or {}).get("slug") or team.get("clubSlug") or ""
    bild = ((team.get("image") or (team.get("club") or {}).get("image") or {}).get("path") or "")
    if not re.match(r"^[a-z0-9-]+$", verein) or not bild.startswith("https://image.fupa.net/"):
        return None
    pfad = f"{WAPPEN_ORDNER}/{verein}.png"
    ziel = os.path.join(REPO, pfad)
    if not os.path.exists(ziel):
        try:
            req = urllib.request.Request(bild.rstrip("/") + "/200x200.png", headers={"User-Agent": "Mozilla/5.0 (SCH-Webseite)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                daten = r.read()
        except Exception:
            return None
        if not daten.startswith(b"\x89PNG"):
            return None
        os.makedirs(os.path.dirname(ziel), exist_ok=True)
        open(ziel, "wb").write(daten)
    merke_namen(team, os.path.basename(pfad))
    return pfad


def teamname(t):
    if (t.get("slug") or "").startswith(f"{CLUB}-m2-"):
        return "1. SC 1911 Heiligenstadt II"  # zweite Mannschaft überall mit vollem Namen
    n = t.get("name")
    return (n.get("full") or n.get("middle")) if isinstance(n, dict) else n


def spiele_von_fupa():
    """Liste aller Spiele (gespielt und kommend) der Mannschaften aus REITER."""
    alle = {}
    teams = [t for r in REITER.values() for t in r["teams"]]
    for t in teams:
        try:
            daten = json.loads(hole(f"https://api.fupa.net/v1/teams/{CLUB}-{t}-{SAISON}/matches?flavor=past&limit=10"))
        except Exception as fehler:  # einzelne Mannschaft ohne Daten: weiter
            print(f"  {t}: keine Ergebnisse ({fehler})", file=sys.stderr)
            continue
        for m in daten if isinstance(daten, list) else []:
            alle[m["slug"]] = m
    # Kommende Spiele aller Mannschaften stehen auf der Vereinsseite (im eingebetteten Seitenzustand)
    seite = hole(f"https://www.fupa.net/club/{CLUB}/matches")
    for skript in re.findall(r"<script[^>]*>(.*?)</script>", seite, re.S):
        if '"kickoff"' not in skript:
            continue
        zustand = json.loads(skript[skript.find("{"):skript.rfind("}") + 1])
        stapel = [zustand]
        while stapel:
            o = stapel.pop()
            if isinstance(o, dict):
                if o.get("kickoff") and o.get("homeTeam") and o.get("awayTeam") and o.get("slug"):
                    alle.setdefault(o["slug"], o)
                else:
                    stapel.extend(o.values())
            elif isinstance(o, list):
                stapel.extend(o)
    return list(alle.values())


def sch_team(m):
    for seite in ("homeTeam", "awayTeam"):
        slug = m[seite].get("slug") or ""
        if slug.startswith(CLUB + "-"):
            # Saison-Anhängsel („-2026-27“) unabhängig von der laufenden Saison abschneiden
            return seite, re.sub(r"-\d{4}-\d{2}$", "", slug[len(CLUB) + 1:])
    return None, None


# ---------------------------------------------------------------- Spielberichte auf der Vereinsseite
VEREINSSEITE = "https://www.sc1911-heiligenstadt.de"
KEIN_BERICHT = re.compile(r"matchday|alle unsere spiele|save the date|einladung|vorschau|vorbericht", re.I)


def berichte_vereinsseite(ab):
    """Beiträge der Vereinsseite seit `ab` (JJJJ-MM-TT): Liste (datum, link, text). Leer, wenn nicht erreichbar."""
    try:
        roh = json.loads(hole(f"{VEREINSSEITE}/wp-json/wp/v2/posts?after={ab}T00:00:00&per_page=100&_fields=date,link,title,content"))
    except Exception as fehler:
        print(f"  Vereinsseite nicht erreichbar ({fehler})", file=sys.stderr)
        return []
    aus = []
    for p in roh if isinstance(roh, list) else []:
        titel = html.unescape(re.sub(r"<[^>]+>", " ", (p.get("title") or {}).get("rendered", "")))
        if KEIN_BERICHT.search(titel) or not str(p.get("link", "")).startswith(VEREINSSEITE + "/"):
            continue
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", (p.get("content") or {}).get("rendered", ""))))
        # Schon übernommener Beitrag: auf die eigene Seite zeigen statt aufs WordPress
        # (das verschwindet beim Umzug, siehe UMZUG.md)
        slug = p["link"].rstrip("/").rsplit("/", 1)[-1]
        eigen = f"seiten/beitrag-{slug}.html"
        aus.append((p["date"][:10], eigen if os.path.isfile(os.path.join(REPO, eigen)) else p["link"], text))
    return aus


def finde_bericht(berichte, kickoff, gegner, tore):
    """Bericht am Spieltag oder bis 2 Tage danach, der den Gegner nennt und das Ergebnis enthält."""
    tag = datetime.date.fromisoformat(kickoff[:10])
    woerter = [w for w in re.split(r"[\s/\-]+", gegner) if len(w) > 3 and w.lower() not in VORSILBEN and not w.isdigit()]
    h, g = tore
    for datum, link, text in berichte:
        abstand = (datetime.date.fromisoformat(datum) - tag).days
        if 0 <= abstand <= 2 and any(w in text for w in woerter) and (f"{h}:{g}" in text or f"{g}:{h}" in text):
            return link
    return None


# ---------------------------------------------------------------- Startseite neu bauen
def bekannte_kuerzel(block):
    return {html.unescape(n): k for k, n in re.findall(
        r'<b>([^<]+)</b><span class="sch-teamname">([^<]+)</span>', block) if k != "SCH"}


def bekannte_links(block):
    """Bisherige Spielbericht-Links: FuPa-Spiel (data-spiel) -> href (nur eigene Seiten, nicht FuPa).
    Schlüssel ist das Spiel selbst, nicht das Datum: sonst bekäme ein anderes Spiel am selben Tag (Turnier,
    2. Mannschaft, Nachwuchs) den fremden Link. Turnier- und Termine-Seiten sind nie Spielberichte."""
    aus = {}
    for klasse, h, slug in re.findall(
            r'<a class="(sch-game[^"]*)" href="((?!https?:)[^"]+|https://www\.sc1911-heiligenstadt\.de/[^"]+)" data-spiel="([^"]+)"',
            block):
        if "sch-turnier" in klasse or not ist_bericht_link(h):
            continue
        aus[slug] = h
    return aus


def ist_bericht_link(h):
    """Darf dieser Link an einer Spielkarte als Spielbericht/Spielseite stehen? Turnier- und Terminseiten nie."""
    return "/turnier-" not in h and not h.startswith("turnier-") and "termine.html" not in h


def baue_reiter(spiele, reiter_id, regel, bekannt, links, heute, berichte=()):
    karten_daten = []
    for m in spiele:
        seite, team = sch_team(m)
        if team not in regel["teams"]:
            continue
        gespielt = m.get("homeGoal") is not None and m.get("awayGoal") is not None
        if not gespielt and m["kickoff"][:10] < heute:
            continue  # abgesagt oder ohne Ergebnis
        meta = wettbewerb((m.get("competition") or {}).get("middleName") or (m.get("competition") or {}).get("name"))
        heim, gast = teamname(m["homeTeam"]), teamname(m["awayTeam"])
        sch_name = "1. SC Heiligenstadt"
        if team == "m2" or JUGEND.get(team, ("", False))[1]:
            sch_name += " II"
        if team in JUGEND:
            meta = f"{JUGEND[team][0]} · {meta}"
        if seite == "homeTeam":
            heim = sch_name
        else:
            gast = sch_name
        eigener = links.get(m["slug"]) if reiter_id != "sch-fixtures-youth" else None
        if eigener and eigener.startswith("http") and gespielt:
            eigener = None  # Link der Vereinsseite unten neu prüfen (eigener Redaktionsbericht hat Vorrang)
        if not eigener and gespielt and reiter_id != "sch-fixtures-youth":
            gegner_name = teamname(m["awayTeam"] if seite == "homeTeam" else m["homeTeam"])
            eigener = finde_bericht(berichte, m["kickoff"], gegner_name, (m["homeGoal"], m["awayGoal"])) \
                or links.get(m["slug"])
        if eigener and not ist_bericht_link(eigener):
            eigener = None  # letzte Sicherung: nie einen Turnier- oder Terminlink an ein Ligaspiel hängen
        gegner_team = m["awayTeam"] if seite == "homeTeam" else m["homeTeam"]
        karten_daten.append({
            "kickoff": m["kickoff"], "meta": meta, "heim": heim, "gast": gast, "heim_sch": seite == "homeTeam",
            "tore": (m["homeGoal"], m["awayGoal"]) if gespielt else None,
            "href": eigener or f"https://www.fupa.net/match/{m['slug']}", "bericht": bool(eigener),
            "gegner_team": gegner_team, "slug": m["slug"]})
    karten_daten.sort(key=lambda k: (k["kickoff"], k["slug"]))  # feste Reihenfolge bei gleicher Anstoßzeit
    fertig = [k for k in karten_daten if k["tore"]][-regel["zurueck"]:]
    kommend = [k for k in karten_daten if not k["tore"]][:regel["vor"]]
    for k in fertig + kommend:  # Wappen nur für Karten, die auch angezeigt werden
        k["wappen"] = lade_wappen(k["gegner_team"])
    if reiter_id == "sch-fixtures-youth":
        # Kommende Spiele wie auf der Termine-Seite (fussball.de): FuPa kennt beim Nachwuchs weder
        # Freundschafts-, Pokal- noch Futsal- und Hallenspiele
        termine = nachwuchs_termine(heute)
        if termine:
            alle_kommend = [k for k in karten_daten if not k["tore"]]
            for k in alle_kommend:
                if "wappen" not in k:
                    k["wappen"] = lade_wappen(k["gegner_team"])
            kommend = nachwuchs_kommend(termine, alle_kommend, regel["vor"])
    return fertig + kommend, max(0, len(fertig) - 1)


def aktualisiere_startseite(pfad=None):
    pfad = pfad or os.path.join(REPO, "index.html")
    t = open(pfad, encoding="utf-8").read()
    s = t.find('<section class="sch-matches"')
    e = t.find("</section>", s)
    block = t[s:e]
    bekannt, links = bekannte_kuerzel(block), bekannte_links(block)
    spiele = spiele_von_fupa()
    heute = datetime.date.today().isoformat()
    # FuPa-Störung (z. B. Abfragegrenze): ohne ein einziges kommendes Spiel lieber nichts ändern, als die
    # angekündigten Spiele von der Startseite zu nehmen (der regelmäßige Abgleich versucht es später erneut)
    if not any(m["kickoff"][:10] >= heute and m.get("homeGoal") is None for m in spiele):
        sys.exit("FuPa lieferte keine kommenden Spiele – Spielkarten bleiben, wie sie sind.")
    # Wappen aller Gegner der Saison sammeln (auch für Spielberichte, deren Spiel nicht mehr auf einer Karte steht)
    if os.path.exists(WAPPEN_NAMEN):
        NAMEN.update(json.load(open(WAPPEN_NAMEN, encoding="utf-8")))
    for m in spiele:
        seite, team = sch_team(m)
        if seite:
            lade_wappen(m["awayTeam"] if seite == "homeTeam" else m["homeTeam"])
    os.makedirs(os.path.dirname(WAPPEN_NAMEN), exist_ok=True)
    json.dump(dict(sorted(NAMEN.items())), open(WAPPEN_NAMEN, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    neu = block
    erstes = min((m["kickoff"][:10] for m in spiele), default=heute)
    berichte = berichte_vereinsseite((datetime.date.fromisoformat(erstes) - datetime.timedelta(days=1)).isoformat())
    for reiter_id, regel in REITER.items():
        karten, start = baue_reiter(spiele, reiter_id, regel, bekannt, links, heute, berichte)
        if not karten:
            print(f"  {reiter_id}: keine Spiele gefunden, bleibt wie es ist", file=sys.stderr)
            continue
        a = neu.find(f'id="{reiter_id}"')
        spur = neu.find('<div class="sch-gametrack"', a)
        ende = neu.find("</div>", spur)
        neu = (neu[:spur] + f'<div class="sch-gametrack" data-initial="{start}">' + "".join(karte(k, bekannt) for k in karten)
               + neu[ende:])
        print(f"  {reiter_id}: {len(karten)} Karten")
    stand = datetime.date.today().strftime("%d.%m.%Y")
    neu = re.sub(r"Stand: \d{2}\.\d{2}\.\d{4}", f"Stand: {stand}", neu)
    open(pfad, "w", encoding="utf-8").write(t[:s] + neu + t[e:])


# ---------------------------------------------------------------- Beim Seitenbau: Spielberichte verlinken
def _worte(name):
    return {w for w in re.split(r"[\s/\-.]+", (name or "").lower()) if len(w) > 3 and w not in VORSILBEN and w != "heiligenstadt"}


def verlinke_berichte(t, beitraege):
    """Karte zum Spielbericht finden (gleiche Mannschaft, gleicher Tag, gleicher Gegner) und Ergebnis + Link setzen."""
    from spielvorschau import TERMINE_TEAMS  # erst hier: spielvorschau lädt selbst spiele
    berichte = [d for d in beitraege if d.get("rubrik") == "Spielbericht" and (d.get("spiel") or {}).get("gegner")]
    berichte.sort(key=lambda d: (d["datum"], d.get("zeit") or ""))  # neuester gewinnt
    for d in berichte:
        sp = d["spiel"]
        gegner = _worte(sp["gegner"])
        if sp.get("spieldatum"):
            tage = {sp["spieldatum"]}
        else:  # ohne Spieltag: Spiel gegen diesen Gegner bis 10 Tage vor dem Bericht
            bis = datetime.date.fromisoformat(d["datum"])
            tage = {(bis - datetime.timedelta(days=i)).isoformat() for i in range(11)}

        def ersetze(m):
            karte_alt = m.group(0)
            datum = re.search(r'datetime="(\d{4}-\d{2}-\d{2})', karte_alt)
            if not datum or datum.group(1) not in tage:
                return karte_alt
            # Mannschaft aus der Redaktion (ohne Angabe: 1. Mannschaft) muss zur Karte passen
            team = (sp.get("mannschaft") or "m1") + "-"
            kennung = re.search(r'data-spiel="([^"]+)"', karte_alt)
            if kennung:
                if f"heiligenstadt-{team}" not in kennung.group(1):
                    return karte_alt
            else:  # Nachwuchsspiel von fussball.de ohne FuPa-Kennung: die Mannschaft steht vorn auf der Karte („U13 · Testspiel“)
                kopf = re.search(r'<span class="sch-matchmeta">([^<]*)', karte_alt)
                if not kopf or team not in TERMINE_TEAMS.get(html.unescape(kopf.group(1)).split(" · ")[0], []):
                    return karte_alt
            namen = re.findall(r'<span class="sch-teamname">([^<]+)</span>', karte_alt)
            if not any(_worte(html.unescape(n)) & gegner for n in namen):
                return karte_alt
            k = re.sub(r'href="[^"]*"', f'href="seiten/{d["seite"]}"', karte_alt, count=1)
            k = re.sub(r'<span class="sch-matchlink">[^<]*', '<span class="sch-matchlink">Zum Spielbericht ', k, count=1)
            es, eg = sp.get("end_sch"), sp.get("end_geg")
            if str(es).isdigit() and str(eg).isdigit():
                es, eg = int(es), int(eg)
                heim_sch = sp.get("ort_art", "heim") != "auswaerts"
                h, g = (es, eg) if heim_sch else (eg, es)
                art, wort = ("sch-win", "Sieg") if es > eg else ("sch-loss", "Niederlage") if es < eg else ("sch-draw", "Remis")
                k = re.sub(r'class="sch-game[^"]*"', f'class="sch-game sch-finished {art}"', k, count=1)
                k = re.sub(r'<span class="sch-outcome">[^<]*</span>', "", k)
                k = k.replace(">", f'><span class="sch-outcome">{wort}</span>', 1)
                k = re.sub(r'<strong class="sch-result">[^<]*</strong>', f'<strong class="sch-result">{h} : {g}</strong>', k)
            return k

        t = re.sub(r'<a class="sch-game[^"]*" href="[^"]*"[^>]*>.*?</a>', ersetze, t, flags=re.S)
    return t


if __name__ == "__main__":
    aktualisiere_startseite()
