'use strict';

// Presentation-only module: CSS, inline SVG icons, theme bootstrap and the
// small client script. No network calls (except the same-origin sync status
// poll), no runtime dependencies, no external fonts or CDNs.
const iconPaths = {
  logo:'<path d="M4 19V5M4 19h16"/><path d="m8 14 4-5 4 3 4-7"/><circle cx="20" cy="5" r="1.5"/>',
  overview:'<rect x="3" y="3" width="7" height="7" rx="1.4"/><rect x="14" y="3" width="7" height="7" rx="1.4"/><rect x="3" y="14" width="7" height="7" rx="1.4"/><rect x="14" y="14" width="7" height="7" rx="1.4"/>',
  accounts:'<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.9M16 3.2a4 4 0 0 1 0 7.6"/>',
  videos:'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m10 9 5 3-5 3z"/>',
  compare:'<path d="M4 20V4M4 20h16M9 16V8M14 16V4M19 16v-6"/>',
  activity:'<path d="M3 12h4l3-7 4 14 3-7h4"/>',
  reports:'<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 12h8M8 16h8"/>',
  settings:'<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2 2-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5v.2h-2.8v-.2a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1-2-2 .1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H5v-2.8h.2a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.9l-.1-.1 2-2 .1.1a1.7 1.7 0 0 0 1.9.3 1.7 1.7 0 0 0 1-1.5V5h2.8v.2a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1 2 2-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.5 1h.2v2.8h-.2a1.7 1.7 0 0 0-1.5 1z"/>',
  refresh:'<path d="M20 7v5h-5M4 17v-5h5"/><path d="M4.5 9a8 8 0 0 1 13.8-3L20 12M4 12l1.7 6A8 8 0 0 0 19.5 15"/>',
  logout:'<path d="M10 17l5-5-5-5M15 12H3M15 3h5a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1h-5"/>',
  sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>',
  moon:'<path d="M20.9 13.35A9 9 0 1 1 10.65 3.1a7 7 0 0 0 10.25 10.25z"/>',
  menu:'<path d="M4 6h16M4 12h16M4 18h16"/>',
  close:'<path d="M6 6l12 12M18 6 6 18"/>',
  back:'<path d="M19 12H5m6-6-6 6 6 6"/>',
  eye:'<path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6z"/><circle cx="12" cy="12" r="2.5"/>',
  reach:'<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4"/><circle cx="12" cy="12" r="1"/>',
  heart:'<path d="M20.8 8.5c0 4.5-8.8 10-8.8 10s-8.8-5.5-8.8-10a4.5 4.5 0 0 1 8.8-1.2 4.5 4.5 0 0 1 8.8 1.2z"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  shield:'<path d="m12 3 8 4v5c0 5-8 9-8 9s-8-4-8-9V7z"/><path d="m9 12 2 2 4-4"/>',
  arrow:'<path d="M5 12h14m-6-6 6 6-6 6"/>',
  chevron:'<path d="m9 18 6-6-6-6"/>',
  filter:'<path d="M4 7h16M7 12h10m-7 5h4"/><circle cx="8" cy="7" r="1.5" fill="currentColor" stroke="none"/><circle cx="15" cy="12" r="1.5" fill="currentColor" stroke="none"/>',
  inbox:'<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M3 13h5l2 3h4l2-3h5"/>',
  instagram:'<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.5" r="1" fill="currentColor" stroke="none"/>',
  youtube:'<rect x="2.5" y="5.5" width="19" height="13" rx="4"/><path d="m10 9 5 3-5 3z" fill="currentColor" stroke="none"/>',
  copy:'<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
  check:'<path d="m5 12 4 4L19 6"/>',
  search:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/>',
  info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
  alert:'<path d="M12 3 2.5 20h19z"/><path d="M12 10v4M12 17h.01"/>',
  download:'<path d="M12 4v11m-5-5 5 5 5-5M5 20h14"/>',
  'trend-up':'<path d="m3 17 6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  'trend-down':'<path d="m3 7 6 6 4-4 8 8"/><path d="M15 17h6v-6"/>'
};
function icon(name, cls='') { return '<svg class="ui-icon '+cls+'" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'+(iconPaths[name]||iconPaths.activity)+'</svg>'; }

// Mobile-first. Base rules target phones; min-width queries add the sidebar,
// wider grids and roomier spacing. Text colours are chosen for >= 4.5:1 on
// the page and card backgrounds in both themes (checked by the self-test).
const CSS = `
:root{color-scheme:dark;--bg:#07080f;--bg-2:#0c0e18;--card:rgba(255,255,255,.045);--card-2:rgba(255,255,255,.075);--card-hover:rgba(255,255,255,.09);--card-solid:#10121c;--solid:#121521;--line:rgba(255,255,255,.085);--line-2:rgba(255,255,255,.16);--text:#f3f4fa;--muted:#a8afc4;--dim:#8f96ad;--accent:#a78bfa;--accent-2:#c4b5fd;--accent-ink:#160f2e;--focus:#c4b5fd;--link:#c4b5fd;--ok:#4ade80;--ok-bg:rgba(74,222,128,.12);--warn:#fbbf24;--warn-bg:rgba(251,191,36,.12);--bad:#fb7185;--bad-bg:rgba(251,113,133,.13);--info:#7dd3fc;--info-bg:rgba(125,211,252,.1);--sk1:rgba(255,255,255,.05);--sk2:rgba(255,255,255,.11);--glow1:rgba(139,92,246,.20);--glow2:rgba(20,184,166,.13);--shadow:0 1px 0 rgba(255,255,255,.04) inset,0 20px 40px -24px rgba(0,0,0,.7);--radius:18px;--radius-sm:12px;--b1:#8b5cf6;--b2:#06b6d4;--bt:#c4b5fd;--topbar-h:56px}
:root[data-theme=light]{color-scheme:light;--bg:#f4f5fa;--bg-2:#ffffff;--card:rgba(255,255,255,.82);--card-2:#ffffff;--card-hover:#ffffff;--card-solid:#ffffff;--solid:#ffffff;--line:rgba(20,24,40,.10);--line-2:rgba(20,24,40,.2);--text:#141828;--muted:#4a5370;--dim:#5b6380;--accent:#6d28d9;--accent-2:#5b21b6;--accent-ink:#ffffff;--focus:#6d28d9;--link:#5b21b6;--ok:#166534;--ok-bg:#e7f6ec;--warn:#a15c07;--warn-bg:#fdf3dc;--bad:#be123c;--bad-bg:#fde8ec;--info:#0369a1;--info-bg:#e4f2fb;--sk1:#eceef5;--sk2:#f7f8fc;--glow1:rgba(139,92,246,.12);--glow2:rgba(20,184,166,.10);--shadow:0 1px 2px rgba(20,24,40,.05),0 16px 32px -24px rgba(20,24,40,.35);--bt:#6d28d9}
.brand-dusk{--b1:#f59e0b;--b2:#8b5cf6;--bt:#fbbf24}.brand-twilight{--b1:#6366f1;--b2:#14b8a6;--bt:#5eead4}.brand-midnight{--b1:#64748b;--b2:#22d3ee;--bt:#67e8f9}.brand-hindi{--b1:#eaa221;--b2:#f43f5e;--bt:#fda4af}
:root[data-theme=light] .brand-dusk{--bt:#7c3aed}:root[data-theme=light] .brand-twilight{--bt:#0f766e}:root[data-theme=light] .brand-midnight{--bt:#0e7490}:root[data-theme=light] .brand-hindi{--bt:#be123c}
*,*::before,*::after{box-sizing:border-box}[hidden]{display:none!important}html{-webkit-text-size-adjust:100%;scroll-behavior:smooth;scroll-padding-top:calc(var(--topbar-h) + 16px)}
body{margin:0;min-height:100vh;background:var(--bg);color:var(--text);font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,"Noto Sans","Noto Sans Devanagari",sans-serif;font-size:14px;line-height:1.5;-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
body::before{content:"";position:fixed;inset:0;z-index:-1;pointer-events:none;background:radial-gradient(900px 520px at 0% -10%,var(--glow1),transparent 65%),radial-gradient(800px 480px at 110% 0%,var(--glow2),transparent 60%)}
a{color:var(--link);text-decoration:none}a:hover{text-decoration:underline;text-underline-offset:3px}
button,input,select,textarea{font:inherit;color:inherit}:focus-visible{outline:2px solid var(--focus);outline-offset:2px;border-radius:6px}
.ui-icon{flex:0 0 auto;vertical-align:middle;width:18px;height:18px}h1,h2,h3,p{margin-top:0}
h1{font-size:26px;line-height:1.15;letter-spacing:-.03em;font-weight:750;margin:0}h2{font-size:18px;line-height:1.25;font-weight:700;letter-spacing:-.02em;margin:28px 0 12px}h3{font-size:15px;font-weight:700;letter-spacing:-.01em;margin:0 0 10px;display:flex;align-items:center;gap:8px}p{margin-bottom:12px}b,strong{font-weight:650}
.num{font-variant-numeric:tabular-nums lining-nums;font-feature-settings:"tnum" 1,"lnum" 1}.muted{color:var(--muted);font-size:13.5px;line-height:1.6}.small{color:var(--muted);font-size:12px;line-height:1.55}.nowrap{white-space:nowrap}
.text-ok{color:var(--ok)}.text-warn{color:var(--warn)}.text-bad{color:var(--bad)}.text-idle{color:var(--muted)}
.skip-link{position:absolute;left:12px;top:-60px;z-index:200;background:var(--accent);color:var(--accent-ink);padding:10px 14px;border-radius:10px;font-weight:650}.skip-link:focus{top:12px}
.nav-progress{position:fixed;top:0;left:0;height:2px;width:0;z-index:300;background:linear-gradient(90deg,var(--accent),#22d3ee);opacity:0;transition:opacity .2s}.is-navigating .nav-progress{opacity:1;width:85%;transition:width 6s cubic-bezier(.1,.7,.2,1),opacity .2s}
/* shell */
.app-shell{min-height:100vh}.workspace{min-width:0}
.sidebar{position:fixed;inset:0 auto 0 0;z-index:60;width:min(300px,86vw);height:100dvh;display:flex;flex-direction:column;gap:22px;padding:18px 14px calc(18px + env(safe-area-inset-bottom));overflow-y:auto;background:var(--bg-2);border-right:1px solid var(--line);transform:translateX(-105%);visibility:hidden;transition:transform .24s ease,visibility .24s}
.nav-open .sidebar{transform:none;visibility:visible;box-shadow:0 0 60px rgba(0,0,0,.5)}
.nav-backdrop{display:none;position:fixed;inset:0;z-index:55;border:0;padding:0;width:100%;height:100%;background:rgba(3,4,10,.62)}.nav-open .nav-backdrop{display:block}
.sidebar-top{display:flex;align-items:center;justify-content:space-between;gap:8px}
.brand{display:flex;align-items:center;gap:11px;color:var(--text);padding:2px 6px}.brand:hover{text-decoration:none}.brand-icon{width:40px;height:40px;border-radius:12px;display:grid;place-items:center;flex:none;color:#fff;background:linear-gradient(135deg,#f59e0b,#8b5cf6 55%,#14b8a6);box-shadow:0 8px 22px -10px rgba(139,92,246,.8)}.brand-icon svg{width:22px;height:22px}.brand-text{display:flex;flex-direction:column}.brand-name{font-size:16px;font-weight:750;letter-spacing:-.02em;line-height:1.1}.brand-sub{font-size:11px;color:var(--muted);margin-top:3px}
.nav-group{display:grid;gap:3px;margin-bottom:14px}.nav-label{padding:0 10px;margin-bottom:4px;font-size:10.5px;color:var(--dim);text-transform:uppercase;letter-spacing:.12em;font-weight:700}
.nav-item{display:flex;align-items:center;gap:11px;min-height:44px;padding:10px 12px;border-radius:12px;color:var(--muted);font-weight:560;border:1px solid transparent}.nav-item:hover{background:var(--card);color:var(--text);text-decoration:none}.nav-item.on{color:var(--text);background:linear-gradient(90deg,rgba(139,92,246,.18),rgba(20,184,166,.06));border-color:var(--line)}.nav-item.on .ui-icon{color:var(--accent-2)}:root[data-theme=light] .nav-item.on .ui-icon{color:var(--accent)}
.nav-bottom{margin-top:auto;display:grid;gap:12px}.sidebar-status{padding:12px;border:1px solid var(--line);border-radius:14px;background:var(--card);font-size:12px;color:var(--muted)}.status-heading{display:flex;align-items:center;gap:8px;color:var(--text);font-weight:650;margin-bottom:4px}.status-sub{margin-top:3px}
.profile{display:flex;align-items:center;gap:10px;padding:10px 4px 0;border-top:1px solid var(--line)}.profile-circle{width:34px;height:34px;border-radius:11px;display:grid;place-items:center;font-weight:750;color:var(--accent-ink);background:var(--accent);flex:none}.profile-text{min-width:0;flex:1}.profile-name{font-weight:650;font-size:13px;overflow-wrap:anywhere}.profile-role{font-size:11px;color:var(--muted)}
.topbar{position:sticky;top:0;z-index:40;height:var(--topbar-h);display:flex;align-items:center;justify-content:space-between;gap:8px;padding:0 10px 0 8px;padding-top:env(safe-area-inset-top);background:rgba(7,8,15,.86);border-bottom:1px solid var(--line);-webkit-backdrop-filter:blur(16px) saturate(160%);backdrop-filter:blur(16px) saturate(160%)}
:root[data-theme=light] .topbar{background:rgba(244,245,250,.9)}
.topbar-left{display:flex;align-items:center;gap:6px;min-width:0}.crumb{display:flex;align-items:center;gap:8px;min-width:0;color:var(--muted);font-size:13px}.crumb .crumb-base,.crumb>.ui-icon{display:none}.crumb strong{color:var(--text);font-size:15px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:38vw}
.top-actions{display:flex;align-items:center;gap:6px;flex:none}
.icon-btn{display:inline-flex;align-items:center;justify-content:center;min-width:40px;min-height:40px;padding:8px;border-radius:12px;border:1px solid var(--line);background:var(--card);color:var(--muted);cursor:pointer}.icon-btn:hover{color:var(--text);background:var(--card-hover)}.ghost-icon{border-color:transparent;background:transparent}
.theme-moon{display:none}:root[data-theme=light] .theme-moon{display:inline-block}:root[data-theme=light] .theme-sun{display:none}
.health{display:inline-flex;align-items:center;gap:8px;min-height:40px;padding:6px 10px;border-radius:12px;border:1px solid var(--line);background:var(--card);color:var(--muted);font-size:12px}.health:hover{text-decoration:none;color:var(--text)}.health-text{display:none}
.dots{display:inline-flex;align-items:center;gap:4px}.dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--dim);flex:none}.dot.ok{background:var(--ok);box-shadow:0 0 0 3px var(--ok-bg)}.dot.warn{background:var(--warn);box-shadow:0 0 0 3px var(--warn-bg)}.dot.bad{background:var(--bad);box-shadow:0 0 0 3px var(--bad-bg)}.dot.idle{background:var(--dim)}.dot.run{background:var(--info);box-shadow:0 0 0 3px var(--info-bg);animation:pulse 1.4s ease-in-out infinite}.dot.brand{background:linear-gradient(135deg,var(--b1),var(--b2));box-shadow:none;width:10px;height:10px}.dot-more{font-size:10px;color:var(--muted)}
.b-dusk{--b1:#f59e0b;--b2:#8b5cf6}.b-twilight{--b1:#6366f1;--b2:#14b8a6}.b-midnight{--b1:#64748b;--b2:#22d3ee}.b-hindi{--b1:#eaa221;--b2:#f43f5e}
.last-sync{display:none;align-items:center;gap:6px;color:var(--muted);font-size:12px;white-space:nowrap}.last-sync .ui-icon{width:15px;height:15px}
.btn-refresh{display:inline-flex;align-items:center;gap:7px;min-height:40px;padding:8px 12px;border-radius:12px;border:1px solid transparent;cursor:pointer;font-weight:650;font-size:13px;color:var(--accent-ink);background:linear-gradient(135deg,#c4b5fd,#a78bfa 45%,#67e8f9);box-shadow:0 10px 24px -14px rgba(167,139,250,.9)}:root[data-theme=light] .btn-refresh{color:#fff;background:linear-gradient(135deg,#7c3aed,#6d28d9 50%,#0e7490)}.btn-refresh span{display:none}.btn-refresh:disabled{opacity:.8;cursor:progress}
.sync-banner{position:sticky;top:var(--topbar-h);z-index:35;display:flex;align-items:center;gap:10px;padding:9px 14px;font-size:12.5px;color:var(--text);background:rgba(12,14,24,.86);border-bottom:1px solid var(--line);-webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px)}:root[data-theme=light] .sync-banner{background:rgba(255,255,255,.9)}.sync-banner .ui-icon{color:var(--info)}.sync-bar{position:absolute;left:0;bottom:-1px;height:2px;width:100%;background:linear-gradient(90deg,transparent,var(--info),transparent);background-size:40% 100%;background-repeat:no-repeat;animation:slide 1.3s linear infinite}
main{display:block;max-width:1440px;margin:0 auto;padding:18px 14px calc(96px + env(safe-area-inset-bottom));min-width:0}main:focus{outline:none}
.page-heading{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:12px;margin-bottom:16px}.page-heading p{margin:6px 0 0;color:var(--muted);font-size:13.5px;max-width:720px}
.tabbar{position:fixed;left:0;right:0;bottom:0;z-index:45;display:grid;grid-template-columns:repeat(5,1fr);padding:4px 6px calc(4px + env(safe-area-inset-bottom));background:rgba(9,10,18,.92);border-top:1px solid var(--line);-webkit-backdrop-filter:blur(16px) saturate(160%);backdrop-filter:blur(16px) saturate(160%)}:root[data-theme=light] .tabbar{background:rgba(255,255,255,.95)}
.tab-item{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;min-height:52px;border:0;background:none;border-radius:12px;color:var(--muted);font-size:10.5px;font-weight:600;cursor:pointer}.tab-item:hover{text-decoration:none;color:var(--text)}.tab-item.on{color:var(--text)}.tab-item.on .ui-icon{color:var(--accent-2)}:root[data-theme=light] .tab-item.on .ui-icon{color:var(--accent)}
.foot-note{display:flex;gap:9px;align-items:flex-start;margin-top:36px;padding-top:16px;border-top:1px solid var(--line);font-size:11.5px;color:var(--dim);line-height:1.6}.foot-note .ui-icon{width:16px;height:16px;margin-top:1px}
/* surfaces */
.card{position:relative;min-width:0;background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:16px;box-shadow:var(--shadow);margin-bottom:14px}.card>p:last-child{margin-bottom:0}.card.narrow{max-width:520px}.glass{-webkit-backdrop-filter:blur(14px);backdrop-filter:blur(14px)}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.grid2{display:grid;grid-template-columns:1fr;gap:14px}.metrics-grid{margin:12px 0}.age-grid{margin:0 0 12px}
.section-head{display:flex;justify-content:space-between;align-items:flex-end;gap:12px;margin:28px 0 12px}.section-head h2{margin:0}.section-head p{margin:4px 0 0}.section-head>a{display:inline-flex;align-items:center;gap:6px;font-size:12.5px;font-weight:650;white-space:nowrap}.section-head .ui-icon{width:15px;height:15px}
.backlink{margin:0 0 12px}.backlink a{display:inline-flex;align-items:center;gap:6px;font-weight:600}h2.first{margin-top:0}
/* KPI tiles */
.kpi-grid{display:grid;grid-template-columns:1fr;gap:10px}@media (min-width:340px){.kpi-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
.kpi{position:relative;overflow:hidden;min-width:0;display:flex;flex-direction:column;gap:6px;padding:14px 16px;border-radius:var(--radius);background:var(--card);border:1px solid var(--line);box-shadow:var(--shadow)}
.kpi::after{content:"";position:absolute;inset:auto -30% -60% auto;width:70%;height:120%;background:radial-gradient(closest-side,color-mix(in srgb,var(--b2) 16%,transparent),transparent);pointer-events:none}
.kpi-head{display:flex;align-items:center;justify-content:space-between;gap:8px}.kpi-label{color:var(--muted);font-size:12.5px;font-weight:600;letter-spacing:.01em}.kpi-icon{width:32px;height:32px;border-radius:10px;display:grid;place-items:center;flex:none;color:var(--bt);background:color-mix(in srgb,var(--b1) 14%,transparent);border:1px solid var(--line)}.kpi-icon .ui-icon{width:17px;height:17px}
.kpi-value{font-size:24px;line-height:1.05;font-weight:750;letter-spacing:-.03em;overflow-wrap:anywhere}.kpi-value.is-na{color:var(--muted)}.kpi-sub{color:var(--muted);font-size:11.5px;line-height:1.45}
.kpi-big{padding:14px;gap:6px}.kpi-big .kpi-value{font-size:clamp(26px,7.4vw,42px)}.kpi-big .kpi-icon{width:28px;height:28px}.kpi-spark{margin-top:2px;color:var(--bt)}.spark-cap{display:block;font-size:10.5px;color:var(--dim);margin-top:2px}
.spark{position:relative;display:block;width:100%;max-width:100%;color:var(--bt)}.spark-end{position:absolute;width:7px;height:7px;margin:-3.5px 0 0 -3.5px;border-radius:50%;background:currentColor;box-shadow:0 0 0 2px var(--bg)}.spark svg{display:block;width:100%;height:38px;overflow:visible}.spark-line{fill:none;stroke:currentColor;stroke-width:2;stroke-linejoin:round;stroke-linecap:round;vector-effect:non-scaling-stroke}.spark-dot{fill:currentColor;stroke:var(--bg);stroke-width:1.5;vector-effect:non-scaling-stroke}.spark-bar{fill:currentColor;opacity:.85}.spark-bar.neg{fill:var(--bad)}.spark-gap{fill:var(--line-2)}
.spark-empty{color:var(--dim)}.spark-empty svg line{stroke:var(--line-2);stroke-width:1.5;stroke-dasharray:3 4;vector-effect:non-scaling-stroke}.spark-note{display:block;font-size:10.5px;color:var(--dim);margin-top:2px}
.metric-detail{margin:10px 0}.metric-detail>summary{list-style:none;display:flex;align-items:center;justify-content:space-between;min-height:44px;padding:8px 2px;color:var(--muted);font-weight:650;cursor:pointer;font-size:13px}.metric-detail>summary::-webkit-details-marker{display:none}.metric-detail>summary .ui-icon{transition:transform .2s}.metric-detail[open]>summary .ui-icon{transform:rotate(90deg)}
/* channel cards */
.channel-strip{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(220px,78%);gap:12px;overflow-x:auto;padding:2px 2px 10px;scroll-snap-type:x mandatory;-webkit-overflow-scrolling:touch;scrollbar-width:thin}
.channel-mini,.channel-card,.channel-hero,.ig-card,.video-hero{position:relative;isolation:isolate;overflow:hidden;border-radius:var(--radius);border:1px solid transparent;background:linear-gradient(var(--card-solid),var(--card-solid)) padding-box,linear-gradient(135deg,color-mix(in srgb,var(--b1) 70%,transparent),color-mix(in srgb,var(--b2) 70%,transparent)) border-box;box-shadow:var(--shadow);color:var(--text)}
.channel-mini::before,.channel-card::before,.channel-hero::before,.ig-card::before,.video-hero::before{content:"";position:absolute;inset:0;z-index:-1;pointer-events:none;background:radial-gradient(120% 90% at 0% 0%,color-mix(in srgb,var(--b1) 24%,transparent),transparent 58%),radial-gradient(110% 90% at 100% 100%,color-mix(in srgb,var(--b2) 22%,transparent),transparent 60%)}
:root[data-theme=light] .channel-mini::before,:root[data-theme=light] .channel-card::before,:root[data-theme=light] .channel-hero::before,:root[data-theme=light] .ig-card::before,:root[data-theme=light] .video-hero::before{opacity:.55}
.channel-mini{scroll-snap-align:start;display:flex;flex-direction:column;gap:4px;padding:14px}.channel-mini:hover,.channel-card:hover{text-decoration:none;transform:translateY(-2px);box-shadow:0 24px 44px -24px color-mix(in srgb,var(--b2) 60%,transparent)}.channel-mini,.channel-card{transition:transform .18s,box-shadow .18s}
.ch-top{display:flex;align-items:center;gap:10px;margin-bottom:6px}.ch-name{font-weight:700;flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.ch-big{font-size:30px;font-weight:780;letter-spacing:-.03em;line-height:1}.ch-mini-stats{display:flex;gap:14px;font-size:12px;color:var(--muted);margin-top:6px}.ch-mini-stats b{color:var(--text);font-weight:700}.on-brand{color:var(--bt)}
.ch-avatar{position:relative;width:40px;height:40px;border-radius:13px;flex:none;display:grid;place-items:center;overflow:hidden;background:linear-gradient(135deg,var(--b1),var(--b2));color:#fff;font-weight:800}.ch-avatar img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}.ch-initial{font-size:16px}
.channel-grid{display:grid;grid-template-columns:1fr;gap:14px}.channel-card{display:flex;flex-direction:column;gap:14px;padding:16px}
.ch-head{display:flex;align-items:center;gap:12px}.ch-title{flex:1;min-width:0;display:flex;flex-direction:column}.ch-title strong{font-size:16px}.ch-handles{display:flex;flex-wrap:wrap;gap:2px 12px;overflow-wrap:anywhere}.handle{display:inline-flex;align-items:center;gap:5px;min-width:0}.handle strong{font-weight:600;color:var(--text)}
.ch-hero-row{display:flex;align-items:flex-end;justify-content:space-between;gap:12px}.ch-hero-row .spark{max-width:150px}
.ch-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px 8px;padding:12px 0;border-block:1px solid var(--line)}.ch-stat{display:flex;flex-direction:column;min-width:0}.ch-stat strong{font-size:17px;font-weight:720;letter-spacing:-.02em}
.ch-foot{display:flex;flex-wrap:wrap;align-items:center;gap:8px}.ch-open{margin-left:auto;display:inline-flex;align-items:center;gap:5px;font-size:12.5px;font-weight:650;color:var(--bt)}
.channel-hero{display:flex;flex-direction:column;gap:12px;padding:18px;margin-bottom:14px}.hero-main{display:flex;align-items:center;gap:12px}.hero-main h1,.hero-main h2{margin:0 0 4px;font-size:clamp(22px,6vw,30px)}.hero-main>div{flex:1;min-width:0}.hero-main .ch-avatar{width:52px;height:52px;border-radius:16px}.hero-health{display:flex;flex-wrap:wrap;gap:8px}.hero-acct{display:inline-flex;align-items:center;gap:6px}
.kpi.brand-dusk,.kpi.brand-twilight,.kpi.brand-midnight,.kpi.brand-hindi{border-color:color-mix(in srgb,var(--b2) 30%,var(--line))}
/* pills, tags, chips */
.pill{display:inline-flex;align-items:center;gap:7px;min-height:26px;padding:3px 10px;border-radius:999px;font-size:11.5px;font-weight:650;border:1px solid var(--line);background:var(--card);color:var(--muted);white-space:nowrap}.pill .dot{width:7px;height:7px;box-shadow:none}.pill.ok{color:var(--ok);background:var(--ok-bg)}.pill.warn{color:var(--warn);background:var(--warn-bg)}.pill.bad{color:var(--bad);background:var(--bad-bg)}
.tag{display:inline-flex;align-items:center;gap:4px;padding:3px 9px;border-radius:999px;font-size:11.5px;line-height:1.35;border:1px solid var(--line);background:var(--card);color:var(--muted);white-space:nowrap}.tag.en{color:#c7d2fe;background:rgba(99,102,241,.16)}.tag.hi{color:#fecdd3;background:rgba(244,63,94,.14)}.tag.ok{color:var(--ok);background:var(--ok-bg)}.tag.warn{color:var(--warn);background:var(--warn-bg)}.tag.bad{color:var(--bad);background:var(--bad-bg)}
:root[data-theme=light] .tag.en{color:#3730a3;background:#e8e9fd}:root[data-theme=light] .tag.hi{color:#9f1239;background:#fde5ea}
.chip{display:inline-block;margin-left:4px;padding:1px 6px;border-radius:999px;font-size:10.5px;font-weight:700;vertical-align:1px}.chip.up{color:var(--ok);background:var(--ok-bg)}.chip.down{color:var(--bad);background:var(--bad-bg)}.chip.flat{color:var(--muted);background:var(--card-2)}
.platform{display:inline-flex;align-items:center;gap:4px;font-weight:600}.platform .ui-icon{width:14px;height:14px}.platform.instagram{color:#f9a8d4}.platform.youtube{color:#fca5a5}:root[data-theme=light] .platform.instagram{color:#a21caf}:root[data-theme=light] .platform.youtube{color:#b91c1c}
.acct-cell{display:inline-flex;align-items:center;gap:8px}
/* notices, empty, skeleton */
.notice{display:flex;align-items:flex-start;gap:10px;margin:12px 0;padding:12px 14px;border-radius:14px;border:1px solid var(--line);background:var(--ok-bg);color:var(--text);font-size:13px;line-height:1.55;overflow-wrap:anywhere}.notice>.ui-icon{color:var(--ok);margin-top:1px}.notice a{color:inherit;text-decoration:underline}.notice.warn{background:var(--warn-bg)}.notice.warn>.ui-icon{color:var(--warn)}.notice.bad{background:var(--bad-bg)}.notice.bad>.ui-icon{color:var(--bad)}.notice.info{background:var(--info-bg)}.notice.info>.ui-icon{color:var(--info)}
.onboarding{flex-wrap:wrap;align-items:center}.onboarding>div{flex:1 1 260px}.onboard-title{display:block;font-size:14px;margin-bottom:2px}
.empty{padding:30px 18px;text-align:center;border:1px dashed var(--line-2);border-radius:var(--radius);background:var(--card);color:var(--muted);line-height:1.65}.empty .ui-icon{display:block;width:30px;height:30px;margin:0 auto 8px;color:var(--dim)}.empty strong{display:block;color:var(--text);font-size:15px;margin-bottom:4px}.empty .btn{margin-top:12px}
img.thumb,.ch-avatar,.account-avatar,.ig-avatar{background-color:var(--sk1)}img.thumb{background-image:linear-gradient(90deg,var(--sk1) 0%,var(--sk2) 50%,var(--sk1) 100%);background-size:200% 100%;animation:shimmer 1.4s ease-in-out infinite}
/* forms & buttons */
label{display:block;color:var(--muted);font-size:12.5px;font-weight:600;margin:12px 0 6px}label.check{display:flex;align-items:center;gap:8px;color:var(--text)}
input,select,textarea{width:100%;max-width:100%;min-height:44px;padding:10px 12px;border-radius:12px;border:1px solid var(--line-2);background:var(--card-2);color:var(--text);outline:none}input::placeholder{color:var(--dim)}input:focus,select:focus,textarea:focus{border-color:var(--accent);box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 28%,transparent)}input[type=checkbox]{width:auto;min-height:0;accent-color:var(--accent)}select{appearance:auto}
.card form>input,.card form>select{max-width:620px}.password-wrap{position:relative;display:flex;max-width:620px}.password-wrap input{padding-right:46px}.password-wrap .reveal-pass{position:absolute;right:3px;top:3px;bottom:3px;min-height:0;min-width:38px;border:0;background:transparent}
button,.btn{display:inline-flex;align-items:center;justify-content:center;gap:7px;min-height:44px;padding:10px 16px;border-radius:12px;border:1px solid transparent;cursor:pointer;font-size:13.5px;font-weight:650;line-height:1.2;text-decoration:none;color:var(--accent-ink);background:var(--accent);transition:filter .15s,transform .15s,background .15s}button:hover,.btn:hover{filter:brightness(1.07);text-decoration:none}button:active,.btn:active{transform:translateY(1px)}
button.ghost,.btn.ghost{background:var(--card-2);color:var(--text);border-color:var(--line-2)}button.ghost:hover,.btn.ghost:hover{background:var(--card-hover)}button.danger{background:var(--bad-bg);color:var(--bad);border-color:color-mix(in srgb,var(--bad) 35%,transparent)}button.wide{width:100%}button:disabled{opacity:.7;cursor:progress}button.is-busy .ui-icon,.btn-refresh.is-busy .ui-icon,.spin{animation:rotate 1s linear infinite}
.copy-inline{min-height:32px;padding:4px 9px;font-size:11.5px;background:transparent;color:var(--muted);border-color:var(--line-2);margin-left:4px}.inline{display:inline-block;margin:0}.rowflex{display:flex;flex-wrap:wrap;align-items:center;gap:10px}.rowflex.spaced{margin:14px 0}.rowflex>div{flex:1 1 200px}.align-end{align-self:flex-end}.form-actions{margin:16px 0 4px;display:flex;flex-wrap:wrap;gap:8px}
.filters{display:grid;grid-template-columns:repeat(auto-fit,minmax(96px,1fr));gap:8px;align-items:end;margin:0 0 6px;padding:10px;border-radius:var(--radius);border:1px solid var(--line);background:var(--card)}.filters label{margin:0 0 4px;font-size:11px}.filters select,.filters input{min-height:40px;padding:8px 10px;font-size:13px}.filters button,.filters .btn{min-height:40px}.filter-search{grid-column:1/-1}.filter-actions{grid-column:1/-1;display:flex;gap:8px}.filter-actions>*{flex:1}.filter-note{margin:0 2px 16px;color:var(--dim);font-size:11.5px}
.seg{display:flex;gap:4px;padding:4px;margin-bottom:12px;border-radius:14px;border:1px solid var(--line);background:var(--card);overflow-x:auto}.seg-item{flex:1 0 auto;min-height:40px;display:flex;align-items:center;justify-content:center;padding:8px 12px;border-radius:10px;color:var(--muted);font-weight:650;font-size:13px;white-space:nowrap}.seg-item:hover{text-decoration:none;color:var(--text)}.seg-item.on{color:var(--text);background:linear-gradient(135deg,rgba(139,92,246,.28),rgba(20,184,166,.18));box-shadow:inset 0 0 0 1px var(--line-2)}:root[data-theme=light] .seg-item.on{background:#fff;box-shadow:0 1px 3px rgba(20,24,40,.12)}
/* charts */
.chart-grid{display:grid;grid-template-columns:1fr;gap:14px;margin-top:18px}.chart-grid>.card{margin:0}.chart-card{min-width:0}.chart-header{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-start;gap:10px;margin-bottom:12px}.chart-header h3{margin-bottom:2px}.chart-header .small{margin:0}
.chart-tabs{display:flex;gap:3px;padding:3px;border-radius:11px;border:1px solid var(--line);background:var(--card)}.chart-tabs button{min-height:34px;padding:5px 12px;border-radius:8px;background:transparent;color:var(--muted);font-size:12px}.chart-tabs button[aria-selected=true]{color:var(--text);background:var(--card-hover);box-shadow:inset 0 0 0 1px var(--line-2)}
.plot{position:relative;width:100%;min-height:140px}.plot svg{display:block;width:100%;height:auto;overflow:visible}.plot-grid{stroke:var(--line);stroke-dasharray:3 5}.chart-axis{fill:var(--dim);font-size:10px}.plot-bar{fill:var(--accent);opacity:.9}.plot-bar.secondary{fill:#2dd4bf}.plot-line{fill:none;stroke:var(--accent);stroke-width:2.5;stroke-linejoin:round;stroke-linecap:round}.plot-dot{fill:var(--accent);stroke:var(--bg);stroke-width:2}.plot-point{cursor:crosshair;outline:0}.plot-hit{fill:transparent}.plot-point:hover .plot-hit,.plot-point:focus .plot-hit{fill:color-mix(in srgb,var(--accent) 10%,transparent)}.plot-point:focus-visible .plot-hit{stroke:var(--focus);stroke-width:1.5}.plot-unavailable{stroke:var(--dim);stroke-width:1.4}
.chart-tooltip{position:absolute;z-index:5;display:none;max-width:240px;pointer-events:none;padding:8px 10px;border-radius:10px;border:1px solid var(--line-2);background:var(--solid);color:var(--text);font-size:12px;box-shadow:var(--shadow);transform:translate(-50%,-100%)}.chart-tooltip.visible{display:block}
.chart-legend{display:flex;align-items:center;gap:7px;margin-top:6px;color:var(--muted);font-size:12px}.legend-dot{width:9px;height:9px;border-radius:3px;background:var(--accent)}.legend-dot.mint{background:#2dd4bf}
.lang-summary{display:flex;flex-direction:column;gap:6px}.lang-summary .btn{align-self:flex-start;margin-top:8px}.lang-overview-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:6px 12px;align-items:center;margin:8px 0}.lang-num{text-align:right}.lang-num strong{font-size:19px;letter-spacing:-.02em}
.track{grid-column:1/-1;height:8px;border-radius:999px;overflow:hidden;background:var(--card-2)}.track span{display:block;height:100%;border-radius:inherit;background:linear-gradient(90deg,#6366f1,#a78bfa)}.track.hindi span{background:linear-gradient(90deg,#eaa221,#f43f5e)}.track.p-instagram span{background:linear-gradient(90deg,#f472b6,#a78bfa)}.track.p-youtube span{background:linear-gradient(90deg,#f87171,#fbbf24)}
.platform-mini h3{margin-bottom:2px}.platform-mini a.small{display:inline-flex;align-items:center;gap:5px;font-weight:650}
.band{margin:22px 0}.band-head{display:flex;justify-content:space-between;align-items:flex-end;gap:12px;margin-bottom:10px}.band-head h2{margin:0}.band-head p{margin:4px 0 0}
/* tables */
.table-shell{border:1px solid var(--line);border-radius:var(--radius);background:var(--card);overflow:hidden;box-shadow:var(--shadow);min-width:0}.tblwrap{overflow-x:auto;-webkit-overflow-scrolling:touch;border:1px solid var(--line);border-radius:var(--radius);background:var(--card);max-width:100%;margin-bottom:12px}.table-shell .tblwrap{border:0;border-radius:0;margin:0}.tblwrap.flat{border:0;background:transparent;margin:0}
.tblwrap table{width:100%;min-width:640px;border-collapse:collapse;font-size:13px}.video-table table{min-width:880px}.video-table.wide table{min-width:1180px}.tblwrap th,.tblwrap td{padding:11px 12px;text-align:left;vertical-align:middle;border-bottom:1px solid var(--line)}.tblwrap tr:last-child td{border-bottom:0}
.tblwrap th{position:sticky;top:0;z-index:1;background:var(--solid);color:var(--muted);font-size:11.5px;font-weight:650;white-space:nowrap;letter-spacing:.01em}.tblwrap tbody tr:hover{background:var(--card-hover)}.tblwrap td.num,.metric-cell{font-variant-numeric:tabular-nums;white-space:nowrap}.tblwrap td.na{color:var(--dim)}.total-row td{background:var(--card-2)}.median-row td{background:color-mix(in srgb,var(--accent) 8%,transparent)}
.tblwrap th.sortable button{min-height:0;padding:0;border:0;background:transparent;color:inherit;font:inherit;display:inline-flex;gap:5px;white-space:nowrap}.sort-indicator{color:var(--dim);font-size:11px}.tblwrap th[aria-sort] .sort-indicator{color:var(--accent-2)}
.table-tools,.table-footer{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;padding:10px 12px}.table-tools{border-bottom:1px solid var(--line)}.table-footer{border-top:1px solid var(--line)}.table-tools input{max-width:260px;min-height:38px}.table-footer select{width:auto;min-height:36px;padding:4px 8px}.table-pagination{display:flex;align-items:center;gap:8px}.table-pagination button{min-height:36px;padding:6px 12px;font-size:12px}
.video-info{display:flex;align-items:center;gap:10px;min-width:220px;max-width:380px}.video-text{min-width:0}.thumb,.thumb-placeholder{width:64px;height:42px;border-radius:9px;flex:none;object-fit:cover;display:block}.thumb.sm,.thumb-placeholder.sm{width:48px;height:32px;border-radius:7px}.thumb-placeholder{position:relative;border:1px solid var(--line);background:var(--card-2)}.thumb-placeholder::after{content:"";position:absolute;left:50%;top:50%;margin:-6px 0 0 -4px;border-style:solid;border-width:6px 0 6px 10px;border-color:transparent transparent transparent var(--dim)}.video-title{display:block;color:var(--text);font-weight:650;line-height:1.35}
.bar-cell{min-width:118px}.bar-cell .num{display:block}.minibar{display:block;height:5px;margin-top:5px;border-radius:999px;background:var(--card-2);overflow:hidden}.minibar span{display:block;height:100%;border-radius:inherit;background:linear-gradient(90deg,var(--b1),var(--b2))}
.compare-table table{min-width:980px}
.platform-grid{display:grid;grid-template-columns:1fr;gap:14px}.platform-total{text-align:right}.platform-total .num{display:block;font-size:26px;font-weight:760;letter-spacing:-.03em}
/* accounts */
.account-grid{display:grid;grid-template-columns:1fr;gap:14px}.account-card{display:flex;flex-direction:column;gap:12px}.account-card.brand-dusk,.account-card.brand-twilight,.account-card.brand-midnight,.account-card.brand-hindi{border-top:2px solid var(--b2)}
.account-title{display:flex;align-items:center;gap:12px;min-width:0}.account-title-text{flex:1;min-width:0}.account-title-text strong{display:block;font-size:15px;overflow-wrap:anywhere}
.account-avatar{position:relative;width:46px;height:46px;border-radius:14px;flex:none;display:grid;place-items:center;overflow:hidden;color:var(--accent-2);border:1px solid var(--line)}.account-avatar img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.account-numbers{display:grid;grid-template-columns:1fr 1fr 1.3fr;gap:10px;padding:12px 0;border-block:1px solid var(--line)}.account-numbers strong{display:block;font-size:22px;font-weight:740;letter-spacing:-.02em;margin-top:2px}.account-numbers strong.src{font-size:12.5px;font-weight:650;letter-spacing:0;color:var(--muted)}
.account-bottom{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;margin-top:auto}.account-actions{display:flex;gap:6px}
.health-list{list-style:none;margin:0;padding:0;display:grid;gap:2px}.health-list li{display:grid;grid-template-columns:1fr auto;gap:4px 10px;align-items:center;padding:10px 0;border-bottom:1px solid var(--line)}.health-list li:last-child{border-bottom:0}
.best-worst .card{margin:0}.bw-list{list-style:none;margin:0;padding:0;display:grid;gap:8px}.bw-item{display:flex;align-items:center;gap:10px;min-width:0}.bw-rank{width:22px;text-align:center;color:var(--dim);font-weight:700}.bw-text{flex:1;min-width:0;display:flex;flex-direction:column}.bw-text a{font-weight:650;color:var(--text);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.bw-num{font-weight:750;white-space:nowrap}
.age-card{margin-top:14px}.age-table .spark svg{height:26px}.age-table .spark{max-width:84px}
.video-hero{display:flex;flex-direction:column;gap:14px;padding:16px;margin-bottom:12px}.hero-thumb{width:100%;max-width:280px;aspect-ratio:16/10;object-fit:cover;border-radius:14px}.video-hero h2{margin:0 0 6px}
/* settings */
.settings-nav{display:flex;gap:6px;overflow-x:auto;margin:0 0 6px;padding-bottom:4px}.settings-nav a{flex:none;min-height:36px;display:inline-flex;align-items:center;padding:6px 12px;border-radius:999px;border:1px solid var(--line);background:var(--card);color:var(--muted);font-size:12.5px;font-weight:600}.settings-nav a:hover{color:var(--text);text-decoration:none}
.ig-grid{display:grid;grid-template-columns:1fr;gap:14px;margin-bottom:8px}.ig-card{display:flex;flex-direction:column;gap:10px;padding:16px;scroll-margin-top:calc(var(--topbar-h) + 16px)}.ig-card:target{box-shadow:0 0 0 2px var(--focus),var(--shadow)}
.ig-head{display:flex;flex-wrap:wrap;align-items:center;gap:10px}.ig-avatar{position:relative;width:44px;height:44px;border-radius:14px;display:grid;place-items:center;flex:none;overflow:hidden;color:#fff;background:linear-gradient(135deg,var(--b1),var(--b2))}.ig-avatar img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}.ig-title{flex:1;min-width:140px}.ig-title h3{margin:0;font-size:16px}
.ig-meta{margin:0;display:grid;gap:0;border-block:1px solid var(--line)}.ig-meta>div{display:grid;grid-template-columns:96px minmax(0,1fr);gap:10px;padding:8px 0;border-bottom:1px solid var(--line)}.ig-meta>div:last-child{border-bottom:0}.ig-meta dt{color:var(--muted);font-size:12px;font-weight:600}.ig-meta dd{margin:0;font-size:12.5px;overflow-wrap:anywhere}.ig-meta code{font-size:11px}
.ig-form label{margin-top:4px}.ig-actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}.ig-actions.secondary{margin-top:0}.ig-card .notice{margin:2px 0}
code{padding:2px 6px;border-radius:6px;background:var(--card-2);border:1px solid var(--line);font-size:12px;word-break:break-all;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
hr{border:0;border-top:1px solid var(--line);margin:18px 0}.danger-zone{margin-top:14px}.summary-list{margin:4px 0 0;padding-left:18px;font-size:12.5px;color:var(--muted)}.result-count{margin:-6px 0 10px}
.toast{position:fixed;left:50%;bottom:calc(84px + env(safe-area-inset-bottom));z-index:120;transform:translateX(-50%);max-width:min(360px,calc(100% - 32px));padding:11px 16px;border-radius:12px;border:1px solid var(--line-2);background:var(--solid);color:var(--text);font-size:13px;box-shadow:var(--shadow)}
/* auth */
.auth-body{min-height:100vh}.auth-page{min-height:100vh;display:block}.auth-visual{display:none}.auth-main{position:relative;min-height:100vh;display:flex;align-items:center;justify-content:center;padding:56px 18px 28px}.auth-main .theme-toggle{position:absolute;top:14px;right:14px}.login{width:min(100%,420px)}.login h1{font-size:28px;margin-bottom:6px}.login .card{margin-top:18px;padding:20px}.login .card label:first-of-type{margin-top:0}.auth-mobile-brand{margin-bottom:26px}
.visual-glyph{width:112px;height:112px;border-radius:30px;display:grid;place-items:center;color:#fff;background:linear-gradient(135deg,#f59e0b,#8b5cf6 50%,#14b8a6);box-shadow:0 30px 60px -30px rgba(139,92,246,.9)}.visual-glyph svg{width:64px;height:64px}.brand-swatches{display:flex;gap:10px;margin-top:22px}.sw{width:38px;height:10px;border-radius:999px;background:linear-gradient(90deg,var(--b1),var(--b2))}.auth-footer{display:flex;align-items:center;gap:8px;color:#b8bfd3;font-size:13px}
@keyframes rotate{to{transform:rotate(360deg)}}@keyframes shimmer{0%{background-position:100% 0}100%{background-position:-100% 0}}@keyframes slide{0%{background-position:-40% 0}100%{background-position:140% 0}}@keyframes pulse{50%{opacity:.45}}
@media (min-width:480px){.btn-refresh span{display:inline}.health-text{display:inline}.grid{grid-template-columns:repeat(auto-fit,minmax(160px,1fr))}.kpi-big{padding:16px 18px}}
@media (min-width:640px){h1{font-size:30px}main{padding:22px 20px calc(96px + env(safe-area-inset-bottom))}.card{padding:18px}.grid2{grid-template-columns:repeat(2,minmax(0,1fr))}.account-grid,.channel-grid,.ig-grid,.platform-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.channel-strip{grid-auto-columns:minmax(230px,46%)}.last-sync{display:inline-flex}.video-hero{flex-direction:row;align-items:flex-start}.hero-thumb{width:240px}.health-list li{grid-template-columns:minmax(0,1.4fr) minmax(0,1fr) auto minmax(0,1fr)}}
@media (min-width:900px){:root{--topbar-h:64px}.app-shell{display:grid;grid-template-columns:252px minmax(0,1fr)}.sidebar{position:sticky;top:0;width:auto;height:100vh;transform:none;visibility:visible;padding:22px 14px 18px;background:rgba(10,11,20,.6)}:root[data-theme=light] .sidebar{background:rgba(255,255,255,.7)}.mobile-menu,.mobile-close,.nav-backdrop,.tabbar{display:none!important}.topbar{padding:0 28px}.crumb .crumb-base,.crumb>.ui-icon{display:inline-flex}.crumb .ui-icon{width:14px;height:14px;color:var(--dim)}main{padding:26px 28px 56px}.toast{left:auto;right:24px;bottom:24px;transform:none}.filters{display:flex;flex-wrap:wrap}.filters>div{flex:1 1 150px}.filter-search{flex:1.6 1 220px!important}.filter-actions{flex:0 0 auto!important}
.auth-page{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(400px,.9fr)}.auth-visual{display:flex;flex-direction:column;justify-content:space-between;padding:56px;min-height:100vh;border-right:1px solid var(--line);background:radial-gradient(120% 80% at 0% 0%,rgba(245,158,11,.18),transparent 55%),radial-gradient(100% 80% at 100% 100%,rgba(20,184,166,.18),transparent 55%),#0a0b14;color:#f3f4fa}.auth-visual .brand{color:#f3f4fa}.auth-visual .brand-sub{color:#b8bfd3}.auth-visual .visual-title{font-size:clamp(40px,5vw,64px);font-weight:750;line-height:1.04;letter-spacing:-.04em;margin:28px 0 14px;color:#f3f4fa;max-width:none}.auth-visual p{font-size:16px;color:#c3c9db;max-width:460px;line-height:1.65}.auth-mobile-brand{display:none}}
@media (min-width:1180px){.kpi-grid{grid-template-columns:repeat(4,minmax(0,1fr))}.channel-strip{grid-auto-flow:row;grid-template-columns:repeat(4,minmax(0,1fr));overflow:visible}.chart-grid{grid-template-columns:minmax(0,1.6fr) minmax(0,1fr)}.chart-grid>.chart-card{grid-row:span 2}.ig-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.platform-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.channel-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (min-width:1500px){.channel-grid{grid-template-columns:repeat(4,minmax(0,1fr))}.ch-stats{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important}}
@media (forced-colors:active){.dot,.pill,.btn-refresh{forced-color-adjust:auto}}
`;

const THEME_INIT = '<script>try{var t=localStorage.getItem("duskfacts-theme");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}</script>';

const CLIENT = String.raw`
(function(){
  'use strict';
  var root=document.documentElement, body=document.body;
  function showToast(message){
    var old=document.querySelector('.toast');if(old)old.remove();
    var el=document.createElement('div');el.className='toast';el.setAttribute('role','status');el.textContent=message;body.append(el);
    setTimeout(function(){el.remove()},2600);
  }
  document.querySelectorAll('.theme-toggle').forEach(function(btn){
    function label(){btn.setAttribute('aria-label',root.dataset.theme==='light'?'Switch to dark theme':'Switch to light theme')}
    btn.addEventListener('click',function(){
      var theme=root.dataset.theme==='light'?'dark':'light';
      root.dataset.theme=theme;
      try{localStorage.setItem('duskfacts-theme',theme)}catch(e){}
      label();
    });
    label();
  });
  // Navigation drawer: topbar menu button and the tab bar "More" button.
  var triggers=Array.from(document.querySelectorAll('.mobile-menu,.mobile-menu-alt')), sidebar=document.querySelector('.sidebar'), backdrop=document.querySelector('.nav-backdrop'), closeBtn=document.querySelector('.mobile-close'), lastTrigger=null;
  function setNav(open,trigger){
    body.classList.toggle('nav-open',open);
    triggers.forEach(function(t){t.setAttribute('aria-expanded',String(open))});
    if(open){lastTrigger=trigger||triggers[0];if(closeBtn)closeBtn.focus()}
    else if(lastTrigger&&sidebar&&sidebar.contains(document.activeElement))lastTrigger.focus();
  }
  triggers.forEach(function(t){t.addEventListener('click',function(){setNav(!body.classList.contains('nav-open'),t)})});
  if(closeBtn)closeBtn.addEventListener('click',function(){setNav(false)});
  if(backdrop)backdrop.addEventListener('click',function(){setNav(false)});
  document.addEventListener('keydown',function(e){if(e.key==='Escape'&&body.classList.contains('nav-open'))setNav(false)});
  window.addEventListener('resize',function(){if(innerWidth>=900&&body.classList.contains('nav-open'))setNav(false)});
  document.querySelectorAll('input[type=password]').forEach(function(input){
    var wrapper=document.createElement('div');wrapper.className='password-wrap';
    input.before(wrapper);wrapper.append(input);
    var button=document.createElement('button');button.type='button';button.className='icon-btn reveal-pass';button.setAttribute('aria-label','Show value');button.setAttribute('aria-pressed','false');
    button.innerHTML='<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6z"/><circle cx="12" cy="12" r="2.5"/></svg>';
    button.addEventListener('click',function(){var show=input.type==='password';input.type=show?'text':'password';button.setAttribute('aria-label',show?'Hide value':'Show value');button.setAttribute('aria-pressed',String(show))});
    wrapper.append(button);
  });
  // Secrets typed into forms are never kept around: cleared on back/forward cache restores.
  function clearSecrets(){document.querySelectorAll('input[data-secret]').forEach(function(i){i.value='';if(i.type==='text')i.type='password'})}
  // Pending state for POST buttons (no extra requests; CSRF fields untouched).
  document.addEventListener('submit',function(e){
    var form=e.target;
    if(e.defaultPrevented||!form||String(form.method).toLowerCase()!=='post')return;
    var b=e.submitter||form.querySelector('button[type=submit],button:not([type])');
    requestAnimationFrame(function(){
      if(e.defaultPrevented)return;
      body.classList.add('is-navigating');
      if(!b||b.disabled)return;
      b.classList.add('is-busy');b.setAttribute('aria-busy','true');
      b.dataset.originalLabel=b.innerHTML;b.innerHTML='<span class="busy-text">Working…</span>';
      b.disabled=true;
    });
  });
  document.addEventListener('click',function(e){
    var a=e.target.closest&&e.target.closest('a[href]');
    if(!a||e.defaultPrevented||e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey||a.target==='_blank'||a.hasAttribute('download'))return;
    var url;try{url=new URL(a.href,location.href)}catch(err){return}
    if(url.origin!==location.origin||(url.pathname===location.pathname&&url.search===location.search&&url.hash))return;
    if(/\/(reports\/export|settings\/backup)/.test(url.pathname))return;
    body.classList.add('is-navigating');
  });
  window.addEventListener('pageshow',function(){
    body.classList.remove('is-navigating');clearSecrets();
    document.querySelectorAll('button.is-busy').forEach(function(b){if(b.classList.contains('btn-refresh')&&body.dataset.syncRunning==='1')return;b.disabled=false;b.classList.remove('is-busy');b.removeAttribute('aria-busy');if(b.dataset.originalLabel)b.innerHTML=b.dataset.originalLabel});
  });
  document.querySelectorAll('[data-chart-tabs]').forEach(function(group){
    var buttons=Array.from(group.querySelectorAll('[role=tab]'));
    function activate(btn){
      buttons.forEach(function(b){var active=b===btn;b.setAttribute('aria-selected',String(active));b.tabIndex=active?0:-1;var p=document.getElementById(b.getAttribute('aria-controls'));if(p)p.hidden=!active});
    }
    buttons.forEach(function(b,i){b.addEventListener('click',function(){activate(b)});b.addEventListener('keydown',function(e){if(['ArrowLeft','ArrowRight','Home','End'].indexOf(e.key)<0)return;e.preventDefault();var next=e.key==='Home'?0:e.key==='End'?buttons.length-1:(i+(e.key==='ArrowRight'?1:-1)+buttons.length)%buttons.length;activate(buttons[next]);buttons[next].focus()})});
  });
  document.querySelectorAll('.plot').forEach(function(plot){
    var tip=document.createElement('div');tip.className='chart-tooltip';tip.setAttribute('aria-hidden','true');plot.append(tip);
    function hide(){tip.classList.remove('visible')}
    function show(point){
      tip.textContent=point.dataset.tip;
      var r=plot.getBoundingClientRect(),p=point.getBoundingClientRect();
      tip.classList.add('visible');var half=Math.min(r.width/2,tip.offsetWidth/2+5);
      tip.style.left=Math.max(half,Math.min(r.width-half,p.left+p.width/2-r.left))+'px';
      tip.style.top=Math.max(tip.offsetHeight+6,p.top-r.top+12)+'px';
    }
    plot.querySelectorAll('[data-tip]').forEach(function(p){p.addEventListener('pointerenter',function(){show(p)});p.addEventListener('pointerleave',hide);p.addEventListener('focus',function(){show(p)});p.addEventListener('blur',hide);p.addEventListener('click',function(){show(p)})});
    plot.addEventListener('pointerleave',hide);
  });
  // Sort and paginate only the rows the server returned; URL filters remain authoritative.
  document.querySelectorAll('[data-video-table]').forEach(function(shell){
    var table=shell.querySelector('table'),tbody=table.tBodies[0],rows=Array.from(tbody.rows);
    if(!rows.length)return;
    var controls=document.createElement('div');controls.className='table-tools';
    var search=document.createElement('input');search.type='search';search.placeholder='Filter these videos…';search.setAttribute('aria-label','Filter displayed videos');
    var count=document.createElement('span');count.className='small';count.setAttribute('aria-live','polite');
    controls.append(search,count);shell.prepend(controls);
    var footer=document.createElement('div');footer.className='table-footer';
    var sizeLabel=document.createElement('label');sizeLabel.className='small';sizeLabel.style.margin='0';sizeLabel.textContent='Rows per page ';
    var size=document.createElement('select');size.setAttribute('aria-label','Rows per page');
    [5,10,25,50].forEach(function(n){var o=document.createElement('option');o.value=String(n);o.textContent=String(n);size.append(o)});
    size.value=rows.length<=5?'5':'10';sizeLabel.append(size);
    var pager=document.createElement('div');pager.className='table-pagination';
    var prev=document.createElement('button');prev.type='button';prev.className='ghost';prev.textContent='Previous';
    var next=document.createElement('button');next.type='button';next.className='ghost';next.textContent='Next';
    var pageText=document.createElement('span');pageText.className='small';pager.append(prev,pageText,next);footer.append(sizeLabel,pager);shell.append(footer);
    var page=0,sortIndex=-1,dir=1,header=Array.from(table.tHead.rows[0].cells);
    function update(){
      var term=search.value.trim().toLowerCase();
      var filtered=rows.filter(function(r){return !term||r.textContent.toLowerCase().indexOf(term)>=0});
      if(sortIndex>=0){filtered.sort(function(a,b){
        var x=a.cells[sortIndex].dataset.sortValue,y=b.cells[sortIndex].dataset.sortValue;
        if(x===''||x===undefined)return y===''||y===undefined?0:1;
        if(y===''||y===undefined)return -1;
        if(a.cells[sortIndex].dataset.kind==='number')return dir*(Number(x)-Number(y));
        return dir*x.localeCompare(y,undefined,{numeric:true,sensitivity:'base'});
      })}
      var limit=Number(size.value), total=filtered.length,pages=Math.max(1,Math.ceil(total/limit));page=Math.min(page,pages-1);
      var display=filtered.slice(page*limit,(page+1)*limit);
      rows.forEach(function(r){r.hidden=true});
      display.forEach(function(r){r.hidden=false;tbody.appendChild(r)});
      count.textContent=total+' of '+rows.length+' loaded videos';pageText.textContent=total?('Page '+(page+1)+' of '+pages):'No matches';
      prev.disabled=page<=0;next.disabled=page>=pages-1;
      var no=shell.querySelector('.table-no-match');if(!total&&!no){no=document.createElement('p');no.className='empty table-no-match';no.textContent='No videos match this filter.';table.after(no)}else if(total&&no)no.remove();
    }
    header.forEach(function(th,i){
      if(!th.hasAttribute('data-sort'))return;th.classList.add('sortable');
      var text=th.textContent;th.textContent='';var b=document.createElement('button');b.type='button';b.textContent=text;
      var arrow=document.createElement('span');arrow.className='sort-indicator';arrow.textContent='↕';arrow.setAttribute('aria-hidden','true');b.append(arrow);th.append(b);
      b.addEventListener('click',function(){dir=sortIndex===i?-dir:1;sortIndex=i;page=0;header.forEach(function(h){h.removeAttribute('aria-sort');var a=h.querySelector('.sort-indicator');if(a)a.textContent='↕'});th.setAttribute('aria-sort',dir===1?'ascending':'descending');arrow.textContent=dir===1?'↑':'↓';update()});
    });
    search.addEventListener('input',function(){page=0;update()});size.addEventListener('change',function(){page=0;update()});prev.addEventListener('click',function(){page--;update()});next.addEventListener('click',function(){page++;update()});update();
  });
  document.querySelectorAll('[data-copy-target]').forEach(function(button){
    button.addEventListener('click',function(){
      var target=document.getElementById(button.dataset.copyTarget);
      if(!target)return;
      var text=target.textContent.trim();
      var fallback=function(){var range=document.createRange();range.selectNodeContents(target);var s=window.getSelection();s.removeAllRanges();s.addRange(range);showToast('Text selected. Copy it manually.')};
      if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(text).then(function(){showToast('Copied to clipboard')},fallback);else fallback();
    });
  });
  // While a sync runs: poll the same-origin status endpoint, show the step,
  // reload once it finishes. Bounded to 20 minutes.
  if(body.dataset.syncRunning==='1'&&body.dataset.syncStatusUrl&&window.fetch){
    var started=Date.now(),stepEl=document.querySelector('[data-sync-step]'),labelEl=document.querySelector('[data-sync-label]');
    var poll=function(){
      if(Date.now()-started>20*60*1000)return;
      fetch(body.dataset.syncStatusUrl,{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'}}).then(function(r){return r.ok?r.json():null}).then(function(s){
        if(!s){setTimeout(poll,8000);return}
        if(!s.running){if(labelEl)labelEl.textContent='Sync finished';location.reload();return}
        if(stepEl&&s.step)stepEl.textContent=s.step;
        setTimeout(poll,4000);
      }).catch(function(){setTimeout(poll,8000)});
    };
    setTimeout(poll,3000);
  }
})();
`;
module.exports={CSS,CLIENT,THEME_INIT,icon};
