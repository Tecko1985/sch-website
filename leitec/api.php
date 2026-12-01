<?php
// Leitec Cup 2027 (01.12.2026): Verbindung zwischen der Leinwandsteuerung am Stadion-Mac und der Website.
//  - Die Steuerung schickt den Turnierstand (Mannschaften, Spiele, Ergebnisse, Tabellen, laufendes Spiel)
//    und je Mannschaft einen SHA-256 ihres Teamlink-Codes (Aktion "stand", nur mit Abholcode).
//  - seiten/leitec-cup.html liest den Stand öffentlich (GET, ohne Codes).
//  - seiten/leitec-aufstellung.html: Mannschaften laden/speichern ihre Aufstellung mit ihrem Teamlink-Code
//    (Aktionen "laden"/"speichern"); gesperrt, sobald die Mannschaft ihr erstes Spiel begonnen hat.
//  - Die Steuerung holt die Aufstellungen ab (Aktion "abholen", nur mit Abholcode).
// Aufstellungen (Spielernamen) sind NICHT öffentlich. Daten außerhalb des Webordners in ~/leitec-daten
// (wie die Besucherstatistik), damit der Upload (rsync --delete) sie nicht löscht.
// Der Abholcode liegt nur auf dem Mac (LEITEC-CUP/webseite_code.txt); hier steht nur sein SHA-256.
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

function lies($datei) {
  if (!is_file($datei)) return array();
  $d = json_decode((string)@file_get_contents($datei), true);
  return is_array($d) ? $d : array();
}

function schreib($datei, $daten) {
  $tmp = $datei . '.tmp' . getmypid();
  if (@file_put_contents($tmp, json_encode($daten, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE), LOCK_EX) === false) antwort(500, array('fehler' => 'Speichern nicht möglich'));
  @chmod($tmp, 0600);
  if (!@rename($tmp, $datei)) antwort(500, array('fehler' => 'Speichern nicht möglich'));
}

function code_ok($code) { return is_string($code) && $code !== '' && hash_equals(CODE_SHA256, hash('sha256', $code)); }

$ordner = datenordner();
if ($ordner === '') antwort(500, array('fehler' => 'Kein beschreibbarer Datenordner auf dem Server'));
$STAND = $ordner . '/stand.json';
$TEAMS = $ordner . '/teams.json';
$AUFST = $ordner . '/aufstellungen.json';

$methode = $_SERVER['REQUEST_METHOD'] ?? '';
if ($methode === 'GET') {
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
if ($aktion === 'stand' || $aktion === 'abholen' || $aktion === 'leeren') {
  if (!code_ok($d['code'] ?? '')) antwort(403, array('fehler' => 'Zugriff verweigert'));
  if ($aktion === 'abholen') antwort(200, array('aufstellungen' => lies($AUFST)));
  if ($aktion === 'leeren') { @unlink($AUFST); @unlink($TEAMS); @unlink($STAND); antwort(200, array('ok' => true)); }
  $stand = $d['stand'] ?? null;
  $codes = $d['teamcodes'] ?? null;
  if (!is_array($stand) || !is_array($codes)) antwort(400, array('fehler' => 'Stand fehlt'));
  $teams = array();
  foreach ($codes as $id => $h) {
    if (preg_match('/^[0-9]{1,2}$/', (string)$id) && preg_match('/^[0-9a-f]{64}$/', (string)$h)) $teams[(string)$id] = (string)$h;
  }
  $stand['aktualisiert'] = time();
  schreib($STAND, $stand);
  schreib($TEAMS, $teams);
  antwort(200, array('ok' => true));
}

// ---------------------------------------------------------------- Mannschaften (Teamlink)
if ($aktion === 'laden' || $aktion === 'speichern') {
  $id = (string)($d['team'] ?? '');
  $token = (string)($d['token'] ?? '');
  $teams = lies($TEAMS);
  if (!preg_match('/^[0-9]{1,2}$/', $id) || !isset($teams[$id]) || $token === '' || !hash_equals($teams[$id], hash('sha256', $token))) {
    usleep(300000);
    antwort(403, array('fehler' => 'Ungültiger Teamlink. Bitte den Link der Turnierleitung verwenden.'));
  }
  $stand = lies($STAND);
  $name = '';
  foreach (($stand['teams'] ?? array()) as $t) { if ((string)($t['id'] ?? '') === $id) $name = (string)($t['name'] ?? ''); }
  $gesperrt = false;
  foreach (($stand['matches'] ?? array()) as $m) {
    if (!empty($m['started']) && ((string)($m['home'] ?? '') === $id || (string)($m['away'] ?? '') === $id)) $gesperrt = true;
  }
  $alle = lies($AUFST);
  if ($aktion === 'laden') {
    $eigen = $alle[$id]['players'] ?? array();
    antwort(200, array('name' => $name, 'players' => $eigen, 'gesperrt' => $gesperrt, 'zeit' => $alle[$id]['zeit'] ?? null));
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
  $fh = @fopen($AUFST, 'c+');
  if (!$fh || !flock($fh, LOCK_EX)) antwort(500, array('fehler' => 'Speichern nicht möglich'));
  $inhalt = stream_get_contents($fh);
  $alle = $inhalt ? json_decode($inhalt, true) : array();
  if (!is_array($alle)) $alle = array();
  $alle[$id] = array('players' => $sauber, 'zeit' => time());
  ftruncate($fh, 0); rewind($fh);
  fwrite($fh, json_encode($alle, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE));
  fflush($fh); flock($fh, LOCK_UN); fclose($fh);
  @chmod($AUFST, 0600);
  antwort(200, array('ok' => true, 'players' => $sauber));
}

antwort(400, array('fehler' => 'Unbekannte Aktion'));
