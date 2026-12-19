#!/usr/bin/env node
/*
 * wifiauto - "WiFi Auto Tazele" arka plan betigi (LG webOS, root)
 *
 * NE YAPAR:
 *   - TV suspend'den uyaninca (duvar saati sicramasi) veya acilista (--boot)
 *     ayarlanan gecikmeyle Wi-Fi'yi bir kez kapatip acar (connmanctl disable/enable wifi)
 *   - Uygulamanin yerel API'sini sunar (127.0.0.1:8123): durum, ayarlar,
 *     "simdi tazele", "betigi kaldir"
 *   - Uygulama kaldirildiysa kendini (boot hook + durum klasoru) temizler
 *
 * Dosyalar:
 *   Bu dosya : <app dizini>/server.js   (uygulama paketinin icinde)
 *   Durum    : /var/lib/webosbrew/wifiauto/{settings.json,wifiauto.log}
 *   Hook     : /var/lib/webosbrew/init.d/91-wifiauto   (install.py yazar)
 */
'use strict';

const http = require('http');
const fs = require('fs');
const path = require('path');
const { execFile } = require('child_process');

const APP_ID = 'org.wifiauto.app';
const APP_DIR = '/media/developer/apps/usr/palm/applications/' + APP_ID;
const STATE_DIR = '/var/lib/webosbrew/wifiauto';
const SETTINGS_FILE = STATE_DIR + '/settings.json';
const LOG_FILE = STATE_DIR + '/wifiauto.log';
const HOOK_FILE = '/var/lib/webosbrew/init.d/91-wifiauto';
const PORT = 8123;
const VERSION = '1.2.1';

const DEFAULTS = {
  enabled: true,
  delayAfterWake: 0.5,   // sn: uyandiktan sonra bekleme (0.5 adimli)
  offDuration: 0.5,      // sn: Wi-Fi kapali kalmasi (0.5 adimli)
  bootRefresh: true,     // soguk acilista da tazele
  activeStandbyWake: true // kisa kapat-ac (Active Standby donusu) da tazelensin
};

let cfg = Object.assign({}, DEFAULTS);
let lastWake = null;
let lastRefresh = null;   // { time, ok, tookSec, reason }
let busy = false;
let logBuf = [];

/* ---------- yardimcilar ---------- */
function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

function ensureDir(p) { try { fs.mkdirSync(p, { recursive: true }); } catch (e) {} }

function clampSettings(s) {
  const out = {};
  out.enabled = s.enabled !== false;
  out.bootRefresh = s.bootRefresh !== false;
  out.activeStandbyWake = s.activeStandbyWake !== false;
  function half(v) { return Math.round(v * 2) / 2; }
  let d = Number(s.delayAfterWake); if (!isFinite(d)) d = DEFAULTS.delayAfterWake;
  out.delayAfterWake = Math.max(0, Math.min(30, half(d)));
  let o = Number(s.offDuration); if (!isFinite(o)) o = DEFAULTS.offDuration;
  out.offDuration = Math.max(0.5, Math.min(10, half(o)));
  return out;
}

function loadSettings() {
  try {
    const raw = JSON.parse(fs.readFileSync(SETTINGS_FILE, 'utf8'));
    cfg = clampSettings(Object.assign({}, DEFAULTS, raw));
  } catch (e) { cfg = Object.assign({}, DEFAULTS); }
}

function saveSettings() {
  ensureDir(STATE_DIR);
  try { fs.writeFileSync(SETTINGS_FILE, JSON.stringify(cfg, null, 2)); } catch (e) { logLine('ayar yazilamadi: ' + e.message); }
}

function two(n) { return (n < 10 ? '0' : '') + n; }

/* TV'nin yerel saatiyle (saat dilimi dahil) "YYYY-MM-DD HH:MM:SS" */
function localStamp() {
  const d = new Date();
  return d.getFullYear() + '-' + two(d.getMonth() + 1) + '-' + two(d.getDate()) + ' ' +
    two(d.getHours()) + ':' + two(d.getMinutes()) + ':' + two(d.getSeconds());
}

function logLine(msg) {
  const line = localStamp() + ' ' + msg;
  logBuf.push(line);
  if (logBuf.length > 200) logBuf = logBuf.slice(-100);
  try { fs.appendFileSync(LOG_FILE, line + '\n'); } catch (e) {}
  try {
    const st = fs.statSync(LOG_FILE);
    if (st.size > 262144) {
      const data = fs.readFileSync(LOG_FILE, 'utf8').split('\n');
      fs.writeFileSync(LOG_FILE, data.slice(-Math.floor(data.length / 2)).join('\n') + '\n');
    }
  } catch (e) {}
}

function run(cmd, args) {
  return new Promise((resolve) => {
    execFile(cmd, args, { timeout: 20000 }, (err, stdout, stderr) => {
      resolve({ err, stdout: String(stdout || ''), stderr: String(stderr || '') });
    });
  });
}

function readWlanCarrier() {
  try { return fs.readFileSync('/sys/class/net/wlan0/carrier', 'utf8').trim() === '1'; }
  catch (e) { return false; }
}

async function connState() {
  const r = await run('connmanctl', ['state']);
  const m = /State\s*=\s*(\S+)/.exec(r.stdout);
  return m ? m[1] : '';
}

/* ---------- Wi-Fi tazeleme ---------- */
function hasDefaultRoute() {
  try {
    const txt = fs.readFileSync('/proc/net/route', 'utf8');
    const lines = txt.split('\n');
    for (let i = 1; i < lines.length; i++) {
      const p = lines[i].trim().split(/\s+/);
      if (p[0] === 'wlan0' && p[1] === '00000000') return true;
    }
    return false;
  } catch (e) { return false; }
}

async function refresh(reason) {
  if (busy) { logLine('tazeleme zaten suruyor, atlandi (' + reason + ')'); return; }
  busy = true;
  const started = Date.now();
  try {
    logLine('tazeleme basliyor (' + reason + ')');
    // wlan0 carrier hazir olana kadar bekle (en fazla 15 sn)
    let t0 = Date.now();
    while (!readWlanCarrier() && Date.now() - t0 < 15000) await sleep(100);

    const tDisable = Date.now();
    await run('connmanctl', ['disable', 'wifi']);
    const tOff = Date.now();
    await sleep(cfg.offDuration * 1000);
    const tEnable = Date.now();
    await run('connmanctl', ['enable', 'wifi']);
    const tEnabled = Date.now();

    // hazir = carrier var + varsayilan rota var (DHCP tamam). connmanctl state'in
    // "online" olmasini beklemekten daha hizli ve yeterli.
    let ready = false;
    for (let i = 0; i < 100; i++) {
      await sleep(300);
      if (readWlanCarrier() && hasDefaultRoute()) { ready = true; break; }
    }
    const tEnd = Date.now();
    const sec = (a, b) => ((b - a) / 1000).toFixed(1);
    const took = sec(started, tEnd);
    lastRefresh = { time: new Date().toISOString(), ok: ready, tookSec: Number(took), reason: reason };
    const detail = 'kapat ' + sec(tDisable, tOff) + ' + bekle ' + sec(tOff, tEnable) + ' + ac ' + sec(tEnable, tEnabled) + ' + hazir ' + sec(tEnabled, tEnd);
    logLine(ready ? ('tazeleme tamam (' + reason + ') ' + took + ' sn [' + detail + ']')
                  : ('tazeleme sonrasi ag hazir olmadi (' + reason + ') ' + took + ' sn [' + detail + ']'));
  } catch (e) {
    logLine('tazeleme hatasi: ' + (e && e.message));
  }
  busy = false;
}

/* ---------- temizlik ---------- */
function cleanup(exitAfter) {
  try { fs.unlinkSync(HOOK_FILE); } catch (e) {}
  try { fs.rmSync(STATE_DIR, { recursive: true, force: true }); } catch (e) {}
  if (exitAfter) setTimeout(() => process.exit(0), 150);
}

/* ---------- HTTP API (yalniz 127.0.0.1) ---------- */
function sendJson(res, code, obj) {
  const body = JSON.stringify(obj);
  res.writeHead(code, { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(body), 'Cache-Control': 'no-store' });
  res.end(body);
}

function statusObj() {
  return {
    ok: true,
    version: VERSION,
    pid: process.pid,
    settings: cfg,
    busy: busy,
    lastWake: lastWake,
    lastRefresh: lastRefresh,
    log: logBuf.slice(-14)
  };
}

function readBody(req, cb) {
  let b = '';
  req.on('data', (c) => { b += c; if (b.length > 8192) req.destroy(); });
  req.on('end', () => { try { cb(JSON.parse(b || '{}')); } catch (e) { cb({}); } });
}

const server = http.createServer((req, res) => {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  if (req.method === 'OPTIONS') { res.writeHead(204); res.end(); return; }

  const url = req.url.split('?')[0];
  if (req.method === 'GET' && url === '/api/status') return sendJson(res, 200, statusObj());

  if (req.method === 'POST' && url === '/api/settings') {
    return readBody(req, (body) => {
      cfg = clampSettings(Object.assign({}, cfg, body));
      saveSettings();
      logLine('ayarlar guncellendi: ' + JSON.stringify(cfg));
      sendJson(res, 200, statusObj());
    });
  }

  if (req.method === 'POST' && url === '/api/refresh') {
    sendJson(res, 200, { ok: true });
    setTimeout(() => { refresh('elle'); }, 200);
    return;
  }

  if (req.method === 'POST' && url === '/api/remove') {
    logLine('kaldirma istendi (uygulamadan)');
    sendJson(res, 200, { ok: true });
    setTimeout(() => { cleanup(true); }, 250);
    return;
  }

  res.writeHead(404, { 'Content-Type': 'text/plain' });
  res.end('not found');
});

/* ---------- baslat ---------- */
ensureDir(STATE_DIR);
loadSettings();
/* onceki oturumun son log satirlarini belleğe al ("Son olaylar" bos kalmasin) */
try { logBuf = fs.readFileSync(LOG_FILE, 'utf8').trim().split('\n').slice(-20); } catch (e) {}
logLine('=== wifiauto v' + VERSION + ' basladi (pid ' + process.pid + ', argv: ' + process.argv.slice(2).join(' ') + ') ===');

server.on('error', (e) => { logLine('server hatasi: ' + e.message); process.exit(0); });
server.listen(PORT, '127.0.0.1', () => { logLine('API 127.0.0.1:' + PORT + ' dinliyor'); });

/* ---------- uyaniklik algilama ---------- */
let wakeHandledAt = 0;
function onWake(reason) {
  const now = Date.now();
  if (now - wakeHandledAt < 15000) return; // ayni uyanma icin tek sefer (iki dedektor de gorebilir)
  wakeHandledAt = now;
  lastWake = new Date().toISOString();
  logLine('uyanma algilandi (' + reason + ')');
  if (cfg.enabled) {
    setTimeout(() => { refresh('uyanma'); }, Math.max(0, cfg.delayAfterWake * 1000));
  } else {
    logLine('otomatik tazeleme kapali, atlandi');
  }
}

/* 1) Suspend'den uyanma: surec suspend'de donar; 1 sn'lik tikte duvar saati 30 sn+ atlar */
let lastTickWall = Date.now();
setInterval(() => {
  const now = Date.now();
  const gap = now - lastTickWall;
  lastTickWall = now;
  if (gap > 30000) onWake('suspend, ' + Math.round(gap / 1000) + ' sn bosluk');
}, 1000);

/* 2) Active Standby'den uyanma (kisa kapat-ac): tvpowerd guc durumu gecisini izle */
let powerState = null;
async function pollPowerState() {
  try {
    const r = await run('/usr/bin/luna-send', ['-n', '1', 'luna://com.webos.service.tvpower/power/getPowerState', '{}']);
    const m = /"state"\s*:\s*"([^"]+)"/.exec(r.stdout);
    if (!m) return;
    const st = m[1];
    const prev = powerState;
    powerState = st;
    if (prev && prev !== st && st === 'Active') {
      if (prev === 'Active Standby' && cfg.activeStandbyWake) {
        onWake('guc durumu: Active Standby -> Active');
      } else if (prev === 'Suspend') {
        onWake('guc durumu: Suspend -> Active');
      }
    }
  } catch (e) {}
}
setInterval(() => { pollPowerState(); }, 1000);
pollPowerState();

/* soguk acilis: --boot ile basladiysa ve ayar aciksa, ag hazir olunca bir kez tazele */
if (process.argv.indexOf('--boot') !== -1 && cfg.enabled && cfg.bootRefresh) {
  (async () => {
    const t0 = Date.now();
    while (Date.now() - t0 < 90000) {
      if (readWlanCarrier() && (await connState()) === 'online') break;
      await sleep(1000);
    }
    if (readWlanCarrier()) {
      await sleep(Math.max(0, cfg.delayAfterWake * 1000));
      refresh('acilis');
    } else {
      logLine('acilista ag gelmedi, tazeleme yok');
    }
  })();
}

/* uygulama kaldirildi mi? (30 sn'de bir) */
setInterval(() => {
  if (!fs.existsSync(path.join(APP_DIR, 'appinfo.json'))) {
    logLine('uygulama kaldirilmis, betik temizleniyor');
    cleanup(true);
  }
}, 30000);
