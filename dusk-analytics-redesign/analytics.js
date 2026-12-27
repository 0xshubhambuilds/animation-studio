'use strict';
/*
 * Centralized social media analytics dashboard.
 * Dependency-free Node >=18. Runs inside the existing Altare app, routed by
 * server.js when the hostname contains "analytics" or the path is /analytics*.
 *
 * Data sources (no fabricated numbers, ever):
 *  - Zernio REST API (one or more API keys, e.g. English + Hindi workspaces)
 *  - Direct Google (YouTube) / Meta (Instagram) OAuth, if the owner registers apps
 *  - Agent push API (each Muse reports publishing + analytics with its own key)
 * Unavailable metrics are stored/rendered as null ("—"), never as 0.
 */
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

// ---------------------------------------------------------------- utilities
const nowISO = () => new Date().toISOString();
const uid = (p) => (p || 'id') + '_' + crypto.randomBytes(9).toString('hex');
const sha256 = (s) => crypto.createHash('sha256').update(String(s)).digest('hex');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, (c) =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function numOrNull(v) {
  if (v === null || v === undefined || v === '' || v === '—') return null;
  const n = typeof v === 'number' ? v : Number(String(v).replace(/,/g, ''));
  return Number.isFinite(n) ? n : null;
}
function fmtNum(v) {
  if (v === null || v === undefined || !Number.isFinite(Number(v))) return '—';
  const n = Number(v);
  if (Math.abs(n) >= 1e6) return (n / 1e6).toFixed(2).replace(/\.?0+$/, '') + 'M';
  if (Math.abs(n) >= 1e3) return (n / 1e3).toFixed(1).replace(/\.0$/, '') + 'K';
  return String(Math.round(n * 100) / 100);
}
function fmtFull(v) {
  if (v === null || v === undefined || !Number.isFinite(Number(v))) return '—';
  return Number(v).toLocaleString('en-IN', { maximumFractionDigits: 2 });
}
function fmtPct(v) { // v is a fraction (0.05) or already a percent (>1)
  if (v === null || v === undefined || !Number.isFinite(Number(v))) return '—';
  const n = Number(v);
  return (Math.abs(n) <= 1 ? n * 100 : n).toFixed(2) + '%';
}
function fmtDur(sec) {
  if (sec === null || sec === undefined || !Number.isFinite(Number(sec))) return '—';
  const s = Math.round(Number(sec));
  if (s < 60) return s + 's';
  if (s < 3600) return Math.floor(s / 60) + 'm ' + (s % 60) + 's';
  return Math.floor(s / 3600) + 'h ' + Math.floor((s % 3600) / 60) + 'm';
}
function fmtDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (isNaN(d)) return '—';
  return d.toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit', hour12: true }) + ' IST';
}
function safeUrl(u) {
  if (!u) return null;
  try { const x = new URL(String(u)); return (x.protocol === 'https:' || x.protocol === 'http:') ? x.href : null; }
  catch (e) { return null; }
}
function clampStr(v, max) { return v == null ? '' : String(v).slice(0, max || 500); }
function timingSafeEq(a, b) {
  const ba = Buffer.from(String(a)), bb = Buffer.from(String(b));
  return ba.length === bb.length && crypto.timingSafeEqual(ba, bb);
}

// ---------------------------------------------------------------- passwords
function hashPassword(pw) {
  const salt = crypto.randomBytes(16).toString('hex');
  const hash = crypto.scryptSync(String(pw), salt, 64).toString('hex');
  return 'scrypt$' + salt + '$' + hash;
}
function verifyPassword(pw, stored) {
  try {
    const parts = String(stored || '').split('$');
    if (parts.length !== 3 || parts[0] !== 'scrypt') return false;
    const hash = crypto.scryptSync(String(pw), parts[1], 64).toString('hex');
    return timingSafeEq(hash, parts[2]);
  } catch (e) { return false; }
}

// ---------------------------------------------------------------- storage
const DATA_DIR = process.env.ANALYTICS_DATA_DIR
  ? path.resolve(process.env.ANALYTICS_DATA_DIR)
  : path.join(__dirname, 'analytics-data');
const DB_PATH = path.join(DATA_DIR, 'db.json');
const SECRET_PATH = path.join(DATA_DIR, 'secret.txt');

let db = null;
let dbError = null;
let secretKey = null;

function ensureSecret() {
  fs.mkdirSync(DATA_DIR, { recursive: true });
  let raw = null;
  try { raw = fs.readFileSync(SECRET_PATH, 'utf8').trim(); } catch (e) { /* create below */ }
  if (!raw || raw.length < 32) {
    raw = crypto.randomBytes(32).toString('hex');
    fs.writeFileSync(SECRET_PATH, raw + '\n', { mode: 0o600 });
    try { fs.chmodSync(SECRET_PATH, 0o600); } catch (e) {}
  }
  secretKey = crypto.createHash('sha256').update(raw).digest();
}
function encryptSecret(plain) {
  if (plain == null || plain === '') return null;
  const iv = crypto.randomBytes(12);
  const cipher = crypto.createCipheriv('aes-256-gcm', secretKey, iv);
  const ct = Buffer.concat([cipher.update(String(plain), 'utf8'), cipher.final()]);
  const tag = cipher.getAuthTag();
  return 'enc:v1:' + iv.toString('base64url') + ':' + tag.toString('base64url') + ':' + ct.toString('base64url');
}
function decryptSecret(enc) {
  if (!enc) return null;
  try {
    const parts = String(enc).split(':');
    if (parts.length !== 5 || parts[0] !== 'enc') return null;
    const decipher = crypto.createDecipheriv('aes-256-gcm', secretKey, Buffer.from(parts[2], 'base64url'));
    decipher.setAuthTag(Buffer.from(parts[3], 'base64url'));
    return Buffer.concat([decipher.update(Buffer.from(parts[4], 'base64url')), decipher.final()]).toString('utf8');
  } catch (e) { return null; }
}

const METRIC_KEYS = ['views', 'reach', 'impressions', 'likes', 'comments', 'shares', 'saves',
  'engagementRate', 'watchTimeSeconds', 'avgWatchTimeSeconds', 'retentionRate', 'revenue'];
function emptyMetrics() { const m = {}; for (const k of METRIC_KEYS) m[k] = null; return m; }
function normalizeMetrics(input) {
  const m = emptyMetrics();
  if (!input || typeof input !== 'object') return m;
  for (const k of METRIC_KEYS) if (k in input) m[k] = numOrNull(input[k]);
  // accepted aliases
  const alias = {
    viewCount: 'views', playCount: 'views', likeCount: 'likes', commentCount: 'comments',
    shareCount: 'shares', saveCount: 'saves', saved: 'saves', watchTime: 'watchTimeSeconds',
    avgWatchTime: 'avgWatchTimeSeconds', averageViewDuration: 'avgWatchTimeSeconds',
    ig_reels_avg_watch_time: 'avgWatchTimeSeconds', retention: 'retentionRate',
    completionRate: 'retentionRate', earnings: 'revenue', estimatedRevenue: 'revenue'
  };
  for (const a of Object.keys(alias)) {
    if (m[alias[a]] === null && a in input) m[alias[a]] = numOrNull(input[a]);
  }
  return m;
}
function mergeMetrics(oldM, newM) { // non-null new values win; null never erases known data
  const out = Object.assign(emptyMetrics(), oldM || {});
  for (const k of METRIC_KEYS) if (newM && newM[k] !== null && newM[k] !== undefined) out[k] = newM[k];
  return out;
}

function freshDb() {
  const adminUser = process.env.ANALYTICS_ADMIN_USER || 'shubham';
  const adminPw = process.env.ANALYTICS_ADMIN_PASSWORD || crypto.randomBytes(12).toString('base64url');
  return {
    version: 1, createdAt: nowISO(),
    admin: { username: adminUser, passwordHash: hashPassword(adminPw), mustChangePassword: true, createdAt: nowISO() },
    sessions: [], accounts: [], videos: [], snapshots: [], followerSnapshots: [],
    events: [], agents: [], zernioConnections: [],
    oauthConfig: { googleClientId: '', googleClientSecretEnc: null, metaAppId: '', metaAppSecretEnc: null },
    settings: { syncIntervalHours: 6, lastGlobalSyncAt: null }
  };
}
function saveDb() {
  fs.mkdirSync(DATA_DIR, { recursive: true });
  const tmp = DB_PATH + '.tmp-' + process.pid;
  fs.writeFileSync(tmp, JSON.stringify(db, null, 1), { mode: 0o600 });
  fs.renameSync(tmp, DB_PATH);
  try { fs.chmodSync(DB_PATH, 0o600); } catch (e) {}
  // daily backup, keep 14
  try {
    const dir = path.join(DATA_DIR, 'backups');
    fs.mkdirSync(dir, { recursive: true });
    const name = 'db-' + new Date().toISOString().slice(0, 10) + '.json';
    if (!fs.existsSync(path.join(dir, name))) fs.copyFileSync(DB_PATH, path.join(dir, name));
    const files = fs.readdirSync(dir).filter((f) => /^db-.*\.json$/.test(f)).sort();
    while (files.length > 14) { try { fs.unlinkSync(path.join(dir, files.shift())); } catch (e) { break; } }
  } catch (e) { /* backup is best-effort */ }
}
function loadDb() {
  ensureSecret();
  if (!fs.existsSync(DB_PATH)) { db = freshDb(); saveDb(); return; }
  try {
    db = JSON.parse(fs.readFileSync(DB_PATH, 'utf8'));
    // forward-compatible defaults
    db.sessions = db.sessions || []; db.accounts = db.accounts || []; db.videos = db.videos || [];
    db.snapshots = db.snapshots || []; db.followerSnapshots = db.followerSnapshots || [];
    db.events = db.events || []; db.agents = db.agents || []; db.zernioConnections = db.zernioConnections || [];
    db.oauthConfig = db.oauthConfig || { googleClientId: '', googleClientSecretEnc: null, metaAppId: '', metaAppSecretEnc: null };
    db.settings = db.settings || { syncIntervalHours: 6, lastGlobalSyncAt: null };
    // One-time repair: pre-fix Zernio syncs stored IG watch time in ms as seconds.
    let repaired = false;
    const fixWatch = (m) => {
      if (!m) return;
      if (typeof m.watchTimeSeconds === 'number' && m.watchTimeSeconds > 31536000) { m.watchTimeSeconds /= 1000; repaired = true; }
      if (typeof m.avgWatchTimeSeconds === 'number' && m.avgWatchTimeSeconds > 86400) { m.avgWatchTimeSeconds /= 1000; repaired = true; }
    };
    db.videos.forEach((v) => fixWatch(v.metrics));
    db.snapshots.forEach((s) => fixWatch(s.metrics));
    if (repaired) saveDb();
  } catch (e) {
    // Corruption: preserve the file, never wipe. Dashboard shows an error page;
    // the freebie site is unaffected (separate handler).
    dbError = 'Analytics database could not be parsed. The original file was preserved; restore from analytics-data/backups/ and restart.';
    try { fs.copyFileSync(DB_PATH, path.join(DATA_DIR, 'db.corrupt-' + Date.now() + '.json')); } catch (_) {}
    db = freshDb(); // in-memory only; saveDb is blocked while dbError is set
    console.error('[analytics] DB corrupt, preserved copy made. Not overwriting db.json.');
  }
}
const _saveDb = saveDb;
saveDb = function () { if (dbError) return; _saveDb(); };
loadDb();

function addEvent(type, message, extra) {
  db.events.unshift(Object.assign({
    id: uid('ev'), at: nowISO(), type: type, message: clampStr(message, 1000),
    agentId: null, agentName: null, contentId: null, videoId: null, accountId: null,
    status: null, error: null
  }, extra || {}));
  if (db.events.length > 2000) db.events.length = 2000;
}

// ---------------------------------------------------------------- http helpers
function securityHeaders(res) {
  res.setHeader('Content-Security-Policy',
    "default-src 'self'; img-src 'self' https: data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'");
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('Referrer-Policy', 'no-referrer');
  res.setHeader('X-Frame-Options', 'DENY');
  res.setHeader('Cache-Control', 'no-store');
}
function sendHtml(res, status, html) {
  securityHeaders(res);
  res.writeHead(status, { 'Content-Type': 'text/html; charset=utf-8' });
  res.end(html);
}
function sendJson(res, status, obj) {
  securityHeaders(res);
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
  res.end(JSON.stringify(obj));
}
function redirect(res, location) {
  securityHeaders(res);
  res.writeHead(302, { Location: location });
  res.end();
}
function readBody(req, limit) {
  return new Promise((resolve, reject) => {
    const chunks = []; let size = 0;
    req.on('data', (c) => {
      size += c.length;
      if (size > (limit || 2 * 1024 * 1024)) { reject(Object.assign(new Error('Body too large'), { status: 413 })); req.destroy(); return; }
      chunks.push(c);
    });
    req.on('end', () => resolve(Buffer.concat(chunks).toString('utf8')));
    req.on('error', reject);
  });
}
async function parseBody(req) {
  const raw = await readBody(req);
  const ct = String(req.headers['content-type'] || '');
  if (ct.includes('application/json')) {
    if (!raw.trim()) return {};
    try { return JSON.parse(raw); } catch (e) { throw Object.assign(new Error('Invalid JSON'), { status: 400 }); }
  }
  const out = {};
  for (const [k, v] of new URLSearchParams(raw)) out[k] = v;
  return out;
}
function parseCookies(req) {
  const out = {};
  for (const part of String(req.headers.cookie || '').split(';')) {
    const i = part.indexOf('=');
    if (i > 0) {
      const raw = part.slice(i + 1).trim();
      try { out[part.slice(0, i).trim()] = decodeURIComponent(raw); }
      catch (e) { out[part.slice(0, i).trim()] = raw; }
    }
  }
  return out;
}
function clientIp(req) {
  const xff = String(req.headers['x-forwarded-for'] || '').split(',')[0].trim();
  return xff || req.socket.remoteAddress || 'unknown';
}
function baseOf(req) { return req.analyticsBase || ''; }
function u(req, p) { return baseOf(req) + p; }
function publicOrigin(req) {
  const proto = String(req.headers['x-forwarded-proto'] || '').split(',')[0].trim() || 'https';
  const host = String(req.headers['x-forwarded-host'] || req.headers.host || '').split(',')[0].trim();
  return proto + '://' + host;
}

// ---------------------------------------------------------------- sessions/auth
const SESSION_DAYS = 7;
const loginAttempts = new Map(); // ip+username -> {fails, windowStart, lockedUntil}
const agentRate = new Map();     // agentId -> {count, windowStart}
const oauthStates = new Map();   // state -> {provider, language, expires}
const flashes = new Map();       // sessionIdHash -> html (shown once, e.g. new agent key)

// Signed, self-validating tokens (HMAC with the persistent analytics-data
// secret). A login/session must not depend on a single db.json write or on
// the login-CSRF cookie surviving in the browser: previously the login CSRF
// cookie rotated on every GET and expired after 1h, and the "Session
// expired" error page re-rendered the form with the missing/stale cookie
// token and set no new cookie, so resubmitting looped forever.
// Revocation: db.admin.sessionEpoch is bumped on logout/password change,
// which invalidates every previously issued signed (and legacy) session.
function signToken(payload) {
  const body = Buffer.from(JSON.stringify(payload), 'utf8').toString('base64url');
  const sig = crypto.createHmac('sha256', secretKey).update(body).digest('base64url');
  return body + '.' + sig;
}
function verifySignedToken(token) {
  try {
    const parts = String(token || '').split('.');
    if (parts.length !== 2) return null;
    const expected = crypto.createHmac('sha256', secretKey).update(parts[0]).digest('base64url');
    if (!timingSafeEq(parts[1], expected)) return null;
    const payload = JSON.parse(Buffer.from(parts[0], 'base64url').toString('utf8'));
    if (!payload || typeof payload !== 'object') return null;
    if (payload.exp && Number(payload.exp) <= Date.now()) return null;
    return payload;
  } catch (e) { return null; }
}
function sessionEpoch() { return Number(db.admin && db.admin.sessionEpoch) || 0; }
function bumpSessionEpoch() {
  db.admin.sessionEpoch = sessionEpoch() + 1;
  db.sessions = [];
}
const LOGIN_CSRF_DAYS = 7;
function newLoginCsrf() {
  return signToken({ t: 'login', n: crypto.randomBytes(16).toString('base64url'),
    exp: Date.now() + LOGIN_CSRF_DAYS * 864e5 });
}
function validLoginCsrf(token) {
  const p = verifySignedToken(token);
  return !!(p && p.t === 'login');
}
function loginCsrfCookie(token) {
  return 'analytics_login_csrf=' + encodeURIComponent(token) +
    '; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=' + LOGIN_CSRF_DAYS * 86400 +
    '; Expires=' + new Date(Date.now() + LOGIN_CSRF_DAYS * 864e5).toUTCString();
}
function createSession(username) {
  const csrf = crypto.randomBytes(24).toString('base64url');
  const expiresAt = new Date(Date.now() + SESSION_DAYS * 864e5).toISOString();
  const token = signToken({ t: 'session', u: username, csrf: csrf,
    epoch: sessionEpoch(), exp: Date.parse(expiresAt),
    jti: crypto.randomBytes(12).toString('base64url') });
  const sess = {
    idHash: sha256(token), username: username, csrf: csrf,
    createdAt: nowISO(), expiresAt: expiresAt
  };
  db.sessions = db.sessions.filter((s) => new Date(s.expiresAt) > new Date());
  db.sessions.push(sess);
  saveDb();
  return { token, sess };
}
function getSession(req) {
  const token = parseCookies(req).analytics_session;
  if (!token) return null;
  const p = verifySignedToken(token);
  if (p && p.t === 'session' && p.u === db.admin.username &&
      Number(p.epoch || 0) === sessionEpoch() && p.csrf) {
    return { idHash: sha256(token), username: p.u, csrf: p.csrf,
      expiresAt: new Date(Number(p.exp)).toISOString() };
  }
  // Legacy DB-only sessions issued before signed tokens: honoured only
  // until the first logout/password change bumps the epoch.
  if (sessionEpoch() > 0) return null;
  const h = sha256(token);
  const sess = db.sessions.find((s) => timingSafeEq(s.idHash, h));
  if (!sess || new Date(sess.expiresAt) <= new Date()) return null;
  return sess;
}
function sessionCookie(token) {
  return 'analytics_session=' + encodeURIComponent(token) +
    '; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=' + SESSION_DAYS * 86400 +
    '; Expires=' + new Date(Date.now() + SESSION_DAYS * 864e5).toUTCString();
}
function checkCsrf(req, sess, body) {
  const sent = (body && body._csrf) || req.headers['x-csrf-token'] || '';
  return sess && sent && timingSafeEq(sent, sess.csrf);
}
function csrfField(sess) { return '<input type="hidden" name="_csrf" value="' + esc(sess.csrf) + '">'; }

// ---------------------------------------------------------------- layout / UI
const { CSS, CLIENT, THEME_INIT, icon } = require('./analytics-ui');
function themeButton() {
  return '<button type="button" class="icon-btn theme-toggle" aria-label="Switch color theme" title="Switch color theme">' + icon('sun','theme-sun') + icon('moon','theme-moon') + '</button>';
}
function brand(req) {
  return '<a class="brand" href="' + u(req, '/') + '"><span class="brand-icon">' + icon('logo') +
    '</span><span><span class="brand-name">Dusk Facts</span><span class="brand-sub" style="display:block">Social analytics</span></span></a>';
}
function layout(req, sess, title, active, bodyHtml) {
  const nav = [['/', 'Overview','overview'], ['/accounts', 'Accounts','accounts'], ['/videos', 'Videos','videos'],
    ['/compare', 'Compare','compare'], ['/activity', 'Activity','activity'], ['/reports', 'Reports','reports'], ['/settings', 'Settings','settings']];
  const descriptions = {Overview:'Track content performance across your connected accounts.',Accounts:'Manage accounts, connections and synchronization.',Videos:'Explore individual videos and their performance.',Compare:'Compare performance by account and language.',Activity:'Track publishing events and synchronization results.',Reports:'Review and export analytics.',Settings:'Manage integrations, sources and dashboard security.'};
  const flash = sess ? flashes.get(sess.idHash) : null;
  if (sess && flash) flashes.delete(sess.idHash);
  const navItem = n => '<a href="' + u(req,n[0]) + '" class="nav-item' + (active === n[1] ? ' on" aria-current="page' : '') + '">' + icon(n[2]) + '<span>' + n[1] + '</span></a>';
  const syncAt = db.settings.lastGlobalSyncAt;
  const initial = sess ? esc(String(sess.username || 'A').slice(0,1).toUpperCase()) : 'A';
  return '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width, initial-scale=1">' +
    '<meta name="robots" content="noindex,nofollow"><title>' + esc(title) + ' — Dusk Facts Analytics</title>' +
    THEME_INIT + '<style>' + CSS + '</style></head><body>' +
    '<div class="app-shell"><button class="nav-backdrop" type="button" aria-label="Close navigation"></button><aside class="sidebar" id="sidebar">' +
    '<div class="rowflex" style="flex-wrap:nowrap;gap:0">' + brand(req) + '<button type="button" class="mobile-close icon-btn" aria-label="Close navigation">' + icon('chevron') + '</button></div>' +
    '<nav aria-label="Main navigation"><div class="nav-group"><div class="nav-label">Workspace</div>' + nav.slice(0,4).map(navItem).join('') +
    '</div><div class="nav-group" style="margin-top:24px"><div class="nav-label">Management</div>' + nav.slice(4).map(navItem).join('') + '</div></nav>' +
    '<div class="nav-bottom"><div class="sidebar-status"><div class="status-heading"><span class="status-dot' + (syncAt ? '' : ' idle') + '"></span>' + (syncAt ? 'Last global sync' : 'No global sync yet') + '</div>' +
    (syncAt ? esc(fmtDate(syncAt)) : 'Connect a source to begin') + '<div style="margin-top:4px">Auto-sync: ' + (db.settings.syncIntervalHours ? 'every ' + esc(db.settings.syncIntervalHours) + 'h' : 'off') + '</div></div>' +
    (sess ? '<div class="profile"><div class="profile-circle">' + initial + '</div><div style="min-width:0"><div class="profile-name">' + esc(sess.username) + '</div><div class="profile-role">Administrator</div></div>' +
    '<form class="inline" method="post" action="' + u(req, '/logout') + '">' + csrfField(sess) + '<button class="icon-btn" type="submit" aria-label="Log out" title="Log out">' + icon('logout') + '</button></form></div>' : '') +
    '</div></aside><div class="workspace"><header class="topbar"><div class="crumb"><button class="icon-btn mobile-menu" type="button" aria-label="Open navigation" aria-expanded="false" aria-controls="sidebar">' +
    icon('menu') + '</button><span class="crumb-base">Analytics</span>' + icon('chevron') + '<strong>' + esc(active) + '</strong></div><div class="top-actions">' + themeButton() +
    (sess ? '<form class="inline" method="post" action="' + u(req, '/sync/all') + '">' + csrfField(sess) + '<button class="sync-btn ghost" type="submit" aria-label="Refresh all" title="Refresh all">' + icon('refresh') + '<span>Refresh all</span></button></form>' : '') +
    '</div></header><main class="page-' + esc(active.toLowerCase()) + '" id="main-content">' +
    '<div class="page-heading"><div><h1>' + esc(active === 'Videos' && title !== 'Videos' ? 'Video analytics' : title) + '</h1>' +
    (title === active && descriptions[active] ? '<p>' + esc(descriptions[active]) + '</p>' : '') + '</div></div>' +
    (flash ? '<div class="notice" role="status">' + flash + '</div>' : '') + bodyHtml +
    '<footer class="foot-note">' + icon('shield') + '<span>Private dashboard. “—” = unavailable, not zero. Combined reach is not unique audience reach.</span></footer>' +
    '</main></div></div><script>' + CLIENT + '</script></body></html>';
}
function chartMax(values) {
  const max = Math.max(0, ...values.filter(v => v != null && Number.isFinite(Number(v))).map(Number));
  if (max <= 4) return 4;
  const step = Math.pow(10,Math.floor(Math.log10(max/4)));
  return Math.ceil(max/(step*4))*step*4;
}
function chartGrid(W,H,L,R,T,B,max) {
  let out='';
  for(let i=0;i<=4;i++){
    const y=T+(H-T-B)*i/4;
    out+='<line class="plot-grid" x1="'+L+'" y1="'+y+'" x2="'+(W-R)+'" y2="'+y+'"/><text class="chart-axis" text-anchor="end" x="'+(L-7)+'" y="'+(y+3.5)+'">'+esc(fmtNum(max*(4-i)/4))+'</text>';
  }
  return out;
}
function barChart(series, opts) {
  const o=opts||{};
  if(!series.length || !series.some(s=>s.value!=null))return '<div class="empty">'+icon('activity')+'<strong>No data available</strong>Sync an account to see this chart.</div>';
  const max=chartMax(series.map(s=>s.value));
  const W=640,H=o.height||230,L=46,R=12,T=12,B=29;
  const bw=(W-L-R)/Math.max(1,series.length), base=H-B;
  let bars=chartGrid(W,H,L,R,T,B,max);
  series.forEach((s,i)=>{
    const center=L+(i+.5)*bw,w=Math.max(1,Math.min(38,bw*.63)), h=s.value==null?0:Math.max(0,Number(s.value)/max*(base-T));
    const tip=s.label+': '+(s.value==null?'unavailable':fmtFull(s.value));
    bars+='<g class="plot-point" tabindex="0" role="img" aria-label="'+esc(tip)+'" data-tip="'+esc(tip)+'"><rect class="plot-hit" x="'+(L+i*bw)+'" y="'+T+'" width="'+bw+'" height="'+(base-T)+'" rx="3"/>';
    if(s.value==null)bars+='<path class="plot-unavailable" d="M '+(center-3)+' '+(base-3)+' l 6 0"/>';
    else if(h>0)bars+='<rect class="plot-bar'+(o.secondary?' secondary':'')+'" x="'+(center-w/2)+'" y="'+(base-h)+'" width="'+w+'" height="'+h+'" rx="'+Math.min(4,w/3)+'"/>';
    else bars+='<circle class="plot-dot" cx="'+center+'" cy="'+base+'" r="2.1"/>';
    bars+='</g>';
    if(i%Math.max(1,Math.ceil(series.length/9))===0)bars+='<text class="chart-axis" x="'+center+'" y="'+(H-8)+'" text-anchor="middle">'+esc(s.label)+'</text>';
  });
  return '<div class="plot"><svg viewBox="0 0 '+W+' '+H+'" role="group" aria-label="'+esc(o.title||'Chart')+'">'+bars+'</svg></div>';
}
function lineChart(points, opts) {
  const o=opts||{},pts=points.filter(p=>p.value!=null && Number.isFinite(Number(p.value)) && Number.isFinite(Date.parse(p.at)));
  if(pts.length<2)return '<div class="empty">'+icon('activity')+'<strong>Not enough snapshots</strong>Historical growth will appear after more syncs.</div>';
  const W=640,H=230,L=46,R=14,T=14,B=29,max=chartMax(pts.map(p=>p.value));
  const start=Date.parse(pts[0].at),end=Date.parse(pts[pts.length-1].at),base=H-B;
  const coords=pts.map((p,i)=>[L+(end===start?i/(pts.length-1):(Date.parse(p.at)-start)/(end-start))*(W-L-R),base-(Number(p.value)/max)*(base-T)]);
  let content=chartGrid(W,H,L,R,T,B,max);
  const path=coords.map(c=>c.join(',')).join(' ');
  content+='<polyline class="plot-line" points="'+path+'"/>';
  pts.forEach((p,i)=>{const c=coords[i],tip=fmtDate(p.at)+': '+fmtFull(p.value);content+='<g class="plot-point" tabindex="0" role="img" aria-label="'+esc(tip)+'" data-tip="'+esc(tip)+'"><circle class="plot-dot" cx="'+c[0]+'" cy="'+c[1]+'" r="4"/><circle class="plot-hit" cx="'+c[0]+'" cy="'+c[1]+'" r="9"/></g>';});
  content+='<text class="chart-axis" x="'+L+'" y="'+(H-8)+'">'+esc(new Date(start).toISOString().slice(0,10))+'</text><text class="chart-axis" text-anchor="end" x="'+(W-R)+'" y="'+(H-8)+'">'+esc(new Date(end).toISOString().slice(0,10))+'</text>';
  return '<div class="plot"><svg viewBox="0 0 '+W+' '+H+'" role="group" aria-label="'+esc(o.title||'Growth')+'">'+content+'</svg></div>';
}

// ---------------------------------------------------------------- domain upserts
function findAccountById(id) { return db.accounts.find((a) => a.id === id) || null; }
function upsertAccount(fields) {
  let acc = null;
  if (fields.zernioAccountId) acc = db.accounts.find((a) => a.zernioAccountId && a.zernioAccountId === fields.zernioAccountId);
  if (!acc && fields.platform && fields.username) {
    acc = db.accounts.find((a) => a.platform === fields.platform &&
      String(a.username || '').toLowerCase() === String(fields.username).replace(/^@/, '').toLowerCase());
  }
  if (!acc && fields.oauth && fields.oauth.channelId) {
    acc = db.accounts.find((a) => a.oauth && a.oauth.channelId === fields.oauth.channelId);
  }
  if (!acc && fields.oauth && fields.oauth.igUserId) {
    acc = db.accounts.find((a) => a.oauth && a.oauth.igUserId === fields.oauth.igUserId);
  }
  const existed = !!acc;
  if (!acc) {
    acc = {
      id: uid('acc'), platform: fields.platform || 'unknown', username: '', displayName: '',
      profilePicture: null, profileUrl: null, language: fields.language || 'other',
      status: 'not connected', source: fields.source || 'manual', zernioAccountId: null,
      zernioConnectionId: null, followers: null, followersUpdatedAt: null,
      lastSyncAt: null, lastError: null, oauth: null, createdAt: nowISO(), updatedAt: nowISO()
    };
    db.accounts.push(acc);
  }
  const keep = ['platform', 'username', 'displayName', 'profilePicture', 'profileUrl', 'language',
    'status', 'source', 'zernioAccountId', 'zernioConnectionId', 'lastSyncAt', 'lastError'];
  for (const k of keep) {
    if (fields[k] !== undefined && fields[k] !== null && fields[k] !== '') {
      // A sync's default language must not overwrite a language the owner set.
      if (k === 'language' && existed && acc.language && acc.language !== 'other' &&
          (fields.source === 'zernio' || fields.source === 'agent-push')) continue;
      acc[k] = fields[k];
    }
  }
  if (fields.username) acc.username = String(fields.username).replace(/^@/, '');
  if (fields.oauth) acc.oauth = Object.assign({}, acc.oauth || {}, fields.oauth);
  if (fields.followers !== undefined && fields.followers !== null) {
    acc.followers = numOrNull(fields.followers);
    acc.followersUpdatedAt = nowISO();
    if (acc.followers !== null) {
      db.followerSnapshots.push({ id: uid('fs'), accountId: acc.id, at: nowISO(), followers: acc.followers, source: fields.source || acc.source || 'sync' });
      if (db.followerSnapshots.length > 5000) db.followerSnapshots.splice(0, db.followerSnapshots.length - 5000);
    }
  }
  if (fields.accountMetrics && typeof fields.accountMetrics === 'object') {
    acc.accountMetrics = normalizeMetrics(fields.accountMetrics);
    acc.accountMetricsUpdatedAt = nowISO();
  }
  acc.updatedAt = nowISO();
  return acc;
}
function upsertVideo(fields, snapshotSource) {
  let v = null;
  if (fields.accountId && fields.externalId) {
    v = db.videos.find((x) => x.accountId === fields.accountId && x.externalId && x.externalId === fields.externalId);
  }
  if (!v && fields.accountId && fields.publishedUrl) {
    v = db.videos.find((x) => x.accountId === fields.accountId && x.publishedUrl === fields.publishedUrl);
  }
  if (!v && fields.accountId && fields.contentId) {
    v = db.videos.find((x) => x.accountId === fields.accountId && x.contentId === fields.contentId);
  }
  if (!v) {
    v = {
      id: uid('vid'), contentId: fields.contentId || null, accountId: fields.accountId || null,
      platform: fields.platform || 'unknown', language: fields.language || 'other', title: '',
      publishedUrl: null, publishedAt: null, thumbnailUrl: null, externalId: fields.externalId || null,
      source: fields.source || 'manual', generationStatus: null, publishingStatus: null, error: null,
      metrics: emptyMetrics(), metricsUpdatedAt: null, createdAt: nowISO(), updatedAt: nowISO()
    };
    db.videos.push(v);
  }
  const keep = ['contentId', 'accountId', 'platform', 'language', 'title', 'publishedUrl', 'publishedAt',
    'thumbnailUrl', 'externalId', 'source', 'generationStatus', 'publishingStatus', 'error'];
  for (const k of keep) if (fields[k] !== undefined && fields[k] !== null && fields[k] !== '') v[k] = fields[k];
  if (fields.metrics) {
    v.metrics = mergeMetrics(v.metrics, normalizeMetrics(fields.metrics));
    v.metricsUpdatedAt = nowISO();
    if (snapshotSource) {
      db.snapshots.push({ id: uid('snap'), videoId: v.id, accountId: v.accountId, at: nowISO(), source: snapshotSource, metrics: Object.assign({}, v.metrics) });
      if (db.snapshots.length > 20000) db.snapshots.splice(0, db.snapshots.length - 20000);
    }
  }
  v.updatedAt = nowISO();
  return v;
}
function accountLabel(acc) {
  if (!acc) return 'unknown account';
  return (acc.username ? '@' + acc.username : acc.displayName || acc.id) + ' (' + acc.platform + ')';
}
function langTag(lang) {
  if (lang === 'english') return '<span class="tag en">English</span>';
  if (lang === 'hindi') return '<span class="tag hi">Hindi</span>';
  return '<span class="tag">' + esc(lang || 'other') + '</span>';
}
function aggregate(videos) {
  const out = { videos: videos.length };
  for (const k of METRIC_KEYS) {
    const vals = videos.map((v) => v.metrics && v.metrics[k]).filter((x) => x !== null && x !== undefined);
    if (!vals.length) out[k] = null;
    else if (k === 'engagementRate' || k === 'retentionRate' || k === 'avgWatchTimeSeconds') {
      out[k] = vals.reduce((a, b) => a + Number(b), 0) / vals.length;
    } else out[k] = vals.reduce((a, b) => a + Number(b), 0);
  }
  if (out.engagementRate === null && out.views) {
    const eng = ['likes', 'comments', 'shares', 'saves'].map((k) => out[k]).filter((x) => x !== null);
    if (eng.length) out.engagementRate = eng.reduce((a, b) => a + b, 0) / out.views;
  }
  return out;
}
function aggregateAccounts(accounts, videos) {
  // Per account: prefer per-video metrics; fall back to account-level metrics
  // (e.g. Upload-Post) only when that account has no video metrics, so totals
  // are never double-counted. Missing stays null, never 0.
  const out = { videos: videos.length || null };
  for (const k of METRIC_KEYS) {
    const vals = [];
    for (const a of accounts) {
      const av = aggregate(videos.filter((v) => v.accountId === a.id));
      if (av[k] !== null && av[k] !== undefined) vals.push(av[k]);
      else if (a.accountMetrics && a.accountMetrics[k] !== null && a.accountMetrics[k] !== undefined) vals.push(a.accountMetrics[k]);
    }
    if (!vals.length) out[k] = null;
    else if (k === 'engagementRate' || k === 'retentionRate' || k === 'avgWatchTimeSeconds')
      out[k] = vals.reduce((x, y) => x + Number(y), 0) / vals.length;
    else out[k] = vals.reduce((x, y) => x + Number(y), 0);
  }
  if (out.engagementRate === null && out.views) {
    const eng = ['likes', 'comments', 'shares', 'saves'].map((k) => out[k]).filter((x) => x !== null);
    if (eng.length) out.engagementRate = eng.reduce((a, b) => a + b, 0) / out.views;
  }
  return out;
}
function filterVideos(q) {
  let vids = db.videos.slice();
  const days = { '7': 7, '30': 30, '90': 90, '365': 365 }[q.range];
  if (days) {
    const cutoff = Date.now() - days * 864e5;
    vids = vids.filter((v) => v.publishedAt && new Date(v.publishedAt).getTime() >= cutoff);
  }
  if (q.language && q.language !== 'all') vids = vids.filter((v) => v.language === q.language);
  if (q.account && q.account !== 'all') vids = vids.filter((v) => v.accountId === q.account);
  if (q.platform && q.platform !== 'all') vids = vids.filter((v) => v.platform === q.platform);
  if (q.search) {
    const s = q.search.toLowerCase();
    vids = vids.filter((v) => (v.title + ' ' + (v.contentId || '')).toLowerCase().includes(s));
  }
  return vids;
}

// ---------------------------------------------------------------- Zernio sync
const ZERNIO_BASE = () => (process.env.ZERNIO_BASE_URL || 'https://zernio.com/api/v1').replace(/\/$/, '');
async function zernioFetch(apiKey, pathAndQuery) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), 25000);
  try {
    const r = await fetch(ZERNIO_BASE() + pathAndQuery, {
      headers: { Authorization: 'Bearer ' + apiKey, Accept: 'application/json' }, signal: ctrl.signal
    });
    const text = await r.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch (e) { /* non-JSON */ }
    if (r.status === 429) {
      const retry = r.headers.get('retry-after');
      throw Object.assign(new Error('Zernio rate limit (429)' + (retry ? ' — retry after ' + retry + 's' : '') + '. Sync stopped; try again later.'),
        { status: 429, retryAfter: retry });
    }
    if (!r.ok) {
      const msg = (data && (data.message || data.error)) || ('HTTP ' + r.status);
      throw Object.assign(new Error('Zernio: ' + clampStr(msg, 300)), { status: r.status });
    }
    return data;
  } finally { clearTimeout(t); }
}
const zernioDelay = () => sleep(Number(process.env.ZERNIO_DELAY_MS == null ? 200 : process.env.ZERNIO_DELAY_MS));
function asArray(data, keys) {
  if (Array.isArray(data)) return data;
  if (!data || typeof data !== 'object') return [];
  for (const k of keys) if (Array.isArray(data[k])) return data[k];
  if (data.data && typeof data.data === 'object') return asArray(data.data, keys);
  return [];
}
function pick(obj, names) {
  if (!obj || typeof obj !== 'object') return undefined;
  const pools = [obj, obj.metrics, obj.analytics, obj.insights, obj.stats, obj.statistics, obj.data]
    .filter((x) => x && typeof x === 'object' && !Array.isArray(x));
  for (const pool of pools) for (const n of names) if (pool[n] !== undefined && pool[n] !== null) return pool[n];
  return undefined;
}
function mapZernioPost(post, acc) {
  const metrics = normalizeMetrics({
    views: pick(post, ['views', 'viewCount', 'plays', 'playCount', 'videoViews']),
    reach: pick(post, ['reach', 'uniqueViews', 'accountsReached']),
    impressions: pick(post, ['impressions']),
    likes: pick(post, ['likes', 'likeCount']),
    comments: pick(post, ['comments', 'commentCount']),
    shares: pick(post, ['shares', 'shareCount']),
    saves: pick(post, ['saves', 'saved', 'saveCount']),
    engagementRate: pick(post, ['engagementRate', 'engagement_rate']),
    watchTimeSeconds: pick(post, ['watchTimeSeconds', 'watchTime', 'totalWatchTime', 'igReelsVideoViewTotalTime', 'estimatedMinutesWatched']),
    avgWatchTimeSeconds: pick(post, ['avgWatchTimeSeconds', 'avgWatchTime', 'averageViewDuration', 'ig_reels_avg_watch_time', 'igReelsAvgWatchTime']),
    retentionRate: pick(post, ['retentionRate', 'retention', 'completionRate', 'averageViewPercentage']),
    revenue: pick(post, ['revenue', 'earnings', 'estimatedRevenue'])
  });
  // estimatedMinutesWatched arrives in minutes if that was the source field
  if (metrics.watchTimeSeconds !== null && pick(post, ['watchTimeSeconds', 'watchTime', 'totalWatchTime']) === undefined &&
      pick(post, ['estimatedMinutesWatched']) !== undefined) {
    metrics.watchTimeSeconds = metrics.watchTimeSeconds * 60;
  }
  // Zernio's igReels* watch-time fields are milliseconds, not seconds
  // (verified 25 Dec 2026: igReelsAvgWatchTime 24279 on a 44s reel = 24.3s)
  if (metrics.watchTimeSeconds !== null &&
      pick(post, ['watchTimeSeconds', 'watchTime', 'totalWatchTime', 'estimatedMinutesWatched']) === undefined &&
      pick(post, ['igReelsVideoViewTotalTime']) !== undefined) {
    metrics.watchTimeSeconds = metrics.watchTimeSeconds / 1000;
  }
  if (metrics.avgWatchTimeSeconds !== null &&
      pick(post, ['avgWatchTimeSeconds', 'avgWatchTime', 'averageViewDuration']) === undefined &&
      pick(post, ['igReelsAvgWatchTime', 'ig_reels_avg_watch_time']) !== undefined) {
    metrics.avgWatchTimeSeconds = metrics.avgWatchTimeSeconds / 1000;
  }
  // Zernio reports engagementRate as a percentage; store as a fraction
  if (metrics.engagementRate !== null && metrics.engagementRate > 1) metrics.engagementRate = metrics.engagementRate / 100;
  if (metrics.retentionRate !== null && metrics.retentionRate > 1) metrics.retentionRate = metrics.retentionRate / 100;
  const title = clampStr(pick(post, ['title', 'caption', 'content', 'text', 'description']) || '', 500);
  return {
    externalId: clampStr(pick(post, ['_id', 'id', 'postId', 'platformPostId', 'videoId', 'mediaId']) || '', 200) || null,
    contentId: clampStr(pick(post, ['contentId', 'content_id']) || '', 200) || null,
    accountId: acc.id, platform: acc.platform, language: acc.language,
    title: title || '(untitled)',
    publishedUrl: safeUrl(pick(post, ['platformPostUrl', 'url', 'permalink', 'link', 'postUrl'])),
    publishedAt: (() => { const d = pick(post, ['publishedAt', 'createdAt', 'timestamp', 'date', 'postedAt']);
      const dt = d ? new Date(d) : null; return dt && !isNaN(dt) ? dt.toISOString() : null; })(),
    thumbnailUrl: safeUrl(pick(post, ['thumbnailUrl', 'thumbnail', 'imageUrl', 'mediaUrl', 'coverUrl'])),
    source: 'zernio', publishingStatus: 'published', metrics: metrics
  };
}
let syncInProgress = false;
async function syncZernioConnection(conn) {
  const apiKey = decryptSecret(conn.apiKeyEnc);
  if (!apiKey) throw new Error('Stored API key could not be decrypted (secret.txt changed?). Re-add the connection.');
  const result = { accounts: 0, videos: 0, errors: [] };
  const accountsData = await zernioFetch(apiKey, '/accounts');
  const rawAccounts = asArray(accountsData, ['accounts', 'data', 'items']);
  const syncedAccounts = [];
  for (const ra of rawAccounts) {
    const profileId = typeof ra.profileId === 'object' && ra.profileId ? (ra.profileId._id || ra.profileId.id) : ra.profileId;
    const acc = upsertAccount({
      zernioAccountId: clampStr(ra._id || ra.id || profileId || '', 200) || null,
      zernioConnectionId: conn.id,
      platform: clampStr(ra.platform || 'unknown', 60).toLowerCase(),
      username: clampStr(ra.username || ra.handle || '', 120),
      displayName: clampStr(ra.displayName || ra.name || '', 200),
      profilePicture: safeUrl(ra.profilePicture || ra.profilePictureUrl || ra.avatar),
      profileUrl: safeUrl(ra.profileUrl || ra.url),
      language: conn.defaultLanguage || 'other',
      status: ra.isActive === false ? 'inactive in Zernio' : 'connected (Zernio)',
      source: 'zernio',
      followers: ra.followersCount !== undefined ? numOrNull(ra.followersCount)
        : (ra.followers !== undefined ? numOrNull(ra.followers) : undefined)
    });
    // keep an owner-set language: only apply default to brand-new/other accounts
    syncedAccounts.push(acc);
    result.accounts++;
  }
  saveDb();
  // follower stats (non-fatal; may be gated by Zernio analytics add-on)
  try {
    await zernioDelay();
    const ids = syncedAccounts.map((a) => a.zernioAccountId).filter(Boolean).join(',');
    const from = new Date(Date.now() - 90 * 864e5).toISOString().slice(0, 10);
    const to = new Date().toISOString().slice(0, 10);
    const fsData = await zernioFetch(apiKey,
      '/accounts/follower-stats?accountIds=' + encodeURIComponent(ids) +
      '&fromDate=' + from + '&toDate=' + to + '&granularity=daily');
    const rows = asArray(fsData, ['data', 'stats', 'accounts', 'items', 'results']);
    for (const row of rows) {
      const acc = syncedAccounts.find((a) => a.zernioAccountId === String(row.accountId || row._id || row.id || ''));
      if (!acc) continue;
      const series = Array.isArray(row.data) ? row.data : (Array.isArray(row.history) ? row.history : null);
      const latest = series && series.length ? series[series.length - 1] : row;
      const followers = numOrNull(pick(latest, ['followers', 'followersCount', 'count', 'value']));
      if (followers !== null) upsertAccount({ zernioAccountId: acc.zernioAccountId, platform: acc.platform, username: acc.username, followers: followers, source: 'zernio' });
    }
  } catch (e) {
    if (e.status === 429) throw e;
    result.errors.push('Follower stats unavailable: ' + e.message);
  }
  // analytics per account, paginated
  const fromDate = new Date(Date.now() - 364 * 864e5).toISOString().slice(0, 10);
  const toDate = new Date().toISOString().slice(0, 10);
  for (const acc of syncedAccounts) {
    try {
      const videosBefore = result.videos;
      let page = 1, pages = 1;
      do {
        await zernioDelay();
        const qs = '?accountId=' + encodeURIComponent(acc.zernioAccountId || '') +
          '&platform=' + encodeURIComponent(acc.platform) +
          '&fromDate=' + fromDate + '&toDate=' + toDate + '&limit=100&page=' + page + '&sortBy=date';
        const data = await zernioFetch(apiKey, '/analytics' + qs);
        const posts = asArray(data, ['posts', 'data', 'items', 'results', 'videos']);
        const pag = (data && (data.pagination || data.meta || (data.data && data.data.pagination))) || {};
        pages = Number(pag.pages || pag.totalPages || pag.pageCount || 1) || 1;
        for (const post of posts) { upsertVideo(mapZernioPost(post, acc), 'zernio'); result.videos++; }
        page++;
      } while (page <= pages && page <= 50);
      // Fallback: Zernio's analytics list can return 0 posts while per-post
      // analytics works (verified 25 Dec 2026). List published posts, then
      // fetch each post's analytics individually.
      if (result.videos === videosBefore) {
        for (const source of ['zernio', 'external']) {
          let p = 1, pPages = 1, fetched = 0;
          do {
            await zernioDelay();
            const pqs = '?status=published&accountId=' + encodeURIComponent(acc.zernioAccountId || '') +
              '&source=' + source + '&limit=100&page=' + p + '&view=summary';
            let pdata;
            try { pdata = await zernioFetch(apiKey, '/posts' + pqs); }
            catch (e) { if (e.status === 429) throw e; break; }
            const plist = asArray(pdata, ['posts', 'data', 'items', 'results']);
            const ppag = (pdata && (pdata.pagination || pdata.meta || (pdata.data && pdata.data.pagination))) || {};
            pPages = Number(ppag.pages || ppag.totalPages || ppag.pageCount || 1) || 1;
            for (const post of plist) {
              if (fetched >= 200) break;
              const plats = Array.isArray(post.platforms) ? post.platforms : [];
              const mine = plats.find((x) => String(x.accountId || '') === String(acc.zernioAccountId || '')) ||
                plats.find((x) => String(x.platform || '').toLowerCase() === acc.platform);
              if (plats.length && !mine) continue;
              if (mine && mine.status && mine.status !== 'published') continue;
              const postId = post._id || post.id || post.postId;
              if (!postId) continue;
              fetched++;
              await zernioDelay();
              let detail = null;
              try {
                detail = await zernioFetch(apiKey, '/analytics?postId=' + encodeURIComponent(postId) +
                  '&accountId=' + encodeURIComponent(acc.zernioAccountId || ''));
              } catch (e) { if (e.status === 429) throw e; }
              const merged = Object.assign({}, post, detail || {});
              const pa = detail && Array.isArray(detail.platformAnalytics)
                ? (detail.platformAnalytics.find((x) => String(x.accountId || '') === String(acc.zernioAccountId || '')) ||
                   detail.platformAnalytics.find((x) => String(x.platform || '').toLowerCase() === acc.platform))
                : null;
              if (pa && pa.analytics) merged.analytics = pa.analytics;
              if (!merged.platformPostUrl) merged.platformPostUrl = (pa && pa.platformPostUrl) || (mine && mine.platformPostUrl) || null;
              if (!merged.publishedAt) merged.publishedAt = (mine && mine.publishedAt) || post.scheduledFor || post.createdAt || null;
              if (!merged.title && post.content) merged.title = String(post.content).split('\n')[0];
              upsertVideo(mapZernioPost(merged, acc), 'zernio');
              result.videos++;
            }
            p++;
          } while (p <= pPages && p <= 5);
        }
      }
      // best-effort extras; failures recorded, never fatal
      try {
        await zernioDelay();
        const daily = await zernioFetch(apiKey, '/analytics/daily-metrics?accountId=' +
          encodeURIComponent(acc.zernioAccountId || '') + '&fromDate=' + fromDate + '&toDate=' + toDate);
        acc.dailyMetrics = asArray(daily, ['data', 'metrics', 'items']).slice(-366);
      } catch (e) { if (e.status === 429) throw e; acc.dailyMetricsError = clampStr(e.message, 300); }
      if (acc.platform === 'instagram') {
        try {
          await zernioDelay();
          const ins = await zernioFetch(apiKey, '/analytics/instagram/account-insights?accountId=' +
            encodeURIComponent(acc.zernioAccountId || ''));
          acc.accountInsights = ins && typeof ins === 'object' ? ins : null;
          const f = numOrNull(pick(ins, ['followers', 'followersCount', 'follower_count']));
          if (f !== null) upsertAccount({ zernioAccountId: acc.zernioAccountId, platform: acc.platform, username: acc.username, followers: f, source: 'zernio' });
        } catch (e) { if (e.status === 429) throw e; acc.insightsError = clampStr(e.message, 300); }
      }
      acc.lastSyncAt = nowISO(); acc.lastError = null;
      if (!String(acc.status).startsWith('connected')) acc.status = 'connected (Zernio)';
    } catch (e) {
      acc.lastError = clampStr(e.message, 500);
      result.errors.push(accountLabel(acc) + ': ' + e.message);
      if (e.status === 429) { saveDb(); throw e; }
    }
    saveDb();
  }
  conn.lastSyncAt = nowISO();
  conn.lastError = result.errors.length ? result.errors.join(' | ').slice(0, 1000) : null;
  conn.lastResult = result.accounts + ' accounts, ' + result.videos + ' videos';
  addEvent('sync', 'Zernio sync "' + conn.label + '": ' + conn.lastResult +
    (result.errors.length ? ' (with warnings)' : ''), { status: result.errors.length ? 'warning' : 'ok' });
  saveDb();
  return result;
}
async function testZernioConnection(conn) {
  const apiKey = decryptSecret(conn.apiKeyEnc);
  if (!apiKey) throw new Error('Stored API key could not be decrypted.');
  const data = await zernioFetch(apiKey, '/accounts');
  return asArray(data, ['accounts', 'data', 'items']).length;
}

// ---------------------------------------------------------------- direct OAuth
function buildGoogleAuthUrl(req, state) {
  const cfg = db.oauthConfig;
  const params = new URLSearchParams({
    client_id: cfg.googleClientId,
    redirect_uri: publicOrigin(req) + u(req, '/oauth/google/callback'),
    response_type: 'code',
    scope: 'openid email https://www.googleapis.com/auth/youtube.readonly https://www.googleapis.com/auth/yt-analytics.readonly',
    access_type: 'offline', prompt: 'consent', state: state
  });
  return 'https://accounts.google.com/o/oauth2/v2/auth?' + params.toString();
}
function buildMetaAuthUrl(req, state) {
  const cfg = db.oauthConfig;
  const params = new URLSearchParams({
    client_id: cfg.metaAppId,
    redirect_uri: publicOrigin(req) + u(req, '/oauth/meta/callback'),
    response_type: 'code',
    scope: 'instagram_basic,instagram_manage_insights,pages_show_list,pages_read_engagement',
    state: state
  });
  return 'https://www.facebook.com/v21.0/dialog/oauth?' + params.toString();
}
async function fetchJson(url, opts, label) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), 25000);
  try {
    const r = await fetch(url, Object.assign({ signal: ctrl.signal }, opts || {}));
    const text = await r.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch (e) {}
    if (!r.ok) {
      const msg = (data && ((data.error && (data.error.message || data.error_description)) || data.message)) || ('HTTP ' + r.status);
      throw Object.assign(new Error((label || 'API') + ': ' + clampStr(msg, 300)), { status: r.status, data: data });
    }
    return data;
  } finally { clearTimeout(t); }
}
async function googleAccessToken(acc) {
  const refresh = decryptSecret(acc.oauth && acc.oauth.refreshTokenEnc);
  if (!refresh) throw new Error('No Google refresh token stored — reconnect YouTube in Settings.');
  const body = new URLSearchParams({
    client_id: db.oauthConfig.googleClientId,
    client_secret: decryptSecret(db.oauthConfig.googleClientSecretEnc) || '',
    refresh_token: refresh, grant_type: 'refresh_token'
  });
  const tok = await fetchJson('https://oauth2.googleapis.com/token',
    { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: body.toString() }, 'Google token');
  return tok.access_token;
}
async function syncYouTubeAccount(acc) {
  const access = await googleAccessToken(acc);
  const auth = { headers: { Authorization: 'Bearer ' + access } };
  const ch = await fetchJson('https://www.googleapis.com/youtube/v3/channels?part=snippet,statistics,contentDetails&id=' +
    encodeURIComponent(acc.oauth.channelId), auth, 'YouTube channels');
  const item = ch && ch.items && ch.items[0];
  if (!item) throw new Error('YouTube channel not found for stored channel ID.');
  const stats = item.statistics || {};
  upsertAccount({
    platform: 'youtube', username: (item.snippet && (item.snippet.customUrl || item.snippet.title)) || acc.username,
    displayName: (item.snippet && item.snippet.title) || acc.displayName,
    profilePicture: safeUrl(item.snippet && item.snippet.thumbnails && item.snippet.thumbnails.default && item.snippet.thumbnails.default.url),
    followers: stats.hiddenSubscriberCount ? undefined : numOrNull(stats.subscriberCount),
    status: 'connected (Google OAuth)', source: 'google-oauth', oauth: { channelId: item.id }
  });
  const uploads = item.contentDetails && item.contentDetails.relatedPlaylists && item.contentDetails.relatedPlaylists.uploads;
  let videos = 0;
  if (uploads) {
    const pl = await fetchJson('https://www.googleapis.com/youtube/v3/playlistItems?part=contentDetails&maxResults=50&playlistId=' +
      encodeURIComponent(uploads), auth, 'YouTube uploads');
    const ids = ((pl && pl.items) || []).map((i) => i.contentDetails && i.contentDetails.videoId).filter(Boolean);
    for (let i = 0; i < ids.length; i += 50) {
      const batch = ids.slice(i, i + 50);
      const vd = await fetchJson('https://www.googleapis.com/youtube/v3/videos?part=snippet,statistics&id=' +
        encodeURIComponent(batch.join(',')), auth, 'YouTube videos');
      for (const v of (vd && vd.items) || []) {
        const st = v.statistics || {};
        upsertVideo({
          externalId: v.id, accountId: acc.id, platform: 'youtube', language: acc.language,
          title: clampStr(v.snippet && v.snippet.title, 500) || '(untitled)',
          publishedUrl: 'https://www.youtube.com/watch?v=' + v.id,
          publishedAt: v.snippet && v.snippet.publishedAt,
          thumbnailUrl: safeUrl(v.snippet && v.snippet.thumbnails && (v.snippet.thumbnails.medium || v.snippet.thumbnails.default || {}).url),
          source: 'google-oauth', publishingStatus: 'published',
          metrics: { views: numOrNull(st.viewCount), likes: numOrNull(st.likeCount), comments: numOrNull(st.commentCount) }
        }, 'google-oauth');
        videos++;
      }
    }
  }
  // YouTube Analytics (watch time etc.); revenue separately — failure = unavailable, not zero
  try {
    const end = new Date().toISOString().slice(0, 10);
    const start = new Date(Date.now() - 364 * 864e5).toISOString().slice(0, 10);
    const rep = await fetchJson('https://youtubeanalytics.googleapis.com/v2/reports?ids=channel==MINE' +
      '&startDate=' + start + '&endDate=' + end +
      '&metrics=views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained' +
      '&dimensions=video&maxResults=200&sort=-views', auth, 'YouTube Analytics');
    const headers = ((rep && rep.columnHeaders) || []).map((h) => h.name);
    for (const row of (rep && rep.rows) || []) {
      const rec = {}; headers.forEach((h, i) => { rec[h] = row[i]; });
      if (!rec.video) continue;
      upsertVideo({
        externalId: rec.video, accountId: acc.id, platform: 'youtube', language: acc.language,
        metrics: {
          views: numOrNull(rec.views),
          watchTimeSeconds: rec.estimatedMinutesWatched != null ? Number(rec.estimatedMinutesWatched) * 60 : null,
          avgWatchTimeSeconds: numOrNull(rec.averageViewDuration),
          retentionRate: rec.averageViewPercentage != null ? Number(rec.averageViewPercentage) / 100 : null
        }
      }, 'google-oauth');
    }
    try {
      const rev = await fetchJson('https://youtubeanalytics.googleapis.com/v2/reports?ids=channel==MINE' +
        '&startDate=' + start + '&endDate=' + end + '&metrics=estimatedRevenue&dimensions=video&maxResults=200',
        auth, 'YouTube revenue');
      const rh = ((rev && rev.columnHeaders) || []).map((h) => h.name);
      for (const row of (rev && rev.rows) || []) {
        const rec = {}; rh.forEach((h, i) => { rec[h] = row[i]; });
        if (rec.video) upsertVideo({ externalId: rec.video, accountId: acc.id, platform: 'youtube', language: acc.language,
          metrics: { revenue: numOrNull(rec.estimatedRevenue) } }, 'google-oauth');
      }
    } catch (e) { acc.revenueNote = 'Revenue unavailable: ' + clampStr(e.message, 200); }
  } catch (e) { acc.analyticsNote = 'YouTube Analytics unavailable: ' + clampStr(e.message, 200); }
  acc.lastSyncAt = nowISO(); acc.lastError = null;
  saveDb();
  return { videos: videos };
}
async function syncInstagramAccount(acc) {
  const token = decryptSecret(acc.oauth && (acc.oauth.pageTokenEnc || acc.oauth.accessTokenEnc));
  if (!token) throw new Error('No Meta token stored — reconnect Instagram in Settings.');
  if (acc.oauth.tokenExpiresAt && new Date(acc.oauth.tokenExpiresAt) <= new Date()) {
    acc.status = 'reconnect needed (Meta token expired)';
    acc.lastError = 'Meta token expired — reconnect in Settings.';
    saveDb();
    throw new Error(acc.lastError);
  }
  const igId = acc.oauth.igUserId;
  const prof = await fetchJson('https://graph.facebook.com/v21.0/' + encodeURIComponent(igId) +
    '?fields=username,name,profile_picture_url,followers_count,media_count&access_token=' + encodeURIComponent(token), {}, 'Instagram profile');
  upsertAccount({
    platform: 'instagram', username: prof.username || acc.username, displayName: prof.name || acc.displayName,
    profilePicture: safeUrl(prof.profile_picture_url), followers: numOrNull(prof.followers_count),
    status: 'connected (Meta OAuth)', source: 'meta-oauth', oauth: { igUserId: igId }
  });
  const media = await fetchJson('https://graph.facebook.com/v21.0/' + encodeURIComponent(igId) +
    '/media?fields=id,caption,media_type,permalink,thumbnail_url,media_url,timestamp,like_count,comments_count&limit=50&access_token=' +
    encodeURIComponent(token), {}, 'Instagram media');
  let videos = 0;
  for (const m of (media && media.data) || []) {
    const metrics = { likes: numOrNull(m.like_count), comments: numOrNull(m.comments_count) };
    // insights: try the full set, then a basic set; missing metrics stay unavailable
    const tryMetrics = async (list) => {
      const ins = await fetchJson('https://graph.facebook.com/v21.0/' + encodeURIComponent(m.id) +
        '/insights?metric=' + list + '&access_token=' + encodeURIComponent(token), {}, 'Instagram insights');
      for (const row of (ins && ins.data) || []) {
        const val = row.values && row.values[0] ? row.values[0].value : row.value;
        if (row.name === 'views') metrics.views = numOrNull(val);
        else if (row.name === 'reach') metrics.reach = numOrNull(val);
        else if (row.name === 'likes') metrics.likes = numOrNull(val);
        else if (row.name === 'comments') metrics.comments = numOrNull(val);
        else if (row.name === 'shares') metrics.shares = numOrNull(val);
        else if (row.name === 'saved') metrics.saves = numOrNull(val);
        else if (row.name === 'ig_reels_avg_watch_time') metrics.avgWatchTimeSeconds = numOrNull(val) != null ? Number(val) / 1000 : null;
      }
    };
    try { await tryMetrics('views,reach,likes,comments,shares,saved,ig_reels_avg_watch_time'); }
    catch (e1) {
      try { await tryMetrics('reach,likes,comments,shares,saved'); }
      catch (e2) { acc.insightsError = 'Some Instagram insights unavailable: ' + clampStr(e2.message, 200); }
    }
    upsertVideo({
      externalId: m.id, accountId: acc.id, platform: 'instagram', language: acc.language,
      title: clampStr((m.caption || '').split('\n')[0], 500) || '(untitled reel)',
      publishedUrl: safeUrl(m.permalink), publishedAt: m.timestamp || null,
      thumbnailUrl: safeUrl(m.thumbnail_url || m.media_url),
      source: 'meta-oauth', publishingStatus: 'published', metrics: metrics
    }, 'meta-oauth');
    videos++;
  }
  acc.lastSyncAt = nowISO(); acc.lastError = null;
  saveDb();
  return { videos: videos };
}
async function syncAll() {
  if (syncInProgress) return { skipped: true, message: 'A sync is already running.' };
  syncInProgress = true;
  const summary = [];
  try {
    for (const conn of db.zernioConnections) {
      try { const r = await syncZernioConnection(conn); summary.push(conn.label + ': ' + r.accounts + ' accounts, ' + r.videos + ' videos'); }
      catch (e) { conn.lastError = clampStr(e.message, 500); summary.push(conn.label + ': FAILED — ' + e.message); saveDb(); }
    }
    for (const acc of db.accounts) {
      if (acc.oauth && acc.oauth.channelId && acc.oauth.refreshTokenEnc) {
        try { const r = await syncYouTubeAccount(acc); summary.push(accountLabel(acc) + ': ' + r.videos + ' videos'); }
        catch (e) { acc.lastError = clampStr(e.message, 500); summary.push(accountLabel(acc) + ': FAILED — ' + e.message); saveDb(); }
      } else if (acc.oauth && acc.oauth.igUserId && (acc.oauth.pageTokenEnc || acc.oauth.accessTokenEnc)) {
        try { const r = await syncInstagramAccount(acc); summary.push(accountLabel(acc) + ': ' + r.videos + ' videos'); }
        catch (e) { acc.lastError = clampStr(e.message, 500); summary.push(accountLabel(acc) + ': FAILED — ' + e.message); saveDb(); }
      }
    }
    db.settings.lastGlobalSyncAt = nowISO();
    addEvent('sync', 'Global sync finished. ' + (summary.join('; ') || 'Nothing connected yet — add a Zernio key or connect an account in Settings.'),
      { status: summary.some((s) => s.includes('FAILED')) ? 'warning' : 'ok' });
    saveDb();
    return { skipped: false, summary: summary };
  } finally { syncInProgress = false; }
}
// scheduler: check every 15 minutes
const scheduler = setInterval(() => {
  try {
    if (dbError || syncInProgress) return;
    const hours = Number(db.settings.syncIntervalHours || 6);
    if (!hours || hours <= 0) return;
    const last = db.settings.lastGlobalSyncAt ? new Date(db.settings.lastGlobalSyncAt).getTime() : 0;
    const hasSources = db.zernioConnections.length > 0 ||
      db.accounts.some((a) => a.oauth && (a.oauth.refreshTokenEnc || a.oauth.pageTokenEnc || a.oauth.accessTokenEnc));
    if (hasSources && Date.now() - last >= hours * 3600e3) {
      syncAll().catch((e) => console.error('[analytics] scheduled sync failed:', e.message));
    }
  } catch (e) { /* scheduler must never crash the app */ }
}, 15 * 60 * 1000);
if (scheduler.unref) scheduler.unref();

// ---------------------------------------------------------------- pages
function filterForm(req, q, opts) {
  const o = opts || {};
  const rangeOpts = [['7', 'Last 7 days'], ['30', 'Last 30 days'], ['90', 'Last 90 days'], ['365', 'Last 365 days'], ['all', 'All time']];
  const sel = (name, options, current) => '<select id="filter-' + name + '" name="' + name + '">' + options.map((op) =>
    '<option value="' + esc(op[0]) + '"' + (String(current || '') === String(op[0]) ? ' selected' : '') + '>' + esc(op[1]) + '</option>').join('') + '</select>';
  return '<form class="filters" method="get" action="' + u(req, o.action || '/') + '">' +
    '<div><label for="filter-range">Published in</label>' + sel('range', rangeOpts, q.range || '30') + '</div>' +
    '<div><label for="filter-language">Language</label>' + sel('language', [['all', 'All'], ['english', 'English'], ['hindi', 'Hindi'], ['other', 'Other']], q.language || 'all') + '</div>' +
    (o.allAccounts ? '' : '<div><label for="filter-account">Account</label>' + sel('account', [['all', 'All accounts']].concat(db.accounts.map((a) => [a.id, accountLabel(a)])), q.account || 'all') + '</div>') +
    (o.search ? '<div><label for="filter-search">Search</label><input id="filter-search" type="search" name="search" value="' + esc(q.search || '') + '" placeholder="title or content ID"></div>' : '') +
    '<div class="filter-actions"><button type="submit">' + icon('filter') + ' Apply filters</button><a class="btn ghost" href="' + u(req,o.action || '/') + '">Reset</a></div></form>' +
    '<p class="filter-note">Date range filters publish dates. Metrics are lifetime totals, not daily audience activity.</p>';
}
function kpi(label, value, sub, symbol) {
  return '<div class="card kpi' + (symbol?' primary':'') + '"><div class="kpi-top"><div class="label">' + esc(label) + '</div>' +
    (symbol?'<span class="kpi-icon">'+icon(symbol)+'</span>':'') + '</div><div class="value">' + esc(value) +
    '</div>' + (sub ? '<div class="sub">' + esc(sub) + '</div>' : '') + '</div>';
}
function platformBadge(platform) {
  const name=String(platform||'unknown').toLowerCase();
  return '<span class="platform '+(name==='youtube'||name==='instagram'?name:'')+'">'+icon(name==='youtube'||name==='instagram'?name:'videos')+' '+esc(platform||'unknown')+'</span>';
}
function videoRow(req, v) {
  const acc = findAccountById(v.accountId);
  const m = v.metrics || {};
  const cell=(v,formatted)=>'<td class="metric-cell" data-kind="number" data-sort-value="'+esc(v==null?'':v)+'" title="'+esc(v==null?'Unavailable':(formatted.includes('%')?formatted:fmtFull(v)))+'">'+esc(formatted)+'</td>';
  const thumb=v.thumbnailUrl?'<img class="thumb" src="'+esc(v.thumbnailUrl)+'" alt="" loading="lazy" onerror="this.hidden=true;this.nextElementSibling.removeAttribute(\'hidden\')">' : '';
  return '<tr><td data-sort-value="'+esc(v.title||'')+'"><div class="video-info">'+thumb+'<span class="thumb-placeholder" '+(v.thumbnailUrl?'hidden':'')+'>'+icon('videos')+'</span>'+
    '<div><a class="video-title" href="'+u(req,'/videos/'+v.id)+'">'+esc(v.title||'(untitled)')+'</a><div class="small">'+platformBadge(v.platform)+' · '+esc(acc?accountLabel(acc):'unknown')+'<br>'+esc(fmtDate(v.publishedAt))+'</div></div></div></td>'+
    '<td data-sort-value="'+esc(v.language||'')+'">'+langTag(v.language)+'</td>'+
    cell(m.views,fmtNum(m.views))+cell(m.reach,fmtNum(m.reach))+cell(m.likes,fmtNum(m.likes))+cell(m.comments,fmtNum(m.comments))+cell(m.shares,fmtNum(m.shares))+cell(m.saves,fmtNum(m.saves))+cell(m.engagementRate,fmtPct(m.engagementRate))+'</tr>';
}
function videoTable(req, vids) {
  if (!vids.length) return '<div class="empty">'+icon('inbox')+'<strong>No videos to show</strong>Sync connected accounts or let a Muse agent report analytics.<br><a class="btn ghost" href="'+u(req,'/settings')+'">Manage connections</a></div>';
  return '<div class="table-shell" data-video-table><div class="tblwrap video-table"><table><thead><tr>'+
    ['Video','Language','Views','Reach','Likes','Comments','Shares','Saves','Eng.'].map(t=>'<th scope="col" data-sort>'+t+'</th>').join('')+
    '</tr></thead><tbody>'+vids.map(v=>videoRow(req,v)).join('')+'</tbody></table></div></div>';
}
function bucketSeries(vids, range) {
  const days = { '7': 7, '30': 30, '90': 90, '365': 365 }[range] || 30;
  const now = new Date();
  const dates = vids.filter(v=>v.publishedAt).map(v=>new Date(v.publishedAt)).filter(d=>Number.isFinite(d.getTime()));
  let start = new Date(now.getTime()-days*864e5);
  if(range==='all' && dates.length)start=new Date(Math.min(now.getTime(),...dates.map(d=>d.getTime())));
  const span=(now-start)/864e5;
  const mode=span<=31?'day':span<=120?'week':'month';
  const floor=d=>{
    d=new Date(d); d.setUTCHours(0,0,0,0);
    if(mode==='week')d.setUTCDate(d.getUTCDate()-((d.getUTCDay()+6)%7));
    if(mode==='month')d.setUTCDate(1);
    return d;
  };
  const keyOf=d=>floor(d).toISOString().slice(0,mode==='month'?7:10);
  const buckets=new Map();
  const label=k=>mode==='month'?k.slice(2):k.slice(5);
  for(let d=floor(start),limit=0;d<=now && limit<2400;limit++){
    const k=keyOf(d);buckets.set(k,{label:label(k),published:0,views:null});
    if(mode==='month')d.setUTCMonth(d.getUTCMonth()+1);else d.setUTCDate(d.getUTCDate()+(mode==='week'?7:1));
  }
  for(const v of vids){
    const d=new Date(v.publishedAt);if(!v.publishedAt||!Number.isFinite(d.getTime()))continue;
    const k=keyOf(d);if(!buckets.has(k))buckets.set(k,{label:label(k),published:0,views:null});
    const b=buckets.get(k);b.published++;
    if(v.metrics&&v.metrics.views!=null)b.views=(b.views||0)+Number(v.metrics.views);
  }
  return {mode,rows:Array.from(buckets.entries()).sort((a,b)=>a[0].localeCompare(b[0])).map(e=>e[1])};
}
function pageOverview(req, sess, q) {
  const vids=filterVideos(q),agg=aggregate(vids);
  const accs=db.accounts.filter(a=>(!q.language||q.language==='all'||a.language===q.language)&&(!q.account||q.account==='all'||a.id===q.account));
  const followersVals=accs.map(a=>a.followers).filter(x=>x!=null);
  const followers=followersVals.length?followersVals.reduce((a,b)=>a+b,0):null;
  const connected=accs.filter(a=>String(a.status).startsWith('connected')).length;
  const en=aggregate(vids.filter(v=>v.language==='english')),hi=aggregate(vids.filter(v=>v.language==='hindi'));
  const series=bucketSeries(vids,q.range||'30');
  const maxLang=Math.max(1,en.views||0,hi.views||0);
  const languageRow=(label,agg,cls)=>'<div class="lang-overview-row"><div><span class="tag '+cls+'">'+label+'</span><div class="small" style="margin-top:5px">'+agg.videos+' video'+(agg.videos===1?'':'s')+'</div></div><div style="text-align:right"><strong>'+fmtNum(agg.views)+'</strong><div class="small">views</div></div><div class="track '+(cls==='hi'?'hindi':'')+'">'+(agg.views!=null?'<span style="width:'+Math.min(100,Math.max(0,agg.views/maxLang*100))+'%"></span>':'')+'</div></div>';
  let html='';
  if(!db.accounts.length||(!db.zernioConnections.length&&!db.videos.length)){
    html+='<div class="notice warn onboarding"><div><strong class="onboard-title">Connect your first data source</strong>Add a Zernio connection or let your Muse agent push analytics. No sample numbers are shown.</div><a class="btn" href="'+u(req,'/settings')+'">Connect accounts '+icon('arrow')+'</a></div>';
  }
  html+=filterForm(req,q,{});
  html+='<div class="primary-grid">'+
    kpi('Total views',fmtNum(agg.views),agg.views==null?'Unavailable from sources':fmtFull(agg.views),'eye')+
    kpi('Reach',fmtNum(agg.reach),'Sum, not unique audience','reach')+
    kpi('Followers',fmtNum(followers),followers==null?'Unavailable':accs.length+' account'+(accs.length===1?'':'s'),'accounts')+
    kpi('Published videos',fmtNum(agg.videos),connected+' connected account'+(connected===1?'':'s'),'videos')+'</div>'+
    '<details class="metric-detail"><summary><span>More performance metrics</span>'+icon('chevron')+'</summary><div class="grid">'+
    kpi('Impressions',fmtNum(agg.impressions))+kpi('Likes',fmtNum(agg.likes))+kpi('Comments',fmtNum(agg.comments))+
    kpi('Shares',fmtNum(agg.shares))+kpi('Saves',fmtNum(agg.saves))+
    kpi('Engagement rate',fmtPct(agg.engagementRate),'Average / derived where available')+
    kpi('Watch time',fmtDur(agg.watchTimeSeconds))+kpi('Avg view duration',fmtDur(agg.avgWatchTimeSeconds))+
    kpi('Revenue',agg.revenue==null?'—':fmtFull(agg.revenue),agg.revenue==null?'Unavailable':'')+'</div></details>';
  html+='<div class="chart-grid"><div class="card chart-card"><div class="chart-header"><div><h3>Content performance</h3><p class="small">By '+esc(series.mode)+' of publication</p></div>'+
    '<div class="chart-tabs" role="tablist" aria-label="Chart metric" data-chart-tabs><button id="chart-tab-views" role="tab" aria-controls="chart-views" aria-selected="true" type="button">Views</button><button id="chart-tab-publishing" role="tab" aria-controls="chart-publishing" aria-selected="false" tabindex="-1" type="button">Publishing</button></div></div>'+
    '<div class="chart-panel" id="chart-views" role="tabpanel" aria-labelledby="chart-tab-views">'+
    barChart(series.rows.map(r=>({label:r.label,value:r.views})),{title:'Lifetime views by publication date'})+
    '<div class="chart-legend"><span class="legend-dot"></span>Lifetime views of videos published in each period</div></div>'+
    '<div class="chart-panel" id="chart-publishing" role="tabpanel" aria-labelledby="chart-tab-publishing" hidden>'+
    barChart(series.rows.map(r=>({label:r.label,value:r.published})),{title:'Published videos by date',secondary:true})+
    '<div class="chart-legend"><span class="legend-dot mint"></span>Videos published</div></div></div>'+
    '<div class="card lang-summary"><div class="chart-header"><div><h3>English vs Hindi</h3><p class="small">Lifetime views of filtered videos</p></div></div>'+
    languageRow('English',en,'en')+languageRow('Hindi',hi,'hi')+
    '<a class="btn ghost" href="'+u(req,'/compare')+'?range='+encodeURIComponent(q.range||'30')+'">Compare accounts '+icon('arrow')+'</a></div></div>';
  const cmpRow=(label,a,b,fmt)=>'<tr><td>'+esc(label)+'</td><td>'+esc(fmt(a))+'</td><td>'+esc(fmt(b))+'</td></tr>';
  html+='<details class="metric-detail"><summary><span>Detailed language comparison</span>'+icon('chevron')+'</summary><div class="tblwrap"><table><thead><tr><th>Metric</th><th>English</th><th>Hindi</th></tr></thead><tbody>'+
    cmpRow('Videos',en.videos,hi.videos,fmtNum)+cmpRow('Views',en.views,hi.views,fmtNum)+cmpRow('Reach',en.reach,hi.reach,fmtNum)+
    cmpRow('Likes',en.likes,hi.likes,fmtNum)+cmpRow('Comments',en.comments,hi.comments,fmtNum)+cmpRow('Shares',en.shares,hi.shares,fmtNum)+
    cmpRow('Saves',en.saves,hi.saves,fmtNum)+cmpRow('Engagement rate',en.engagementRate,hi.engagementRate,fmtPct)+cmpRow('Watch time',en.watchTimeSeconds,hi.watchTimeSeconds,fmtDur)+
    '</tbody></table></div></details>';
  const withViews=vids.filter(v=>v.metrics&&v.metrics.views!=null).sort((a,b)=>b.metrics.views-a.metrics.views);
  html+='<div class="section-head"><div><h2>Top performing videos</h2><p class="small">Ranked by lifetime views</p></div><a href="'+u(req,'/videos')+'?range='+encodeURIComponent(q.range||'30')+'&language='+encodeURIComponent(q.language||'all')+'&account='+encodeURIComponent(q.account||'all')+'">All videos '+icon('arrow')+'</a></div>'+
    videoTable(req,withViews.slice(0,5))+
    '<details class="metric-detail"><summary><span>Lowest performing videos</span>'+icon('chevron')+'</summary>'+
    (withViews.length>5?videoTable(req,withViews.slice(-5).reverse()):'<p class="muted">At least 6 videos with known views are needed to show the lowest performers.</p>')+'</details>';
  return layout(req,sess,'Overview','Overview',html);
}

// ---------------------------------------------------------------- channel grouping
function channelInfoForAccount(a) {
  const norm = (x) => String(x || '').toLowerCase().replace(/[^a-z0-9]/g, '');
  const user = norm(a.username), name = norm(a.displayName);
  const both = user + ' ' + name;
  if (/twilightfacts/.test(both)) return { slug: 'twilight-facts', name: 'Twilight Facts', order: 2 };
  if (/midnightmechanics/.test(both)) return { slug: 'midnight-mechanics', name: 'Midnight Mechanics', order: 3 };
  if (/duskfactsin/.test(both) || (a.language === 'hindi' && /duskfacts/.test(both)))
    return { slug: 'dusk-facts-in', name: 'Dusk Facts IN', order: 4 };
  if (/duskfacts/.test(both)) return { slug: 'dusk-facts', name: 'Dusk Facts', order: 1 };
  const base = (a.displayName || a.username || a.id || 'channel').trim();
  const slug = base.toLowerCase().replace(/^the\s+/, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'channel';
  return { slug: slug + (a.language && a.language !== 'english' ? '-' + a.language : ''), name: base, order: 99 };
}
function channelGroups() {
  const map = new Map();
  for (const a of db.accounts) {
    const info = channelInfoForAccount(a);
    if (!map.has(info.slug)) map.set(info.slug, Object.assign({}, info, { accounts: [] }));
    map.get(info.slug).accounts.push(a);
  }
  return Array.from(map.values()).sort((x, y) => x.order - y.order || x.name.localeCompare(y.name)).map((ch) => {
    ch.accounts.sort((a, b) => String(a.platform).localeCompare(String(b.platform)));
    ch.videos = db.videos.filter((v) => ch.accounts.some((a) => a.id === v.accountId))
      .sort((a, b) => new Date(b.publishedAt || 0) - new Date(a.publishedAt || 0));
    ch.agg = aggregateAccounts(ch.accounts, ch.videos);
    const fol = ch.accounts.map((a) => a.followers).filter((x) => x !== null && x !== undefined);
    ch.followers = fol.length ? fol.reduce((x, y) => x + Number(y), 0) : null;
    return ch;
  });
}
function channelHandles(ch) {
  return ch.accounts.map((a) => platformBadge(a.platform) + ' <strong>' +
    esc(a.username ? '@' + a.username : a.displayName || a.id) + '</strong>').join(' &nbsp;·&nbsp; ');
}
function channelStat(label, value) {
  return '<div><span class="small">' + esc(label) + '</span><strong>' + esc(value) + '</strong></div>';
}
function channelCards(req) {
  const groups = channelGroups();
  if (!groups.length) return '';
  return '<h2>Channels</h2><p class="small">Click a channel card to open its full stats page in a new tab.</p>' +
    '<div class="account-grid channel-grid">' + groups.map((ch) =>
      '<a class="card account-card channel-card channel-'+ch.slug+'" href="' + u(req, '/channels/' + ch.slug) + '" target="_blank" rel="noopener">' +
      '<div class="account-title"><div class="account-avatar">' + icon('accounts') + '</div>' +
      '<div class="account-title-text"><strong>' + esc(ch.name) + '</strong><div class="small">' + channelHandles(ch) + '</div></div>' +
      langTag(ch.accounts[0] && ch.accounts[0].language) + '</div>' +
      '<div class="account-numbers channel-numbers">' +
      channelStat('Followers', fmtNum(ch.followers)) + channelStat('Videos', fmtNum(ch.agg.videos)) +
      channelStat('Views', fmtNum(ch.agg.views)) + channelStat('Reach', fmtNum(ch.agg.reach)) +
      channelStat('Likes', fmtNum(ch.agg.likes)) + channelStat('Comments', fmtNum(ch.agg.comments)) +
      channelStat('Shares', fmtNum(ch.agg.shares)) + channelStat('Saves', fmtNum(ch.agg.saves)) +
      '</div><div class="small">Open full channel stats ' + icon('arrow') + '</div></a>'
    ).join('') + '</div>';
}
function channelVideoTable(req, vids) {
  if (!vids.length) return '<div class="empty">' + icon('inbox') + '<strong>No videos yet for this channel</strong>Videos will appear here after sync/agent push.</div>';
  const cell = (val, formatted) => '<td class="metric-cell" data-kind="number" data-sort-value="' + esc(val == null ? '' : val) + '">' + esc(formatted) + '</td>';
  return '<div class="table-shell" data-video-table><div class="tblwrap video-table"><table><thead><tr>' +
    ['Video','Views','Reach','Impressions','Likes','Comments','Shares','Saves','Eng.','Watch time','Avg view','Retention','Revenue']
      .map((t) => '<th scope="col" data-sort>' + t + '</th>').join('') + '</tr></thead><tbody>' +
    vids.map((v) => {
      const acc = findAccountById(v.accountId), m = v.metrics || {};
      const thumb = v.thumbnailUrl ? '<img class="thumb" src="' + esc(v.thumbnailUrl) + '" alt="" loading="lazy" onerror="this.hidden=true;this.nextElementSibling.removeAttribute(\'hidden\')">' : '';
      return '<tr><td data-sort-value="' + esc(v.title || '') + '"><div class="video-info">' + thumb +
        '<span class="thumb-placeholder" ' + (v.thumbnailUrl ? 'hidden' : '') + '>' + icon('videos') + '</span>' +
        '<div><a class="video-title" href="' + u(req, '/videos/' + v.id) + '">' + esc(v.title || '(untitled)') + '</a>' +
        '<div class="small">' + platformBadge(v.platform) + ' · ' + esc(acc ? accountLabel(acc) : 'unknown') + '<br>' + esc(fmtDate(v.publishedAt)) +
        (v.publishedUrl ? ' · <a href="' + esc(v.publishedUrl) + '" target="_blank" rel="noopener noreferrer">Open ↗</a>' : '') +
        '</div></div></div></td>' +
        cell(m.views, fmtNum(m.views)) + cell(m.reach, fmtNum(m.reach)) + cell(m.impressions, fmtNum(m.impressions)) +
        cell(m.likes, fmtNum(m.likes)) + cell(m.comments, fmtNum(m.comments)) + cell(m.shares, fmtNum(m.shares)) +
        cell(m.saves, fmtNum(m.saves)) + cell(m.engagementRate, fmtPct(m.engagementRate)) +
        cell(m.watchTimeSeconds, fmtDur(m.watchTimeSeconds)) + cell(m.avgWatchTimeSeconds, fmtDur(m.avgWatchTimeSeconds)) +
        cell(m.retentionRate, fmtPct(m.retentionRate)) +
        cell(m.revenue, m.revenue == null ? '—' : fmtFull(m.revenue)) + '</tr>';
    }).join('') + '</tbody></table></div></div>';
}
function pageChannel(req, sess, slug) {
  const ch = channelGroups().find((c) => c.slug === slug);
  if (!ch) return null;
  const agg = ch.agg;
  let html = '<p><a href="' + u(req, '/accounts') + '">← All channels & accounts</a></p>' +
    '<div class="section-head channel-hero channel-'+ch.slug+'" style="margin-top:0"><div><h2>' + esc(ch.name) + '</h2>' +
    '<p class="small">' + channelHandles(ch) + '</p></div>' + langTag(ch.accounts[0] && ch.accounts[0].language) + '</div>' +
    '<div class="primary-grid">' +
    kpi('Followers', fmtNum(ch.followers), ch.followers == null ? 'Unavailable' : 'Sum across platforms', 'accounts') +
    kpi('Total views', fmtNum(agg.views), agg.views == null ? 'Unavailable' : fmtFull(agg.views), 'eye') +
    kpi('Reach', fmtNum(agg.reach), 'Sum, not unique audience', 'reach') +
    kpi('Videos', fmtNum(agg.videos), ch.accounts.length + ' connected account(s)', 'videos') + '</div>' +
    '<div class="grid" style="margin-top:12px">' +
    kpi('Impressions', fmtNum(agg.impressions)) + kpi('Likes', fmtNum(agg.likes)) +
    kpi('Comments', fmtNum(agg.comments)) + kpi('Shares', fmtNum(agg.shares)) +
    kpi('Saves', fmtNum(agg.saves)) + kpi('Engagement rate', fmtPct(agg.engagementRate)) +
    kpi('Watch time', fmtDur(agg.watchTimeSeconds)) + kpi('Avg view duration', fmtDur(agg.avgWatchTimeSeconds)) +
    kpi('Retention', fmtPct(agg.retentionRate)) +
    kpi('Revenue', agg.revenue == null ? '—' : fmtFull(agg.revenue), agg.revenue == null ? 'Unavailable' : '') +
    '</div><p class="small">Missing metrics show — (unavailable), never 0. Reach/followers are sums across platforms, not unique audience.</p>';
  html += '<h2>By platform</h2><div class="tblwrap"><table><thead><tr><th>Account</th><th>Followers</th><th>Videos</th><th>Views</th><th>Reach</th><th>Likes</th><th>Comments</th><th>Shares</th><th>Saves</th><th>Watch time</th><th>Last sync</th></tr></thead><tbody>' +
    ch.accounts.map((a) => {
      const av = ch.videos.filter((v) => v.accountId === a.id), aa = aggregateAccounts([a], av);
      return '<tr><td><b>' + esc(accountLabel(a)) + '</b>' +
        (a.profileUrl ? '<div class="small"><a href="' + esc(a.profileUrl) + '" target="_blank" rel="noopener noreferrer">View profile ↗</a></div>' : '') +
         '</td><td>' + fmtNum(a.followers) + '</td><td>' + fmtNum(aa.videos) + '</td><td>' + fmtNum(aa.views) + '</td>' +
        '<td>' + fmtNum(aa.reach) + '</td><td>' + fmtNum(aa.likes) + '</td><td>' + fmtNum(aa.comments) + '</td>' +
        '<td>' + fmtNum(aa.shares) + '</td><td>' + fmtNum(aa.saves) + '</td><td>' + fmtDur(aa.watchTimeSeconds) + '</td>' +
        '<td>' + esc(fmtDate(a.lastSyncAt)) + '</td></tr>';
    }).join('') + '</tbody></table></div>';
  const withViews = ch.videos.filter((v) => v.metrics && v.metrics.views != null);
  if (withViews.length) {
    const top = withViews.slice().sort((a, b) => b.metrics.views - a.metrics.views)[0];
    html += '<p class="small">Top video: <a href="' + u(req, '/videos/' + top.id) + '">' + esc(top.title || '(untitled)') +
      '</a> — ' + fmtNum(top.metrics.views) + ' views</p>';
  }
  html += '<h2>All videos (' + ch.videos.length + ')</h2>' + channelVideoTable(req, ch.videos);
  return layout(req, sess, ch.name, 'Accounts', html);
}

function pageAccounts(req,sess,q) {
  let html=channelCards(req)+'<div class="section-head"><div><h2>Connected accounts ('+db.accounts.length+')</h2></div><a href="'+u(req,'/settings')+'">Manage integrations '+icon('arrow')+'</a></div>';
  if(!db.accounts.length)html+='<div class="empty">'+icon('accounts')+'<strong>No accounts connected</strong>Add a Zernio connection, connect via OAuth or let an agent report data.<br><a class="btn" href="'+u(req,'/settings')+'">Set up connection</a></div>';
  else html+='<div class="account-grid">'+db.accounts.map(a=>{
    const count=db.videos.filter(v=>v.accountId===a.id).length;
    const connected=String(a.status).startsWith('connected');
    const statusClass=connected?'ok':a.lastError?'bad':'';
    const platform=String(a.platform||'').toLowerCase();
    return '<article class="card account-card"><div class="account-title"><div class="account-avatar">'+(a.profilePicture?'<img alt="" src="'+esc(a.profilePicture)+'" onerror="this.remove()">':icon(platform==='youtube'||platform==='instagram'?platform:'accounts'))+'</div>'+
    '<div class="account-title-text"><strong>'+esc(a.username?'@'+a.username:a.displayName||a.id)+'</strong><div class="small">'+platformBadge(a.platform)+(a.displayName?' · '+esc(a.displayName):'')+'</div></div>'+langTag(a.language)+'</div>'+
    '<div class="rowflex"><span class="tag '+statusClass+'">'+esc(a.status||'Unknown')+'</span>'+(a.profileUrl?'<a class="small" href="'+esc(a.profileUrl)+'" target="_blank" rel="noopener noreferrer">View profile ↗</a>':'')+'</div>'+
    (a.lastError?'<div class="notice bad">'+esc(a.lastError)+'</div>':'')+
    '<div class="account-numbers"><div><span class="small">Followers</span><strong>'+fmtNum(a.followers)+'</strong></div><div><span class="small">Videos</span><strong>'+count+'</strong></div></div>'+
    '<div class="account-bottom"><div class="small">Last sync<br>'+esc(fmtDate(a.lastSyncAt))+'</div><div class="account-actions"><form class="inline" method="post" action="'+u(req,'/accounts/'+a.id+'/sync')+'">'+csrfField(sess)+'<button class="ghost" type="submit">'+icon('refresh')+' Sync</button></form><a class="btn ghost" href="'+u(req,'/accounts/'+a.id+'/edit')+'">Edit</a></div></div></article>';
  }).join('')+'</div>';
  html+='<h2>Add account manually</h2><div class="card"><form method="post" action="'+u(req,'/accounts/add')+'">'+csrfField(sess)+
    '<div class="grid2"><div><label for="manual-platform">Platform</label><input id="manual-platform" name="platform" required placeholder="instagram / youtube / tiktok…" maxlength="60" style="width:100%"></div>'+
    '<div><label for="manual-username">Username (without @)</label><input id="manual-username" name="username" required maxlength="120" style="width:100%"></div>'+
    '<div><label for="manual-name">Display name</label><input id="manual-name" name="displayName" maxlength="200" style="width:100%"></div>'+
    '<div><label for="manual-url">Profile URL</label><input id="manual-url" name="profileUrl" type="url" maxlength="500" style="width:100%"></div></div>'+
    '<label for="manual-lang">Language</label><select id="manual-lang" name="language"><option value="english">English</option><option value="hindi">Hindi</option><option value="other">Other</option></select>'+
    '<p style="margin:16px 0 8px"><button type="submit">Add account</button></p><p class="small">Manual accounts retain agent-pushed data and history. Configure Zernio or OAuth in Settings for automatic analytics.</p></form></div>';
  return layout(req,sess,'Accounts','Accounts',html);
}
function pageAccountEdit(req, sess, acc) {
  const html = '<h2 style="margin-top:0">Edit ' + esc(accountLabel(acc)) + '</h2><div class="card">' +
    '<form method="post" action="' + u(req, '/accounts/' + acc.id + '/edit') + '">' + csrfField(sess) +
    '<label>Platform</label><input name="platform" value="' + esc(acc.platform) + '" maxlength="60" required>' +
    '<label>Username</label><input name="username" value="' + esc(acc.username) + '" maxlength="120">' +
    '<label>Display name</label><input name="displayName" value="' + esc(acc.displayName) + '" maxlength="200">' +
    '<label>Profile URL</label><input name="profileUrl" value="' + esc(acc.profileUrl || '') + '" maxlength="500">' +
    '<label>Language</label><select name="language">' +
    ['english', 'hindi', 'other'].map((l) => '<option value="' + l + '"' + (acc.language === l ? ' selected' : '') + '>' + l + '</option>').join('') +
    '</select><p><button type="submit">Save</button></p></form>' +
    '<hr style="border-color:var(--border)">' +
    '<form method="post" action="' + u(req, '/accounts/' + acc.id + '/disconnect') + '">' + csrfField(sess) +
    '<button class="ghost" type="submit">Disconnect (keeps history)</button>' +
    '<span class="small"> Reconnect by syncing its Zernio connection or redoing OAuth in Settings.</span></form>' +
    '<form method="post" action="' + u(req, '/accounts/' + acc.id + '/delete') + '" style="margin-top:12px" ' +
    'onsubmit="return confirm(\'Delete this account and its videos/history? This cannot be undone.\')">' + csrfField(sess) +
    '<label><input type="checkbox" name="confirm" value="1" required> I understand this deletes the account, its videos and snapshots</label>' +
    '<p><button class="danger" type="submit">Delete account</button></p></form></div>';
  return layout(req, sess, 'Edit account', 'Accounts', html);
}
function pageVideos(req, sess, q) {
  const vids = filterVideos(q).sort((a, b) => new Date(b.publishedAt || 0) - new Date(a.publishedAt || 0));
  const html = '<p class="small">' + vids.length + ' matching videos</p>' +
    filterForm(req, q, { action: '/videos', search: true }) + videoTable(req, vids.slice(0, 300)) +
    (vids.length > 300 ? '<p class="small">Showing first 300 — narrow the filters or export CSV from Reports.</p>' : '');
  return layout(req, sess, 'Videos', 'Videos', html);
}
function pageVideoDetail(req, sess, v) {
  const acc = findAccountById(v.accountId);
  const m = v.metrics || {};
  const rows = [
    ['Views', fmtFull(m.views)], ['Reach', fmtFull(m.reach)], ['Impressions', fmtFull(m.impressions)],
    ['Likes', fmtFull(m.likes)], ['Comments', fmtFull(m.comments)], ['Shares', fmtFull(m.shares)],
    ['Saves', fmtFull(m.saves)], ['Engagement rate', fmtPct(m.engagementRate)],
    ['Watch time', fmtDur(m.watchTimeSeconds)], ['Avg view duration', fmtDur(m.avgWatchTimeSeconds)],
    ['Retention', fmtPct(m.retentionRate)], ['Revenue', m.revenue === null || m.revenue === undefined ? '— (unavailable)' : fmtFull(m.revenue)]
  ];
  const snaps = db.snapshots.filter((s) => s.videoId === v.id).sort((a, b) => new Date(a.at) - new Date(b.at));
  const siblings = v.contentId ? db.videos.filter((x) => x.contentId === v.contentId) : [v];
  let html = '<p><a href="' + u(req, '/videos') + '">← All videos</a></p>' +
    '<div class="rowflex">' + (v.thumbnailUrl ? '<img class="thumb" style="width:160px;height:90px" src="' + esc(v.thumbnailUrl) + '" alt="" onerror="this.remove()">' : '') +
    '<div><h2 style="margin:0">' + esc(v.title || '(untitled)') + '</h2>' +
    '<p class="muted">' + esc(v.platform) + ' · ' + esc(acc ? accountLabel(acc) : 'unknown account') + ' · ' + langTag(v.language) +
    '<br>Published: ' + esc(fmtDate(v.publishedAt)) + ' · Source: ' + esc(v.source || '—') +
    (v.contentId ? '<br>Content ID: <code>' + esc(v.contentId) + '</code>' : '') +
    (v.publishingStatus ? '<br>Publishing: ' + esc(v.publishingStatus) : '') +
    (v.generationStatus ? ' · Generation: ' + esc(v.generationStatus) : '') +
    (v.error ? '<br><span style="color:var(--bad)">Error: ' + esc(v.error) + '</span>' : '') +
    (v.publishedUrl ? '<br><a href="' + esc(v.publishedUrl) + '" target="_blank" rel="noopener noreferrer">Open published video ↗</a>' : '') +
    '</p></div></div>' +
    '<div class="grid" style="margin-top:14px">' + rows.map((r) => kpi(r[0], r[1])).join('') + '</div>' +
    '<h2>Views growth (snapshots)</h2><div class="card">' +
    lineChart(snaps.map((s) => ({ at: s.at, value: s.metrics && s.metrics.views })), { title: 'views over time' }) +
    '<p class="small">' + snaps.length + ' snapshot(s). A new snapshot is stored on every sync/push.</p></div>';
  if (siblings.length > 1) {
    html += '<h2>Same content across accounts (' + siblings.length + ' versions)</h2>' +
      '<p class="small">Grouped by shared content ID. Combined reach below is a sum of per-account reach — <b>not</b> unique cross-platform audience.</p>' +
      videoTable(req, siblings);
    const agg = aggregate(siblings);
    html += '<div class="grid" style="margin-top:12px">' + kpi('Combined views', fmtNum(agg.views)) +
      kpi('Combined reach (not unique)', fmtNum(agg.reach)) + kpi('Combined likes', fmtNum(agg.likes)) +
      kpi('Combined shares', fmtNum(agg.shares)) + '</div>';
  } else {
    html += '<p class="small">No other account versions share this content ID yet. When both Muses report the same <code>contentId</code>, English/Hindi versions group here automatically.</p>';
  }
  return layout(req, sess, v.title || 'Video', 'Videos', html);
}
function pageCompare(req, sess, q) {
  const vids = filterVideos(Object.assign({}, q, { account: 'all' }));
  let html = filterForm(req, q, { action: '/compare', allAccounts: true });
  html += '<div class="tblwrap"><table><thead><tr><th>Account</th><th>Lang</th><th>Followers</th><th>Videos</th><th>Views</th><th>Avg views</th><th>Reach</th><th>Likes</th><th>Eng.</th><th>Watch time</th></tr></thead><tbody>' +
    db.accounts.map((a) => {
      const av = vids.filter((v) => v.accountId === a.id);
      const agg = aggregate(av);
      return '<tr><td><b>' + esc(accountLabel(a)) + '</b></td><td>' + langTag(a.language) + '</td>' +
        '<td>' + fmtNum(a.followers) + '</td><td>' + agg.videos + '</td><td>' + fmtNum(agg.views) + '</td>' +
        '<td>' + (agg.views !== null && agg.videos ? fmtNum(agg.views / agg.videos) : '—') + '</td>' +
        '<td>' + fmtNum(agg.reach) + '</td><td>' + fmtNum(agg.likes) + '</td><td>' + fmtPct(agg.engagementRate) + '</td>' +
        '<td>' + fmtDur(agg.watchTimeSeconds) + '</td></tr>';
    }).join('') + '</tbody></table></div>';
  const en = aggregate(vids.filter((v) => v.language === 'english'));
  const hi = aggregate(vids.filter((v) => v.language === 'hindi'));
  const row = (label, a, b, fmt) => '<tr><td>' + esc(label) + '</td><td>' + esc(fmt(a)) + '</td><td>' + esc(fmt(b)) + '</td>' +
    '<td>' + esc(fmt(a !== null && en.videos ? a / en.videos : null)) + '</td><td>' + esc(fmt(b !== null && hi.videos ? b / hi.videos : null)) + '</td></tr>';
  html += '<h2>English vs Hindi (totals and per-video averages)</h2>' +
    '<div class="tblwrap"><table><thead><tr><th>Metric</th><th>English total</th><th>Hindi total</th><th>English / video</th><th>Hindi / video</th></tr></thead><tbody>' +
    row('Views', en.views, hi.views, fmtNum) + row('Reach', en.reach, hi.reach, fmtNum) +
    row('Likes', en.likes, hi.likes, fmtNum) + row('Comments', en.comments, hi.comments, fmtNum) +
    row('Shares', en.shares, hi.shares, fmtNum) + row('Saves', en.saves, hi.saves, fmtNum) +
    '<tr><td>Videos</td><td>' + en.videos + '</td><td>' + hi.videos + '</td><td>—</td><td>—</td></tr>' +
    '<tr><td>Engagement rate</td><td>' + fmtPct(en.engagementRate) + '</td><td>' + fmtPct(hi.engagementRate) + '</td><td>—</td><td>—</td></tr>' +
    '</tbody></table></div><p class="small">Reach sums are not unique audience across accounts/platforms.</p>';
  return layout(req, sess, 'Compare', 'Compare', html);
}
function pageActivity(req, sess) {
  const html =
    (db.events.length
      ? '<div class="tblwrap"><table><thead><tr><th>When</th><th>Type</th><th>Event</th><th>Status</th></tr></thead><tbody>' +
        db.events.slice(0, 200).map((e) => '<tr><td>' + esc(fmtDate(e.at)) + '</td><td>' + esc(e.type) + '</td>' +
          '<td>' + esc(e.message) + (e.agentName ? '<div class="small">via ' + esc(e.agentName) + '</div>' : '') +
          (e.error ? '<div class="small" style="color:var(--bad)">' + esc(e.error) + '</div>' : '') + '</td>' +
          '<td>' + esc(e.status || '—') + '</td></tr>').join('') + '</tbody></table></div>'
      : '<div class="empty">No activity yet. Agent publishing events and sync results will appear here, newest first.</div>');
  return layout(req, sess, 'Activity', 'Activity', html);
}
function pageReports(req, sess, q) {
  const vids = filterVideos(q);
  const agg = aggregate(vids);
  const byPlatform = {};
  for (const v of vids) (byPlatform[v.platform] = byPlatform[v.platform] || []).push(v);
  let html = filterForm(req, q, { action: '/reports' }) +
    '<div class="grid">' + kpi('Videos', fmtNum(agg.videos)) + kpi('Views', fmtNum(agg.views)) +
    kpi('Reach (not unique)', fmtNum(agg.reach)) + kpi('Engagement rate', fmtPct(agg.engagementRate)) +
    kpi('Watch time', fmtDur(agg.watchTimeSeconds)) +
    kpi('Revenue', agg.revenue === null ? '—' : fmtFull(agg.revenue)) + '</div>' +
    '<h2>By platform</h2><div class="tblwrap"><table><thead><tr><th>Platform</th><th>Videos</th><th>Views</th><th>Likes</th><th>Comments</th><th>Shares</th></tr></thead><tbody>' +
    Object.keys(byPlatform).sort().map((p) => {
      const a = aggregate(byPlatform[p]);
      return '<tr><td>' + esc(p) + '</td><td>' + a.videos + '</td><td>' + fmtNum(a.views) + '</td><td>' +
        fmtNum(a.likes) + '</td><td>' + fmtNum(a.comments) + '</td><td>' + fmtNum(a.shares) + '</td></tr>';
    }).join('') + '</tbody></table></div>' +
    '<h2>Export</h2><div class="card"><p class="muted">Exports respect the filters above. Empty cells = metric unavailable (not zero).</p>' +
    '<p><a class="btn" href="' + u(req, '/reports/export.csv') + '?range=' + esc(q.range || 'all') + '&language=' + esc(q.language || 'all') + '&account=' + esc(q.account || 'all') + '">Download videos CSV</a> ' +
    '<a class="btn ghost" href="' + u(req, '/reports/export.json') + '?range=' + esc(q.range || 'all') + '&language=' + esc(q.language || 'all') + '&account=' + esc(q.account || 'all') + '">Download JSON</a></p></div>';
  return layout(req, sess, 'Reports', 'Reports', html);
}

function pageSettings(req, sess) {
  const cfg = db.oauthConfig;
  const origin = publicOrigin(req);
  let html = '<nav class="settings-nav" aria-label="Settings sections"><a href="#zernio">Zernio</a><a href="#agents">Muse agents</a><a href="#oauth">OAuth</a><a href="#backup">Sync &amp; backup</a><a href="#password">Password</a></nav>';
  // Zernio
  html += '<h2 id="zernio">Zernio connections</h2><p class="muted">Create a <b>read-only</b> API key at ' +
    '<a href="https://zernio.com/dashboard/api-keys" target="_blank" rel="noopener noreferrer">zernio.com/dashboard/api-keys</a>. ' +
    'Add one connection per Zernio workspace (e.g. English here; a Hindi key only if that workspace is yours to connect — otherwise your second Muse pushes data with its agent key below). ' +
    'Keys are encrypted at rest and never shown again.</p>';
  if (db.zernioConnections.length) {
    html += '<div class="tblwrap"><table><thead><tr><th>Label</th><th>Default language</th><th>Key</th><th>Last sync</th><th>Result / error</th><th>Actions</th></tr></thead><tbody>' +
      db.zernioConnections.map((c) => '<tr><td><b>' + esc(c.label) + '</b></td><td>' + langTag(c.defaultLanguage) + '</td>' +
        '<td>…' + esc(c.apiKeyLast4 || '') + '</td><td>' + esc(fmtDate(c.lastSyncAt)) + '</td>' +
        '<td>' + esc(c.lastResult || '—') + (c.lastError ? '<div class="small" style="color:var(--warn)">' + esc(c.lastError) + '</div>' : '') + '</td>' +
        '<td><form class="inline" method="post" action="' + u(req, '/settings/zernio/' + c.id + '/test') + '">' + csrfField(sess) + '<button class="ghost">Test</button></form> ' +
        '<form class="inline" method="post" action="' + u(req, '/settings/zernio/' + c.id + '/sync') + '">' + csrfField(sess) + '<button>Sync now</button></form> ' +
        '<form class="inline" method="post" action="' + u(req, '/settings/zernio/' + c.id + '/delete') + '" onsubmit="return confirm(\'Delete this connection? Synced history is kept; its accounts are marked disconnected.\')">' +
        csrfField(sess) + '<button class="danger">Delete</button></form></td></tr>').join('') +
      '</tbody></table></div>';
  }
  html += '<div class="card" style="margin-top:12px"><h3>Add Zernio connection</h3>' +
    '<form method="post" action="' + u(req, '/settings/zernio/add') + '">' + csrfField(sess) +
    '<label>Label</label><input name="label" required maxlength="80" placeholder="English (Dusk Facts)">' +
    '<label>Default language for its accounts</label><select name="defaultLanguage"><option value="english">English</option><option value="hindi">Hindi</option><option value="other">Other</option></select>' +
    '<label>Zernio API key (read-only)</label><input name="apiKey" type="password" required autocomplete="off" placeholder="paste key — stored encrypted">' +
    '<p><button type="submit">Add connection</button></p></form></div>';
  // Agents
  html += '<h2 id="agents">Muse agent integrations</h2><p class="muted">Each Muse gets its own revocable key. Agents report publishing events and can push full analytics ' +
    '(this is how the Hindi Muse, with its own accounts, feeds this dashboard — no passwords or platform tokens are ever sent). ' +
    'Endpoint base: <code id="agent-endpoint">' + esc(origin + baseOf(req)) + '/api/agent/</code> <button type="button" class="copy-inline" data-copy-target="agent-endpoint">' + icon('copy') + ' Copy</button></p>';
  if (db.agents.length) {
    html += '<div class="tblwrap"><table><thead><tr><th>Agent</th><th>Key</th><th>Last used</th><th>Status</th><th>Actions</th></tr></thead><tbody>' +
      db.agents.map((a) => '<tr><td><b>' + esc(a.name) + '</b></td><td><code>' + esc(a.keyPrefix) + '…</code></td>' +
        '<td>' + esc(fmtDate(a.lastUsedAt)) + '</td><td>' + (a.revoked ? '<span class="tag bad">revoked</span>' : '<span class="tag ok">active</span>') + '</td>' +
        '<td>' + (a.revoked ? '' : '<form class="inline" method="post" action="' + u(req, '/settings/agents/' + a.id + '/revoke') + '" onsubmit="return confirm(\'Revoke this agent key immediately?\')">' + csrfField(sess) + '<button class="danger">Revoke</button></form> ') +
        '<form class="inline" method="post" action="' + u(req, '/settings/agents/' + a.id + '/regenerate') + '" onsubmit="return confirm(\'Generate a new key? The old key stops working immediately.\')">' +
        csrfField(sess) + '<button class="ghost">Regenerate</button></form></td></tr>').join('') +
      '</tbody></table></div>';
  }
  html += '<div class="card" style="margin-top:12px"><h3>Add agent</h3><form method="post" action="' + u(req, '/settings/agents/add') + '">' + csrfField(sess) +
    '<label>Agent name</label><input name="name" required maxlength="80" placeholder="English Muse">' +
    '<p><button type="submit">Create agent key</button></p><p class="small">The key is shown once. Store it in that Muse’s secure storage, not in chat.</p></form></div>';
  // OAuth
  html += '<h2 id="oauth">Direct platform OAuth (optional)</h2><p class="muted">Only needed if you want analytics straight from Google/Meta instead of (or besides) Zernio. ' +
    'You register your own developer apps; this dashboard never asks for account passwords.</p>' +
    '<div class="grid2"><div class="card"><h3>YouTube (Google)</h3>' +
    '<p class="small">Google Cloud Console → enable <b>YouTube Data API v3</b> + <b>YouTube Analytics API</b> → OAuth consent screen → Web application client. ' +
    'Authorized redirect URI:<br><code id="google-callback">' + esc(origin + u(req, '/oauth/google/callback')) + '</code> <button type="button" class="copy-inline" data-copy-target="google-callback">' + icon('copy') + ' Copy</button></p>' +
    '<p class="small">Client secret configured: <b>' + (cfg.googleClientSecretEnc ? 'yes' : 'no') + '</b></p>' +
    (cfg.googleClientId && cfg.googleClientSecretEnc
      ? '<p><a class="btn" href="' + u(req, '/oauth/google/start?language=english') + '">Connect YouTube (English)</a> ' +
        '<a class="btn ghost" href="' + u(req, '/oauth/google/start?language=hindi') + '">Connect YouTube (Hindi)</a></p>'
      : '<p class="small">Save the Google client ID/secret below first, then connect buttons appear.</p>') +
    '</div><div class="card"><h3>Instagram (Meta)</h3>' +
    '<p class="small">Meta for Developers → create app → add Instagram / Facebook Login. Valid OAuth redirect URI:<br><code id="meta-callback">' +
    esc(origin + u(req, '/oauth/meta/callback')) + '</code> <button type="button" class="copy-inline" data-copy-target="meta-callback">' + icon('copy') + ' Copy</button><br>Instagram account must be Business/Creator linked to a Facebook Page.</p>' +
    '<p class="small">App secret configured: <b>' + (cfg.metaAppSecretEnc ? 'yes' : 'no') + '</b></p>' +
    (cfg.metaAppId && cfg.metaAppSecretEnc
      ? '<p><a class="btn" href="' + u(req, '/oauth/meta/start?language=english') + '">Connect Instagram (English)</a> ' +
        '<a class="btn ghost" href="' + u(req, '/oauth/meta/start?language=hindi') + '">Connect Instagram (Hindi)</a></p>'
      : '<p class="small">Save the Meta app ID/secret below first, then connect buttons appear.</p>') +
    '</div></div>' +
    '<div class="card" style="margin-top:12px"><h3>OAuth app credentials</h3>' +
    '<form method="post" action="' + u(req, '/settings/oauth/save') + '">' + csrfField(sess) +
    '<label>Google OAuth client ID</label><input name="googleClientId" value="' + esc(cfg.googleClientId || '') + '" autocomplete="off">' +
    '<label>Google OAuth client secret ' + (cfg.googleClientSecretEnc ? '(leave blank to keep existing)' : '') + '</label><input name="googleClientSecret" type="password" autocomplete="off">' +
    '<label>Meta app ID</label><input name="metaAppId" value="' + esc(cfg.metaAppId || '') + '" autocomplete="off">' +
    '<label>Meta app secret ' + (cfg.metaAppSecretEnc ? '(leave blank to keep existing)' : '') + '</label><input name="metaAppSecret" type="password" autocomplete="off">' +
    '<p><button type="submit">Save credentials</button></p></form></div>';
  // Sync + backup + password
  html += '<h2 id="backup">Sync &amp; backup</h2><div class="card">' +
    '<p class="muted">Last global sync: ' + esc(fmtDate(db.settings.lastGlobalSyncAt)) + '</p>' +
    '<form method="post" action="' + u(req, '/settings/sync-interval') + '">' + csrfField(sess) +
    '<label>Auto-sync interval (hours, 0 = off)</label><input name="hours" type="number" min="0" max="168" step="1" value="' + esc(db.settings.syncIntervalHours) + '">' +
    ' <button class="ghost" type="submit">Save interval</button></form>' +
    '<div class="rowflex" style="margin:14px 0"><form class="inline" method="post" action="' + u(req, '/sync/all') + '">' + csrfField(sess) +
    '<button type="submit">⟳ Refresh all now</button></form> ' +
    '<a class="btn ghost" href="' + u(req, '/settings/backup') + '">Download database backup (JSON)</a></div>' +
    '<p class="small">Daily backups are kept automatically in <code>analytics-data/backups/</code> (14 days). The backup contains encrypted keys and password hashes — store it privately. ' +
    'Keep <code>analytics-data/secret.txt</code> with it: without that secret, encrypted keys/tokens cannot be decrypted.</p></div>' +
    '<h2 id="password">Admin password</h2><div class="card"><p><a class="btn ghost" href="' + u(req, '/change-password') + '">Change password</a></p>' +
    '<p class="small">Public registration is disabled. There is one admin account: <code>' + esc(db.admin.username) + '</code>.</p></div>';
  return layout(req, sess, 'Settings', 'Settings', html);
}
function pageLogin(req, error, csrfToken) {
  return '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">' +
    '<meta name="robots" content="noindex,nofollow"><title>Sign in — Dusk Facts Analytics</title>' + THEME_INIT + '<style>' + CSS + '</style></head><body>' +
    '<div class="auth-page"><div class="auth-visual">' + brand(req) + '<div><div class="visual-glyph">'+icon('logo')+'</div><h1>Every reel.<br>One clear view.</h1><p>Track publishing activity and the performance of your connected social accounts in one private dashboard.</p></div><div class="auth-footer">'+icon('shield')+' Private analytics workspace</div></div>' +
    '<div class="auth-main">'+themeButton()+'<div class="login"><div class="auth-mobile-brand">'+brand(req)+'</div><h1>Sign in</h1><p class="muted">Use your administrator account to continue.</p>'+
    (error?'<div class="notice bad" role="alert">'+esc(error)+'</div>':'')+
    '<div class="card"><form method="post" action="'+u(req,'/login')+'"><input type="hidden" name="_csrf" value="'+esc(csrfToken)+'">'+
    '<label for="login-user">Username</label><input id="login-user" name="username" autocomplete="username" required style="width:100%">'+
    '<label for="login-password">Password</label><input id="login-password" name="password" type="password" autocomplete="current-password" required style="width:100%">'+
    '<p><button type="submit" style="width:100%">Sign in '+icon('arrow')+'</button></p></form></div><p class="small">Access is restricted to the dashboard administrator.</p></div></div></div><script>'+CLIENT+'</script></body></html>';
}
function pageChangePassword(req, sess, error, forced) {
  const body =
    (forced ? '<div class="notice warn">This is your first login with a temporary password. Choose your own password to continue.</div>' : '') +
    (error ? '<div class="notice bad">' + esc(error) + '</div>' : '') +
    '<div class="card" style="max-width:440px"><form method="post" action="' + u(req, '/change-password') + '">' + csrfField(sess) +
    '<label>Current password</label><input name="current" type="password" autocomplete="current-password" required style="width:100%">' +
    '<label>New password (min 10 characters)</label><input name="next" type="password" autocomplete="new-password" required minlength="10" style="width:100%">' +
    '<label>Repeat new password</label><input name="repeat" type="password" autocomplete="new-password" required style="width:100%">' +
    '<p><button type="submit">Save password</button></p></form></div>';
  return layout(req, sess, forced ? 'Set your password' : 'Change password', 'Settings', body);
}
function csvEscape(v) {
  if (v === null || v === undefined) return '';
  const s = String(v);
  return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
}

// ---------------------------------------------------------------- agent API
function authenticateAgent(req) {
  const auth = String(req.headers.authorization || '');
  const key = auth.toLowerCase().startsWith('bearer ') ? auth.slice(7).trim()
    : String(req.headers['x-agent-key'] || '').trim();
  if (!key) return null;
  const h = sha256(key);
  const agent = db.agents.find((a) => !a.revoked && timingSafeEq(a.keyHash, h));
  if (!agent) return null;
  const now = Date.now();
  const rate = agentRate.get(agent.id) || { count: 0, windowStart: now };
  if (now - rate.windowStart > 60000) { rate.count = 0; rate.windowStart = now; }
  rate.count++; agentRate.set(agent.id, rate);
  if (rate.count > 120) return { rateLimited: true, agent: agent };
  agent.lastUsedAt = nowISO();
  return { agent: agent };
}
function agentAccountFor(body, defaultLanguage) {
  const a = (body && body.account) || {};
  const platform = clampStr(body.platform || a.platform || '', 60).toLowerCase();
  const username = clampStr(body.accountUsername || body.username || a.username || '', 120).replace(/^@/, '');
  let acc = null;
  if (body.accountId) acc = findAccountById(String(body.accountId));
  if (!acc && platform && username) {
    acc = upsertAccount({
      platform: platform, username: username,
      displayName: clampStr(a.displayName || '', 200),
      profilePicture: safeUrl(a.profilePictureUrl || a.profilePicture),
      profileUrl: safeUrl(a.profileUrl),
      language: clampStr(body.language || a.language || defaultLanguage || 'other', 20).toLowerCase(),
      status: 'agent-reported', source: 'agent-push',
      followers: a.followers !== undefined ? numOrNull(a.followers) : undefined,
      accountMetrics: (a.metrics && typeof a.metrics === 'object') ? a.metrics : undefined
    });
  }
  return acc;
}
function agentVideoUpsert(agent, body, acc) {
  const v = upsertVideo({
    contentId: clampStr(body.contentId || '', 200) || null,
    accountId: acc ? acc.id : null,
    platform: clampStr(body.platform || (acc && acc.platform) || 'unknown', 60).toLowerCase(),
    language: clampStr(body.language || (acc && acc.language) || 'other', 20).toLowerCase(),
    title: clampStr(body.title || '', 500),
    publishedUrl: safeUrl(body.publishedUrl || body.url),
    publishedAt: (() => { const d = body.publishedAt ? new Date(body.publishedAt) : null;
      return d && !isNaN(d) ? d.toISOString() : null; })(),
    thumbnailUrl: safeUrl(body.thumbnailUrl),
    externalId: clampStr(body.externalId || body.platformPostId || '', 200) || null,
    source: 'agent-push',
    generationStatus: clampStr(body.generationStatus || '', 80) || null,
    publishingStatus: clampStr(body.publishingStatus || '', 80) || null,
    error: clampStr(body.error || '', 1000) || null,
    metrics: body.metrics || null
  }, body.metrics ? 'agent-push' : null);
  return v;
}
async function handleAgentApi(req, res, pathname) {
  const auth = authenticateAgent(req);
  if (!auth) return sendJson(res, 401, { ok: false, error: 'Invalid or revoked agent key' });
  if (auth.rateLimited) return sendJson(res, 429, { ok: false, error: 'Rate limit: max 120 requests/minute per agent key' });
  const agent = auth.agent;
  if (req.method === 'GET' && pathname === '/api/agent/status') {
    saveDb();
    return sendJson(res, 200, { ok: true, agent: agent.name, accounts: db.accounts.length,
      videos: db.videos.length, events: db.events.length, serverTime: nowISO() });
  }
  if (req.method !== 'POST') return sendJson(res, 405, { ok: false, error: 'Method not allowed' });
  const body = await parseBody(req);
  if (pathname === '/api/agent/events' || pathname === '/api/agent/videos') {
    if (!body || typeof body !== 'object' || Array.isArray(body)) {
      return sendJson(res, 400, { ok: false, error: 'JSON object body required' });
    }
    const acc = agentAccountFor(body, agent.defaultLanguage);
    const v = agentVideoUpsert(agent, body, acc);
    const status = body.error ? 'error' : (body.publishingStatus || body.generationStatus || 'reported');
    addEvent('agent', agent.name + ' reported "' + (v.title || v.contentId || 'video') + '"' +
      (acc ? ' for ' + accountLabel(acc) : '') +
      (body.targetAccount ? ' (target: ' + clampStr(body.targetAccount, 120) + ')' : ''),
      { agentId: agent.id, agentName: agent.name, contentId: v.contentId, videoId: v.id,
        accountId: acc ? acc.id : null, status: clampStr(status, 80),
        error: clampStr(body.error || '', 1000) || null });
    saveDb();
    return sendJson(res, 200, { ok: true, videoId: v.id, contentId: v.contentId, accountId: acc ? acc.id : null });
  }
  if (pathname === '/api/agent/analytics') {
    if (!body || typeof body !== 'object' || !body.account || !Array.isArray(body.videos)) {
      return sendJson(res, 400, { ok: false, error: 'Body must be {account:{platform,username,...}, videos:[...]}' });
    }
    if (body.videos.length > 500) return sendJson(res, 400, { ok: false, error: 'Max 500 videos per push' });
    const acc = agentAccountFor(body, agent.defaultLanguage);
    if (!acc) return sendJson(res, 400, { ok: false, error: 'account.platform and account.username are required' });
    acc.lastSyncAt = nowISO(); acc.lastError = null;
    if (acc.status === 'not connected' || acc.status === 'disconnected') acc.status = 'agent-reported';
    let count = 0;
    for (const item of body.videos) {
      if (!item || typeof item !== 'object') continue;
      agentVideoUpsert(agent, Object.assign({}, item, {
        platform: item.platform || acc.platform,
        language: item.language || acc.language,
        accountUsername: acc.username
      }), acc);
      count++;
    }
    addEvent('agent-analytics', agent.name + ' pushed analytics for ' + accountLabel(acc) +
      ': ' + count + ' videos' + (acc.followers !== null ? ', followers ' + fmtFull(acc.followers) : ''),
      { agentId: agent.id, agentName: agent.name, accountId: acc.id, status: 'ok' });
    saveDb();
    return sendJson(res, 200, { ok: true, accountId: acc.id, videosUpserted: count });
  }
  return sendJson(res, 404, { ok: false, error: 'Unknown agent endpoint' });
}
function newAgentKey() {
  const key = 'agk_' + crypto.randomBytes(24).toString('base64url');
  return { key: key, keyHash: sha256(key), keyPrefix: key.slice(0, 12) };
}

// ---------------------------------------------------------------- main handler
async function handler(req, res) {
  const parsed = new URL(req.url || '/', 'http://internal');
  const pathname = parsed.pathname.replace(/\/+$/, '') || '/';
  const q = Object.fromEntries(parsed.searchParams.entries());
  if (!q.range) q.range = '30';
  if (pathname === '/healthz') return sendJson(res, 200, { ok: true });
  if (dbError) {
    return sendHtml(res, 500, '<!DOCTYPE html><html><body style="font-family:system-ui;background:#0b0f17;color:#e8edf7;padding:40px">' +
      '<h1>Analytics database problem</h1><p>' + esc(dbError) + '</p>' +
      '<p>The freebie dashboard on the main domain is unaffected.</p></body></html>');
  }
  if (pathname.startsWith('/api/agent/')) return handleAgentApi(req, res, pathname);

  // OAuth callbacks: state-protected (also normally behind the admin session)
  if (pathname === '/oauth/google/callback' || pathname === '/oauth/meta/callback') {
    const provider = pathname.includes('google') ? 'google' : 'meta';
    const stateRec = oauthStates.get(q.state || '');
    if (!q.state || !stateRec || stateRec.provider !== provider || stateRec.expires < Date.now()) {
      return sendHtml(res, 400, '<!DOCTYPE html><html><body style="font-family:system-ui;padding:40px">' +
        '<h1>Invalid or expired OAuth state</h1><p>Start the connection again from Settings.</p></body></html>');
    }
    oauthStates.delete(q.state);
    const sess = getSession(req);
    if (!sess) return redirect(res, u(req, '/login'));
    try {
      if (q.error) throw new Error('Provider returned: ' + clampStr(q.error, 200));
      if (!q.code) throw new Error('No authorization code returned.');
      const language = stateRec.language || 'english';
      if (provider === 'google') {
        const body = new URLSearchParams({
          code: q.code, client_id: db.oauthConfig.googleClientId,
          client_secret: decryptSecret(db.oauthConfig.googleClientSecretEnc) || '',
          redirect_uri: publicOrigin(req) + u(req, '/oauth/google/callback'),
          grant_type: 'authorization_code'
        });
        const tok = await fetchJson('https://oauth2.googleapis.com/token',
          { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: body.toString() }, 'Google token');
        const ch = await fetchJson('https://www.googleapis.com/youtube/v3/channels?part=snippet,statistics&mine=true',
          { headers: { Authorization: 'Bearer ' + tok.access_token } }, 'YouTube channel');
        const item = ch && ch.items && ch.items[0];
        if (!item) throw new Error('No YouTube channel found on that Google account.');
        const existing = db.accounts.find((a) => a.oauth && a.oauth.channelId === item.id);
        const acc = upsertAccount({
          platform: 'youtube',
          username: (item.snippet && (item.snippet.customUrl || item.snippet.title)) || '',
          displayName: item.snippet && item.snippet.title,
          profilePicture: safeUrl(item.snippet && item.snippet.thumbnails && item.snippet.thumbnails.default && item.snippet.thumbnails.default.url),
          language: existing ? existing.language : language,
          status: 'connected (Google OAuth)', source: 'google-oauth',
          followers: item.statistics && !item.statistics.hiddenSubscriberCount ? numOrNull(item.statistics.subscriberCount) : undefined,
          oauth: { channelId: item.id,
            refreshTokenEnc: tok.refresh_token ? encryptSecret(tok.refresh_token)
              : (existing && existing.oauth ? existing.oauth.refreshTokenEnc : null) }
        });
        acc.lastSyncAt = nowISO();
        addEvent('oauth', 'YouTube connected via Google OAuth: ' + accountLabel(acc), { status: 'ok', accountId: acc.id });
      } else {
        const cfg = db.oauthConfig;
        const shortTok = await fetchJson('https://graph.facebook.com/v21.0/oauth/access_token?client_id=' +
          encodeURIComponent(cfg.metaAppId) + '&client_secret=' + encodeURIComponent(decryptSecret(cfg.metaAppSecretEnc) || '') +
          '&redirect_uri=' + encodeURIComponent(publicOrigin(req) + u(req, '/oauth/meta/callback')) +
          '&code=' + encodeURIComponent(q.code), {}, 'Meta token');
        let accessToken = shortTok.access_token, expiresIn = shortTok.expires_in;
        try {
          const longTok = await fetchJson('https://graph.facebook.com/v21.0/oauth/access_token?grant_type=fb_exchange_token&client_id=' +
            encodeURIComponent(cfg.metaAppId) + '&client_secret=' + encodeURIComponent(decryptSecret(cfg.metaAppSecretEnc) || '') +
            '&fb_exchange_token=' + encodeURIComponent(accessToken), {}, 'Meta long-lived token');
          if (longTok.access_token) { accessToken = longTok.access_token; expiresIn = longTok.expires_in || expiresIn; }
        } catch (e) { /* keep short-lived token; expiry is recorded */ }
        const pages = await fetchJson('https://graph.facebook.com/v21.0/me/accounts?fields=id,name,access_token,instagram_business_account{id,username,name,profile_picture_url,followers_count}&access_token=' +
          encodeURIComponent(accessToken), {}, 'Meta pages');
        const page = ((pages && pages.data) || []).find((p) => p.instagram_business_account);
        if (!page) throw new Error('No Facebook Page with a linked Instagram Business/Creator account was found.');
        const ig = page.instagram_business_account;
        const existing = db.accounts.find((a) => a.oauth && a.oauth.igUserId === ig.id);
        const acc = upsertAccount({
          platform: 'instagram', username: ig.username || '', displayName: ig.name || page.name || '',
          profilePicture: safeUrl(ig.profile_picture_url),
          language: existing ? existing.language : language,
          status: 'connected (Meta OAuth)', source: 'meta-oauth',
          followers: numOrNull(ig.followers_count),
          oauth: { igUserId: ig.id, pageId: page.id,
            accessTokenEnc: encryptSecret(accessToken),
            pageTokenEnc: page.access_token ? encryptSecret(page.access_token) : null,
            tokenExpiresAt: expiresIn ? new Date(Date.now() + Number(expiresIn) * 1000).toISOString() : null }
        });
        acc.lastSyncAt = nowISO();
        addEvent('oauth', 'Instagram connected via Meta OAuth: ' + accountLabel(acc), { status: 'ok', accountId: acc.id });
      }
      saveDb();
      flashes.set(sess.idHash, 'Account connected. Press <b>Refresh all</b> to pull its analytics.');
      return redirect(res, u(req, '/accounts'));
    } catch (e) {
      flashes.set(sess.idHash, 'OAuth connection failed: ' + esc(e.message));
      return redirect(res, u(req, '/settings'));
    }
  }

  // login / logout
  if (pathname === '/login' && req.method === 'GET') {
    if (getSession(req)) return redirect(res, u(req, '/'));
    // Reuse a still-valid token instead of rotating on every GET, so a
    // second tab / restored tab does not invalidate the first one's form.
    const existing = parseCookies(req).analytics_login_csrf || '';
    const csrf = validLoginCsrf(existing) ? existing : newLoginCsrf();
    securityHeaders(res);
    res.setHeader('Set-Cookie', loginCsrfCookie(csrf));
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
    return res.end(pageLogin(req, q.error ? 'Invalid username or password.' : null, csrf));
  }
  if (pathname === '/login' && req.method === 'POST') {
    const body = await parseBody(req);
    const cookieCsrf = parseCookies(req).analytics_login_csrf || '';
    // Signed form token is authoritative (single admin account: a login-CSRF
    // attacker would still need the admin password). Legacy double-submit
    // cookie match is also accepted for forms rendered before this fix.
    const csrfOk = validLoginCsrf(body._csrf) ||
      (!!body._csrf && !!cookieCsrf && timingSafeEq(body._csrf, cookieCsrf));
    if (!csrfOk) {
      // Self-healing: issue a fresh token in BOTH the form and the cookie,
      // so simply resubmitting this page works instead of looping.
      const fresh = newLoginCsrf();
      securityHeaders(res);
      res.setHeader('Set-Cookie', loginCsrfCookie(fresh));
      res.writeHead(403, { 'Content-Type': 'text/html; charset=utf-8' });
      return res.end(pageLogin(req, 'Session expired — please enter your password again.', fresh));
    }
    const formCsrf = validLoginCsrf(body._csrf) ? body._csrf : newLoginCsrf();
    const username = clampStr(body.username || '', 80);
    const key = clientIp(req) + '|' + username.toLowerCase();
    const attempt = loginAttempts.get(key) || { fails: 0, windowStart: Date.now(), lockedUntil: 0 };
    if (attempt.lockedUntil > Date.now()) {
      const mins = Math.ceil((attempt.lockedUntil - Date.now()) / 60000);
      securityHeaders(res); res.setHeader('Set-Cookie', loginCsrfCookie(formCsrf));
      res.writeHead(429, { 'Content-Type': 'text/html; charset=utf-8' });
      return res.end(pageLogin(req, 'Too many failed attempts. Locked — try again in ' + mins + ' minute(s).', formCsrf));
    }
    const ok = username === db.admin.username && verifyPassword(body.password || '', db.admin.passwordHash);
    if (!ok) {
      if (Date.now() - attempt.windowStart > 15 * 60000) { attempt.fails = 0; attempt.windowStart = Date.now(); }
      attempt.fails++;
      if (attempt.fails >= 5) { attempt.lockedUntil = Date.now() + 15 * 60000; attempt.fails = 0; attempt.windowStart = Date.now(); }
      loginAttempts.set(key, attempt);
      securityHeaders(res); res.setHeader('Set-Cookie', loginCsrfCookie(formCsrf));
      res.writeHead(401, { 'Content-Type': 'text/html; charset=utf-8' });
      return res.end(pageLogin(req, 'Invalid username or password.', formCsrf));
    }
    loginAttempts.delete(key);
    const created = createSession(username);
    securityHeaders(res);
    res.setHeader('Set-Cookie', sessionCookie(created.token));
    res.writeHead(302, { Location: u(req, db.admin.mustChangePassword ? '/change-password' : '/') });
    return res.end();
  }

  const sess = getSession(req);
  if (!sess) return redirect(res, u(req, '/login'));
  if (db.admin.mustChangePassword && pathname !== '/change-password' && pathname !== '/logout') {
    return redirect(res, u(req, '/change-password'));
  }

  if (req.method === 'POST') {
    const body = await parseBody(req);
    if (!checkCsrf(req, sess, body)) {
      return sendHtml(res, 403, layout(req, sess, 'Forbidden', '', '<div class="notice bad">CSRF check failed. Reload the page and try again.</div>'));
    }
    const flashGo = (msg, dest) => { flashes.set(sess.idHash, msg); return redirect(res, u(req, dest || '/')); };
    try {
      if (pathname === '/logout') {
        bumpSessionEpoch(); saveDb();
        securityHeaders(res);
        res.setHeader('Set-Cookie', [
          'analytics_session=; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=0',
          loginCsrfCookie(newLoginCsrf())]);
        res.writeHead(302, { Location: u(req, '/login') }); return res.end();
      }
      if (pathname === '/change-password') {
        if (!verifyPassword(body.current || '', db.admin.passwordHash)) {
          return sendHtml(res, 400, pageChangePassword(req, sess, 'Current password is wrong.', db.admin.mustChangePassword));
        }
        if (!body.next || String(body.next).length < 10) {
          return sendHtml(res, 400, pageChangePassword(req, sess, 'New password must be at least 10 characters.', db.admin.mustChangePassword));
        }
        if (body.next !== body.repeat) {
          return sendHtml(res, 400, pageChangePassword(req, sess, 'New passwords do not match.', db.admin.mustChangePassword));
        }
        db.admin.passwordHash = hashPassword(body.next);
        db.admin.mustChangePassword = false;
        bumpSessionEpoch(); // revoke every other/old session
        addEvent('admin', 'Admin password changed.', { status: 'ok' });
        const renewed = createSession(sess.username); // keep this browser logged in
        flashes.set(renewed.sess.idHash, 'Password updated.');
        securityHeaders(res);
        res.setHeader('Set-Cookie', sessionCookie(renewed.token));
        res.writeHead(302, { Location: u(req, '/') });
        return res.end();
      }
      if (pathname === '/sync/all') {
        const r = await syncAll();
        return flashGo(r.skipped ? esc(r.message)
          : 'Sync finished: ' + esc(r.summary.join('; ') || 'nothing connected yet'), '/');
      }
      if (pathname === '/accounts/add') {
        const acc = upsertAccount({
          platform: clampStr(body.platform, 60).toLowerCase(), username: clampStr(body.username, 120),
          displayName: clampStr(body.displayName, 200), profileUrl: safeUrl(body.profileUrl),
          language: ['english', 'hindi', 'other'].includes(body.language) ? body.language : 'other',
          status: 'manual (not connected)', source: 'manual'
        });
        saveDb();
        return flashGo('Account added: ' + esc(accountLabel(acc)), '/accounts');
      }
      let m;
      if ((m = pathname.match(/^\/accounts\/([^/]+)\/(edit|delete|disconnect|sync)$/))) {
        const acc = findAccountById(m[1]);
        if (!acc) return sendHtml(res, 404, layout(req, sess, 'Not found', 'Accounts', '<div class="empty">Account not found.</div>'));
        if (m[2] === 'edit') {
          acc.platform = clampStr(body.platform, 60).toLowerCase() || acc.platform;
          acc.username = clampStr(body.username, 120).replace(/^@/, '');
          acc.displayName = clampStr(body.displayName, 200);
          acc.profileUrl = safeUrl(body.profileUrl);
          if (['english', 'hindi', 'other'].includes(body.language)) {
            acc.language = body.language;
            for (const v of db.videos) if (v.accountId === acc.id) v.language = body.language;
          }
          acc.updatedAt = nowISO(); saveDb();
          return flashGo('Account saved.', '/accounts');
        }
        if (m[2] === 'disconnect') {
          acc.status = 'disconnected'; acc.updatedAt = nowISO(); saveDb();
          return flashGo('Disconnected ' + esc(accountLabel(acc)) + ' — history kept. Reconnect via Settings (Zernio sync / OAuth).', '/accounts');
        }
        if (m[2] === 'delete') {
          if (body.confirm !== '1') return flashGo('Delete not confirmed.', '/accounts/' + acc.id + '/edit');
          const vids = db.videos.filter((v) => v.accountId === acc.id).map((v) => v.id);
          db.videos = db.videos.filter((v) => v.accountId !== acc.id);
          db.snapshots = db.snapshots.filter((s) => !vids.includes(s.videoId));
          db.followerSnapshots = db.followerSnapshots.filter((s) => s.accountId !== acc.id);
          db.accounts = db.accounts.filter((a) => a.id !== acc.id);
          addEvent('admin', 'Account deleted: ' + accountLabel(acc), { status: 'ok' });
          saveDb();
          return flashGo('Account and its history deleted.', '/accounts');
        }
        if (m[2] === 'sync') {
          if (syncInProgress) return flashGo('A sync is already running.', '/accounts');
          syncInProgress = true;
          try {
            if (acc.zernioConnectionId) {
              const conn = db.zernioConnections.find((c) => c.id === acc.zernioConnectionId);
              if (!conn) throw new Error('Its Zernio connection was deleted — re-add it in Settings.');
              const r = await syncZernioConnection(conn);
              return flashGo('Synced via Zernio: ' + r.accounts + ' accounts, ' + r.videos + ' videos.', '/accounts');
            }
            if (acc.oauth && acc.oauth.channelId) { const r = await syncYouTubeAccount(acc); return flashGo('YouTube synced: ' + r.videos + ' videos.', '/accounts'); }
            if (acc.oauth && acc.oauth.igUserId) { const r = await syncInstagramAccount(acc); return flashGo('Instagram synced: ' + r.videos + ' videos.', '/accounts'); }
            return flashGo('Nothing to sync for this account yet — connect it via Zernio/OAuth in Settings, or let an agent push analytics.', '/accounts');
          } catch (e) {
            acc.lastError = clampStr(e.message, 500); saveDb();
            return flashGo('Sync failed: ' + esc(e.message), '/accounts');
          } finally { syncInProgress = false; }
        }
      }
      if (pathname === '/settings/zernio/add') {
        const apiKey = clampStr(body.apiKey, 500).trim();
        if (!apiKey) return flashGo('API key is required.', '/settings');
        const conn = {
          id: uid('zernio'), label: clampStr(body.label, 80) || 'Zernio',
          defaultLanguage: ['english', 'hindi', 'other'].includes(body.defaultLanguage) ? body.defaultLanguage : 'other',
          apiKeyEnc: encryptSecret(apiKey), apiKeyLast4: apiKey.slice(-4),
          createdAt: nowISO(), lastSyncAt: null, lastError: null, lastResult: null
        };
        db.zernioConnections.push(conn); saveDb();
        return flashGo('Zernio connection "' + esc(conn.label) + '" added. Use Test, then Sync now.', '/settings');
      }
      if ((m = pathname.match(/^\/settings\/zernio\/([^/]+)\/(test|sync|delete)$/))) {
        const conn = db.zernioConnections.find((c) => c.id === m[1]);
        if (!conn) return flashGo('Connection not found.', '/settings');
        if (m[2] === 'delete') {
          db.zernioConnections = db.zernioConnections.filter((c) => c.id !== conn.id);
          for (const a of db.accounts) if (a.zernioConnectionId === conn.id) { a.status = 'disconnected'; a.zernioConnectionId = null; }
          saveDb();
          return flashGo('Connection deleted. Synced history kept; its accounts are marked disconnected.', '/settings');
        }
        if (m[2] === 'test') {
          try { const n = await testZernioConnection(conn); return flashGo('Zernio test OK — key works, ' + n + ' account(s) visible.', '/settings'); }
          catch (e) { return flashGo('Zernio test failed: ' + esc(e.message), '/settings'); }
        }
        if (syncInProgress) return flashGo('A sync is already running.', '/settings');
        syncInProgress = true;
        try {
          const r = await syncZernioConnection(conn);
          return flashGo('Zernio sync done: ' + r.accounts + ' accounts, ' + r.videos + ' videos' +
            (r.errors.length ? ' — warnings: ' + esc(r.errors.join(' | ')) : ''), '/settings');
        } catch (e) {
          conn.lastError = clampStr(e.message, 500); saveDb();
          return flashGo('Zernio sync failed: ' + esc(e.message), '/settings');
        } finally { syncInProgress = false; }
      }
      if (pathname === '/settings/agents/add') {
        const made = newAgentKey();
        db.agents.push({ id: uid('agent'), name: clampStr(body.name, 80) || 'Agent',
          keyHash: made.keyHash, keyPrefix: made.keyPrefix, createdAt: nowISO(), lastUsedAt: null, revoked: false });
        saveDb();
        return flashGo('Agent key created — copy it now, it will not be shown again:<br><code>' + esc(made.key) + '</code>', '/settings');
      }
      if ((m = pathname.match(/^\/settings\/agents\/([^/]+)\/(revoke|regenerate)$/))) {
        const agent = db.agents.find((a) => a.id === m[1]);
        if (!agent) return flashGo('Agent not found.', '/settings');
        if (m[2] === 'revoke') {
          agent.revoked = true; saveDb();
          return flashGo('Agent key revoked for ' + esc(agent.name) + '.', '/settings');
        }
        const made = newAgentKey();
        agent.keyHash = made.keyHash; agent.keyPrefix = made.keyPrefix; agent.revoked = false;
        saveDb();
        return flashGo('New key for ' + esc(agent.name) + ' — copy it now, the old key no longer works:<br><code>' + esc(made.key) + '</code>', '/settings');
      }
      if (pathname === '/settings/oauth/save') {
        db.oauthConfig.googleClientId = clampStr(body.googleClientId, 300).trim();
        db.oauthConfig.metaAppId = clampStr(body.metaAppId, 100).trim();
        if (body.googleClientSecret) db.oauthConfig.googleClientSecretEnc = encryptSecret(clampStr(body.googleClientSecret, 500).trim());
        if (body.metaAppSecret) db.oauthConfig.metaAppSecretEnc = encryptSecret(clampStr(body.metaAppSecret, 500).trim());
        saveDb();
        return flashGo('OAuth credentials saved (secrets encrypted).', '/settings');
      }
      if (pathname === '/settings/sync-interval') {
        const hours = Math.max(0, Math.min(168, Number(body.hours) || 0));
        db.settings.syncIntervalHours = hours; saveDb();
        return flashGo('Auto-sync interval set to ' + hours + ' hour(s).', '/settings');
      }
      return sendHtml(res, 404, layout(req, sess, 'Not found', '', '<div class="empty">Page not found.</div>'));
    } catch (e) {
      console.error('[analytics] POST error:', e && e.message);
      return sendHtml(res, e.status || 500, layout(req, sess, 'Error', '',
        '<div class="notice bad">' + esc(e.message || 'Something went wrong.') + '</div>'));
    }
  }

  // GET pages
  if (pathname === '/') return sendHtml(res, 200, pageOverview(req, sess, q));
  let m;
  if (pathname === '/accounts') return sendHtml(res, 200, pageAccounts(req, sess, q));
  if ((m = pathname.match(/^\/channels\/([^/]+)$/))) {
    const html = pageChannel(req, sess, decodeURIComponent(m[1]));
    if (!html) return sendHtml(res, 404, layout(req, sess, 'Not found', 'Accounts', '<div class="empty">Channel not found. <a href="' + u(req, '/accounts') + '">All channels</a></div>'));
    return sendHtml(res, 200, html);
  }
  if ((m = pathname.match(/^\/accounts\/([^/]+)\/edit$/))) {
    const acc = findAccountById(m[1]);
    if (!acc) return sendHtml(res, 404, layout(req, sess, 'Not found', 'Accounts', '<div class="empty">Account not found.</div>'));
    return sendHtml(res, 200, pageAccountEdit(req, sess, acc));
  }
  if (pathname === '/videos') return sendHtml(res, 200, pageVideos(req, sess, q));
  if ((m = pathname.match(/^\/videos\/([^/]+)$/))) {
    const v = db.videos.find((x) => x.id === m[1]);
    if (!v) return sendHtml(res, 404, layout(req, sess, 'Not found', 'Videos', '<div class="empty">Video not found.</div>'));
    return sendHtml(res, 200, pageVideoDetail(req, sess, v));
  }
  if (pathname === '/compare') return sendHtml(res, 200, pageCompare(req, sess, q));
  if (pathname === '/activity') return sendHtml(res, 200, pageActivity(req, sess));
  if (pathname === '/reports') return sendHtml(res, 200, pageReports(req, sess, q));
  if (pathname === '/reports/export.csv' || pathname === '/reports/export.json') {
    const vids = filterVideos(Object.assign({}, q, { range: q.range || 'all' }))
      .sort((a, b) => new Date(b.publishedAt || 0) - new Date(a.publishedAt || 0));
    if (pathname.endsWith('.json')) {
      securityHeaders(res);
      res.writeHead(200, { 'Content-Type': 'application/json', 'Content-Disposition': 'attachment; filename="analytics-videos.json"' });
      return res.end(JSON.stringify(vids.map((v) => Object.assign({}, v,
        { account: accountLabel(findAccountById(v.accountId)) })), null, 1));
    }
    const cols = ['id', 'contentId', 'title', 'platform', 'language', 'account', 'publishedAt', 'publishedUrl']
      .concat(METRIC_KEYS);
    const lines = [cols.join(',')].concat(vids.map((v) => cols.map((c) => {
      if (c === 'account') return csvEscape(accountLabel(findAccountById(v.accountId)));
      if (METRIC_KEYS.includes(c)) return csvEscape(v.metrics ? v.metrics[c] : null);
      return csvEscape(v[c]);
    }).join(',')));
    securityHeaders(res);
    res.writeHead(200, { 'Content-Type': 'text/csv; charset=utf-8', 'Content-Disposition': 'attachment; filename="analytics-videos.csv"' });
    return res.end(lines.join('\n'));
  }
  if (pathname === '/settings') return sendHtml(res, 200, pageSettings(req, sess));
  if (pathname === '/settings/backup') {
    securityHeaders(res);
    res.writeHead(200, { 'Content-Type': 'application/json', 'Content-Disposition': 'attachment; filename="analytics-db-backup.json"' });
    return res.end(JSON.stringify(db, null, 1));
  }
  if (pathname === '/change-password') {
    return sendHtml(res, 200, pageChangePassword(req, sess, null, db.admin.mustChangePassword));
  }
  if (pathname === '/oauth/google/start' || pathname === '/oauth/meta/start') {
    const provider = pathname.includes('google') ? 'google' : 'meta';
    const configured = provider === 'google'
      ? (db.oauthConfig.googleClientId && db.oauthConfig.googleClientSecretEnc)
      : (db.oauthConfig.metaAppId && db.oauthConfig.metaAppSecretEnc);
    if (!configured) {
      flashes.set(sess.idHash, 'Save the ' + (provider === 'google' ? 'Google' : 'Meta') +
        ' OAuth app credentials below first — the setup steps and exact redirect URI are shown in Settings.');
      return redirect(res, u(req, '/settings'));
    }
    const state = crypto.randomBytes(24).toString('base64url');
    oauthStates.set(state, { provider: provider, language: q.language === 'hindi' ? 'hindi' : 'english', expires: Date.now() + 10 * 60000 });
    return redirect(res, provider === 'google' ? buildGoogleAuthUrl(req, state) : buildMetaAuthUrl(req, state));
  }
  return sendHtml(res, 404, layout(req, sess, 'Not found', '', '<div class="empty">Page not found. <a href="' + u(req, '/') + '">Go to Overview</a></div>'));
}

module.exports = {
  handler: handler,
  _internals: {
    hashPassword, verifyPassword, encryptSecret, decryptSecret, normalizeMetrics, mergeMetrics,
    buildGoogleAuthUrl, buildMetaAuthUrl, mapZernioPost, aggregate, newAgentKey, channelGroups, channelInfoForAccount,
    getDb: () => db, saveDb: () => saveDb(), upsertAccount, upsertVideo, DATA_DIR, DB_PATH
  }
};
