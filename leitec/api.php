<?php
// Leitec Cup 2027 (01.12.2026): Verbindung zwischen der Leinwandsteuerung am Stadion-Mac und der Website.
//  - Die Steuerung schickt den Turnierstand (Mannschaften, Spiele, Ergebnisse, Tabellen, laufendes Spiel)
//    und je Mannschaft einen SHA-256 ihres Teamlink-Codes (Aktion "stand", nur mit Abholcode).
//  - seiten/leitec-cup.html liest den Stand öffentlich (GET, ohne Codes).
//  - seiten/leitec-aufstellung.html: Mannschaften laden/speichern ihre Aufstellung mit ihrem Teamlink-Code
//    (Aktionen "laden"/"speichern"); gesperrt, sobald die Mannschaft ihr erstes Spiel begonnen hat.
//  - Die Steuerung holt die Aufstellungen ab (Aktion "abholen", nur mit Abholcode).
//  - Tippspiel (seiten/leitec-tippspiel.html, kostenlos, ab 18): Anmeldung nur mit Spitzname (keine Kontaktdaten),
//    Tipps bis zum Anpfiff des Spiels laut letztem Stand der Steuerung; die Steuerung holt die Tipps mit "abholen"
//    ab, rechnet die Rangliste und schickt sie (nur Spitzname/Punkte) mit dem Stand zurück. Zeitstempel je Tipp,
//    damit die Steuerung Tipps nach dem echten Anpfiff verwerfen kann.
// Aufstellungen (Spielernamen) sind NICHT öffentlich. Daten außerhalb des Webordners in ~/leitec-daten
// (wie die Besucherstatistik), damit der Upload (rsync --delete) sie nicht löscht.
// Der Abholcode liegt nur auf dem Mac (LEITEC-CUP/webseite_code.txt); hier steht nur sein SHA-256.
// Testlauf (18.12.2026): Schickt die Steuerung den Stand mit "testlauf": true (Schalter in der Steuerung),
//   wird er NICHT veröffentlicht – Website, Tippspiel und die Canva-Automatik lesen weiter den echten Stand.
//   Der Teststand landet nur in stand-test.json und ist mit GET ?test=1 zum Prüfen abrufbar.
// Wahl (19.12.2026): Über ihren Teamlink wählen die Mannschaften den besten Spieler und den besten Torwart,
//   jederzeit bis zum Anpfiff des Finales (Spiel 15). Wählbar sind nur Spieler aus den gespeicherten Aufstellungen,
//   beim Torwart nur als Torhüter gekennzeichnete. Die Namen sehen nur Teamlink-Inhaber (nicht öffentlich);
//   die Steuerung holt Stimmen und Zählung mit "abholen" ab.
//   Seit 22.12.2026: Gewählt werden nur Spieler ANDERER Mannschaften. Zur Stimme wird der Name gemerkt; sie gilt für diesen
//   Spieler, auch wenn er eine andere Nummer bekommt, und nie für einen anderen, der seine Nummer übernimmt.
// Testseite (20.12.2026): seiten/leitec-aufstellung-test.html speichert über "test_laden"/"test_speichern"/"test_waehlen"
//   OHNE Teamlink in eigene Dateien (aufstellungen-test.json, wahl-test.json). Diese Daten landen NIE in den echten
//   Aufstellungen; "abholen" liefert sie getrennt als "test_aufstellungen"/"test_wahl", die Steuerung nutzt sie nur im Testlauf.
// Freigegeben im Job "hetzner" (seite.yml) mit festem SHA-256 – nach jeder Änderung dort eintragen.

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');

const CODE_SHA256 = 'ab248eb3ee9f4fc9834294f7425fdd7e66feb2b495e69f1138cb3d7cf88ebe3b';

function antwort($code, $daten) { http_response_code($code); echo json_encode($daten, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE); exit; }

function datenordner() {
  $kandidaten = array();
  $home = getenv('HOME');
  if ($home) $kandidaten[] = rtrim($home, '/');
  $konto = get_current_user();
  if ($konto) $kandidaten[] = '/usr/home/' . $konto;
  $kandidaten[] = dirname(__DIR__, 2);
  foreach ($kandidaten as $basis) {
    if (!@is_dir($basis) || strpos($basis, '/usr/www/') === 0) continue;
    $ordner = $basis . '/leitec-daten';
    if (@is_dir($ordner) || @mkdir($ordner, 0700, true)) {
      if (@is_writable($ordner)) return $ordner;
    }
  }
  return '';
}

// Eine vorhandene, aber nicht lesbare Datei ist ein Serverfehler und nie "leer": sonst meldet das Tippspiel
// "Teilnahme nicht gefunden" (403) und die Seite löscht den Zugang vom Handy (S1-4, 15.12.2026).
function lies($datei) {
  if (!is_file($datei)) return array();
  $inhalt = @file_get_contents($datei);
  if ($inhalt === '') return array();
  $d = ($inhalt === false) ? null : json_decode($inhalt, true);
  if (!is_array($d)) antwort(500, array('fehler' => 'Daten gerade nicht lesbar. Bitte gleich noch einmal versuchen.'));
  return $d;
}

// Erst vollständig daneben schreiben, dann umbenennen: Leser (ohne Sperre) sehen immer den alten oder den neuen Stand
function schreib($datei, $daten) {
  $json = json_encode($daten, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
  $tmp = $datei . '.tmp' . getmypid();
  if ($json === false || @file_put_contents($tmp, $json, LOCK_EX) === false) { @unlink($tmp); antwort(500, array('fehler' => 'Speichern nicht möglich')); }
  @chmod($tmp, 0600);
  if (!@rename($tmp, $datei)) { @unlink($tmp); antwort(500, array('fehler' => 'Speichern nicht möglich')); }
}

// Sperre in einer eigenen Datei, weil die Datendatei beim Umbenennen ausgetauscht wird.
// Die .lock-Datei bleibt leer liegen und darf nicht gelöscht werden. Beim Ende des Aufrufs gibt PHP sie frei.
function sperre($datei) {
  $fh = @fopen($datei . '.lock', 'c');
  if (!$fh || !flock($fh, LOCK_EX)) antwort(500, array('fehler' => 'Speichern nicht möglich'));
  @chmod($datei . '.lock', 0600);
  return $fh;
}

function loesche($datei) {
  $fh = sperre($datei);
  @unlink($datei);
  flock($fh, LOCK_UN); fclose($fh);
}

function tipps_ohne_codes($spieler) {
  $aus = array();
  foreach ($spieler as $id => $s) { unset($s['hash']); $aus[$id] = $s; }
  return $aus;
}

// Datei sperren, lesen, ändern lassen, schreiben (für gleichzeitige Tipps vieler Handys)
function aendern($datei, $fn) {
  $fh = sperre($datei);
  $d = lies($datei);
  try { $erg = $fn($d); } catch (Exception $e) { flock($fh, LOCK_UN); fclose($fh); antwort(400, array('fehler' => $e->getMessage())); }
  schreib($datei, $d);
  flock($fh, LOCK_UN); fclose($fh);
  return $erg;
}

function kurz($s) { $s = function_exists('mb_strtolower') ? mb_strtolower($s, 'UTF-8') : strtolower($s); return preg_replace('/[^\p{L}\p{N}]/u', '', $s); }

function code_ok($code) { return is_string($code) && $code !== '' && hash_equals(CODE_SHA256, hash('sha256', $code)); }

$ordner = datenordner();
if ($ordner === '') antwort(500, array('fehler' => 'Kein beschreibbarer Datenordner auf dem Server'));
$STAND = $ordner . '/stand.json';
$TEAMS = $ordner . '/teams.json';
$AUFST = $ordner . '/aufstellungen.json';
$TIPPS = $ordner . '/tipps.json';
$TEST  = $ordner . '/stand-test.json';
$WAHL  = $ordner . '/wahl.json';
$AUFST_TEST = $ordner . '/aufstellungen-test.json';
$WAHL_TEST  = $ordner . '/wahl-test.json';

// Wählbare Spieler aus allen gespeicherten Aufstellungen, Schlüssel "Team:Nummer"
function kandidaten($aufst, $stand) {
  $namen = array();
  foreach (($stand['teams'] ?? array()) as $t) $namen[(string)($t['id'] ?? '')] = (string)($t['name'] ?? '');
  $liste = array();
  foreach ($aufst as $tid => $a) {
    $tid = (string)$tid;
    if (!isset($namen[$tid])) continue;
    foreach (($a['players'] ?? array()) as $p) {
      $k = $tid . ':' . (int)$p['number'];
      $liste[$k] = array('key' => $k, 'team' => $tid, 'teamname' => $namen[$tid], 'number' => (int)$p['number'],
        'name' => (string)$p['name'], 'keeper' => !empty($p['keeper']));
    }
  }
  return $liste;
}

function wahl_zu($stand) {
  $f = $stand['matches'][15] ?? array();
  return !empty($f['started']) || !empty($f['done']);
}

function gleicher_name($a, $b) { return $a === $b || (kurz($a) !== '' && kurz($a) === kurz($b)); }

// Für wen gilt eine gespeicherte Stimme jetzt? Schlüssel "Team:Nummer" oder '' (gilt nicht). $waehler: Nummer der wählenden Mannschaft
function wahl_schluessel($w, $art, $kand, $waehler) {
  $k = (string)($w[$art] ?? '');
  if ($k === '') return '';
  $team = substr($k, 0, (int)strpos($k, ':'));
  if ($team === (string)$waehler) return '';
  $name = $w[$art . '_name'] ?? null;
  if ($name === null) {
    $treffer = isset($kand[$k]) ? $k : '';  // Stimme von vor dem 22.12.2026, noch ohne Namen
  } elseif (isset($kand[$k]) && gleicher_name($kand[$k]['name'], $name)) {
    $treffer = $k;
  } else {
    $treffer = ''; $anzahl = 0;  // neue Rückennummer? Nur bei eindeutigem Namen in derselben Mannschaft
    foreach ($kand as $p) {
      if ($p['team'] === $team && gleicher_name($p['name'], $name)) { $treffer = $p['key']; $anzahl++; }
    }
    if ($anzahl !== 1) $treffer = '';
  }
  if ($treffer !== '' && $art === 'torwart' && !$kand[$treffer]['keeper']) return '';
  return $treffer;
}

// Stimmen, wie sie jetzt gelten (Format wie gespeichert, ohne Namen)
function wahl_gueltig($wahl, $kand) {
  $aus = array();
  foreach ($wahl as $id => $w) {
    $aus[$id] = array('spieler' => wahl_schluessel($w, 'spieler', $kand, $id), 'torwart' => wahl_schluessel($w, 'torwart', $kand, $id),
      'zeit' => $w['zeit'] ?? null);
  }
  return $aus;
}

// Eigene Stimme für die Seite; "verfallen" nennt, was gewählt war und nicht mehr gilt
function wahl_eigene($w, $id, $kand) {
  $aus = wahl_gueltig(array($id => $w), $kand)[$id];
  $aus['verfallen'] = array();
  foreach (array('spieler', 'torwart') as $art) {
    if ((string)($w[$art] ?? '') !== '' && $aus[$art] === '') $aus['verfallen'][] = $art;
  }
  return $aus;
}

function ohne_team($kand, $id) {
  $aus = array();
  foreach ($kand as $k => $p) { if ($p['team'] !== (string)$id) $aus[$k] = $p; }
  return $aus;
}

// Vor dem Ändern einer Aufstellung: alten Stimmen für diese Mannschaft den bisherigen Namen mitgeben
function wahl_namen_merken($datei, $kand, $id) {
  $fehlt = function ($w, $art) use ($kand, $id) {
    $k = (string)($w[$art] ?? '');
    return !isset($w[$art . '_name']) && isset($kand[$k]) && $kand[$k]['team'] === (string)$id;
  };
  $noetig = false;
  foreach (lies($datei) as $w) { if ($fehlt($w, 'spieler') || $fehlt($w, 'torwart')) $noetig = true; }
  if (!$noetig) return;
  aendern($datei, function (&$wahl) use ($fehlt, $kand) {
    foreach ($wahl as $wid => $w) {
      foreach (array('spieler', 'torwart') as $art) {
        if ($fehlt($w, $art)) $wahl[$wid][$art . '_name'] = $kand[(string)$w[$art]]['name'];
      }
    }
    return true;
  });
}

// Stimmen zählen; nicht mehr gültige Stimmen (wahl_schluessel) zählen nicht
function wahl_zaehlung($wahl, $kand) {
  $z = array('spieler' => array(), 'torwart' => array());
  foreach (wahl_gueltig($wahl, $kand) as $w) {
    foreach (array('spieler', 'torwart') as $art) {
      $k = $w[$art];
      if ($k === '') continue;
      if (!isset($z[$art][$k])) $z[$art][$k] = array_merge($kand[$k], array('stimmen' => 0));
      $z[$art][$k]['stimmen']++;
    }
  }
  foreach (array('spieler', 'torwart') as $art) {
    $z[$art] = array_values($z[$art]);
    usort($z[$art], function ($a, $b) { return $b['stimmen'] - $a['stimmen']; });
  }
  return $z;
}

$methode = $_SERVER['REQUEST_METHOD'] ?? '';
if ($methode === 'GET') {
  if (isset($_GET['test'])) { $s = lies($TEST); antwort(200, $s ? $s : array('leer' => true, 'testlauf' => true)); }
  $s = lies($STAND);
  antwort(200, $s ? $s : array('leer' => true));
}
if ($methode !== 'POST') antwort(405, array('fehler' => 'Nicht erlaubt'));

$roh = (string)file_get_contents('php://input', false, null, 0, 400001);
if (strlen($roh) > 400000) antwort(413, array('fehler' => 'Zu viele Daten'));
$d = json_decode($roh, true);
if (!is_array($d)) antwort(400, array('fehler' => 'Ungültige Anfrage'));
$aktion = (string)($d['aktion'] ?? '');

// ---------------------------------------------------------------- Steuerung
if ($aktion === 'stand' || $aktion === 'abholen' || $aktion === 'leeren' || $aktion === 'tipps_leeren') {
  if (!code_ok($d['code'] ?? '')) antwort(403, array('fehler' => 'Zugriff verweigert'));
  if ($aktion === 'abholen') {
    $tp = lies($TIPPS); $wahl = lies($WAHL); $aufst = lies($AUFST);
    $ta = lies($AUFST_TEST); $tw = lies($WAHL_TEST); $st = lies($STAND);
    $kand = kandidaten($aufst, $st); $kand_test = kandidaten($ta, $st);
    antwort(200, array('aufstellungen' => $aufst, 'tipps' => tipps_ohne_codes($tp['spieler'] ?? array()),
      'wahl' => array('stimmen' => wahl_gueltig($wahl, $kand), 'zaehlung' => wahl_zaehlung($wahl, $kand)),
      'test_aufstellungen' => $ta,
      'test_wahl' => array('stimmen' => wahl_gueltig($tw, $kand_test), 'zaehlung' => wahl_zaehlung($tw, $kand_test))));
  }
  if ($aktion === 'tipps_leeren') { loesche($TIPPS); antwort(200, array('ok' => true)); }
  if ($aktion === 'leeren') { loesche($AUFST); @unlink($TEAMS); @unlink($STAND); loesche($TIPPS); loesche($WAHL); @unlink($TEST); loesche($AUFST_TEST); loesche($WAHL_TEST); antwort(200, array('ok' => true)); }
  $stand = $d['stand'] ?? null;
  $codes = $d['teamcodes'] ?? null;
  if (!is_array($stand) || !is_array($codes)) antwort(400, array('fehler' => 'Stand fehlt'));
  $teams = array();
  foreach ($codes as $id => $h) {
    if (preg_match('/^[0-9]{1,2}$/', (string)$id) && preg_match('/^[0-9a-f]{64}$/', (string)$h)) $teams[(string)$id] = (string)$h;
  }
  $stand['aktualisiert'] = time();
  if (!empty($d['testlauf']) || !empty($stand['testlauf'])) {
    // Testlauf: nichts veröffentlichen, echten Stand und Teamlinks unverändert lassen
    $stand['testlauf'] = true;
    schreib($TEST, $stand);
    antwort(200, array('ok' => true, 'testlauf' => true, 'veroeffentlicht' => false));
  }
  unset($stand['testlauf']);
  schreib($STAND, $stand);
  schreib($TEAMS, $teams);
  antwort(200, array('ok' => true, 'testlauf' => false, 'veroeffentlicht' => true));
}

// ---------------------------------------------------------------- Mannschaften (Teamlink)
$test = in_array($aktion, array('test_laden', 'test_speichern', 'test_waehlen'), true);
if ($test) { $aktion = substr($aktion, 5); $AUFST = $AUFST_TEST; $WAHL = $WAHL_TEST; }
if ($aktion === 'laden' || $aktion === 'speichern' || $aktion === 'waehlen') {
  $id = (string)($d['team'] ?? '');
  $token = (string)($d['token'] ?? '');
  $teams = lies($TEAMS);
  if (!preg_match('/^[0-9]{1,2}$/', $id) || !isset($teams[$id]) || (!$test && ($token === '' || !hash_equals($teams[$id], hash('sha256', $token))))) {
    usleep(300000);
    antwort(403, array('fehler' => $test ? 'Diese Mannschaft gibt es nicht.' : 'Ungültiger Teamlink. Bitte den Link der Turnierleitung verwenden.'));
  }
  $stand = lies($STAND);
  $name = '';
  foreach (($stand['teams'] ?? array()) as $t) { if ((string)($t['id'] ?? '') === $id) $name = (string)($t['name'] ?? ''); }
  $gesperrt = false;
  foreach (($stand['matches'] ?? array()) as $m) {
    if (!empty($m['started']) && ((string)($m['home'] ?? '') === $id || (string)($m['away'] ?? '') === $id)) $gesperrt = true;
  }
  if ($test) $gesperrt = false;
  $alle = lies($AUFST);
  if ($aktion === 'laden') {
    $eigen = $alle[$id]['players'] ?? array();
    $wahl = lies($WAHL); $kand = kandidaten($alle, $stand);
    antwort(200, array('name' => $name, 'players' => $eigen, 'gesperrt' => $gesperrt, 'zeit' => $alle[$id]['zeit'] ?? null,
      'kandidaten' => array_values(ohne_team($kand, $id)), 'wahl' => isset($wahl[$id]) ? wahl_eigene($wahl[$id], $id, $kand) : null, 'wahl_zu' => !$test && wahl_zu($stand)));
  }
  if ($aktion === 'waehlen') {
    if (!$test && wahl_zu($stand)) antwort(409, array('fehler' => 'Die Wahl ist seit dem Anpfiff des Finales geschlossen.'));
    $kand = kandidaten($alle, $stand);
    $sp = (string)($d['spieler'] ?? ''); $tw = (string)($d['torwart'] ?? '');
    if (strpos($sp, $id . ':') === 0 || strpos($tw, $id . ':') === 0) antwort(400, array('fehler' => 'Eigene Spieler könnt ihr nicht wählen. Bitte Spieler anderer Mannschaften wählen.'));
    if ($sp !== '' && !isset($kand[$sp])) antwort(400, array('fehler' => 'Diesen Spieler gibt es in keiner Aufstellung (mehr). Bitte die Seite neu laden.'));
    if ($tw !== '' && (!isset($kand[$tw]) || !$kand[$tw]['keeper'])) antwort(400, array('fehler' => 'Bitte einen als Torhüter eingetragenen Spieler wählen.'));
    $spn = $sp === '' ? '' : $kand[$sp]['name']; $twn = $tw === '' ? '' : $kand[$tw]['name'];
    // Die Seite schickt den angezeigten Namen mit: hat die Nummer inzwischen ein anderer, zählt die Stimme nicht still für ihn
    if (($sp !== '' && isset($d['spieler_name']) && !gleicher_name($spn, (string)$d['spieler_name']))
      || ($tw !== '' && isset($d['torwart_name']) && !gleicher_name($twn, (string)$d['torwart_name'])))
      antwort(409, array('fehler' => 'Eine Aufstellung wurde inzwischen geändert. Bitte die Seite neu laden und noch einmal wählen.'));
    aendern($WAHL, function (&$w) use ($id, $sp, $tw, $spn, $twn) {
      if ($sp === '' && $tw === '') unset($w[$id]);
      else $w[$id] = array('spieler' => $sp, 'torwart' => $tw, 'spieler_name' => $spn, 'torwart_name' => $twn, 'zeit' => time());
      return true;
    });
    antwort(200, array('ok' => true));
  }
  if ($gesperrt) antwort(409, array('fehler' => 'Die Aufstellung ist nach dem ersten Anpfiff gesperrt. Bitte an die Turnierleitung wenden.'));
  $spieler = $d['players'] ?? null;
  if (!is_array($spieler) || count($spieler) > 30) antwort(400, array('fehler' => 'Höchstens 30 Spieler'));
  $sauber = array(); $nummern = array();
  foreach ($spieler as $p) {
    if (!is_array($p)) antwort(400, array('fehler' => 'Ungültige Zeile'));
    $nr = filter_var($p['number'] ?? null, FILTER_VALIDATE_INT, array('options' => array('min_range' => 1, 'max_range' => 99)));
    $n = trim(preg_replace('/\s+/u', ' ', (string)($p['name'] ?? '')));
    if (function_exists('mb_substr')) $n = mb_substr($n, 0, 80, 'UTF-8'); else $n = substr($n, 0, 80);
    if ($nr === false || $n === '') antwort(400, array('fehler' => 'Bitte bei jedem Spieler Rückennummer (1–99) und Namen eintragen.'));
    if (isset($nummern[$nr])) antwort(400, array('fehler' => 'Rückennummer ' . $nr . ' ist doppelt.'));
    $nummern[$nr] = true;
    $sauber[] = array('number' => $nr, 'name' => $n, 'keeper' => !empty($p['keeper']));
  }
  usort($sauber, function ($a, $b) { return ($a['keeper'] === $b['keeper']) ? $a['number'] - $b['number'] : ($a['keeper'] ? -1 : 1); });
  wahl_namen_merken($WAHL, kandidaten($alle, $stand), $id);
  aendern($AUFST, function (&$a) use ($id, $sauber) { $a[$id] = array('players' => $sauber, 'zeit' => time()); return true; });
  antwort(200, array('ok' => true, 'players' => $sauber));
}

// ---------------------------------------------------------------- Tippspiel
if (strpos($aktion, 'tipp_') === 0) {
  $stand = lies($STAND);
  $tp = $stand['tipp'] ?? null;
  if (!$stand || !is_array($tp)) antwort(409, array('fehler' => 'Das Tippspiel ist noch nicht freigeschaltet.'));
  $zu = !empty($tp['locked']);
  $jetzt = time();

  if ($aktion === 'tipp_anmelden') {
    if ($zu) antwort(409, array('fehler' => 'Das Tippspiel ist geschlossen.'));
    if (empty($d['ab18']) || empty($d['bedingungen'])) antwort(400, array('fehler' => 'Bitte bestätigen, dass du mindestens 18 Jahre alt bist und die Teilnahmebedingungen gelesen hast.'));
    $name = trim(preg_replace('/\s+/u', ' ', (string)($d['name'] ?? '')));
    $laenge = function_exists('mb_strlen') ? mb_strlen($name, 'UTF-8') : strlen($name);
    if ($laenge < 2 || $laenge > 24 || kurz($name) === '') antwort(400, array('fehler' => 'Bitte einen Spitznamen mit 2 bis 24 Zeichen eingeben.'));
    $ip = hash('sha256', 'leitec' . ($_SERVER['REMOTE_ADDR'] ?? '') . date('Y-m-d'));
    $token = rtrim(strtr(base64_encode(random_bytes(18)), '+/', '-_'), '=');
    $id = aendern($TIPPS, function (&$t) use ($name, $token, $ip, $jetzt) {
      if (!isset($t['spieler'])) $t['spieler'] = array();
      if (!isset($t['ip'])) $t['ip'] = array();
      if (count($t['spieler']) >= 3000) throw new Exception('Die maximale Teilnehmerzahl ist erreicht.');
      // großzügig: in der Halle teilen sich viele Handys einen Anschluss (WLAN, Mobilfunk-Sammeladressen)
      if (($t['ip'][$ip] ?? 0) >= 400) throw new Exception('Von diesem Anschluss gibt es heute schon sehr viele Anmeldungen. Bitte an die Turnierleitung wenden.');
      foreach ($t['spieler'] as $s) { if (kurz($s['name']) === kurz($name)) throw new Exception('Diesen Spitznamen gibt es schon. Bitte z. B. eine Zahl oder den Anfangsbuchstaben des Nachnamens ergänzen.'); }
      do { $id = bin2hex(random_bytes(3)); } while (isset($t['spieler'][$id]));
      $t['spieler'][$id] = array('name' => $name, 'hash' => hash('sha256', $token), 'tips' => array(), 'total' => null, 'zeit' => $jetzt);
      $t['ip'][$ip] = ($t['ip'][$ip] ?? 0) + 1;
      return $id;
    });
    antwort(200, array('ok' => true, 'id' => $id, 'token' => $token, 'name' => $name));
  }

  // alle weiteren Aktionen nur mit eigener Teilnahme
  $id = (string)($d['id'] ?? '');
  $token = (string)($d['token'] ?? '');
  $alle = lies($TIPPS);
  $ich = $alle['spieler'][$id] ?? null;
  if (!preg_match('/^[0-9a-f]{6}$/', $id) || !$ich || $token === '' || !hash_equals($ich['hash'], hash('sha256', $token))) {
    usleep(300000);
    antwort(403, array('fehler' => 'Teilnahme nicht gefunden. Bitte neu anmelden.'));
  }
  if ($aktion === 'tipp_laden') antwort(200, array('name' => $ich['name'], 'id' => $id, 'tips' => $ich['tips'], 'total' => $ich['total']));

  $spiele = $stand['matches'] ?? array();
  if ($aktion === 'tipp_setzen') {
    $nr = filter_var($d['spiel'] ?? null, FILTER_VALIDATE_INT, array('options' => array('min_range' => 0, 'max_range' => 15)));
    $m = ($nr === false) ? null : ($spiele[$nr] ?? null);
    if (!$m || $m['home'] === null || $m['away'] === null || !empty($m['started']) || !empty($m['done']) || $zu)
      antwort(409, array('fehler' => 'Für dieses Spiel kann nicht mehr getippt werden.'));
    $leer = (($d['heim'] ?? '') === '' || ($d['heim'] ?? null) === null) && (($d['gast'] ?? '') === '' || ($d['gast'] ?? null) === null);
    $h = filter_var($d['heim'] ?? null, FILTER_VALIDATE_INT, array('options' => array('min_range' => 0, 'max_range' => 30)));
    $g = filter_var($d['gast'] ?? null, FILTER_VALIDATE_INT, array('options' => array('min_range' => 0, 'max_range' => 30)));
    if (!$leer && ($h === false || $g === false)) antwort(400, array('fehler' => 'Bitte für beide Mannschaften eine Zahl von 0 bis 30 eintragen.'));
    if (!$leer && (string)$nr === '14' && !(($h === 1 && $g === 0) || ($h === 0 && $g === 1))) antwort(400, array('fehler' => 'Beim 9-Meter-Schießen bitte den Sieger wählen.'));
    aendern($TIPPS, function (&$t) use ($id, $nr, $h, $g, $leer, $jetzt) {
      if ($leer) unset($t['spieler'][$id]['tips'][(string)$nr]);
      else $t['spieler'][$id]['tips'][(string)$nr] = array($h, $g, $jetzt);
      return true;
    });
    antwort(200, array('ok' => true));
  }
  if ($aktion === 'tipp_tore') {
    $erstes = $spiele[0] ?? array();
    if (!empty($erstes['started']) || !empty($erstes['done']) || $zu) antwort(409, array('fehler' => 'Die Zusatzfrage ist seit dem ersten Anpfiff geschlossen.'));
    $leer = ($d['wert'] ?? '') === '' || ($d['wert'] ?? null) === null;
    $w = filter_var($d['wert'] ?? null, FILTER_VALIDATE_INT, array('options' => array('min_range' => 0, 'max_range' => 500)));
    if (!$leer && $w === false) antwort(400, array('fehler' => 'Bitte eine Zahl von 0 bis 500 eintragen.'));
    aendern($TIPPS, function (&$t) use ($id, $w, $leer, $jetzt) { $t['spieler'][$id]['total'] = $leer ? null : array($w, $jetzt); return true; });
    antwort(200, array('ok' => true));
  }
}

antwort(400, array('fehler' => 'Unbekannte Aktion'));
