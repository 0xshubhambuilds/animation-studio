#!/usr/bin/env node
'use strict';
/*
 * Self-test for analytics.js + analytics-ui.js (Instagram direct API + redesign).
 * Dependency-free. No network: global fetch is replaced by a mock of
 * graph.instagram.com, graph.facebook.com, Zernio and Google. Every scenario
 * uses its own temporary ANALYTICS_DATA_DIR created under this folder (or
 * SELFTEST_TMP) and removed at the end. All tokens are random fakes.
 *
 *   node selftest/analytics-selftest.js [--report FILE]
 *   ANALYTICS_DIR=<dir with analytics.js>   (default: parent folder)
 *   BASELINE_ANALYTICS=<old analytics.js>   (optional rollback check)
 */
const fs = require('fs');
const path = require('path');
const http = require('http');
const crypto = require('crypto');
const assert = require('assert');

const ROOT = path.resolve(process.env.ANALYTICS_DIR || path.join(__dirname, '..'));
const TMP_BASE = path.resolve(process.env.SELFTEST_TMP || __dirname);
const TMP = fs.mkdtempSync(path.join(TMP_BASE, '.tmp-selftest-'));
const ADMIN_PW = 'selftest-password-' + crypto.randomBytes(4).toString('hex');
const realFetch = globalThis.fetch;
const DAY = 864e5;

// ---------------------------------------------------------------- tiny test runner
const results = [];
let section = 'setup';
async function t(name, fn) {
  try { await fn(); results.push({ section, name, ok: true }); }
  catch (e) { results.push({ section, name, ok: false, detail: (e && (e.stack || e.message)) || String(e) }); }
}
const ok = (c, msg) => assert.ok(c, msg);
const eq = (a, b, msg) => assert.deepStrictEqual(a, b, msg);

// ---------------------------------------------------------------- log capture (tokens must never be logged)
const captured = [];
for (const lvl of ['log', 'warn', 'error', 'info']) {
  const orig = console[lvl].bind(console);
  console[lvl] = (...args) => { captured.push(args.map(String).join(' ')); if (process.env.SELFTEST_VERBOSE) orig(...args); };
}
const out = (s) => process.stdout.write(s + '\n');

// ---------------------------------------------------------------- fake tokens
const rnd = () => crypto.randomBytes(66).toString('base64url').replace(/[-_]/g, 'q');
const TOK = {
  IG_DUSK: 'IGAA' + rnd(), IG_DUSK_CASE: 'IGAA' + rnd(), IG_WRONG: 'IGAA' + rnd(), IG_NOPERM: 'IGAA' + rnd(),
  FB_TWI: 'EAAB' + rnd(), FB_PAGES: 'EAAB' + rnd(), FB_MULTI: 'EAAB' + rnd(), FB_EMPTY: 'EAAB' + rnd(),
  EXPIRED: 'IGAA' + rnd(), RATE: 'IGAA' + rnd(), NET: 'IGAA' + rnd(),
  IG_HINDI: 'IGAA' + rnd(), IG_MID: 'IGAA' + rnd(), LEGACY_PAGE: 'EAAB' + rnd(), REFRESHED: 'IGAA' + rnd(),
  FB_USER_EXP: 'EAAB' + rnd(), FB_EXCHANGED: 'EAAB' + rnd()
};
const ALL_TOKENS = () => Object.values(TOK).concat(dynamicTokens);
const dynamicTokens = [];

// ---------------------------------------------------------------- Graph / Zernio / Google mock
const IGACC = {
  '1784100000000001': { username: 'theduskfacts', name: 'Dusk Facts', followers: 48210 },
  '1784100000000002': { username: 'thetwilightfacts', name: 'Twilight Facts', followers: 21740 },
  '1784100000000003': { username: 'themidnightmechanics', name: 'Midnight Mechanics', followers: 9630 },
  '1784100000000004': { username: 'duskfactsin', name: 'Dusk Facts IN', followers: 15880 },
  '1784100000000009': { username: 'someoneelse', name: 'Someone', followers: 10 },
  '1784100000000005': { username: 'legacy_page_ig', name: 'Legacy', followers: 77 }
};
const IG_HOST_TOKENS = { // token -> IG professional account id (graph.instagram.com)
  [TOK.IG_DUSK]: '1784100000000001', [TOK.IG_DUSK_CASE]: '1784100000000001', [TOK.IG_WRONG]: '1784100000000009',
  [TOK.IG_HINDI]: '1784100000000004', [TOK.IG_MID]: '1784100000000003', [TOK.REFRESHED]: '1784100000000001'
};
const FB_HOST_TOKENS = { // token -> what graph.facebook.com can see
  [TOK.FB_TWI]: { type: 'SYSTEM_USER', assigned: ['1784100000000002'], expires_at: 0, scopes: ['instagram_basic', 'instagram_manage_insights'] },
  [TOK.FB_PAGES]: { type: 'USER', pages: [{ id: 'pg3', ig: '1784100000000003' }, { id: 'pg0', ig: null }], expires_at: Math.floor(Date.now() / 1000) + 50 * 86400, scopes: ['instagram_basic', 'pages_show_list', 'instagram_manage_insights'] },
  [TOK.FB_MULTI]: { type: 'SYSTEM_USER', assigned: ['1784100000000001', '1784100000000004'], expires_at: 0 },
  [TOK.FB_EMPTY]: { type: 'SYSTEM_USER', assigned: [], expires_at: 0 },
  [TOK.LEGACY_PAGE]: { type: 'PAGE', pageIg: '1784100000000005', expires_at: 0 },
  [TOK.FB_USER_EXP]: { type: 'USER', pages: [{ id: 'pg4', ig: '1784100000000004' }], expires_at: Math.floor(Date.now() / 1000) + 5 * 86400 },
  [TOK.FB_EXCHANGED]: { type: 'USER', pages: [{ id: 'pg4', ig: '1784100000000004' }], expires_at: Math.floor(Date.now() / 1000) + 60 * 86400 }
};
const mock = {
  calls: [], inflight: 0, maxInflight: 0, delayMs: 0,
  media: {},            // igId -> [media]
  faults: {},           // token -> { profile, media, mediaInsights429After, accountBadMetric, accountMissing, allInsightsPerm, refresh }
  mediaInsightCalls: 0
};
function makeMedia(prefix, n, opts) {
  const o = opts || {};
  const list = [];
  for (let i = 0; i < n; i++) {
    const kind = o.kinds ? o.kinds[i % o.kinds.length] : (i % 3 === 1 ? 'FEED' : 'REELS');
    list.push({ id: prefix + 'm' + i, caption: (o.caption || 'Fact') + ' ' + i + '\nsecond line',
      media_type: kind === 'FEED' ? 'IMAGE' : kind === 'STORY' ? 'IMAGE' : 'VIDEO', media_product_type: kind,
      permalink: 'https://www.instagram.com/' + (kind === 'FEED' ? 'p' : 'reel') + '/' + prefix + 'mC0DE' + i + '/',
      thumbnail_url: kind === 'REELS' ? 'https://cdn.example.test/' + prefix + i + '.jpg' : undefined,
      media_url: 'https://cdn.example.test/' + prefix + i + (kind === 'REELS' ? '.mp4' : '.jpg'),
      timestamp: new Date(Date.now() - (o.ageDays ? o.ageDays(i) : i * 2 + 0.5) * DAY).toISOString().replace('Z', '+0000').replace(/\.\d{3}/, ''),
      like_count: 100 + i, comments_count: 10 + i,
      _flags: (o.flags && o.flags(i)) || {} });
  }
  return list;
}
function resetMedia() {
  mock.media = {
    '1784100000000001': makeMedia('d', 9, { flags: (i) => (i === 2 ? { oldFormat: true } : i === 4 ? { basicOnly: true } : i === 5 ? { notEnough: true } : i === 6 ? { missing: ['shares'] } : {}) }),
    '1784100000000002': makeMedia('t', 4),
    '1784100000000003': makeMedia('n', 6),
    '1784100000000004': makeMedia('h', 5),
    '1784100000000005': makeMedia('L', 3)
  };
  mock.media['1784100000000001'].push(Object.assign(makeMedia('ds', 1, { kinds: ['STORY'] })[0], { id: 'dstory' }));
}
resetMedia();
const J = (status, body, hdrs) => new Response(JSON.stringify(body), { status: status, headers: Object.assign({ 'content-type': 'application/json' }, hdrs || {}) });
const gErr = (status, code, message, sub, hdrs) => J(status, { error: { message: message, type: 'OAuthException', code: code, error_subcode: sub, fbtrace_id: 'AbC' } }, hdrs);
const invalid = () => gErr(400, 190, 'Invalid OAuth access token - Cannot parse access token');
function profileOf(igId, fields) {
  const a = IGACC[igId];
  const outp = { id: igId };
  for (const f of String(fields || '').split(',')) {
    if (f === 'user_id') outp.user_id = igId;
    if (f === 'username') outp.username = a.username;
    if (f === 'name') outp.name = a.name;
    if (f === 'followers_count') outp.followers_count = a.followers;
    if (f === 'media_count') outp.media_count = (mock.media[igId] || []).length;
    if (f === 'profile_picture_url') outp.profile_picture_url = 'https://cdn.example.test/' + igId + '.jpg';
  }
  return outp;
}
function mediaListResponse(igId, q) {
  const list = mock.media[igId] || [];
  const limit = Math.min(50, Number(q.limit) || 25), start = Number(q.after || 0);
  const page = list.slice(start, start + limit).map((m) => { const c = Object.assign({}, m); delete c._flags; return c; });
  const more = start + limit < list.length;
  return J(200, { data: page, paging: { cursors: { before: String(start), after: String(start + limit) }, next: more ? 'https://graph.example.test/next?access_token=SHOULD_NOT_BE_FOLLOWED' : undefined } });
}
function findMedia(id) {
  for (const igId of Object.keys(mock.media)) { const m = mock.media[igId].find((x) => x.id === id); if (m) return { igId: igId, m: m }; }
  return null;
}
function mediaInsights(tok, mediaId, q) {
  const f = mock.faults[tok] || {};
  const hit = findMedia(mediaId);
  if (!hit) return gErr(400, 100, 'Unsupported get request.', 33);
  mock.mediaInsightCalls++;
  if (f.mediaInsights429After !== undefined) {
    f._n = (f._n || 0) + 1;
    if (f._n > f.mediaInsights429After) return gErr(429, 4, 'Application request limit reached', null, { 'retry-after': '120' });
  }
  if (f.allInsightsPerm) return gErr(403, 10, '(#10) Application does not have permission for this action');
  const metrics = String(q.metric || '').split(',');
  const flags = hit.m._flags || {};
  if (flags.notEnough) return gErr(400, 10, '(#10) Not enough viewers for the media to show insights');
  if (hit.m.media_product_type !== 'REELS' && metrics.some((x) => x.startsWith('ig_reels'))) return gErr(400, 100, '(#100) The Media Insights API does not support the ig_reels_avg_watch_time metric for this media product type.');
  if (flags.oldFormat && metrics.includes('total_interactions')) return gErr(400, 100, '(#100) metric total_interactions is not supported for this media');
  if (flags.basicOnly && metrics.includes('views')) return gErr(400, 100, '(#100) metric views is not available for this media');
  const n = Number(String(mediaId).replace(/\D/g, '')) || 1;
  const val = { views: 1000 * n + 7, reach: 700 * n, likes: 120 + n, comments: 12 + n, shares: 30 + n, saved: 9 + n, total_interactions: 171 + n,
    ig_reels_avg_watch_time: 24279, ig_reels_video_view_total_time: 97116000 };
  const data = metrics.filter((x) => val[x] !== undefined && !(flags.missing || []).includes(x))
    .map((x) => ({ name: x, period: 'lifetime', values: [{ value: val[x] }], id: mediaId + '/insights/' + x + '/lifetime' }));
  return J(200, { data: data });
}
function accountInsights(tok, igId, q) {
  const f = mock.faults[tok] || {};
  mock.lastAccountInsightsQuery = q;
  if (f.accountPerm) return gErr(403, 10, '(#10) Application does not have permission for this action');
  const metrics = String(q.metric || '').split(',');
  if (f.accountBadMetric && metrics.includes(f.accountBadMetric)) return gErr(400, 100, '(#100) metric[0] must be one of the following values: reach, ...');
  const base = { views: 820000, reach: 310000, accounts_engaged: 19000, total_interactions: 29000, likes: 21000, comments: 900, shares: 4100, saves: 2600 };
  const data = metrics.filter((m) => base[m] !== undefined && !(f.accountMissing || []).includes(m))
    .map((m) => ({ name: m, period: 'day', title: m, total_value: { value: base[m] }, id: igId + '/insights/' + m + '/day' }));
  return J(200, { data: data });
}
async function graphMock(host, u, tok, q) {
  const parts = u.pathname.split('/').filter(Boolean);
  if (/^v\d+\.\d+$/.test(parts[0])) parts.shift();
  const f = mock.faults[tok] || {};
  if (f.network) throw new TypeError('fetch failed');
  if (f.rate) return gErr(400, 4, 'Application request limit reached');
  if (host === 'graph.instagram.com') {
    if (tok === TOK.IG_NOPERM) return gErr(403, 10, '(#10) To use this endpoint, the app needs the instagram_business_basic permission');
    if (parts[0] === 'refresh_access_token') {
      if (!IG_HOST_TOKENS[tok]) return invalid();
      if (f.refresh === '190') return gErr(400, 190, 'Error validating access token: refresh not allowed', 460);
      const fresh = TOK.REFRESHED;
      IG_HOST_TOKENS[fresh] = IG_HOST_TOKENS[tok];
      return J(200, { access_token: fresh, token_type: 'bearer', expires_in: 5183944 });
    }
    const igId = IG_HOST_TOKENS[tok];
    if (!igId) return tok === TOK.EXPIRED ? gErr(400, 190, 'Error validating access token: Session has expired', 463) : invalid();
    if (f.profile === '190' && (parts[0] === 'me' && parts.length === 1)) return gErr(400, 190, 'Error validating access token: The user has not authorized application', 458);
    if (parts.length === 1 && parts[0] === 'me') return J(200, f.wrapData ? { data: [profileOf(igId, q.fields)] } : profileOf(igId, q.fields));
    if (parts[0] === igId && f.idNodeRefused) return gErr(400, 100, 'Unsupported get request. Object with ID does not exist', 33);
    if (parts[0] === 'me' && parts[1] === 'insights') return accountInsights(tok, igId, q);
    if (parts[0] === 'me' && parts[1] === 'media') return mediaListResponse(igId, q);
    if (parts[1] === 'insights' && parts[0] === igId) return accountInsights(tok, igId, q);
    if (parts[1] === 'media' && parts[0] === igId) { if (f.media === 'network') throw new TypeError('fetch failed'); return mediaListResponse(igId, q); }
    if (parts[1] === 'insights') return mediaInsights(tok, parts[0], q);
    return gErr(400, 100, 'Unsupported get request.', 33);
  }
  // graph.facebook.com
  if (parts[0] === 'oauth' && parts[1] === 'access_token') {
    if (q.grant_type === 'fb_exchange_token' && q.client_secret === 'selftest-app-secret' && FB_HOST_TOKENS[q.fb_exchange_token]) return J(200, { access_token: TOK.FB_EXCHANGED, token_type: 'bearer', expires_in: 5184000 });
    return gErr(400, 101, 'Error validating client secret.');
  }
  const fb = FB_HOST_TOKENS[tok];
  if (!fb) return tok === TOK.EXPIRED ? gErr(400, 190, 'Error validating access token: Session has expired', 463) : invalid();
  if (parts[0] === 'debug_token') return J(200, { data: { app_id: '1515076240665178', type: fb.type, is_valid: true, expires_at: fb.expires_at, scopes: fb.scopes || ['instagram_basic'] } });
  if (parts.length === 1 && parts[0] === 'me') {
    if (fb.type === 'PAGE') {
      const outp = { id: 'pgL', name: 'Legacy Page' };
      if (String(q.fields).includes('instagram_business_account')) outp.instagram_business_account = { id: fb.pageIg, username: IGACC[fb.pageIg].username };
      return J(200, outp);
    }
    if (String(q.fields).includes('instagram_business_account')) return gErr(400, 100, '(#100) Tried accessing nonexisting field (instagram_business_account) on node type (User)');
    return J(200, { id: 'u1', name: fb.type === 'SYSTEM_USER' ? 'System user' : 'Shubham' });
  }
  if (parts[0] === 'me' && parts[1] === 'assigned_instagram_accounts') {
    if (!fb.assigned) return gErr(400, 100, '(#100) Tried accessing nonexisting field (assigned_instagram_accounts) on node type (User)');
    return J(200, { data: fb.assigned.map((id) => ({ id: id, username: IGACC[id].username })) });
  }
  if (parts[0] === 'me' && parts[1] === 'accounts') {
    if (fb.type === 'PAGE') return gErr(400, 100, '(#100) Tried accessing nonexisting field (accounts) on node type (Page)');
    return J(200, { data: (fb.pages || []).map((p) => ({ id: p.id, name: 'Page ' + p.id, access_token: p.ig ? 'PAGE_TOKEN_' + p.id : undefined,
      instagram_business_account: p.ig ? { id: p.ig, username: IGACC[p.ig].username } : undefined })) });
  }
  const visible = (fb.assigned || []).concat((fb.pages || []).map((p) => p.ig).filter(Boolean)).concat(fb.pageIg ? [fb.pageIg] : []);
  if (IGACC[parts[0]]) {
    if (!visible.includes(parts[0])) return gErr(400, 100, 'Unsupported get request. Object with ID does not exist, cannot be loaded due to missing permissions', 33);
    if (parts.length === 1) { if (f.profile === '190') return gErr(400, 190, 'Error validating access token', 460); return J(200, profileOf(parts[0], q.fields)); }
    if (parts[1] === 'insights') return accountInsights(tok, parts[0], q);
    if (parts[1] === 'media') return mediaListResponse(parts[0], q);
  }
  if (parts[1] === 'insights') return mediaInsights(tok, parts[0], q);
  return gErr(400, 100, 'Unsupported get request.', 33);
}
function zernioMock(u) {
  const p = u.pathname.replace(/^\/api\/v1/, '');
  if (p === '/accounts') return J(200, { accounts: [{ _id: 'z1', platform: 'instagram', username: 'theduskfacts', displayName: 'Dusk Facts', followersCount: 47000, isActive: true }] });
  if (p === '/accounts/follower-stats') return J(200, { data: [] });
  if (p === '/analytics') return J(200, { posts: [{ _id: 'zp-dm0', platformPostUrl: 'https://www.instagram.com/p/dmC0DE0/', views: 900, likes: 80, publishedAt: new Date(Date.now() - DAY).toISOString(), content: 'Fact 0 from Zernio' }], pagination: { pages: 1 } });
  if (p === '/analytics/daily-metrics') return J(200, { data: [] });
  if (p === '/analytics/instagram/account-insights') return J(200, { followers: 47000 });
  return J(404, { message: 'not found' });
}
function googleMock(u) {
  if (u.hostname === 'oauth2.googleapis.com') return J(200, { access_token: 'ya29.selftest', expires_in: 3599 });
  if (u.pathname.endsWith('/channels')) return J(200, { items: [{ id: 'UC123', snippet: { title: 'Dusk Facts', customUrl: '@duskfacts' }, statistics: { subscriberCount: '12900' }, contentDetails: { relatedPlaylists: { uploads: 'UU123' } } }] });
  if (u.pathname.endsWith('/playlistItems')) return J(200, { items: [{ contentDetails: { videoId: 'yt1' } }] });
  if (u.pathname.endsWith('/videos')) return J(200, { items: [{ id: 'yt1', snippet: { title: 'YT fact', publishedAt: new Date(Date.now() - 3 * DAY).toISOString() }, statistics: { viewCount: '5000', likeCount: '200', commentCount: '9' } }] });
  if (u.hostname === 'youtubeanalytics.googleapis.com') return J(200, { columnHeaders: [{ name: 'video' }, { name: 'views' }, { name: 'estimatedMinutesWatched' }, { name: 'averageViewDuration' }, { name: 'averageViewPercentage' }], rows: [['yt1', 5000, 300, 20, 55]] });
  return J(404, {});
}
globalThis.fetch = async (url, opts) => {
  const o = opts || {};
  const u = new URL(String(url));
  if (u.hostname === '127.0.0.1') return realFetch(url, o);
  const h = o.headers || {};
  const auth = String(h.Authorization || h.authorization || '');
  const tok = auth.startsWith('Bearer ') ? auth.slice(7) : (u.searchParams.get('access_token') || '');
  const q = Object.fromEntries(u.searchParams.entries());
  mock.calls.push({ host: u.hostname, path: u.pathname, q: q, header: auth.startsWith('Bearer '), url: String(url), tok: tok, at: Date.now() });
  mock.inflight++; mock.maxInflight = Math.max(mock.maxInflight, mock.inflight);
  try {
    if (mock.delayMs) await new Promise((r) => setTimeout(r, mock.delayMs));
    if (u.hostname === 'graph.instagram.com' || u.hostname === 'graph.facebook.com') return await graphMock(u.hostname, u, tok, q);
    if (u.hostname === 'zernio.com') return zernioMock(u);
    if (/googleapis\.com$/.test(u.hostname)) return googleMock(u);
    throw new TypeError('fetch failed (unexpected host ' + u.hostname + ')');
  } finally { mock.inflight--; }
};

// ---------------------------------------------------------------- module + http helpers
const loaded = [];
function loadFresh(name, env, seedFn) {
  const dir = path.join(TMP, name);
  fs.mkdirSync(dir, { recursive: true });
  if (seedFn) seedFn(dir);
  for (const k of Object.keys(require.cache)) if (/analytics(-ui)?\.js$/.test(k)) delete require.cache[k];
  for (const k of Object.keys(process.env)) if (/^IG_TOKEN_/.test(k)) delete process.env[k];
  Object.assign(process.env, { ANALYTICS_DATA_DIR: dir, ANALYTICS_ADMIN_PASSWORD: ADMIN_PW, IG_DELAY_MS: '0', ZERNIO_DELAY_MS: '0', ANALYTICS_SYNC_WAIT_MS: '20000' }, env || {});
  const mod = require(path.join(ROOT, 'analytics.js'));
  const A = mod._internals;
  A.getDb().admin.mustChangePassword = false;
  loaded.push(mod);
  return { mod: mod, A: A, db: A.getDb(), dir: dir };
}
async function startServer(mod) {
  const srv = http.createServer((req, res) => { mod.handler(req, res).catch((e) => { res.statusCode = 500; res.end(String(e)); }); });
  await new Promise((r) => srv.listen(0, '127.0.0.1', r));
  const base = 'http://127.0.0.1:' + srv.address().port;
  let cookie = '';
  const req = async (method, p, body, extra) => {
    const headers = Object.assign({}, cookie ? { cookie: cookie } : {}, (extra && extra.headers) || {});
    let payload;
    if (body && !(extra && extra.json)) { headers['content-type'] = 'application/x-www-form-urlencoded'; payload = new URLSearchParams(body).toString(); }
    if (body && extra && extra.json) { headers['content-type'] = 'application/json'; payload = JSON.stringify(body); }
    const r = await realFetch(base + p, { method: method, headers: headers, body: payload, redirect: 'manual' });
    const text = await r.text();
    const sc = r.headers.get('set-cookie');
    return { status: r.status, text: text, location: r.headers.get('location'), setCookie: sc, headers: r.headers };
  };
  const login = async () => {
    const g = await req('GET', '/login');
    const csrf = /name="_csrf" value="([^"]+)"/.exec(g.text)[1];
    cookie = g.setCookie.split(';')[0];
    const p = await req('POST', '/login', { _csrf: csrf, username: 'shubham', password: ADMIN_PW });
    cookie = p.setCookie.split(';')[0];
    return p;
  };
  const csrfOf = async (p) => { const g = await req('GET', p || '/settings'); const m = /name="_csrf" value="([^"]+)"/.exec(g.text); return m && m[1]; };
  const follow = async (r) => (r.location ? req('GET', r.location.replace(base, '')) : r);
  return { srv: srv, base: base, req: req, login: login, csrfOf: csrfOf, follow: follow, close: () => new Promise((r) => srv.close(r)) };
}
function tokenLeaks(text) { // any 12-char window of any fake token
  const hits = [];
  for (const tk of ALL_TOKENS()) for (let i = 0; i + 12 <= tk.length; i += 6) if (text.includes(tk.slice(i, i + 12))) { hits.push(tk.slice(0, 6) + '…'); break; }
  return hits;
}
function stripScriptsStyles(html) { return html.replace(/<script>[\s\S]*?<\/script>/g, '').replace(/<style>[\s\S]*?<\/style>/g, ''); }
function nestedForms(html) {
  const re = /<\/?form\b[^>]*>/gi; let depth = 0, max = 0, m;
  while ((m = re.exec(html))) { depth += m[0][1] === '/' ? -1 : 1; max = Math.max(max, depth); }
  return { max: max, balanced: depth === 0 };
}
const callsSince = (n) => mock.calls.slice(n);
const graphCalls = (list) => list.filter((c) => /^graph\.(instagram|facebook)\.com$/.test(c.host));

// ---------------------------------------------------------------- tests
(async () => {
  const started = Date.now();
  // ============================================================ static checks
  section = 'static';
  const srcA = fs.readFileSync(path.join(ROOT, 'analytics.js'), 'utf8');
  const srcU = fs.readFileSync(path.join(ROOT, 'analytics-ui.js'), 'utf8');
  await t('only built-in modules are required (no new dependencies)', () => {
    const reqs = (s) => Array.from(s.matchAll(/require\(\s*['"]([^'"]+)['"]\s*\)/g)).map((m) => m[1]);
    eq(Array.from(new Set(reqs(srcA))).sort(), ['./analytics-ui', 'crypto', 'fs', 'path']);
    eq(reqs(srcU), []);
  });
  await t('no CDN, external font, external script or stylesheet references', () => {
    for (const s of [srcA, srcU]) {
      ok(!/<script[^>]+src=/i.test(s), 'script src');
      ok(!/<link[^>]+rel=["']?stylesheet/i.test(s), 'stylesheet link');
      ok(!/@import|url\(\s*['"]?https?:|fonts\.googleapis|cdn\.jsdelivr|unpkg\.com|cdnjs/i.test(s), 'external url in css');
    }
  });
  await t('client script parses as a browser script (old build had CSS inside it)', () => {
    const { CLIENT } = require(path.join(ROOT, 'analytics-ui.js'));
    new Function(CLIENT); // eslint-disable-line no-new-func
    ok(!/\.channel-card\{/.test(CLIENT), 'CSS leaked into CLIENT');
  });
  await t('Graph calls use a single configurable version (no hard-coded v21.0 URLs)', () => {
    ok(!/graph\.facebook\.com\/v21\.0|facebook\.com\/v21\.0\/dialog/.test(srcA));
    ok(/'v24\.0'/.test(srcA));
  });
  await t('WCAG contrast >= 4.5:1 for text tokens in dark and light themes', () => {
    const { CSS } = require(path.join(ROOT, 'analytics-ui.js'));
    const block = (sel) => { const i = CSS.indexOf(sel + '{'); const j = CSS.indexOf('}', i); return CSS.slice(i + sel.length + 1, j); };
    const vars = (b) => Object.fromEntries(Array.from(b.matchAll(/--([a-z0-9-]+):([^;]+)/g)).map((m) => [m[1], m[2].trim()]));
    const dark = vars(block(':root')), light = Object.assign({}, dark, vars(block(':root[data-theme=light]')));
    const parse = (c) => { c = c.trim(); let m;
      if ((m = /^#([0-9a-f]{6})$/i.exec(c))) return [parseInt(m[1].slice(0, 2), 16), parseInt(m[1].slice(2, 4), 16), parseInt(m[1].slice(4, 6), 16), 1];
      if ((m = /^rgba?\(([^)]+)\)$/.exec(c))) { const p = m[1].split(',').map(Number); return [p[0], p[1], p[2], p[3] === undefined ? 1 : p[3]]; }
      throw new Error('colour ' + c); };
    const over = (fg, bg) => [0, 1, 2].map((i) => fg[i] * fg[3] + bg[i] * (1 - fg[3])).concat(1);
    const lum = (c) => { const ch = c.slice(0, 3).map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }); return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]; };
    const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
    const bad = [];
    for (const [name, v] of [['dark', dark], ['light', light]]) {
      const bg = parse(v.bg), card = over(parse(v.card), bg), card2 = over(parse(v['card-2']), card);
      for (const fgName of ['text', 'muted', 'dim', 'link', 'ok', 'warn', 'bad']) {
        for (const [bgName, b] of [['bg', bg], ['card', card], ['card-2 on card', card2]]) {
          const r = ratio(over(parse(v[fgName]), b), b);
          if (r < 4.5) bad.push(name + ' --' + fgName + ' on ' + bgName + ' = ' + r.toFixed(2));
        }
      }
      for (const st of ['ok', 'warn', 'bad', 'info']) {
        const tint = over(parse(v[st + '-bg']), card);
        const r = ratio(over(parse(v[st]), tint), tint);
        if (r < 4.5) bad.push(name + ' --' + st + ' on --' + st + '-bg = ' + r.toFixed(2));
        const rt = ratio(over(parse(v.text), tint), tint);
        if (rt < 4.5) bad.push(name + ' --text on --' + st + '-bg = ' + rt.toFixed(2));
      }
    }
    ok(!bad.length, bad.join('; '));
  });

  // ============================================================ probe + save
  section = 'probe & save';
  let E = loadFresh('probe');
  let A = E.A;
  await t('token shape check rejects junk before any Meta call', () => {
    const n0 = mock.calls.length;
    ok(A.normalizeIgToken('').error); ok(A.normalizeIgToken('short').error); ok(A.normalizeIgToken('IGAA abc def ghi jkl mno pqr stu vwx yz12 3456').error);
    ok(A.normalizeIgToken('123456|' + 'a'.repeat(40)).error, 'app token with |');
    eq(A.normalizeIgToken('  Bearer ' + TOK.IG_DUSK + '  ').token, TOK.IG_DUSK);
    eq(mock.calls.length, n0);
  });
  await t('graph.instagram.com token: verified @theduskfacts, saved encrypted, probe stopped at first host', async () => {
    const n0 = mock.calls.length;
    const r = await A.saveIgDirectToken('theduskfacts', TOK.IG_DUSK, 'settings');
    ok(r.ok, r.message); eq(r.host, 'instagram');
    const calls = graphCalls(callsSince(n0));
    eq(calls.map((c) => c.host + c.path), ['graph.instagram.com/v24.0/me']);
    const acc = A.findIgDirectAccount('theduskfacts');
    ok(acc.oauth.accessTokenEnc.startsWith('enc:v1:')); eq(A.decryptSecret(acc.oauth.accessTokenEnc), TOK.IG_DUSK);
    eq(acc.oauth.tokenHost, 'instagram'); eq(acc.oauth.igUserId, '1784100000000001'); eq(acc.oauth.tokenLast4, TOK.IG_DUSK.slice(-4));
    eq(acc.oauth.tokenExpiresAt, null); eq(acc.oauth.tokenExpirySource, 'unknown');
    eq(acc.language, 'english'); eq(acc.followers, 48210);
  });
  await t('graph.facebook.com Unified-Login token: IG host 190 → FB /me → /me/assigned_instagram_accounts → saved', async () => {
    const n0 = mock.calls.length;
    const r = await A.saveIgDirectToken('thetwilightfacts', TOK.FB_TWI, 'settings');
    ok(r.ok, r.message); eq(r.host, 'facebook');
    const seq = graphCalls(callsSince(n0)).map((c) => c.host.split('.')[1] + ':' + c.path.replace('/v24.0', ''));
    eq(seq.slice(0, 3), ['instagram:/me', 'facebook:/me', 'facebook:/me/assigned_instagram_accounts']);
    const acc = A.findIgDirectAccount('thetwilightfacts');
    eq(acc.oauth.tokenHost, 'facebook'); eq(acc.oauth.igUserId, '1784100000000002'); eq(acc.oauth.tokenVia, 'unified-login');
    eq(acc.oauth.tokenExpirySource, 'never'); eq(acc.oauth.tokenScopes, ['instagram_basic', 'instagram_manage_insights']);
  });
  await t('graph.facebook.com Facebook-Login user token: found via /me/accounts Page → saved with expiry from debug_token', async () => {
    const r = await A.saveIgDirectToken('themidnightmechanics', TOK.FB_PAGES, 'settings');
    ok(r.ok, r.message); eq(r.host, 'facebook');
    const acc = A.findIgDirectAccount('themidnightmechanics');
    eq(acc.oauth.tokenVia, 'facebook-login'); eq(acc.oauth.pageId, 'pg3'); eq(acc.oauth.tokenExpirySource, 'debug_token');
    ok(Math.abs(Date.parse(acc.oauth.tokenExpiresAt) - (Date.now() + 50 * DAY)) < 120e3);
  });
  await t('one FB token that sees several accounts saves only the matching @username (duskfactsin)', async () => {
    const r = await A.saveIgDirectToken('duskfactsin', TOK.FB_MULTI, 'settings');
    ok(r.ok, r.message);
    const acc = A.findIgDirectAccount('duskfactsin');
    eq(acc.oauth.igUserId, '1784100000000004'); eq(acc.language, 'hindi');
  });
  await t('username match is case-insensitive', async () => {
    const saved = IGACC['1784100000000001'].username;
    IGACC['1784100000000001'].username = 'TheDuskFacts';
    const r = await A.saveIgDirectToken('theduskfacts', TOK.IG_DUSK_CASE, 'settings');
    IGACC['1784100000000001'].username = saved;
    ok(r.ok, r.message);
  });
  const snapshotDb = () => JSON.stringify(A.getDb().accounts);
  await t('mismatch (IG host): token of @someoneelse rejected for @thetwilightfacts, nothing saved', async () => {
    const before = snapshotDb();
    const r = await A.saveIgDirectToken('thetwilightfacts', TOK.IG_WRONG, 'settings');
    ok(!r.ok && r.mismatch); ok(/@someoneelse/.test(r.message) && /not @thetwilightfacts/.test(r.message) && /Nothing was saved/.test(r.message), r.message);
    eq(snapshotDb(), before);
  });
  await t('mismatch (FB host): token sees @theduskfacts/@duskfactsin, rejected for @themidnightmechanics', async () => {
    const before = snapshotDb();
    const r = await A.saveIgDirectToken('themidnightmechanics', TOK.FB_MULTI, 'settings');
    ok(!r.ok && r.mismatch, r.message); ok(/@theduskfacts/.test(r.message) && /@duskfactsin/.test(r.message), r.message);
    eq(snapshotDb(), before);
  });
  await t('190 on both hosts → "invalid or expired", nothing saved', async () => {
    const before = snapshotDb();
    const r = await A.saveIgDirectToken('duskfactsin', TOK.EXPIRED, 'settings');
    ok(!r.ok && /invalid or expired/.test(r.message) && /code 190/.test(r.message), r.message); eq(snapshotDb(), before);
  });
  await t('permission error (code 10) names the missing permission', async () => {
    const r = await A.saveIgDirectToken('duskfactsin', TOK.IG_NOPERM, 'settings');
    ok(!r.ok && /instagram_business_basic/.test(r.message) && /code 10/.test(r.message), r.message);
  });
  await t('rate limit (code 4) during test → clear message, nothing saved', async () => {
    mock.faults[TOK.RATE] = { rate: true };
    const before = snapshotDb();
    const r = await A.saveIgDirectToken('duskfactsin', TOK.RATE, 'settings');
    ok(!r.ok && /rate limit/i.test(r.message), r.message); eq(snapshotDb(), before);
  });
  await t('network failure on both hosts → network message, nothing saved', async () => {
    mock.faults[TOK.NET] = { network: true };
    const r = await A.saveIgDirectToken('duskfactsin', TOK.NET, 'settings');
    ok(!r.ok && /Could not reach Meta/.test(r.message), r.message);
  });
  await t('FB token valid but no Instagram account visible → explains, nothing saved', async () => {
    const r = await A.saveIgDirectToken('duskfactsin', TOK.FB_EMPTY, 'settings');
    ok(!r.ok && /no Instagram professional account is visible/.test(r.message), r.message);
  });
  await t('probe sends tokens only in the Authorization header (except debug_token input_token)', () => {
    const bad = graphCalls(mock.calls).filter((c) => c.url.includes(c.tok) && !/\/debug_token$/.test(c.path));
    ok(!bad.length, bad.map((c) => c.path).join(','));
    ok(graphCalls(mock.calls).every((c) => c.header || /oauth\/access_token$/.test(c.path)), 'missing Authorization header');
  });

  // ============================================================ sync mapping
  section = 'sync: mapping & nulls';
  await t('agent-pushed accountMetrics are left untouched by the Instagram API sync', async () => {
    const acc = A.findIgDirectAccount('theduskfacts');
    acc.accountMetrics = A.normalizeMetrics({ views: 111, reach: 222 });
    mock.faults[TOK.IG_DUSK_CASE] = { accountBadMetric: 'accounts_engaged', accountMissing: ['total_interactions'] };
    mock.maxInflight = 0; mock.mediaInsightCalls = 0;
    const r = await A.syncInstagramDirect(acc);
    ok(r.videos >= 8, 'videos ' + r.videos);
    eq(acc.accountMetrics.views, 111); eq(acc.accountMetrics.reach, 222);
  });
  const dusk = () => A.findIgDirectAccount('theduskfacts');
  await t('28-day account insights mapped (views/reach/likes/comments/shares/saves), impressions null, kept separate', () => {
    const i = dusk().metaInsights28d;
    eq([i.metrics.views, i.metrics.reach, i.metrics.likes, i.metrics.comments, i.metrics.shares, i.metrics.saves], [820000, 310000, 21000, 900, 4100, 2600]);
    eq(i.metrics.impressions, null); eq(i.accountsEngaged, null); eq(i.totalInteractions, null);
    eq(i.unavailable.sort(), ['accounts_engaged', 'total_interactions']);
    ok(Math.abs(Date.parse(i.until) - Date.parse(i.since) - 28 * DAY) < 5000);
  });
  await t('account insights request: period=day, metric_type=total_value, since/until = last 28 days; bad metric → per-metric fallback', () => {
    const q = mock.lastAccountInsightsQuery;
    eq(q.period, 'day'); eq(q.metric_type, 'total_value');
    ok(Math.abs(Number(q.until) - Number(q.since) - 28 * 86400) <= 2);
    const single = graphCalls(mock.calls).filter((c) => /\/insights$/.test(c.path) && c.q.metric_type && !c.q.metric.includes(','));
    eq(single.length, 8);
  });
  const vid = (id) => A.getDb().videos.find((v) => v.igMediaId === id);
  await t('reel: views/reach/likes/comments/shares/saves mapped, watch times ms → s, total_interactions kept', () => {
    const v = vid('dm0'); ok(v, 'dm0 missing');
    eq([v.metrics.views, v.metrics.reach, v.metrics.likes, v.metrics.comments, v.metrics.shares, v.metrics.saves], [1007, 700, 121, 13, 31, 10]);
    eq(v.metrics.avgWatchTimeSeconds, 24.279); eq(v.metrics.watchTimeSeconds, 97116);
    eq(v.igInsights.set, 'full'); eq(v.igInsights.totalInteractions, 172);
    eq(v.title, 'Fact 0'); eq(v.source, 'instagram-api');
  });
  await t('feed post: ig_reels_* metrics never requested; uses full set without them', () => {
    const feedCalls = graphCalls(mock.calls).filter((c) => /\/dm1\/insights$/.test(c.path));
    ok(feedCalls.length >= 1 && feedCalls.every((c) => !/ig_reels/.test(c.q.metric)), JSON.stringify(feedCalls.map((c) => c.q.metric)));
    eq(vid('dm1').igInsights.set, 'full'); eq(vid('dm1').metrics.avgWatchTimeSeconds, null);
  });
  await t('one bad metric → reduced set; then basic set (existing 3-step fallback)', () => {
    eq(vid('dm2').igInsights.set, 'reduced'); eq(vid('dm4').igInsights.set, 'basic');
    eq(vid('dm4').metrics.views, null, 'views must stay null in basic set');
  });
  await t('"Not enough viewers" is per-media: one call, no fallback storm, likes/comments kept', () => {
    const c = graphCalls(mock.calls).filter((x) => /\/dm5\/insights$/.test(x.path));
    eq(c.length, 1); eq(vid('dm5').igInsights.set, 'none'); eq(vid('dm5').metrics.likes, 105); eq(vid('dm5').metrics.views, null);
  });
  await t('metric missing from Meta response stays null (never 0)', () => { eq(vid('dm6').metrics.shares, null); ok(vid('dm6').metrics.views > 0); });
  await t('stories are skipped gracefully (no video row, no insights call)', () => {
    ok(!vid('dstory')); ok(!graphCalls(mock.calls).some((c) => /\/dstory\/insights$/.test(c.path)));
  });
  await t('per-media insights concurrency is capped at 4', () => { ok(mock.maxInflight <= 4 && mock.maxInflight >= 2, 'max in flight ' + mock.maxInflight); });
  await t('followers snapshot recorded from profile (source instagram-api)', () => {
    ok(A.getDb().followerSnapshots.some((s) => s.accountId === dusk().id && s.source === 'instagram-api' && s.followers === 48210));
  });
  await t('graph.instagram.com /me wrapped in {data:[…]} (docs example) is handled', async () => {
    mock.faults[TOK.IG_DUSK_CASE] = { wrapData: true };
    const acc = dusk();
    acc.igApi.rateLimitedUntil = null;
    const r = await A.syncInstagramDirect(acc, { manual: true });
    ok(r.videos >= 8); eq(acc.followers, 48210);
    mock.faults[TOK.IG_DUSK_CASE] = {};
  });
  await t('graph.instagram.com refuses the IG-ID node → sync falls back to /me/insights and /me/media', async () => {
    mock.faults[TOK.IG_DUSK_CASE] = { idNodeRefused: true };
    const n0 = mock.calls.length;
    const r = await A.syncInstagramDirect(dusk(), { manual: true });
    ok(r.videos >= 8, 'videos ' + r.videos);
    const paths = graphCalls(callsSince(n0)).map((c) => c.path.replace('/v24.0', ''));
    ok(paths.includes('/me/media') && paths.includes('/me/insights'), paths.join(','));
    mock.faults[TOK.IG_DUSK_CASE] = {};
  });
  await t('media paging: first page always, more pages only inside 90 days, hard cap 200, cursor not URL', async () => {
    mock.media['1784100000000002'] = makeMedia('pg', 260, { ageDays: (i) => i * 0.3 });
    const n0 = mock.calls.length;
    const acc = A.findIgDirectAccount('thetwilightfacts');
    const r = await A.syncInstagramDirect(acc);
    eq(r.videos, 200);
    const pages = graphCalls(callsSince(n0)).filter((c) => /\/media$/.test(c.path));
    eq(pages.length, 4); ok(pages.every((c) => !c.url.includes('SHOULD_NOT_BE_FOLLOWED')));
    mock.media['1784100000000002'] = makeMedia('old', 60, { ageDays: (i) => 100 + i });
    const r2 = await A.syncInstagramDirect(acc, { manual: true });
    eq(r2.videos, 50, 'only the first page when everything is older than 90 days');
    resetMedia();
  });
  await t('IST day buckets use Asia/Kolkata (UTC+05:30), independent of server TZ', () => {
    eq(A.istDayKey(Date.parse('2026-12-27T18:31:00Z')), '2026-12-28');
    eq(A.istDayKey(Date.parse('2026-12-27T18:29:00Z')), '2026-12-27');
  });

  // ============================================================ errors during sync
  section = 'sync: 190 / 429 / 10 / network';
  await t('190 during sync → "reconnect needed", history kept, Refresh All skips it', async () => {
    const acc = A.findIgDirectAccount('duskfactsin');
    const r0 = await A.syncInstagramDirect(acc); ok(r0.videos >= 4);
    const nv = A.getDb().videos.filter((v) => v.accountId === acc.id).length;
    FB_HOST_TOKENS[TOK.FB_MULTI].revoked = true;
    mock.faults[TOK.FB_MULTI] = { profile: '190' };
    let err; try { await A.syncInstagramDirect(acc); } catch (e) { err = e; }
    ok(err && /Reconnect needed/.test(err.message), err && err.message);
    eq(acc.igApi.reconnectNeeded, true); ok(/reconnect needed/.test(acc.status));
    eq(A.getDb().videos.filter((v) => v.accountId === acc.id).length, nv, 'videos must be kept');
    ok(A.isIgDirect(acc), 'token kept (user can see it was configured)');
    mock.faults[TOK.FB_MULTI] = {};
  });
  await t('429 mid media insights → loop stops, synced rows kept, back-off recorded (Retry-After honoured)', async () => {
    E = loadFresh('rate');
    A = E.A;
    ok((await A.saveIgDirectToken('theduskfacts', TOK.IG_DUSK, 'settings')).ok);
    mock.faults[TOK.IG_DUSK] = { mediaInsights429After: 3 };
    const acc = A.findIgDirectAccount('theduskfacts');
    const r = await A.syncInstagramDirect(acc);
    ok(r.rateLimited, 'rateLimited flag');
    ok(r.videos >= 1 && r.videos < 9, 'kept partial rows: ' + r.videos);
    ok(A.getDb().videos.length === r.videos);
    const until = Date.parse(acc.igApi.rateLimitedUntil);
    ok(until > Date.now() + 100e3 && until < Date.now() + 130e3, 'retry-after 120s');
    ok(/rate limit/i.test(acc.igApi.lastError));
    let err; try { await A.syncInstagramDirect(acc); } catch (e) { err = e; }
    ok(err && err.igSkip && /back-off/.test(err.message), 'second sync skipped while backing off');
    mock.faults[TOK.IG_DUSK] = {};
  });
  await t('insights permission missing (code 10 on every media) → stops after 3, basic rows kept, permission named', async () => {
    const acc = A.findIgDirectAccount('theduskfacts');
    acc.igApi.rateLimitedUntil = null;
    mock.faults[TOK.IG_DUSK] = { allInsightsPerm: true };
    mock.mediaInsightCalls = 0;
    const r = await A.syncInstagramDirect(acc);
    ok(mock.mediaInsightCalls >= 3 && mock.mediaInsightCalls <= 3 + 3, 'per-media calls ' + mock.mediaInsightCalls);
    ok(r.videos >= 8, 'rows ' + r.videos);
    ok(r.warnings.some((w) => /instagram_business_manage_insights/.test(w)), JSON.stringify(r.warnings));
    mock.faults[TOK.IG_DUSK] = { allInsightsPerm: true, accountPerm: true };
    mock.mediaInsightCalls = 0;
    const r2 = await A.syncInstagramDirect(acc, { manual: true });
    eq(mock.mediaInsightCalls, 0, 'account-level code 10 → media insights skipped up front');
    ok(r2.videos >= 8 && r2.warnings.some((w) => /Permission missing: instagram_business_manage_insights/.test(w)), JSON.stringify(r2.warnings));
    mock.faults[TOK.IG_DUSK] = {};
  });
  await t('network error → existing data kept, error recorded, health turns stale after 48h', async () => {
    const acc = A.findIgDirectAccount('theduskfacts');
    const nv = A.getDb().videos.length;
    mock.faults[TOK.IG_DUSK] = { network: true };
    let err; try { await A.syncInstagramDirect(acc); } catch (e) { err = e; }
    ok(err && /Could not reach graph\.instagram\.com/.test(err.message), err && err.message);
    eq(A.getDb().videos.length, nv); ok(!acc.igApi.reconnectNeeded);
    mock.faults[TOK.IG_DUSK] = {};
  });

  // ============================================================ Refresh All isolation
  section = 'Refresh All isolation';
  E = loadFresh('isolation');
  A = E.A;
  for (const [k, tok] of [['theduskfacts', TOK.IG_DUSK], ['thetwilightfacts', TOK.FB_TWI], ['themidnightmechanics', TOK.IG_MID], ['duskfactsin', TOK.IG_HINDI]]) {
    if (k === 'themidnightmechanics') { IGACC['1784100000000003'].username = 'themidnightmechanics'; }
    const r = await A.saveIgDirectToken(k, tok, 'settings'); if (!r.ok) throw new Error('setup ' + k + ': ' + r.message);
  }
  // existing sources: Zernio connection, YouTube OAuth, legacy Meta OAuth (page token)
  const db = A.getDb();
  db.zernioConnections.push({ id: 'zc1', label: 'English (Dusk Facts)', defaultLanguage: 'english', apiKeyEnc: A.encryptSecret('zk_selftest_key_123456'), apiKeyLast4: '3456', createdAt: new Date().toISOString() });
  db.oauthConfig.googleClientId = 'gid'; db.oauthConfig.googleClientSecretEnc = A.encryptSecret('gsecret');
  A.upsertAccount({ platform: 'youtube', username: '@duskfacts', language: 'english', status: 'connected (Google OAuth)', source: 'google-oauth', oauth: { channelId: 'UC123', refreshTokenEnc: A.encryptSecret('1//refresh') } });
  const legacy = A.upsertAccount({ platform: 'instagram', username: 'legacy_page_ig', language: 'english', status: 'connected (Meta OAuth)', source: 'meta-oauth',
    oauth: { igUserId: '1784100000000005', pageId: 'pgL', pageTokenEnc: A.encryptSecret(TOK.LEGACY_PAGE), accessTokenEnc: A.encryptSecret(TOK.LEGACY_PAGE), tokenExpiresAt: null } });
  A.saveDb();
  // faults: twilight revoked (190), midnight 429 mid-media, hindi network
  mock.faults[TOK.FB_TWI] = { profile: '190' };
  mock.faults[TOK.IG_MID] = { mediaInsights429After: 2 };
  mock.faults[TOK.IG_HINDI] = { network: true };
  let summary;
  await t('syncAll completes; one summary line per account; failures isolated', async () => {
    const r = await A.syncAll();
    summary = r.summary;
    ok(!r.skipped);
    const line = (re) => summary.find((s) => re.test(s));
    ok(/English \(Dusk Facts\): 1 accounts/.test(summary[0]), 'Zernio first: ' + summary[0]);
    ok(line(/@duskfacts \(youtube\): 1 videos/), 'YouTube still synced');
    ok(line(/@theduskfacts \(instagram\): \d+ media/), 'dusk ok');
    ok(line(/@thetwilightfacts \(instagram\): FAILED — Reconnect needed/), 'twilight 190');
    ok(line(/@themidnightmechanics \(instagram\): \d+ media .*rate limit/), 'midnight 429 partial');
    ok(line(/@duskfactsin \(instagram\): FAILED — Could not reach/), 'hindi network');
    ok(line(/@legacy_page_ig \(instagram\): \d+ videos/), 'legacy Meta OAuth path');
    eq(summary.length, 7);
  });
  await t('per-account state after isolation run (lastSyncAt / lastError / reconnect / back-off)', () => {
    const get = (k) => A.findIgDirectAccount(k);
    ok(get('theduskfacts').igApi.lastSuccessAt && !get('theduskfacts').lastError);
    eq(get('thetwilightfacts').igApi.reconnectNeeded, true);
    ok(get('themidnightmechanics').igApi.rateLimitedUntil && get('themidnightmechanics').igApi.lastSuccessAt);
    ok(/Could not reach/.test(get('duskfactsin').lastError) && !get('duskfactsin').igApi.lastSuccessAt);
    ok(A.getDb().settings.lastGlobalSyncAt); ok(A.getDb().events.some((e) => e.type === 'sync' && e.status === 'warning'));
  });
  await t('legacy Meta OAuth account still uses graph.facebook.com with header auth', () => {
    const c = graphCalls(mock.calls).filter((x) => x.tok === TOK.LEGACY_PAGE);
    ok(c.length >= 2 && c.every((x) => x.host === 'graph.facebook.com' && x.header && !x.url.includes(TOK.LEGACY_PAGE)));
    ok(A.getDb().videos.some((v) => v.accountId === legacy.id && v.source === 'meta-oauth'));
  });
  await t('next Refresh All skips the reconnect-needed and backing-off accounts (no calls with their tokens)', async () => {
    mock.faults[TOK.IG_HINDI] = {};
    const n0 = mock.calls.length;
    const r = await A.syncAll();
    ok(r.summary.some((s) => /@thetwilightfacts.*reconnect needed — skipped/.test(s)));
    ok(r.summary.some((s) => /@themidnightmechanics.*skipped — Meta rate-limit back-off/.test(s)));
    ok(r.summary.some((s) => /@duskfactsin \(instagram\): \d+ media/.test(s)), 'hindi recovered');
    const used = new Set(callsSince(n0).map((c) => c.tok));
    ok(!used.has(TOK.FB_TWI) && !used.has(TOK.IG_MID));
  });
  await t('syncInProgress guard: concurrent Refresh All is refused', async () => {
    mock.delayMs = 30;
    const p1 = A.syncAll(); const r2 = await A.syncAll();
    ok(r2.skipped); await p1; mock.delayMs = 0;
  });

  // ============================================================ token refresh / expiry
  section = 'token refresh & expiry';
  await t('graph.instagram.com token 8 days old → ig_refresh_token (Bearer, unversioned), replaced atomically', async () => {
    const acc = A.findIgDirectAccount('theduskfacts');
    acc.oauth.tokenSavedAt = new Date(Date.now() - 8 * DAY).toISOString();
    const encBefore = acc.oauth.accessTokenEnc;
    ok(A.igRefreshDue(acc, Date.now()));
    const n0 = mock.calls.length;
    const r = await A.maybeRefreshIgToken(acc, 'scheduler');
    ok(r && r.token === TOK.REFRESHED);
    const c = graphCalls(callsSince(n0)).find((x) => /refresh_access_token$/.test(x.path));
    ok(c && c.header && c.path === '/refresh_access_token' && c.q.grant_type === 'ig_refresh_token' && !c.url.includes(c.tok));
    ok(acc.oauth.accessTokenEnc !== encBefore); eq(A.decryptSecret(acc.oauth.accessTokenEnc), TOK.REFRESHED);
    eq(acc.oauth.tokenLast4, TOK.REFRESHED.slice(-4)); eq(acc.oauth.tokenExpirySource, 'refresh');
    ok(Math.abs(Date.parse(acc.oauth.tokenExpiresAt) - (Date.now() + 5183944e3)) < 60e3);
    ok(!A.igRefreshDue(acc, Date.now()), 'not due again right after refresh');
  });
  await t('refresh not attempted before 7 days; daily attempts once expiry is within 14 days', () => {
    const acc = A.findIgDirectAccount('duskfactsin');
    acc.oauth.tokenSavedAt = new Date(Date.now() - 2 * DAY).toISOString(); acc.oauth.tokenExpiresAt = null; acc.oauth.tokenRefreshCheckedAt = null;
    ok(!A.igRefreshDue(acc, Date.now()));
    acc.oauth.tokenExpiresAt = new Date(Date.now() + 10 * DAY).toISOString();
    ok(A.igRefreshDue(acc, Date.now()));
    acc.oauth.tokenRefreshCheckedAt = new Date(Date.now() - 2 * 3600e3).toISOString();
    ok(!A.igRefreshDue(acc, Date.now()), 'retried at most daily');
    acc.oauth.tokenExpiresAt = null;
  });
  await t('refresh refused with 190 but token still works → warning only, not "reconnect needed"', async () => {
    const acc = A.findIgDirectAccount('duskfactsin');
    mock.faults[TOK.IG_HINDI] = { refresh: '190' };
    await A.maybeRefreshIgToken(acc, 'test', true);
    ok(/still works/.test(acc.oauth.tokenRefreshError), acc.oauth.tokenRefreshError); ok(!acc.igApi.reconnectNeeded);
    eq(A.decryptSecret(acc.oauth.accessTokenEnc), TOK.IG_HINDI);
    mock.faults[TOK.IG_HINDI] = {};
  });
  await t('refresh 190 and token check 190 → "reconnect needed"', async () => {
    const acc = A.findIgDirectAccount('duskfactsin');
    mock.faults[TOK.IG_HINDI] = { refresh: '190', profile: '190' };
    await A.maybeRefreshIgToken(acc, 'test', true);
    ok(acc.igApi.reconnectNeeded); mock.faults[TOK.IG_HINDI] = {};
  });
  let E2;
  await t('graph.facebook.com token without Meta app secret → warning, token unchanged; "never expires" tokens are not refreshed', async () => {
    const twi = A.findIgDirectAccount('thetwilightfacts');
    eq(twi.oauth.tokenExpirySource, 'never');
    const rc = twi.igApi.reconnectNeeded; twi.igApi.reconnectNeeded = false;
    ok(!A.igRefreshDue(twi, Date.now() + 30 * DAY), 'expirySource never → no refresh');
    twi.igApi.reconnectNeeded = rc;
    E2 = loadFresh('fbrefresh');
    const B = E2.A;
    ok((await B.saveIgDirectToken('duskfactsin', TOK.FB_USER_EXP, 'settings')).ok);
    const acc = B.findIgDirectAccount('duskfactsin');
    eq(acc.oauth.tokenExpirySource, 'debug_token');
    await B.maybeRefreshIgToken(acc, 'test', true);
    ok(/needs the Meta app ID and secret/.test(acc.oauth.tokenRefreshError)); eq(B.decryptSecret(acc.oauth.accessTokenEnc), TOK.FB_USER_EXP);
    B.getDb().oauthConfig.metaAppId = '1515076240665178'; B.getDb().oauthConfig.metaAppSecretEnc = B.encryptSecret('selftest-app-secret');
    const n0 = mock.calls.length;
    const r = await B.maybeRefreshIgToken(acc, 'test', true);
    ok(r && r.token === TOK.FB_EXCHANGED); eq(B.decryptSecret(acc.oauth.accessTokenEnc), TOK.FB_EXCHANGED);
    const c = callsSince(n0).find((x) => /oauth\/access_token$/.test(x.path));
    ok(c && !c.header && c.q.grant_type === 'fb_exchange_token', 'exchange call without Authorization header');
  });

  // ============================================================ HTTP routes, CSRF, rate limit, cooldown, rendering
  section = 'routes, CSRF & rendering';
  E = loadFresh('http', { ANALYTICS_SYNC_WAIT_MS: '400' });
  A = E.A;
  const S = await startServer(E.mod);
  await S.login();
  let csrf = await S.csrfOf('/settings');
  await t('login page: one <h1>, labelled inputs, signed CSRF field', async () => {
    const r = await realFetch(S.base + '/login');
    const html = stripScriptsStyles(await r.text());
    eq(r.status, 200); eq((html.match(/<h1[\s>]/g) || []).length, 1);
    ok(/<label for="login-user">/.test(html) && /<label for="login-password">/.test(html) && /name="_csrf" value="[^"]+\.[^"]+"/.test(html));
  });
  await t('Settings shows four Instagram cards with password inputs posting to /settings/instagram-token/save', async () => {
    const g = await S.req('GET', '/settings');
    eq(g.status, 200);
    for (const k of ['theduskfacts', 'thetwilightfacts', 'themidnightmechanics', 'duskfactsin']) ok(g.text.includes('id="ig-' + k + '"'), k);
    eq((g.text.match(/action="\/settings\/instagram-token\/save"/g) || []).length, 4);
    ok(/<input id="ig-theduskfacts-token" name="token" type="password"[^>]*autocomplete="off"/.test(g.text));
    ok(g.text.includes('paste token — stored encrypted, never shown again'));
  });
  await t('POST save without CSRF → 403, nothing stored', async () => {
    const r = await S.req('POST', '/settings/instagram-token/save', { account: 'theduskfacts', token: TOK.IG_DUSK });
    eq(r.status, 403); ok(!A.findIgDirectAccount('theduskfacts'));
  });
  await t('POST save with CSRF → verified + stored; card shows "@theduskfacts verified" without the token', async () => {
    const r = await S.req('POST', '/settings/instagram-token/save', { _csrf: csrf, account: 'theduskfacts', token: TOK.IG_DUSK });
    eq(r.status, 302); ok(/\/settings#ig-theduskfacts$/.test(r.location));
    const g = await S.follow(r);
    ok(/Saved: token verified for <b>@theduskfacts<\/b> on graph\.instagram\.com/.test(g.text));
    ok(/Connected · @theduskfacts verified/.test(g.text)); ok(g.text.includes('ends …' + TOK.IG_DUSK.slice(-4)));
    ok(/Expiry unknown — refresh attempted weekly/.test(g.text));
    eq(tokenLeaks(g.text), []);
  });
  await t('mismatch via the route shows the error and saves nothing', async () => {
    const r = await S.req('POST', '/settings/instagram-token/save', { _csrf: csrf, account: 'duskfactsin', token: TOK.IG_WRONG });
    const g = await S.follow(r);
    ok(/Username mismatch/.test(g.text) && /Nothing was saved/.test(g.text)); ok(!A.isIgDirect(A.findIgDirectAccount('duskfactsin')));
  });
  await t('Sync now works, then 60 s cooldown applies', async () => {
    const r1 = await S.follow(await S.req('POST', '/settings/instagram-token/sync', { _csrf: csrf, account: 'theduskfacts' }));
    ok(/Instagram API synced @theduskfacts: \d+ media/.test(r1.text), stripScriptsStyles(r1.text).slice(0, 0));
    const r2 = await S.follow(await S.req('POST', '/settings/instagram-token/sync', { _csrf: csrf, account: 'theduskfacts' }));
    ok(/Please wait \d+ s before syncing @theduskfacts again \(60 s cooldown\)/.test(r2.text));
    const acc = A.findIgDirectAccount('theduskfacts');
    const r3 = await S.follow(await S.req('POST', '/accounts/' + acc.id + '/sync', { _csrf: csrf }));
    ok(/60 s cooldown/.test(r3.text), 'cooldown shared with Accounts page Sync');
    E.mod._internals; // same module
    const other = A.findIgDirectAccount('theduskfacts');
    other.igApi.rateLimitedUntil = null;
    // simulate cooldown expiry by backdating the in-memory timestamp through a second account
    ok((await A.saveIgDirectToken('duskfactsin', TOK.IG_HINDI, 'settings')).ok);
    const hin = A.findIgDirectAccount('duskfactsin');
    const r4 = await S.follow(await S.req('POST', '/accounts/' + hin.id + '/sync', { _csrf: csrf }));
    ok(/Instagram API synced @duskfactsin \(instagram\): \d+ media/.test(r4.text), 'Accounts page Sync uses the token');
  });
  await t('every page renders (200), one <h1>, no nested forms, no "undefined"/"NaN", no token fragments', async () => {
    const acc = A.findIgDirectAccount('theduskfacts');
    const v = A.getDb().videos[0];
    const pages = ['/', '/accounts', '/channels/dusk-facts', '/videos', '/videos/' + v.id, '/compare', '/compare?view=platform', '/compare?view=accounts', '/compare?view=language',
      '/activity', '/reports', '/settings', '/accounts/' + acc.id + '/edit', '/change-password'];
    for (const p of pages) {
      const g = await S.req('GET', p);
      eq(g.status, 200, p);
      const html = stripScriptsStyles(g.text);
      eq((html.match(/<h1[\s>]/g) || []).length, 1, 'h1 count on ' + p);
      const nf = nestedForms(g.text); ok(nf.max === 1 && nf.balanced, 'forms on ' + p + ' ' + JSON.stringify(nf));
      ok(!/\bundefined\b|\bNaN\b|\[object Object\]/.test(html), 'junk on ' + p + ': ' + (/(.{60})(undefined|NaN|\[object Object\])/.exec(html) || [])[0]);
      ok(/<html lang="en">/.test(g.text) && /class="skip-link"/.test(g.text), 'lang/skip link ' + p);
      ok(!/<img(?![^>]*\balt=)[^>]*>/.test(html), 'img without alt on ' + p);
      eq(tokenLeaks(g.text), [], 'token on ' + p);
    }
  });
  await t('null metrics render as "—" with an "Unavailable (not zero)" hint', async () => {
    const g = await S.req('GET', '/channels/dusk-facts');
    ok(/title="Unavailable \(not zero\)">—</.test(g.text));
  });
  await t('save/test endpoint is rate-limited to 10 per hour per session', async () => {
    let last;
    for (let i = 0; i < 10; i++) last = await S.follow(await S.req('POST', '/settings/instagram-token/save', { _csrf: csrf, account: 'duskfactsin', token: 'IGAA' + 'z'.repeat(60) + i }));
    ok(/Too many token tests from this session \(max 10 per hour\)/.test(last.text), 'the 11th test in this session (1 earlier save + 1 mismatch + 9) must be refused');
  });
  await t('Disconnect removes the token only; videos, snapshots, followers kept', async () => {
    const acc = A.findIgDirectAccount('theduskfacts');
    const nv = A.getDb().videos.filter((x) => x.accountId === acc.id).length, ns = A.getDb().snapshots.length;
    ok(nv > 0);
    const g = await S.follow(await S.req('POST', '/settings/instagram-token/disconnect', { _csrf: csrf, account: 'theduskfacts' }));
    ok(/Token removed for @theduskfacts/.test(g.text));
    eq(acc.oauth.accessTokenEnc, null); ok(!A.isIgDirect(acc));
    eq(A.getDb().videos.filter((x) => x.accountId === acc.id).length, nv); eq(A.getDb().snapshots.length, ns); eq(acc.followers, 48210);
    ok(/Not connected/.test(g.text));
  });
  await t('Refresh All route runs in the background past the wait limit; /sync/status reports progress', async () => {
    ok((await A.saveIgDirectToken('theduskfacts', TOK.IG_DUSK, 'settings')).ok);
    mock.delayMs = 120;
    const r = await S.req('POST', '/sync/all', { _csrf: csrf });
    eq(r.status, 302);
    const g = await S.follow(r);
    ok(/Refresh all is running in the background/.test(g.text), 'background flash');
    ok(/data-sync-running="1"/.test(g.text) && /class="sync-banner"/.test(g.text), 'sync banner + poll flag');
    let st = JSON.parse((await S.req('GET', '/sync/status')).text);
    eq(st.running, true); ok(st.step);
    const dup = await S.follow(await S.req('POST', '/sync/all', { _csrf: csrf }));
    ok(/already running/.test(dup.text), 'second press refused');
    for (let i = 0; i < 200 && st.running; i++) { await new Promise((res) => setTimeout(res, 50)); st = JSON.parse((await S.req('GET', '/sync/status')).text); }
    mock.delayMs = 0;
    eq(st.running, false); ok(st.lastGlobalSyncAt);
    ok(A.getDb().events.some((e) => e.type === 'sync' && /Global sync finished/.test(e.message)));
    ok(Object.keys(st).every((k) => ['ok', 'running', 'label', 'step', 'startedAt', 'finishedAt', 'lastGlobalSyncAt'].includes(k)));
  });
  await t('expiry ≤14 d and ≤3 d warnings, stale badge after 48 h, "does not expire" label', async () => {
    const acc = A.findIgDirectAccount('theduskfacts');
    acc.oauth.tokenExpiresAt = new Date(Date.now() + 10 * DAY + 3600e3).toISOString(); acc.oauth.tokenExpirySource = 'refresh';
    let g = await S.req('GET', '/settings');
    ok(/<div class="notice warn">.*?Token expires in 10 days\.<\/b> Regenerate in Meta app › Instagram › API setup › Generate token, then paste it here\./s.test(g.text), 'warn 14d');
    acc.oauth.tokenExpiresAt = new Date(Date.now() + 2 * DAY + 3600e3).toISOString();
    g = await S.req('GET', '/settings');
    ok(/<div class="notice bad">.*?Token expires in 2 days/s.test(g.text), 'bad 3d');
    acc.oauth.tokenExpiresAt = null; acc.oauth.tokenExpirySource = 'never';
    acc.igApi.lastSuccessAt = new Date(Date.now() - 50 * 3600e3).toISOString(); acc.lastSyncAt = acc.igApi.lastSuccessAt;
    g = await S.req('GET', '/settings');
    ok(/Does not expire \(per Meta debug_token\)/.test(g.text)); ok(/Stale since /.test(g.text), 'stale on settings');
    const ac = await S.req('GET', '/accounts');
    ok(/<span class="pill warn">Stale since /.test(ac.text), 'stale badge on channel card');
  });
  await t('existing routes still work: agent API push/status, CSV/JSON export, backup (encrypted), OAuth start w/o config', async () => {
    const made = A.newAgentKey();
    A.getDb().agents.push({ id: 'agent_st', name: 'Selftest Muse', keyHash: made.keyHash, keyPrefix: made.keyPrefix, createdAt: new Date().toISOString(), revoked: false });
    const push = await S.req('POST', '/api/agent/analytics', { account: { platform: 'instagram', username: 'thetwilightfacts', metrics: { views: 999 } }, videos: [] }, { json: true, headers: { authorization: 'Bearer ' + made.key } });
    eq(push.status, 200);
    eq((await S.req('GET', '/api/agent/status', null, { headers: { authorization: 'Bearer ' + made.key } })).status, 200);
    eq((await S.req('GET', '/api/agent/status')).status, 401);
    eq((await S.req('GET', '/reports/export.csv')).status, 200);
    eq((await S.req('GET', '/reports/export.json')).status, 200);
    const b = await S.req('GET', '/settings/backup');
    eq(b.status, 200); ok(/"accessTokenEnc": "enc:v1:/.test(b.text)); eq(tokenLeaks(b.text), []);
    const o = await S.req('GET', '/oauth/meta/start'); eq(o.status, 302);
    eq((await S.req('GET', '/healthz')).status, 200);
  });
  await S.close();

  // ============================================================ dedupe, snapshots
  section = 'dedupe & snapshots';
  E = loadFresh('dedupe');
  A = E.A;
  await t('Zernio post (/p/CODE) and Graph media (/reel/CODE) merge into one row; Zernio externalId kept', async () => {
    const acc = A.upsertAccount({ platform: 'instagram', username: 'theduskfacts', language: 'english', status: 'connected (Zernio)', source: 'zernio' });
    A.upsertVideo({ accountId: acc.id, externalId: 'zernio-abc', platform: 'instagram', title: 'From Zernio', publishedUrl: 'https://www.instagram.com/p/dmC0DE0/', metrics: { views: 500 } }, 'zernio');
    ok((await A.saveIgDirectToken('theduskfacts', TOK.IG_DUSK, 'settings')).ok);
    await A.syncInstagramDirect(A.findIgDirectAccount('theduskfacts'));
    const rows = A.getDb().videos.filter((v) => A.igShortcode(v.publishedUrl) === 'dmC0DE0');
    eq(rows.length, 1); eq(rows[0].externalId, 'zernio-abc'); eq(rows[0].igMediaId, 'dm0'); eq(rows[0].title, 'Fact 0');
  });
  await t('Instagram-API snapshots: young videos every sync, videos older than 8 days at most ~1/20h', async () => {
    const acc = A.findIgDirectAccount('theduskfacts');
    mock.media['1784100000000001'] = makeMedia('d', 2, { ageDays: (i) => (i === 0 ? 1 : 30) });
    const before = (id) => A.getDb().snapshots.filter((s) => s.videoId === A.getDb().videos.find((v) => v.igMediaId === id).id && s.source === 'instagram-api').length;
    await A.syncInstagramDirect(acc, { manual: true });
    const y1 = before('dm0'), o1 = before('dm1');
    await A.syncInstagramDirect(acc, { manual: true });
    eq(before('dm0'), y1 + 1, 'young: new snapshot'); eq(before('dm1'), o1, 'old: throttled');
    resetMedia();
  });
  await t('snapshot cap keeps 20,000 rows, drops redundant intraday rows first, keeps first/last/young', () => {
    const db2 = A.getDb();
    db2.snapshots = [];
    const old = { id: 'vold', accountId: 'a', publishedAt: new Date(Date.now() - 60 * DAY).toISOString(), metrics: {} };
    db2.videos.push(old);
    const t0 = Date.now() - 40 * DAY;
    for (let i = 0; i < 20600; i++) db2.snapshots.push({ id: 's' + i, videoId: 'vold', at: new Date(t0 + i * 150e3).toISOString(), source: 'zernio', metrics: { views: i } });
    const firstId = db2.snapshots[0].id, lastId = db2.snapshots[db2.snapshots.length - 1].id;
    const removed = A.pruneSnapshots();
    eq(db2.snapshots.length, 20000); eq(removed, 600);
    ok(db2.snapshots.some((s) => s.id === firstId) && db2.snapshots.some((s) => s.id === lastId));
    const days = new Set(db2.snapshots.map((s) => A.istDayKey(Date.parse(s.at))));
    ok(days.size >= 36, 'every day still represented: ' + days.size);
  });

  // ============================================================ env alternative
  section = 'env alternative (optional)';
  await t('IG_TOKEN_<HANDLE> imported once via the same probe+match+encrypt path and removed from process.env', async () => {
    E = loadFresh('env', { IG_TOKEN_THEDUSKFACTS: TOK.IG_DUSK });
    A = E.A;
    ok(!process.env.IG_TOKEN_THEDUSKFACTS, 'removed from env');
    await A.importIgEnvTokens();
    const acc = A.findIgDirectAccount('theduskfacts');
    ok(A.isIgDirect(acc)); eq(acc.oauth.tokenSource, 'env'); ok(/^[0-9a-f]{64}$/.test(acc.oauth.envTokenHmac));
    acc.oauth.accessTokenEnc = A.encryptSecret(TOK.REFRESHED); // simulate a later refresh
    A.saveDb();
    const dir = E.dir;
    for (const k of Object.keys(require.cache)) if (/analytics(-ui)?\.js$/.test(k)) delete require.cache[k];
    process.env.IG_TOKEN_THEDUSKFACTS = TOK.IG_DUSK; process.env.ANALYTICS_DATA_DIR = dir;
    const B = require(path.join(ROOT, 'analytics.js'))._internals;
    const n0 = mock.calls.length;
    await B.importIgEnvTokens();
    eq(mock.calls.length, n0, 'same env token not re-imported after refresh');
    eq(B.decryptSecret(B.findIgDirectAccount('theduskfacts').oauth.accessTokenEnc), TOK.REFRESHED);
  });

  // ============================================================ migration (additive only)
  section = 'migration (additive only)';
  const legacyDb = () => ({
    version: 1, createdAt: '2026-12-01T00:00:00.000Z',
    admin: { username: 'shubham', passwordHash: 'scrypt$00$11', mustChangePassword: false, createdAt: '2026-12-01T00:00:00.000Z', sessionEpoch: 3 },
    sessions: [{ idHash: 'h', username: 'shubham', csrf: 'c', createdAt: '2026-12-01T00:00:00.000Z', expiresAt: '2026-12-08T00:00:00.000Z' }],
    accounts: [
      { id: 'acc_seed1', platform: 'instagram', username: 'thetwilightfacts', displayName: 'Twilight Facts', profilePicture: null, profileUrl: null, language: 'english', status: 'agent-reported', source: 'agent-push', zernioAccountId: null, zernioConnectionId: null, followers: 21000, followersUpdatedAt: '2026-12-20T00:00:00.000Z', lastSyncAt: '2026-12-20T00:00:00.000Z', lastError: null, oauth: null, createdAt: '2026-12-01T00:00:00.000Z', updatedAt: '2026-12-20T00:00:00.000Z', accountMetrics: { views: 5000, reach: 4000, impressions: null, likes: 300, comments: 20, shares: 10, saves: 5, engagementRate: null, watchTimeSeconds: null, avgWatchTimeSeconds: null, retentionRate: null, revenue: null }, accountMetricsUpdatedAt: '2026-12-20T00:00:00.000Z' },
      { id: 'acc_seed2', platform: 'youtube', username: 'Twilight Facts', displayName: 'Twilight Facts', language: 'english', status: 'agent-reported', source: 'agent-push', followers: 5000, lastSyncAt: '2026-12-20T00:00:00.000Z', oauth: null, createdAt: '2026-12-01T00:00:00.000Z', updatedAt: '2026-12-20T00:00:00.000Z' }
    ],
    videos: [{ id: 'vid_seed1', contentId: 'c1', accountId: 'acc_seed1', platform: 'instagram', language: 'english', title: 'Seed reel', publishedUrl: 'https://www.instagram.com/p/tmC0DE0/', publishedAt: '2026-12-19T10:00:00.000Z', thumbnailUrl: null, externalId: 'up-1', source: 'agent-push', generationStatus: null, publishingStatus: 'published', error: null, metrics: { views: 1200, reach: null, impressions: null, likes: 50, comments: 4, shares: null, saves: null, engagementRate: null, watchTimeSeconds: 40000000, avgWatchTimeSeconds: 12, retentionRate: null, revenue: null }, metricsUpdatedAt: '2026-12-20T00:00:00.000Z', createdAt: '2026-12-19T10:00:00.000Z', updatedAt: '2026-12-20T00:00:00.000Z' }],
    snapshots: [{ id: 'snap_seed1', videoId: 'vid_seed1', accountId: 'acc_seed1', at: '2026-12-20T00:00:00.000Z', source: 'agent-push', metrics: { views: 1200 } }],
    followerSnapshots: [{ id: 'fs_seed1', accountId: 'acc_seed1', at: '2026-12-20T00:00:00.000Z', followers: 21000, source: 'agent-push' }],
    events: [{ id: 'ev_seed1', at: '2026-12-20T00:00:00.000Z', type: 'agent-analytics', message: 'seed', status: 'ok' }],
    agents: [{ id: 'agent_seed', name: 'English Muse', keyHash: 'k', keyPrefix: 'agk_xxxxxxxx', createdAt: '2026-12-01T00:00:00.000Z', lastUsedAt: null, revoked: false }],
    zernioConnections: [{ id: 'zernio_seed', label: 'English', defaultLanguage: 'english', apiKeyEnc: 'enc:v1:a:b:c', apiKeyLast4: 'abcd', createdAt: '2026-12-01T00:00:00.000Z', lastSyncAt: null, lastError: null, lastResult: null }],
    oauthConfig: { googleClientId: '', googleClientSecretEnc: null, metaAppId: '', metaAppSecretEnc: null },
    settings: { syncIntervalHours: 6, lastGlobalSyncAt: '2026-12-20T00:00:00.000Z' }
  });
  const leaves = (o, p, acc) => { acc = acc || {}; if (o && typeof o === 'object') { for (const k of Object.keys(o)) leaves(o[k], (p ? p + '.' : '') + k, acc); if (!Object.keys(o).length) acc[p] = Array.isArray(o) ? '[]' : '{}'; } else acc[p] = o; return acc; };
  let migDir;
  await t('legacy db.json loads; every existing value preserved; only additive keys appear; repair runs once', () => {
    E = loadFresh('migration', {}, (dir) => { fs.writeFileSync(path.join(dir, 'db.json'), JSON.stringify(legacyDb(), null, 1)); fs.writeFileSync(path.join(dir, 'secret.txt'), crypto.randomBytes(32).toString('hex') + '\n'); });
    A = E.A; migDir = E.dir;
    const before = leaves(legacyDb()), after = leaves(JSON.parse(fs.readFileSync(path.join(migDir, 'db.json'), 'utf8')));
    const changed = Object.keys(before).filter((k) => before[k] !== after[k] && !(k === 'videos.0.metrics.watchTimeSeconds'));
    eq(changed, [], 'changed/removed: ' + changed.join(','));
    eq(after['videos.0.metrics.watchTimeSeconds'], 40000, 'one-time ms→s repair still applied once');
    const added = Object.keys(after).filter((k) => !(k in before));
    eq(added, ['settings.watchTimeRepairV1At']);
    ok(fs.existsSync(path.join(migDir, 'backups')));
  });
  await t('reload does not apply the watch-time repair again (marker)', () => {
    for (const k of Object.keys(require.cache)) if (/analytics(-ui)?\.js$/.test(k)) delete require.cache[k];
    const j = JSON.parse(fs.readFileSync(path.join(migDir, 'db.json'), 'utf8'));
    j.videos[0].metrics.watchTimeSeconds = 50000000; // legit total (viral reel, seconds)
    fs.writeFileSync(path.join(migDir, 'db.json'), JSON.stringify(j));
    process.env.ANALYTICS_DATA_DIR = migDir;
    const B = require(path.join(ROOT, 'analytics.js'))._internals;
    eq(B.getDb().videos[0].metrics.watchTimeSeconds, 50000000, 'old code would have divided this by 1000');
    A = B;
  });
  await t('new features on a migrated DB: token save + sync are additive (agent data, accountMetrics, Upload-Post row kept)', async () => {
    A.getDb().admin.mustChangePassword = false;
    ok((await A.saveIgDirectToken('thetwilightfacts', TOK.FB_TWI, 'settings')).ok);
    mock.faults[TOK.FB_TWI] = {};
    mock.media['1784100000000002'] = makeMedia('t', 3);
    const acc = A.getDb().accounts.find((a) => a.id === 'acc_seed1');
    ok(A.isIgDirect(acc), 'token saved onto the existing account record');
    await A.syncInstagramDirect(acc);
    eq(acc.accountMetrics.views, 5000); eq(acc.accountMetrics.reach, 4000);
    const seed = A.getDb().videos.find((v) => v.id === 'vid_seed1');
    ok(seed && seed.externalId === 'up-1' && seed.igMediaId === 'tm0', 'Upload-Post row merged by shortcode, not duplicated');
    ok(A.getDb().snapshots.some((s) => s.id === 'snap_seed1') && A.getDb().events.some((e) => e.id === 'ev_seed1') && A.getDb().agents.length === 1);
    const raw = fs.readFileSync(path.join(migDir, 'db.json'), 'utf8');
    eq(tokenLeaks(raw), []);
    resetMedia();
  });
  await t('corrupt db.json is preserved, never overwritten (dbError page, saveDb blocked)', () => {
    const E3 = loadFresh('corrupt', {}, (dir) => fs.writeFileSync(path.join(dir, 'db.json'), '{ this is not json'));
    eq(fs.readFileSync(path.join(E3.dir, 'db.json'), 'utf8'), '{ this is not json');
    ok(fs.readdirSync(E3.dir).some((f) => /^db\.corrupt-\d+\.json$/.test(f)));
    E3.A.saveDb();
    eq(fs.readFileSync(path.join(E3.dir, 'db.json'), 'utf8'), '{ this is not json');
  });
  if (process.env.BASELINE_ANALYTICS) {
    await t('rollback: the previous analytics.js loads the migrated DB and renders pages', async () => {
      for (const k of Object.keys(require.cache)) if (/analytics(-ui)?\.js$/.test(k)) delete require.cache[k];
      process.env.ANALYTICS_DATA_DIR = migDir;
      const old = require(path.resolve(process.env.BASELINE_ANALYTICS));
      const od = old._internals.getDb();
      ok(od.accounts.length >= 2 && od.videos.length >= 1, 'old code sees the data');
      od.admin.mustChangePassword = false;
      od.admin.passwordHash = old._internals.hashPassword(ADMIN_PW);
      const S2 = await startServer(old);
      await S2.login();
      for (const p of ['/', '/accounts', '/settings', '/videos']) eq((await S2.req('GET', p)).status, 200, p);
      await S2.close();
    });
  }

  // ============================================================ secrets never leak
  section = 'secrets';
  await t('no token fragment in any db.json, backup or corrupt-copy file written by the tests', () => {
    const files = [];
    const walk = (d) => { for (const f of fs.readdirSync(d)) { const p = path.join(d, f); if (fs.statSync(p).isDirectory()) walk(p); else if (/\.json$/.test(f)) files.push(p); } };
    walk(TMP);
    ok(files.length > 5);
    const bad = files.filter((f) => tokenLeaks(fs.readFileSync(f, 'utf8')).length);
    eq(bad.map((f) => path.relative(TMP, f)), []);
  });
  await t('no token fragment in any console output (log/warn/error) during all scenarios', () => { eq(tokenLeaks(captured.join('\n')), []); });
  await t('no token fragment in stored events, errors or flash-visible fields', () => {
    for (const m of loaded) {
      const d = m._internals.getDb();
      const text = JSON.stringify(d.events) + JSON.stringify(d.accounts.map((a) => [a.lastError, a.status, a.igApi]));
      eq(tokenLeaks(text), []);
    }
  });
  await t('scrubSecrets removes access_token / client_secret / Bearer values from error text', () => {
    const s = A.scrubSecrets('GET https://graph.facebook.com/x?access_token=' + TOK.FB_TWI + '&client_secret=abc123 Authorization: Bearer ' + TOK.IG_DUSK);
    eq(tokenLeaks(s), []); ok(!/abc123/.test(s));
  });

  // ---------------------------------------------------------------- report
  const passed = results.filter((r) => r.ok).length, failed = results.length - passed;
  const lines = [];
  lines.push('analytics self-test — ' + new Date().toISOString() + ' — node ' + process.version);
  lines.push('target: ' + ROOT);
  let last = '';
  for (const r of results) {
    if (r.section !== last) { lines.push(''); lines.push('## ' + r.section); last = r.section; }
    lines.push((r.ok ? 'PASS  ' : 'FAIL  ') + r.name);
    if (!r.ok) lines.push('      ' + String(r.detail).split('\n').slice(0, 6).join('\n      '));
  }
  lines.push('');
  lines.push('Mock Graph/Zernio/Google requests: ' + mock.calls.length + ' · real network requests: 0 · duration ' + ((Date.now() - started) / 1000).toFixed(1) + 's');
  lines.push('RESULT: ' + passed + ' passed, ' + failed + ' failed');
  const report = lines.join('\n');
  out(report);
  const i = process.argv.indexOf('--report');
  if (i > 0 && process.argv[i + 1]) fs.writeFileSync(process.argv[i + 1], report + '\n');
  fs.rmSync(TMP, { recursive: true, force: true });
  process.exit(failed ? 1 : 0);
})().catch((e) => { out('SELFTEST CRASHED: ' + (e && e.stack)); try { fs.rmSync(TMP, { recursive: true, force: true }); } catch (_) {} process.exit(2); });
