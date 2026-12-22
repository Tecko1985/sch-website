#!/usr/bin/env python3
"""Baut Impressum und Datenschutzerklärung der neuen Vereinsseite.

Aufruf (im Repo-Ordner):  python werkzeuge/rechtliches.py

Schreibt
- seiten/impressum.html        Impressum (Angaben wie auf der alten Seite, Stand WordPress 06.04.2026)
- seiten/datenschutz-neu.html  vollständige Datenschutzerklärung für die Zeit NACH dem Umzug
                               (Auslieferung vom Webspace bei Hetzner). Bis zum Umzug gilt
                               seiten/datenschutz.html (Vorschau auf GitHub Pages); am Umzugstag
                               ersetzt der Umzugs-Schalter sie durch diese Datei.
Rahmen (Kopf, Menü, Fußzeile) kommt aus seiten/datenschutz.html, damit beide aussehen wie die übrigen Seiten.
"""
import os
import re

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VORLAGE = "seiten/datenschutz.html"
STAND = "22.12.2026"

IMPRESSUM = """
<h2>Angaben gemäß § 5 DDG</h2>
<p>1. SC 1911 Heiligenstadt e.V.<br>Leineberg 2<br>37308 Heilbad Heiligenstadt</p>
<h2>Vertreten durch den Vorstand</h2>
<p>Thadäus König, Manuel Lubojanski, Christoph Rodenstock, Sebastian Möhlhenrich, Michael Apel</p>
<h2>Kontakt</h2>
<p>Telefon: +49 3606 612202<br>Telefax: +49 3606 509091<br>E-Mail: <a href="mailto:info@sc1911-heiligenstadt.de">info@sc1911-heiligenstadt.de</a></p>
<p>Erreicht ihr uns telefonisch nicht, schreibt uns gern eine Mail. Wir melden uns!</p>
<h2>Registereintrag</h2>
<p>Vereinsregister: Amtsgericht Heilbad Heiligenstadt<br>Vereinsregisternummer: 400083<br>LSB-Nr.: 150004</p>
<h2>Verbraucherstreitbeilegung</h2>
<p>Wir sind nicht bereit und nicht verpflichtet, an Streitbeilegungsverfahren vor einer Verbraucherschlichtungsstelle teilzunehmen.</p>
<h2>Haftung für Inhalte</h2>
<p>Als Diensteanbieter sind wir für eigene Inhalte auf diesen Seiten nach den allgemeinen Gesetzen verantwortlich. Wir sind jedoch nicht verpflichtet, übermittelte oder gespeicherte fremde Informationen zu überwachen oder nach Umständen zu forschen, die auf eine rechtswidrige Tätigkeit hinweisen. Verpflichtungen zur Entfernung oder Sperrung der Nutzung von Informationen nach den allgemeinen Gesetzen bleiben unberührt. Eine Haftung ist erst ab dem Zeitpunkt der Kenntnis einer konkreten Rechtsverletzung möglich. Sobald wir von einer Rechtsverletzung erfahren, entfernen wir den Inhalt umgehend.</p>
<h2>Haftung für Links</h2>
<p>Unsere Seite enthält Links zu Seiten anderer Anbieter, auf deren Inhalte wir keinen Einfluss haben. Für diese Inhalte ist der jeweilige Anbieter verantwortlich. Bei Bekanntwerden von Rechtsverletzungen entfernen wir solche Links umgehend.</p>
<h2>Urheberrecht</h2>
<p>Die Texte und Bilder auf dieser Seite unterliegen dem deutschen Urheberrecht. Vervielfältigung, Bearbeitung und Verbreitung außerhalb der Grenzen des Urheberrechts brauchen die schriftliche Zustimmung des Vereins bzw. der jeweiligen Urheber.</p>
<p><a href="datenschutz.html">Zur Datenschutzerklärung</a></p>
"""

DATENSCHUTZ = """
<p class="fb-lead">Hier steht, welche Daten beim Besuch dieser Seite anfallen, wofür wir sie brauchen und welche Rechte ihr habt. Kurz gesagt: keine Cookies (einzige Ausnahme: das Tippspiel zum Leitec® Cup), nur eine eigene Besucherzählung ohne IP-Adressen, nichts von Werbenetzwerken.</p>
<h2>1. Verantwortlich</h2>
<p>1. SC 1911 Heiligenstadt e.V.<br>Leineberg 2, 37308 Heilbad Heiligenstadt<br>Telefon: +49 3606 612202<br>E-Mail: <a href="mailto:info@sc1911-heiligenstadt.de">info@sc1911-heiligenstadt.de</a></p>
<p>Unseren Datenschutzbeauftragten erreicht ihr über dieselben Kontaktdaten.</p>
<h2>2. Aufruf der Seite</h2>
<p>Die Seite liegt auf einem Webserver der Hetzner Online GmbH, Industriestr. 25, 91710 Gunzenhausen, in Deutschland. Beim Aufruf schickt euer Browser technisch nötige Daten an den Server: IP-Adresse, Datum und Uhrzeit, die aufgerufene Seite, die Seite, von der ihr kommt, sowie Browser und Betriebssystem. Der Server speichert sie für begrenzte Zeit in Protokolldateien. Wir brauchen sie, um die Seite sicher und fehlerfrei auszuliefern und Angriffe zu erkennen (Art. 6 Abs. 1 lit. f DSGVO). Wir führen diese Daten nicht mit anderen zusammen. Hetzner arbeitet für uns als Auftragsverarbeiter nach Art. 28 DSGVO.</p>
<h2>3. Keine Cookies, eigene Besucherzählung</h2>
<p>Die Seite setzt keine Cookies. Einzige Ausnahme ist das Tippspiel zum Leitec® Cup (siehe unten). Schriften, Bilder und Skripte liegen auf unserem eigenen Webserver; beim Anschauen werden keine Inhalte von Google, Facebook oder anderen Anbietern nachgeladen. Ausnahmen stehen unten bei Newsletter, FuPa, Live-Ticker und Livestream.</p>
<p>Um zu sehen, welche Beiträge gelesen werden, zählen wir die Aufrufe mit einem eigenen Zähler auf unserem Webserver bei Hetzner. Beim Aufruf einer Seite schickt euer Browser dazu die Adresse der Seite, ob ihr von einer anderen Seite kommt, den Namen dieser Seite (zum Beispiel google.com, ohne genaue Adresse) und die Art des Geräts (Handy oder Computer) an den Server. Gespeichert werden davon nur Summen je Tag. Eure IP-Adresse, euer Browser oder eine Kennung werden dafür nicht gespeichert; es wird nichts in eurem Browser abgelegt, und die Zahlen lassen sich keiner Person zuordnen. Sie liegen nur bei uns und gehen an niemanden weiter. Rechtsgrundlage ist unser berechtigtes Interesse, unser Angebot an den Interessen unserer Mitglieder und Fans auszurichten (Art. 6 Abs. 1 lit. f DSGVO). Habt ihr im Browser „Do Not Track“ oder „Global Privacy Control“ eingeschaltet, zählen wir euch nicht.</p>
<p>Auf der Startseite fragt die Seite beim Laden unseren Serverdienst bei Cloudflare (siehe Newsletter), ob gerade ein Hinweis aktiv ist, etwa zu einem Fußballcamp. Die Seite „Fußballcamp“ fragt dort ebenso nach, welche Camps gerade angeboten werden. Dabei wird eure IP-Adresse übertragen, gespeichert wird nichts. Klickt ihr einen Hinweis weg, merkt sich euer Browser das für 7 Tage im lokalen Speicher (kein Cookie, es wird nichts an uns geschickt).</p>
<h2 id="newsletter">4. Newsletter</h2>
<p>Meldet ihr euch für unseren Newsletter an, speichern wir eure E-Mail-Adresse, freiwillig euren Vornamen und wann ihr euch angemeldet und bestätigt habt. Rechtsgrundlage ist eure Einwilligung (Art. 6 Abs. 1 lit. a DSGVO). Zuerst kommt eine Mail mit einem Bestätigungslink. Erst nach dem Klick seid ihr angemeldet. Klickt ihr nicht, löschen wir die Adresse nach 7 Tagen.</p>
<p>Als Dankeschön kann die Bestätigung Gutscheincodes unserer Partnerfirmen enthalten. Welcher Code das ist, speichern wir bei eurer Adresse; berechtigte Personen im Verein sehen ihn. Die Partner bekommen keine Daten von euch, nur eine Liste der Codes ohne Namen. Den Code löst ihr selbst bei ihnen ein. Damit der Newsletter-Kasten zeigen kann, welche Partner gerade etwas dazugeben, fragt die Startseite beim Laden unseren Serverdienst (siehe unten) nach dieser Liste; dabei wird eure IP-Adresse übertragen, gespeichert wird nichts.</p>
<p>Gespeichert werden die Daten auf dem Datenspeicher (Nextcloud) des Vereins bei einem Anbieter innerhalb der EU. Auf dem Weg dorthin laufen sie über einen Serverdienst von Cloudflare. Die Mails verschickt der Mail-Dienst Brevo. Betrieben wird das für den Verein von Clubdach (Michel Brunner, Heilbad Heiligenstadt) als Auftragsverarbeiter nach Art. 28 DSGVO. Bei Cloudflare und Brevo ist eine Übermittlung in Länder außerhalb der EU nicht ausgeschlossen. Die Liste sehen nur berechtigte Personen im Verein. Eine Weitergabe an Dritte findet nicht statt.</p>
<p>Abmelden könnt ihr euch jederzeit über den Link in jeder Mail. Dann löschen wir eure Adresse ganz. Einmal am Tag legen wir eine Sicherungskopie in einem Speicher bei Cloudflare in der EU ab; jede Kopie wird nach 30 Tagen gelöscht. Bis dahin kann eure Adresse dort noch stehen.</p>
<h2>5. FuPa erst nach Klick</h2>
<p>Tabellen, Spielpläne und Statistiken von FuPa laden wir erst, wenn ihr auf „FuPa-Inhalte laden“ klickt. Vorher geht keine Anfrage an FuPa. Nach dem Klick überträgt euer Browser Daten wie die IP-Adresse an die FuPa GmbH. Mehr dazu in der <a href="https://www.fupa.net/about/privacy-policy">Datenschutzerklärung von FuPa</a>.</p>
<h2>6. Live-Ticker</h2>
<p>Beim Öffnen der Startseite, der Seite „Liveticker“ und der Seiten zu unseren eigenen Turnieren mit Live-Ergebnissen fragt euer Browser bei GitHub nach, ob gerade ein Spiel oder Turnier läuft oder ansteht. Ist das so, fragt er etwa einmal pro Minute nach dem aktuellen Spielstand, solange die Seite offen ist. Dabei gehen eure IP-Adresse und technische Daten wie Browser und Uhrzeit an GitHub (GitHub, Inc., 88 Colin P. Kelly Jr. Street, San Francisco, USA, ein Unternehmen von Microsoft). Gespeichert wird bei uns nichts. Wir nutzen GitHub, damit der Ticker ohne eigenen Server laufend aktuell ist (Art. 6 Abs. 1 lit. f DSGVO). GitHub verarbeitet die Daten auch in den USA; GitHub ist nach dem EU-US Data Privacy Framework zertifiziert (Art. 45 DSGVO). Mehr dazu in der <a href="https://docs.github.com/de/site-policy/privacy-policies/github-general-privacy-statement">Datenschutzerklärung von GitHub</a>.</p>
<h2>7. Leitec® Cup: Tippspiel und Aufstellungen</h2>
<p>Macht ihr beim <a href="leitec-tippspiel.html">Tippspiel</a> mit, speichern wir auf unserem Webserver bei Hetzner euren Spitznamen, eure Tipps mit Zeitpunkt und einen Zugangscode. Das brauchen wir, damit ihr mitspielen könnt (Art. 6 Abs. 1 lit. b DSGVO). Spitzname, Punkte und Platz stehen öffentlich in der Rangliste auf der Seite und auf der LED-Wand in der Halle. Damit sich niemand massenhaft anmeldet, zählen wir die Anmeldungen je Anschluss und Tag; dafür speichern wir eine Prüfsumme der IP-Adresse, nicht die Adresse selbst und ohne Verbindung zu eurer Teilnahme (Art. 6 Abs. 1 lit. f DSGVO).</p>
<p>Euer Browser merkt sich auf eurem Gerät die Teilnahme und einen Vermerk, dass ihr schon mitgemacht habt: im lokalen Speicher und in einem Cookie, das nach höchstens 90 Tagen abläuft. So müsst ihr euch nicht erneut anmelden, und je Handy ist nur eine Teilnahme möglich. Alle Tippspiel-Daten auf dem Server löschen wir spätestens vier Wochen nach dem Turnier.</p>
<p>Die Mannschaften des Turniers tragen ihre Aufstellung (Rückennummer, Name, Torhüter) über einen eigenen Link selbst ein. Die Namen liegen auf demselben Webserver und stehen nicht öffentlich auf der Website. Abrufen können sie die Turnierleitung und, über ihren eigenen Link, die teilnehmenden Mannschaften: Jede sieht ihre eigene Aufstellung und für die Wahl auch Namen und Rückennummern aus den Aufstellungen der anderen. In der Halle erscheinen die Namen auf der LED-Wand (Art. 6 Abs. 1 lit. f DSGVO).</p>
<p>Über denselben Link wählt jede Mannschaft den besten Spieler und den besten Torwart des Turniers unter den Spielern der anderen Mannschaften. Dazu speichern wir auf dem Webserver, welche Mannschaft wen gewählt hat, mit Name, Rückennummer und Zeitpunkt. Wer die Stimme innerhalb der Mannschaft abgegeben hat, speichern wir nicht. Die Stimmen ruft die Turnierleitung ab und zählt sie aus; jede Mannschaft sieht über ihren Link nur ihre eigene Stimme (Art. 6 Abs. 1 lit. f DSGVO).</p>
<h2>8. Livestream erst nach Klick</h2>
<p>Auf manchen Turnierseiten gibt es einen Livestream über Twitch. Den Player laden wir erst, wenn ihr auf „Livestream starten“ klickt. Vorher geht keine Anfrage an Twitch. Nach dem Klick überträgt euer Browser Daten wie die IP-Adresse an Twitch (Twitch Interactive, Inc., USA, ein Unternehmen von Amazon); Twitch kann dabei auch Cookies setzen. Mehr dazu in der <a href="https://www.twitch.tv/p/de-de/legal/privacy-notice/">Datenschutzerklärung von Twitch</a>.</p>
<h2>9. Instagram-Beiträge</h2>
<p>Die neuesten Beiträge unserer beiden Instagram-Konten (@sc1911heiligenstadt und @sc1911heiligenstadt_nachwuchs) holen wir regelmäßig selbst über die Schnittstelle von Meta ab und legen Bilder und Text auf unserem Webserver ab. Beim Anschauen geht deshalb keine Anfrage an Instagram oder Meta. Ein Klick auf einen Beitrag öffnet zuerst eine Großansicht auf unserer Seite; auch dabei wird nichts von Instagram geladen. Erst der Link „Auf Instagram ansehen“ führt zu Instagram.</p>
<p>In der Großansicht gibt es Knöpfe zum Teilen über WhatsApp, Facebook und X. Das sind einfache Links: Erst wenn ihr einen davon anklickt, öffnet sich der jeweilige Dienst und erhält dabei die Adresse des Beitrags. „Link kopieren“ legt die Adresse nur in eurer Zwischenablage ab.</p>
<p>Gezeigt werden nur die neuesten Beiträge. Ältere Bilder heben wir nicht auf. Ein Beitrag, der auf Instagram gelöscht oder archiviert wird, verschwindet in der Regel nach wenigen Stunden auch hier.</p>
<h2>10. E-Mail an uns</h2>
<p>Schreibt ihr uns eine Mail, nutzen wir eure Angaben nur, um die Anfrage zu beantworten (Art. 6 Abs. 1 lit. b und f DSGVO). Wir löschen sie, wenn die Sache erledigt ist und keine Aufbewahrungspflicht besteht.</p>
<h2>11. Links zu anderen Seiten</h2>
<p>Links zu fussball.de, FuPa, Facebook, Instagram, WhatsApp, X, staige.tv oder den Shops öffnen fremde Seiten. Erst dann gelten deren Datenschutzregeln.</p>
<h2>12. Eure Rechte</h2>
<p>Ihr habt das Recht auf Auskunft (Art. 15 DSGVO), Berichtigung (Art. 16), Löschung (Art. 17), Einschränkung der Verarbeitung (Art. 18), Datenübertragbarkeit (Art. 20) und Widerspruch gegen Verarbeitungen auf Grundlage berechtigter Interessen (Art. 21). Eine Einwilligung, etwa für den Newsletter, könnt ihr jederzeit für die Zukunft widerrufen. Schreibt uns dazu an <a href="mailto:info@sc1911-heiligenstadt.de">info@sc1911-heiligenstadt.de</a>.</p>
<p>Ihr könnt euch außerdem bei einer Datenschutz-Aufsichtsbehörde beschweren, in Thüringen beim Thüringer Landesbeauftragten für den Datenschutz und die Informationsfreiheit (TLfDI), Häßlerstraße 8, 99096 Erfurt.</p>
<p class="sp-datum">Stand: __STAND__</p>
"""


def baue(vorlage, datei, titel, kicker, inhalt, beschreibung):
    t = vorlage
    t = re.sub(r"<title>.*?</title>", f"<title>{titel} · 1. SC 1911 Heiligenstadt</title>", t, count=1, flags=re.S)
    t = re.sub(r'(<meta name="description" content=")[^"]*', lambda m: m.group(1) + beschreibung, t, count=1)
    t = re.sub(r'(<meta property="og:title" content=")[^"]*', lambda m: m.group(1) + f"{titel} · 1. SC 1911 Heiligenstadt", t, count=1)
    t = re.sub(r'(<meta property="og:description" content=")[^"]*', lambda m: m.group(1) + beschreibung, t, count=1)
    t = re.sub(r'(<meta property="og:url" content="[^"]*/)seiten/[^"]*', lambda m: m.group(1) + "seiten/" + datei, t, count=1)
    held = (f'<div class="sch-reporthero sp-held"><img src="../assets/hero.jpg" alt=""><div><span>{kicker}</span>'
            f"<h1>{titel}</h1></div></div>")
    main = f'<main class="sch-report sp-seite">{held}<article class="sp-inhalt">\n{inhalt.strip()}\n</article>'
    t, n = re.subn(r'<main class="sch-report sp-seite">.*?</article>', lambda m: main, t, count=1, flags=re.S)
    if n != 1:
        raise SystemExit("Vorlage ohne <main class=\"sch-report sp-seite\">…</article>")
    with open(os.path.join(REPO, "seiten", datei), "w", encoding="utf-8", newline="\n") as f:
        f.write(t)
    print("seiten/" + datei)


def main():
    vorlage = open(os.path.join(REPO, VORLAGE), encoding="utf-8").read()
    baue(vorlage, "impressum.html", "Impressum", "Unser Verein", IMPRESSUM,
         "Impressum des 1. SC 1911 Heiligenstadt e.V.")
    baue(vorlage, "datenschutz-neu.html", "Datenschutzerklärung", "Unser Verein", DATENSCHUTZ.replace("__STAND__", STAND),
         "Datenschutzerklärung des 1. SC 1911 Heiligenstadt e.V.: Cookie nur beim Tippspiel, eigene Besucherzählung ohne IP-Adressen.")


if __name__ == "__main__":
    main()
