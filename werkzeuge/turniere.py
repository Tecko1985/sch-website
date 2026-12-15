"""Eigene Turnierseiten (seiten/turnier-JJJJ-MM-TT-<mannschaft>.html) mit dem ganzen Turnierplan.

Wird von werkzeuge/termine.py aufgerufen, für jedes Turnier, das dort zu einem Eintrag zusammengefasst ist.
Quelle ist fussball.de:
1. Unser erstes Turnierspiel nennt den Spieltag der Staffel (alle Spiele des Turniers, aber Uhrzeiten und
   Ergebnisse in einer Schutzschrift).
2. Die Spielpläne der beteiligten Mannschaften nennen die Uhrzeiten lesbar; die Ergebnisse stehen dort in
   derselben Schutzschrift, deren Zeichen sich über die Glyphennamen der Schrift zurückübersetzen lassen.
Klappt etwas nicht, zeigt die Seite wenigstens unsere eigenen Spiele.
"""
import datetime
import html
import re
import struct
import urllib.request

FB = "https://www.fussball.de"
TAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
# Macintosh-Standardnamen der TrueType-post-Tabelle: Index 3 = Leerzeichen … 95 = „~“ (ASCII 32–126)
_SCHRIFTEN = {}


def hole(url, roh=False):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (SCH-Webseite)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = r.read()
    return d if roh else d.decode("utf-8", errors="replace")


def _zeichen_der_schrift(daten):
    """TrueType-Schrift -> {Codepunkt: Zeichen} über cmap (Format 4) und post (Format 2, Standardnamen)."""
    n = struct.unpack(">H", daten[4:6])[0]
    tab = {}
    for i in range(n):
        tag, _, off, ln = struct.unpack(">4sIII", daten[12 + 16 * i:28 + 16 * i])
        tab[tag.decode("latin-1")] = (off, ln)
    o, ln = tab["post"]
    if struct.unpack(">I", daten[o:o + 4])[0] != 0x20000:
        return {}
    ng = struct.unpack(">H", daten[o + 32:o + 34])[0]
    namen = struct.unpack(f">{ng}H", daten[o + 34:o + 34 + 2 * ng])
    o, _ = tab["cmap"]
    aus = {}
    for i in range(struct.unpack(">H", daten[o + 2:o + 4])[0]):
        _, _, off = struct.unpack(">HHI", daten[o + 4 + 8 * i:o + 12 + 8 * i])
        s = o + off
        if struct.unpack(">H", daten[s:s + 2])[0] != 4:
            continue
        seg2 = struct.unpack(">H", daten[s + 6:s + 8])[0]
        seg = seg2 // 2
        enden = struct.unpack(f">{seg}H", daten[s + 14:s + 14 + seg2])
        starts = struct.unpack(f">{seg}H", daten[s + 16 + seg2:s + 16 + 2 * seg2])
        deltas = struct.unpack(f">{seg}h", daten[s + 16 + 2 * seg2:s + 16 + 3 * seg2])
        ro = s + 16 + 3 * seg2
        ros = struct.unpack(f">{seg}H", daten[ro:ro + seg2])
        for k in range(seg):
            for c in range(starts[k], enden[k] + 1):
                if c == 0xFFFF:
                    continue
                if ros[k] == 0:
                    g = (c + deltas[k]) & 0xFFFF
                else:
                    a = ro + 2 * k + ros[k] + 2 * (c - starts[k])
                    g = struct.unpack(">H", daten[a:a + 2])[0]
                    g = (g + deltas[k]) & 0xFFFF if g else 0
                if g < len(namen) and 3 <= namen[g] <= 95:
                    aus[c] = chr(namen[g] + 29)
    return aus


def entschluessle(text, kennung):
    if kennung not in _SCHRIFTEN:
        try:
            _SCHRIFTEN[kennung] = _zeichen_der_schrift(
                hole(f"{FB}/export.fontface/-/format/ttf/id/{kennung}/type/font", roh=True))
        except Exception:
            _SCHRIFTEN[kennung] = {}
    karte = _SCHRIFTEN[kennung]
    text = html.unescape(re.sub(r"<[^>]+>", "", text))  # z. B. Haken „bestätigt“ hinter dem Ergebnis
    return "".join(karte.get(ord(c), c) for c in text).strip()


def _sauber(s):
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def spieltag_url(spiel_url):
    m = re.search(r'https://www\.fussball\.de/spieltag/[^"\'\s]+/-/spieldatum/\d{4}-\d{2}-\d{2}/staffel/[A-Z0-9-]+',
                  hole(spiel_url))
    return m.group(0) if m else None


def mannschaften(spieltag):
    return list(dict.fromkeys(re.findall(r"/team-id/([A-Z0-9]{20,})", hole(spieltag))))


def spiele_der_mannschaft(team_id, datum):
    """Spiele einer Mannschaft an einem Tag: Uhrzeit, Wettbewerb, Heim, Gast, Ergebnis, Spiel-Link, Ort."""
    t = hole(f"{FB}/ajax.team.matchplan/-/mime-type/HTML/mode/PAGE/team-id/{team_id}/show-venues/true/max/100"
             f"/offset/0/datum-von/{datum}/datum-bis/{datum}")
    aus = []
    for teil in re.split(r'<tr class="row-headline visible-small">', t)[1:]:
        kopf = re.search(r'<td colspan="6">\s*\w+, (\d{2})\.(\d{2})\.(\d{4}) - (\d{2}:\d{2}) Uhr \| ([^<]+?)\s*</td>', teil)
        vereine = re.findall(r'<div class="club-name">\s*(.*?)\s*</div>', teil, re.S)
        spiel = re.search(r'href="(https://www\.fussball\.de/spiel/[^"]+)"', teil)
        if not kopf or len(vereine) < 2 or not spiel:
            continue
        links = re.search(r'<span data-obfuscation="([^"]+)" class="score-left">(.*?)</span>', teil)
        rechts = re.search(r'<span data-obfuscation="([^"]+)" class="score-right">(.*?)</span>', teil)
        tore = None
        if links and rechts:
            h, g = entschluessle(links.group(2), links.group(1)), entschluessle(rechts.group(2), rechts.group(1))
            if h.isdigit() and g.isdigit():
                tore = (int(h), int(g))
        ort = re.search(r'<tr class="[^"]*row-venue[^"]*">\s*<td></td>\s*<td colspan="3">\s*(.*?)\s*</td>', teil, re.S)
        aus.append({"zeit": kopf.group(4), "wettbewerb": _sauber(kopf.group(5)), "heim": _sauber(vereine[0]),
                    "gast": _sauber(vereine[1]), "tore": tore, "spiel": spiel.group(1),
                    "ort": _sauber(ort.group(1)) if ort else ""})
    return aus


def turnierplan(z):
    """Alle Spiele des Turniers (z: zusammengefasster Eintrag aus termine.py mit z["spiele"] = unsere Spiele)."""
    eigene = z.get("spiele") or [z]
    erstes = next((s["spiel"] for s in eigene if s.get("spiel")), "")
    if not erstes:
        return None
    st = spieltag_url(erstes)
    if not st:
        return None
    plan = {}
    for team in mannschaften(st):
        for s in spiele_der_mannschaft(team, z["datum"]):
            if s["ort"] and _sauber(s["ort"]) != _sauber(z["ort"]):
                continue
            plan[re.sub(r".*/spiel/", "", s["spiel"])] = s
    if not plan:
        return None
    return sorted(plan.values(), key=lambda s: (s["zeit"], s["heim"]))


def eigene_spiele(z):
    return [{"zeit": s["zeit"], "wettbewerb": s["wettbewerb"], "heim": s["heim"], "gast": s["gast"], "tore": None,
             "spiel": s.get("spiel", ""), "ort": s["ort"]} for s in (z.get("spiele") or [z])]


def dateiname(z):
    kurz = re.sub(r"[^a-z0-9]+", "-", z["label"].lower()).strip("-")
    return f"turnier-{z['datum']}-{kurz}.html"


def ist_sch(name):
    return ("Heiligenstadt" in name and "SC 1911" in name) or name.startswith("1. SCH ")


def seite(vorlage, z, plan, vollstaendig, extra=""):
    """Turnierseite im Rahmen der Termine-Seite (Menü, Kopfbild, Fußzeile)."""
    e = lambda s: html.escape(s, quote=True)
    d = datetime.date.fromisoformat(z["datum"])
    tag = f"{TAGE[d.weekday()]}, {d.day}. {MONATE[d.month - 1]} {d.year}"
    if z.get("bis") and z["bis"] != z["datum"]:  # mehrtägiges Turnier
        b = datetime.date.fromisoformat(z["bis"])
        tag = f"{d.day}. {MONATE[d.month - 1]} bis {TAGE[b.weekday()]}, {b.day}. {MONATE[b.month - 1]} {b.year}"
        tag = f"{TAGE[d.weekday()]}, " + tag
    titel = f'{z["label"]} · {z["wettbewerb"]}'
    liste = _liste(plan)
    import zoneinfo
    stand = datetime.datetime.now(zoneinfo.ZoneInfo("Europe/Berlin")).strftime("%d.%m.%Y, %H:%M Uhr")
    beginn = min(plan, key=lambda s: (s.get("datum") or "", s["zeit"]))["zeit"] if plan else z["zeit"]
    wann = f"Beginn {beginn} Uhr" + (f" · unser erstes Spiel {z['zeit']} Uhr" if beginn != z["zeit"] else "")
    if z.get("spielzeit"):
        wann += f" · Spielzeit {z['spielzeit']} Minuten"
    hinweis = "" if vollstaendig else "Der vollständige Turnierplan folgt, hier stehen vorerst unsere Spiele. "
    hervor = "Unsere Spiele sind hervorgehoben. " if plan else ""
    kopf = f'<p class="tm-turnierkopf"><strong>{e(tag)}</strong> · {wann}<br>{e(z["ort"])}</p>'
    if z.get("logo"):  # Logo des Namensgebers (inhalte/turniere.json, Feld "logo")
        bild = z["logo"]
        kopf = (f'<div class="tm-kopfzeile">{kopf}<img class="tm-logo" src="../{e(bild["datei"])}" alt="{e(bild["alt"])}" '
                f'width="{bild["breite"]}" height="{bild["hoehe"]}"></div>')
    inhalt = (f'<article class="sp-inhalt">\n{kopf}\n<p>{hinweis}{hervor}Stand: {stand}. '
              f'<a href="termine.html">Alle Termine</a> · <a href="spiele.html">Alle Spiele</a></p>\n' + extra
              + f'<section class="tm-tag" aria-label="Turnierplan"><h2><span>Turnierplan</span> {e(z["label"])}</h2>'
              + liste + "</section>\n</article>")
    return _rahmen(vorlage, inhalt, titel, f"Turnierplan {titel} am {tag}: alle Spiele und Ergebnisse.", dateiname(z))


def _liste(plan):
    """Spielliste (ul.tm-liste) eines Turniers; unsere Spiele hervorgehoben, Ergebnisse sobald eingetragen."""
    e = lambda s: html.escape(s, quote=True)
    zeilen = []
    for s in plan:
        wir = ist_sch(s["heim"]) or ist_sch(s["gast"])
        if s.get("tore"):
            marke = f'<em class="tm-marke{"" if wir else " aus"}">{s["tore"][0]} : {s["tore"][1]}</em>'
        else:
            marke = '<em class="tm-marke turnier">Unser Spiel</em>' if wir else ""
        link = (f'<a href="{e(s["spiel"])}">Zum Spiel<span class="tm-sr"> {e(s["heim"])} gegen {e(s["gast"])}</span></a>'
                if s.get("spiel") else "")
        nr = f' data-nr="{s["nr"]}"' if s.get("nr") else ""  # für assets/turnier-live.js
        zeilen.append(
            f'<li class="tm-spiel{" heim" if wir else ""}"{nr}><span class="tm-zeit">{s["zeit"]}</span>'
            f'<span class="tm-team"><b>{"SCH" if wir else "&nbsp;"}</b><small>{e(s.get("wettbewerb") or "")}</small></span>'
            f'<span class="tm-paar"><span class="tm-gegner"><span>{e(s["heim"])}</span><i aria-hidden="true">:</i>'
            f'<span>{e(s["gast"])}</span></span></span><span class="tm-info">{marke}{link}</span></li>')
    if plan:
        return '<ul class="tm-liste">\n' + "\n".join(zeilen) + "\n</ul>"
    return '<p class="tm-leer">Der Spielplan folgt.</p>'


def _rahmen(vorlage, inhalt, titel, beschreibung, datei):
    """Inhalt in den Rahmen der Termine-Seite (Menü, Kopfbild, Fußzeile) setzen, Titel und Vorschau anpassen."""
    e = lambda s: html.escape(s, quote=True)
    s = re.sub(r'<article class="sp-inhalt">.*?</article>', lambda m: inhalt, vorlage, count=1, flags=re.S)
    s = re.sub(r"<title>[^<]*</title>", f"<title>{e(titel)} · 1. SC 1911 Heiligenstadt</title>", s, count=1)
    s = re.sub(r'(<meta property="og:title" content=")[^"]*"', lambda m: m.group(1) + e(titel) + ' · 1. SC 1911 Heiligenstadt"', s)
    s = re.sub(r'(<meta (?:name|property)="(?:og:)?description" content=")[^"]*"',
               lambda m: m.group(1) + e(beschreibung) + '"', s)
    s = s.replace('seiten/termine.html"', f'seiten/{datei}"')
    s = s.replace('<a href="termine.html" aria-current="page">', '<a href="termine.html">')
    s = s.replace("<span>Spielplan</span><h1>Termine</h1>", f"<span>Turnier</span><h1>{e(titel)}</h1>")
    return s


# ---------------------------------------------------------------- eigene Turniere (z. B. Lärz & Weiß Cup)
def eigene_turniere(datei):
    """Turniere, die wir selbst ausrichten und die nicht bei fussball.de stehen (inhalte/turniere.json)."""
    import json
    try:
        return json.load(open(datei, encoding="utf-8"))
    except (OSError, ValueError):
        return []


# ---------------------------------------------------------------- meinturnierplan.de
def _text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _blob(t):
    """Eingebettete Turnierdaten (Teilnehmer, Gruppen, Spiele) der meinturnierplan-Seite."""
    import json
    i = t.find('"groupMatches"')
    j, tiefe = i, 0
    while j > 0:
        j -= 1
        if t[j] == "}":
            tiefe += 1
        elif t[j] == "{":
            if tiefe:
                tiefe -= 1
                continue
            try:
                d = json.JSONDecoder().raw_decode(t[j:])[0]
                if "groupMatches" in d:
                    return d
            except ValueError:
                pass
    return {}


def _team(zelle):
    """Mannschaft aus einer Spielzelle; in der K.-o.-Runde steht über dem Namen die Herkunft („1. Gruppe A“),
    der Name selbst ist bis zur Entscheidung „–“."""
    teile = [_text(x) for x in re.findall(r'<div class="[^"]*break-words[^"]*">(.*?)</div>', zelle, re.S)]
    if teile:
        name = teile[-1]
        return teile[0] if name in ("–", "") else name
    return _text(zelle)


def _tore(m):
    """Ergebnis aus einem eingebetteten Spiel, falls meinturnierplan es mitliefert (Feldname unbekannt,
    bis ein solches Turnier gespielt ist -- darum tolerant: zwei Zahlen unter einem Tor-/Ergebnis-Feld).
    Seit 12/2026 bekannt: "score1"/"score2" (Strings), "isActive" während des Spiels. "resultSavedAt" ist die
    Speicherzeit (2026-12-12 09:41:53) und darf NICHT als Ergebnis gelesen werden (Bugjagd 12.12.2026: "2026 : 12")."""
    s1, s2 = m.get("score1"), m.get("score2")
    if s1 not in (None, "") and s2 not in (None, ""):
        return (int(s1), int(s2)) if str(s1).strip().isdigit() and str(s2).strip().isdigit() else None
    for k, v in m.items():
        if (not re.search(r"goal|score|result|tore", k, re.I) or re.search(r"(At|Date|Time)$", k)
                or v in (None, "", [], {})):
            continue
        zahlen = re.findall(r"\d+", v if isinstance(v, str) else str(list(v.values()) if isinstance(v, dict) else v))
        if len(zahlen) >= 2:
            return int(zahlen[0]), int(zahlen[1])
    h, g = m.get("homeGoals", m.get("goalsHome")), m.get("awayGoals", m.get("goalsAway"))
    return (int(h), int(g)) if isinstance(h, int) and isinstance(g, int) else None


def _aus_daten(d):
    """Spiele und Tabellen (nur Teilnehmer, Plätze offen) aus den eingebetteten meinturnierplan-Daten."""
    teams = {str(k): v.get("name", "") for k, v in (d.get("participants") or {}).items()}
    gruppen = [g.get("name") or g.get("displayId") for g in d.get("groups") or []]
    spiele = []
    for i, m in enumerate(d.get("groupMatches") or []):
        gid = m.get("groupId") or 0
        runde = (f"Gruppe {gruppen[gid]}" if len(gruppen) > 1 and gid < len(gruppen) else "") or m.get("customName") or ""
        spiele.append({"nr": int(m.get("displayId") or i + 1), "zeit": (m.get("dateAndTime") or "")[11:16], "runde": runde,
                       "heim": teams.get(str(m.get("homeParticipant")), "–"),
                       "gast": teams.get(str(m.get("awayParticipant")), "–"), "tore": _tore(m)})
    # K.-o.-Runde („finalMatches“): Paarungen erst mit Herkunft („1. Gruppe …“, „Sieger Spiel 21“), die Namen
    # setzt meinturnierplan, sobald die Vorrunde entschieden ist (12/2026 ergänzt, vorher fehlte die K.-o.-Runde).
    finale = d.get("finalMatches") or []
    nummer = {((m.get("modeMapping") or {}).get("round"), (m.get("modeMapping") or {}).get("match")): m.get("displayId")
              for m in finale}
    def herkunft(q):
        q = q or {}
        if q.get("type") == "group":
            g = q.get("group") or 0
            return f'{q.get("rank")}. Gruppe {gruppen[g] if g < len(gruppen) else g + 1}'
        if q.get("type") == "knockout":
            n = nummer.get((q.get("round"), q.get("match")), "?")
            return f"Sieger Spiel {n}" if q.get("rank") == 1 else f"Verlierer Spiel {n}"
        return "–"
    def rundenname(m):
        mm = m.get("modeMapping") or {}
        r, k = mm.get("round") or 0, mm.get("match") or 0
        if r == 1:
            return "Finale" if k == 1 else f"Spiel um Platz {2 * k - 1}"
        return {2: "Halbfinale", 3: "Viertelfinale", 4: "Achtelfinale"}.get(r, "K.-o.-Runde") if k <= 2 ** (r - 1) \
            else "Platzierungsspiel"
    for i, m in enumerate(finale):
        spiele.append({"nr": int(m.get("displayId") or len(spiele) + 1), "zeit": (m.get("dateAndTime") or "")[11:16],
                       "runde": m.get("customName") or rundenname(m),
                       "heim": teams.get(str(m.get("homeParticipant")), "") or herkunft(m.get("sourceTeam1")),
                       "gast": teams.get(str(m.get("awayParticipant")), "") or herkunft(m.get("sourceTeam2")),
                       "tore": _tore(m)})
    def zeile(z):
        team = teams.get(str(z.get("participant")), "–")
        if z.get("rank") in (None, ""):  # noch kein Spiel gewertet
            return ("–", team, "–", "– : –", "–")
        return (str(z["rank"]), team, str(z.get("gameCount") or "0"),
                f'{z.get("ownGoalCount") or 0} : {z.get("opponentGoalCount") or 0}', str(z.get("points") or "0"))
    tabellen = [[zeile(z) for z in tab] for tab in d.get("groupRankTables") or []]
    return spiele, [x for x in tabellen if x]


_MTP = {}


def _meinturnierplan_einmal(url):
    """Wie meinturnierplan, aber je Lauf von termine.py nur einmal abgerufen (Turnierseite und Cup-Übersicht
    brauchen dasselbe). ⚠️ Nur für die Seitenerzeugung: live.py fragt in EINEM langen Lauf alle 2 Minuten neu
    ab und muss meinturnierplan() direkt nehmen, sonst blieben die Live-Ergebnisse auf dem ersten Stand stehen."""
    if url not in _MTP:
        _MTP[url] = meinturnierplan(url)
    return _MTP[url]


def meinturnierplan(url):
    """Spielplan, Tabellen und Endplatzierung eines Turniers bei meinturnierplan.de.
    Liefert {"spiele": [...], "tabellen": [(Name, [(Pl, Team, Sp, Tore, Pkt)])], "endstand": [(Pl, Team)]}."""
    t = hole(url)
    d = _blob(t)
    gruppen = [f"Gruppe {g.get('name') or g.get('displayId')}" for g in d.get("groups") or []]
    namen_kurz = {g.get("displayId"): g.get("name") for g in d.get("groups") or []}
    t = re.sub(r'<div class="cp-ctx-item".*?</div>', "", t, flags=re.S)
    t = re.sub(r'<div x-show="isOpen" class="cp-ctx-box"[^>]*>\s*</div>', "", t)
    spiele, tabellen, endstand = [], [], []
    for seg in re.split(r'<div role="row"', t)[1:]:
        klasse = (re.match(r'[^>]*?class="([^"]*)"', seg, re.S) or [None, ""])[1]
        if "table-header" in klasse:
            if "cp-rank-row" in klasse:
                tabellen.append([])
            continue
        nr = re.search(r"matchContextMenu\('(\d+)'\)", seg)
        if nr and "tournament-grid" in klasse:
            zellen = dict()
            for k, v in re.findall(r'<div role="cell" class="([^"]*)"[^>]*>(.*?)(?=<div role="cell"|\Z)', seg, re.S):
                for name in ("time", "group", "team-1", "team-2", "score"):
                    if name in k and name not in zellen:
                        zellen[name] = v
            runde = re.search(r'<div class="col-span-full[^"]*">([^<]*)</div>', seg)
            gr = _text(zellen.get("group", ""))
            stand = re.match(r"(\d+)\s*:\s*(\d+)", _text(re.split(r"</div>", zellen.get("score", ""))[0]))
            spiele.append({"nr": int(nr.group(1)), "zeit": _text(zellen.get("time", ""))[:5],
                           "runde": _text(runde.group(1)) if runde else (f"Gruppe {namen_kurz.get(gr, gr)}" if gr else ""),
                           "heim": _team(zellen.get("team-1", "")), "gast": _team(zellen.get("team-2", "")),
                           "tore": (int(stand.group(1)), int(stand.group(2))) if stand else None})
        elif "cp-rank-row" in klasse and tabellen is not None:
            if not tabellen:
                tabellen.append([])
            pl = re.search(r'cp-rank-cell-rank">\s*<span[^>]*>([^<]*)</span>', seg)
            team = re.search(r'cp-rank-cell-team.*?<div>([^<]*)</div>', seg, re.S)
            sp = re.search(r'title="common\.tournament\.matches"[^>]*>([^<]*)<', seg)
            tore = re.search(r'cp-rank-cell-goals[^>]*>([^<]*)<', seg)
            pkt = re.search(r'title="common\.tournament\.points"[^>]*>([^<]*)<', seg)
            if team:
                tabellen[-1].append(tuple(_text(x.group(1)) if x else "–" for x in (pl, team, sp, tore, pkt)))
        elif "grid-cols-[3em_1fr]" in klasse:
            m = re.search(r">\s*(\d+)\.\s*</", seg)
            name = _text(re.sub(r"^\s*>\s*\d+\.", "", _text(seg.split('<div role="row"')[0])))
            zellen = re.findall(r'<div role="cell"[^>]*>(.*?)</div>', seg, re.S)
            if len(zellen) >= 2:
                endstand.append((_text(zellen[0]).rstrip("."), _text(zellen[1])))
    tabellen = [x for x in tabellen if x]
    if not spiele and d.get("groupMatches"):
        # Manche Turniere (z. B. eine Gruppe ohne K.-o.-Runde, 12/2026) liefert meinturnierplan nur als
        # eingebettete Daten aus, die Zeilen baut erst das Skript im Browser. Dann direkt aus den Daten lesen.
        spiele, tabellen = _aus_daten(d)
    namen = gruppen if len(gruppen) == len(tabellen) else (["Tabelle"] if len(tabellen) == 1 else
                                                           [f"Tabelle {i + 1}" for i in range(len(tabellen))])
    return {"spiele": sorted(spiele, key=lambda s: s["nr"]), "tabellen": list(zip(namen, tabellen)),
            "endstand": endstand if any(n not in ("–", "") for _, n in endstand) else []}


def _tabelle_html(name, zeilen):
    e = lambda s: html.escape(s, quote=True)
    wir = ' class="tm-wir"'
    koerper = "".join(
        f'<tr{wir if ist_sch(tm) else ""}><td>{e(pl)}</td><td>{e(tm)}</td><td>{e(sp)}</td>'
        f'<td>{e(to)}</td><td><b>{e(pk)}</b></td></tr>' for pl, tm, sp, to, pk in zeilen)
    return (f'<div class="tm-gruppe"><h3>{e(name)}</h3><table class="tm-tabelle"><thead><tr><th>Pl</th>'
            f'<th>Mannschaft</th><th>Sp</th><th>Tore</th><th>Pkt</th></tr></thead><tbody>{koerper}</tbody></table></div>')


def eigene_seite(vorlage, t):
    """Turnierseite aus inhalte/turniere.json: Teilnehmer bzw. Gruppen, Spielplan und Ergebnisse (sobald eingetragen)."""
    z = {"datum": t["datum"], "zeit": t["zeit"], "label": t["label"], "wettbewerb": t["name"], "ort": t["ort"],
         "spielzeit": t.get("spielzeit"), "logo": t.get("logo"), "bis": t.get("bis")}
    plan, extra = plan_und_tabellen(t)
    if t.get("cup_seite"):  # gehört zu einem Cup mit mehreren Turnieren (inhalte/cups.json)
        datei, titel = t["cup_seite"]
        extra = (f'<p class="lw-links"><a href="{html.escape(datei, quote=True)}">Alle Turniere des '
                 f'{html.escape(titel)} im Überblick</a></p>\n') + extra
    s = seite(vorlage, z, plan, True, extra)
    return _live(s, t) if t.get("meinturnierplan") else s


LIVE_SKRIPT = '<script src="../assets/turnier-live.js?v=20261215a" defer></script>'


def _live(s, t):
    """Turnierseite für Live-Ergebnisse markieren (data-mtp) und assets/turnier-live.js einbinden."""
    s = s.replace('<article class="sp-inhalt">', f'<article class="sp-inhalt" data-mtp="{html.escape(t["meinturnierplan"], quote=True)}">', 1)
    return s.replace("</body>", LIVE_SKRIPT + "</body>", 1)


def plan_und_tabellen(t):
    """Spielplan und Gruppen/Tabellen eines eigenen Turniers: aus meinturnierplan.de, sonst aus turniere.json."""
    e = lambda s: html.escape(s, quote=True)
    teile = []
    for gruppe, teams in (t.get("gruppen") or {}).items():
        wir = ' class="tm-wir"'
        punkte = "".join(f'<li{wir if ist_sch(n) else ""}>{e(n)}</li>' for n in teams)
        teile.append(f'<div class="tm-gruppe"><h3>{e(gruppe)}</h3><ul>{punkte}</ul></div>')
    extra = (f'<section class="tm-gruppen" aria-label="Teilnehmer">{"".join(teile)}</section>\n' if teile else "")
    def kurztag(datum):
        if not datum:
            return ""
        d = datetime.date.fromisoformat(datum)
        return f"{TAGE[d.weekday()][:2]}., {d.day:02d}.{d.month:02d}."
    plan = [{"zeit": s["zeit"], "datum": s.get("datum"),
             "wettbewerb": " · ".join(x for x in (kurztag(s.get("datum")), s.get("runde", "")) if x),
             "heim": s["heim"], "gast": s["gast"],
             "tore": tuple(s["tore"]) if s.get("tore") else None, "spiel": ""} for s in t.get("spiele") or []]
    plan.sort(key=lambda s: (s["datum"] or "", s["zeit"]))
    if t.get("meinturnierplan"):
        try:
            m = _meinturnierplan_einmal(t["meinturnierplan"])
        except Exception as fehler:
            print(f"  meinturnierplan {t['name']}: {fehler}")
            m = None
        t["plan_fehlt"] = not (m and m["spiele"])  # für verliert_plan()
        if not t["plan_fehlt"]:
            plan = [{"zeit": s["zeit"], "wettbewerb": s["runde"], "heim": s["heim"], "gast": s["gast"],
                     "tore": s["tore"], "spiel": "", "nr": s["nr"]} for s in m["spiele"]]
            teile = []
            if m["endstand"]:
                wir = ' class="tm-wir"'
                punkte = "".join(f'<li{wir if ist_sch(n) else ""}>{e(p)}. {e(n)}</li>' for p, n in m["endstand"])
                teile.append(f'<div class="tm-gruppe"><h3>Endplatzierung</h3><ul>{punkte}</ul></div>')
            teile += [_tabelle_html(n, zeilen) for n, zeilen in m["tabellen"]]
            extra = f'<section class="tm-gruppen" aria-label="Tabellen">{"".join(teile)}</section>\n'
    return plan, extra


def verliert_plan(alt, liste):
    """Würde die neu gebaute Seite einen Spielplan verlieren, den die bisherige Seite `alt` schon zeigt?
    So ist es, wenn meinturnierplan.de gerade nichts liefert: dann bleibt die bisherige Seite stehen (S1-3).
    Nach plan_und_tabellen() aufrufen; liste = Turniere dieser Seite."""
    for t in liste:
        if not t.get("plan_fehlt"):
            continue
        teile = alt.split(f'data-mtp="{html.escape(t["meinturnierplan"], quote=True)}"', 1)
        if len(teile) == 2 and "data-nr=" in teile[1].split("data-mtp=", 1)[0]:
            return True
    return False


# ---------------------------------------------------------------- Cup-Übersicht (mehrere eigene Turniere, inhalte/cups.json)
def _ende(plan, spielzeit):
    """Ungefähres Ende: Anstoß des letzten Spiels plus Spielzeit."""
    if not plan:
        return ""
    s = max(plan, key=lambda s: s["zeit"])
    h, m = map(int, s["zeit"].split(":"))
    m += spielzeit or 0
    return f"{h + m // 60:02d}:{m % 60:02d}"


def _stream(st):
    """Livestream-Kasten (Twitch). Der Player lädt erst auf Klick (assets/turnier-live.js): vorher gehen keine
    Daten an Twitch, darum braucht die Seite dafür keine Einwilligung beim Aufruf."""
    if not st or not st.get("kanal"):
        return ""
    e = lambda s: html.escape(s, quote=True)
    url = f'https://www.twitch.tv/{st["kanal"]}'
    return (f'<section class="lw-stream" aria-labelledby="lw-stream-titel"><h2 id="lw-stream-titel">Livestream</h2>'
            f'<p>{e(st.get("text") or "Live dabei, auch wenn ihr nicht in der Halle seid.")}</p>'
            f'<div class="lw-stream-box" data-kanal="{e(st["kanal"])}"><button type="button">'
            f'<span aria-hidden="true">▶</span> Livestream starten</button>'
            f'<small>Mit dem Start wird der Player von Twitch geladen; dabei werden Daten an Twitch übertragen.</small></div>'
            f'<p class="lw-links"><a href="{e(url)}" rel="noopener">Direkt bei Twitch ansehen</a></p></section>')


def cup_seite(vorlage, cup, liste):
    """Übersichtsseite eines Cups (z. B. Lärz & Weiß Cup) mit allen Turnieren: Eckdaten, Zeitplan, je Turnier
    Teilnehmer bzw. Tabellen und der ganze Spielplan. liste = Turniere aus turniere.json mit "cup": <Schlüssel>."""
    e = lambda s: html.escape(s, quote=True)
    liste = sorted(liste, key=lambda t: (t["datum"], t["zeit"]))
    import zoneinfo
    stand = datetime.datetime.now(zoneinfo.ZoneInfo("Europe/Berlin")).strftime("%d.%m.%Y, %H:%M Uhr")
    karten, abschnitte = [], []
    for i, t in enumerate(liste):
        plan, extra = plan_und_tabellen(t)
        d = datetime.date.fromisoformat(t["datum"])
        tag = f"{TAGE[d.weekday()]}, {d.day}. {MONATE[d.month - 1]}"
        anker = f"turnier-{i + 1}"
        teams = sum(len(v) for v in (t.get("gruppen") or {}).values())
        ende = _ende(plan, t.get("spielzeit"))
        finale = next((s["zeit"] for s in plan if s.get("wettbewerb") == "Finale"), "")
        bis = f"Finale ca. {finale} Uhr" if finale else (f"Ende ca. {ende} Uhr" if ende else "")
        name = t["name"].replace(cup["titel"].rsplit(" ", 1)[0], "").strip(" –") or "Turnier"
        karten.append(
            f'<a class="lw-karte" href="#{anker}"><span class="lw-tag">{e(tag)}</span>'
            f'<strong>{e(t["label"])} · {e(name)}</strong>'
            f'<span>{e(t["zeit"])} Uhr' + (f" · {e(bis)}" if bis else "") + '</span>'
            f'<span>{teams} Teams · {t.get("spielzeit") or "–"} Min. Spielzeit</span></a>')
        abschnitte.append(
            f'<section class="lw-turnier" id="{anker}" aria-labelledby="{anker}-titel"'
            + (f' data-mtp="{e(t["meinturnierplan"])}"' if t.get("meinturnierplan") else "") + '>'
            f'<h2 id="{anker}-titel"><span>{e(tag)} · {e(t["zeit"])} Uhr</span> {e(t["label"])} · {e(name)}</h2>'
            + (f'<p>{e(t["kurz"])}</p>' if t.get("kurz") else "")
            + extra
            + f'<h3 class="lw-plan">Spielplan</h3>' + _liste(plan) + '</section>')
    b = cup.get("bild")
    bild = (f'<img class="lw-plakat" src="../{e(b["datei"])}" alt="{e(b["alt"])}" width="{b["breite"]}" height="{b["hoehe"]}">'
            if b else "")
    eck = "".join(f'<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>' for k, v in cup.get("eckdaten") or [])
    ort = (f'<p class="lw-ort"><strong>Spielort:</strong> {e(cup["ort"])}'
           + (f' · <a href="{e(cup["karte"])}" rel="noopener">Route planen</a>' if cup.get("karte") else "") + '</p>'
           if cup.get("ort") else "")
    inhalt = (
        '<article class="sp-inhalt lw-cup">\n'
        + "".join(f"<p>{e(p)}</p>" for p in cup.get("einleitung") or []) + _stream(cup.get("stream")) + bild
        + (f'<div class="tp-eckdaten"><dl>{eck}</dl></div>' if eck else "") + ort

        + '<section class="lw-zeitplan" aria-label="Die Turniere"><h2>Die Turniere</h2>'
        + f'<div class="lw-karten">{"".join(karten)}</div></section>\n'
        + f'<p class="lw-stand">Unsere Mannschaften sind hervorgehoben. Ergebnisse und Tabellen werden während der Turniere '
          f'laufend nachgetragen. Stand: {stand}.</p>\n'
        + "\n".join(abschnitte)
        + '</article>')
    beschreibung = f'{cup["titel"]}: alle Turniere, Teilnehmer, Spielpläne und Ergebnisse.'
    s = _rahmen(vorlage, inhalt, cup["titel"], beschreibung, cup["datei"])
    k = cup.get("kopf")
    if k:  # eigener Kopf wie beim Leitec Cup: Hintergrundbild, Dachzeile, Schriftzug als Grafik
        alt = re.search(r'<div class="sch-reporthero sp-held">.*?</div></div>', s, re.S)
        if alt:
            neu = (f'<div class="sch-reporthero sp-held lw-held"><img src="../{e(k["bild"])}" alt="">'
                   f'<div><span>{e(k.get("dachzeile") or "Turnier")}</span>'
                   f'<h1 class="sp-schriftzug"><img src="../{e(k["schriftzug"])}" alt="{e(cup["titel"])}"'
                   f' width="{k["breite"]}" height="{k["hoehe"]}"></h1>'
                   + (f'<p class="lw-zusatz">{e(k["zusatz"])}</p>' if k.get("zusatz") else "")
                   + (f'<p class="lw-marke">{e(k["marke"])}</p>' if k.get("marke") else "")
                   + '</div></div>')
            s = s[:alt.start()] + neu + s[alt.end():]
    if any(t.get("meinturnierplan") for t in liste) or cup.get("stream"):
        s = s.replace("</body>", LIVE_SKRIPT + "</body>", 1)
    if b:  # Vorschaubild beim Teilen
        s = re.sub(r'(<meta property="og:image" content="[^"]*?/)assets/teilen\.jpg"', lambda m: m.group(1) + e(b["datei"]) + '"', s)
    return s
