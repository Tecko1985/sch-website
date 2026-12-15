// Live-Ergebnisse auf den Turnierseiten (seiten/turnier-*.html, werkzeuge/turniere.py).
// Daten: ticker.json auf dem Branch "live" (werkzeuge/live.py, Feld "turniere": je meinturnierplan-Link
// alle Spiele mit Ergebnis, Tabellen, Endstand). Der Browser fragt nur bei GitHub an, nie bei meinturnierplan.
// Jeder Turnierabschnitt trägt data-mtp="<Link>", jedes Spiel data-nr="<Spielnummer>".
// Ohne Daten (kein Turnier läuft, GitHub nicht erreichbar) bleibt die Seite, wie sie gebaut wurde.
(function () {
  // Livestream (Twitch) erst auf Klick laden: vorher gehen keine Daten an Twitch.
  Array.prototype.forEach.call(document.querySelectorAll('.lw-stream-box[data-kanal]'), function (box) {
    var knopf = box.querySelector('button');
    if (!knopf) return;
    knopf.addEventListener('click', function () {
      var f = document.createElement('iframe');
      f.src = 'https://player.twitch.tv/?channel=' + encodeURIComponent(box.getAttribute('data-kanal')) +
        '&parent=' + encodeURIComponent(location.hostname) + '&autoplay=true&muted=false';
      f.title = 'Livestream auf Twitch';
      f.allow = 'autoplay; fullscreen';
      f.allowFullscreen = true;
      box.innerHTML = '';
      box.classList.add('laeuft');
      box.appendChild(f);
    });
  });

  var teile = document.querySelectorAll('[data-mtp]');
  if (!teile.length) return;

  var API = 'https://api.github.com/repos/Tecko1985/sch-website/contents/ticker.json?ref=live';
  var ROH = 'https://raw.githubusercontent.com/Tecko1985/sch-website/live/ticker.json';
  var TAKT = 60000;
  var apiGesperrt = false;

  function holen() {
    var roh = function () { return fetch(ROH).then(function (r) { if (!r.ok) throw r.status; return r.json(); }); };
    if (apiGesperrt) return roh();
    return fetch(API, { headers: { Accept: 'application/vnd.github.raw' } }).then(function (r) {
      if (r.status === 404) return null;
      if (!r.ok) { apiGesperrt = true; return roh(); }
      return r.json();
    }).catch(function () { apiGesperrt = true; return roh().catch(function () { return null; }); });
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function istSch(name) {
    return (/Heiligenstadt/.test(name) && /SC 1911/.test(name)) || /^1\. SCH /.test(name);
  }

  function spiele(teil, daten) {
    (daten.spiele || []).forEach(function (s) {
      var li = teil.querySelector('li[data-nr="' + s.nr + '"]');
      if (!li) return;
      // K.-o.-Runde: Platzhalter („1. Gruppe …“, „Sieger Spiel 21“) durch die feststehenden Mannschaften ersetzen
      var namen = li.querySelectorAll('.tm-gegner > span');
      if (namen.length === 2) {
        [s.heim, s.gast].forEach(function (n, i) {
          if (n && n !== '–' && namen[i].textContent !== n) namen[i].textContent = n;
        });
      }
      if (!s.tore) return;
      var info = li.querySelector('.tm-info');
      if (!info) return;
      var wir = li.classList.contains('heim');
      var text = s.tore[0] + ' : ' + s.tore[1];
      var marke = info.querySelector('em.tm-marke');
      if (marke && marke.textContent === text) return;
      if (!marke) { marke = document.createElement('em'); info.insertBefore(marke, info.firstChild); }
      marke.className = 'tm-marke' + (wir ? '' : ' aus');
      marke.textContent = text;
    });
  }

  function tabellen(teil, daten) {
    var tabs = teil.querySelectorAll('table.tm-tabelle');
    (daten.tabellen || []).forEach(function (t, i) {
      var tab = tabs[i];
      if (!tab || !t[1] || !t[1].length) return;
      var koerper = tab.querySelector('tbody');
      koerper.innerHTML = t[1].map(function (z) {
        return '<tr' + (istSch(z[1]) ? ' class="tm-wir"' : '') + '><td>' + esc(z[0]) + '</td><td>' + esc(z[1]) +
          '</td><td>' + esc(z[2]) + '</td><td>' + esc(z[3]) + '</td><td><b>' + esc(z[4]) + '</b></td></tr>';
      }).join('');
    });
  }

  function hinweis(teil, zeit) {
    var p = teil.querySelector('.tm-livestand');
    if (!p) {
      p = document.createElement('p');
      p.className = 'tm-livestand';
      var ziel = teil.querySelector('.tm-gruppen') || teil.querySelector('.tm-liste');
      if (!ziel) return;
      ziel.parentNode.insertBefore(p, ziel);
    }
    var d = new Date(zeit);
    var uhr = isNaN(d) ? '' : d.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Berlin' });
    // ticker.json behält den letzten Stand auch nach dem Turnier: ab dem nächsten Tag nicht mehr „live“, sondern mit Datum (S1-7)
    var tag = function (x) { return x.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'Europe/Berlin' }); };
    if (uhr && tag(d) !== tag(new Date())) { p.textContent = 'Ergebnisse · Stand ' + tag(d) + ', ' + uhr + ' Uhr'; return; }
    p.innerHTML = '<span class="tm-livepunkt" aria-hidden="true"></span>Live-Ergebnisse' + (uhr ? ' · Stand ' + esc(uhr) + ' Uhr' : '');
  }

  function zeigen(inhalt) {
    var tur = inhalt && inhalt.turniere;
    if (!tur) return;
    Array.prototype.forEach.call(teile, function (teil) {
      var daten = tur[teil.getAttribute('data-mtp')];
      if (!daten) return;
      try {
        spiele(teil, daten);
        tabellen(teil, daten);
        hinweis(teil, inhalt.aktualisiert);
      } catch (_) { /* Seite bleibt, wie sie ist */ }
    });
  }

  function runde() {
    holen().then(zeigen).catch(function () {});
  }
  runde();
  setInterval(function () { if (!document.hidden) runde(); }, TAKT);
})();
