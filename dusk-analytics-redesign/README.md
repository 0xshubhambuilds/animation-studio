# Dusk Facts Analytics — Instagram direct API + premium redesign (28 Dec 2026)

Replacement files for the live dashboard at `~/workspace/altare-server/`. **Not deployed.**

| File | Deploy? | What it is |
|---|---|---|
| `analytics.js` | yes — replaces the current file | server: storage, sync, pages, routes |
| `analytics-ui.js` | yes — replaces the current file | CSS, icons, theme bootstrap, client script |
| `README.md` | no | this note |
| `selftest/analytics-selftest.js` | no | self-test (mock Graph API, temp data dirs) |
| `selftest/SELFTEST-REPORT.txt` | no | output of the last self-test runs |
| `SHA256SUMS` | no | checksums of all files above |

Still dependency-free Node ≥18, server-rendered, no CDN, no web fonts (system font stack), inline SVG icons. `server.js`, `app.js` and `analytics-data/` are untouched. There is no migration step to run: the new code reads the existing `db.json` and only adds fields.

---

## 1. Instagram direct API (paste token)

**Settings → Instagram direct API** has one card per account: `@theduskfacts` (English), `@thetwilightfacts` (English), `@themidnightmechanics` (English), `@duskfactsin` (Hindi).

Each card shows its status (not connected / connected + username verified / reconnect needed), host, verification time, token age and expiry, last sync and result, last error, a password input ("paste token — stored encrypted, never shown again"), **Save & test**, **Sync now** and **Disconnect**.

### Save & test (`POST /settings/instagram-token/save`)
- Admin session + CSRF, as for every other form. Limited to 10 tests per hour per session.
- The token is trimmed and shape-checked (40–4096 chars, `[A-Za-z0-9._-]`; a leading `Bearer ` is removed; app tokens containing `|` are rejected) before any Meta call.
- The token is probed server-side with 15 s per request and a 60 s total budget, stopping at the first host that accepts it:
  1. `graph.instagram.com/me?fields=user_id,username,…` (Instagram Login tokens).
  2. `graph.facebook.com/me`, then:
     - `/me/assigned_instagram_accounts`: **Unified Login tokens**. Meta's current docs say tokens from *API setup with Unified login* are business-integration **system-user tokens**, `/me` returns the system user, and Instagram account IDs come from this edge. The brief's `/me/accounts` alone would not find them.
     - `/me/accounts` (Facebook Login user tokens, via the Page's `instagram_business_account`).
     - `/me` as a Page token.
     - `/{knownIgId}` (IDs already stored for that username).
- The token is saved **only** if Meta returns the card's exact username (case-insensitive). On a mismatch the card says which account(s) the token belongs to, and nothing is written.
- Stored on the existing account record (found by platform + username, else by IG ID, else created): `acc.oauth = { igUserId, accessTokenEnc: encryptSecret(token), tokenHost: 'instagram'|'facebook', tokenSavedAt, tokenExpiresAt|null, tokenLast4, … }`. Existing legacy Meta-OAuth fields on the record are kept untouched.
- Expiry: for graph.facebook.com tokens, `debug_token` supplies the expiry and the granted scopes; `expires_at = 0` shows as "Does not expire". For graph.instagram.com tokens the expiry comes from the first refresh. Until then the card shows "Expiry unknown — refresh attempted weekly". The UI never assumes 60 days.

### Sync (`syncInstagramDirect`, also used by Refresh All)
1. Profile → followers, profile picture, media count, plus a follower snapshot.
2. **Account insights, last 28 days**: `/{igId}/insights?metric=views,reach,accounts_engaged,total_interactions,likes,comments,shares,saves&period=day&metric_type=total_value&since&until`. If one metric breaks the whole request (code 100), each metric is fetched on its own. Missing metrics stay `null`, and `impressions` is always `null` because Meta deprecated it.
3. Media: `/{igId}/media` with the brief's fields, `limit=50`, paged by cursor. Meta's `paging.next` URL is never followed. The first page is always used; later pages only while posts are within 90 days; hard cap 200.
4. Per-media insights, concurrency 4 with a small delay:
   - Reels request `views,reach,likes,comments,shares,saved,total_interactions,ig_reels_avg_watch_time,ig_reels_video_view_total_time`.
   - Other media request the same list without the two `ig_reels_*` metrics.
   - If Meta rejects a metric, the request is retried with `views,reach,likes,comments,shares,saved`, then with `reach,likes,comments,shares,saved`.
   - Watch times are converted ms → s.
   - Stories are skipped.
   - "Not enough viewers" and similar per-post errors do not trigger the fallback retries.
   - Three permission errors with no success stop insights for that account.
   - A 429 stops the media loop; rows already synced are kept.
5. Upsert keyed on the media ID (`v.igMediaId`, source `instagram-api`), with snapshots for history. A reel already imported by Zernio or Upload-Post is matched by its permalink shortcode (`/p/` and `/reel/` both match), so it merges into one row instead of being counted twice.

**Deliberate deviation:** the 28-day insights are stored in `acc.metaInsights28d` (same key names as `accountMetrics`), **not** in `acc.accountMetrics`:
- `accountMetrics` is written by the agent push (Upload-Post) and is the lifetime fallback inside channel totals.
- Writing 28-day period totals there would silently mix them into lifetime KPIs, and the two sources would overwrite each other on every push.

The UI shows the 28-day numbers in their own "Instagram · last 28 days" band, labelled "Meta account insights — period totals, may lag 48h", on the Overview, the channel page and the Compare view.

### Error mapping
| Meta | Meaning shown | Effect |
|---|---|---|
| 190 / 102 (463/467) | "Reconnect needed … generate a new token in Meta app › Instagram › API setup › Generate token and paste it here again" | status `reconnect needed`, history kept, skipped by Refresh All until a new token is saved (Sync now still retries) |
| 10 / 200–299 / 803 | "Permission missing: `instagram_business_manage_insights`" (or whichever permission applies to the host and call) | sync continues without that part |
| 429, 4, 17, 32, 613, 80000–80099 | "Meta rate limit — backing off; existing data kept" | back-off 1 h (or `Retry-After`, max 6 h); Refresh All skips the account until then |
| network / timeout | "Could not reach graph.instagram.com … marked stale" | data kept; "Stale since …" badge after 48 h without a success |

### Refresh All, health and cooldown
- `syncAll()` order is unchanged: Zernio connections, then per account YouTube OAuth, Instagram direct token, legacy Meta OAuth. An account counts as token-connected when `oauth.accessTokenEnc` and `oauth.tokenHost` are set, regardless of any page token.
- Every account runs in its own try/catch, so one bad token never blocks the others. The summary has one line per account and is kept in `settings.lastGlobalSyncSummary` and Activity.
- `POST /sync/all` waits up to 25 s (`ANALYTICS_SYNC_WAIT_MS`). Longer syncs continue in the background instead of hitting a proxy timeout. The header then shows "Syncing…" plus the current step, and the page reloads when the sync ends (it polls `GET /sync/status`).
- The existing `syncInProgress` guard still blocks a second sync.
- Manual Sync (Settings card or Accounts page) has a 60 s cooldown per account.
- Health dots: in the sticky header for every account, plus on channel cards, Accounts and Settings.
  - Green: healthy.
  - Amber: stale over 48 h, not synced yet, last sync had a problem, or token expires within 14 days.
  - Red: reconnect needed, token expired, or token expires within 3 days.

### Token refresh
- The scheduler (15-minute tick) and each sync check whether a refresh is due. It is due when the token is 7+ days old, at most weekly; daily once expiry is within 14 days.
- graph.instagram.com tokens: `GET /refresh_access_token?grant_type=ig_refresh_token` with the Bearer header.
- graph.facebook.com tokens: `fb_exchange_token`, only if the Meta app ID and secret are saved under Settings › OAuth. Otherwise the card shows a warning, and tokens that never expire are not touched.
- On success, the token and its expiry are replaced in a single assignment.
- A refused refresh is checked against the current token first. "Reconnect needed" appears only if the current token is really dead.

### Optional env alternative
`IG_TOKEN_THEDUSKFACTS`, `IG_TOKEN_THETWILIGHTFACTS`, `IG_TOKEN_THEMIDNIGHTMECHANICS`, `IG_TOKEN_DUSKFACTSIN`:
- Read once at boot and removed from `process.env`.
- Go through the same probe, username match and encryption as the Settings form.
- A token saved in Settings always wins.
- An HMAC fingerprint prevents re-importing the same env value after a refresh.

Settings stays the primary path; nothing needs to be set.

### Security
- Tokens exist only as `enc:v1:` values in `db.json`, using the existing `encryptSecret` (AES-256-GCM, key = sha256(secret.txt)); no new crypto.
- Graph calls send `Authorization: Bearer`. The `access_token` query parameter is used only if Meta refuses header auth for a host. `debug_token`, `refresh` and `fb_exchange_token` need the token in the query string. URLs are never logged.
- `scrubSecrets()` strips `access_token=`, `client_secret=`, `fb_exchange_token=`, `Bearer …`, Meta-token-shaped strings and the token itself from every error before it is stored, logged or rendered.
- No token in HTML, client JS, events or logs. Only the last 4 characters are shown, as for Zernio keys.
- The token input uses `type=password` with `autocomplete=off`. The client clears secret inputs on back/forward-cache restores.
- The backup download still contains only encrypted values; the warning is unchanged.

---

## 2. Redesign

- **Look:** dark glass on deep ink, with per-brand gradients:
  - Dusk: amber → violet
  - Twilight: indigo → teal
  - Midnight: graphite → cyan
  - Dusk Facts IN: marigold → rose
- **Typography:** big tabular numerals. The system font stack includes Noto Sans Devanagari for Hindi titles.
- **Sparklines** from snapshots:
  - Followers per IST day: last known value per account; a day is plotted only once every tracked account has data, so there are no fake jumps.
  - Views gained per day: last snapshot of the day minus the previous day's, per video and source, one source per video per day so gains are never double counted. Days without two real snapshots stay empty.
  - Videos published per day.
- **Overview:** KPI tiles with sparklines, a channel strip, the 28-day Meta band, the content chart, English vs Hindi, a By-platform card, top and lowest videos.
- **Channel cards** (Accounts) are clickable and open the full-stats page `/channels/<slug>` in a new tab, as before. That page has:
  - followers trend, lifetime KPIs, 28-day insights
  - by-platform table with health
  - best and lowest videos (lowest = 7+ days old)
  - **age-matched 24h / 72h / 7d views**: snapshot closest to each age within 18–36 h, 60–96 h and 6–9 d, with a chip comparing against the channel median; "—" when no snapshot falls in the window
  - all-videos table
- **Compare** `?view=channels|platform|accounts|language` (default channels). Channels and By-platform are new; the former accounts table and English-vs-Hindi table are the other two tabs.
- **Sticky header:** health dots, "Synced 2h ago", theme toggle and **Refresh all** on every page. A progress banner shows while a sync runs.
- **Mobile-first:** bottom tab bar plus drawer, two-column KPIs, compact filters, scroll-snapping channel strip, safe-area insets.
- **States:** empty states throughout, shimmer placeholders while images load, an explicit "not enough history" sparkline state.
- **Light/dark toggle** kept, with the same `duskfacts-theme` storage key.
- **Accessibility:**
  - Focus rings, skip link, one `<h1>` per page, ARIA labels on sparklines, dots and charts.
  - 44 px touch targets.
  - Contrast of 4.5:1 or better for text and status colours in both themes, checked by the self-test.
  - `prefers-reduced-motion` respected.

---

## 3. Other fixes found while doing this

1. **The client script was dead on the live site.** The current `analytics-ui.js` had CSS appended inside the `CLIENT` script string, so the browser rejected the whole script. Theme toggle, mobile menu, table sorting and copy buttons did not work, and the channel-card CSS never applied. Fixed, and the self-test now parses `CLIENT` as a browser script.
2. **The "one-time" watch-time repair ran on every boot.** It would divide any legitimately large total (a viral reel via the API, above 31.5 M seconds) by 1000 after each restart. It now runs once, recorded in `settings.watchTimeRepairV1At`.
3. **Graph API version.** v21.0 is only available until **21 Jan 2027** (Meta's version table), so all Graph calls now use one constant, **v24.0** (available until 18 Feb 2028). This includes the existing Meta OAuth callback and the legacy sync. Override it with `META_GRAPH_VERSION=vNN.N`. The legacy Facebook-Login sync logic is otherwise unchanged and now sends the token in the header.
4. **Snapshot growth.**
   - Instagram-API snapshots of videos older than 8 days are throttled to about one per 20 h. Young videos keep every sync, which the age matching needs.
   - The existing cap stays at 20,000. When it is exceeded, intraday duplicates of old videos are dropped first, instead of the oldest rows; first, last and young-age snapshots are kept.
5. `fmtNum` no longer prints "1000K" for values between 999,950 and 999,999.

## 4. Routes

| Route | Status |
|---|---|
| `POST /settings/instagram-token/save` | **new** — Save & test (CSRF, admin, 10/h/session) |
| `POST /settings/instagram-token/sync` | **new** — Sync now (60 s cooldown) |
| `POST /settings/instagram-token/disconnect` | **new** — deletes the token only; videos, snapshots and followers stay |
| `GET /sync/status` | **new** — JSON `{running, label, step, startedAt, finishedAt, lastGlobalSyncAt}`, admin session, no secrets |
| `POST /sync/all` | changed — includes token accounts, per-account isolation, background after 25 s |
| `POST /accounts/:id/sync` | changed — token accounts sync through the Instagram API; 60 s cooldown for all accounts |
| `GET /compare` | changed — `?view=` tabs (default `channels`) |
| `GET /channels/:slug` | changed — full-stats page redesigned (same URL) |
| everything else | unchanged — login/logout/password, CSRF, `/api/agent/*`, Zernio, OAuth start/callback, exports, backup, `/healthz` |

## 5. Data added (additive only)

- `account.oauth`: `tokenHost`, `tokenSource`, `tokenVia`, `tokenSavedAt`, `tokenExpiresAt`, `tokenExpirySource`, `tokenScopes`, `tokenType`, `tokenLast4`, `tokenRefreshedAt`, `tokenRefreshCheckedAt`, `tokenRefreshError`, `tokenDisconnectedAt`, `envTokenHmac`, `pageId`.
- `account.igApi`: verification, last success/attempt/result, error, reconnect, back-off, warnings.
- `account.metaInsights28d`.
- `video`: `igMediaId`, `igMediaType`, `igProductType`, `igInsights`, `lastSnapshotAt`.
- `settings`: `watchTimeRepairV1At`, `lastGlobalSyncSummary`.

No field is removed or renamed. **Rollback** = put the previous two files back. The self-test confirms the previous `analytics.js` loads the migrated DB and renders its pages.

## 6. Deploy (Muse)

1. Verify: `sha256sum -c SHA256SUMS`.
2. Optional (needs a Node ≥18 box, no network, no secrets): `node selftest/analytics-selftest.js`. It must end with `RESULT: 74 passed, 0 failed`.
3. Copy `analytics.js` and `analytics-ui.js` over the current files in `~/workspace/altare-server/`. The daily backup in `analytics-data/backups/` already exists; an extra copy of `db.json` before the restart costs nothing.
4. Restart the app. Check `/healthz`, log in, open Settings › Instagram direct API.

## 7. Shubham (about 2 minutes)

1. Settings › **Instagram direct API**.
2. Paste each token into its own card, press **Save & test**. The card must say "Connected · @username verified".
3. Press **Refresh all** once and tell Muse "done". Never paste tokens in chat.

If a card rejects a token, it says why: mismatch (it names the account the token belongs to), expired, or missing permission (it names the permission).

## 8. Self-test

`node selftest/analytics-selftest.js [--report FILE]` runs 74 checks in 2–4 s:
- Global `fetch` is replaced by a mock of graph.instagram.com, graph.facebook.com, Zernio and Google, built from Meta's current docs (0 real network requests).
- Each scenario gets its own temporary `ANALYTICS_DATA_DIR`, deleted afterwards.
- All tokens are random fakes.
- Set `BASELINE_ANALYTICS=<old analytics.js>` to add the rollback check.

Covered:
- Probe match, mismatch and case on both hosts; Unified, Facebook-Login and Page tokens.
- 190 / 10 / 4 / 429 / network handling during save and during sync.
- Insights mapping, nulls and ms→s; the three-step fallback; stories; concurrency cap of 4; paging and 90-day window.
- Refresh All isolation (Zernio, YouTube and legacy Meta OAuth still sync next to a revoked, a rate-limited and an offline token).
- Refresh and expiry rules; route CSRF; rate limit and cooldown; background sync and `/sync/status`.
- Every page rendering with exactly one `<h1>`, no nested forms, no undefined/NaN and no token fragments.
- Shortcode dedupe; snapshot throttle and cap; env import.
- Additive migration of a legacy `db.json`, including rollback to the old code.
- Corrupt-DB preservation.
- No token fragment in `db.json`, backups, console output or events.
- Contrast ratios; no new dependencies, CDN or fonts.

Results from 27 Dec 2026, with `TZ=America/Los_Angeles` to prove IST bucketing does not depend on the server timezone:
- Node 18.20.8: 74/74 passed.
- Node 24.24.0: 74/74 passed.

`node --check` is clean for all three JS files.

### Not verifiable here
These are mocked from Meta's docs, not observed live:
- Whether graph.instagram.com accepts `Authorization: Bearer` on every edge. If it refuses, the code falls back to the query parameter for that host for the rest of the process.
- Whether `debug_token` works on a system-user token. If not, expiry shows as unknown.

Instagram CDN thumbnail URLs expire after a while; each sync refreshes them, and broken ones fall back to a placeholder.
