"""Live-Ticker während der Spiele (Ablauf .github/workflows/live.yml).

  python3 werkzeuge/live.py pruefen   -> steht ein SCH-Spiel an oder läuft eins? (GITHUB_OUTPUT aktiv=1)
  python3 werkzeuge/live.py laufen    -> fragt bis kurz nach Abpfiff jede Minute den FuPa-Ticker ab und legt
                                         ticker.json auf den Branch "live" (nur diese eine Datei, ohne Verlauf).
  python3 werkzeuge/live.py probe     -> schreibt ticker.json einmal nach stdout (zum Testen, ohne Push)

Die Website (live.js: Startseite und seiten/live.html) liest ticker.json über GitHub, nicht bei FuPa.

Eigene Turniere (inhalte/turniere.json mit meinturnierplan-Link, z. B. Lärz & Weiß Cup) kommen ebenfalls in
ticker.json: je SCH-Mannschaft das laufende, das nächste oder das letzte Spiel ("turnier": true, "link" zur
Turnierseite). Sie erscheinen nur in der Live-Leiste der Startseite, nicht auf seiten/live.html.
"""
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fupa_ticker  # noqa: E402
import spiele  # noqa: E402
import spielbericht  # noqa: E402
import spielerbilder  # noqa: E402
import spielvorschau  # noqa: E402
import turniere  # noqa: E402

VORLAUF = datetime.timedelta(minutes=45)      # so lange vor Anpfiff geht es los
SPIELDAUER = datetime.timedelta(minutes=180)  # danach gilt ein Spiel ohne FuPa-Ende als vorbei
NACHLAUF = datetime.timedelta(minutes=15)     # so lange nach Abpfiff läuft der Ablauf weiter
HOECHSTENS = datetime.timedelta(hours=5)
TAKT = 60  # Sekunden
AUFFRISCHEN = datetime.timedelta(minutes=10)  # auch ohne Änderung neu veröffentlichen: live.js blendet nach 30 Minuten aus
TURNIER_TAKT = datetime.timedelta(minutes=2)  # meinturnierplan höchstens so oft abfragen

try:
    from zoneinfo import ZoneInfo
    BERLIN = ZoneInfo("Europe/Berlin")
except Exception:  # pragma: no cover
    BERLIN = datetime.timezone(datetime.timedelta(hours=1))


def jetzt():
    return datetime.datetime.now(datetime.timezone.utc)


def anpfiff(m):
    return datetime.datetime.fromisoformat(m["kickoff"])


def mannschaft(kuerzel):
    if kuerzel == "m1":
        return "1. Mannschaft"
    if kuerzel == "m2":
        return "2. Mannschaft"
    return spiele.JUGEND.get(kuerzel, (kuerzel.upper(), False))[0]


def anstehende():
    """SCH-Spiele aller Mannschaften der Startseite, die jetzt anstehen oder laufen."""
    t = jetzt()
    aus = []
    for m in spiele.spiele_von_fupa():
        seite, kuerzel = spiele.sch_team(m)
        if not seite or not m.get("kickoff"):
            continue
        a = anpfiff(m)
        if a - VORLAUF <= t <= a + SPIELDAUER:
            aus.append((m["slug"], kuerzel))
    return aus


def team(t):
    name = fupa_ticker._teamname(t)
    sch = "1911 Heiligenstadt" in name
    return {"name": name, "kurz": "SCH" if sch else ((t.get("name") or {}).get("middle") if isinstance(t.get("name"), dict) else "") or name,
            "sch": sch, "wappen": spielbericht.SCH_WAPPEN if sch
            else (spielbericht.wappen_fuer(name) or spielbericht.LEER_WAPPEN)}


def mit_ticker(m):
    return bool(m.get("tickerType")) or "ticker" in (m.get("flags") or [])


_AUFSTELLUNG = {}  # slug -> (Zeitpunkt, Aufstellung oder None)


def aufstellung(slug, m):
    """Aufstellung höchstens alle 5 Minuten neu bei FuPa holen (vor Anpfiff kann sie sich noch ändern)."""
    zeit, auf = _AUFSTELLUNG.get(slug, (None, None))
    if zeit is None or jetzt() - zeit > datetime.timedelta(minutes=5):
        try:
            auf = fupa_ticker.aufstellung(slug, m) or auf
        except Exception as fehler:
            print(f"  {slug}: Aufstellung nicht geladen ({fehler})", file=sys.stderr)
        _AUFSTELLUNG[slug] = (jetzt(), auf)
    return auf


def wechselkarte(kuerzel, e):
    """SCH-Tore und -Wechsel der Herren und des Nachwuchses ab der U17: Fotos und Nummern für die Karten in live.js."""
    team = spielerbilder.karten_team(kuerzel)
    if e.get("team") != "SCH" or not team:
        return {}
    kuerzel = team
    if e["art"] == "tor" and e.get("_tor"):
        tor = dict(spielerbilder.spieler(kuerzel, e["_tor"]))
        tor["unter"] = f'Vorlage: {e["_vorlage"]}' if e.get("_vorlage") else e.get("_torart", "")
        return {"tk": tor}
    if e["art"] != "wechsel" or not e.get("_rein"):
        return {}
    karte = {"rein": spielerbilder.spieler(kuerzel, e["_rein"])}
    if e.get("_raus"):
        karte["raus"] = spielerbilder.spieler(kuerzel, e["_raus"])
    return {"wk": karte}


def ohne_namen(e):
    """Ereignis ohne Spielernamen (Datenschutz Minderjährige, wie die Ergebnisseiten: Namen erst ab U17).
    Tor/Wechsel/Karte behalten Minute, Art, Team und Stand; freie FuPa-Texte (können Namen enthalten) fallen weg."""
    if e["art"] == "text":
        return None
    x = dict(e, text="")
    if e["art"] in ("gelb", "karte"):
        x["kopf"] = e["kopf"].split(" für ")[0]
        x["text"] = e["team"] + "." if e.get("team") else ""
    for k in ("_tor", "_vorlage", "_torart", "_rein", "_raus", "_karte"):
        x.pop(k, None)
    return x


def lage(slug, kuerzel):
    m = fupa_ticker.spiel(slug)
    if not mit_ticker(m):
        return None  # ohne FuPa-Ticker gibt es nichts zu zeigen
    try:
        ev = fupa_ticker.ereignisse(fupa_ticker.stream(slug))
    except Exception:
        ev = []
    abpfiff = any(e["art"] == "pfiff" and e["kopf"].lower().startswith("abpfiff") for e in ev)
    angepfiffen = any(e["art"] == "pfiff" for e in ev) or m.get("section") == "LIVE"
    status = "ende" if abpfiff or m.get("section") == "POST" else "live" if angepfiffen else "vor"
    minute = next((e["min"] for e in ev if e["sort"] > 0), "") if status == "live" else ""
    if spielvorschau.namen_erlaubt(kuerzel):
        auf = fupa_ticker.mit_ereignissen(aufstellung(slug, m), ev)
    else:  # jüngere Nachwuchsmannschaften: keine Aufstellung, Ereignisse ohne Namen
        auf, ev = None, [x for x in map(ohne_namen, ev) if x]
    return {
        "slug": slug, "fupa": f"https://www.fupa.net/match/{slug}", "mannschaft": mannschaft(kuerzel),
        "wettbewerb": spiele.wettbewerb((m.get("competition") or {}).get("middleName") or (m.get("competition") or {}).get("name")),
        "anstoss": m.get("kickoff"), "status": status, "minute": minute,
        "heim": team(m.get("homeTeam") or {}), "gast": team(m.get("awayTeam") or {}),
        "tore": [m.get("homeGoal"), m.get("awayGoal")],
        "ereignisse": [dict({k: e[k] for k in ("min", "art", "kopf", "text", "stand")}, **wechselkarte(kuerzel, e)) for e in ev],
        **({"aufstellung": auf} if auf else {}),
    }


def daten(liste):
    spiele_ = []
    for slug, kuerzel in liste:
        try:
            x = lage(slug, kuerzel)
            if x:
                spiele_.append(x)
        except Exception as fehler:
            print(f"  {slug}: {fehler}", file=sys.stderr)
    try:
        spiele_ += turnier_daten()
    except Exception as fehler:
        print(f"  Turniere: {fehler}", file=sys.stderr)
    spiele_.sort(key=lambda s: (s["status"] != "live", s["mannschaft"] != "1. Mannschaft", s["anstoss"] or ""))
    inhalt = {"aktualisiert": jetzt().isoformat(timespec="seconds"), "spiele": spiele_}
    plaene = turnier_plaene()
    if plaene:
        inhalt["turniere"] = plaene
    return inhalt


# ---------------------------------------------------------------- eigene Turniere (meinturnierplan.de)
def _beginn(t, zeit=None):
    return datetime.datetime.strptime(f"{t['datum']} {zeit or t['zeit']}", "%Y-%m-%d %H:%M").replace(tzinfo=BERLIN)


def turniere_heute():
    """Eigene Turniere mit meinturnierplan-Link, die gerade anstehen oder laufen (ab 45 Min. vor Beginn bis 19:30 Uhr)."""
    t = jetzt()
    aus = []
    for x in turniere.eigene_turniere(os.path.join(spiele.REPO, "inhalte", "turniere.json")):
        if not x.get("meinturnierplan"):
            continue
        try:
            b = _beginn(x)
        except (KeyError, ValueError):
            continue
        if b - VORLAUF <= t <= b.replace(hour=19, minute=30):
            aus.append(x)
    return aus


def _sch_kurz(name):
    """„1. SCH - Team schwarz“ -> „SCH schwarz“, „1. SC 1911 Heiligenstadt U17“ -> „SCH U17“, „1. SCH U10 weiß“ -> „SCH weiß“."""
    rest = re.sub(r"^(1\.\s*SCH|1\.\s*SC 1911 Heiligenstadt)\s*-?\s*", "", name).strip()
    rest = re.sub(r"^Team\s+", "", rest)
    worte = rest.split()
    if len(worte) > 1 and re.fullmatch(r"U\d+", worte[0]):
        worte = worte[1:]
    return ("SCH " + " ".join(worte)).strip()


def _turnier_team(name):
    sch = turniere.ist_sch(name)
    return {"name": name, "kurz": _sch_kurz(name) if sch else name, "sch": sch,
            "wappen": spielbericht.SCH_WAPPEN if sch else spielbericht.LEER_WAPPEN}


def turnier_lage(t, plan, nun=None):
    """Je SCH-Mannschaft eines Turniers ein Eintrag für ticker.json: laufendes Spiel, sonst das nächste (bis 60 Min.
    vorher), sonst das letzte Ergebnis, sonst das nächste. "fertig": keine Spiele mehr für sie und auch keine
    K.-o.-Spiele mit noch offenen Paarungen."""
    nun = nun or jetzt()
    dauer = datetime.timedelta(minutes=int(t.get("spielzeit") or 10) + 2)
    teams = {z[1] for _, zeilen in plan.get("tabellen") or [] for z in zeilen}
    spiele_ = []
    for s in plan.get("spiele") or []:
        try:
            a = _beginn(t, s["zeit"])
        except (KeyError, ValueError):
            continue
        status = "vor" if nun < a else "live" if nun < a + dauer else "ende"
        spiele_.append((a, status, s))
    offen = any(st == "vor" and teams and not ({s["heim"], s["gast"]} <= teams) for _, st, s in spiele_)
    link = "seiten/" + turniere.dateiname({"datum": t["datum"], "label": t["label"]})
    aus, gezeigt = [], set()
    for wir in sorted({n for _, _, s in spiele_ for n in (s["heim"], s["gast"]) if turniere.ist_sch(n)}):
        eigene = [x for x in spiele_ if wir in (x[2]["heim"], x[2]["gast"])]
        live = [x for x in eigene if x[1] == "live"]
        vor = [x for x in eigene if x[1] == "vor"]
        ende = [x for x in eigene if x[1] == "ende"]
        if live:
            a, st, s = live[0]
        elif vor and vor[0][0] - nun <= datetime.timedelta(minutes=60):
            a, st, s = vor[0]
        elif ende:
            a, st, s = ende[-1]
        else:
            a, st, s = vor[0]
        if s["nr"] in gezeigt:  # SCH gegen SCH: das Spiel nur einmal zeigen
            continue
        gezeigt.add(s["nr"])
        heim, gast = _turnier_team(s["heim"]), _turnier_team(s["gast"])
        aus.append({
            "slug": f"turnier-{t['datum']}-" + re.sub(r"[^a-z0-9]+", "-", wir.lower()).strip("-"),
            "turnier": True, "link": link, "fertig": not vor and not offen,
            "mannschaft": f"{t['label']} · {t['name'].split(' – ')[0]}", "wettbewerb": s.get("runde") or "",
            "anstoss": a.isoformat(), "status": st, "minute": "",
            "heim": heim, "gast": gast, "tore": list(s["tore"]) if s.get("tore") else [None, None],
            "ereignisse": [],
        })
    return aus


_PLAENE = {}  # meinturnierplan-Link -> (Zeitpunkt, Plan)


def turnier_daten():
    aus = []
    for t in turniere_heute():
        url = t["meinturnierplan"]
        zeit, plan = _PLAENE.get(url, (None, None))
        if zeit is None or jetzt() - zeit > TURNIER_TAKT:
            try:
                plan = turniere.meinturnierplan(url)
            except Exception as fehler:
                print(f"  {url}: {fehler}", file=sys.stderr)
            _PLAENE[url] = (jetzt(), plan)
        if plan:
            aus += turnier_lage(t, plan)
    return aus


def turnier_plaene():
    """Alle Ergebnisse und Tabellen der laufenden eigenen Turniere, je meinturnierplan-Link. Die Turnierseiten
    (assets/turnier-live.js) tragen damit während des Turniers alle Spiele live nach, nicht nur unsere."""
    aus = {}
    for t in turniere_heute():
        plan = _PLAENE.get(t["meinturnierplan"], (None, None))[1]
        if plan and plan.get("spiele"):
            aus[t["meinturnierplan"]] = {
                "spiele": [{"nr": s["nr"], "tore": list(s["tore"]) if s.get("tore") else None,
                            "heim": s.get("heim"), "gast": s.get("gast")} for s in plan["spiele"]],
                "tabellen": [[n, [list(z) for z in zeilen]] for n, zeilen in plan.get("tabellen") or []],
                "endstand": [list(z) for z in plan.get("endstand") or []]}
    return aus


def vorbei(s):
    if s.get("turnier"):
        return s.get("fertig", False)
    return s["status"] == "ende" or bool(s["anstoss"]) and jetzt() > anpfiff({"kickoff": s["anstoss"]}) + SPIELDAUER


def veroeffentlichen(inhalt):
    """ticker.json als einzigen Commit auf den Branch "live" legen (Verlauf wird jedes Mal ersetzt)."""
    repo, token = os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"]
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "ticker.json"), "w", encoding="utf-8") as f:
            json.dump(inhalt, f, ensure_ascii=False, separators=(",", ":"))
        git = ["git", "-C", d, "-c", "user.name=Live-Ticker", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]
        subprocess.run(git + ["init", "-q", "-b", "live"], check=True)
        subprocess.run(git + ["add", "ticker.json"], check=True)
        subprocess.run(git + ["commit", "-q", "-m", "Live-Ticker"], check=True)
        subprocess.run(git + ["push", "-q", "--force", f"https://x-access-token:{token}@github.com/{repo}.git", "HEAD:live"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def laufen():
    start, liste, zuletzt, alt, ende_seit, gesendet = jetzt(), [], None, None, None, None
    while jetzt() - start < HOECHSTENS:
        if zuletzt is None or jetzt() - zuletzt > datetime.timedelta(minutes=10):
            try:  # Spielliste alle 10 Minuten neu (z. B. Anpfiff eines weiteren Spiels)
                liste = anstehende()
            except Exception as fehler:
                print(f"Spielliste nicht geladen: {fehler}", file=sys.stderr)
            zuletzt = jetzt()
        if not liste and not turniere_heute():
            print("Kein Spiel.")
            break
        inhalt = daten(liste)
        if not inhalt["spiele"]:
            # (noch) kein Spiel mit FuPa-Ticker: weiter warten, solange eines ansteht
            time.sleep(TAKT)
            continue
        vergleich = json.dumps([inhalt["spiele"], inhalt.get("turniere")], sort_keys=True)
        if vergleich != alt or jetzt() - gesendet >= AUFFRISCHEN:
            try:
                veroeffentlichen(inhalt)
                alt, gesendet = vergleich, jetzt()
                print(jetzt().strftime("%H:%M:%S"), " · ".join(f'{s["mannschaft"]} {s["status"]} {s["tore"]}' for s in inhalt["spiele"]))
            except subprocess.CalledProcessError as fehler:
                print(f"Push fehlgeschlagen: {fehler}", file=sys.stderr)
        alle_aus = all(vorbei(s) for s in inhalt["spiele"])
        if alle_aus:
            ende_seit = ende_seit or jetzt()
            if jetzt() - ende_seit > NACHLAUF:
                print("Alle Spiele vorbei.")
                break
        else:
            ende_seit = None
        time.sleep(TAKT)


def main():
    art = sys.argv[1] if len(sys.argv) > 1 else "probe"
    if art == "pruefen":
        # Auch ohne (schon reservierten) FuPa-Ticker: laufen() wartet, bis einer kommt oder das Spiel vorbei ist
        liste = anstehende()
        turn = [f"{t['label']} {t['name']}" for t in turniere_heute()]
        print("Anstehend:", liste or "nichts", "· Turniere:", turn or "keine")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                f.write(f"aktiv={'1' if liste or turn else '0'}\n")
    elif art == "laufen":
        laufen()
    else:
        slugs = sys.argv[2:]
        liste = [(s, "m1") for s in slugs] or anstehende()
        print(json.dumps(daten(liste), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
