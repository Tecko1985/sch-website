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
    return "Heiligenstadt" in name and "SC 1911" in name


def seite(vorlage, z, plan, vollstaendig, extra=""):
    """Turnierseite im Rahmen der Termine-Seite (Menü, Kopfbild, Fußzeile)."""
    e = lambda s: html.escape(s, quote=True)
    d = datetime.date.fromisoformat(z["datum"])
    tag = f"{TAGE[d.weekday()]}, {d.day}. {MONATE[d.month - 1]} {d.year}"
    titel = f'{z["label"]} · {z["wettbewerb"]}'
    zeilen = []
    for s in plan:
        wir = ist_sch(s["heim"]) or ist_sch(s["gast"])
        if s.get("tore"):
            marke = f'<em class="tm-marke{"" if wir else " aus"}">{s["tore"][0]} : {s["tore"][1]}</em>'
        else:
            marke = '<em class="tm-marke turnier">Unser Spiel</em>' if wir else ""
        link = (f'<a href="{e(s["spiel"])}">Zum Spiel<span class="tm-sr"> {e(s["heim"])} gegen {e(s["gast"])}</span></a>'
                if s.get("spiel") else "")
        zeilen.append(
            f'<li class="tm-spiel{" heim" if wir else ""}"><span class="tm-zeit">{s["zeit"]}</span>'
            f'<span class="tm-team"><b>{"SCH" if wir else "&nbsp;"}</b><small>{e(s.get("wettbewerb") or "")}</small></span>'
            f'<span class="tm-paar"><span class="tm-gegner"><span>{e(s["heim"])}</span><i aria-hidden="true">:</i>'
            f'<span>{e(s["gast"])}</span></span></span><span class="tm-info">{marke}{link}</span></li>')
    import zoneinfo
    stand = datetime.datetime.now(zoneinfo.ZoneInfo("Europe/Berlin")).strftime("%d.%m.%Y, %H:%M Uhr")
    beginn = min((s["zeit"] for s in plan), default=z["zeit"])
    wann = f"Beginn {beginn} Uhr" + (f" · unser erstes Spiel {z['zeit']} Uhr" if beginn != z["zeit"] else "")
    if z.get("spielzeit"):
        wann += f" · Spielzeit {z['spielzeit']} Minuten"
    hinweis = "" if vollstaendig else "Der vollständige Turnierplan folgt, hier stehen vorerst unsere Spiele. "
    if plan:
        liste = '<ul class="tm-liste">\n' + "\n".join(zeilen) + "\n</ul>"
    else:
        liste = '<p class="tm-leer">Der Spielplan folgt.</p>'
    hervor = "Unsere Spiele sind hervorgehoben. " if plan else ""
    inhalt = (f'<article class="sp-inhalt">\n<p class="tm-turnierkopf"><strong>{e(tag)}</strong> · {wann}<br>'
              f'{e(z["ort"])}</p>\n<p>{hinweis}{hervor}Stand: {stand}. '
              f'<a href="termine.html">Alle Termine</a> · <a href="spiele.html">Alle Spiele</a></p>\n' + extra
              + f'<section class="tm-tag" aria-label="Turnierplan"><h2><span>Turnierplan</span> {e(z["label"])}</h2>'
              + liste + "</section>\n</article>")
    s = re.sub(r'<article class="sp-inhalt">.*?</article>', lambda m: inhalt, vorlage, count=1, flags=re.S)
    s = re.sub(r"<title>[^<]*</title>", f"<title>{e(titel)} · 1. SC 1911 Heiligenstadt</title>", s, count=1)
    s = re.sub(r'(<meta property="og:title" content=")[^"]*"', lambda m: m.group(1) + e(titel) + ' · 1. SC 1911 Heiligenstadt"', s)
    s = re.sub(r'(<meta (?:name|property)="(?:og:)?description" content=")[^"]*"',
               lambda m: m.group(1) + e(f"Turnierplan {titel} am {tag}: alle Spiele und Ergebnisse.") + '"', s)
    s = s.replace('seiten/termine.html"', f'seiten/{dateiname(z)}"')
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


def eigene_seite(vorlage, t):
    """Turnierseite aus inhalte/turniere.json: Teilnehmer bzw. Gruppen, Spielplan und Ergebnisse (sobald eingetragen)."""
    e = lambda s: html.escape(s, quote=True)
    z = {"datum": t["datum"], "zeit": t["zeit"], "label": t["label"], "wettbewerb": t["name"], "ort": t["ort"],
         "spielzeit": t.get("spielzeit")}
    teile = []
    for gruppe, teams in (t.get("gruppen") or {}).items():
        wir = ' class="tm-wir"'
        punkte = "".join(f'<li{wir if ist_sch(n) else ""}>{e(n)}</li>' for n in teams)
        teile.append(f'<div class="tm-gruppe"><h3>{e(gruppe)}</h3><ul>{punkte}</ul></div>')
    extra = (f'<section class="tm-gruppen" aria-label="Teilnehmer">{"".join(teile)}</section>\n' if teile else "")
    plan = [{"zeit": s["zeit"], "wettbewerb": s.get("runde", ""), "heim": s["heim"], "gast": s["gast"],
             "tore": tuple(s["tore"]) if s.get("tore") else None, "spiel": ""} for s in t.get("spiele") or []]
    plan.sort(key=lambda s: s["zeit"])
    return seite(vorlage, z, plan, True, extra)
