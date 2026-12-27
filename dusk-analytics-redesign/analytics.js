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
  const n = Number(v), a = Math.abs(n);
  if (a >= 999995000) return (n / 1e9).toFixed(2).replace(/\.?0+$/, '') + 'B';
  if (a >= 999950) return (n / 1e6).toFixed(2).replace(/\.?0+$/, '') + 'M'; // never "1000K"
  if (a >= 1e3) return (n / 1e3).toFixed(1).replace(/\.0$/, '') + 'K';
  return String(Math.round(n * 100) / 100);
}
function fmtSigned(v, formatter) { // "+1.2K" / "−340" ; null stays "—"
  if (v === null || v === undefined || !Number.isFinite(Number(v))) return '—';
  const n = Number(v);
  return (n > 0 ? '+' : n < 0 ? '−' : '±') + (formatter || fmtNum)(Math.abs(n));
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
const lower = (s) => String(s == null ? '' : s).trim().replace(/^@/, '').toLowerCase();
function isoOrNull(x) {
  if (!x) return null;
  const d = new Date(x);
  return isNaN(d) ? null : d.toISOString();
}
// IST (Asia/Kolkata) is a fixed +05:30 offset with no DST, so day buckets can
// be computed arithmetically and stay identical on any server timezone.
const IST_OFFSET_MS = 330 * 60000;
function istDayKey(ms) { return new Date(Number(ms) + IST_OFFSET_MS).toISOString().slice(0, 10); }
function istDayStartMs(key) { return Date.parse(key + 'T00:00:00Z') - IST_OFFSET_MS; }
function lastIstDays(n) { // oldest -> newest, ending today (IST)
  const today = istDayStartMs(istDayKey(Date.now()));
  const out = [];
  for (let i = n - 1; i >= 0; i--) out.push(istDayKey(today - i * 864e5 + 3600e3));
  return out;
}
function fmtDay(key) {
  const d = new Date(istDayStartMs(key) + 6 * 3600e3);
  return d.toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short' });
}
function fmtRelative(iso) {
  const t = typeof iso === 'number' ? iso : Date.parse(iso || '');
  if (!Number.isFinite(t)) return 'never';
  const s = Math.round((Date.now() - t) / 1000);
  if (s < 0) return 'just now';
  if (s < 60) return 'just now';
  if (s < 3600) return Math.floor(s / 60) + 'm ago';
  if (s < 86400) return Math.floor(s / 3600) + 'h ago';
  if (s < 86400 * 60) return Math.floor(s / 86400) + 'd ago';
  return fmtDate(new Date(t).toISOString());
}
function daysUntil(iso) {
  const t = Date.parse(iso || '');
  return Number.isFinite(t) ? Math.floor((t - Date.now()) / 864e5) : null;
}
// Removes credentials from any string before it is stored, logged or rendered.
// Graph calls send tokens in the Authorization header, but error text from
// third parties and URLs of query-param endpoints must never leak them.
const SECRET_PARAM_RE = /((?:access_token|input_token|fb_exchange_token|client_secret|appsecret_proof|refresh_token)=)[^&\s"'<>]+/gi;
function scrubSecrets(s, extra) {
  let out = String(s == null ? '' : s)
    .replace(SECRET_PARAM_RE, '$1[redacted]')
    .replace(/((?:Bearer|OAuth)\s+)[A-Za-z0-9._\-|]{8,}/g, '$1[redacted]')
    .replace(/\b(?:IG[A-Za-z0-9_-]{30,}|EAA[A-Za-z0-9_-]{30,})\b/g, '[redacted]');
  for (const x of extra || []) if (x && String(x).length >= 8) out = out.split(String(x)).join('[redacted]');
  return out;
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
    // It used to re-run on every boot; a marker now makes it truly one-time so
    // a legitimately large total (viral reel via the Instagram API, already in
    // seconds) is never divided by 1000 later. Additive field only.
    let repaired = false;
    if (!db.settings.watchTimeRepairV1At) {
      const fixWatch = (m) => {
        if (!m) return;
        if (typeof m.watchTimeSeconds === 'number' && m.watchTimeSeconds > 31536000) { m.watchTimeSeconds /= 1000; repaired = true; }
        if (typeof m.avgWatchTimeSeconds === 'number' && m.avgWatchTimeSeconds > 86400) { m.avgWatchTimeSeconds /= 1000; repaired = true; }
      };
      db.videos.forEach((v) => fixWatch(v.metrics));
      db.snapshots.forEach((s) => fixWatch(s.metrics));
      db.settings.watchTimeRepairV1At = nowISO();
      repaired = true;
    }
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
    '</span><span class="brand-text"><span class="brand-name">Dusk Facts</span><span class="brand-sub">Creator analytics</span></span></a>';
}
const NAV = [['/', 'Overview', 'overview'], ['/accounts', 'Accounts', 'accounts'], ['/videos', 'Videos', 'videos'],
  ['/compare', 'Compare', 'compare'], ['/activity', 'Activity', 'activity'], ['/reports', 'Reports', 'reports'], ['/settings', 'Settings', 'settings']];
const PAGE_DESCRIPTIONS = {
  Overview: 'Performance across every connected channel. “—” means unavailable, never zero.',
  Accounts: 'Channels, connections and sync health.',
  Videos: 'Every video and reel with its latest metrics.',
  Compare: 'Channels side by side, by platform, by account and by language.',
  Activity: 'Publishing events and sync results, newest first.',
  Reports: 'Totals by platform and exports.',
  Settings: 'Instagram API tokens, integrations, sync and security.'
};
const BRAND_BY_SLUG = { 'dusk-facts': 'dusk', 'twilight-facts': 'twilight', 'midnight-mechanics': 'midnight', 'dusk-facts-in': 'hindi' };
function brandOfAccount(a) { return BRAND_BY_SLUG[channelInfoForAccount(a).slug] || null; }
function brandOfSlug(slug) { return BRAND_BY_SLUG[slug] || null; }
// Per-account health for the header dots, cards and Settings.
// bad: reconnect needed / token expired or <=3 days; warn: stale (>48h since
// last success), never synced via the API yet, last sync error, token <=14 days.
function accountHealth(a) {
  const now = Date.now();
  const direct = isIgDirect(a);
  const ia = a.igApi || {};
  const exp = direct ? Date.parse(a.oauth.tokenExpiresAt || '') : NaN;
  if (direct && ia.reconnectNeeded) return { level: 'bad', label: 'Reconnect needed' };
  if (direct && Number.isFinite(exp) && exp <= now) return { level: 'bad', label: 'Token expired' };
  if (direct && Number.isFinite(exp) && exp - now <= 3 * 864e5) return { level: 'bad', label: 'Token expires in ' + Math.max(0, Math.floor((exp - now) / 864e5)) + ' day(s)' };
  const lastOk = Date.parse((direct ? ia.lastSuccessAt : null) || a.lastSyncAt || '') || 0;
  if (!lastOk) return direct ? { level: 'warn', label: 'Token saved — not synced yet' } : { level: 'idle', label: 'Never synced' };
  if (now - lastOk > IG_STALE_MS) return { level: 'warn', label: 'Stale since ' + fmtDate(new Date(lastOk).toISOString()), stale: true, staleSince: lastOk };
  if (a.lastError || (direct && ia.lastError)) return { level: 'warn', label: 'Last sync had a problem' };
  if (direct && Number.isFinite(exp) && exp - now <= 14 * 864e5) return { level: 'warn', label: 'Token expires in ' + Math.floor((exp - now) / 864e5) + ' days' };
  return { level: 'ok', label: 'Healthy · synced ' + fmtRelative(lastOk) };
}
function healthSummary(accounts) {
  const items = (accounts || db.accounts).map((a) => ({ acc: a, h: accountHealth(a) }));
  const counts = { ok: 0, warn: 0, bad: 0, idle: 0 };
  for (const x of items) counts[x.h.level]++;
  return { items: items, counts: counts };
}
function healthText(counts) {
  const parts = [];
  if (counts.ok) parts.push(counts.ok + ' healthy');
  if (counts.warn) parts.push(counts.warn + ' need attention');
  if (counts.bad) parts.push(counts.bad + ' failing');
  if (counts.idle) parts.push(counts.idle + ' not synced');
  return parts.join(', ') || 'no accounts';
}
function healthDots(items, opts) {
  const o = opts || {};
  return '<span class="dots" aria-hidden="true">' + items.slice(0, o.max || 12).map((x) =>
    '<span class="dot ' + x.h.level + (brandOfAccount(x.acc) ? ' b-' + brandOfAccount(x.acc) : '') + '" title="' +
    esc(accountLabel(x.acc) + ' — ' + x.h.label) + '"></span>').join('') +
    (items.length > (o.max || 12) ? '<span class="dot-more">+' + (items.length - (o.max || 12)) + '</span>' : '') + '</span>';
}
function healthPill(h) {
  return '<span class="pill ' + esc(h.level) + '">' + '<span class="dot ' + esc(h.level) + '" aria-hidden="true"></span>' + esc(h.label) + '</span>';
}
function layout(req, sess, title, active, bodyHtml, opts) {
  const o = opts || {};
  const flash = sess ? flashes.get(sess.idHash) : null;
  if (sess && flash) flashes.delete(sess.idHash);
  const navItem = (n) => '<a href="' + u(req, n[0]) + '" class="nav-item' + (active === n[1] ? ' on" aria-current="page' : '') + '">' + icon(n[2]) + '<span>' + n[1] + '</span></a>';
  const tabItem = (n) => '<a href="' + u(req, n[0]) + '" class="tab-item' + (active === n[1] ? ' on" aria-current="page' : '') + '">' + icon(n[2]) + '<span>' + n[1] + '</span></a>';
  const syncAt = db.settings.lastGlobalSyncAt;
  const running = !!syncState.running;
  const initial = sess ? esc(String(sess.username || 'A').slice(0, 1).toUpperCase()) : 'A';
  const hs = sess ? healthSummary() : null;
  const healthLabel = hs ? 'Account health: ' + healthText(hs.counts) + '. Open accounts.' : '';
  const heading = esc(active === 'Videos' && title !== 'Videos' ? 'Video analytics' : title);
  return '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">' +
    '<meta name="color-scheme" content="dark light"><meta name="theme-color" content="#07080f">' +
    '<meta name="robots" content="noindex,nofollow"><title>' + esc(title) + ' — Dusk Facts Analytics</title>' +
    THEME_INIT + '<style>' + CSS + '</style></head>' +
    '<body' + (running ? ' data-sync-running="1"' : '') + ' data-sync-status-url="' + esc(u(req, '/sync/status')) + '">' +
    '<a class="skip-link" href="#main-content">Skip to content</a><div class="nav-progress" aria-hidden="true"></div>' +
    '<div class="app-shell"><button class="nav-backdrop" type="button" aria-label="Close navigation" tabindex="-1"></button>' +
    '<aside class="sidebar" id="sidebar" aria-label="Sidebar">' +
    '<div class="sidebar-top">' + brand(req) + '<button type="button" class="mobile-close icon-btn" aria-label="Close navigation">' + icon('close') + '</button></div>' +
    '<nav aria-label="Main navigation"><div class="nav-group"><div class="nav-label">Workspace</div>' + NAV.slice(0, 4).map(navItem).join('') +
    '</div><div class="nav-group"><div class="nav-label">Management</div>' + NAV.slice(4).map(navItem).join('') + '</div></nav>' +
    '<div class="nav-bottom"><div class="sidebar-status"><div class="status-heading"><span class="dot ' + (running ? 'run' : syncAt ? 'ok' : 'idle') + '" aria-hidden="true"></span>' +
    (running ? 'Sync running' : syncAt ? 'Last global sync' : 'No global sync yet') + '</div>' +
    (syncAt ? '<span title="' + esc(fmtDate(syncAt)) + '">' + esc(fmtDate(syncAt)) + '</span>' : 'Connect a source to begin') +
    '<div class="status-sub">Auto-sync: ' + (db.settings.syncIntervalHours ? 'every ' + esc(db.settings.syncIntervalHours) + 'h' : 'off') + '</div></div>' +
    (sess ? '<div class="profile"><div class="profile-circle" aria-hidden="true">' + initial + '</div><div class="profile-text"><div class="profile-name">' + esc(sess.username) + '</div><div class="profile-role">Administrator</div></div>' +
      '<form class="inline" method="post" action="' + u(req, '/logout') + '">' + csrfField(sess) + '<button class="icon-btn ghost-icon" type="submit" aria-label="Log out" title="Log out">' + icon('logout') + '</button></form></div>' : '') +
    '</div></aside><div class="workspace"><header class="topbar">' +
    '<div class="topbar-left"><button class="icon-btn mobile-menu" type="button" aria-label="Open navigation" aria-expanded="false" aria-controls="sidebar">' + icon('menu') + '</button>' +
    '<div class="crumb"><span class="crumb-base">Analytics</span>' + icon('chevron') + '<strong>' + esc(active || title) + '</strong></div></div>' +
    '<div class="top-actions">' +
    (hs && hs.items.length ? '<a class="health" href="' + u(req, '/accounts#health') + '" aria-label="' + esc(healthLabel) + '" title="' + esc(healthText(hs.counts)) + '">' +
      healthDots(hs.items) + '<span class="health-text">' + esc(hs.counts.bad ? hs.counts.bad + ' failing' : hs.counts.warn ? hs.counts.warn + ' to check' : 'All healthy') + '</span></a>' : '') +
    (sess ? '<span class="last-sync" title="' + esc(syncAt ? 'Last global sync: ' + fmtDate(syncAt) : 'No global sync yet') + '">' + icon('clock') +
      '<span class="last-sync-text" data-sync-label>' + esc(running ? 'Syncing…' : syncAt ? 'Synced ' + fmtRelative(syncAt) : 'Not synced') + '</span></span>' : '') +
    themeButton() +
    (sess ? '<form class="inline refresh-form" method="post" action="' + u(req, '/sync/all') + '">' + csrfField(sess) +
      '<button class="btn-refresh' + (running ? ' is-busy' : '') + '" type="submit" aria-label="Refresh all"' + (running ? ' disabled aria-busy="true"' : '') + '>' +
      icon('refresh') + '<span>' + (running ? 'Syncing…' : 'Refresh all') + '</span></button></form>' : '') +
    '</div></header>' +
    (running ? '<div class="sync-banner" role="status"><span class="sync-bar" aria-hidden="true"></span><span>' + icon('refresh', 'spin') +
      ' <b>' + esc(syncState.label || 'Sync') + '</b> running — <span data-sync-step>' + esc(syncState.step || 'starting') + '</span>. This page refreshes when it finishes.</span></div>' : '') +
    '<main class="page-' + esc(String(active || 'page').toLowerCase()) + '" id="main-content" tabindex="-1">' +
    (o.hideHeading ? '' : '<div class="page-heading"><div class="page-heading-text"><h1>' + heading + '</h1>' +
    (title === active && PAGE_DESCRIPTIONS[active] ? '<p>' + esc(PAGE_DESCRIPTIONS[active]) + '</p>' : (o.subtitle ? '<p>' + o.subtitle + '</p>' : '')) + '</div>' +
    (o.actions ? '<div class="page-actions">' + o.actions + '</div>' : '') + '</div>') +
    (flash ? '<div class="notice flash" role="status">' + icon('check') + '<div>' + flash + '</div></div>' : '') + bodyHtml +
    '<footer class="foot-note">' + icon('shield') + '<span>Private dashboard. “—” = unavailable, not zero. Combined reach is not unique audience reach. Dates in IST.</span></footer>' +
    '</main></div></div>' +
    (sess ? '<nav class="tabbar" aria-label="Quick navigation">' + NAV.slice(0, 4).map(tabItem).join('') +
      '<button type="button" class="tab-item tab-more mobile-menu-alt" aria-controls="sidebar" aria-expanded="false">' + icon('menu') + '<span>More</span></button></nav>' : '') +
    '<script>' + CLIENT + '</script></body></html>';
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
  content+='<text class="chart-axis" x="'+L+'" y="'+(H-8)+'">'+esc(istDayKey(start))+'</text><text class="chart-axis" text-anchor="end" x="'+(W-R)+'" y="'+(H-8)+'">'+esc(istDayKey(end))+'</text>';
  return '<div class="plot"><svg viewBox="0 0 '+W+' '+H+'" role="group" aria-label="'+esc(o.title||'Growth')+'">'+content+'</svg></div>';
}
// Sparklines are inline SVG built on the server from snapshots; a series with
// fewer than two known points renders an explicit "not enough history" state.
let sparkSeq = 0;
function sparkline(series, opts) {
  const o = opts || {};
  const W = o.width || 132, H = o.height || 38, P = 3;
  const vals = series.map((p) => (p.value === null || p.value === undefined || !Number.isFinite(Number(p.value)) ? null : Number(p.value)));
  const known = vals.filter((v) => v !== null);
  if (known.length < 2) {
    return '<span class="spark spark-empty" role="img" aria-label="' + esc((o.label || 'Trend') + ': not enough history yet') + '">' +
      '<svg viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="none" aria-hidden="true" focusable="false"><line x1="1" y1="' + (H - P) + '" x2="' + (W - 1) + '" y2="' + (H - P) + '"/></svg>' +
      '<span class="spark-note">' + esc(o.emptyText || 'Trend after 2+ days of syncs') + '</span></span>';
  }
  let min = Math.min.apply(null, known), max = Math.max.apply(null, known);
  if (o.zeroBased && min > 0) min = 0;
  if (max === min) { max += 1; min -= 1; }
  const n = vals.length;
  const x = (i) => (n === 1 ? W / 2 : P + i * (W - 2 * P) / (n - 1));
  const y = (v) => H - P - (v - min) / (max - min) * (H - 2 * P);
  let d = '', area = '', seg = [], lastPt = null;
  const pt = (p) => p[0].toFixed(1) + ' ' + p[1].toFixed(1);
  const flush = () => {
    if (seg.length) {
      d += 'M' + seg.map(pt).join('L');
      if (seg.length > 1) area += 'M' + seg[0][0].toFixed(1) + ' ' + (H - P) + 'L' + seg.map(pt).join('L') + 'L' + seg[seg.length - 1][0].toFixed(1) + ' ' + (H - P) + 'Z';
    }
    seg = [];
  };
  vals.forEach((v, i) => { if (v === null) flush(); else { seg.push([x(i), y(v)]); lastPt = [x(i), y(v)]; } });
  flush();
  const first = known[0], last = known[known.length - 1];
  const fmt = o.format || fmtFull;
  const aria = (o.label || 'Trend') + ': ' + fmt(first) + ' → ' + fmt(last) + ' (' + (o.span || n + ' days') + ')';
  const gid = 'sg' + (++sparkSeq);
  return '<span class="spark' + (o.cls ? ' ' + o.cls : '') + '" role="img" aria-label="' + esc(aria) + '" title="' + esc(aria) + '">' +
    '<svg viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="none" aria-hidden="true" focusable="false"><defs><linearGradient id="' + gid + '" x1="0" y1="0" x2="0" y2="1">' +
    '<stop offset="0" stop-color="currentColor" stop-opacity=".30"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs>' +
    (area ? '<path class="spark-area" d="' + area + '" fill="url(#' + gid + ')"/>' : '') + '<path class="spark-line" d="' + d + '"/></svg>' +
    (lastPt ? '<span class="spark-end" style="left:' + (lastPt[0] / W * 100).toFixed(2) + '%;top:' + (lastPt[1] / H * 100).toFixed(2) + '%"></span>' : '') + '</span>';
}
function sparkBars(series, opts) {
  const o = opts || {};
  const W = o.width || 132, H = o.height || 38, P = 2;
  const vals = series.map((p) => (p.value === null || p.value === undefined || !Number.isFinite(Number(p.value)) ? null : Number(p.value)));
  const known = vals.filter((v) => v !== null);
  if (known.length < 2) {
    return '<span class="spark spark-empty" role="img" aria-label="' + esc((o.label || 'Daily values') + ': not enough history yet') + '">' +
      '<svg viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="none" aria-hidden="true" focusable="false"><line x1="1" y1="' + (H - P) + '" x2="' + (W - 1) + '" y2="' + (H - P) + '"/></svg>' +
      '<span class="spark-note">' + esc(o.emptyText || 'Needs 2+ days of syncs') + '</span></span>';
  }
  const max = Math.max(0, ...known), min = Math.min(0, ...known), span = (max - min) || 1;
  const zeroY = H - P - (0 - min) / span * (H - 2 * P);
  const bw = (W - 2 * P) / vals.length;
  let bars = '';
  vals.forEach((v, i) => {
    const xx = P + i * bw + bw * 0.15, w = Math.max(1, bw * 0.7);
    if (v === null) { bars += '<rect class="spark-gap" x="' + xx.toFixed(1) + '" y="' + (zeroY - 0.5).toFixed(1) + '" width="' + w.toFixed(1) + '" height="1"/>'; return; }
    const yy = H - P - (v - min) / span * (H - 2 * P);
    const top = Math.min(yy, zeroY), h = Math.max(1, Math.abs(zeroY - yy));
    bars += '<rect class="spark-bar' + (v < 0 ? ' neg' : '') + '" x="' + xx.toFixed(1) + '" y="' + top.toFixed(1) + '" width="' + w.toFixed(1) + '" height="' + h.toFixed(1) + '" rx="1"/>';
  });
  const total = known.reduce((a, b) => a + b, 0);
  const aria = (o.label || 'Daily values') + ': ' + fmtFull(total) + ' over ' + known.length + ' day(s) with data';
  return '<span class="spark' + (o.cls ? ' ' + o.cls : '') + '" role="img" aria-label="' + esc(aria) + '" title="' + esc(aria) + '">' +
    '<svg viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="none" aria-hidden="true" focusable="false">' + bars + '</svg></span>';
}
function kpiTile(o) {
  const na = o.value === '—';
  return '<div class="kpi' + (o.big ? ' kpi-big' : '') + (o.brand ? ' brand-' + o.brand : '') + (o.cls ? ' ' + o.cls : '') + '">' +
    '<div class="kpi-head"><span class="kpi-label">' + esc(o.label) + '</span>' + (o.icon ? '<span class="kpi-icon">' + icon(o.icon) + '</span>' : '') + '</div>' +
    '<div class="kpi-value num' + (na ? ' is-na' : '') + '"' + (o.title || na ? ' title="' + esc(o.title || 'Unavailable (not zero)') + '"' : '') + '>' + esc(o.value) + '</div>' +
    (o.sub ? '<div class="kpi-sub">' + esc(o.sub) + '</div>' : '') +
    (o.spark ? '<div class="kpi-spark">' + o.spark + '</div>' : '') + '</div>';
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
    recordFollowers(acc, fields.followers, fields.source || acc.source || 'sync');
  }
  if (fields.accountMetrics && typeof fields.accountMetrics === 'object') {
    acc.accountMetrics = normalizeMetrics(fields.accountMetrics);
    acc.accountMetricsUpdatedAt = nowISO();
  }
  acc.updatedAt = nowISO();
  return acc;
}
function recordFollowers(acc, value, source) {
  const n = numOrNull(value);
  acc.followers = n;
  acc.followersUpdatedAt = nowISO();
  if (n !== null) {
    db.followerSnapshots.push({ id: uid('fs'), accountId: acc.id, at: nowISO(), followers: n, source: source || 'sync' });
    if (db.followerSnapshots.length > 5000) db.followerSnapshots.splice(0, db.followerSnapshots.length - 5000);
  }
}
// Instagram permalink shortcode (/p/, /reel/, /reels/, /tv/), used to match the
// same post across sources (Zernio post IDs differ from Graph media IDs).
function igShortcode(url) {
  if (!url) return null;
  const mm = /instagram\.com\/(?:[A-Za-z0-9_.]+\/)?(?:p|reel|reels|tv)\/([A-Za-z0-9_-]{5,})/i.exec(String(url));
  return mm ? mm[1] : null;
}
const SNAPSHOT_CAP = 20000, SNAPSHOT_SLACK = 500;
let snapshotIndexCache = null; // {arr, len, lastId, map}; self-validating, see snapshotIndex()
function snapshotIndex() {
  const arr = db.snapshots, len = arr.length, lastId = len ? arr[len - 1].id : null;
  const c = snapshotIndexCache;
  if (c && c.arr === arr && c.len === len && c.lastId === lastId) return c.map;
  const map = new Map();
  for (const s of arr) {
    if (!s || !s.videoId) continue;
    let list = map.get(s.videoId);
    if (!list) { list = []; map.set(s.videoId, list); }
    list.push(s);
  }
  for (const list of map.values()) list.sort((a, b) => Date.parse(a.at) - Date.parse(b.at));
  snapshotIndexCache = { arr, len, lastId, map };
  return map;
}
const YOUNG_VIDEO_MS = 8 * 864e5, OLD_VIDEO_SNAPSHOT_GAP_MS = 20 * 3600e3;
// Instagram-API snapshots of videos older than 8 days are throttled to one per
// ~20h: young videos keep every sync (needed for 24h/72h/7d age matching).
function snapshotDue(v, source) {
  if (source !== 'instagram-api' || !v.lastSnapshotAt) return true;
  const pub = Date.parse(v.publishedAt || '');
  if (!Number.isFinite(pub) || Date.now() - pub < YOUNG_VIDEO_MS) return true;
  return Date.now() - Date.parse(v.lastSnapshotAt) >= OLD_VIDEO_SNAPSHOT_GAP_MS;
}
// Same cap as before (20,000), but when trimming, redundant rows go first:
// intraday duplicates of videos that were 8+ days old at capture. A video's
// first and last snapshot, its first 8 days, and the last snapshot per
// (video, source, IST day) are kept; only then do the globally oldest go.
function pruneSnapshots() {
  if (db.snapshots.length <= SNAPSHOT_CAP + SNAPSHOT_SLACK) return 0;
  let excess = db.snapshots.length - SNAPSHOT_CAP;
  const pubOf = new Map(db.videos.map((v) => [v.id, Date.parse(v.publishedAt || '')]));
  const first = new Map(), last = new Map(), dayLast = new Map();
  db.snapshots.forEach((s, i) => {
    const t = Date.parse(s.at);
    if (!first.has(s.videoId) || t < first.get(s.videoId).t) first.set(s.videoId, { t, i });
    if (!last.has(s.videoId) || t >= last.get(s.videoId).t) last.set(s.videoId, { t, i });
    const dk = s.videoId + '|' + s.source + '|' + istDayKey(t);
    if (!dayLast.has(dk) || t >= dayLast.get(dk).t) dayLast.set(dk, { t, i });
  });
  const keep = new Set();
  for (const m of [first, last, dayLast]) for (const x of m.values()) keep.add(x.i);
  const candidates = [];
  db.snapshots.forEach((s, i) => {
    if (keep.has(i)) return;
    const pub = pubOf.get(s.videoId), t = Date.parse(s.at);
    if (Number.isFinite(pub) && t - pub < YOUNG_VIDEO_MS) return;
    candidates.push({ i, t });
  });
  candidates.sort((a, b) => a.t - b.t);
  const drop = new Set();
  for (const c of candidates) { if (drop.size >= excess) break; drop.add(c.i); }
  excess -= drop.size;
  if (excess > 0) { // fallback: previous behaviour (oldest first)
    const order = db.snapshots.map((s, i) => ({ i, t: Date.parse(s.at) })).filter((x) => !drop.has(x.i)).sort((a, b) => a.t - b.t);
    for (const x of order) { if (excess <= 0) break; drop.add(x.i); excess--; }
  }
  db.snapshots = db.snapshots.filter((s, i) => !drop.has(i));
  snapshotIndexCache = null;
  return drop.size;
}
function upsertVideo(fields, snapshotSource, target) {
  let v = target && db.videos.includes(target) ? target : null;
  if (!v && fields.accountId && fields.externalId) {
    v = db.videos.find((x) => x.accountId === fields.accountId && x.externalId && x.externalId === fields.externalId);
  }
  if (!v && fields.accountId && fields.publishedUrl) {
    v = db.videos.find((x) => x.accountId === fields.accountId && x.publishedUrl === fields.publishedUrl);
  }
  if (!v && fields.accountId && fields.publishedUrl) { // same IG post, URL spelled differently (/p/ vs /reel/)
    const code = igShortcode(fields.publishedUrl);
    if (code) v = db.videos.find((x) => x.accountId === fields.accountId && igShortcode(x.publishedUrl) === code);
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
    if (snapshotSource && snapshotDue(v, snapshotSource)) {
      db.snapshots.push({ id: uid('snap'), videoId: v.id, accountId: v.accountId, at: nowISO(), source: snapshotSource, metrics: Object.assign({}, v.metrics) });
      v.lastSnapshotAt = nowISO();
      snapshotIndexCache = null;
      pruneSnapshots();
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
  return 'https://www.facebook.com/' + GRAPH_VERSION + '/dialog/oauth?' + params.toString();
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
// ---------------------------------------------------------------- Meta Graph API
// One version for every Graph call. v21.0 (used before) is only available
// until 21 Jan 2027 per Meta's version table; v24.0 runs until 18 Feb 2028.
// Override with META_GRAPH_VERSION (validated) without a code change.
const GRAPH_VERSION = /^v\d{1,3}\.\d{1,2}$/.test(String(process.env.META_GRAPH_VERSION || ''))
  ? String(process.env.META_GRAPH_VERSION) : 'v24.0';
const GRAPH_HOSTS = { instagram: 'https://graph.instagram.com', facebook: 'https://graph.facebook.com' };
const HOST_LABEL = { instagram: 'graph.instagram.com', facebook: 'graph.facebook.com' };
const graphQueryAuthHosts = new Set(); // hosts that refused header auth (memory only)

function graphErrorKind(e) {
  if (e.network) return 'network';
  const c = Number(e.code);
  if (c === 190 || c === 102 || c === 463 || c === 467) return 'auth';
  if (e.httpStatus === 429 || [4, 17, 32, 613].includes(c) || (c >= 80000 && c < 80100)) return 'rate';
  if (c === 10 || c === 803 || (c >= 200 && c <= 299)) return 'permission';
  if (c === 100) return 'invalid';
  if (!c && e.httpStatus === 401) return 'auth';
  if (!c && e.httpStatus === 403) return 'permission';
  if (c === 1 || c === 2 || (e.httpStatus && e.httpStatus >= 500)) return 'transient';
  return 'other';
}
function graphError(info) {
  const raw = scrubSecrets(clampStr(info.message || 'error', 300), [info.token]);
  const codeTxt = info.code != null && info.code !== '' ? ' (code ' + info.code + (info.subcode ? '/' + info.subcode : '') + ')'
    : (info.httpStatus ? ' (HTTP ' + info.httpStatus + ')' : '');
  const e = new Error((info.label ? info.label + ': ' : '') + raw + codeTxt);
  e.graph = true; e.host = info.host || null; e.network = !!info.network;
  e.httpStatus = info.httpStatus || null;
  e.code = info.code != null && info.code !== '' ? Number(info.code) : null;
  e.subcode = info.subcode != null && info.subcode !== '' ? Number(info.subcode) : null;
  e.rawMessage = raw; e.retryAfter = info.retryAfter || null;
  e.kind = graphErrorKind(e);
  return e; // never carries the token
}
function headerAuthRejected(e) {
  if (e.network) return false;
  const msg = String(e.rawMessage || '');
  return Number(e.code) === 2500 ||
    (Number(e.code) === 100 && /access[_ ]?token/i.test(msg) && /(missing|required|must|provide)/i.test(msg));
}
// GET against graph.instagram.com / graph.facebook.com. The token travels in
// the Authorization header; only if Meta refuses header auth for a host is
// the access_token query parameter used (and URLs are never logged).
async function graphRequest(host, pathname, params, token, opts) {
  const o = opts || {};
  if (!GRAPH_HOSTS[host]) throw new Error('Unknown Graph host');
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params || {})) if (v !== undefined && v !== null && v !== '') qs.set(k, String(v));
  const base = GRAPH_HOSTS[host] + (o.unversioned ? '' : '/' + GRAPH_VERSION) + pathname;
  const timeoutMs = o.timeoutMs || 20000;
  const attempt = async (queryAuth) => {
    const q = new URLSearchParams(qs);
    const headers = { Accept: 'application/json' };
    if (!o.noAuth) { if (queryAuth) q.set('access_token', token); else headers.Authorization = 'Bearer ' + token; }
    const url = base + (q.toString() ? '?' + q.toString() : '');
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    let r, text;
    try {
      r = await fetch(url, { method: 'GET', headers: headers, signal: ctrl.signal, redirect: 'error' });
      text = await r.text();
    } catch (err) {
      const why = err && err.name === 'AbortError' ? 'timed out after ' + Math.round(timeoutMs / 1000) + 's'
        : 'network error' + (err && err.cause && err.cause.code ? ' ' + err.cause.code : '');
      throw graphError({ host, label: o.label, network: true, message: why, token });
    } finally { clearTimeout(timer); }
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch (err) { data = null; }
    const ge = data && data.error;
    if (!r.ok || ge) {
      throw graphError({ host, label: o.label, httpStatus: r.status, token,
        code: ge && ge.code, subcode: ge && ge.error_subcode,
        message: ge ? (ge.error_user_msg || ge.message || 'error') : 'HTTP ' + r.status + (data ? '' : ' (non-JSON response)'),
        retryAfter: r.headers.get('retry-after') });
    }
    if (data === null) throw graphError({ host, label: o.label, httpStatus: r.status, message: 'empty or non-JSON response', token });
    return data;
  };
  const useQuery = !o.noAuth && (o.queryAuth || graphQueryAuthHosts.has(host));
  try { return await attempt(useQuery); }
  catch (e) {
    if (!useQuery && !o.noAuth && !o.noQueryFallback && headerAuthRejected(e)) {
      graphQueryAuthHosts.add(host);
      console.warn('[analytics] ' + HOST_LABEL[host] + ' refused header auth; using query auth for this process (URLs are never logged).');
      return attempt(true);
    }
    throw e;
  }
}

// ---------------------------------------------------------------- Instagram (legacy Meta OAuth)
// Facebook-Login accounts connected through /oauth/meta/callback. Same logic
// as before; tokens now go in the Authorization header instead of the URL.
async function syncInstagramLegacy(acc) {
  const token = decryptSecret(acc.oauth && (acc.oauth.pageTokenEnc || acc.oauth.accessTokenEnc));
  if (!token) throw new Error('No Meta token stored — reconnect Instagram in Settings.');
  if (acc.oauth.tokenExpiresAt && new Date(acc.oauth.tokenExpiresAt) <= new Date()) {
    acc.status = 'reconnect needed (Meta token expired)';
    acc.lastError = 'Meta token expired — reconnect in Settings.';
    saveDb();
    throw new Error(acc.lastError);
  }
  const igId = acc.oauth.igUserId;
  const call = (p, params, label) => graphRequest('facebook', p, params, token, { label: label });
  const prof = await call('/' + encodeURIComponent(igId),
    { fields: 'username,name,profile_picture_url,followers_count,media_count' }, 'Instagram profile');
  upsertAccount({
    platform: 'instagram', username: prof.username || acc.username, displayName: prof.name || acc.displayName,
    profilePicture: safeUrl(prof.profile_picture_url), followers: numOrNull(prof.followers_count),
    status: 'connected (Meta OAuth)', source: 'meta-oauth', oauth: { igUserId: igId }
  });
  const media = await call('/' + encodeURIComponent(igId) + '/media',
    { fields: 'id,caption,media_type,permalink,thumbnail_url,media_url,timestamp,like_count,comments_count', limit: 50 }, 'Instagram media');
  let videos = 0;
  for (const m of (media && media.data) || []) {
    const metrics = { likes: numOrNull(m.like_count), comments: numOrNull(m.comments_count) };
    // insights: try the full set, then a basic set; missing metrics stay unavailable
    const tryMetrics = async (list) => {
      const ins = await call('/' + encodeURIComponent(m.id) + '/insights', { metric: list }, 'Instagram insights');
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

// ---------------------------------------------------------------- Instagram direct API (paste token)
// Tokens copied from Meta app › Instagram › API setup are pasted per account in
// Settings. The host is detected on save (graph.instagram.com for Instagram
// Login tokens, graph.facebook.com for Unified/Facebook Login tokens) and a
// token is stored only if Meta reports the expected username.
const IG_DIRECT_ACCOUNTS = [
  { key: 'theduskfacts', label: 'Dusk Facts', language: 'english', brand: 'dusk' },
  { key: 'thetwilightfacts', label: 'Twilight Facts', language: 'english', brand: 'twilight' },
  { key: 'themidnightmechanics', label: 'Midnight Mechanics', language: 'english', brand: 'midnight' },
  { key: 'duskfactsin', label: 'Dusk Facts IN', language: 'hindi', brand: 'hindi' }
];
const IG_PROBE_TIMEOUT_MS = 15000, IG_SYNC_TIMEOUT_MS = 20000, IG_PROBE_BUDGET_MS = 60000;
const IG_MEDIA_MAX = 200, IG_MEDIA_DAYS = 90, IG_CONCURRENCY = 4;
const IG_STALE_MS = 48 * 3600e3, IG_MANUAL_COOLDOWN_MS = 60e3;
const IG_SAVE_LIMIT = 10, IG_SAVE_WINDOW_MS = 3600e3;
const IG_REFRESH_EVERY_MS = 7 * 864e5, IG_REFRESH_RETRY_MS = 864e5;
const IG_ACCOUNT_METRICS = ['views', 'reach', 'accounts_engaged', 'total_interactions', 'likes', 'comments', 'shares', 'saves'];
const IG_MEDIA_METRICS_FULL = ['views', 'reach', 'likes', 'comments', 'shares', 'saved', 'total_interactions'];
const IG_REELS_EXTRA = ['ig_reels_avg_watch_time', 'ig_reels_video_view_total_time'];
const IG_MEDIA_METRICS_REDUCED = ['views', 'reach', 'likes', 'comments', 'shares', 'saved'];
const IG_MEDIA_METRICS_BASIC = ['reach', 'likes', 'comments', 'shares', 'saved'];
const igDelay = () => sleep(Number(process.env.IG_DELAY_MS == null ? 150 : process.env.IG_DELAY_MS));
const igSaveRate = new Map();   // session idHash -> [timestamps]
const manualSyncAt = new Map(); // account id -> ms of last manual sync

function igDef(key) { return IG_DIRECT_ACCOUNTS.find((d) => d.key === lower(key)) || null; }
function igState(acc) { if (!acc.igApi || typeof acc.igApi !== 'object') acc.igApi = {}; return acc.igApi; }
function isIgDirect(acc) {
  return !!(acc && acc.platform === 'instagram' && acc.oauth && acc.oauth.tokenHost && acc.oauth.accessTokenEnc);
}
function findIgDirectAccount(key) {
  const k = lower(key);
  const list = db.accounts.filter((a) => a.platform === 'instagram' && lower(a.username) === k);
  return list.find(isIgDirect) || list[0] || null;
}
function tokenHmac(token) { return crypto.createHmac('sha256', secretKey).update('ig-env:' + token).digest('hex'); }
function normalizeIgToken(raw) {
  let t = String(raw == null ? '' : raw).trim().replace(/^bearer\s+/i, '').replace(/^access_token=/i, '').trim();
  if (/^(["']).*\1$/.test(t)) t = t.slice(1, -1).trim();
  if (!t) return { error: 'Paste a token first. Nothing was saved.' };
  if (t.includes('|')) return { error: 'That looks like an app access token (it contains “|”). Paste the account token from Meta app › Instagram › API setup › Generate token. Nothing was saved.' };
  if (t.length < 40) return { error: 'That does not look like a Meta access token (too short). Nothing was saved.' };
  if (t.length > 4096) return { error: 'That is too long to be a Meta access token. Nothing was saved.' };
  if (!/^[A-Za-z0-9._-]+$/.test(t)) return { error: 'That does not look like a Meta access token (spaces, quotes or other unexpected characters). Paste only the token itself. Nothing was saved.' };
  return { token: t };
}
function missingPermission(e, ctx) {
  const m = /\b(instagram_business_[a-z_]+|instagram_[a-z_]+|pages_[a-z_]+|business_management)\b/.exec(String(e && e.rawMessage || ''));
  if (m) return m[1];
  const ig = e && e.host === 'instagram';
  if (ctx === 'insights') return ig ? 'instagram_business_manage_insights' : 'instagram_manage_insights';
  if (ctx === 'pages') return 'pages_show_list';
  return ig ? 'instagram_business_basic' : 'instagram_basic';
}
// Meta error -> what the owner should do. 190/102: reconnect. 10/200/803:
// name the permission. 429/613/4/17/32: back off, keep data. Network: stale.
function igErrorMessage(e, ctx) {
  if (!e || !e.graph) return clampStr(scrubSecrets(e && e.message), 400);
  const host = HOST_LABEL[e.host] || 'Meta';
  switch (e.kind) {
    case 'auth': return 'Reconnect needed: Meta rejected the token' + (e.code ? ' (code ' + e.code + (e.subcode ? '/' + e.subcode : '') + ')' : '') +
      ' — invalid, expired or revoked. Generate a new token in Meta app › Instagram › API setup › Generate token and paste it here again. Historical data is kept.';
    case 'permission': return 'Permission missing: ' + missingPermission(e, ctx) + ' (code ' + (e.code || e.httpStatus) + '). Regenerate the token with that permission enabled in Meta app › Instagram › API setup, then paste it again.';
    case 'rate': return 'Meta rate limit (' + (e.code ? 'code ' + e.code : 'HTTP 429') + ') — backing off; existing data kept.';
    case 'network': return 'Could not reach ' + host + ' (' + e.rawMessage + ') — existing data kept, marked stale.';
    default: return clampStr(e.message, 400);
  }
}
function igBackoffMs(e) {
  const ra = Number(e && e.retryAfter);
  return Number.isFinite(ra) && ra > 0 ? Math.min(ra * 1000, 6 * 3600e3) : 3600e3;
}
function markIgReconnect(acc, e) {
  const ia = igState(acc);
  ia.reconnectNeeded = true;
  ia.reconnectSince = ia.reconnectSince || nowISO();
  ia.lastError = clampStr(e && e.graph ? igErrorMessage(e) : scrubSecrets(e && e.message) || 'Reconnect needed', 500);
  ia.lastErrorKind = 'auth'; ia.lastErrorCode = (e && e.code) || null; ia.lastErrorAt = nowISO();
  acc.status = 'reconnect needed (Instagram API)';
  acc.lastError = ia.lastError;
}
function igSkipError(message) { const e = new Error(message); e.igSkip = true; return e; }
// Records a failed direct sync on the account (never deletes data) and returns
// a clean error for the caller's summary.
function igFail(acc, e, ctx) {
  const ia = igState(acc);
  const msg = clampStr(igErrorMessage(e, ctx), 500);
  ia.lastError = msg; ia.lastErrorAt = nowISO();
  ia.lastErrorKind = (e && e.kind) || 'other'; ia.lastErrorCode = (e && e.code) || null;
  acc.lastError = msg;
  if (e && e.kind === 'auth') markIgReconnect(acc, e);
  if (e && e.kind === 'rate') ia.rateLimitedUntil = new Date(Date.now() + igBackoffMs(e)).toISOString();
  saveDb();
  const out = new Error(msg); out.kind = (e && e.kind) || 'other'; out.handled = true;
  return out;
}
function igSaveAllowed(sess) {
  const now = Date.now();
  const list = (igSaveRate.get(sess.idHash) || []).filter((t) => now - t < IG_SAVE_WINDOW_MS);
  if (list.length >= IG_SAVE_LIMIT) { igSaveRate.set(sess.idHash, list); return false; }
  list.push(now); igSaveRate.set(sess.idHash, list);
  return true;
}
function firstNode(r) { return Array.isArray(r && r.data) ? (r.data[0] || {}) : (r || {}); }

// Probe on save: graph.instagram.com first, then graph.facebook.com (Unified
// Login system-user tokens via /me/assigned_instagram_accounts, Facebook Login
// user tokens via /me/accounts, Page tokens, then known IG IDs). 15 s per
// call, 60 s overall, stops at the first host that accepts the token.
async function probeIgToken(token, handle, knownIgIds) {
  const deadline = Date.now() + IG_PROBE_BUDGET_MS;
  const opts = (label) => ({ timeoutMs: Math.max(1000, Math.min(IG_PROBE_TIMEOUT_MS, deadline - Date.now())), label: label });
  const failures = [];
  const isMatch = (c) => !!(c && c.username && lower(c.username) === handle);
  try {
    const me = firstNode(await graphRequest('instagram', '/me',
      { fields: 'user_id,username,name,profile_picture_url,followers_count,media_count' }, token, opts('graph.instagram.com /me')));
    if (me.username) {
      return { ok: true, host: 'instagram', igUserId: String(me.user_id || me.id || ''), username: String(me.username),
        profile: me, candidates: [String(me.username)], via: 'instagram-login' };
    }
    failures.push({ error: graphError({ host: 'instagram', label: 'graph.instagram.com /me', message: 'no username in response' }), ctx: 'profile' });
  } catch (e) { failures.push({ error: e, ctx: 'profile' }); }
  let fbValid = false;
  try {
    await graphRequest('facebook', '/me', { fields: 'id,name' }, token, opts('graph.facebook.com /me'));
    fbValid = true;
  } catch (e) { failures.push({ error: e, ctx: 'profile' }); }
  if (fbValid) {
    const cands = [];
    const collect = async (label, p, params, map, ctx) => {
      if (Date.now() > deadline || cands.some(isMatch)) return;
      try {
        const r = await graphRequest('facebook', p, params, token, opts(label));
        for (const x of (r && r.data) || []) { const c = map(x); if (c && c.igUserId) cands.push(c); }
      } catch (e) { failures.push({ error: e, ctx: ctx }); }
    };
    await collect('/me/assigned_instagram_accounts', '/me/assigned_instagram_accounts', { fields: 'id,username', limit: 100 },
      (x) => ({ igUserId: String(x.id || ''), username: x.username, via: 'unified-login' }), 'profile');
    await collect('/me/accounts', '/me/accounts', { fields: 'id,name,instagram_business_account{id,username}', limit: 100 },
      (p) => p && p.instagram_business_account ? { igUserId: String(p.instagram_business_account.id || ''),
        username: p.instagram_business_account.username, pageId: String(p.id || ''), via: 'facebook-login' } : null, 'pages');
    if (!cands.some(isMatch) && Date.now() < deadline) {
      try { // Page token: /me is the Page itself
        const pg = await graphRequest('facebook', '/me', { fields: 'id,instagram_business_account{id,username}' }, token, opts('page /me'));
        if (pg && pg.instagram_business_account) cands.push({ igUserId: String(pg.instagram_business_account.id || ''),
          username: pg.instagram_business_account.username, pageId: String(pg.id || ''), via: 'page-token' });
      } catch (e) { /* not a Page token — expected */ }
    }
    for (const id of knownIgIds || []) {
      if (cands.some(isMatch) || Date.now() > deadline) break;
      if (!id || cands.some((c) => c.igUserId === id)) continue;
      try {
        const ig = await graphRequest('facebook', '/' + encodeURIComponent(id), { fields: 'id,username' }, token, opts('known Instagram ID'));
        if (ig && ig.id) cands.push({ igUserId: String(ig.id), username: ig.username, via: 'known-id' });
      } catch (e) { failures.push({ error: e, ctx: 'profile' }); }
    }
    const hit = cands.find(isMatch);
    if (hit) {
      let profile = {};
      try {
        profile = await graphRequest('facebook', '/' + encodeURIComponent(hit.igUserId),
          { fields: 'id,username,name,profile_picture_url,followers_count,media_count' }, token, opts('Instagram profile')) || {};
      } catch (e) { profile = {}; } // optional at save; sync fetches it again
      return { ok: true, host: 'facebook', igUserId: hit.igUserId, username: String(profile.username || hit.username),
        pageId: hit.pageId || null, via: hit.via, profile: profile, candidates: cands.map((c) => c.username) };
    }
    if (cands.length) return { ok: true, host: 'facebook', igUserId: null, username: null, candidates: cands.map((c) => c.username) };
  }
  return { ok: false, failures: failures, fbValid: fbValid };
}
function probeFailureMessage(probe) {
  const f = probe.failures || [];
  const find = (kind) => f.find((x) => x.error && x.error.kind === kind);
  const perm = find('permission');
  if (perm) return igErrorMessage(perm.error, perm.ctx) + ' Nothing was saved.';
  if (find('rate')) return 'Meta rate limit while testing the token — wait a few minutes and try again. Nothing was saved.';
  if (probe.fbValid) return 'graph.facebook.com accepts this token, but no Instagram professional account is visible to it (checked assigned Instagram accounts, Pages and known IDs). Make sure the account is added to the app and the token has instagram_basic. Nothing was saved.';
  const auth = find('auth');
  if (auth) return 'Meta rejected this token on graph.instagram.com and graph.facebook.com (invalid or expired' + (auth.error.code ? ', code ' + auth.error.code : '') + '). Generate a new token in Meta app › Instagram › API setup and paste it again. Nothing was saved.';
  const net = find('network');
  if (net) return 'Could not reach Meta to test the token (' + net.error.rawMessage + '). Nothing was saved — try again.';
  return 'Token test failed: ' + (f[0] ? f[0].error.message : 'unknown error') + '. Nothing was saved.';
}
async function debugFbToken(token) {
  // Best effort: expiry + granted permissions. input_token must be a query
  // parameter here; URLs are never logged.
  const r = await graphRequest('facebook', '/debug_token', { input_token: token }, token,
    { timeoutMs: IG_PROBE_TIMEOUT_MS, label: 'debug_token', noQueryFallback: true });
  const d = (r && r.data) || {};
  const exp = Number(d.expires_at);
  return {
    at: exp > 0 ? new Date(exp * 1000).toISOString() : null,
    source: d.expires_at === 0 || exp === 0 ? 'never' : (exp > 0 ? 'debug_token' : 'unknown'),
    scopes: Array.isArray(d.scopes) ? d.scopes.slice(0, 40).map((s) => clampStr(s, 80)) : null,
    type: d.type ? clampStr(d.type, 40) : null
  };
}
async function saveIgDirectToken(key, rawToken, source) {
  const def = igDef(key);
  if (!def) return { ok: false, message: 'Unknown Instagram account.' };
  const norm = normalizeIgToken(rawToken);
  if (norm.error) return { ok: false, message: norm.error };
  const token = norm.token;
  const knownIds = Array.from(new Set(db.accounts
    .filter((a) => a.platform === 'instagram' && lower(a.username) === def.key && a.oauth && a.oauth.igUserId)
    .map((a) => String(a.oauth.igUserId))));
  const probe = await probeIgToken(token, def.key, knownIds);
  if (!probe.ok) return { ok: false, message: probeFailureMessage(probe) };
  if (!probe.username || lower(probe.username) !== def.key) {
    const seen = Array.from(new Set((probe.candidates || []).filter(Boolean).map((x) => '@' + clampStr(x, 60))));
    return { ok: false, mismatch: true, message: 'Username mismatch: this token ' +
      (seen.length ? 'belongs to ' + seen.join(', ') : 'does not belong to any visible account') +
      ' on ' + HOST_LABEL[probe.host] + ', not @' + def.key + '. Nothing was saved.' };
  }
  if (!probe.igUserId) return { ok: false, message: 'Meta did not return the Instagram account ID. Nothing was saved.' };
  let expiry = { at: null, source: 'unknown', scopes: null, type: null };
  if (probe.host === 'facebook') { try { expiry = await debugFbToken(token); } catch (e) { /* stays unknown */ } }
  let acc = findIgDirectAccount(def.key) ||
    db.accounts.find((a) => a.platform === 'instagram' && a.oauth && String(a.oauth.igUserId || '') === probe.igUserId) || null;
  if (!acc) {
    acc = upsertAccount({ platform: 'instagram', username: probe.username, language: def.language,
      status: 'connected (Instagram API)', source: 'instagram-api' });
  }
  const prev = acc.oauth || {};
  const now = nowISO();
  acc.oauth = Object.assign({}, prev, { // additive: legacy OAuth fields are kept untouched
    igUserId: probe.igUserId,
    accessTokenEnc: encryptSecret(token),
    tokenHost: probe.host,
    tokenSource: source === 'env' ? 'env' : 'settings',
    tokenVia: probe.via || null,
    tokenSavedAt: now,
    tokenExpiresAt: expiry.at,
    tokenExpirySource: expiry.source,
    tokenScopes: expiry.scopes,
    tokenType: expiry.type,
    tokenLast4: token.slice(-4),
    tokenRefreshedAt: null, tokenRefreshCheckedAt: null, tokenRefreshError: null, tokenDisconnectedAt: null,
    envTokenHmac: source === 'env' ? tokenHmac(token) : (prev.envTokenHmac || null)
  });
  if (probe.pageId) acc.oauth.pageId = probe.pageId;
  const p = probe.profile || {};
  acc.username = probe.username;
  if (!acc.language || acc.language === 'other') acc.language = def.language;
  if (p.name) acc.displayName = clampStr(p.name, 200);
  if (safeUrl(p.profile_picture_url)) acc.profilePicture = safeUrl(p.profile_picture_url);
  if (!acc.profileUrl) acc.profileUrl = 'https://www.instagram.com/' + encodeURIComponent(probe.username) + '/';
  if (numOrNull(p.followers_count) !== null) recordFollowers(acc, p.followers_count, 'instagram-api');
  acc.status = 'connected (Instagram API)';
  acc.updatedAt = now;
  const ia = igState(acc);
  Object.assign(ia, { verifiedAt: now, verifiedUsername: probe.username, host: probe.host, reconnectNeeded: false,
    reconnectSince: null, lastError: null, lastErrorKind: null, lastErrorCode: null, rateLimitedUntil: null,
    mediaCount: numOrNull(p.media_count) });
  if (acc.lastError && /instagram api|token/i.test(acc.lastError)) acc.lastError = null;
  addEvent('instagram-api', 'Instagram token saved for @' + probe.username + ' — username verified on ' + HOST_LABEL[probe.host] +
    (source === 'env' ? ' (from environment)' : '') + '. Stored encrypted.', { status: 'ok', accountId: acc.id });
  saveDb();
  return { ok: true, acc: acc, host: probe.host, username: probe.username };
}
function disconnectIgDirect(acc) {
  // Deletes the pasted token only. Videos, snapshots and followers stay.
  // envTokenHmac is kept on purpose: the same IG_TOKEN_* value is not re-imported on the next boot.
  acc.oauth = Object.assign({}, acc.oauth || {}, { accessTokenEnc: null, tokenLast4: null, tokenExpiresAt: null,
    tokenExpirySource: null, tokenScopes: null, tokenRefreshError: null, tokenDisconnectedAt: nowISO() });
  const ia = igState(acc);
  Object.assign(ia, { reconnectNeeded: false, reconnectSince: null, lastError: null, lastErrorKind: null, rateLimitedUntil: null });
  if (/instagram api/i.test(String(acc.status))) acc.status = 'disconnected';
  addEvent('instagram-api', 'Instagram API token removed for ' + accountLabel(acc) + ' — history kept.', { status: 'ok', accountId: acc.id });
  saveDb();
}
function igRefreshDue(acc, now) {
  if (!isIgDirect(acc)) return false;
  const o = acc.oauth;
  if (o.tokenExpirySource === 'never') return false;
  if (igState(acc).reconnectNeeded) return false;
  const base = Date.parse(o.tokenRefreshedAt || o.tokenSavedAt || '') || 0;
  const sinceTry = now - (Date.parse(o.tokenRefreshCheckedAt || '') || 0);
  const exp = Date.parse(o.tokenExpiresAt || '');
  if (Number.isFinite(exp) && exp - now <= 14 * 864e5) return sinceTry >= IG_REFRESH_RETRY_MS;
  return now - base >= IG_REFRESH_EVERY_MS && sinceTry >= IG_REFRESH_EVERY_MS;
}
async function igVerifyToken(acc, token) {
  const o = acc.oauth;
  return o.tokenHost === 'instagram'
    ? graphRequest('instagram', '/me', { fields: 'user_id,username' }, token, { timeoutMs: IG_PROBE_TIMEOUT_MS, label: 'token check' })
    : graphRequest('facebook', '/' + encodeURIComponent(o.igUserId), { fields: 'id,username' }, token, { timeoutMs: IG_PROBE_TIMEOUT_MS, label: 'token check' });
}
// Weekly (scheduler) and on sync when the token is 7+ days old. Instagram
// Login tokens: ig_refresh_token. Facebook-host tokens: fb_exchange_token only
// when the Meta app secret is configured, otherwise a warning. Success replaces
// token + expiry in one assignment; failure never deletes the working token.
async function maybeRefreshIgToken(acc, reason, force) {
  if (!isIgDirect(acc)) return null;
  if (!force && !igRefreshDue(acc, Date.now())) return null;
  const o = acc.oauth;
  const token = decryptSecret(o.accessTokenEnc);
  if (!token) return null;
  o.tokenRefreshCheckedAt = nowISO();
  try {
    let r;
    if (o.tokenHost === 'instagram') {
      r = await graphRequest('instagram', '/refresh_access_token', { grant_type: 'ig_refresh_token' }, token,
        { unversioned: true, timeoutMs: IG_PROBE_TIMEOUT_MS, label: 'token refresh' });
    } else {
      const cfg = db.oauthConfig || {};
      const secret = decryptSecret(cfg.metaAppSecretEnc);
      if (!cfg.metaAppId || !secret) {
        o.tokenRefreshError = 'Automatic refresh for graph.facebook.com tokens needs the Meta app ID and secret (Settings › OAuth app credentials). ' +
          (o.tokenExpiresAt ? 'Regenerate before ' + fmtDate(o.tokenExpiresAt) + '.' : 'Expiry unknown — regenerate if Meta starts rejecting it.');
        saveDb();
        return null;
      }
      r = await graphRequest('facebook', '/oauth/access_token', { grant_type: 'fb_exchange_token', client_id: cfg.metaAppId,
        client_secret: secret, fb_exchange_token: token }, token, { noAuth: true, timeoutMs: IG_PROBE_TIMEOUT_MS, label: 'token refresh' });
    }
    const fresh = r && typeof r.access_token === 'string' ? r.access_token.trim() : '';
    if (fresh.length < 40 || !/^[A-Za-z0-9._-]+$/.test(fresh)) {
      throw graphError({ host: o.tokenHost, label: 'token refresh', message: 'no usable token in response', token: token });
    }
    const expiresIn = Number(r.expires_in);
    acc.oauth = Object.assign({}, o, {
      accessTokenEnc: encryptSecret(fresh), tokenLast4: fresh.slice(-4), tokenRefreshedAt: nowISO(),
      tokenExpiresAt: expiresIn > 0 ? new Date(Date.now() + expiresIn * 1000).toISOString() : (o.tokenExpiresAt || null),
      tokenExpirySource: expiresIn > 0 ? 'refresh' : (o.tokenExpirySource || 'unknown'),
      tokenRefreshCheckedAt: nowISO(), tokenRefreshError: null
    });
    addEvent('instagram-api', 'Token refreshed for ' + accountLabel(acc) +
      (expiresIn > 0 ? ' — valid until ' + fmtDate(acc.oauth.tokenExpiresAt) : ''), { status: 'ok', accountId: acc.id });
    saveDb();
    return { token: fresh };
  } catch (e) {
    let msg = 'Refresh failed: ' + igErrorMessage(e, 'refresh');
    if (e && e.kind === 'auth') {
      // A refused refresh is not proof the token is dead: verify first.
      try { await igVerifyToken(acc, token); msg = 'Refresh refused (' + clampStr(e.rawMessage, 160) + '), but the current token still works.'; }
      catch (v) { if (v && v.kind === 'auth') { markIgReconnect(acc, v); msg = igErrorMessage(v); } }
    }
    acc.oauth.tokenRefreshError = clampStr(msg, 400);
    saveDb();
    return null;
  }
}
async function fetchIgAccountInsights(call, igId) {
  const until = Math.floor(Date.now() / 1000), since = until - 28 * 86400;
  const base = { period: 'day', metric_type: 'total_value', since: since, until: until };
  const values = {}, errors = [];
  const parse = (r) => {
    for (const row of (r && r.data) || []) {
      if (!row || !IG_ACCOUNT_METRICS.includes(row.name)) continue;
      values[row.name] = row.total_value ? numOrNull(row.total_value.value) : null;
    }
  };
  const p = '/' + encodeURIComponent(igId || 'me') + '/insights';
  try { parse(await call(p, Object.assign({ metric: IG_ACCOUNT_METRICS.join(',') }, base), 'Account insights')); }
  catch (e) {
    if (['auth', 'permission', 'rate', 'network'].includes(e.kind)) throw e;
    // one unsupported metric fails the whole request: ask one by one
    for (const m of IG_ACCOUNT_METRICS) {
      await igDelay();
      try { parse(await call(p, Object.assign({ metric: m }, base), 'Account insights (' + m + ')')); }
      catch (e2) { if (['auth', 'permission', 'rate'].includes(e2.kind)) throw e2; errors.push(m + ': ' + clampStr(e2.rawMessage || e2.message, 80)); }
    }
  }
  const unavailable = IG_ACCOUNT_METRICS.filter((m) => values[m] === undefined || values[m] === null);
  const val = (m) => (values[m] === undefined ? null : values[m]);
  return {
    // METRIC_KEYS shape; impressions stays null (deprecated by Meta), never 0
    metrics: Object.assign(emptyMetrics(), { views: val('views'), reach: val('reach'), likes: val('likes'),
      comments: val('comments'), shares: val('shares'), saves: val('saves') }),
    accountsEngaged: val('accounts_engaged'), totalInteractions: val('total_interactions'),
    since: new Date(since * 1000).toISOString(), until: new Date(until * 1000).toISOString(),
    fetchedAt: nowISO(), unavailable: unavailable, note: errors.length ? clampStr(errors.join('; '), 300) : null, source: 'instagram-api'
  };
}
async function fetchIgMediaList(call, igId) {
  // First page (50 newest) always; further pages only while inside 90 days;
  // hard cap 200 media. Cursor-based so no Meta-built URL is ever followed.
  const fields = 'id,caption,media_type,media_product_type,permalink,thumbnail_url,media_url,timestamp,like_count,comments_count';
  const cutoff = Date.now() - IG_MEDIA_DAYS * 864e5;
  const out = [];
  let after = null;
  for (let page = 0; page < 10 && out.length < IG_MEDIA_MAX; page++) {
    const r = await call('/' + encodeURIComponent(igId || 'me') + '/media', Object.assign({ fields: fields, limit: 50 }, after ? { after: after } : {}), 'Instagram media');
    const items = Array.isArray(r && r.data) ? r.data : [];
    let crossed = false;
    for (const m of items) {
      if (!m || !m.id) continue;
      const t = Date.parse(m.timestamp || '');
      if (page > 0 && Number.isFinite(t) && t < cutoff) { crossed = true; break; }
      out.push(m);
      if (out.length >= IG_MEDIA_MAX) break;
    }
    const lastItem = items[items.length - 1];
    const lastT = lastItem ? Date.parse(lastItem.timestamp || '') : NaN;
    after = r && r.paging && r.paging.cursors && r.paging.cursors.after;
    if (crossed || !items.length || !after || !(r.paging && r.paging.next) || (Number.isFinite(lastT) && lastT < cutoff)) break;
    await igDelay();
  }
  return out;
}
function parseMediaInsights(r) {
  const metrics = {};
  let totalInteractions = null;
  for (const row of (r && r.data) || []) {
    if (!row || !row.name) continue;
    const raw = row.values && row.values[0] ? row.values[0].value : (row.total_value ? row.total_value.value : row.value);
    const val = numOrNull(raw);
    switch (row.name) {
      case 'views': metrics.views = val; break;
      case 'reach': metrics.reach = val; break;
      case 'likes': metrics.likes = val; break;
      case 'comments': metrics.comments = val; break;
      case 'shares': metrics.shares = val; break;
      case 'saved': metrics.saves = val; break;
      case 'total_interactions': totalInteractions = val; break;
      case 'ig_reels_avg_watch_time': metrics.avgWatchTimeSeconds = val === null ? null : val / 1000; break; // ms -> s
      case 'ig_reels_video_view_total_time': metrics.watchTimeSeconds = val === null ? null : val / 1000; break; // ms -> s
      default: break;
    }
  }
  for (const k of Object.keys(metrics)) if (metrics[k] === null) delete metrics[k]; // missing stays unknown
  return { metrics: metrics, totalInteractions: totalInteractions };
}
function findIgVideo(accId, mediaId, permalink) {
  const code = igShortcode(permalink);
  let byCode = null;
  for (const v of db.videos) {
    if (v.accountId !== accId) continue;
    if (v.igMediaId === mediaId || v.externalId === mediaId) return v;
    if (!byCode && code && igShortcode(v.publishedUrl) === code) byCode = v;
  }
  return byCode;
}
const PER_MEDIA_UNAVAILABLE_RE = /not enough viewers|posted before|converted to a business|before the (?:account|user)/i;
async function syncIgMedia(acc, list, call, opts) {
  const st = { total: list.length, processed: 0, upserted: 0, full: 0, reduced: 0, basic: 0, none: 0, stories: 0,
    permErrors: 0, insightsOk: 0, stoppedBy: null, stopError: null, permissionMissing: (opts && opts.permissionMissing) || null };
  const queue = list.slice();
  let fatal = null;
  async function processOne(m) {
    const product = String(m.media_product_type || '').toUpperCase(), type = String(m.media_type || '').toUpperCase();
    if (product === 'STORY') { st.stories++; return; } // stories: skipped gracefully
    const isReel = product === 'REELS' || (!product && type === 'VIDEO');
    const metrics = { likes: numOrNull(m.like_count), comments: numOrNull(m.comments_count) };
    let used = 'none', note = null, totalInteractions = null;
    if (!st.permissionMissing) {
      const sets = [isReel ? IG_MEDIA_METRICS_FULL.concat(IG_REELS_EXTRA) : IG_MEDIA_METRICS_FULL, IG_MEDIA_METRICS_REDUCED, IG_MEDIA_METRICS_BASIC];
      const names = ['full', 'reduced', 'basic'];
      for (let i = 0; i < sets.length; i++) {
        try {
          const parsed = parseMediaInsights(await call('/' + encodeURIComponent(m.id) + '/insights', { metric: sets[i].join(',') }, 'Media insights'));
          Object.assign(metrics, parsed.metrics);
          totalInteractions = parsed.totalInteractions;
          used = names[i]; st.insightsOk++; note = null;
          break;
        } catch (e) {
          if (e.kind === 'rate' || e.kind === 'auth') throw e;
          if (PER_MEDIA_UNAVAILABLE_RE.test(e.rawMessage || '')) { note = clampStr(e.rawMessage, 160); break; }
          if (e.kind === 'permission') {
            st.permErrors++;
            note = igErrorMessage(e, 'insights');
            if (st.permErrors >= 3 && st.insightsOk === 0) st.permissionMissing = missingPermission(e, 'insights');
            break;
          }
          if (e.kind === 'network') { note = 'network error while fetching insights'; break; }
          note = clampStr(e.rawMessage || e.message, 160); // unsupported metric: try the smaller set
        }
      }
    } else note = 'insights skipped: permission ' + st.permissionMissing + ' missing';
    st[used]++;
    const permalink = safeUrl(m.permalink);
    const existing = findIgVideo(acc.id, String(m.id), permalink);
    const caption = clampStr(String(m.caption || '').split('\n')[0].trim(), 500);
    const v = upsertVideo({
      externalId: existing && existing.externalId ? existing.externalId : String(m.id),
      accountId: acc.id, platform: 'instagram', language: acc.language,
      title: caption || (existing ? undefined : (isReel ? '(untitled reel)' : '(untitled post)')),
      publishedUrl: permalink, publishedAt: isoOrNull(m.timestamp),
      thumbnailUrl: safeUrl(m.thumbnail_url) || (type !== 'VIDEO' ? safeUrl(m.media_url) : null),
      source: 'instagram-api', publishingStatus: 'published', metrics: metrics
    }, 'instagram-api', existing);
    v.igMediaId = String(m.id);
    v.igMediaType = clampStr(type, 30) || null;
    v.igProductType = clampStr(product, 30) || null;
    v.igInsights = { set: used, totalInteractions: totalInteractions, note: note, fetchedAt: nowISO() };
    st.upserted++;
  }
  const worker = async () => {
    while (!st.stoppedBy && !fatal) {
      const m = queue.shift();
      if (!m) return;
      try { await processOne(m); }
      catch (e) {
        if (e && e.kind === 'rate') { st.stoppedBy = 'rate'; st.stopError = e; }
        else if (e && e.kind === 'auth') fatal = e;
        else { st.errors = (st.errors || 0) + 1; st.lastItemError = clampStr(scrubSecrets(e && e.message), 200); }
      }
      st.processed++;
      if (st.processed % 10 === 0) { syncStep('Instagram ' + accountLabel(acc) + ' · media ' + st.processed + '/' + st.total); saveDb(); }
      await igDelay();
    }
  };
  await Promise.all(Array.from({ length: Math.max(1, Math.min(IG_CONCURRENCY, queue.length)) }, worker));
  if (fatal) throw fatal;
  return st;
}
async function syncInstagramDirect(acc, opts) {
  const o = opts || {};
  const ia = igState(acc);
  ia.lastAttemptAt = nowISO();
  if (!o.ignoreBackoff && ia.rateLimitedUntil && Date.parse(ia.rateLimitedUntil) > Date.now()) {
    throw igSkipError('Meta rate-limit back-off until ' + fmtDate(ia.rateLimitedUntil) + ' — existing data kept.');
  }
  let token = decryptSecret(acc.oauth.accessTokenEnc);
  if (!token) throw igFail(acc, graphError({ host: acc.oauth.tokenHost, code: 190, message: 'stored token could not be decrypted (secret.txt changed?)' }), 'profile');
  if (acc.oauth.tokenExpiresAt && Date.parse(acc.oauth.tokenExpiresAt) <= Date.now()) {
    throw igFail(acc, graphError({ host: acc.oauth.tokenHost, code: 190, subcode: 463, message: 'token expired on ' + fmtDate(acc.oauth.tokenExpiresAt) }), 'profile');
  }
  syncStep('Instagram ' + accountLabel(acc) + ' · token check');
  const refreshed = await maybeRefreshIgToken(acc, 'sync');
  if (refreshed && refreshed.token) token = refreshed.token;
  if (igState(acc).reconnectNeeded && !o.manual) throw igSkipError('reconnect needed — paste a new token in Settings.');
  const host = acc.oauth.tokenHost, igId = String(acc.oauth.igUserId || '');
  let useMe = false; // graph.instagram.com: fall back to /me/... if the IG ID node is refused
  const call = async (p, params, label) => {
    const prefix = '/' + encodeURIComponent(igId) + '/';
    const path2 = useMe && p.startsWith(prefix) ? '/me/' + p.slice(prefix.length) : p;
    try { return await graphRequest(host, path2, params, token, { timeoutMs: IG_SYNC_TIMEOUT_MS, label: label }); }
    catch (e) {
      if (host === 'instagram' && !useMe && igId && p.startsWith(prefix) && e.kind === 'invalid' &&
          (e.subcode === 33 || /does not exist|unsupported get request|nonexisting/i.test(e.rawMessage || ''))) {
        useMe = true;
        return graphRequest(host, '/me/' + p.slice(prefix.length), params, token, { timeoutMs: IG_SYNC_TIMEOUT_MS, label: label });
      }
      throw e;
    }
  };
  const warnings = [];
  // 1. profile -> followers snapshot
  syncStep('Instagram ' + accountLabel(acc) + ' · profile');
  let prof;
  try {
    prof = firstNode(host === 'instagram'
      ? await call('/me', { fields: 'user_id,username,name,profile_picture_url,followers_count,media_count' }, 'Instagram profile')
      : await call('/' + encodeURIComponent(igId), { fields: 'id,username,name,profile_picture_url,followers_count,media_count' }, 'Instagram profile'));
  } catch (e) { throw igFail(acc, e, 'profile'); }
  if (prof.username && lower(prof.username) !== lower(acc.username)) warnings.push('Meta now reports this account as @' + clampStr(prof.username, 60) + '.');
  else if (prof.username) acc.username = String(prof.username);
  if (prof.name) acc.displayName = clampStr(prof.name, 200);
  if (safeUrl(prof.profile_picture_url)) acc.profilePicture = safeUrl(prof.profile_picture_url);
  if (numOrNull(prof.followers_count) !== null) recordFollowers(acc, prof.followers_count, 'instagram-api');
  ia.mediaCount = numOrNull(prof.media_count);
  ia.reconnectNeeded = false; ia.reconnectSince = null;
  saveDb();
  // 2. account insights, last 28 days (kept apart from lifetime per-video sums)
  syncStep('Instagram ' + accountLabel(acc) + ' · account insights');
  let insightsPermissionMissing = null;
  try {
    const ins = await fetchIgAccountInsights(call, igId);
    acc.metaInsights28d = ins;
    if (ins.unavailable.length === IG_ACCOUNT_METRICS.length) warnings.push('Account insights returned no data (Meta may lag up to 48h).');
    else if (ins.unavailable.length) warnings.push('Account insights unavailable: ' + ins.unavailable.join(', ') + '.');
  } catch (e) {
    if (e.kind === 'auth' || e.kind === 'rate') throw igFail(acc, e, 'insights');
    if (e.kind === 'permission') insightsPermissionMissing = missingPermission(e, 'insights');
    warnings.push('Account insights: ' + igErrorMessage(e, 'insights'));
  }
  // 3. media list
  syncStep('Instagram ' + accountLabel(acc) + ' · media list');
  let media;
  try { media = await fetchIgMediaList(call, igId); }
  catch (e) { throw igFail(acc, e, 'media'); }
  // 4. per-media insights (concurrency 4, stops on rate limit, keeps rows)
  let st;
  try { st = await syncIgMedia(acc, media, call, { permissionMissing: insightsPermissionMissing }); }
  catch (e) { throw igFail(acc, e, 'insights'); }
  if (st.permissionMissing) warnings.push('Media insights skipped — permission ' + st.permissionMissing + ' missing.');
  const at = nowISO();
  acc.lastSyncAt = at; acc.lastError = null;
  acc.status = 'connected (Instagram API)';
  Object.assign(ia, { lastSuccessAt: at, reconnectNeeded: false, lastErrorKind: null, lastErrorCode: null, lastError: null,
    lastResult: igResultLine(st), warnings: warnings.slice(0, 6) });
  if (st.stoppedBy === 'rate') {
    ia.rateLimitedUntil = new Date(Date.now() + igBackoffMs(st.stopError)).toISOString();
    ia.lastError = 'Meta rate limit after ' + st.upserted + '/' + st.total + ' media — synced rows kept; backing off until ' + fmtDate(ia.rateLimitedUntil) + '.';
    ia.lastErrorKind = 'rate'; ia.lastErrorAt = at;
  } else ia.rateLimitedUntil = null;
  saveDb();
  return { videos: st.upserted, media: st, warnings: warnings, rateLimited: st.stoppedBy === 'rate' };
}
function igResultLine(st) {
  if (!st) return '';
  const parts = [st.upserted + ' media'];
  const ins = [];
  if (st.full) ins.push(st.full + ' full');
  if (st.reduced) ins.push(st.reduced + ' reduced');
  if (st.basic) ins.push(st.basic + ' basic');
  if (st.none) ins.push(st.none + ' none');
  if (ins.length) parts.push('insights ' + ins.join(', '));
  if (st.stories) parts.push(st.stories + ' stories skipped');
  if (st.stoppedBy === 'rate') parts.push('stopped by Meta rate limit after ' + st.upserted + '/' + st.total + ' (rows kept)');
  return parts.join(' · ');
}
async function syncInstagramAccount(acc, opts) {
  return isIgDirect(acc) ? syncInstagramDirect(acc, opts) : syncInstagramLegacy(acc);
}
// Optional env alternative (secondary to Settings): IG_TOKEN_<HANDLE> is read
// once at boot, removed from process.env, and goes through the same probe +
// username match + encrypt path. A token saved in Settings always wins; an env
// token already imported (HMAC fingerprint) is not re-imported after refresh.
const igEnvQueue = IG_DIRECT_ACCOUNTS.map((d) => {
  const name = 'IG_TOKEN_' + d.key.toUpperCase();
  const raw = process.env[name];
  if (raw) delete process.env[name];
  return raw ? { def: d, name: name, raw: raw } : null;
}).filter(Boolean);
async function importIgEnvTokens() {
  while (igEnvQueue.length) {
    const item = igEnvQueue.shift();
    const norm = normalizeIgToken(item.raw);
    item.raw = null;
    if (norm.error) { console.warn('[analytics] ' + item.name + ' ignored: ' + norm.error); continue; }
    const acc = findIgDirectAccount(item.def.key);
    if (acc && acc.oauth && acc.oauth.envTokenHmac && acc.oauth.envTokenHmac === tokenHmac(norm.token)) continue;
    if (acc && isIgDirect(acc) && acc.oauth.tokenSource !== 'env') {
      console.warn('[analytics] ' + item.name + ' ignored: a token saved in Settings takes precedence.'); continue;
    }
    try {
      const r = await saveIgDirectToken(item.def.key, norm.token, 'env');
      console.log('[analytics] ' + item.name + ': ' + (r.ok ? 'verified @' + r.username + ' on ' + HOST_LABEL[r.host] + ', stored encrypted.' : 'not saved — ' + r.message));
    } catch (e) { console.warn('[analytics] ' + item.name + ' import failed: ' + scrubSecrets(e && e.message, [norm.token])); }
  }
}
if (igEnvQueue.length && !dbError) { const t = setTimeout(() => { importIgEnvTokens().catch(() => {}); }, 2000); if (t.unref) t.unref(); }

// ---------------------------------------------------------------- sync orchestration
const syncState = { running: false, label: null, startedAt: null, step: null, finishedAt: null };
function beginSync(label) {
  syncInProgress = true;
  Object.assign(syncState, { running: true, label: label, startedAt: nowISO(), step: 'starting', finishedAt: null });
}
function endSync() {
  syncInProgress = false;
  Object.assign(syncState, { running: false, step: null, finishedAt: nowISO() });
}
function syncStep(s) { if (syncState.running) syncState.step = clampStr(s, 140); }
const BACKGROUND = Symbol('background');
const SYNC_WAIT_MS = Math.max(0, Number(process.env.ANALYTICS_SYNC_WAIT_MS == null ? 25000 : process.env.ANALYTICS_SYNC_WAIT_MS));
async function awaitOrBackground(promise, ms) {
  let timer;
  const timeout = new Promise((resolve) => { timer = setTimeout(() => resolve(BACKGROUND), ms); if (timer.unref) timer.unref(); });
  try { return await Promise.race([promise, timeout]); } finally { clearTimeout(timer); }
}
// Refresh All: Zernio connections, then per account YouTube OAuth, Instagram
// direct-token (isolated: one bad token never blocks the others) and legacy
// Meta OAuth. One summary line per account.
async function syncAll(opts) {
  if (syncInProgress) return { skipped: true, message: 'A sync is already running.' };
  beginSync((opts && opts.label) || 'Refresh all');
  const summary = [];
  try {
    for (const conn of db.zernioConnections) {
      syncStep('Zernio · ' + conn.label);
      try { const r = await syncZernioConnection(conn); summary.push(conn.label + ': ' + r.accounts + ' accounts, ' + r.videos + ' videos'); }
      catch (e) { conn.lastError = clampStr(e.message, 500); summary.push(conn.label + ': FAILED — ' + e.message); saveDb(); }
    }
    for (const acc of db.accounts.slice()) {
      if (acc.oauth && acc.oauth.channelId && acc.oauth.refreshTokenEnc) {
        syncStep('YouTube · ' + accountLabel(acc));
        try { const r = await syncYouTubeAccount(acc); summary.push(accountLabel(acc) + ': ' + r.videos + ' videos'); }
        catch (e) { acc.lastError = clampStr(e.message, 500); summary.push(accountLabel(acc) + ': FAILED — ' + e.message); saveDb(); }
      } else if (isIgDirect(acc)) {
        syncStep('Instagram · ' + accountLabel(acc));
        if (igState(acc).reconnectNeeded) { summary.push(accountLabel(acc) + ': reconnect needed — skipped (paste a new token in Settings)'); continue; }
        try { const r = await syncInstagramDirect(acc); summary.push(accountLabel(acc) + ': ' + igResultLine(r.media)); }
        catch (e) {
          if (e.igSkip) summary.push(accountLabel(acc) + ': skipped — ' + e.message);
          else { if (!e.handled) { acc.lastError = clampStr(scrubSecrets(e.message), 500); saveDb(); } summary.push(accountLabel(acc) + ': FAILED — ' + clampStr(scrubSecrets(e.message), 300)); }
        }
      } else if (acc.oauth && acc.oauth.igUserId && (acc.oauth.pageTokenEnc || acc.oauth.accessTokenEnc)) {
        syncStep('Instagram (Meta OAuth) · ' + accountLabel(acc));
        try { const r = await syncInstagramLegacy(acc); summary.push(accountLabel(acc) + ': ' + r.videos + ' videos'); }
        catch (e) { acc.lastError = clampStr(scrubSecrets(e.message), 500); summary.push(accountLabel(acc) + ': FAILED — ' + scrubSecrets(e.message)); saveDb(); }
      }
    }
    db.settings.lastGlobalSyncAt = nowISO();
    db.settings.lastGlobalSyncSummary = clampStr(summary.join('; '), 2000);
    addEvent('sync', 'Global sync finished. ' + (summary.join('; ') || 'Nothing connected yet — add a Zernio key or connect an account in Settings.'),
      { status: summary.some((s) => s.includes('FAILED')) ? 'warning' : 'ok' });
    saveDb();
    return { skipped: false, summary: summary };
  } finally { endSync(); }
}
async function runIgRefreshChecks() {
  for (const acc of db.accounts) {
    if (syncInProgress) return;
    if (isIgDirect(acc) && igRefreshDue(acc, Date.now())) {
      try { await maybeRefreshIgToken(acc, 'scheduler'); } catch (e) { /* recorded on the account */ }
    }
  }
}
let igRefreshRunning = false;
// scheduler: check every 15 minutes
const scheduler = setInterval(() => {
  try {
    if (dbError || syncInProgress) return;
    if (!igRefreshRunning && db.accounts.some((a) => isIgDirect(a) && igRefreshDue(a, Date.now()))) {
      igRefreshRunning = true;
      runIgRefreshChecks().catch(() => {}).finally(() => { igRefreshRunning = false; });
    }
    const hours = Number(db.settings.syncIntervalHours || 6);
    if (!hours || hours <= 0) return;
    const last = db.settings.lastGlobalSyncAt ? new Date(db.settings.lastGlobalSyncAt).getTime() : 0;
    const hasSources = db.zernioConnections.length > 0 ||
      db.accounts.some((a) => a.oauth && (a.oauth.refreshTokenEnc || a.oauth.pageTokenEnc || a.oauth.accessTokenEnc));
    if (hasSources && !igRefreshRunning && Date.now() - last >= hours * 3600e3) {
      syncAll({ label: 'Scheduled sync' }).catch((e) => console.error('[analytics] scheduled sync failed:', scrubSecrets(e && e.message)));
    }
  } catch (e) { /* scheduler must never crash the app */ }
}, 15 * 60 * 1000);
if (scheduler.unref) scheduler.unref();

// ---------------------------------------------------------------- series from snapshots
// Source preference when one video has snapshots from several sources: the
// most direct source wins for a given day, so gains are never double counted.
const SOURCE_RANK = ['instagram-api', 'meta-oauth', 'google-oauth', 'zernio', 'agent-push'];
function srcRank(s) { const i = SOURCE_RANK.indexOf(s); return i < 0 ? SOURCE_RANK.length : i; }
// Followers per IST day: last known value, carried forward per account. A day
// is only plotted once every tracked account has data (no fake jumps).
function followerSeries(accounts, days) {
  const keys = lastIstDays(days);
  const ends = keys.map((k) => istDayStartMs(k) + 864e5);
  const ids = new Set(accounts.map((a) => a.id));
  const per = new Map();
  for (const s of db.followerSnapshots) {
    if (!s || !ids.has(s.accountId) || s.followers === null || s.followers === undefined) continue;
    const t = Date.parse(s.at), n = Number(s.followers);
    if (!Number.isFinite(t) || !Number.isFinite(n)) continue;
    let l = per.get(s.accountId);
    if (!l) { l = []; per.set(s.accountId, l); }
    l.push([t, n]);
  }
  if (!per.size) return keys.map((k) => ({ day: k, value: null }));
  const daily = [];
  for (const l of per.values()) {
    l.sort((a, b) => a[0] - b[0]);
    const vals = [];
    let j = 0, cur = null;
    for (const e of ends) { while (j < l.length && l[j][0] < e) { cur = l[j][1]; j++; } vals.push(cur); }
    daily.push(vals);
  }
  return keys.map((k, i) => {
    let sum = 0;
    for (const vals of daily) { if (vals[i] === null) return { day: k, value: null }; sum += vals[i]; }
    return { day: k, value: sum };
  });
}
// Views gained per IST day = last snapshot of the day minus last snapshot of
// the previous day, per video and source (both must exist). Days without two
// real snapshots stay null; nothing is interpolated.
function viewsGainedSeries(vids, days) {
  const keys = lastIstDays(days + 1);
  const keyIdx = new Map(keys.map((k, i) => [k, i]));
  const idx = snapshotIndex();
  const totals = new Array(keys.length).fill(null);
  for (const v of vids) {
    const snaps = idx.get(v.id);
    if (!snaps || snaps.length < 2) continue;
    const bySrc = new Map();
    for (const s of snaps) {
      const val = s.metrics && s.metrics.views;
      if (val === null || val === undefined || !Number.isFinite(Number(val))) continue;
      const i = keyIdx.get(istDayKey(Date.parse(s.at)));
      if (i === undefined) continue;
      let arr = bySrc.get(s.source);
      if (!arr) { arr = new Array(keys.length).fill(undefined); bySrc.set(s.source, arr); }
      arr[i] = Number(val); // sorted ascending: last of the day wins
    }
    if (!bySrc.size) continue;
    const srcs = Array.from(bySrc.keys()).sort((a, b) => srcRank(a) - srcRank(b));
    for (let i = 1; i < keys.length; i++) {
      for (const name of srcs) {
        const arr = bySrc.get(name);
        if (arr[i] !== undefined && arr[i - 1] !== undefined) { totals[i] = (totals[i] || 0) + (arr[i] - arr[i - 1]); break; }
      }
    }
  }
  return keys.slice(1).map((k, i) => ({ day: k, value: totals[i + 1] }));
}
function publishedSeries(vids, days) {
  const keys = lastIstDays(days);
  const counts = new Map(keys.map((k) => [k, 0]));
  for (const v of vids) {
    const t = Date.parse(v.publishedAt || '');
    if (!Number.isFinite(t)) continue;
    const k = istDayKey(t);
    if (counts.has(k)) counts.set(k, counts.get(k) + 1);
  }
  return keys.map((k) => ({ day: k, value: counts.get(k) })); // a real count: 0 = nothing published
}
function videoViewSeries(v, maxPoints) {
  const snaps = (snapshotIndex().get(v.id) || []).filter((s) => s.metrics && s.metrics.views !== null && s.metrics.views !== undefined);
  if (!snaps.length) return [];
  const best = Math.min.apply(null, snaps.map((s) => srcRank(s.source)));
  let pts = snaps.filter((s) => srcRank(s.source) === best).map((s) => ({ at: s.at, value: Number(s.metrics.views) }));
  const n = maxPoints || 24;
  if (pts.length > n) { const step = (pts.length - 1) / (n - 1); pts = Array.from({ length: n }, (_, i) => pts[Math.round(i * step)]); }
  return pts;
}
// Age-matched views: the snapshot closest to 24h / 72h / 7d after publishing,
// only inside a tolerance window (18–36h, 60–96h, 6–9d). Outside: null.
const AGE_MARKS = [
  { key: '24h', ms: 24 * 3600e3, lo: 18 * 3600e3, hi: 36 * 3600e3 },
  { key: '72h', ms: 72 * 3600e3, lo: 60 * 3600e3, hi: 96 * 3600e3 },
  { key: '7d', ms: 7 * 864e5, lo: 6 * 864e5, hi: 9 * 864e5 }
];
function ageMatchedViews(v) {
  const pub = Date.parse(v.publishedAt || '');
  const snaps = snapshotIndex().get(v.id) || [];
  const out = {};
  for (const mk of AGE_MARKS) {
    let best = null;
    if (Number.isFinite(pub)) {
      for (const s of snaps) {
        const val = s.metrics && s.metrics.views;
        if (val === null || val === undefined || !Number.isFinite(Number(val))) continue;
        const age = Date.parse(s.at) - pub;
        if (age < mk.lo || age > mk.hi) continue;
        const c = { value: Number(val), age: age, d: Math.abs(age - mk.ms), r: srcRank(s.source), source: s.source };
        if (!best || c.r < best.r || (c.r === best.r && c.d < best.d)) best = c;
      }
    }
    out[mk.key] = best;
  }
  return out;
}
function median(list) {
  const a = list.filter((x) => Number.isFinite(x)).sort((x, y) => x - y);
  if (!a.length) return null;
  const m = Math.floor(a.length / 2);
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
}
function deltaChip(value, base) {
  if (value === null || value === undefined || base === null || base === undefined || !base) return '';
  const pct = (value - base) / base * 100;
  const cls = pct >= 5 ? 'up' : pct <= -5 ? 'down' : 'flat';
  return '<span class="chip ' + cls + '" title="vs channel median at the same age">' + (pct > 0 ? '+' : pct < 0 ? '−' : '±') + Math.abs(pct).toFixed(0) + '%</span>';
}

// ---------------------------------------------------------------- pages
function filterForm(req, q, opts) {
  const o = opts || {};
  const rangeOpts = [['7', 'Last 7 days'], ['30', 'Last 30 days'], ['90', 'Last 90 days'], ['365', 'Last 365 days'], ['all', 'All time']];
  const sel = (name, options, current) => '<select id="filter-' + name + '" name="' + name + '">' + options.map((op) =>
    '<option value="' + esc(op[0]) + '"' + (String(current || '') === String(op[0]) ? ' selected' : '') + '>' + esc(op[1]) + '</option>').join('') + '</select>';
  const hidden = Object.entries(o.hidden || {}).map(([k, v]) => '<input type="hidden" name="' + esc(k) + '" value="' + esc(v) + '">').join('');
  return '<form class="filters" method="get" action="' + u(req, o.action || '/') + '">' + hidden +
    '<div><label for="filter-range">Published in</label>' + sel('range', rangeOpts, q.range || '30') + '</div>' +
    '<div><label for="filter-language">Language</label>' + sel('language', [['all', 'All'], ['english', 'English'], ['hindi', 'Hindi'], ['other', 'Other']], q.language || 'all') + '</div>' +
    (o.allAccounts ? '' : '<div><label for="filter-account">Account</label>' + sel('account', [['all', 'All accounts']].concat(db.accounts.map((a) => [a.id, accountLabel(a)])), q.account || 'all') + '</div>') +
    (o.search ? '<div class="filter-search"><label for="filter-search">Search</label><input id="filter-search" type="search" name="search" value="' + esc(q.search || '') + '" placeholder="Title or content ID"></div>' : '') +
    '<div class="filter-actions"><button type="submit">' + icon('filter') + ' Apply</button><a class="btn ghost" href="' + u(req, o.action || '/') + (o.hidden && o.hidden.view ? '?view=' + encodeURIComponent(o.hidden.view) : '') + '">Reset</a></div></form>' +
    '<p class="filter-note">The date range filters by publish date. Metrics are lifetime totals, not daily audience activity.</p>';
}
function kpi(label, value, sub, symbol) { // kept for compatibility; renders the new tile
  return kpiTile({ label: label, value: value, sub: sub, icon: symbol });
}
function platformBadge(platform) {
  const name = String(platform || 'unknown').toLowerCase();
  const known = name === 'youtube' || name === 'instagram';
  return '<span class="platform ' + (known ? name : '') + '">' + icon(known ? name : 'videos') + '<span>' + esc(platform || 'unknown') + '</span></span>';
}
function thumbHtml(v, cls) {
  const ph = '<span class="thumb-placeholder' + (cls ? ' ' + cls : '') + '"' + (v.thumbnailUrl ? ' hidden' : '') + ' aria-hidden="true"></span>';
  return (v.thumbnailUrl ? '<img class="thumb' + (cls ? ' ' + cls : '') + '" src="' + esc(v.thumbnailUrl) + '" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.hidden=true;this.nextElementSibling.removeAttribute(\'hidden\')">' : '') + ph;
}
function metricCell(val, formatted) { // title only where the number is abbreviated (1.2K → 1,234)
  const na = val === null || val === undefined;
  const title = !na && /[KMB]$/.test(String(formatted)) ? ' title="' + esc(fmtFull(val)) + '"' : '';
  return '<td class="metric-cell num' + (na ? ' na' : '') + '" data-kind="number" data-sort-value="' + esc(na ? '' : val) + '"' + title + '>' + esc(formatted) + '</td>';
}
function videoRow(req, v) {
  const acc = findAccountById(v.accountId);
  const m = v.metrics || {};
  return '<tr><td data-sort-value="' + esc(v.title || '') + '"><div class="video-info">' + thumbHtml(v) +
    '<div class="video-text"><a class="video-title" href="' + u(req, '/videos/' + v.id) + '">' + esc(v.title || '(untitled)') + '</a><div class="small">' + platformBadge(v.platform) + ' · ' + esc(acc ? accountLabel(acc) : 'unknown') + '<br>' + esc(fmtDate(v.publishedAt)) + '</div></div></div></td>' +
    '<td data-sort-value="' + esc(v.language || '') + '">' + langTag(v.language) + '</td>' +
    metricCell(m.views, fmtNum(m.views)) + metricCell(m.reach, fmtNum(m.reach)) + metricCell(m.likes, fmtNum(m.likes)) + metricCell(m.comments, fmtNum(m.comments)) +
    metricCell(m.shares, fmtNum(m.shares)) + metricCell(m.saves, fmtNum(m.saves)) + metricCell(m.engagementRate, fmtPct(m.engagementRate)) + '</tr>';
}
function videoTable(req, vids) {
  if (!vids.length) return '<div class="empty">' + icon('inbox') + '<strong>No videos to show</strong>Sync connected accounts or let a Muse agent report analytics.<br><a class="btn ghost" href="' + u(req, '/settings') + '">Manage connections</a></div>';
  return '<div class="table-shell" data-video-table><div class="tblwrap video-table"><table><thead><tr>' +
    ['Video', 'Language', 'Views', 'Reach', 'Likes', 'Comments', 'Shares', 'Saves', 'Eng.'].map((t) => '<th scope="col" data-sort>' + t + '</th>').join('') +
    '</tr></thead><tbody>' + vids.map((v) => videoRow(req, v)).join('') + '</tbody></table></div></div>';
}
function bucketSeries(vids, range) {
  const days = { '7': 7, '30': 30, '90': 90, '365': 365 }[range] || 30;
  const now = new Date();
  const dates = vids.filter(v=>v.publishedAt).map(v=>new Date(v.publishedAt)).filter(d=>Number.isFinite(d.getTime()));
  let start = new Date(now.getTime()-days*864e5);
  if(range==='all' && dates.length)start=new Date(Math.min(now.getTime(),...dates.map(d=>d.getTime())));
  const span=(now-start)/864e5;
  const mode=span<=31?'day':span<=120?'week':'month';
  const shift=(d)=>new Date(d.getTime()+IST_OFFSET_MS); // bucket by IST calendar
  const floor=d=>{
    d=shift(new Date(d)); d.setUTCHours(0,0,0,0);
    if(mode==='week')d.setUTCDate(d.getUTCDate()-((d.getUTCDay()+6)%7));
    if(mode==='month')d.setUTCDate(1);
    return d;
  };
  const keyOf=d=>floor(d).toISOString().slice(0,mode==='month'?7:10);
  const buckets=new Map();
  const label=k=>mode==='month'?k.slice(2):k.slice(5);
  for(let d=floor(start),limit=0;d.getTime()-IST_OFFSET_MS<=now.getTime() && limit<2400;limit++){
    const k=d.toISOString().slice(0,mode==='month'?7:10);buckets.set(k,{label:label(k),published:0,views:null});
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
function insightsTable(req, accounts, opts) {
  const o = opts || {};
  const rows = accounts.filter((a) => a.metaInsights28d && a.metaInsights28d.metrics);
  if (!rows.length) return o.emptyHtml || '';
  const c = (v) => '<td class="num" data-kind="number">' + esc(fmtNum(v)) + '</td>';
  return '<section class="band" aria-labelledby="ins28-' + (o.id || 'x') + '"><div class="band-head"><div><h2 id="ins28-' + (o.id || 'x') + '">Instagram · last 28 days</h2>' +
    '<p class="small">Meta account insights — period totals, may lag 48h. Kept separate from lifetime per-video sums.</p></div></div>' +
    '<div class="tblwrap"><table><thead><tr><th scope="col">Account</th><th scope="col">Views</th><th scope="col">Reach</th><th scope="col">Accounts engaged</th><th scope="col">Interactions</th>' +
    '<th scope="col">Likes</th><th scope="col">Comments</th><th scope="col">Shares</th><th scope="col">Saves</th><th scope="col">Updated</th></tr></thead><tbody>' +
    rows.map((a) => {
      const i = a.metaInsights28d, m = i.metrics;
      return '<tr><td><span class="acct-cell">' + (brandOfAccount(a) ? '<span class="dot brand b-' + brandOfAccount(a) + '" aria-hidden="true"></span>' : '') + '<b>' + esc(accountLabel(a)) + '</b></span></td>' +
        c(m.views) + c(m.reach) + c(i.accountsEngaged) + c(i.totalInteractions) + c(m.likes) + c(m.comments) + c(m.shares) + c(m.saves) +
        '<td class="small" title="' + esc(fmtDate(i.since) + ' → ' + fmtDate(i.until)) + '">' + esc(fmtRelative(i.fetchedAt)) + '</td></tr>';
    }).join('') + '</tbody></table></div><p class="small">Impressions are not shown: Meta deprecated them. Missing values are “—”, never 0.</p></section>';
}
function pageOverview(req, sess, q) {
  const vids = filterVideos(q), agg = aggregate(vids);
  const accs = db.accounts.filter((a) => (!q.language || q.language === 'all' || a.language === q.language) && (!q.account || q.account === 'all' || a.id === q.account));
  const followersVals = accs.map((a) => a.followers).filter((x) => x !== null && x !== undefined);
  const followers = followersVals.length ? followersVals.reduce((a, b) => a + Number(b), 0) : null;
  const connected = accs.filter((a) => String(a.status).startsWith('connected')).length;
  const en = aggregate(vids.filter((v) => v.language === 'english')), hi = aggregate(vids.filter((v) => v.language === 'hindi'));
  const series = bucketSeries(vids, q.range || '30');
  const maxLang = Math.max(1, en.views || 0, hi.views || 0);
  const gained = viewsGainedSeries(vids, 30), fser = followerSeries(accs, 30), pub = publishedSeries(vids, 30);
  const gainedKnown = gained.filter((p) => p.value !== null);
  const languageRow = (label, a, cls) => '<div class="lang-overview-row"><div><span class="tag ' + cls + '">' + label + '</span><div class="small">' + a.videos + ' video' + (a.videos === 1 ? '' : 's') + '</div></div>' +
    '<div class="lang-num"><strong class="num">' + fmtNum(a.views) + '</strong><div class="small">views</div></div><div class="track ' + (cls === 'hi' ? 'hindi' : '') + '">' +
    (a.views !== null ? '<span style="width:' + Math.min(100, Math.max(0, a.views / maxLang * 100)) + '%"></span>' : '') + '</div></div>';
  let html = '';
  if (!db.accounts.length || (!db.zernioConnections.length && !db.videos.length && !db.accounts.some(isIgDirect))) {
    html += '<div class="notice warn onboarding"><div><strong class="onboard-title">Connect your first data source</strong>Paste an Instagram API token in Settings, add a Zernio connection, or let your Muse agent push analytics. No sample numbers are shown.</div><a class="btn" href="' + u(req, '/settings#instagram-api') + '">Open Settings ' + icon('arrow') + '</a></div>';
  }
  html += filterForm(req, q, {});
  html += '<div class="kpi-grid">' +
    kpiTile({ big: true, label: 'Total views', value: fmtNum(agg.views), sub: agg.views === null ? 'Unavailable from sources' : fmtFull(agg.views) + ' lifetime', icon: 'eye',
      spark: sparkBars(gained, { label: 'Views gained per day, last 30 days', emptyText: 'Daily gains after 2+ days of syncs' }) +
        (gainedKnown.length ? '<span class="spark-cap">Gained per day · tracked videos</span>' : '') }) +
    kpiTile({ big: true, label: 'Followers', value: fmtNum(followers), sub: followers === null ? 'Unavailable' : accs.length + ' account' + (accs.length === 1 ? '' : 's') + ' · current', icon: 'accounts',
      spark: sparkline(fser, { label: 'Followers, last 30 days', span: '30 days' }) }) +
    kpiTile({ big: true, label: 'Reach', value: fmtNum(agg.reach), sub: 'Sum of per-video reach — not unique audience', icon: 'reach' }) +
    kpiTile({ big: true, label: 'Published videos', value: fmtNum(agg.videos), sub: connected + ' connected account' + (connected === 1 ? '' : 's'), icon: 'videos',
      spark: sparkBars(pub, { label: 'Videos published per day, last 30 days' }) }) + '</div>' +
    '<details class="metric-detail"><summary><span>More performance metrics</span>' + icon('chevron') + '</summary><div class="grid">' +
    kpi('Impressions', fmtNum(agg.impressions), agg.impressions === null ? 'Deprecated by Meta / unavailable' : '') + kpi('Likes', fmtNum(agg.likes)) + kpi('Comments', fmtNum(agg.comments)) +
    kpi('Shares', fmtNum(agg.shares)) + kpi('Saves', fmtNum(agg.saves)) +
    kpi('Engagement rate', fmtPct(agg.engagementRate), 'Average / derived where available') +
    kpi('Watch time', fmtDur(agg.watchTimeSeconds)) + kpi('Avg view duration', fmtDur(agg.avgWatchTimeSeconds)) +
    kpi('Revenue', agg.revenue === null ? '—' : fmtFull(agg.revenue), agg.revenue === null ? 'Unavailable' : '') + '</div></details>';
  const groups = channelGroups();
  if (groups.length) {
    html += '<div class="section-head"><div><h2>Channels</h2><p class="small">Lifetime totals per brand. Open a channel for full stats.</p></div><a href="' + u(req, '/compare') + '">Compare channels ' + icon('arrow') + '</a></div>' +
      '<div class="channel-strip">' + groups.map((ch) => channelMini(req, ch)).join('') + '</div>';
  }
  html += insightsTable(req, accs.filter(isIgDirect), { id: 'ov' });
  html += '<div class="chart-grid"><div class="card chart-card"><div class="chart-header"><div><h3>Content performance</h3><p class="small">By ' + esc(series.mode) + ' of publication (IST)</p></div>' +
    '<div class="chart-tabs" role="tablist" aria-label="Chart metric" data-chart-tabs><button id="chart-tab-views" role="tab" aria-controls="chart-views" aria-selected="true" type="button">Views</button><button id="chart-tab-publishing" role="tab" aria-controls="chart-publishing" aria-selected="false" tabindex="-1" type="button">Publishing</button></div></div>' +
    '<div class="chart-panel" id="chart-views" role="tabpanel" aria-labelledby="chart-tab-views">' +
    barChart(series.rows.map((r) => ({ label: r.label, value: r.views })), { title: 'Lifetime views by publication date' }) +
    '<div class="chart-legend"><span class="legend-dot"></span>Lifetime views of videos published in each period</div></div>' +
    '<div class="chart-panel" id="chart-publishing" role="tabpanel" aria-labelledby="chart-tab-publishing" hidden>' +
    barChart(series.rows.map((r) => ({ label: r.label, value: r.published })), { title: 'Published videos by date', secondary: true }) +
    '<div class="chart-legend"><span class="legend-dot mint"></span>Videos published</div></div></div>' +
    '<div class="card lang-summary"><div class="chart-header"><div><h3>English vs Hindi</h3><p class="small">Lifetime views of filtered videos</p></div></div>' +
    languageRow('English', en, 'en') + languageRow('Hindi', hi, 'hi') +
    '<a class="btn ghost" href="' + u(req, '/compare') + '?view=language&range=' + encodeURIComponent(q.range || '30') + '">Compare languages ' + icon('arrow') + '</a></div>' +
    platformMini(req, vids, q) + '</div>';
  const cmpRow = (label, a, b, fmt) => '<tr><td>' + esc(label) + '</td><td class="num">' + esc(fmt(a)) + '</td><td class="num">' + esc(fmt(b)) + '</td></tr>';
  html += '<details class="metric-detail"><summary><span>Detailed language comparison</span>' + icon('chevron') + '</summary><div class="tblwrap"><table><thead><tr><th>Metric</th><th>English</th><th>Hindi</th></tr></thead><tbody>' +
    cmpRow('Videos', en.videos, hi.videos, fmtNum) + cmpRow('Views', en.views, hi.views, fmtNum) + cmpRow('Reach', en.reach, hi.reach, fmtNum) +
    cmpRow('Likes', en.likes, hi.likes, fmtNum) + cmpRow('Comments', en.comments, hi.comments, fmtNum) + cmpRow('Shares', en.shares, hi.shares, fmtNum) +
    cmpRow('Saves', en.saves, hi.saves, fmtNum) + cmpRow('Engagement rate', en.engagementRate, hi.engagementRate, fmtPct) + cmpRow('Watch time', en.watchTimeSeconds, hi.watchTimeSeconds, fmtDur) +
    '</tbody></table></div></details>';
  const withViews = vids.filter((v) => v.metrics && v.metrics.views !== null && v.metrics.views !== undefined).sort((a, b) => b.metrics.views - a.metrics.views);
  html += '<div class="section-head"><div><h2>Top performing videos</h2><p class="small">Ranked by lifetime views</p></div><a href="' + u(req, '/videos') + '?range=' + encodeURIComponent(q.range || '30') + '&language=' + encodeURIComponent(q.language || 'all') + '&account=' + encodeURIComponent(q.account || 'all') + '">All videos ' + icon('arrow') + '</a></div>' +
    videoTable(req, withViews.slice(0, 5)) +
    '<details class="metric-detail"><summary><span>Lowest performing videos</span>' + icon('chevron') + '</summary>' +
    (withViews.length > 5 ? videoTable(req, withViews.slice(-5).reverse()) : '<p class="muted">At least 6 videos with known views are needed to show the lowest performers.</p>') + '</details>';
  return layout(req, sess, 'Overview', 'Overview', html);
}
function platformMini(req, vids, q) {
  const by = {};
  for (const v of vids) (by[v.platform || 'unknown'] = by[v.platform || 'unknown'] || []).push(v);
  const keys = Object.keys(by).sort();
  if (!keys.length) return '';
  const max = Math.max(1, ...keys.map((k) => aggregate(by[k]).views || 0));
  return '<div class="card platform-mini"><h3>By platform</h3><p class="small">Lifetime views of filtered videos</p>' + keys.map((k) => {
    const a = aggregate(by[k]);
    return '<div class="lang-overview-row"><div>' + platformBadge(k) + '<div class="small">' + a.videos + ' video' + (a.videos === 1 ? '' : 's') + '</div></div>' +
      '<div class="lang-num"><strong class="num">' + fmtNum(a.views) + '</strong><div class="small">views</div></div><div class="track p-' + esc(k) + '">' +
      (a.views !== null ? '<span style="width:' + Math.min(100, a.views / max * 100) + '%"></span>' : '') + '</div></div>';
  }).join('') + '<a class="small" href="' + u(req, '/compare') + '?view=platform&range=' + encodeURIComponent(q.range || '30') + '">Full by-platform view ' + icon('arrow') + '</a></div>';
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
    const ids = new Set(ch.accounts.map((a) => a.id));
    ch.videos = db.videos.filter((v) => ids.has(v.accountId))
      .sort((a, b) => new Date(b.publishedAt || 0) - new Date(a.publishedAt || 0));
    ch.agg = aggregateAccounts(ch.accounts, ch.videos);
    const fol = ch.accounts.map((a) => a.followers).filter((x) => x !== null && x !== undefined);
    ch.followers = fol.length ? fol.reduce((x, y) => x + Number(y), 0) : null;
    ch.brand = brandOfSlug(ch.slug);
    return ch;
  });
}
function channelHandles(ch) {
  return ch.accounts.map((a) => '<span class="handle">' + platformBadge(a.platform) + ' <strong>' +
    esc(a.username ? '@' + a.username : a.displayName || a.id) + '</strong></span>').join('');
}
function channelStat(label, value) {
  return '<div class="ch-stat"><span class="small">' + esc(label) + '</span><strong class="num">' + esc(value) + '</strong></div>';
}
function channelAvatar(ch) {
  const pic = ch.accounts.map((a) => safeUrl(a.profilePicture)).find(Boolean);
  return '<span class="ch-avatar" aria-hidden="true">' + (pic ? '<img src="' + esc(pic) + '" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">' : '') +
    '<span class="ch-initial">' + esc(String(ch.name || '?').replace(/^the\s+/i, '').slice(0, 1).toUpperCase()) + '</span></span>';
}
function channelMini(req, ch) {
  const hs = healthSummary(ch.accounts);
  return '<a class="channel-mini brand-' + esc(ch.brand || 'none') + '" href="' + u(req, '/channels/' + ch.slug) + '" target="_blank" rel="noopener">' +
    '<span class="ch-top">' + channelAvatar(ch) + '<span class="ch-name">' + esc(ch.name) + '</span>' + healthDots(hs.items, { max: 4 }) + '</span>' +
    '<span class="ch-big num">' + esc(fmtNum(ch.followers)) + '</span><span class="small">followers</span>' +
    sparkline(followerSeries(ch.accounts, 30), { label: ch.name + ' followers, 30 days', cls: 'on-brand', emptyText: 'Trend soon' }) +
    '<span class="ch-mini-stats"><span><b class="num">' + esc(fmtNum(ch.agg.views)) + '</b> views</span><span><b class="num">' + esc(fmtNum(ch.agg.videos)) + '</b> videos</span></span></a>';
}
function channelCards(req) {
  const groups = channelGroups();
  if (!groups.length) return '';
  return '<div class="section-head"><div><h2>Channels</h2><p class="small">Click a channel card to open its full stats page in a new tab.</p></div></div>' +
    '<div class="channel-grid">' + groups.map((ch) => {
      const hs = healthSummary(ch.accounts);
      const stale = hs.items.map((x) => x.h).filter((h) => h.stale);
      return '<a class="channel-card brand-' + esc(ch.brand || 'none') + '" href="' + u(req, '/channels/' + ch.slug) + '" target="_blank" rel="noopener">' +
        '<span class="ch-head">' + channelAvatar(ch) + '<span class="ch-title"><strong>' + esc(ch.name) + '</strong><span class="small ch-handles">' + channelHandles(ch) + '</span></span>' +
        langTag(ch.accounts[0] && ch.accounts[0].language) + '</span>' +
        '<span class="ch-hero-row"><span><span class="ch-big num">' + esc(fmtNum(ch.followers)) + '</span><span class="small"> followers</span></span>' +
        sparkline(followerSeries(ch.accounts, 30), { label: ch.name + ' followers, 30 days', cls: 'on-brand', width: 150, height: 42 }) + '</span>' +
        '<span class="ch-stats">' + channelStat('Videos', fmtNum(ch.agg.videos)) + channelStat('Views', fmtNum(ch.agg.views)) +
        channelStat('Reach', fmtNum(ch.agg.reach)) + channelStat('Likes', fmtNum(ch.agg.likes)) + channelStat('Comments', fmtNum(ch.agg.comments)) +
        channelStat('Shares', fmtNum(ch.agg.shares)) + channelStat('Saves', fmtNum(ch.agg.saves)) + channelStat('Eng.', fmtPct(ch.agg.engagementRate)) + '</span>' +
        '<span class="ch-foot">' + healthDots(hs.items, { max: 6 }) + '<span class="small">' + esc(healthText(hs.counts)) + '</span>' +
        (stale.length ? '<span class="pill warn">Stale since ' + esc(fmtDate(new Date(Math.min.apply(null, stale.map((h) => h.staleSince))).toISOString())) + '</span>' : '') +
        '<span class="ch-open">Full stats ' + icon('arrow') + '</span></span></a>';
    }).join('') + '</div>';
}
function channelVideoTable(req, vids) {
  if (!vids.length) return '<div class="empty">' + icon('inbox') + '<strong>No videos yet for this channel</strong>Videos will appear here after sync/agent push.</div>';
  return '<div class="table-shell" data-video-table><div class="tblwrap video-table wide"><table><thead><tr>' +
    ['Video','Views','Reach','Impressions','Likes','Comments','Shares','Saves','Eng.','Watch time','Avg view','Retention','Revenue']
      .map((t) => '<th scope="col" data-sort>' + t + '</th>').join('') + '</tr></thead><tbody>' +
    vids.map((v) => {
      const acc = findAccountById(v.accountId), m = v.metrics || {};
      return '<tr><td data-sort-value="' + esc(v.title || '') + '"><div class="video-info">' + thumbHtml(v) +
        '<div class="video-text"><a class="video-title" href="' + u(req, '/videos/' + v.id) + '">' + esc(v.title || '(untitled)') + '</a>' +
        '<div class="small">' + platformBadge(v.platform) + ' · ' + esc(acc ? accountLabel(acc) : 'unknown') + '<br>' + esc(fmtDate(v.publishedAt)) +
        (v.publishedUrl ? ' · <a href="' + esc(v.publishedUrl) + '" target="_blank" rel="noopener noreferrer">Open ↗</a>' : '') +
        '</div></div></div></td>' +
        metricCell(m.views, fmtNum(m.views)) + metricCell(m.reach, fmtNum(m.reach)) + metricCell(m.impressions, fmtNum(m.impressions)) +
        metricCell(m.likes, fmtNum(m.likes)) + metricCell(m.comments, fmtNum(m.comments)) + metricCell(m.shares, fmtNum(m.shares)) +
        metricCell(m.saves, fmtNum(m.saves)) + metricCell(m.engagementRate, fmtPct(m.engagementRate)) +
        metricCell(m.watchTimeSeconds, fmtDur(m.watchTimeSeconds)) + metricCell(m.avgWatchTimeSeconds, fmtDur(m.avgWatchTimeSeconds)) +
        metricCell(m.retentionRate, fmtPct(m.retentionRate)) +
        metricCell(m.revenue, m.revenue === null || m.revenue === undefined ? '—' : fmtFull(m.revenue)) + '</tr>';
    }).join('') + '</tbody></table></div></div>';
}
function bestWorst(req, ch) {
  const known = ch.videos.filter((v) => v.metrics && v.metrics.views !== null && v.metrics.views !== undefined);
  if (!known.length) return '';
  const item = (v, rank) => '<li class="bw-item"><span class="bw-rank num">' + rank + '</span>' + thumbHtml(v, 'sm') +
    '<span class="bw-text"><a href="' + u(req, '/videos/' + v.id) + '">' + esc(v.title || '(untitled)') + '</a><span class="small">' + platformBadge(v.platform) + ' · ' + esc(fmtDate(v.publishedAt)) + '</span></span>' +
    '<span class="bw-num num">' + esc(fmtNum(v.metrics.views)) + '<span class="small"> views</span></span></li>';
  const best = known.slice().sort((a, b) => b.metrics.views - a.metrics.views).slice(0, 3);
  const mature = known.filter((v) => Number.isFinite(Date.parse(v.publishedAt || '')) && Date.now() - Date.parse(v.publishedAt) >= 7 * 864e5);
  const worst = mature.length >= 4 ? mature.slice().sort((a, b) => a.metrics.views - b.metrics.views).slice(0, 3) : [];
  return '<div class="grid2 best-worst"><div class="card"><h3>' + icon('trend-up') + ' Best (lifetime views)</h3><ol class="bw-list">' + best.map((v, i) => item(v, i + 1)).join('') + '</ol></div>' +
    '<div class="card"><h3>' + icon('trend-down') + ' Lowest (published 7+ days ago)</h3>' +
    (worst.length ? '<ol class="bw-list">' + worst.map((v, i) => item(v, i + 1)).join('') + '</ol>' : '<p class="muted">Needs at least 4 videos older than 7 days with known views.</p>') + '</div></div>';
}
function ageMatchedSection(req, ch) {
  const vids = ch.videos.filter((v) => Number.isFinite(Date.parse(v.publishedAt || '')));
  if (!vids.length) return '';
  const rows = vids.map((v) => ({ v: v, a: ageMatchedViews(v) }));
  const med = {};
  for (const mk of AGE_MARKS) med[mk.key] = median(rows.map((r) => r.a[mk.key] && r.a[mk.key].value));
  const counts = {};
  for (const mk of AGE_MARKS) counts[mk.key] = rows.filter((r) => r.a[mk.key]).length;
  const latest = rows.slice(0, 12);
  const cell = (r, key) => {
    const x = r.a[key];
    if (!x) return '<td class="num na" title="No snapshot in the window for this age">—</td>';
    return '<td class="num" data-kind="number" title="' + esc('Snapshot at ' + Math.round(x.age / 3600e3) + 'h after publishing (' + x.source + ')') + '">' + esc(fmtNum(x.value)) + ' ' + deltaChip(x.value, med[key]) + '</td>';
  };
  return '<section class="card age-card"><div class="chart-header"><div><h3>Age-matched views</h3><p class="small">Views at the same age after publishing, from sync snapshots (24h: 18–36h, 72h: 60–96h, 7d: 6–9 days). Chips compare with the channel median at that age. No snapshot in the window = “—”.</p></div></div>' +
    '<div class="tblwrap"><table class="age-table"><thead><tr><th scope="col">Video</th><th scope="col">Trend</th><th scope="col">24h</th><th scope="col">72h</th><th scope="col">7d</th><th scope="col">Now</th></tr></thead><tbody>' +
    '<tr class="median-row"><td><b>Channel median</b><div class="small">' + AGE_MARKS.map((mk) => mk.key + ': ' + counts[mk.key] + ' videos').join(' · ') + '</div></td><td></td>' +
    AGE_MARKS.map((mk) => '<td class="num"><b>' + esc(fmtNum(med[mk.key])) + '</b></td>').join('') + '<td></td></tr>' +
    latest.map((r) => '<tr><td><a href="' + u(req, '/videos/' + r.v.id) + '">' + esc(clampStr(r.v.title || '(untitled)', 80)) + '</a><div class="small">' + platformBadge(r.v.platform) + ' · ' + esc(fmtDate(r.v.publishedAt)) + '</div></td>' +
      '<td>' + sparkline(videoViewSeries(r.v, 20), { label: 'Views over time', width: 84, height: 26, emptyText: '—', span: 'all snapshots' }) + '</td>' +
      cell(r, '24h') + cell(r, '72h') + cell(r, '7d') + '<td class="num">' + esc(fmtNum(r.v.metrics && r.v.metrics.views)) + '</td></tr>').join('') +
    '</tbody></table></div></section>';
}
function pageChannel(req, sess, slug) {
  const ch = channelGroups().find((c) => c.slug === slug);
  if (!ch) return null;
  const agg = ch.agg;
  const hs = healthSummary(ch.accounts);
  const igs = ch.accounts.filter(isIgDirect);
  let html = '<p class="backlink"><a href="' + u(req, '/accounts') + '">' + icon('back') + ' All channels &amp; accounts</a></p>' +
    '<section class="channel-hero brand-' + esc(ch.brand || 'none') + '"><div class="hero-main">' + channelAvatar(ch) + '<div><h1>' + esc(ch.name) + '</h1>' +
    '<p class="small ch-handles">' + channelHandles(ch) + '</p></div>' + langTag(ch.accounts[0] && ch.accounts[0].language) + '</div>' +
    '<div class="hero-health">' + hs.items.map((x) => '<span class="hero-acct">' + platformBadge(x.acc.platform) + ' ' + healthPill(x.h) + '</span>').join('') + '</div></section>' +
    '<div class="kpi-grid">' +
    kpiTile({ big: true, brand: ch.brand, label: 'Followers', value: fmtNum(ch.followers), sub: ch.followers === null ? 'Unavailable' : 'Sum across platforms (not unique)', icon: 'accounts',
      spark: sparkline(followerSeries(ch.accounts, 30), { label: 'Followers, last 30 days', span: '30 days' }) }) +
    kpiTile({ big: true, brand: ch.brand, label: 'Lifetime views', value: fmtNum(agg.views), sub: agg.views === null ? 'Unavailable' : fmtFull(agg.views), icon: 'eye',
      spark: sparkBars(viewsGainedSeries(ch.videos, 30), { label: 'Views gained per day, last 30 days' }) }) +
    kpiTile({ big: true, brand: ch.brand, label: 'Reach', value: fmtNum(agg.reach), sub: 'Sum, not unique audience', icon: 'reach' }) +
    kpiTile({ big: true, brand: ch.brand, label: 'Videos', value: fmtNum(agg.videos), sub: ch.accounts.length + ' account(s)', icon: 'videos',
      spark: sparkBars(publishedSeries(ch.videos, 30), { label: 'Published per day, last 30 days' }) }) + '</div>' +
    '<div class="grid metrics-grid">' +
    kpi('Impressions', fmtNum(agg.impressions)) + kpi('Likes', fmtNum(agg.likes)) +
    kpi('Comments', fmtNum(agg.comments)) + kpi('Shares', fmtNum(agg.shares)) +
    kpi('Saves', fmtNum(agg.saves)) + kpi('Engagement rate', fmtPct(agg.engagementRate)) +
    kpi('Watch time', fmtDur(agg.watchTimeSeconds)) + kpi('Avg view duration', fmtDur(agg.avgWatchTimeSeconds)) +
    kpi('Retention', fmtPct(agg.retentionRate)) +
    kpi('Revenue', agg.revenue === null || agg.revenue === undefined ? '—' : fmtFull(agg.revenue), agg.revenue === null || agg.revenue === undefined ? 'Unavailable' : '') +
    '</div><p class="small">Lifetime per-video sums. Missing metrics show — (unavailable), never 0. Reach/followers are sums across platforms, not unique audience.</p>';
  html += insightsTable(req, igs, { id: 'ch', emptyHtml: ch.accounts.some((a) => a.platform === 'instagram')
    ? '<div class="notice info">' + icon('info') + '<div>Last-28-day Meta account insights appear here after an Instagram API token is saved for this channel in <a href="' + u(req, '/settings#instagram-api') + '">Settings</a> and synced.</div></div>' : '' });
  html += '<div class="section-head"><div><h2>By platform</h2></div></div><div class="tblwrap"><table><thead><tr><th>Account</th><th>Health</th><th>Followers</th><th>Videos</th><th>Views</th><th>Reach</th><th>Likes</th><th>Comments</th><th>Shares</th><th>Saves</th><th>Watch time</th><th>Last sync</th></tr></thead><tbody>' +
    ch.accounts.map((a) => {
      const av = ch.videos.filter((v) => v.accountId === a.id), aa = aggregateAccounts([a], av);
      return '<tr><td><b>' + esc(accountLabel(a)) + '</b>' +
        (a.profileUrl ? '<div class="small"><a href="' + esc(a.profileUrl) + '" target="_blank" rel="noopener noreferrer">View profile ↗</a></div>' : '') +
        '</td><td>' + healthPill(accountHealth(a)) + '</td><td class="num">' + fmtNum(a.followers) + '</td><td class="num">' + fmtNum(aa.videos) + '</td><td class="num">' + fmtNum(aa.views) + '</td>' +
        '<td class="num">' + fmtNum(aa.reach) + '</td><td class="num">' + fmtNum(aa.likes) + '</td><td class="num">' + fmtNum(aa.comments) + '</td>' +
        '<td class="num">' + fmtNum(aa.shares) + '</td><td class="num">' + fmtNum(aa.saves) + '</td><td class="num">' + fmtDur(aa.watchTimeSeconds) + '</td>' +
        '<td class="small">' + esc(fmtDate(a.lastSyncAt)) + '</td></tr>';
    }).join('') + '</tbody></table></div>';
  html += bestWorst(req, ch);
  html += ageMatchedSection(req, ch);
  html += '<div class="section-head"><div><h2>All videos (' + ch.videos.length + ')</h2></div></div>' + channelVideoTable(req, ch.videos);
  return layout(req, sess, ch.name, 'Accounts', html, { hideHeading: true });
}
function accountSourceLabel(a) {
  if (isIgDirect(a)) return 'Instagram API (' + HOST_LABEL[a.oauth.tokenHost] + ')';
  if (a.oauth && a.oauth.channelId && a.oauth.refreshTokenEnc) return 'Google OAuth';
  if (a.oauth && a.oauth.igUserId && (a.oauth.pageTokenEnc || a.oauth.accessTokenEnc)) return 'Meta OAuth';
  if (a.zernioConnectionId) return 'Zernio';
  if (a.source === 'agent-push') return 'Agent push';
  return a.source || '—';
}
function pageAccounts(req, sess, q) {
  let html = channelCards(req);
  const hs = healthSummary();
  if (db.accounts.length) {
    html += '<section class="card health-card" id="health"><div class="chart-header"><div><h3>Sync health</h3><p class="small">' + esc(healthText(hs.counts)) + '. Stale = no successful sync for 48h.</p></div>' +
      '<a class="btn ghost" href="' + u(req, '/settings#instagram-api') + '">Instagram API tokens ' + icon('arrow') + '</a></div><ul class="health-list">' +
      hs.items.map((x) => '<li><span class="acct-cell">' + (brandOfAccount(x.acc) ? '<span class="dot brand b-' + brandOfAccount(x.acc) + '" aria-hidden="true"></span>' : '') + '<b>' + esc(accountLabel(x.acc)) + '</b></span>' +
        '<span class="small">' + esc(accountSourceLabel(x.acc)) + '</span>' + healthPill(x.h) + '<span class="small">' + esc(fmtDate((x.acc.igApi && x.acc.igApi.lastSuccessAt) || x.acc.lastSyncAt)) + '</span></li>').join('') + '</ul></section>';
  }
  html += '<div class="section-head"><div><h2>Connected accounts (' + db.accounts.length + ')</h2></div><a href="' + u(req, '/settings') + '">Manage integrations ' + icon('arrow') + '</a></div>';
  if (!db.accounts.length) html += '<div class="empty">' + icon('accounts') + '<strong>No accounts connected</strong>Paste an Instagram API token, add a Zernio connection, connect via OAuth or let an agent report data.<br><a class="btn" href="' + u(req, '/settings') + '">Set up connection</a></div>';
  else html += '<div class="account-grid">' + db.accounts.map((a) => {
    const count = db.videos.filter((v) => v.accountId === a.id).length;
    const platform = String(a.platform || '').toLowerCase();
    const h = accountHealth(a);
    const b = brandOfAccount(a);
    return '<article class="card account-card' + (b ? ' brand-' + b : '') + '"><div class="account-title"><div class="account-avatar">' + (a.profilePicture ? '<img alt="" src="' + esc(a.profilePicture) + '" referrerpolicy="no-referrer" onerror="this.remove()">' : '') + icon(platform === 'youtube' || platform === 'instagram' ? platform : 'accounts') + '</div>' +
      '<div class="account-title-text"><strong>' + esc(a.username ? '@' + a.username : a.displayName || a.id) + '</strong><div class="small">' + platformBadge(a.platform) + (a.displayName ? ' · ' + esc(a.displayName) : '') + '</div></div>' + langTag(a.language) + '</div>' +
      '<div class="rowflex">' + healthPill(h) + '<span class="tag">' + esc(a.status || 'Unknown') + '</span>' + (a.profileUrl ? '<a class="small" href="' + esc(a.profileUrl) + '" target="_blank" rel="noopener noreferrer">View profile ↗</a>' : '') + '</div>' +
      (a.lastError ? '<div class="notice bad">' + icon('alert') + '<div>' + esc(a.lastError) + '</div></div>' : '') +
      '<div class="account-numbers"><div><span class="small">Followers</span><strong class="num">' + fmtNum(a.followers) + '</strong></div><div><span class="small">Videos</span><strong class="num">' + count + '</strong></div><div><span class="small">Source</span><strong class="src">' + esc(accountSourceLabel(a)) + '</strong></div></div>' +
      '<div class="account-bottom"><div class="small">Last sync<br>' + esc(fmtDate(a.lastSyncAt)) + '</div><div class="account-actions"><form class="inline" method="post" action="' + u(req, '/accounts/' + a.id + '/sync') + '">' + csrfField(sess) + '<button class="ghost" type="submit">' + icon('refresh') + ' Sync</button></form><a class="btn ghost" href="' + u(req, '/accounts/' + a.id + '/edit') + '">Edit</a></div></div></article>';
  }).join('') + '</div>';
  html += '<h2>Add account manually</h2><div class="card"><form method="post" action="' + u(req, '/accounts/add') + '">' + csrfField(sess) +
    '<div class="grid2"><div><label for="manual-platform">Platform</label><input id="manual-platform" name="platform" required placeholder="instagram / youtube / tiktok…" maxlength="60"></div>' +
    '<div><label for="manual-username">Username (without @)</label><input id="manual-username" name="username" required maxlength="120"></div>' +
    '<div><label for="manual-name">Display name</label><input id="manual-name" name="displayName" maxlength="200"></div>' +
    '<div><label for="manual-url">Profile URL</label><input id="manual-url" name="profileUrl" type="url" maxlength="500"></div></div>' +
    '<label for="manual-lang">Language</label><select id="manual-lang" name="language"><option value="english">English</option><option value="hindi">Hindi</option><option value="other">Other</option></select>' +
    '<p class="form-actions"><button type="submit">Add account</button></p><p class="small">Manual accounts retain agent-pushed data and history. Configure Zernio, OAuth or an Instagram API token in Settings for automatic analytics.</p></form></div>';
  return layout(req, sess, 'Accounts', 'Accounts', html);
}
function pageAccountEdit(req, sess, acc) {
  const html = '<p class="backlink"><a href="' + u(req, '/accounts') + '">' + icon('back') + ' Accounts</a></p><h2 class="first">Edit ' + esc(accountLabel(acc)) + '</h2><div class="card narrow">' +
    '<form method="post" action="' + u(req, '/accounts/' + acc.id + '/edit') + '">' + csrfField(sess) +
    '<label for="edit-platform">Platform</label><input id="edit-platform" name="platform" value="' + esc(acc.platform) + '" maxlength="60" required>' +
    '<label for="edit-username">Username</label><input id="edit-username" name="username" value="' + esc(acc.username) + '" maxlength="120">' +
    '<label for="edit-name">Display name</label><input id="edit-name" name="displayName" value="' + esc(acc.displayName) + '" maxlength="200">' +
    '<label for="edit-url">Profile URL</label><input id="edit-url" name="profileUrl" value="' + esc(acc.profileUrl || '') + '" maxlength="500">' +
    '<label for="edit-lang">Language</label><select id="edit-lang" name="language">' +
    ['english', 'hindi', 'other'].map((l) => '<option value="' + l + '"' + (acc.language === l ? ' selected' : '') + '>' + l + '</option>').join('') +
    '</select><p class="form-actions"><button type="submit">Save</button></p></form>' +
    '<hr>' +
    '<form method="post" action="' + u(req, '/accounts/' + acc.id + '/disconnect') + '">' + csrfField(sess) +
    '<button class="ghost" type="submit">Disconnect (keeps history)</button>' +
    '<span class="small"> Reconnect by syncing its Zernio connection or redoing OAuth in Settings. Instagram API tokens are removed from the Settings card.</span></form>' +
    '<form method="post" action="' + u(req, '/accounts/' + acc.id + '/delete') + '" class="danger-zone" ' +
    'onsubmit="return confirm(\'Delete this account and its videos/history? This cannot be undone.\')">' + csrfField(sess) +
    '<label class="check"><input type="checkbox" name="confirm" value="1" required> I understand this deletes the account, its videos and snapshots</label>' +
    '<p class="form-actions"><button class="danger" type="submit">Delete account</button></p></form></div>';
  return layout(req, sess, 'Edit account', 'Accounts', html);
}
function pageVideos(req, sess, q) {
  const vids = filterVideos(q).sort((a, b) => new Date(b.publishedAt || 0) - new Date(a.publishedAt || 0));
  const html = '<p class="small result-count">' + vids.length + ' matching videos</p>' +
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
    ['Retention', fmtPct(m.retentionRate)], ['Revenue', m.revenue === null || m.revenue === undefined ? '—' : fmtFull(m.revenue)]
  ];
  const snaps = (snapshotIndex().get(v.id) || []).slice();
  const siblings = v.contentId ? db.videos.filter((x) => x.contentId === v.contentId) : [v];
  const am = ageMatchedViews(v);
  const b = acc ? brandOfAccount(acc) : null;
  let html = '<p class="backlink"><a href="' + u(req, '/videos') + '">' + icon('back') + ' All videos</a></p>' +
    '<section class="video-hero' + (b ? ' brand-' + b : '') + '">' + (v.thumbnailUrl ? '<img class="hero-thumb" src="' + esc(v.thumbnailUrl) + '" alt="" referrerpolicy="no-referrer" onerror="this.remove()">' : '') +
    '<div class="video-hero-text"><h2>' + esc(v.title || '(untitled)') + '</h2>' +
    '<p class="muted">' + platformBadge(v.platform) + ' · ' + esc(acc ? accountLabel(acc) : 'unknown account') + ' · ' + langTag(v.language) +
    '<br>Published: ' + esc(fmtDate(v.publishedAt)) + ' · Source: ' + esc(v.source || '—') +
    (v.contentId ? '<br>Content ID: <code>' + esc(v.contentId) + '</code>' : '') +
    (v.publishingStatus ? '<br>Publishing: ' + esc(v.publishingStatus) : '') +
    (v.generationStatus ? ' · Generation: ' + esc(v.generationStatus) : '') +
    (v.igInsights ? '<br>Instagram insights: ' + esc(v.igInsights.set === 'none' ? 'unavailable' : v.igInsights.set + ' metric set') +
      (v.igInsights.totalInteractions !== null && v.igInsights.totalInteractions !== undefined ? ' · total interactions ' + esc(fmtFull(v.igInsights.totalInteractions)) : '') +
      (v.igInsights.note ? ' · ' + esc(v.igInsights.note) : '') : '') +
    (v.error ? '<br><span class="text-bad">Error: ' + esc(v.error) + '</span>' : '') +
    (v.publishedUrl ? '<br><a href="' + esc(v.publishedUrl) + '" target="_blank" rel="noopener noreferrer">Open published video ↗</a>' : '') +
    '</p></div></section>' +
    '<div class="grid metrics-grid">' + rows.map((r) => kpi(r[0], r[1])).join('') + '</div>' +
    '<div class="grid age-grid">' + AGE_MARKS.map((mk) => kpiTile({ label: 'Views at ' + mk.key, value: am[mk.key] ? fmtNum(am[mk.key].value) : '—',
      sub: am[mk.key] ? 'snapshot at ' + Math.round(am[mk.key].age / 3600e3) + 'h · ' + am[mk.key].source : 'no snapshot in the window' })).join('') + '</div>' +
    '<h2>Views growth (snapshots)</h2><div class="card">' +
    lineChart(videoViewSeries(v, 200), { title: 'views over time' }) +
    '<p class="small">' + snaps.length + ' snapshot(s), most direct source plotted. Snapshots are stored on sync/push; Instagram API snapshots of videos older than 8 days are kept to about one per day.</p></div>';
  if (siblings.length > 1) {
    html += '<h2>Same content across accounts (' + siblings.length + ' versions)</h2>' +
      '<p class="small">Grouped by shared content ID. Combined reach below is a sum of per-account reach — <b>not</b> unique cross-platform audience.</p>' +
      videoTable(req, siblings);
    const agg = aggregate(siblings);
    html += '<div class="grid metrics-grid">' + kpi('Combined views', fmtNum(agg.views)) +
      kpi('Combined reach (not unique)', fmtNum(agg.reach)) + kpi('Combined likes', fmtNum(agg.likes)) +
      kpi('Combined shares', fmtNum(agg.shares)) + '</div>';
  } else {
    html += '<p class="small">No other account versions share this content ID yet. When both Muses report the same <code>contentId</code>, English/Hindi versions group here automatically.</p>';
  }
  return layout(req, sess, v.title || 'Video', 'Videos', html);
}
function compareTabs(req, q, view) {
  const tabs = [['channels', 'Channels'], ['platform', 'By platform'], ['accounts', 'Accounts'], ['language', 'Languages']];
  const qs = (v) => '?view=' + v + '&range=' + encodeURIComponent(q.range || '30') + '&language=' + encodeURIComponent(q.language || 'all');
  return '<nav class="seg" aria-label="Compare views">' + tabs.map((t) => '<a class="seg-item' + (t[0] === view ? ' on" aria-current="page' : '') + '" href="' + u(req, '/compare') + qs(t[0]) + '">' + t[1] + '</a>').join('') + '</nav>';
}
function barCell(value, max, brand, formatted) {
  const pct = value === null || value === undefined || !max ? 0 : Math.max(0, Math.min(100, value / max * 100));
  return '<td class="bar-cell" data-kind="number"><span class="num">' + esc(formatted) + '</span>' +
    (value === null || value === undefined ? '' : '<span class="minibar brand-' + esc(brand || 'none') + '" aria-hidden="true"><span style="width:' + pct.toFixed(1) + '%"></span></span>') + '</td>';
}
function pageCompare(req, sess, q) {
  const view = ['channels', 'platform', 'accounts', 'language'].includes(q.view) ? q.view : 'channels';
  const vids = filterVideos(Object.assign({}, q, { account: 'all' }));
  let html = compareTabs(req, q, view) + filterForm(req, q, { action: '/compare', allAccounts: true, hidden: { view: view } });
  if (view === 'channels') {
    const rows = channelGroups().map((ch) => {
      const ids = new Set(ch.accounts.map((a) => a.id));
      const cv = vids.filter((v) => ids.has(v.accountId));
      const a = aggregate(cv);
      const ins = ch.accounts.filter((x) => x.metaInsights28d && x.metaInsights28d.metrics);
      const sum = (f) => { const vals = ins.map(f).filter((x) => x !== null && x !== undefined); return vals.length ? vals.reduce((p, c) => p + Number(c), 0) : null; };
      return { ch: ch, a: a, avg: a.views !== null && a.videos ? a.views / a.videos : null,
        r28: sum((x) => x.metaInsights28d.metrics.reach), v28: sum((x) => x.metaInsights28d.metrics.views) };
    });
    if (!rows.length) html += '<div class="empty">' + icon('compare') + '<strong>No channels yet</strong>Connect accounts to compare them.</div>';
    else {
      const mx = (f) => Math.max(0, ...rows.map(f).filter((x) => x !== null && x !== undefined));
      const M = { f: mx((r) => r.ch.followers), v: mx((r) => r.a.views), avg: mx((r) => r.avg), re: mx((r) => r.a.reach), l: mx((r) => r.a.likes), r28: mx((r) => r.r28), v28: mx((r) => r.v28) };
      html += '<div class="tblwrap compare-table"><table><thead><tr><th scope="col">Channel</th><th scope="col">Followers</th><th scope="col">Videos</th><th scope="col">Views</th><th scope="col">Avg views / video</th><th scope="col">Reach</th><th scope="col">Likes</th><th scope="col">Eng.</th><th scope="col">IG views · 28d</th><th scope="col">IG reach · 28d</th></tr></thead><tbody>' +
        rows.map((r) => '<tr><td><a class="acct-cell" href="' + u(req, '/channels/' + r.ch.slug) + '"><span class="dot brand b-' + esc(r.ch.brand || 'none') + '" aria-hidden="true"></span><b>' + esc(r.ch.name) + '</b></a><div class="small">' + r.ch.accounts.length + ' account(s)</div></td>' +
          barCell(r.ch.followers, M.f, r.ch.brand, fmtNum(r.ch.followers)) + '<td class="num">' + r.a.videos + '</td>' +
          barCell(r.a.views, M.v, r.ch.brand, fmtNum(r.a.views)) + barCell(r.avg, M.avg, r.ch.brand, fmtNum(r.avg)) +
          barCell(r.a.reach, M.re, r.ch.brand, fmtNum(r.a.reach)) + barCell(r.a.likes, M.l, r.ch.brand, fmtNum(r.a.likes)) +
          '<td class="num">' + fmtPct(r.a.engagementRate) + '</td>' + barCell(r.v28, M.v28, r.ch.brand, fmtNum(r.v28)) + barCell(r.r28, M.r28, r.ch.brand, fmtNum(r.r28)) + '</tr>').join('') +
        '</tbody></table></div><p class="small">Views, reach and likes are lifetime totals of videos published in the selected range. “28d” columns are Meta account insights for the last 28 days (Instagram API accounts only) — a different period, shown separately. Followers are current totals.</p>';
    }
  } else if (view === 'platform') {
    const groups = channelGroups();
    const platforms = Array.from(new Set(db.accounts.map((a) => a.platform || 'unknown'))).sort();
    if (!platforms.length) html += '<div class="empty">' + icon('compare') + '<strong>No platforms yet</strong>Connect accounts to compare platforms.</div>';
    html += '<div class="platform-grid">' + platforms.map((p) => {
      const accs = db.accounts.filter((a) => (a.platform || 'unknown') === p);
      const pv = vids.filter((v) => accs.some((a) => a.id === v.accountId));
      const tot = aggregate(pv);
      const fol = accs.map((a) => a.followers).filter((x) => x !== null && x !== undefined);
      const lines = groups.map((ch) => {
        const ca = ch.accounts.filter((a) => (a.platform || 'unknown') === p);
        if (!ca.length) return null;
        const cv = pv.filter((v) => ca.some((a) => a.id === v.accountId));
        const ag = aggregate(cv);
        const f = ca.map((a) => a.followers).filter((x) => x !== null && x !== undefined);
        return { ch: ch, ag: ag, f: f.length ? f.reduce((x, y) => x + Number(y), 0) : null };
      }).filter(Boolean);
      const mv = Math.max(0, ...lines.map((l) => l.ag.views || 0));
      return '<section class="card platform-card"><div class="chart-header"><div><h3>' + platformBadge(p) + '</h3><p class="small">' + accs.length + ' account(s) · ' + tot.videos + ' video(s) in range</p></div>' +
        '<div class="platform-total"><span class="num">' + fmtNum(tot.views) + '</span><span class="small">views</span></div></div>' +
        '<div class="tblwrap flat"><table><thead><tr><th scope="col">Channel</th><th scope="col">Followers</th><th scope="col">Videos</th><th scope="col">Views</th><th scope="col">Avg / video</th><th scope="col">Eng.</th></tr></thead><tbody>' +
        lines.map((l) => '<tr><td><span class="acct-cell"><span class="dot brand b-' + esc(l.ch.brand || 'none') + '" aria-hidden="true"></span>' + esc(l.ch.name) + '</span></td><td class="num">' + fmtNum(l.f) + '</td><td class="num">' + l.ag.videos + '</td>' +
          barCell(l.ag.views, mv, l.ch.brand, fmtNum(l.ag.views)) + '<td class="num">' + (l.ag.views !== null && l.ag.videos ? fmtNum(l.ag.views / l.ag.videos) : '—') + '</td><td class="num">' + fmtPct(l.ag.engagementRate) + '</td></tr>').join('') +
        '<tr class="total-row"><td><b>Total</b></td><td class="num"><b>' + fmtNum(fol.length ? fol.reduce((x, y) => x + Number(y), 0) : null) + '</b></td><td class="num"><b>' + tot.videos + '</b></td><td class="num"><b>' + fmtNum(tot.views) + '</b></td><td class="num">' +
        (tot.views !== null && tot.videos ? fmtNum(tot.views / tot.videos) : '—') + '</td><td class="num">' + fmtPct(tot.engagementRate) + '</td></tr></tbody></table></div></section>';
    }).join('') + '</div><p class="small">Followers are summed per platform; one person following two accounts counts twice.</p>';
  } else if (view === 'accounts') {
    html += '<div class="tblwrap"><table><thead><tr><th>Account</th><th>Lang</th><th>Health</th><th>Followers</th><th>Videos</th><th>Views</th><th>Avg views</th><th>Reach</th><th>Likes</th><th>Eng.</th><th>Watch time</th></tr></thead><tbody>' +
      db.accounts.map((a) => {
        const av = vids.filter((v) => v.accountId === a.id);
        const agg = aggregate(av);
        return '<tr><td><b>' + esc(accountLabel(a)) + '</b></td><td>' + langTag(a.language) + '</td><td>' + healthPill(accountHealth(a)) + '</td>' +
          '<td class="num">' + fmtNum(a.followers) + '</td><td class="num">' + agg.videos + '</td><td class="num">' + fmtNum(agg.views) + '</td>' +
          '<td class="num">' + (agg.views !== null && agg.videos ? fmtNum(agg.views / agg.videos) : '—') + '</td>' +
          '<td class="num">' + fmtNum(agg.reach) + '</td><td class="num">' + fmtNum(agg.likes) + '</td><td class="num">' + fmtPct(agg.engagementRate) + '</td>' +
          '<td class="num">' + fmtDur(agg.watchTimeSeconds) + '</td></tr>';
      }).join('') + '</tbody></table></div>';
  } else {
    const en = aggregate(vids.filter((v) => v.language === 'english'));
    const hi = aggregate(vids.filter((v) => v.language === 'hindi'));
    const row = (label, a, b, fmt) => '<tr><td>' + esc(label) + '</td><td class="num">' + esc(fmt(a)) + '</td><td class="num">' + esc(fmt(b)) + '</td>' +
      '<td class="num">' + esc(fmt(a !== null && en.videos ? a / en.videos : null)) + '</td><td class="num">' + esc(fmt(b !== null && hi.videos ? b / hi.videos : null)) + '</td></tr>';
    html += '<h2>English vs Hindi (totals and per-video averages)</h2>' +
      '<div class="tblwrap"><table><thead><tr><th>Metric</th><th>English total</th><th>Hindi total</th><th>English / video</th><th>Hindi / video</th></tr></thead><tbody>' +
      row('Views', en.views, hi.views, fmtNum) + row('Reach', en.reach, hi.reach, fmtNum) +
      row('Likes', en.likes, hi.likes, fmtNum) + row('Comments', en.comments, hi.comments, fmtNum) +
      row('Shares', en.shares, hi.shares, fmtNum) + row('Saves', en.saves, hi.saves, fmtNum) +
      '<tr><td>Videos</td><td class="num">' + en.videos + '</td><td class="num">' + hi.videos + '</td><td>—</td><td>—</td></tr>' +
      '<tr><td>Engagement rate</td><td class="num">' + fmtPct(en.engagementRate) + '</td><td class="num">' + fmtPct(hi.engagementRate) + '</td><td>—</td><td>—</td></tr>' +
      '</tbody></table></div><p class="small">Reach sums are not unique audience across accounts/platforms.</p>';
  }
  return layout(req, sess, 'Compare', 'Compare', html);
}
function pageActivity(req, sess) {
  const statusTag = (s) => { const v = String(s || '—'); const cls = /fail|error|bad/i.test(v) ? 'bad' : /warn/i.test(v) ? 'warn' : /ok|published|reported/i.test(v) ? 'ok' : ''; return '<span class="tag ' + cls + '">' + esc(v) + '</span>'; };
  const html =
    (db.events.length
      ? '<div class="tblwrap"><table><thead><tr><th>When</th><th>Type</th><th>Event</th><th>Status</th></tr></thead><tbody>' +
        db.events.slice(0, 200).map((e) => '<tr><td class="small nowrap">' + esc(fmtDate(e.at)) + '</td><td><span class="tag">' + esc(e.type) + '</span></td>' +
          '<td>' + esc(e.message) + (e.agentName ? '<div class="small">via ' + esc(e.agentName) + '</div>' : '') +
          (e.error ? '<div class="small text-bad">' + esc(e.error) + '</div>' : '') + '</td>' +
          '<td>' + statusTag(e.status) + '</td></tr>').join('') + '</tbody></table></div>'
      : '<div class="empty">' + icon('activity') + '<strong>No activity yet</strong>Agent publishing events and sync results will appear here, newest first.</div>');
  return layout(req, sess, 'Activity', 'Activity', html);
}
function pageReports(req, sess, q) {
  const vids = filterVideos(q);
  const agg = aggregate(vids);
  const byPlatform = {};
  for (const v of vids) (byPlatform[v.platform] = byPlatform[v.platform] || []).push(v);
  let html = filterForm(req, q, { action: '/reports' }) +
    '<div class="grid metrics-grid">' + kpi('Videos', fmtNum(agg.videos)) + kpi('Views', fmtNum(agg.views)) +
    kpi('Reach (not unique)', fmtNum(agg.reach)) + kpi('Engagement rate', fmtPct(agg.engagementRate)) +
    kpi('Watch time', fmtDur(agg.watchTimeSeconds)) +
    kpi('Revenue', agg.revenue === null ? '—' : fmtFull(agg.revenue)) + '</div>' +
    '<h2>By platform</h2><div class="tblwrap"><table><thead><tr><th>Platform</th><th>Videos</th><th>Views</th><th>Likes</th><th>Comments</th><th>Shares</th></tr></thead><tbody>' +
    Object.keys(byPlatform).sort().map((p) => {
      const a = aggregate(byPlatform[p]);
      return '<tr><td>' + platformBadge(p) + '</td><td class="num">' + a.videos + '</td><td class="num">' + fmtNum(a.views) + '</td><td class="num">' +
        fmtNum(a.likes) + '</td><td class="num">' + fmtNum(a.comments) + '</td><td class="num">' + fmtNum(a.shares) + '</td></tr>';
    }).join('') + '</tbody></table></div>' +
    '<h2>Export</h2><div class="card"><p class="muted">Exports respect the filters above. Empty cells = metric unavailable (not zero).</p>' +
    '<p class="rowflex"><a class="btn" href="' + u(req, '/reports/export.csv') + '?range=' + encodeURIComponent(q.range || 'all') + '&language=' + encodeURIComponent(q.language || 'all') + '&account=' + encodeURIComponent(q.account || 'all') + '">' + icon('download') + ' Download videos CSV</a> ' +
    '<a class="btn ghost" href="' + u(req, '/reports/export.json') + '?range=' + encodeURIComponent(q.range || 'all') + '&language=' + encodeURIComponent(q.language || 'all') + '&account=' + encodeURIComponent(q.account || 'all') + '">Download JSON</a></p></div>';
  return layout(req, sess, 'Reports', 'Reports', html);
}

// ---------------------------------------------------------------- Settings: Instagram direct API cards
const VIA_LABEL = { 'instagram-login': 'Instagram Login token', 'unified-login': 'Unified Login (system-user token)',
  'facebook-login': 'Facebook Login user token', 'page-token': 'Page token', 'known-id': 'Facebook-host token' };
function expiryText(o) {
  if (o.tokenExpirySource === 'never') return { text: 'Does not expire (per Meta debug_token)', level: 'ok' };
  if (o.tokenExpiresAt) {
    const d = daysUntil(o.tokenExpiresAt);
    if (d !== null && d < 0) return { text: 'Expired on ' + fmtDate(o.tokenExpiresAt), level: 'bad' };
    return { text: fmtDate(o.tokenExpiresAt) + ' (' + d + ' day' + (d === 1 ? '' : 's') + ' left' + (o.tokenExpirySource === 'refresh' ? ', from last refresh' : '') + ')',
      level: d !== null && d <= 3 ? 'bad' : d !== null && d <= 14 ? 'warn' : 'ok', days: d };
  }
  return { text: 'Expiry unknown — refresh attempted weekly', level: 'idle' };
}
function igTokenCard(req, sess, def) {
  const acc = findIgDirectAccount(def.key);
  const direct = isIgDirect(acc);
  const o = (acc && acc.oauth) || {};
  const ia = (acc && acc.igApi) || {};
  const h = acc && direct ? accountHealth(acc) : null;
  const id = 'ig-' + def.key;
  let status;
  if (!direct) status = '<span class="pill idle"><span class="dot idle" aria-hidden="true"></span>Not connected</span>';
  else if (ia.reconnectNeeded) status = '<span class="pill bad"><span class="dot bad" aria-hidden="true"></span>Reconnect needed</span>';
  else status = '<span class="pill ok"><span class="dot ok" aria-hidden="true"></span>Connected · @' + esc(ia.verifiedUsername || acc.username) + ' verified</span>';
  const rows = [];
  if (direct) {
    const ex = expiryText(o);
    const age = Math.max(0, Math.floor((Date.now() - (Date.parse(o.tokenSavedAt || '') || Date.now())) / 864e5));
    rows.push(['Host', esc(HOST_LABEL[o.tokenHost] || o.tokenHost) + (o.tokenVia ? ' · ' + esc(VIA_LABEL[o.tokenVia] || o.tokenVia) : '')]);
    rows.push(['Verified', '@' + esc(ia.verifiedUsername || acc.username) + ' · ' + esc(fmtDate(ia.verifiedAt))]);
    rows.push(['Token', 'saved ' + esc(fmtDate(o.tokenSavedAt)) + ' (' + age + ' day' + (age === 1 ? '' : 's') + ' ago' + (o.tokenSource === 'env' ? ', from environment' : '') + ')' +
      (o.tokenRefreshedAt ? ' · refreshed ' + esc(fmtDate(o.tokenRefreshedAt)) : '') + (o.tokenLast4 ? ' · ends …' + esc(o.tokenLast4) : '')]);
    rows.push(['Expiry', '<span class="text-' + ex.level + '">' + esc(ex.text) + '</span>']);
    if (o.tokenScopes && o.tokenScopes.length) rows.push(['Permissions', o.tokenScopes.map((s) => '<code>' + esc(s) + '</code>').join(' ')]);
    rows.push(['Last sync', ia.lastSuccessAt ? esc(fmtDate(ia.lastSuccessAt)) + (ia.lastResult ? '<div class="small">' + esc(ia.lastResult) + '</div>' : '') : 'Not synced yet — press Sync now or Refresh all']);
    if (acc.followers !== null && acc.followers !== undefined) rows.push(['Followers', '<span class="num">' + esc(fmtFull(acc.followers)) + '</span>']);
  } else if (acc && o.tokenDisconnectedAt) {
    rows.push(['History', 'Token removed ' + esc(fmtDate(o.tokenDisconnectedAt)) + '. Videos, snapshots and followers are kept.']);
  }
  const alerts = [];
  if (direct) {
    const ex = expiryText(o);
    if (ex.level === 'bad' || ex.level === 'warn') {
      alerts.push('<div class="notice ' + (ex.level === 'bad' ? 'bad' : 'warn') + '">' + icon('alert') + '<div><b>Token ' + (ex.days !== undefined && ex.days >= 0 ? 'expires in ' + ex.days + ' day' + (ex.days === 1 ? '' : 's') : 'has expired') + '.</b> ' +
        'Regenerate in Meta app › Instagram › API setup › Generate token, then paste it here.' + (o.tokenHost === 'instagram' ? ' (Automatic weekly refresh is attempted first.)' : '') + '</div></div>');
    }
    if (h && h.stale) alerts.push('<div class="notice warn">' + icon('clock') + '<div><b>' + esc(h.label) + '.</b> No successful sync for over 48 hours; older numbers are still shown.</div></div>');
    if (ia.lastError) alerts.push('<div class="notice ' + (ia.lastErrorKind === 'auth' ? 'bad' : 'warn') + '">' + icon('alert') + '<div>' + esc(ia.lastError) + (ia.lastErrorAt ? '<div class="small">' + esc(fmtDate(ia.lastErrorAt)) + '</div>' : '') + '</div></div>');
    if (o.tokenRefreshError) alerts.push('<div class="notice warn">' + icon('info') + '<div>' + esc(o.tokenRefreshError) + '</div></div>');
    for (const w of (ia.warnings || []).slice(0, 3)) alerts.push('<div class="notice info">' + icon('info') + '<div>' + esc(w) + '</div></div>');
  }
  const pic = acc && safeUrl(acc.profilePicture);
  return '<article class="ig-card brand-' + def.brand + '" id="' + id + '" aria-labelledby="' + id + '-title">' +
    '<div class="ig-head"><span class="ig-avatar" aria-hidden="true">' + (pic ? '<img src="' + esc(pic) + '" alt="" referrerpolicy="no-referrer" onerror="this.remove()">' : '') + icon('instagram') + '</span>' +
    '<div class="ig-title"><h3 id="' + id + '-title">@' + esc(def.key) + '</h3><span class="small">' + esc(def.label) + ' · ' + (def.language === 'hindi' ? 'Hindi' : 'English') + '</span></div>' + status + '</div>' +
    (rows.length ? '<dl class="ig-meta">' + rows.map((r) => '<div><dt>' + esc(r[0]) + '</dt><dd>' + r[1] + '</dd></div>').join('') + '</dl>' : '<p class="small">No token saved. Paste the token generated for @' + esc(def.key) + ' — it is tested against Meta and saved only if Meta reports this exact username.</p>') +
    alerts.join('') +
    '<form class="ig-form" method="post" action="' + u(req, '/settings/instagram-token/save') + '" autocomplete="off">' + csrfField(sess) +
    '<input type="hidden" name="account" value="' + esc(def.key) + '">' +
    '<label for="' + id + '-token">' + (direct ? 'Replace token' : 'Access token') + '</label>' +
    '<input id="' + id + '-token" name="token" type="password" required minlength="40" maxlength="4096" autocomplete="off" autocapitalize="off" spellcheck="false" data-secret data-lpignore="true" data-1p-ignore placeholder="paste token — stored encrypted, never shown again">' +
    '<div class="ig-actions"><button type="submit">' + icon('shield') + ' Save &amp; test</button></div></form>' +
    (direct ? '<div class="ig-actions secondary"><form class="inline" method="post" action="' + u(req, '/settings/instagram-token/sync') + '">' + csrfField(sess) + '<input type="hidden" name="account" value="' + esc(def.key) + '"><button class="ghost" type="submit">' + icon('refresh') + ' Sync now</button></form>' +
      '<form class="inline" method="post" action="' + u(req, '/settings/instagram-token/disconnect') + '" onsubmit="return confirm(\'Remove the stored token for @' + esc(def.key) + '? Videos, snapshots and followers are kept.\')">' + csrfField(sess) +
      '<input type="hidden" name="account" value="' + esc(def.key) + '"><button class="danger" type="submit">Disconnect</button></form></div>' : '') +
    '</article>';
}
function pageSettings(req, sess) {
  const cfg = db.oauthConfig;
  const origin = publicOrigin(req);
  let html = '<nav class="settings-nav" aria-label="Settings sections"><a href="#instagram-api">Instagram API</a><a href="#zernio">Zernio</a><a href="#agents">Muse agents</a><a href="#oauth">OAuth</a><a href="#backup">Sync &amp; backup</a><a href="#password">Password</a></nav>';
  // Instagram direct API
  html += '<h2 id="instagram-api">Instagram direct API (paste token)</h2><p class="muted">Meta app › Instagram › API setup › <b>Generate token</b> for each account, then paste it into that account’s card and press <b>Save &amp; test</b>. ' +
    'The server tries graph.instagram.com and graph.facebook.com and saves the token only if Meta reports the card’s exact @username. Tokens are encrypted at rest (AES-256-GCM), never shown again, never sent to the browser. ' +
    'Disconnect removes the token only; history stays. Max 10 tests per hour per session.</p>' +
    '<div class="ig-grid">' + IG_DIRECT_ACCOUNTS.map((d) => igTokenCard(req, sess, d)).join('') + '</div>';
  // Zernio
  html += '<h2 id="zernio">Zernio connections</h2><p class="muted">Create a <b>read-only</b> API key at ' +
    '<a href="https://zernio.com/dashboard/api-keys" target="_blank" rel="noopener noreferrer">zernio.com/dashboard/api-keys</a>. ' +
    'Add one connection per Zernio workspace (e.g. English here; a Hindi key only if that workspace is yours to connect — otherwise your second Muse pushes data with its agent key below). ' +
    'Keys are encrypted at rest and never shown again.</p>';
  if (db.zernioConnections.length) {
    html += '<div class="tblwrap"><table><thead><tr><th>Label</th><th>Default language</th><th>Key</th><th>Last sync</th><th>Result / error</th><th>Actions</th></tr></thead><tbody>' +
      db.zernioConnections.map((c) => '<tr><td><b>' + esc(c.label) + '</b></td><td>' + langTag(c.defaultLanguage) + '</td>' +
        '<td>…' + esc(c.apiKeyLast4 || '') + '</td><td class="small">' + esc(fmtDate(c.lastSyncAt)) + '</td>' +
        '<td>' + esc(c.lastResult || '—') + (c.lastError ? '<div class="small text-warn">' + esc(c.lastError) + '</div>' : '') + '</td>' +
        '<td class="actions"><form class="inline" method="post" action="' + u(req, '/settings/zernio/' + c.id + '/test') + '">' + csrfField(sess) + '<button class="ghost">Test</button></form> ' +
        '<form class="inline" method="post" action="' + u(req, '/settings/zernio/' + c.id + '/sync') + '">' + csrfField(sess) + '<button>Sync now</button></form> ' +
        '<form class="inline" method="post" action="' + u(req, '/settings/zernio/' + c.id + '/delete') + '" onsubmit="return confirm(\'Delete this connection? Synced history is kept; its accounts are marked disconnected.\')">' +
        csrfField(sess) + '<button class="danger">Delete</button></form></td></tr>').join('') +
      '</tbody></table></div>';
  }
  html += '<div class="card"><h3>Add Zernio connection</h3>' +
    '<form method="post" action="' + u(req, '/settings/zernio/add') + '">' + csrfField(sess) +
    '<label for="z-label">Label</label><input id="z-label" name="label" required maxlength="80" placeholder="English (Dusk Facts)">' +
    '<label for="z-lang">Default language for its accounts</label><select id="z-lang" name="defaultLanguage"><option value="english">English</option><option value="hindi">Hindi</option><option value="other">Other</option></select>' +
    '<label for="z-key">Zernio API key (read-only)</label><input id="z-key" name="apiKey" type="password" required autocomplete="off" data-secret placeholder="paste key — stored encrypted">' +
    '<p class="form-actions"><button type="submit">Add connection</button></p></form></div>';
  // Agents
  html += '<h2 id="agents">Muse agent integrations</h2><p class="muted">Each Muse gets its own revocable key. Agents report publishing events and can push full analytics ' +
    '(this is how the Hindi Muse, with its own accounts, feeds this dashboard — no passwords or platform tokens are ever sent). ' +
    'Endpoint base: <code id="agent-endpoint">' + esc(origin + baseOf(req)) + '/api/agent/</code> <button type="button" class="copy-inline" data-copy-target="agent-endpoint">' + icon('copy') + ' Copy</button></p>';
  if (db.agents.length) {
    html += '<div class="tblwrap"><table><thead><tr><th>Agent</th><th>Key</th><th>Last used</th><th>Status</th><th>Actions</th></tr></thead><tbody>' +
      db.agents.map((a) => '<tr><td><b>' + esc(a.name) + '</b></td><td><code>' + esc(a.keyPrefix) + '…</code></td>' +
        '<td class="small">' + esc(fmtDate(a.lastUsedAt)) + '</td><td>' + (a.revoked ? '<span class="tag bad">revoked</span>' : '<span class="tag ok">active</span>') + '</td>' +
        '<td class="actions">' + (a.revoked ? '' : '<form class="inline" method="post" action="' + u(req, '/settings/agents/' + a.id + '/revoke') + '" onsubmit="return confirm(\'Revoke this agent key immediately?\')">' + csrfField(sess) + '<button class="danger">Revoke</button></form> ') +
        '<form class="inline" method="post" action="' + u(req, '/settings/agents/' + a.id + '/regenerate') + '" onsubmit="return confirm(\'Generate a new key? The old key stops working immediately.\')">' +
        csrfField(sess) + '<button class="ghost">Regenerate</button></form></td></tr>').join('') +
      '</tbody></table></div>';
  }
  html += '<div class="card"><h3>Add agent</h3><form method="post" action="' + u(req, '/settings/agents/add') + '">' + csrfField(sess) +
    '<label for="ag-name">Agent name</label><input id="ag-name" name="name" required maxlength="80" placeholder="English Muse">' +
    '<p class="form-actions"><button type="submit">Create agent key</button></p><p class="small">The key is shown once. Store it in that Muse’s secure storage, not in chat.</p></form></div>';
  // OAuth
  html += '<h2 id="oauth">Direct platform OAuth (optional)</h2><p class="muted">Only needed if you want analytics straight from Google/Meta instead of (or besides) Zernio. ' +
    'You register your own developer apps; this dashboard never asks for account passwords. The Meta app secret also enables automatic refresh of graph.facebook.com Instagram tokens.</p>' +
    '<div class="grid2"><div class="card"><h3>YouTube (Google)</h3>' +
    '<p class="small">Google Cloud Console → enable <b>YouTube Data API v3</b> + <b>YouTube Analytics API</b> → OAuth consent screen → Web application client. ' +
    'Authorized redirect URI:<br><code id="google-callback">' + esc(origin + u(req, '/oauth/google/callback')) + '</code> <button type="button" class="copy-inline" data-copy-target="google-callback">' + icon('copy') + ' Copy</button></p>' +
    '<p class="small">Client secret configured: <b>' + (cfg.googleClientSecretEnc ? 'yes' : 'no') + '</b></p>' +
    (cfg.googleClientId && cfg.googleClientSecretEnc
      ? '<p class="rowflex"><a class="btn" href="' + u(req, '/oauth/google/start?language=english') + '">Connect YouTube (English)</a> ' +
        '<a class="btn ghost" href="' + u(req, '/oauth/google/start?language=hindi') + '">Connect YouTube (Hindi)</a></p>'
      : '<p class="small">Save the Google client ID/secret below first, then connect buttons appear.</p>') +
    '</div><div class="card"><h3>Instagram (Meta OAuth)</h3>' +
    '<p class="small">Meta for Developers → create app → add Instagram / Facebook Login. Valid OAuth redirect URI:<br><code id="meta-callback">' +
    esc(origin + u(req, '/oauth/meta/callback')) + '</code> <button type="button" class="copy-inline" data-copy-target="meta-callback">' + icon('copy') + ' Copy</button><br>Instagram account must be Business/Creator linked to a Facebook Page. For tokens generated in the App Dashboard, use the Instagram API cards above instead.</p>' +
    '<p class="small">App secret configured: <b>' + (cfg.metaAppSecretEnc ? 'yes' : 'no') + '</b></p>' +
    (cfg.metaAppId && cfg.metaAppSecretEnc
      ? '<p class="rowflex"><a class="btn" href="' + u(req, '/oauth/meta/start?language=english') + '">Connect Instagram (English)</a> ' +
        '<a class="btn ghost" href="' + u(req, '/oauth/meta/start?language=hindi') + '">Connect Instagram (Hindi)</a></p>'
      : '<p class="small">Save the Meta app ID/secret below first, then connect buttons appear.</p>') +
    '</div></div>' +
    '<div class="card"><h3>OAuth app credentials</h3>' +
    '<form method="post" action="' + u(req, '/settings/oauth/save') + '">' + csrfField(sess) +
    '<label for="o-gid">Google OAuth client ID</label><input id="o-gid" name="googleClientId" value="' + esc(cfg.googleClientId || '') + '" autocomplete="off">' +
    '<label for="o-gsec">Google OAuth client secret ' + (cfg.googleClientSecretEnc ? '(leave blank to keep existing)' : '') + '</label><input id="o-gsec" name="googleClientSecret" type="password" autocomplete="off" data-secret>' +
    '<label for="o-mid">Meta app ID</label><input id="o-mid" name="metaAppId" value="' + esc(cfg.metaAppId || '') + '" autocomplete="off">' +
    '<label for="o-msec">Meta app secret ' + (cfg.metaAppSecretEnc ? '(leave blank to keep existing)' : '') + '</label><input id="o-msec" name="metaAppSecret" type="password" autocomplete="off" data-secret>' +
    '<p class="form-actions"><button type="submit">Save credentials</button></p></form></div>';
  // Sync + backup + password
  html += '<h2 id="backup">Sync &amp; backup</h2><div class="card">' +
    '<p class="muted">Last global sync: ' + esc(fmtDate(db.settings.lastGlobalSyncAt)) + '</p>' +
    (db.settings.lastGlobalSyncSummary ? '<details class="metric-detail"><summary><span>Last sync summary</span>' + icon('chevron') + '</summary><ul class="summary-list">' +
      String(db.settings.lastGlobalSyncSummary).split('; ').map((s) => '<li class="' + (/FAILED/.test(s) ? 'text-bad' : /skipped|reconnect|rate limit/i.test(s) ? 'text-warn' : '') + '">' + esc(s) + '</li>').join('') + '</ul></details>' : '') +
    '<form method="post" action="' + u(req, '/settings/sync-interval') + '" class="rowflex">' + csrfField(sess) +
    '<div><label for="sync-hours">Auto-sync interval (hours, 0 = off)</label><input id="sync-hours" name="hours" type="number" min="0" max="168" step="1" value="' + esc(db.settings.syncIntervalHours) + '"></div>' +
    '<button class="ghost align-end" type="submit">Save interval</button></form>' +
    '<div class="rowflex spaced"><form class="inline" method="post" action="' + u(req, '/sync/all') + '">' + csrfField(sess) +
    '<button type="submit">' + icon('refresh') + ' Refresh all now</button></form> ' +
    '<a class="btn ghost" href="' + u(req, '/settings/backup') + '">' + icon('download') + ' Download database backup (JSON)</a></div>' +
    '<p class="small">Daily backups are kept automatically in <code>analytics-data/backups/</code> (14 days). The backup contains encrypted keys/tokens and password hashes — store it privately. ' +
    'Keep <code>analytics-data/secret.txt</code> with it: without that secret, encrypted keys/tokens cannot be decrypted.</p></div>' +
    '<h2 id="password">Admin password</h2><div class="card"><p><a class="btn ghost" href="' + u(req, '/change-password') + '">Change password</a></p>' +
    '<p class="small">Public registration is disabled. There is one admin account: <code>' + esc(db.admin.username) + '</code>.</p></div>';
  return layout(req, sess, 'Settings', 'Settings', html);
}
function pageLogin(req, error, csrfToken) {
  return '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">' +
    '<meta name="color-scheme" content="dark light"><meta name="robots" content="noindex,nofollow"><title>Sign in — Dusk Facts Analytics</title>' + THEME_INIT + '<style>' + CSS + '</style></head><body class="auth-body">' +
    '<div class="auth-page"><div class="auth-visual">' + brand(req) + '<div><div class="visual-glyph">' + icon('logo') + '</div><p class="visual-title">Every reel.<br>One clear view.</p><p>Followers, views and reach for Dusk, Twilight, Midnight and Dusk Facts IN in one private dashboard.</p>' +
    '<div class="brand-swatches" aria-hidden="true"><span class="sw brand-dusk"></span><span class="sw brand-twilight"></span><span class="sw brand-midnight"></span><span class="sw brand-hindi"></span></div></div><div class="auth-footer">' + icon('shield') + ' Private analytics workspace</div></div>' +
    '<main class="auth-main" id="main-content">' + themeButton() + '<div class="login"><div class="auth-mobile-brand">' + brand(req) + '</div><h1>Sign in</h1><p class="muted">Use your administrator account to continue.</p>' +
    (error ? '<div class="notice bad" role="alert">' + icon('alert') + '<div>' + esc(error) + '</div></div>' : '') +
    '<div class="card glass"><form method="post" action="' + u(req, '/login') + '"><input type="hidden" name="_csrf" value="' + esc(csrfToken) + '">' +
    '<label for="login-user">Username</label><input id="login-user" name="username" autocomplete="username" required>' +
    '<label for="login-password">Password</label><input id="login-password" name="password" type="password" autocomplete="current-password" required>' +
    '<p class="form-actions"><button type="submit" class="wide">Sign in ' + icon('arrow') + '</button></p></form></div><p class="small">Access is restricted to the dashboard administrator.</p></div></main></div><script>' + CLIENT + '</script></body></html>';
}
function pageChangePassword(req, sess, error, forced) {
  const body =
    (forced ? '<div class="notice warn">' + icon('alert') + '<div>This is your first login with a temporary password. Choose your own password to continue.</div></div>' : '') +
    (error ? '<div class="notice bad">' + icon('alert') + '<div>' + esc(error) + '</div></div>' : '') +
    '<div class="card narrow"><form method="post" action="' + u(req, '/change-password') + '">' + csrfField(sess) +
    '<label for="pw-cur">Current password</label><input id="pw-cur" name="current" type="password" autocomplete="current-password" required>' +
    '<label for="pw-new">New password (min 10 characters)</label><input id="pw-new" name="next" type="password" autocomplete="new-password" required minlength="10">' +
    '<label for="pw-rep">Repeat new password</label><input id="pw-rep" name="repeat" type="password" autocomplete="new-password" required>' +
    '<p class="form-actions"><button type="submit">Save password</button></p></form></div>';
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
        const shortTok = await fetchJson('https://graph.facebook.com/' + GRAPH_VERSION + '/oauth/access_token?client_id=' +
          encodeURIComponent(cfg.metaAppId) + '&client_secret=' + encodeURIComponent(decryptSecret(cfg.metaAppSecretEnc) || '') +
          '&redirect_uri=' + encodeURIComponent(publicOrigin(req) + u(req, '/oauth/meta/callback')) +
          '&code=' + encodeURIComponent(q.code), {}, 'Meta token');
        let accessToken = shortTok.access_token, expiresIn = shortTok.expires_in;
        try {
          const longTok = await fetchJson('https://graph.facebook.com/' + GRAPH_VERSION + '/oauth/access_token?grant_type=fb_exchange_token&client_id=' +
            encodeURIComponent(cfg.metaAppId) + '&client_secret=' + encodeURIComponent(decryptSecret(cfg.metaAppSecretEnc) || '') +
            '&fb_exchange_token=' + encodeURIComponent(accessToken), {}, 'Meta long-lived token');
          if (longTok.access_token) { accessToken = longTok.access_token; expiresIn = longTok.expires_in || expiresIn; }
        } catch (e) { /* keep short-lived token; expiry is recorded */ }
        const pages = await graphRequest('facebook', '/me/accounts',
          { fields: 'id,name,access_token,instagram_business_account{id,username,name,profile_picture_url,followers_count}' }, accessToken, { label: 'Meta pages' });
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
      flashes.set(sess.idHash, 'OAuth connection failed: ' + esc(scrubSecrets(e.message)));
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
        if (syncInProgress) return flashGo('A sync is already running — progress is shown in the header.', '/');
        // Long syncs continue in the background instead of hitting proxy timeouts.
        const job = syncAll();
        job.catch((e) => console.error('[analytics] sync failed:', scrubSecrets(e && e.message)));
        const r = await awaitOrBackground(job, SYNC_WAIT_MS);
        if (r === BACKGROUND) return flashGo('Refresh all is running in the background. The header shows progress and this page reloads when it finishes; the summary also goes to Activity.', '/');
        return flashGo(r.skipped ? esc(r.message)
          : 'Sync finished: ' + esc(r.summary.join('; ') || 'nothing connected yet'), '/');
      }
      if (pathname === '/settings/instagram-token/save' || pathname === '/settings/instagram-token/sync' ||
          pathname === '/settings/instagram-token/disconnect') {
        const def = igDef(body.account);
        const back = '/settings#' + (def ? 'ig-' + def.key : 'instagram-api');
        if (!def) return flashGo('Unknown Instagram account.', '/settings#instagram-api');
        if (pathname.endsWith('/save')) {
          const pasted = body.token;
          body.token = null; // drop the reference early; never logged or echoed
          if (syncInProgress) return flashGo('A sync is running — try again when it finishes. Nothing was saved.', back);
          if (!igSaveAllowed(sess)) return flashGo('Too many token tests from this session (max ' + IG_SAVE_LIMIT + ' per hour). Nothing was saved — try again later.', back);
          const r = await saveIgDirectToken(def.key, pasted, 'settings');
          if (!r.ok) return flashGo(esc(r.message), back);
          return flashGo('Saved: token verified for <b>@' + esc(r.username) + '</b> on ' + esc(HOST_LABEL[r.host]) +
            ' and stored encrypted. Press <b>Sync now</b> on its card or <b>Refresh all</b> to pull analytics.', back);
        }
        const acc = findIgDirectAccount(def.key);
        if (pathname.endsWith('/disconnect')) {
          if (!acc || !acc.oauth || !acc.oauth.accessTokenEnc) return flashGo('No token stored for @' + esc(def.key) + '.', back);
          disconnectIgDirect(acc);
          return flashGo('Token removed for @' + esc(def.key) + '. Videos, snapshots and followers are kept.', back);
        }
        if (!isIgDirect(acc)) return flashGo('No token saved for @' + esc(def.key) + ' yet — paste one first.', back);
        const wait = IG_MANUAL_COOLDOWN_MS - (Date.now() - (manualSyncAt.get(acc.id) || 0));
        if (wait > 0) return flashGo('Please wait ' + Math.ceil(wait / 1000) + ' s before syncing @' + esc(def.key) + ' again (60 s cooldown).', back);
        if (syncInProgress) return flashGo('A sync is already running — progress is shown in the header.', back);
        manualSyncAt.set(acc.id, Date.now());
        beginSync('Instagram @' + def.key);
        const job = syncInstagramDirect(acc, { manual: true, ignoreBackoff: false }).finally(endSync);
        job.catch(() => {}); // outcome is recorded on the account card
        let r;
        try { r = await awaitOrBackground(job, SYNC_WAIT_MS); }
        catch (e) { return flashGo((e.igSkip ? 'Sync skipped for @' : 'Sync failed for @') + esc(def.key) + ': ' + esc(scrubSecrets(e.message)), back); }
        if (r === BACKGROUND) return flashGo('Sync for @' + esc(def.key) + ' is running in the background; this page reloads when it finishes.', back);
        return flashGo('Instagram API synced @' + esc(def.key) + ': ' + esc(igResultLine(r.media)) +
          (r.warnings && r.warnings.length ? '<br><span class="small">' + esc(r.warnings.join(' ')) + '</span>' : ''), back);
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
          const wait = IG_MANUAL_COOLDOWN_MS - (Date.now() - (manualSyncAt.get(acc.id) || 0));
          if (wait > 0) return flashGo('Please wait ' + Math.ceil(wait / 1000) + ' s before syncing ' + esc(accountLabel(acc)) + ' again (60 s cooldown).', '/accounts');
          manualSyncAt.set(acc.id, Date.now());
          if (isIgDirect(acc)) { // the pasted Instagram API token is the primary source for this account
            beginSync('Instagram ' + accountLabel(acc));
            const job = syncInstagramDirect(acc, { manual: true }).finally(endSync);
            job.catch(() => {}); // outcome is recorded on the account
            let r;
            try { r = await awaitOrBackground(job, SYNC_WAIT_MS); }
            catch (e) { return flashGo((e.igSkip ? 'Sync skipped: ' : 'Sync failed: ') + esc(scrubSecrets(e.message)), '/accounts'); }
            if (r === BACKGROUND) return flashGo('Sync for ' + esc(accountLabel(acc)) + ' is running in the background; this page reloads when it finishes.', '/accounts');
            return flashGo('Instagram API synced ' + esc(accountLabel(acc)) + ': ' + esc(igResultLine(r.media)) + '.', '/accounts');
          }
          beginSync('Sync ' + accountLabel(acc));
          try {
            if (acc.zernioConnectionId) {
              const conn = db.zernioConnections.find((c) => c.id === acc.zernioConnectionId);
              if (!conn) throw new Error('Its Zernio connection was deleted — re-add it in Settings.');
              const r = await syncZernioConnection(conn);
              return flashGo('Synced via Zernio: ' + r.accounts + ' accounts, ' + r.videos + ' videos.', '/accounts');
            }
            if (acc.oauth && acc.oauth.channelId) { const r = await syncYouTubeAccount(acc); return flashGo('YouTube synced: ' + r.videos + ' videos.', '/accounts'); }
            if (acc.oauth && acc.oauth.igUserId && (acc.oauth.pageTokenEnc || acc.oauth.accessTokenEnc)) { const r = await syncInstagramLegacy(acc); return flashGo('Instagram synced: ' + r.videos + ' videos.', '/accounts'); }
            return flashGo('Nothing to sync for this account yet — connect it via Zernio/OAuth or an Instagram API token in Settings, or let an agent push analytics.', '/accounts');
          } catch (e) {
            if (!e.handled) { acc.lastError = clampStr(scrubSecrets(e.message), 500); saveDb(); }
            return flashGo('Sync failed: ' + esc(scrubSecrets(e.message)), '/accounts');
          } finally { endSync(); }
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
        beginSync('Zernio · ' + conn.label);
        try {
          const r = await syncZernioConnection(conn);
          return flashGo('Zernio sync done: ' + r.accounts + ' accounts, ' + r.videos + ' videos' +
            (r.errors.length ? ' — warnings: ' + esc(r.errors.join(' | ')) : ''), '/settings');
        } catch (e) {
          conn.lastError = clampStr(e.message, 500); saveDb();
          return flashGo('Zernio sync failed: ' + esc(e.message), '/settings');
        } finally { endSync(); }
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
      console.error('[analytics] POST error:', scrubSecrets(e && e.message));
      return sendHtml(res, e.status || 500, layout(req, sess, 'Error', '',
        '<div class="notice bad">' + esc(scrubSecrets(e.message || 'Something went wrong.')) + '</div>'));
    }
  }

  // GET pages
  if (pathname === '/sync/status') { // admin-only (behind the session check); no secrets
    return sendJson(res, 200, { ok: true, running: !!syncState.running, label: syncState.label, step: syncState.step,
      startedAt: syncState.startedAt, finishedAt: syncState.finishedAt, lastGlobalSyncAt: db.settings.lastGlobalSyncAt || null });
  }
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
    getDb: () => db, saveDb: () => saveDb(), upsertAccount, upsertVideo, DATA_DIR, DB_PATH,
    // Instagram direct API + redesign helpers (used by the self-test)
    GRAPH_VERSION, IG_DIRECT_ACCOUNTS, graphRequest, graphErrorKind, scrubSecrets, normalizeIgToken, probeIgToken,
    saveIgDirectToken, disconnectIgDirect, syncInstagramDirect, syncInstagramAccount, syncAll, maybeRefreshIgToken,
    igRefreshDue, isIgDirect, findIgDirectAccount, parseMediaInsights, fetchIgAccountInsights, igShortcode,
    pruneSnapshots, importIgEnvTokens, syncState: () => Object.assign({}, syncState), fmtNum, istDayKey
  }
};
