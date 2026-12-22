"""Prüft leitec/api.php (Tippspiel, Aufstellungen) mit echtem PHP: Syntax, Ablauf und gleichzeitiges Tippen.
Läuft im Ablauf „Hetzner hochladen“ vor dem Bauen; schlägt etwas fehl, geht nichts auf die Seite.
Arbeitet nur in einem Wegwerf-Ordner. Aufruf: python3 werkzeuge/pruef_leitec.py (braucht php im Pfad)"""
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUELLE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "leitec", "api.php")
fehler = 0


def zusage(ok, text):
    global fehler
    print(("OK   " if ok else "ROT  ") + text)
    fehler += 0 if ok else 1


def main():
    if not shutil.which("php"):
        sys.exit("php fehlt")
    subprocess.run(["php", "-l", QUELLE], check=True)
    ordner = tempfile.mkdtemp()
    daten = os.path.join(ordner, "leitec-daten")
    os.makedirs(daten)
    os.makedirs(os.path.join(ordner, "web"))
    code = "nur-fuer-die-pruefung"
    text = open(QUELLE, encoding="utf-8").read()
    text, n = re.subn(r"const CODE_SHA256 = '[0-9a-f]{64}'",
                      "const CODE_SHA256 = '" + hashlib.sha256(code.encode()).hexdigest() + "'", text)
    assert n == 1
    open(os.path.join(ordner, "web", "api.php"), "w", encoding="utf-8").write(text)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = subprocess.Popen(["php", "-S", f"127.0.0.1:{port}", "-t", os.path.join(ordner, "web")],
                              env=dict(os.environ, HOME=ordner, PHP_CLI_SERVER_WORKERS="8"),
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def ruf(**d):
        anfrage = urllib.request.Request(f"http://127.0.0.1:{port}/api.php", json.dumps(d).encode() if d else None)
        try:
            with urllib.request.urlopen(anfrage, timeout=20) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    try:
        for _ in range(50):
            try:
                ruf()
                break
            except urllib.error.URLError:
                time.sleep(0.1)
        zusage(ruf() == (200, {"leer": True}), "ohne Stand: leer")
        zusage(ruf(aktion="stand", code="falsch")[0] == 403, "falscher Abholcode wird abgewiesen")
        stand = {"tipp": {"locked": False}, "teams": [{"id": 1, "name": "Probe"}, {"id": 2, "name": "Gast"}],
                 "matches": [{"home": 1, "away": 2} for _ in range(10)]}
        teamcodes = {"1": hashlib.sha256(b"team").hexdigest(), "2": hashlib.sha256(b"gast").hexdigest()}
        zusage(ruf(aktion="stand", code=code, stand=stand, teamcodes=teamcodes)[0] == 200, "Stand gespeichert")
        probe = dict(stand, matches=[{"home": 1, "away": 2, "done": True, "score": [9, 9]}])
        zusage(ruf(aktion="stand", code=code, stand=probe, testlauf=True,
                   teamcodes={"1": hashlib.sha256(b"anders").hexdigest()})[1].get("veroeffentlicht") is False,
               "Testlauf: Antwort meldet „nicht veröffentlicht“")
        oeffentlich = ruf()[1]
        zusage("testlauf" not in oeffentlich and not oeffentlich["matches"][0].get("done"),
               "Testlauf: öffentlicher Stand bleibt unverändert")
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api.php?test=1", timeout=20) as r:
            zusage(json.loads(r.read()).get("testlauf") is True, "Testlauf: Teststand mit ?test=1 abrufbar")
        ich = [ruf(aktion="tipp_anmelden", name=f"Probe{i}", ab18=True, bedingungen=True) for i in range(6)]
        zusage(all(s == 200 for s, _ in ich), "sechs Anmeldungen")
        zusage(ruf(aktion="tipp_anmelden", name="probe1", ab18=True, bedingungen=True)[0] == 400, "doppelter Spitzname abgewiesen")
        ich = [d for _, d in ich]

        def tippen(i):
            return ruf(aktion="tipp_setzen", id=ich[i % 6]["id"], token=ich[i % 6]["token"], spiel=i // 6, heim=2, gast=1)[0]

        def laden(i):
            return ruf(aktion="tipp_laden", id=ich[i % 6]["id"], token=ich[i % 6]["token"])[0]

        with concurrent.futures.ThreadPoolExecutor(16) as pool:
            schreiben = [pool.submit(tippen, i) for i in range(60)]
            lesen = [pool.submit(laden, i) for i in range(300)]
            zusage({f.result() for f in schreiben} == {200}, "60 Tipps gleichzeitig gespeichert")
            zusage({f.result() for f in lesen} == {200}, "dabei 300-mal geladen, nie „Teilnahme nicht gefunden“")
        alle = ruf(aktion="abholen", code=code)[1]["tipps"]
        zusage(len(alle) == 6 and all(len(s["tips"]) == 10 for s in alle.values()), "kein Tipp verloren")
        zusage(all("hash" not in s for s in alle.values()), "Zugangscodes werden nicht mit abgeholt")
        zusage(ruf(aktion="speichern", team="1", token="team", players=[{"number": 7, "name": "Probe"}])[0] == 200
               and ruf(aktion="laden", team="1", token="team")[1]["players"][0]["number"] == 7, "Aufstellung gespeichert und geladen")
        # Wahl bester Spieler / bester Torwart
        ruf(aktion="speichern", team="1", token="team",
            players=[{"number": 7, "name": "Probe"}, {"number": 1, "name": "Halter", "keeper": True}])
        geladen = ruf(aktion="laden", team="2", token="gast")[1]
        zusage(sorted(k["key"] for k in geladen["kandidaten"]) == ["1:1", "1:7"] and geladen["wahl_zu"] is False,
               "Wahl: Kandidaten aus der Aufstellung, Wahl offen")
        zusage(ruf(aktion="laden", team="1", token="team")[1]["kandidaten"] == [], "Wahl: eigene Spieler stehen nicht zur Auswahl")
        zusage(ruf(aktion="waehlen", team="1", token="team", spieler="1:7", torwart="")[0] == 400
               and ruf(aktion="waehlen", team="1", token="team", spieler="", torwart="1:1")[0] == 400,
               "Wahl: Stimme für eigene Spieler abgewiesen")
        zusage(ruf(aktion="waehlen", team="2", token="gast", spieler="1:7", torwart="1:7")[0] == 400,
               "Wahl: Feldspieler als Torwart abgewiesen")
        zusage(ruf(aktion="waehlen", team="2", token="gast", spieler="1:99", torwart="1:1")[0] == 400,
               "Wahl: Spieler ohne Aufstellung abgewiesen")
        zusage(ruf(aktion="waehlen", team="2", token="falsch", spieler="1:7", torwart="1:1")[0] == 403,
               "Wahl: nur mit gültigem Teamlink")
        zusage(ruf(aktion="waehlen", team="2", token="gast", spieler="1:7", torwart="", spieler_name="Jemand anders")[0] == 409,
               "Wahl: angezeigter Name passt nicht mehr zur Nummer")
        zusage(ruf(aktion="waehlen", team="2", token="gast", spieler="1:7", torwart="1:1", spieler_name="Probe", torwart_name="Halter")[0] == 200
               and ruf(aktion="laden", team="2", token="gast")[1]["wahl"]["torwart"] == "1:1", "Wahl: gespeichert und geladen")

        def zaehlung():
            return ruf(aktion="abholen", code=code)[1]["wahl"]["zaehlung"]

        z = zaehlung()
        zusage(z["spieler"][0]["key"] == "1:7" and z["spieler"][0]["stimmen"] == 1 and z["torwart"][0]["name"] == "Halter",
               "Wahl: Steuerung holt Zählung ab")

        # Gesamtprüfung 22.12.2026 S1-1: Aufstellung ändert sich nach der Wahl
        def aufstellung(*spieler):
            return ruf(aktion="speichern", team="1", token="team",
                       players=[{"number": n, "name": name, "keeper": tw} for n, name, tw in spieler])[0]

        def namen():
            z = zaehlung()
            return [[(p["name"], p["number"], p["stimmen"]) for p in z[art]] for art in ("spieler", "torwart")]

        aufstellung((7, "Neuer", False), (10, "Probe", False), (12, "Halter", True))
        zusage(namen() == [[("Probe", 10, 1)], [("Halter", 12, 1)]], "Wahl: Stimme folgt dem Spieler zur neuen Nummer")
        aufstellung((7, "Neuer", False), (1, "Halter", False))
        w = ruf(aktion="laden", team="2", token="gast")[1]["wahl"]
        zusage(namen() == [[], []] and w["spieler"] == "" and w["verfallen"] == ["spieler", "torwart"],
               "Wahl: Spieler fehlt / kein Torhüter mehr: zählt für niemanden, Mannschaft erfährt es")
        aufstellung((7, "Probe", False), (1, "Halter", True))
        zusage(namen() == [[("Probe", 7, 1)], [("Halter", 1, 1)]], "Wahl: Aufstellung wieder wie vorher: Stimme gilt wieder")
        # Stimmen von vor dem 22.12.2026 (ohne Namen) gelten weiter und wandern bei Änderungen auch nicht
        alt = os.path.join(daten, "wahl.json")
        open(alt, "w", encoding="utf-8").write('{"2":{"spieler":"1:7","torwart":"1:1","zeit":1}}')
        zusage(namen() == [[("Probe", 7, 1)], [("Halter", 1, 1)]], "Wahl: alte Stimme ohne Namen gilt weiter")
        aufstellung((7, "Neuer", False), (10, "Probe", False), (1, "Halter", True))
        zusage(namen() == [[("Probe", 10, 1)], [("Halter", 1, 1)]], "Wahl: alte Stimme bleibt beim gewählten Spieler")
        open(alt, "w", encoding="utf-8").write('{"1":{"spieler":"1:7","torwart":"1:1","zeit":1}}')
        zusage(namen() == [[], []] and ruf(aktion="laden", team="1", token="team")[1]["wahl"]["verfallen"] == ["spieler", "torwart"]
               and "1:7" in open(alt, encoding="utf-8").read(), "Wahl: alte Stimme für eigene Spieler zählt nicht, bleibt gespeichert")
        aufstellung((7, "Probe", False), (1, "Halter", True))
        zusage("kandidaten" not in json.dumps(ruf()[1]) and "Halter" not in json.dumps(ruf()[1]),
               "Wahl: Namen nicht im öffentlichen Stand")
        # Testseite: ohne Teamlink, getrennt von den echten Aufstellungen
        zusage(ruf(aktion="test_speichern", team="1", players=[{"number": 9, "name": "Testi", "keeper": True}])[0] == 200,
               "Test: Aufstellung ohne Teamlink gespeichert")
        zusage(ruf(aktion="test_speichern", team="5", players=[{"number": 9, "name": "Testi"}])[0] == 403,
               "Test: unbekannte Mannschaft abgewiesen")
        zusage(ruf(aktion="test_waehlen", team="2", spieler="1:9", torwart="1:9")[0] == 200
               and ruf(aktion="test_waehlen", team="1", spieler="1:9", torwart="1:9")[0] == 400, "Test: Wahl gespeichert, eigene Spieler nicht")
        zusage(ruf(aktion="laden", team="1", token="team")[1]["players"][0]["number"] == 1
               and ruf(aktion="test_laden", team="1")[1]["players"][0]["name"] == "Testi", "Test: echte und Test-Aufstellung getrennt")
        ab = ruf(aktion="abholen", code=code)[1]
        zusage("Testi" not in json.dumps(ab["aufstellungen"]) and "Testi" not in json.dumps(ab["wahl"])
               and ab["test_aufstellungen"]["1"]["players"][0]["name"] == "Testi"
               and ab["test_wahl"]["zaehlung"]["torwart"][0]["key"] == "1:9", "Test: Steuerung holt Testdaten getrennt ab")
        zusage(ruf(aktion="test_laden", team="1", token="falsch")[0] == 200 and ruf(aktion="laden", team="1")[0] == 403,
               "Test: echte Aufstellung weiter nur mit Teamlink")
        final = dict(stand, matches=[{"home": 1, "away": 2} for _ in range(15)] + [{"home": 1, "away": 2, "started": True}])
        ruf(aktion="stand", code=code, stand=final, teamcodes=teamcodes)
        zusage(ruf(aktion="waehlen", team="2", token="gast", spieler="1:7", torwart="1:1")[0] == 409
               and ruf(aktion="laden", team="2", token="gast")[1]["wahl_zu"] is True, "Wahl: ab Anpfiff des Finales geschlossen")
        zusage(ruf(aktion="test_speichern", team="1", players=[{"number": 3, "name": "Testa"}])[0] == 200
               and ruf(aktion="test_waehlen", team="2", spieler="1:3", torwart="")[0] == 200, "Test: nie gesperrt")
        pfad = os.path.join(daten, "tipps.json")
        zusage(os.path.exists(pfad), "Daten liegen im Wegwerf-Ordner")
        open(pfad, "w", encoding="utf-8").write('{"spieler":')
        zusage(laden(0) == 500, "kaputte Datei: Serverfehler statt „nicht gefunden“")
        zusage(ruf(aktion="tipps_leeren", code=code)[0] == 200 and laden(0) == 403, "Tipps geleert")
    finally:
        server.terminate()
        server.wait()
        shutil.rmtree(ordner, ignore_errors=True)
    sys.exit(1 if fehler else 0)


main()
