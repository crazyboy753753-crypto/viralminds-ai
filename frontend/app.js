/* VIRALMIND AI v3 — premium dashboard */
const BUILD = "3.0.0";
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const ICONS = {
  overview: '<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
  assistant: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  accounts: '<path d="M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1"/><path d="M14 11a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"/>',
  dna: '<path d="M5 3c0 5 14 5 14 9s-14 4-14 9"/><path d="M19 3c0 5-14 5-14 9s14 4 14 9"/>',
  trends: '<polyline points="3 17 9 11 13 15 21 7"/><polyline points="15 7 21 7 21 13"/>',
  ideas: '<path d="M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 12 2z"/>',
  studio: '<rect x="2" y="5" width="14" height="14" rx="2"/><polygon points="22 8 16 12 22 16"/>',
  voice: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v4"/>',
  analytics: '<line x1="4" y1="20" x2="4" y2="10"/><line x1="10" y1="20" x2="10" y2="4"/><line x1="16" y1="20" x2="16" y2="13"/><line x1="22" y1="20" x2="22" y2="8"/>',
  calendar: '<rect x="3" y="4" width="18" height="17" rx="2"/><line x1="3" y1="9" x2="21" y2="9"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="16" y1="2" x2="16" y2="6"/>',
  reports: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="14" y2="17"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.9.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.9V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
};
const icon = (n, s = 18) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${ICONS[n] || ""}</svg>`;

const NAV = [
  { key: "overview", label: "Overview" },
  { key: "assistant", label: "AI Assistant" },
  { key: "accounts", label: "Connected Accounts" },
  { key: "dna", label: "Content DNA" },
  { key: "trends", label: "Trends" },
  { key: "ideas", label: "Ideas" },
  { key: "studio", label: "Video Studio" },
  { key: "voice", label: "Voice Studio" },
  { key: "analytics", label: "Analytics" },
  { key: "calendar", label: "Content Calendar" },
  { key: "reports", label: "Reports" },
  { key: "settings", label: "Settings" },
];

const S = {
  me: null, state: null, profile: null, view: "overview",
  chat: [], busy: false, projects: [], project: null, job: null,
  ideas: [], trends: [], overview: null, calendar: [], notifications: [], dna: null,
  onboarding: { step: 0, data: { language: "hinglish", niche: "", brand_name: "", caption_style: "bold_center", voice_pref: "natural" } },
};

async function api(path, opts = {}) {
  const res = await fetch(path, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  let data = null;
  try { data = await res.json(); } catch (e) { data = null; }
  if (!res.ok) {
    const msg = data && (data.detail || data.error || JSON.stringify(data));
    throw new Error(msg || "HTTP " + res.status);
  }
  return data;
}

function toast(msg, ms = 3400) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(t._h);
  t._h = setTimeout(() => t.classList.add("hidden"), ms);
}

/* ───────────────────────── theme ───────────────────────── */
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme === "light" ? "light" : "dark";
  try { localStorage.setItem("vm_theme", theme); } catch (e) {}
}
function toggleTheme() {
  const cur = document.documentElement.dataset.theme === "light" ? "light" : "dark";
  const next = cur === "light" ? "dark" : "light";
  applyTheme(next);
  if (S.profile) S.profile.theme = next;
  api("/api/profile", { method: "PUT", body: JSON.stringify({ theme: next }) }).catch(() => {});
}

/* ───────────────────────── auth ───────────────────────── */
let authMode = "login";
function initAuth() {
  $$(".auth-tab").forEach((b) => {
    b.onclick = () => {
      authMode = b.dataset.mode;
      $$(".auth-tab").forEach((x) => x.classList.toggle("active", x === b));
      $("#nameRow").classList.toggle("hidden", authMode !== "register");
      $("#authSubmit").textContent = authMode === "login" ? "Login" : "Create account";
    };
  });
  $("#authForm").onsubmit = async (e) => {
    e.preventDefault();
    $("#authError").textContent = "";
    try {
      const body = { email: $("#authEmail").value, password: $("#authPassword").value };
      if (authMode === "register") body.name = $("#authName").value;
      await api("/api/auth/" + authMode, { method: "POST", body: JSON.stringify(body) });
      await boot();
    } catch (err) { $("#authError").textContent = err.message; }
  };
  $("#logoutBtn").onclick = async () => { await api("/api/auth/logout", { method: "POST" }); location.reload(); };
  $("#demoBtn").onclick = async () => {
    try { await api("/api/auth/demo", { method: "POST" }); await boot(); }
    catch (err) { $("#authError").textContent = err.message; }
  };
}

function showAuth() {
  $("#authView").classList.remove("hidden");
  $("#appView").classList.add("hidden");
  $("#onboardView").classList.add("hidden");
  api("/api/version").then((v) => { if (v.capabilities && v.capabilities.demo_mode) $("#demoBtn").classList.remove("hidden"); }).catch(() => {});
}

async function boot() {
  try { S.me = await api("/api/auth/me"); } catch (e) { showAuth(); return; }
  try {
    S.state = await api("/api/state");
    S.profile = await api("/api/profile");
  } catch (e) { showAuth(); return; }
  applyTheme(S.profile.theme || "dark");
  $("#authView").classList.add("hidden");
  if (!S.profile.onboarding_done) { showOnboarding(); return; }
  showApp();
}

function showApp() {
  $("#onboardView").classList.add("hidden");
  $("#appView").classList.remove("hidden");
  $("#sideUser").textContent = S.me.email;
  const cs = $("#connStatus");
  const n = (S.state.accounts || []).length;
  cs.textContent = n ? `${n} account${n > 1 ? "s" : ""} connected` : "No account connected";
  renderNav();
  go("overview");
}

function renderNav() {
  const nav = $("#sideNav");
  nav.innerHTML = NAV.map((n) =>
    `<button class="side-item ${S.view === n.key ? "active" : ""}" data-view="${n.key}">${icon(n.key)}<span>${n.label}</span></button>`
  ).join("");
  $$(".side-item", nav).forEach((b) => { b.onclick = () => go(b.dataset.view); });
}

/* ───────────────────────── onboarding ───────────────────────── */
function showOnboarding() {
  $("#authView").classList.add("hidden");
  $("#appView").classList.add("hidden");
  $("#onboardView").classList.remove("hidden");
  renderOnboarding();
}

function renderOnboarding() {
  const st = S.onboarding.step;
  const d = S.onboarding.data;
  $("#obStep").textContent = `Step ${st + 1} of 5`;
  const body = $("#obBody");
  const opt = (val, label, sub, key) =>
    `<button class="ob-opt ${d[key] === val ? "sel" : ""}" data-ob="${key}" data-val="${val}"><b>${label}</b><span>${sub}</span></button>`;

  if (st === 0) {
    body.innerHTML = `<h2>Which language do you create in?</h2><p>Scripts, hooks and captions will use this.</p>
      <div class="ob-opts">
        ${opt("hinglish", "Hinglish", "Hindi + English mix", "language")}
        ${opt("hi", "Hindi", "हिंदी", "language")}
        ${opt("en", "English", "English only", "language")}
      </div>`;
  } else if (st === 1) {
    body.innerHTML = `<h2>Your niche and brand</h2><p>Tell the AI what you make and what to call your channel.</p>
      <label class="field">Niche (e.g. print shop, cooking, tech tips)<input class="ob-input" id="obNiche" value="${esc(d.niche)}" placeholder="your niche"></label>
      <label class="field">Brand name<input class="ob-input" id="obBrand" value="${esc(d.brand_name)}" placeholder="brand / channel name"></label>`;
  } else if (st === 2) {
    body.innerHTML = `<h2>Your style</h2><p>Default look and voice — you can change it anytime in Content DNA.</p>
      <div class="ob-opts">
        ${opt("bold_center", "Bold centre captions", "big text, high contrast", "caption_style")}
        ${opt("bottom_karaoke", "Bottom karaoke", "word highlight", "caption_style")}
        ${opt("minimal", "Minimal", "clean, small text", "caption_style")}
      </div>
      <div class="ob-opts" style="margin-top:10px">
        ${opt("natural", "Natural voice", "balanced", "voice_pref")}
        ${opt("energetic", "Energetic voice", "fast, punchy", "voice_pref")}
        ${opt("storytelling", "Storytelling voice", "slow, dramatic", "voice_pref")}
      </div>`;
  } else if (st === 3) {
    const c = (S.state && S.state.capabilities) || {};
    body.innerHTML = `<h2>Connect your accounts</h2><p>Use official OAuth. We never ask for passwords. You can skip and connect later.</p>
      <div class="row">
        <button class="btn primary" id="obGoogle" ${c.youtube_oauth ? "" : "disabled"}>Connect YouTube</button>
        <button class="btn primary" id="obMeta" ${c.meta_oauth ? "" : "disabled"}>Connect Instagram + Facebook</button>
      </div>
      <p class="muted" style="margin-top:12px">${c.youtube_oauth ? "" : "YouTube OAuth is not configured on the server."} ${c.meta_oauth ? "" : "Meta OAuth is not configured on the server."}</p>`;
    const g = $("#obGoogle"); if (g) g.onclick = () => (location.href = "/api/accounts/oauth/google/start");
    const m = $("#obMeta"); if (m) m.onclick = () => (location.href = "/api/accounts/oauth/meta/start");
  } else {
    body.innerHTML = `<h2>Building your Content DNA</h2><p>We'll analyse your connected content and save a profile you can edit.</p>
      <button class="btn primary" id="obFinish">Generate my Content DNA</button>
      <div id="obResult" class="muted" style="margin-top:12px"></div>`;
    $("#obFinish").onclick = finishOnboarding;
  }

  $$(".ob-opt").forEach((b) => {
    b.onclick = () => { S.onboarding.data[b.dataset.ob] = b.dataset.val; renderOnboarding(); };
  });

  const foot = document.createElement("div");
  foot.className = "ob-foot";
  foot.innerHTML = `<button class="btn ghost" id="obBack" ${st === 0 ? "disabled" : ""}>Back</button>
    ${st < 4 ? `<button class="btn primary" id="obNext">Next</button>` : ""}`;
  body.appendChild(foot);
  const back = $("#obBack"); if (back) back.onclick = () => { if (S.onboarding.step > 0) { S.onboarding.step--; renderOnboarding(); } };
  const next = $("#obNext"); if (next) next.onclick = () => {
    if (S.onboarding.step === 1) {
      S.onboarding.data.niche = ($("#obNiche").value || "").trim();
      S.onboarding.data.brand_name = ($("#obBrand").value || "").trim();
    }
    S.onboarding.step++; renderOnboarding();
  };
}

async function finishOnboarding() {
  try {
    await api("/api/profile", { method: "PUT", body: JSON.stringify(S.onboarding.data) });
    await api("/api/profile/onboarding-complete", { method: "POST" });
    await api("/api/dna/rebuild", { method: "POST" });
    S.profile = await api("/api/profile");
    S.state = await api("/api/state");
    showApp();
    toast("Content DNA ready");
  } catch (err) { toast("Could not finish: " + err.message); }
}

function initOnboarding() {
  $("#obSkip").onclick = async () => {
    try { await api("/api/profile/onboarding-complete", { method: "POST" }); S.profile.onboarding_done = true; showApp(); }
    catch (e) { toast(e.message); }
  };
}

/* ───────────────────────── shell ───────────────────────── */
function initShell() {
  $("#menuBtn").onclick = () => { $("#sidebar").classList.toggle("open"); $("#scrim").classList.toggle("show"); };
  $("#scrim").onclick = closeSidebar;
  $("#collapseBtn").onclick = () => $("#appView").classList.toggle("collapsed");
  $("#themeBtn").onclick = toggleTheme;
  $("#refreshBtn") && ($("#refreshBtn").onclick = () => loadState());
  $("#notifBtn").onclick = toggleNotifications;
  $("#profileBtn").onclick = () => go("settings");
  $("#globalSearch").addEventListener("keydown", (e) => {
    if (e.key === "Enter") { const q = e.target.value.trim(); if (q) { S.trendQuery = q; go("trends"); } }
  });
}

function closeSidebar() {
  $("#sidebar").classList.remove("open");
  $("#scrim").classList.remove("show");
}

async function loadState() {
  try {
    S.state = await api("/api/state");
    S.profile = await api("/api/profile");
    renderNav();
    render();
  } catch (e) { /* keep */ }
}

async function toggleNotifications() {
  const p = $("#notifPanel");
  if (!p.classList.contains("hidden")) { p.classList.add("hidden"); return; }
  try {
    const r = await api("/api/notifications");
    S.notifications = r.notifications || [];
    p.innerHTML = S.notifications.length
      ? S.notifications.map((n) => `<div class="notif-item"><b>${esc(n.title)}</b><div class="muted">${esc(n.body)}</div></div>`).join("")
      : `<div class="notif-item muted">No notifications yet.</div>`;
    p.classList.remove("hidden");
    api("/api/notifications/read", { method: "POST" }).catch(() => {});
  } catch (e) { toast(e.message); }
}

async function go(view) {
  S.view = view;
  closeSidebar();
  renderNav();
  try { await loadViewData(view); } catch (e) { toast(e.message); }
  render();
}

async function loadViewData(view) {
  if (view === "overview" || view === "analytics") S.overview = await api("/api/analytics/overview?days=30");
  if (view === "assistant" && !S.chat.length) S.chat = (await api("/api/chat")).messages || [];
  if (view === "studio") S.projects = (await api("/api/studio/projects")).projects || [];
  if (view === "ideas") S.ideas = (await api("/api/ideas")).ideas || [];
  if (view === "trends") S.trends = (await api("/api/trends")).trends || [];
  if (view === "calendar") S.calendar = (await api("/api/calendar")).items || [];
  if (view === "dna") S.dna = (await api("/api/dna")).dna;
  if (view === "accounts" || view === "settings" || view === "voice") {
    S.state = await api("/api/state");
    S.profile = await api("/api/profile");
  }
}

/* ───────────────────────── charts ───────────────────────── */
function drawLine(canvasId, pts) {
  const c = document.getElementById(canvasId);
  if (!c) return;
  const w = c.clientWidth || 300, h = 140;
  const dpr = window.devicePixelRatio || 1;
  c.width = w * dpr; c.height = h * dpr;
  const ctx = c.getContext("2d");
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, w, h);
  if (!pts || pts.length < 2) {
    ctx.fillStyle = "#94A3B8"; ctx.font = "12px Inter, sans-serif";
    ctx.fillText("Not enough data yet — sync an account", 10, h / 2);
    return;
  }
  const vals = pts.map((p) => p.v);
  const max = Math.max(...vals), min = Math.min(...vals);
  const pad = 10;
  const xs = (i) => pad + (i * (w - pad * 2)) / (pts.length - 1);
  const ys = (v) => h - pad - ((v - min) / Math.max(max - min, 1)) * (h - pad * 2);
  ctx.beginPath();
  pts.forEach((p, i) => (i ? ctx.lineTo(xs(i), ys(p.v)) : ctx.moveTo(xs(i), ys(p.v))));
  const g = ctx.createLinearGradient(0, 0, w, 0);
  g.addColorStop(0, "#8B5CF6"); g.addColorStop(1, "#22D3EE");
  ctx.strokeStyle = g; ctx.lineWidth = 2.4; ctx.stroke();
  ctx.lineTo(xs(pts.length - 1), h - pad); ctx.lineTo(xs(0), h - pad); ctx.closePath();
  const fill = ctx.createLinearGradient(0, 0, 0, h);
  fill.addColorStop(0, "rgba(139,92,246,.28)"); fill.addColorStop(1, "rgba(139,92,246,0)");
  ctx.fillStyle = fill; ctx.fill();
}

function drawBars(canvasId, items) {
  const c = document.getElementById(canvasId);
  if (!c) return;
  const w = c.clientWidth || 300, h = 140;
  const dpr = window.devicePixelRatio || 1;
  c.width = w * dpr; c.height = h * dpr;
  const ctx = c.getContext("2d");
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, w, h);
  if (!items || !items.length) return;
  const max = Math.max(...items.map((i) => i.value), 1);
  const bw = (w - 20) / items.length;
  items.forEach((it, i) => {
    const bh = (it.value / max) * (h - 30);
    const x = 10 + i * bw + bw * 0.2, y = h - 20 - bh, ww = bw * 0.6;
    const g = ctx.createLinearGradient(0, y, 0, h);
    g.addColorStop(0, "#8B5CF6"); g.addColorStop(1, "#22D3EE");
    ctx.fillStyle = g; ctx.fillRect(x, y, ww, bh);
    ctx.fillStyle = "#94A3B8"; ctx.font = "11px Inter, sans-serif";
    ctx.fillText(String(it.label).slice(0, 10), x, h - 5);
  });
}

/* ───────────────────────── views ───────────────────────── */
function kpi(label, value, note = "") {
  return `<div class="card kpi"><div class="v">${value}</div><div class="l">${label}</div>${note ? `<div class="n">${note}</div>` : ""}</div>`;
}

function viewOverview() {
  const o = S.overview || { totals: {}, platforms: [], follower_series: [], top_videos: [], insights: {} };
  const t = o.totals || {};
  const dna = S.state.dna || {};
  const reels = (S.state.reels || []).slice(0, 3);
  const trends = (S.state.trends || []).slice(0, 3);
  const conf = Math.round((dna.confidence || 0) * 100);
  return `
    <div class="hero">
      <h2>Your content. Your style. <span style="background:var(--grad);-webkit-background-clip:text;background-clip:text;color:transparent">Supercharged by AI.</span></h2>
      <p>Apne AI content strategist se kuch bhi poochiye — ya seedha niche likh kar video banao.</p>
      <div class="quick-create">
        <input id="quickTopic" placeholder="Topic likho… e.g. passport photo tips">
        <button class="btn primary" id="quickCreate">Create My Next Video</button>
        <button class="btn" id="quickAsk">Ask AI Assistant</button>
      </div>
    </div>
    <div class="grid">
      ${kpi("Followers", (t.followers || 0).toLocaleString())}
      ${kpi("Views", (t.views || 0).toLocaleString())}
      ${kpi("Engagement rate", ((t.engagement_rate || 0) * 100).toFixed(2) + "%", "from stored snapshots")}
      ${kpi("Videos analysed", t.videos || 0)}
    </div>
    <div class="grid" style="margin-top:12px">
      <div class="card"><h3>Follower growth</h3><canvas id="chartFollowers" style="width:100%;height:140px"></canvas></div>
      <div class="card"><h3>Views by platform</h3><canvas id="chartPlatforms" style="width:100%;height:140px"></canvas></div>
    </div>
    <div class="section-title">Content DNA</div>
    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div><b>${esc(dna.niche || "Not set yet")}</b> <span class="muted">· confidence ${conf}%</span></div>
        <button class="btn sm" data-go="dna">Open Content DNA</button>
      </div>
      <div class="confidence" style="margin-top:8px"><i style="width:${conf}%"></i></div>
      <div class="muted" style="margin-top:8px">${esc((dna.recommended_experiments || []).join(" · "))}</div>
    </div>
    <div class="section-title">Trending opportunities</div>
    ${trends.length ? trends.map((x) => `<div class="item"><div class="item-head"><b>${esc(x.topic)}</b><span class="badge">${Math.round(x.score)}</span></div></div>`).join("") : `<div class="empty">No trend data yet. Open Trends → Refresh.</div>`}
    <div class="section-title">Recent videos</div>
    ${reels.length ? reels.map((r) => `<div class="item"><div class="item-head"><b>${esc(r.title || "Reel")}</b><span class="badge">${esc(r.status)}</span></div></div>`).join("") : `<div class="empty">No videos yet. Use "Create My Next Video".</div>`}
  `;
}

function viewAssistant() {
  const msgs = S.chat.map(msgHtml).join("");
  return `<div class="chat-wrap">
    ${S.chat.length ? "" : `<div class="hero" style="margin-top:0"><h2>VIRALMIND AI Assistant</h2><p>Hindi, Hinglish ya English me baat karo — main account dekhta hoon, script likhta hoon, video banata hoon.</p></div>`}
    <div class="thread" id="thread">${msgs}${S.busy ? `<div class="msg ai"><div class="who">VIRALMIND AI</div><div class="bubble"><span class="typing"><i></i><i></i><i></i></span></div></div>` : ""}</div>
    <div class="sugg">
      ${["Mere Instagram account ko analyze karo", "Aaj ke trending topics mere niche ke hisaab se batao", "Meri style mein 30 second ki reel banao", "Meri last videos me kya improve karna chahiye?"].map((s) => `<button data-sugg="${esc(s)}">${esc(s)}</button>`).join("")}
    </div>
    <div class="composer">
      <div class="composer-box">
        <button class="mic" id="micBtn" title="Speak">🎙</button>
        <textarea id="chatInput" rows="1" placeholder="Apne AI content strategist se kuch bhi poochiye..."></textarea>
        <button class="send" id="sendBtn">➤</button>
      </div>
      <div class="composer-hint">Publishing hamesha tumhari permission se hoti hai</div>
    </div>
  </div>`;
}

function reelCardHtml(reel) {
  if (!reel) return "";
  const q = reel.quality || {};
  const plats = ["instagram", "youtube", "facebook"];
  const on = reel.platforms || plats;
  const published = reel.status === "published";
  const badge = published ? `<span class="badge ok">Published</span>`
    : reel.status === "ready" ? `<span class="badge ok">Ready — approval chahiye</span>`
    : `<span class="badge">${esc(reel.status)}</span>`;
  const media = reel.video_url
    ? `<video src="${reel.video_url}" poster="${reel.thumb_url || ""}" controls preload="metadata" playsinline></video>`
    : `<div class="empty">No video</div>`;
  const actions = published ? `<div class="muted">Published 🎉</div>` : `
    <div class="plats">${plats.map((p) => `<label><input type="checkbox" class="plat-chk" value="${p}" ${on.includes(p) ? "checked" : ""}> ${p}</label>`).join("")}</div>
    <div class="reel-actions">
      <button class="btn ok sm" data-approve="${reel.id}">✓ Approve &amp; Publish</button>
      <button class="btn sm" data-regen="${reel.id}">↻ Regenerate</button>
      <button class="btn bad sm" data-reject="${reel.id}">✕ Reject</button>
    </div>`;
  return `<div class="reel-card" data-reel="${reel.id}" data-hash="${esc(reel.content_hash || "")}">
    <div>${media}</div>
    <div>
      <div class="reel-title">${esc(reel.title || "Reel")}</div>
      <div class="reel-meta">${(reel.duration_sec || 0).toFixed(1)}s · quality ${q.score != null ? q.score : "—"}/100 ${badge}</div>
      <textarea class="cap-edit">${esc(reel.caption || "")}</textarea>
      <input type="text" class="tag-edit" value="${esc((reel.hashtags || []).join(", "))}" placeholder="hashtags, comma separated">
      ${actions}
      <div class="reel-note">Approval is bound to this exact video + caption + platforms (hash ${esc((reel.content_hash || "").slice(0, 8))}).</div>
    </div>
  </div>`;
}

function msgHtml(m) {
  const isUser = m.role === "user";
  let card = "";
  if (m.card && m.card.type === "reel") card = reelCardHtml(m.card.reel);
  if (m.card && m.card.type === "trends") {
    card = `<div class="card" style="width:min(520px,100%)">` + m.card.items.map((t) =>
      `<div class="cap-row"><span>${esc(t.topic)}</span><span class="badge">${Math.round(t.score)}</span></div>`).join("") + `</div>`;
  }
  return `<div class="msg ${isUser ? "user" : "ai"}">
    ${isUser ? "" : `<div class="who">VIRALMIND AI</div>`}
    <div class="bubble">${esc(m.text || "")}</div>
    ${card}
  </div>`;
}

function viewAccounts() {
  const c = (S.state && S.state.capabilities) || {};
  const accs = (S.state && S.state.accounts) || [];
  return `
    <div class="card">
      <h3>Connect accounts</h3>
      <div class="row">
        <button class="btn primary" id="connectGoogle" ${c.youtube_oauth ? "" : "disabled"}>Connect YouTube</button>
        <button class="btn primary" id="connectMeta" ${c.meta_oauth ? "" : "disabled"}>Connect Instagram + Facebook</button>
      </div>
      <p class="muted" style="margin:10px 0 0">${c.youtube_oauth ? "YouTube OAuth ready." : "YouTube OAuth needs GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET."} ${c.meta_oauth ? "Meta OAuth ready." : "Meta OAuth needs META_APP_ID / META_APP_SECRET."}</p>
    </div>
    <div class="section-title">Connected</div>
    ${accs.length ? accs.map((a) => `<div class="item">
      <div class="item-head">
        <div><b>${esc(a.display_name || a.handle || a.platform)}</b> <span class="badge">${esc(a.platform)}</span> ${a.is_demo ? `<span class="badge demo">DEMO</span>` : ""}</div>
        <div class="row"><button class="btn sm" data-sync="${a.id}">Sync</button><button class="btn bad sm" data-del="${a.id}">Disconnect</button></div>
      </div>
      <div class="muted">${(a.followers || 0).toLocaleString()} followers · ${a.videos} videos · ${(a.views || 0).toLocaleString()} views · last sync ${a.last_synced_at ? new Date(a.last_synced_at + "Z").toLocaleString() : "never"}</div>
    </div>`).join("") : `<div class="empty">No account connected. Connect YouTube or Meta to pull real analytics.</div>`}
  `;
}

function viewDna() {
  const d = S.dna || {};
  const conf = Math.round((d.confidence || 0) * 100);
  const editable = [
    ["niche", "Niche"], ["brand_voice", "Brand voice"], ["hook_style", "Hook style"], ["audience", "Audience"],
  ];
  return `
    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div><h3 style="margin:0">Content DNA</h3><div class="muted">confidence ${conf}% · sample ${d.sample_size || 0} · source ${esc(d.source || "heuristic")}</div></div>
        <button class="btn primary sm" id="dnaRebuild">Rebuild DNA</button>
      </div>
      <div class="confidence" style="margin-top:8px;width:180px"><i style="width:${conf}%"></i></div>
    </div>
    <div class="dna-grid" style="margin-top:12px">
      ${editable.map(([k, label]) => `<label class="field">${label}<textarea data-dna="${k}" rows="2">${esc(d[k] || "")}</textarea></label>`).join("")}
    </div>
    <div class="card" style="margin-top:8px">
      <div class="dna-block"><h4>Visual identity</h4><div class="chips">${((d.visual_identity && d.visual_identity.palette) || []).map((x) => `<span class="chip">${esc(x)}</span>`).join("")}</div></div>
      <div class="dna-block" style="margin-top:10px"><h4>Editing</h4><div class="muted">${esc(JSON.stringify(d.editing || {}))}</div></div>
      <div class="dna-block" style="margin-top:10px"><h4>Captions</h4><div class="muted">${esc(JSON.stringify(d.captions || {}))}</div></div>
      <div class="dna-block" style="margin-top:10px"><h4>Voice</h4><div class="muted">${esc(JSON.stringify(d.voice || {}))}</div></div>
    </div>
    <div class="section-title">Successful patterns</div>
    <div class="card">${(d.successful_patterns || []).map((x) => `<div class="cap-row"><span>${esc(x)}</span></div>`).join("") || `<div class="muted">Not enough data yet.</div>`}</div>
    <div class="section-title">Underperforming patterns</div>
    <div class="card">${(d.underperforming_patterns || []).map((x) => `<div class="cap-row"><span>${esc(x)}</span></div>`).join("") || `<div class="muted">Not enough data yet.</div>`}</div>
    <div class="section-title">Recommended experiments</div>
    <div class="card">${(d.recommended_experiments || []).map((x) => `<div class="cap-row"><span>${esc(x)}</span></div>`).join("")}</div>
    <div class="section-title">Evidence</div>
    <div class="card">${(d.evidence || []).map((e) => `<div class="cap-row"><span>${esc(e.label)}</span><span>${esc(e.value)} <span class="muted">${esc(e.note || "")}</span></span></div>`).join("")}</div>
    <div class="row" style="margin-top:12px"><button class="btn primary" id="dnaSave">Save changes</button></div>
  `;
}

function viewTrends() {
  const t = S.trends || [];
  return `
    <div class="row" style="justify-content:space-between">
      <div class="row"><input id="trendQ" type="search" placeholder="Search trends…" value="${esc(S.trendQuery || "")}" style="background:var(--bg);border:1px solid var(--line);border-radius:10px;color:var(--text);padding:8px 10px">
      <select id="trendPlat" style="background:var(--bg);border:1px solid var(--line);border-radius:10px;color:var(--text);padding:8px"><option value="">All platforms</option><option value="instagram">Instagram</option><option value="youtube">YouTube</option><option value="facebook">Facebook</option></select></div>
      <button class="btn primary sm" id="refreshTrends">Refresh trends</button>
    </div>
    <div style="margin-top:12px">${t.length ? t.map((x) => `<div class="item">
      <div class="item-head"><b>${esc(x.topic)}</b><span class="badge">${Math.round(x.score)}</span></div>
      <div class="muted">${esc(x.platform)} · ${esc(x.kind)} · ${esc(x.source)} ${x.is_demo ? "· DEMO" : ""}</div>
      <div class="row" style="margin-top:8px"><button class="btn sm primary" data-trendidea="${x.id}">Turn into video idea</button>${x.url ? `<a class="btn sm ghost" href="${esc(x.url)}" target="_blank" rel="noopener">Source</a>` : ""}</div>
    </div>`).join("") : `<div class="empty">No trend data. Press "Refresh trends".</div>`}</div>`;
}

function viewIdeas() {
  const list = S.ideas || [];
  return `
    <div class="row" style="justify-content:space-between">
      <div class="muted">${list.length} ideas</div>
      <button class="btn primary sm" id="genIdeas">Generate ideas</button>
    </div>
    <div style="margin-top:12px">${list.length ? list.map((i) => `<div class="item">
      <div class="item-head"><b>${esc(i.topic)}</b><div class="row"><span class="badge">score ${i.score}</span><span class="badge">${esc(i.generated_by)}</span></div></div>
      <div class="muted">${esc(i.reason || "")}</div>
      <div style="margin-top:6px"><b>Hook:</b> ${esc(i.hook || "")}</div>
      <div class="row" style="margin-top:8px">
        <button class="btn sm primary" data-idea="${i.id}">Create video</button>
        <button class="btn sm" data-hook="${i.id}">Hook Lab</button>
      </div>
    </div>`).join("") : `<div class="empty">No ideas yet. Press "Generate ideas".</div>`}</div>`;
}

function viewStudio() {
  const p = S.project;
  if (!p) {
    const list = S.projects || [];
    return `<div class="row" style="justify-content:space-between"><div class="muted">${list.length} projects</div><button class="btn primary sm" id="newProject">New project</button></div>
      <div style="margin-top:12px">${list.length ? list.map((x) => `<div class="item">
        <div class="item-head"><b>${esc(x.title || "Project " + x.id)}</b><span class="badge">${esc(x.status)}</span></div>
        <div class="muted">${(x.duration_sec || 0).toFixed(1)}s · ${(x.scenes || []).length} scenes</div>
        <div class="row" style="margin-top:8px"><button class="btn sm" data-openproject="${x.id}">Open</button></div>
      </div>`).join("") : `<div class="empty">No video projects yet. Create one from Ideas, Trends or the quick-create box.</div>`}</div>`;
  }
  const job = S.job;
  const scenes = p.scenes || [];
  const jobBox = job ? `<div class="card" style="margin-top:10px">
      <div class="row" style="justify-content:space-between"><b>${esc(job.stage || job.status)}</b><span class="badge">${job.progress || 0}%</span></div>
      <div class="progress"><i style="width:${job.progress || 0}%"></i></div>
      ${job.error ? `<pre>${esc(job.error)}</pre>` : ""}
    </div>` : "";
  const video = p.video_url ? `<video class="reel-video" style="width:100%;max-width:280px;border-radius:14px" controls src="${p.video_url}"></video>` : "";
  return `
    <div class="row" style="justify-content:space-between;margin-bottom:10px">
      <button class="btn sm" id="backProjects">← Projects</button>
      <div class="row"><span class="badge">${esc(p.status)}</span><span class="badge">${esc(p.style || "faceless")}</span></div>
    </div>
    <div class="studio">
      <div>
        ${video}
        <div class="card" style="margin-top:10px">
          <div class="muted">Duration: ${(p.duration_sec || 0).toFixed(1)}s</div>
          <div class="row" style="margin-top:8px">
            <button class="btn sm" data-dur="15">15s</button>
            <button class="btn sm" data-dur="30">30s</button>
            <button class="btn sm" data-dur="45">45s</button>
            <button class="btn sm" data-dur="60">60s</button>
          </div>
        </div>
        <div class="row" style="margin-top:10px">
          <button class="btn primary" id="renderBtn">Render video</button>
          <button class="btn sm" id="hookBtn">Regenerate hook</button>
        </div>
        ${jobBox}
        <div class="stage-list">${(job && job.stage ? `<div class="now">${esc(job.stage)}</div>` : "")}</div>
      </div>
      <div>
        <div class="section-title" style="margin-top:0">Scenes</div>
        ${scenes.map((s, i) => `<div class="scene" data-scene="${i}">
          <div class="scene-head"><span>Scene ${i + 1} · ${esc(s.role || "")}</span><button class="btn sm" data-regen-scene="${i}">↻</button></div>
          <textarea data-scene-text="${i}">${esc(s.text || "")}</textarea>
          <div class="mini"><input data-scene-on="${i}" value="${esc(s.on_screen || "")}" placeholder="on-screen text"><input data-scene-dur="${i}" type="number" step="0.5" value="${s.duration_sec || 4}" style="max-width:80px"></div>
        </div>`).join("")}
        <div class="row" style="margin-top:10px">
          <button class="btn" id="saveScenes">Save scenes</button>
          <button class="btn primary" id="renderBtn2">Render video</button>
        </div>
        <label class="field">Caption<textarea id="projCaption" rows="2">${esc(p.caption || "")}</textarea></label>
        <label class="field">Hashtags<input id="projTags" type="text" value="${esc((p.hashtags || []).join(", "))}"></label>
      </div>
    </div>`;
}

function viewVoice() {
  const c = (S.state && S.state.capabilities) || {};
  return `
    <div class="card">
      <h3>Voice Studio</h3>
      <p class="muted">Generate voiceover with your configured TTS provider (Sarvam / ElevenLabs). If none is configured, the browser voice is used for previews.</p>
      <label class="field">Tone<select id="vTone"><option>natural</option><option>energetic</option><option>storytelling</option><option>emotional</option><option>confident</option><option>educational</option><option>conversational</option></select></label>
      <label class="field">Speed<input id="vSpeed" type="number" step="0.1" min="0.5" max="2" value="1"></label>
      <label class="field">Text<textarea id="vText" rows="3" placeholder="Voiceover text…"></textarea></label>
      <div class="row"><button class="btn primary" id="vGenerate">Generate voiceover</button><button class="btn" id="vPreview">Browser preview</button></div>
      <div id="vOut" style="margin-top:10px" class="muted">${c.tts ? "TTS configured." : "TTS not configured — browser voice only."}</div>
    </div>`;
}

function viewAnalytics() {
  const o = S.overview || { totals: {}, platforms: [], top_videos: [], weak_videos: [], follower_series: [], insights: {} };
  const t = o.totals || {};
  return `
    <div class="grid">
      ${kpi("Followers", (t.followers || 0).toLocaleString())}
      ${kpi("Views", (t.views || 0).toLocaleString())}
      ${kpi("Engagement rate", ((t.engagement_rate || 0) * 100).toFixed(2) + "%", "likes+comments+shares+saves / views")}
      ${kpi("Avg completion", ((t.avg_completion || 0) * 100).toFixed(1) + "%")}
    </div>
    <div class="grid" style="margin-top:12px">
      <div class="card"><h3>Followers over time</h3><canvas id="chartFollowers" style="width:100%;height:140px"></canvas></div>
      <div class="card"><h3>Views by platform</h3><canvas id="chartPlatforms" style="width:100%;height:140px"></canvas></div>
    </div>
    <div class="section-title">Top videos</div>
    ${(o.top_videos || []).map((v) => `<div class="item"><div class="item-head"><b>${esc(v.title)}</b><span class="badge">${esc(v.platform)}</span></div><div class="muted">${(v.views || 0).toLocaleString()} views · ${(v.engagement * 100).toFixed(2)}% engagement · completion ${(v.completion || 0).toFixed(2)}</div></div>`).join("") || `<div class="empty">No analytics data yet.</div>`}
    <div class="section-title">Needs attention</div>
    ${(o.weak_videos || []).map((v) => `<div class="item"><b>${esc(v.title)}</b><div class="muted">${(v.views || 0).toLocaleString()} views</div></div>`).join("") || `<div class="empty">Not enough data.</div>`}
    <div class="section-title">AI insights</div>
    <div class="card">${((o.insights || {}).successful_patterns || []).map((x) => `<div class="cap-row"><span>${esc(x)}</span></div>`).join("") || `<div class="muted">Insights appear after you sync data.</div>`}</div>
  `;
}

function viewCalendar() {
  const items = S.calendar || [];
  if (!items.length) return `<div class="empty">No content scheduled yet.</div>`;
  const byDate = {};
  items.forEach((i) => { (byDate[i.date] = byDate[i.date] || []).push(i); });
  return Object.keys(byDate).sort().reverse().map((d) =>
    `<div class="section-title">${esc(d)}</div>` + byDate[d].map((i) =>
      `<div class="item"><div class="item-head"><b>${esc(i.title || "Reel")}</b><span class="badge">${esc(i.status)}</span></div></div>`).join("")
  ).join("");
}

function viewReports() {
  const w = (S.state && S.state.reports && S.state.reports.weekly) || {};
  return `
    <div class="card">
      <div class="row" style="justify-content:space-between"><h3 style="margin:0">Weekly report</h3><a class="btn sm" href="/api/reports/weekly.csv">Download CSV</a></div>
      <div class="grid" style="margin-top:10px">
        ${kpi("Views", (w.total_views || 0).toLocaleString())}
        ${kpi("Engagement", ((w.engagement_rate || 0) * 100).toFixed(2) + "%")}
        ${kpi("Reels published", w.reels_published || 0)}
        ${kpi("Ideas", w.ideas_generated || 0)}
      </div>
      <div class="muted" style="margin-top:10px">${esc(w.note || "")}</div>
    </div>
    <div class="card" style="margin-top:12px">
      <div class="row" style="justify-content:space-between"><h3 style="margin:0">Monthly report</h3><a class="btn sm" href="/api/reports/monthly.csv">Download CSV</a></div>
      <div class="muted" style="margin-top:8px">Open Analytics for full monthly detail.</div>
    </div>`;
}

function viewSettings() {
  const p = S.profile || {};
  const c = (S.state && S.state.capabilities) || {};
  const rows = Object.entries(c).map(([k, v]) => `<div class="cap-row"><span>${k}</span><span class="badge ${v ? "ok" : "warn"}">${v ? "on" : "off"}</span></div>`).join("");
  return `
    <div class="card">
      <h3>Profile</h3>
      <div class="grid">
        <label class="field">Name<input id="pName" type="text" value="${esc(p.name || "")}"></label>
        <label class="field">Language<select id="pLang"><option value="hinglish" ${p.language === "hinglish" ? "selected" : ""}>Hinglish</option><option value="hi" ${p.language === "hi" ? "selected" : ""}>Hindi</option><option value="en" ${p.language === "en" ? "selected" : ""}>English</option></select></label>
        <label class="field">Niche<input id="pNiche" type="text" value="${esc(p.niche || "")}"></label>
        <label class="field">Brand name<input id="pBrand" type="text" value="${esc(p.brand_name || "")}"></label>
        <label class="field">Default duration<select id="pDur"><option value="15" ${p.default_duration === 15 ? "selected" : ""}>15s</option><option value="30" ${p.default_duration === 30 ? "selected" : ""}>30s</option><option value="45" ${p.default_duration === 45 ? "selected" : ""}>45s</option><option value="60" ${p.default_duration === 60 ? "selected" : ""}>60s</option></select></label>
        <label class="field">Caption style<select id="pCap"><option value="bold_center" ${p.caption_style === "bold_center" ? "selected" : ""}>Bold centre</option><option value="bottom_karaoke" ${p.caption_style === "bottom_karaoke" ? "selected" : ""}>Bottom karaoke</option><option value="minimal" ${p.caption_style === "minimal" ? "selected" : ""}>Minimal</option></select></label>
        <label class="field">Voice preference<select id="pVoice"><option value="natural" ${p.voice_pref === "natural" ? "selected" : ""}>Natural</option><option value="energetic" ${p.voice_pref === "energetic" ? "selected" : ""}>Energetic</option><option value="storytelling" ${p.voice_pref === "storytelling" ? "selected" : ""}>Storytelling</option></select></label>
        <label class="field">Theme<select id="pTheme"><option value="dark" ${p.theme !== "light" ? "selected" : ""}>Dark</option><option value="light" ${p.theme === "light" ? "selected" : ""}>Light</option></select></label>
      </div>
      <button class="btn primary" id="saveProfile">Save profile</button>
    </div>
    <div class="card" style="margin-top:12px">
      <h3>Change password</h3>
      <div class="grid">
        <label class="field">Current password<input id="cpCur" type="password"></label>
        <label class="field">New password<input id="cpNew" type="password"></label>
      </div>
      <button class="btn" id="changePw">Update password</button>
    </div>
    <div class="card" style="margin-top:12px">
      <h3>AI &amp; media providers</h3>
      ${rows}
    </div>
    <div class="card" style="margin-top:12px">
      <h3>Scheduler</h3>
      <div class="muted">Daily workflow runs at 07:00 Asia/Kolkata.</div>
      <div class="row" style="margin-top:10px"><button class="btn primary" id="runNow">Run daily workflow now</button><button class="btn" id="seedDemo">Seed demo data</button></div>
    </div>`;
}

const VIEWS = {
  overview: viewOverview, assistant: viewAssistant, accounts: viewAccounts, dna: viewDna,
  trends: viewTrends, ideas: viewIdeas, studio: viewStudio, voice: viewVoice,
  analytics: viewAnalytics, calendar: viewCalendar, reports: viewReports, settings: viewSettings,
};

/* ───────────────────────── render ───────────────────────── */
function render() {
  const nav = NAV.find((n) => n.key === S.view);
  $("#viewTitle").textContent = nav ? nav.label : "";
  const v = $("#view");
  v.innerHTML = (VIEWS[S.view] || viewOverview)();
  bind();
  if (S.view === "overview" || S.view === "analytics") {
    const o = S.overview || {};
    drawLine("chartFollowers", (o.follower_series || []).map((p) => ({ v: p.followers })));
    drawBars("chartPlatforms", (o.platforms || []).map((p) => ({ label: p.platform, value: p.views })));
  }
  if (S.view === "assistant") { const t = $("#thread"); if (t) t.scrollIntoView({ block: "end" }); v.scrollTop = v.scrollHeight; }
}

/* ───────────────────────── events ───────────────────────── */
function bind() {
  const on = (sel, ev, fn) => { const el = $(sel); if (el) el.addEventListener(ev, fn); };
  const onAll = (sel, ev, fn) => $$(sel).forEach((el) => el.addEventListener(ev, fn));

  onAll("[data-go]", "click", (e) => go(e.target.dataset.go));

  // overview quick create
  on("#quickCreate", "click", async () => {
    const topic = ($("#quickTopic") || {}).value || "";
    if (!topic.trim()) { toast("Topic likho pehle"); return; }
    try {
      const r = await api("/api/studio/projects", { method: "POST", body: JSON.stringify({ topic: topic.trim(), duration: S.profile.default_duration || 30 }) });
      S.project = r.project; S.job = null; await go("studio");
    } catch (err) { toast(err.message); }
  });
  on("#quickAsk", "click", () => go("assistant"));

  // assistant
  onAll("[data-sugg]", "click", (e) => sendChat(e.target.dataset.sugg));
  on("#sendBtn", "click", () => { const i = $("#chatInput"); if (i) sendChat(i.value); });
  const ci = $("#chatInput");
  if (ci) {
    ci.addEventListener("input", () => { ci.style.height = "auto"; ci.style.height = Math.min(ci.scrollHeight, 120) + "px"; });
    ci.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChat(ci.value); } });
  }
  on("#micBtn", "click", startVoice);

  // reel actions
  onAll("[data-approve]", "click", (e) => approveReel(e.target.dataset.approve, e.target));
  onAll("[data-regen]", "click", (e) => regenerateReel(e.target.dataset.regen, e.target));
  onAll("[data-reject]", "click", (e) => rejectReel(e.target.dataset.reject));

  // accounts
  on("#connectGoogle", "click", () => (location.href = "/api/accounts/oauth/google/start"));
  on("#connectMeta", "click", () => (location.href = "/api/accounts/oauth/meta/start"));
  onAll("[data-sync]", "click", async (e) => { try { await api(`/api/accounts/${e.target.dataset.sync}/sync`, { method: "POST" }); toast("Synced"); await loadState(); } catch (err) { toast("Sync failed: " + err.message); } });
  onAll("[data-del]", "click", async (e) => { if (!confirm("Disconnect this account?")) return; await api(`/api/accounts/${e.target.dataset.del}`, { method: "DELETE" }); await loadState(); });

  // dna
  on("#dnaRebuild", "click", async () => { try { S.dna = (await api("/api/dna/rebuild", { method: "POST" })).dna; toast("DNA rebuilt"); render(); } catch (err) { toast(err.message); } });
  on("#dnaSave", "click", async () => {
    const body = {};
    $$("[data-dna]").forEach((el) => { body[el.dataset.dna] = el.value; });
    try { S.dna = (await api("/api/dna", { method: "PUT", body: JSON.stringify(body) })).dna; toast("Saved"); } catch (err) { toast(err.message); }
  });

  // trends
  on("#refreshTrends", "click", async () => { try { const r = await api("/api/trends/refresh", { method: "POST" }); toast(`${r.total_fetched} trends fetched`); S.trends = (await api("/api/trends")).trends; render(); } catch (err) { toast(err.message); } });
  onAll("[data-trendidea]", "click", async (e) => { try { const r = await api(`/api/trends/${e.target.dataset.trendidea}/to-idea`, { method: "POST" }); S.ideas = [r.idea, ...S.ideas]; toast("Idea created — check Ideas"); await go("ideas"); } catch (err) { toast(err.message); } });

  // ideas
  on("#genIdeas", "click", async () => { toast("Generating ideas…"); try { S.ideas = (await api("/api/ideas/generate", { method: "POST" })).ideas; render(); } catch (err) { toast(err.message); } });
  onAll("[data-idea]", "click", async (e) => { try { const r = await api("/api/studio/projects", { method: "POST", body: JSON.stringify({ idea_id: +e.target.dataset.idea }) }); S.project = r.project; S.job = null; await go("studio"); } catch (err) { toast(err.message); } });
  onAll("[data-hook]", "click", async (e) => { try { const r = await api("/api/hooks/generate", { method: "POST", body: JSON.stringify({ topic: (S.ideas.find((i) => i.id === +e.target.dataset.hook) || {}).topic || "video" }) }); toast("Hooks: " + r.hooks.slice(0, 2).map((h) => h.text).join(" | "), 6000); } catch (err) { toast(err.message); } });

  // studio
  on("#newProject", "click", async () => { const topic = prompt("Topic for the new video:"); if (!topic) return; try { const r = await api("/api/studio/projects", { method: "POST", body: JSON.stringify({ topic, duration: S.profile.default_duration || 30 }) }); S.project = r.project; S.job = null; render(); } catch (err) { toast(err.message); } });
  onAll("[data-openproject]", "click", async (e) => { try { const r = await api(`/api/studio/projects/${e.target.dataset.openproject}`); S.project = r.project; S.job = r.job; render(); } catch (err) { toast(err.message); } });
  on("#backProjects", "click", () => { S.project = null; S.job = null; go("studio"); });
  on("#saveScenes", "click", () => saveScenes());
  on("#renderBtn", "click", renderProject);
  on("#renderBtn2", "click", renderProject);
  on("#hookBtn", "click", async () => { try { const r = await api(`/api/studio/projects/${S.project.id}/hook`, { method: "POST" }); S.project = r.project; toast("Hook updated"); render(); } catch (err) { toast(err.message); } });
  onAll("[data-dur]", "click", async (e) => { try { const r = await api(`/api/studio/projects/${S.project.id}/duration`, { method: "POST", body: JSON.stringify({ seconds: +e.target.dataset.dur }) }); S.project = r.project; render(); } catch (err) { toast(err.message); } });
  onAll("[data-regen-scene]", "click", async (e) => { try { const r = await api(`/api/studio/projects/${S.project.id}/scenes/${e.target.dataset.regenScene}/regenerate`, { method: "POST" }); S.project = r.project; render(); } catch (err) { toast(err.message); } });

  // voice studio
  on("#vGenerate", "click", async () => {
    const text = ($("#vText") || {}).value || "";
    if (!text.trim()) return toast("Text likho");
    try {
      const r = await api("/api/voice/tts", { method: "POST", body: JSON.stringify({ text }) });
      const out = $("#vOut");
      if (out) out.innerHTML = `<audio controls src="${r.url}" style="width:100%"></audio>`;
    } catch (err) { toast(err.message); const out = $("#vOut"); if (out) out.textContent = err.message; }
  });
  on("#vPreview", "click", () => speak(($("#vText") || {}).value || ""));

  // settings
  on("#saveProfile", "click", async () => {
    const body = { name: $("#pName").value, language: $("#pLang").value, niche: $("#pNiche").value, brand_name: $("#pBrand").value, default_duration: +$("#pDur").value, caption_style: $("#pCap").value, voice_pref: $("#pVoice").value, theme: $("#pTheme").value };
    try { S.profile = await api("/api/profile", { method: "PUT", body: JSON.stringify(body) }); applyTheme(S.profile.theme); toast("Profile saved"); await loadState(); } catch (err) { toast(err.message); }
  });
  on("#changePw", "click", async () => {
    try { await api("/api/auth/change-password", { method: "POST", body: JSON.stringify({ current_password: $("#cpCur").value, new_password: $("#cpNew").value }) }); toast("Password updated"); }
    catch (err) { toast(err.message); }
  });
  on("#runNow", "click", async () => { toast("Daily workflow running…", 7000); try { const r = await api("/api/workflow/run-now", { method: "POST" }); toast("Workflow: " + r.job.status); await loadState(); } catch (err) { toast(err.message); } });
  on("#seedDemo", "click", async () => { try { const r = await api("/api/demo/seed", { method: "POST" }); toast(r.seeded ? "Demo data seeded" : r.reason); await loadState(); } catch (err) { toast(err.message); } });
}

/* ───────────────────────── chat logic ───────────────────────── */
function pushMsg(role, text, card) {
  S.chat.push({ role, text, card, id: "m" + Date.now() + Math.random().toString(36).slice(2, 6) });
}

async function sendChat(raw) {
  const text = (raw || "").trim();
  if (!text || S.busy) return;
  S.busy = true;
  pushMsg("user", text);
  render();
  try {
    const r = await api("/api/chat", { method: "POST", body: JSON.stringify({ text }) });
    pushMsg("assistant", r.response, r.card || null);
    S.busy = false;
    render();
    speak(r.response);
    if (r.intent === "create_reel" && r.data && r.data.build_submitted) await waitForBuild();
    if (r.intent === "status") await loadState();
  } catch (err) {
    S.busy = false;
    pushMsg("assistant", "Something went wrong: " + err.message);
    render();
  }
}

async function waitForBuild() {
  const before = ((S.state && S.state.reels) || []).map((x) => x.id);
  for (let i = 0; i < 90; i++) {
    await sleep(1200);
    try {
      const r = await api("/api/reels");
      const fresh = (r.reels || []).find((x) => !before.includes(x.id));
      if (fresh && ["ready", "failed"].includes(fresh.status)) {
        const full = await api("/api/reels/" + fresh.id);
        if (full.status === "ready") {
          pushMsg("assistant", `Done! "${full.title}" is ready. Preview below — publish?`, { type: "reel", reel: full });
        } else {
          pushMsg("assistant", "The reel could not be built. Try again: 'ek reel banao'.");
        }
        render(); await loadState();
        return;
      }
    } catch (e) { /* retry */ }
  }
  pushMsg("assistant", "Build is taking a while — check the Video Studio tab.");
  render();
}

function findReel(id) { return ((S.state && S.state.reels) || []).find((x) => x.id === +id); }

async function approveReel(id, btn) {
  const cardEl = btn.closest(".reel-card");
  const reel = findReel(id) || {};
  if (!cardEl) return;
  const plats = $$(".plat-chk:checked", cardEl).map((c) => c.value);
  if (!plats.length) return toast("Pick at least one platform");
  const cap = $(".cap-edit", cardEl).value;
  const tags = $(".tag-edit", cardEl).value.split(",").map((s) => s.trim()).filter(Boolean);
  try {
    let hash = cardEl.dataset.hash;
    if (cap !== (reel.caption || "") || JSON.stringify(tags) !== JSON.stringify(reel.hashtags || [])) {
      const ed = await api(`/api/reels/${id}/edit`, { method: "POST", body: JSON.stringify({ caption: cap, hashtags: tags, platforms: plats }) });
      hash = ed.reel.content_hash; cardEl.dataset.hash = hash;
    }
    btn.disabled = true; btn.textContent = "Publishing…";
    const res = await api(`/api/reels/${id}/approve`, { method: "POST", body: JSON.stringify({ platforms: plats, content_hash: hash, note: "" }) });
    const ok = res.result.published.length;
    const fail = res.result.failed;
    toast(ok ? `Published to ${ok} platform(s)` : "Publish failed: " + fail.map((f) => f.error).join("; "), 6000);
    await loadState();
  } catch (err) { btn.disabled = false; btn.textContent = "✓ Approve & Publish"; toast(err.message, 6000); }
}

async function regenerateReel(id, btn) {
  btn.disabled = true; btn.textContent = "Rendering…";
  try { const r = await api(`/api/reels/${id}/rebuild`, { method: "POST" }); toast("Rebuilt"); await loadState(); }
  catch (err) { btn.disabled = false; btn.textContent = "↻ Regenerate"; toast(err.message, 6000); }
}

async function rejectReel(id) {
  try { await api(`/api/reels/${id}/reject`, { method: "POST", body: JSON.stringify({ note: "rejected" }) }); toast("Rejected"); await loadState(); }
  catch (err) { toast(err.message); }
}

/* ───────────────────────── studio logic ───────────────────────── */
async function saveScenes() {
  const scenes = (S.project.scenes || []).map((s, i) => ({
    ...s,
    text: ($(`[data-scene-text="${i}"]`) || {}).value || s.text,
    on_screen: ($(`[data-scene-on="${i}"]`) || {}).value || s.on_screen,
    duration_sec: +(($(`[data-scene-dur="${i}"]`) || {}).value || s.duration_sec || 4),
  }));
  try {
    const r = await api(`/api/studio/projects/${S.project.id}/scenes`, { method: "PUT", body: JSON.stringify({ scenes }) });
    S.project = r.project; toast("Scenes saved");
  } catch (err) { toast(err.message); }
}

async function renderProject() {
  if (!S.project) return;
  try {
    await saveScenes();
    const r = await api(`/api/studio/projects/${S.project.id}/render`, { method: "POST" });
    S.job = r.job;
    render();
    pollJob(S.project.id);
  } catch (err) { toast(err.message); }
}

async function pollJob(pid) {
  for (let i = 0; i < 120; i++) {
    await sleep(1200);
    try {
      const r = await api(`/api/studio/projects/${pid}/job`);
      S.job = r.job;
      if (r.job && ["completed", "failed"].includes(r.job.status)) {
        const pr = await api(`/api/studio/projects/${pid}`);
        S.project = pr.project; S.job = r.job;
        render();
        toast(r.job.status === "completed" ? "Video ready" : "Render failed");
        return;
      }
      render();
    } catch (e) { /* retry */ }
  }
}

/* ───────────────────────── voice ───────────────────────── */
let recognition = null;
let listening = false;

function startVoice() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) return toast("Voice input not supported in this browser — type instead.");
  if (listening) { if (recognition) recognition.stop(); return; }
  recognition = new SR();
  recognition.lang = "hi-IN";
  recognition.interimResults = false;
  recognition.onstart = () => { listening = true; const b = $("#micBtn"); if (b) b.classList.add("listening"); };
  recognition.onend = () => { listening = false; const b = $("#micBtn"); if (b) b.classList.remove("listening"); };
  recognition.onerror = (e) => { listening = false; toast("Voice error: " + e.error); };
  recognition.onresult = (e) => sendChat(e.results[0][0].transcript);
  recognition.start();
}

let _vmVoices = [];
function loadVoices() { try { _vmVoices = window.speechSynthesis ? speechSynthesis.getVoices() : []; } catch (e) {} }
function pickHindiVoice() {
  const prefs = [/google.*(hindi|हिन्दी)/i, /hi[-_]IN/i, /hindi/i, /hi[-_]/i];
  for (const re of prefs) {
    const v = _vmVoices.find((x) => re.test(x.name) || re.test(x.lang));
    if (v) return v;
  }
  return null;
}

async function speak(text) {
  // 1) server TTS (Sarvam / ElevenLabs) — best quality when configured
  try {
    const r = await api("/api/voice/tts", { method: "POST", body: JSON.stringify({ text }) });
    if (r && r.url) { new Audio(r.url).play().catch(() => {}); return; }
  } catch (e) { /* browser TTS fallback */ }
  // 2) browser voice — pick the best Hindi voice available (Google हिन्दी on Chrome)
  if (!window.speechSynthesis) return;
  try { speechSynthesis.cancel(); } catch (e) {}
  const u = new SpeechSynthesisUtterance(text);
  const v = pickHindiVoice();
  if (v) { u.voice = v; u.lang = v.lang; } else { u.lang = "hi-IN"; }
  u.rate = 1.02; u.pitch = 1.0;
  speechSynthesis.speak(u);
}

if (window.speechSynthesis) { loadVoices(); speechSynthesis.onvoiceschanged = loadVoices; }

/* ───────────────────────── start ───────────────────────── */
if (!window.__FILE_MODE__) {
  initAuth();
  initOnboarding();
  initShell();
  boot();
}
