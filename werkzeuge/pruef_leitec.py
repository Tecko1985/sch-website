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
        stand = {"tipp": {"locked": False}, "teams": [{"id": 1, "name": "Probe"}],
                 "matches": [{"home": 1, "away": 2} for _ in range(10)]}
        zusage(ruf(aktion="stand", code=code, stand=stand,
                   teamcodes={"1": hashlib.sha256(b"team").hexdigest()})[0] == 200, "Stand gespeichert")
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
