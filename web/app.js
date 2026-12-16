'use strict';
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let tab = 'uebersicht', daten = null, rohwerte = null;

function dauer(s){
  if (s === null || s === undefined) return '–';
  const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
  return h ? `${h} h ${String(m).padStart(2,'0')} min` : m ? `${m} min` : `${s} s`;
}
const zeit = t => t ? new Date(t * 1000).toLocaleString('de-DE', {day:'2-digit', month:'2-digit', hour:'2-digit', minute:'2-digit', second:'2-digit'}) : '–';
const feld = (name, wert) => (wert === null || wert === undefined || wert === '') ? '' : `<div><span>${name}</span><b>${esc(wert)}</b></div>`;

async function api(pfad, opt){
  const r = await fetch(pfad, opt);
  const d = await r.json();
  if (!r.ok) throw new Error(d.fehler || 'Fehler ' + r.status);
  return d;
}
const post = (pfad, body, typ) => api(pfad, {method:'POST', body,
  headers:{'X-Siemens-Dashboard':'1', 'Content-Type': typ || 'application/json'}});

function ring(prozent){
  const u = 2 * Math.PI * 56, p = prozent ?? 0;
  return `<svg class="ring" viewBox="0 0 132 132"><circle class="bahn" cx="66" cy="66" r="56"/>
    <circle class="wert" cx="66" cy="66" r="56" transform="rotate(-90 66 66)" stroke-dasharray="${u}" stroke-dashoffset="${u * (1 - p / 100)}"/>
    <text x="66" y="74" font-size="24">${prozent === null ? '–' : p + ' %'}</text></svg>`;
}

function spueler(g){
  const s = g.spueler;
  let gross = g.betrieb || '–', klein = '';
  if (s.restzeit !== null && s.programm_aktiv){
    gross = dauer(s.restzeit);
    const ende = new Date(Date.now() + s.restzeit * 1000).toLocaleTimeString('de-DE', {hour:'2-digit', minute:'2-digit'});
    klein = `Restzeit · fertig gegen ${ende}`;
  }
  if (s.startet_in !== null){ gross = dauer(s.startet_in); klein = 'bis zum Start'; }
  return `<div class="haupt">${ring(s.fortschritt)}<div><div class="gross">${esc(gross)}</div>
      <div class="klein">${esc(klein)}</div></div></div>
    <div class="kv">${feld(s.programm_aktiv ? 'Programm' : 'Gewählt', s.programm)}${feld('Phase', s.programm_aktiv ? s.phase : null)}
      ${feld('Tür', g.tuer)}${feld('Optionen', s.optionen.join(', '))}${feld('Strom', g.strom)}${feld('Spülgänge', s.zaehler)}</div>`;
}

function kochfeld(g){
  const k = g.kochfeld;
  const zonen = k.zonen.map(z => {
    const zeilen = [];
    if (z.aktiv){
      if (z.dauer) zeilen.push('seit ' + dauer(z.dauer));
      if (z.rest) zeilen.push('Timer ' + dauer(z.rest));
      if (z.aufheizen !== null) zeilen.push('Aufheizen ' + z.aufheizen + ' %');
      if (z.bratsensor) zeilen.push('Bratsensor ' + z.bratsensor);
      if (z.temperatur !== null) zeilen.push(z.temperatur + ' °C');
    }
    const stufe = z.stufe ?? (z.aktiv ? 'an' : '0');
    return `<div class="zone ${z.aktiv ? 'an' : ''}"><div class="platte">${esc(stufe === 'Boost' ? 'B' : stufe)}</div>
      <div class="txt"><b>Zone ${z.nr}</b>${z.aktiv ? zeilen.map(esc).join('<br>') : 'aus'}</div></div>`;
  }).join('');
  return `${zonen ? `<div class="zonen">${zonen}</div>` : '<div class="leer">Noch keine Kochzonen-Werte empfangen. Das Gerät meldet sie ggf. erst beim Kochen.</div>'}
    <div class="kv">${feld('Betrieb', g.betrieb)}${feld('Aktive Zonen', k.zonen.length ? k.aktive_zonen : null)}
      ${feld('Strom', g.strom)}${feld('Kindersicherung', g.kindersicherung === null ? null : (g.kindersicherung ? 'Ein' : 'Aus'))}
      ${feld('Lüftersteuerung', k.lueftung)}</div>`;
}

function karte(g){
  const ok = g.zustand === 'verbunden';
  const laeuft = ok && (g.art === 'kochfeld' ? g.kochfeld.aktive_zonen > 0 : g.betrieb_roh === 'Run');
  const status = ok ? '<span class="badge ok">verbunden</span>'
    : `<span class="badge ${g.zustand === 'getrennt' ? 'err' : 'warn'}">${esc(g.zustand)}</span>`;
  let inhalt = g.art === 'spueler' ? spueler(g) : g.art === 'kochfeld' ? kochfeld(g)
    : `<div class="gross">${esc(g.betrieb || '–')}</div>`;
  const meld = g.meldungen.map(m => `<span class="badge ${esc(m.stufe)}">${esc(m.text)}</span>`).join('');
  const hinweis = ok ? '' : `<p class="hinweis">${esc(g.fehler || 'Verbindung wird aufgebaut …')}
    ${g.gesehen ? 'Angezeigt wird der Stand von ' + zeit(g.gesehen) + '.' : ''}</p>`;
  return `<article class="panel ${laeuft ? 'laeuft' : ''} ${!ok && g.gesehen ? 'weg' : ''}">
    <div class="kopf"><div><h2>${esc(g.titel)}</h2><div class="sub">${esc(g.marke)} ${esc(g.modell)} · ${esc(g.host)}</div></div>${status}</div>
    <div class="inhalt">${inhalt}<div class="meldungen">${meld}</div></div>${hinweis}</article>`;
}

async function laden(){
  try {
    daten = await api('api/data');
    $('version').textContent = 'MK1 · v' + daten.version;
    $('uhr').textContent = new Date().toLocaleTimeString('de-DE');
    $('banner').hidden = !daten.demo;
    $('banner').textContent = 'Demo-Modus: nachgebildete Geräte, keine echten Daten.';
    $('karten').innerHTML = daten.geraete.length ? daten.geraete.map(karte).join('')
      : '<div class="panel"><h2>Noch kein Gerät</h2><div class="leer">Unter „Einstellungen“ die Profil-ZIP importieren.</div></div>';
    if (tab === 'verlauf') await verlauf();
    if (tab === 'werte') { rohwerte = await api('api/werte'); zeigeWerte(); }
  } catch (e) {
    $('banner').hidden = false;
    $('banner').textContent = 'Keine Verbindung zum Dashboard-Programm.';
  }
}

async function verlauf(){
  const d = await api('api/verlauf');
  $('ereignisse').innerHTML = d.eintraege.length ? '<table class="tbl">' + d.eintraege.map(e =>
    `<tr><td class="z">${zeit(e.zeit)}</td><td>${esc(e.geraet)}</td><td class="w">${esc(e.text)}</td></tr>`).join('') + '</table>'
    : '<div class="leer">Noch keine Ereignisse.</div>';
}

function zeigeWerte(){
  if (!rohwerte) return;
  const q = $('suche').value.toLowerCase();
  $('rohwerte').innerHTML = rohwerte.geraete.map(g => `<div class="panel"><h2>${esc(g.titel)}</h2><table class="tbl">` +
    g.werte.filter(w => w.name.toLowerCase().includes(q)).map(w =>
      `<tr><td>${esc(w.name)}</td><td class="w">${esc(typeof w.wert === 'object' ? JSON.stringify(w.wert) : w.wert)}</td><td class="z">${zeit(w.zeit)}</td></tr>`).join('') +
    '</table></div>').join('');
}

function meldung(el, text, art){ el.textContent = text; el.className = 'msg ' + (art || ''); }

async function geraeteliste(){
  const d = await api('api/geraete');
  $('geraeteliste').innerHTML = d.geraete.map(g => `<div class="panel" data-id="${esc(g.id)}">
    <h2>${esc(g.typ)} · ${esc(g.marke)} ${esc(g.modell)}</h2>
    <div class="f"><label>Anzeigename<input class="name" value="${esc(g.name)}" maxlength="40" placeholder="automatisch"></label>
      <label>IP-Adresse oder Gerätename<input class="host" value="${esc(g.host)}"></label></div>
    <div class="acts"><button class="btn pri sp">Speichern und verbinden</button><button class="btn dng weg">Entfernen</button>
      <span class="msg">Verschlüsselung: ${esc(g.art)}</span></div></div>`).join('');
  document.querySelectorAll('#geraeteliste .panel').forEach(p => {
    const msg = p.querySelector('.msg');
    p.querySelector('.sp').onclick = async () => {
      try {
        await post('api/geraet', JSON.stringify({id: p.dataset.id, host: p.querySelector('.host').value, name: p.querySelector('.name').value}));
        meldung(msg, 'Gespeichert, verbinde …', 'ok'); laden();
      } catch (e) { meldung(msg, e.message, 'err'); }
    };
    p.querySelector('.weg').onclick = async () => {
      if (!confirm('Gerät und Schlüssel aus dem Dashboard entfernen?')) return;
      try { await post('api/entfernen', JSON.stringify({id: p.dataset.id})); geraeteliste(); laden(); }
      catch (e) { meldung(msg, e.message, 'err'); }
    };
  });
}

async function kontostatus(){
  let s;
  try { s = await api('api/konto/status'); }
  catch (e) { setTimeout(kontostatus, 3000); return; }
  if (s.zustand === 'laedt') meldung($('kontomsg'), 'Lade Geräteschlüssel …');
  if (s.zustand === 'fertig' || s.zustand === 'fehler'){
    meldung($('kontomsg'), s.meldung, s.zustand === 'fertig' ? 'ok' : 'err');
    $('warten').hidden = true;
    abfrage = false;
    geraeteliste(); laden();
    return;
  }
  setTimeout(kontostatus, 1500);
}
let abfrage = false;
$('anmelden').onclick = async () => {
  const fenster = window.open('', '_blank');   // sofort öffnen, sonst blockt der Browser
  if (fenster) fenster.opener = null;
  try {
    const d = await post('api/konto/start', JSON.stringify({region: $('region').value}));
    $('anmeldelink').href = d.url;
    $('warten').hidden = false;
    $('automatik').hidden = !d.automatisch;
    $('vonhand').open = !d.automatisch;
    $('adresse').value = '';
    meldung($('kontomsg'), 'Warte auf die Anmeldung …');
    if (fenster) fenster.location = d.url;
    if (!abfrage){ abfrage = true; setTimeout(kontostatus, 1500); }
  } catch (e) {
    if (fenster) fenster.close();
    meldung($('kontomsg'), e.message, 'err');
  }
};
$('uebernehmen').onclick = async () => {
  try { await post('api/konto/abschluss', JSON.stringify({url: $('adresse').value})); }
  catch (e) { meldung($('kontomsg'), e.message, 'err'); }
  $('adresse').value = '';
};
$('import').onclick = () => $('datei').click();
$('datei').onchange = async ev => {
  let anzahl = 0;
  try {
    for (const f of ev.target.files) anzahl += (await post('api/import', f, 'application/zip')).anzahl;
    meldung($('importmsg'), anzahl + ' Gerät(e) importiert. Jetzt unten die IP-Adresse prüfen.', 'ok');
  } catch (e) { meldung($('importmsg'), e.message, 'err'); }
  ev.target.value = '';
  geraeteliste(); laden();
};
$('suche').oninput = zeigeWerte;
document.querySelectorAll('nav button').forEach(b => b.onclick = () => {
  tab = b.dataset.tab;
  document.querySelectorAll('nav button').forEach(x => x.classList.toggle('on', x === b));
  document.querySelectorAll('main section').forEach(s => s.hidden = s.id !== tab);
  if (tab === 'einstellungen') geraeteliste();
  laden();
});
(async function schleife(){ await laden(); setTimeout(schleife, 2000); })();
