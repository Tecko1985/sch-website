"""Zeitplan-Wächter (Ablauf .github/workflows/zeitplan.yml).

GitHubs zeitgesteuerte Abläufe (cron) starten oft stark verspätet oder gar nicht. Deshalb wartet dieser
Wächter selbst bis zum nächsten Termin und stößt dann den passenden Ablauf an:
- 25 Minuten vor einem geplanten Redaktionsbeitrag -> "Seite bauen" (Vorab-Bau; der Beitrag schaltet sich
  zur Sekunde selbst frei) und zum Termin noch einmal -> "Seite bauen"
- SCH-Spiel beginnt in 45 Minuten (alle Mannschaften) -> "Live-Ticker" (wartet selbst auf den FuPa-Ticker);
  eigene Turniere (inhalte/turniere.json) zu Beginn und stündlich bis 19 Uhr
- alle 2 Stunden von 6 bis 22 Uhr -> "Termine abgleichen" (Termine-Seite mit fussball.de, Spielkarten der
  Startseite mit FuPa, damit verlegte Anstoßzeiten schnell überall stimmen)

Der Wächter startet bei jedem Push auf main neu (der neue ersetzt den alten, siehe concurrency) und
startet sich vor Ablauf der GitHub-Höchstlaufzeit selbst neu. Ein stündlicher cron ist nur Rückfallebene.
Nur Python-Standardbibliothek (+ tzdata für die deutsche Zeit).
"""
import datetime
import glob
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geplant  # noqa: E402
import spiele  # noqa: E402
from beitraege import REPO  # noqa: E402

try:
    from zoneinfo import ZoneInfo
    BERLIN = ZoneInfo("Europe/Berlin")
except Exception:  # pragma: no cover
    BERLIN = datetime.timezone(datetime.timedelta(hours=1))

VORLAUF = datetime.timedelta(minutes=45)       # Live-Ticker so lange vor Anpfiff starten
VORAB = datetime.timedelta(minutes=25)         # geplante Beiträge so lange vorher schon (versteckt) bauen
SPIELFENSTER = datetime.timedelta(minutes=180)  # bis so lange nach Anpfiff gilt ein Spiel als laufend
ABGLEICH = [(h, 5) for h in range(6, 23, 2)]     # „Termine abgleichen“ um 06:05, 08:05 … 22:05 Uhr
LAUFZEIT = datetime.timedelta(hours=5, minutes=30)  # danach neu starten (GitHub: höchstens 6 Stunden je Job)


def jetzt():
    return datetime.datetime.now(BERLIN)


def api(pfad, daten=None):
    repo, token = os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"]
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/{pfad}", method="POST" if daten is not None else "GET",
                                 data=json.dumps(daten).encode() if daten is not None else None,
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                          "User-Agent": "SCH-Zeitplan"})
    with urllib.request.urlopen(req, timeout=30) as r:
        inhalt = r.read()
        return json.loads(inhalt) if inhalt else {}


def starte(ablauf):
    try:
        api(f"actions/workflows/{ablauf}/dispatches", {"ref": "main"})
        print(f"{jetzt():%d.%m. %H:%M:%S}  {ablauf} gestartet")
    except Exception as fehler:
        print(f"{ablauf} nicht gestartet: {fehler}")


def laeuft(ablauf):
    try:
        for status in ("in_progress", "queued"):
            if api(f"actions/workflows/{ablauf}/runs?status={status}&per_page=1").get("total_count"):
                return True
    except Exception:
        pass
    return False


def geplante_termine():
    """Zukünftige "geplant"-Zeitpunkte der Redaktionsbeiträge (deutsche Zeit)."""
    aus = []
    for pfad in glob.glob(os.path.join(REPO, "inhalte/beitraege/*.json")):
        try:
            d = json.load(open(pfad, encoding="utf-8"))
        except Exception:
            continue
        g = str(d.get("geplant") or "")
        if g and not d.get("entwurf"):
            try:
                aus.append(datetime.datetime.strptime(g, "%Y-%m-%dT%H:%M").replace(tzinfo=BERLIN))
            except ValueError:
                pass
    return aus


def _turniere():
    try:
        return json.load(open(os.path.join(REPO, "inhalte", "turniere.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return []


def turnier_anstoesse():
    """Eigene Turniere mit meinturnierplan-Link: „Live-Ticker“ (Leiste auf der Startseite) zu Beginn und danach
    stündlich bis 19:00 Uhr anstoßen. Läuft er schon, passiert nichts; endet er nach 5 Stunden, startet er so neu."""
    aus = []
    for t in _turniere():
        if not t.get("meinturnierplan"):
            continue
        try:
            x = datetime.datetime.strptime(f"{t['datum']} {t['zeit']}", "%Y-%m-%d %H:%M").replace(tzinfo=BERLIN)
        except (KeyError, ValueError):
            continue
        ende = x.replace(hour=19, minute=0)
        while x <= ende:
            aus.append(x)
            x += datetime.timedelta(hours=1)
    return aus


def turniertage():
    """Eigene Turniere (inhalte/turniere.json): an diesen Tagen alle 20 Minuten abgleichen, damit Ergebnisse und
    Tabellen von meinturnierplan.de schnell auf den Turnierseiten stehen (ab 30 Minuten vor Beginn bis 19:00 Uhr)."""
    aus = []
    for t in _turniere():
        if not t.get("meinturnierplan"):
            continue
        try:
            beginn = datetime.datetime.strptime(f"{t['datum']} {t['zeit']}", "%Y-%m-%d %H:%M").replace(tzinfo=BERLIN)
        except (KeyError, ValueError):
            continue
        x, ende = beginn - datetime.timedelta(minutes=30), beginn.replace(hour=19, minute=0)
        while x <= ende:
            aus.append(x)
            x += datetime.timedelta(minutes=20)
    return aus


def abgleich_termine(ab, bis):
    """Zeitpunkte für „Termine abgleichen“ zwischen ab und bis (deutsche Zeit)."""
    aus, tag = [], ab.date()
    while tag <= bis.date():
        aus += [datetime.datetime(tag.year, tag.month, tag.day, h, m, tzinfo=BERLIN) for h, m in ABGLEICH]
        tag += datetime.timedelta(days=1)
    aus += turniertage()
    return sorted({x for x in aus if ab < x <= bis})


def anstoesse():
    try:
        return sorted({datetime.datetime.fromisoformat(m["kickoff"]) for m in spiele.spiele_von_fupa()
                       if m.get("kickoff") and spiele.sch_team(m)[0]})
    except Exception as fehler:
        print(f"Spiele nicht geladen: {fehler}")
        return []


def main():
    start = jetzt()
    # Schon fällig, aber noch nicht online (z. B. während eines Neustarts verpasst)?
    if geplant.faellige():
        starte("seite.yml")
    spiel_zeiten = sorted(set(anstoesse() + turnier_anstoesse()))
    if any(a - VORLAUF <= jetzt() <= a + SPIELFENSTER for a in spiel_zeiten) and not laeuft("live.yml"):
        starte("live.yml")
    erledigt = set()
    while True:
        t = jetzt()
        # Vorab-Bau 25 Min. vorher (Beitrag schaltet sich zur Sekunde selbst frei), Hauptbau zum Termin
        termine = [(x, "seite.yml") for g in geplante_termine() for x in (g - VORAB, g) if x > t]
        termine += [(a - VORLAUF, "live.yml") for a in spiel_zeiten if a - VORLAUF > t]
        termine += [(x, "termine.yml") for x in abgleich_termine(t, start + LAUFZEIT + datetime.timedelta(days=1))]
        termine = sorted(x for x in termine if x not in erledigt)
        ende = start + LAUFZEIT
        if not termine or termine[0][0] > ende:
            warte = (ende - t).total_seconds()
            naechstes = f"nächster Termin {termine[0][0]:%d.%m. %H:%M} ({termine[0][1]})" if termine else "kein Termin"
            print(f"{t:%d.%m. %H:%M}  {naechstes} – warte bis zum Neustart")
            time.sleep(max(0, warte))
            if termine:
                starte("zeitplan.yml")  # weiter warten mit frischer Laufzeit
            return
        zeit, ablauf = termine[0]
        print(f"{t:%d.%m. %H:%M}  warte bis {zeit:%d.%m. %H:%M} ({ablauf})")
        time.sleep(max(0, (zeit - jetzt()).total_seconds()) + 20)
        if ablauf in ("live.yml", "termine.yml") and laeuft(ablauf):
            print(f"{ablauf} läuft schon.")
        else:
            starte(ablauf)
        erledigt.add((zeit, ablauf))


if __name__ == "__main__":
    main()
