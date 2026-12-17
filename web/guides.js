// ---------- GUIDES ----------
// Your saved guides: pick the one to follow, add new ones from a link, and keep them up to date.
// The app checks every saved guide for updates once an hour and applies them by itself.
$("page-guides").innerHTML = `
  <div class="gu-head">
    <div><h1>Your guides</h1><p class="hint">Pick the guide Copilot follows. Each guide keeps its own progress. Copilot checks them for updates every hour and applies them by itself. Every 6 hours it also checks that each guide still reads right.</p></div>
    <button class="btn" id="gu-update-all">Check all for updates</button>
  </div>
  <div class="gu-grid" id="gu-list"></div>
  <div class="card gu-find">
    <div class="card-head"><h2>Find a guide</h2><span class="hint">Verified and creator guides on Mobalytics</span></div>
    <div class="gf-bar">
      <label class="gf-search"><svg viewBox="0 0 20 20"><circle class="d2" cx="8.5" cy="8.5" r="6"/><path class="d1" d="M12.6 11.2l5 5-1.4 1.4-5-5z"/></svg>
        <input id="gf-q" type="search" spellcheck="false" placeholder="Search guides, like cyclone or league starter"></label>
      <select id="gf-cls" data-gf></select>
      <select id="gf-asc" data-gf></select>
      <select id="gf-type" data-gf><option value="">Any build type</option><option value="starter">League starter</option><option value="endgame">Endgame</option><option value="speed">Speed leveling</option></select>
      <select id="gf-patch" data-gf><option value="1-0-cow">1.0 CoW</option><option value="">Any patch</option><option value="0-5-rota">0.5.5 FR</option><option value="0-4-tlotd">0.4 TLotD</option><option value="0-3-tte">0.3 TTE</option></select>
      <select id="gf-mode" data-gf><option value="">Any mode</option><option value="hc">Hardcore</option><option value="ssf">SSF</option></select>
      <select id="gf-sortsel" data-gf><option value="trending">Trending</option><option value="popular">Most favourited</option><option value="new">Newest</option></select>
    </div>
    <div class="gf-list" id="gf-list"></div>
  </div>
  <div class="card gu-add">
    <div class="card-head"><h2>Add a guide</h2><span id="upd-info"></span></div>
    <div class="imp-src">
      <div class="imp-src-h"><span class="imp-logo mb">m</span><span class="imp-logo mx">M</span><b>Paste a guide link</b><span class="hint">Mobalytics or Maxroll</span></div>
      <div class="imp-row"><input id="mx-link" type="url" spellcheck="false" placeholder="mobalytics.gg/poe-2/builds/... or maxroll.gg/poe2/..."><button class="btn primary small" id="mx-btn">Add guide</button></div>
    </div>
    <div id="import-result"></div>
    <details class="more gu-bm"><summary>The link doesn't work? Use the Mobalytics bookmark</summary>
      <div class="upd-steps">
        <div class="upd-step"><span class="upd-n">1</span><span>Press <b>Ctrl+Shift+B</b> in Chrome or Edge so the bookmarks bar shows</span></div>
        <div class="upd-step"><span class="upd-n">2</span><a id="bm-link" href="#" title="Drag me to your bookmarks bar">⠿ PoE2 Copilot: copy guide</a></div>
        <div class="upd-step"><span class="upd-n" style="visibility:hidden"></span><span class="hint">Hold the mouse on the gold button and drag it up into the bookmarks bar. You do this once.</span></div>
        <div class="upd-step"><span class="upd-n">3</span><span>Open a Mobalytics guide and click that bookmark</span></div>
        <p class="imp-note">Dragging only works when Copilot is open in Chrome or Edge, at <b>localhost:8765</b>.</p>
      </div>
      <details class="more"><summary>Or paste the copied data</summary><textarea id="import-box" rows="2" spellcheck="false" placeholder="Paste here"></textarea>
        <button class="btn small" id="import-btn">Read it</button></details>
    </details>
    <p class="imp-note">Copilot reads each act's skills, supports, passive tree, gear and the author's written tips. Its own steps stay simple, like "Get Boneshatter".</p>
  </div>`;

let guList = [], guKey = "", guBusy = new Set(), guFavs = {};
const HEART_SVG = '<svg viewBox="0 0 20 20"><path d="M10 16s-6-3.5-6-8a3.5 3.5 0 016-2.4A3.5 3.5 0 0116 8c0 4.5-6 8-6 8z"/></svg>';
const favText = (n) => (n == null ? "" : n >= 1000 ? `${(n / 1000).toFixed(n >= 10000 ? 0 : 1)}K` : String(n));
const favChip = (n) => (n == null ? "" : `<span class="gu-fav" title="${n.toLocaleString()} people favourited this guide on Mobalytics">${HEART_SVG}${favText(n)}</span>`);
const guBanner = (c, a) => (c && a ? `background-image:linear-gradient(180deg, rgba(12,13,16,0) 20%, rgba(12,13,16,.95)), url('${icon(`classes/header/${c.toLowerCase()}-${a.toLowerCase().replace(/ /g, "-")}.jpg`)}')` : "");
const ago = (iso) => {
  if (!iso) return "";
  const m = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  return m < 1 ? "just now" : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} days ago`;
};
function checkText(c, busy) {
  if (busy) return '<span class="hint">Checking...</span>';
  if (!c) return "";
  // the import check: what reading the guide again would lose (poe2helper/guidecheck.py)
  const probs = c.import?.problems || [];
  const warn = probs.length ? `<div class="gu-probs" title="Copilot reads every guide again at start and every 6 hours and compares it with the saved copy.">
      <b>${c.held ? "Update held back. " : ""}${probs.length === 1 ? "A problem" : `${probs.length} problems`} reading this guide</b>
      <ul>${probs.slice(0, 4).map((x) => `<li>${esc(x[0].toUpperCase() + x.slice(1))}</li>`).join("")}</ul>
      <span class="hint">${c.held ? "Copilot kept the saved copy, so nothing is lost. " : ""}A Copilot update usually fixes this.</span></div>` : "";
  if (c.error) return `<span class="tag bad" title="${esc(c.error)}">Couldn't check</span>` + warn;
  return (c.updated ? `<span class="tag good">Updated ${esc(ago(c.checked_at))}</span>` : `<span class="hint">Up to date · checked ${esc(ago(c.checked_at))}</span>`) + warn;
}

async function loadGuides() {
  try { guList = (await (await fetch("/api/guides")).json()).guides || []; } catch { return; }
  guKey = ""; drawGuides(); gfDraw();
  if (!Object.keys(guFavs).length) fetch("/api/guides/favorites").then((r) => r.json()).then((f) => { guFavs = f || {}; guKey = ""; drawGuides(); gfDraw(); }).catch(() => {});
}
function drawGuides() {
  if (!$("gu-list")) return;
  const key = JSON.stringify([guList, [...guBusy], S?.guide_folder, guFavs]);
  if (key === guKey) return;
  guKey = key;
  $("gu-list").innerHTML = guList.map((g) => {
    const site = /maxroll/.test(g.url || "") ? "Maxroll" : /mobalytics/.test(g.url || "") ? "Mobalytics" : "";
    return `<div class="gu-card ${g.current ? "on" : ""}">
      <div class="gu-ban" style="${guBanner(g.class, g.ascendancy)}">
        ${g.current ? '<span class="gu-on">Following now</span>' : ""}${favChip(guFavs[g.folder])}
        <span class="gu-tags">${g.class ? `<span class="role">${esc(g.class)}</span>` : ""}${g.ascendancy ? `<span class="role">${esc(g.ascendancy)}</span>` : ""}</span>
      </div>
      <div class="gu-body">
        <div class="gu-name">${esc(g.name)}</div>
        <div class="hint">${g.author ? `by ${esc(g.author)} · ` : ""}${site}${g.updated_at ? ` · author updated ${esc(fmt(g.updated_at))}` : ""}</div>
        <div class="gu-status" data-status-for="${esc(g.folder)}">${checkText(g.check, guBusy.has(g.folder))}</div>
        <div class="gu-btns">
          ${g.current ? `<a class="btn small" href="#guide">Open</a>` : `<button class="btn primary small" data-guide="${esc(g.folder)}">Follow this guide</button>`}
          ${g.url ? `<button class="btn small" data-update-guide="${esc(g.folder)}" ${guBusy.has(g.folder) ? "disabled" : ""}>Check for update</button>` : ""}
          ${g.url ? `<a class="btn ghost small" href="${esc(g.url)}" target="_blank" rel="noopener">Website</a>` : ""}
        </div>
      </div>
    </div>`;
  }).join("") || '<p class="empty">No guides yet. Add one below.</p>';
}
PAGES.push(drawGuides);

// update one guide now; the server applies it straight away when the author changed it
async function updateGuide(name) {
  guBusy.add(name); drawGuides();
  document.querySelectorAll(`[data-status-for="${CSS.escape(name)}"]`).forEach((el) => { el.innerHTML = checkText(null, true); });
  const r = await post("/api/guide-update", { name });
  guBusy.delete(name);
  if (r.updated) {
    toast(`Guide updated${r.acts?.length ? `: act ${r.acts.join(", ")} changed` : ""}`);
    if (name === G?.folder) { G = null; if (typeof planCache !== "undefined") planCache = {}; refresh(); }
  }
  document.querySelectorAll(`[data-status-for="${CSS.escape(name)}"]`).forEach((el) => { el.innerHTML = checkText(r); });
  await loadGuides();
}

// ---------- finding a guide on Mobalytics ----------
const GF_CLASSES = ["Druid", "Duelist", "Huntress", "Mercenary", "Monk", "Ranger", "Shadow", "Sorceress", "Warrior", "Witch"];
const GF_ASC = { Druid: ["Oracle", "Shaman"], Duelist: ["Master at Arms", "Knight"], Huntress: ["Amazon", "Spirit Walker", "Ritualist"],
  Mercenary: ["Tactician", "Witchhunter", "Gemling Legionnaire"], Monk: ["Martial Artist", "Invoker", "Acolyte of Chayula"], Ranger: ["Deadeye", "Pathfinder"],
  Shadow: ["Assassin", "Infiltrator"], Sorceress: ["Stormweaver", "Chronomancer", "Disciple of Varashta"], Warrior: ["Titan", "Warbringer", "Smith of Kitava"],
  Witch: ["Infernalist", "Blood Mage", "Lich", "Abyssal Lich"] };
let gfSort = "trending", gfRes = null, gfSeq = 0, gfTimer = 0;
const slugOf = (u) => (u || "").split("?")[0].replace(/\/+$/, "").split("/").pop();
function gfInitClass() {
  const mine = G?.steps?.guide?.class || "";
  // every class by default: a search like "cyclone" shouldn't be limited to your own class
  $("gf-cls").innerHTML = `<option value="">All classes</option>` + GF_CLASSES.map((c) => `<option>${c}</option>`).join("");
  gfAscOptions();
}
// the ascendancy list follows the class picked (all of them when no class is picked)
function gfAscOptions() {
  const cls = $("gf-cls").value, list = cls ? GF_ASC[cls] : Object.values(GF_ASC).flat();
  const cur = $("gf-asc").value;
  $("gf-asc").innerHTML = `<option value="">Any ascendancy</option>` + list.map((a) => `<option ${a === cur ? "selected" : ""}>${a}</option>`).join("");
}
async function gfSearch() {
  const seq = ++gfSeq;
  $("gf-list").innerHTML = '<p class="hint">Searching...</p>';
  gfSort = $("gf-sortsel").value;
  const p = new URLSearchParams({ q: $("gf-q").value.trim(), cls: $("gf-cls").value, asc: $("gf-asc").value, type: $("gf-type").value,
    patch: $("gf-patch").value, mode: $("gf-mode").value, sort: gfSort });
  let r;
  try { r = await (await fetch(`/api/guides/search?${p}`)).json(); } catch { r = { error: "Copilot isn't answering" }; }
  if (seq !== gfSeq) return;
  gfRes = r; gfDraw();
}
function gfDraw() {
  if (!gfRes || !$("gf-list")) return;
  if (gfRes.error) { $("gf-list").innerHTML = `<p class="error">${esc(gfRes.error)}</p>`; return; }
  const saved = new Map(guList.filter((g) => g.url).map((g) => [slugOf(g.url), g]));
  const myAsc = (S?.class || "").toLowerCase();
  $("gf-list").innerHTML = gfRes.guides.length ? gfRes.guides.map((g) => {
    const have = saved.get(slugOf(g.url));
    const tags = (g.types || []).slice(0, 3);
    return `<div class="gf-card">
      <div class="gf-ban" style="${guBanner(g.class, g.ascendancy)}">${favChip(g.favorites)}
        <span class="gu-tags">${g.ascendancy ? `<span class="role ${g.ascendancy.toLowerCase() === myAsc ? "mine" : ""}" ${g.ascendancy.toLowerCase() === myAsc ? 'title="Your ascendancy"' : ""}>${esc(g.ascendancy)}</span>` : g.class ? `<span class="role">${esc(g.class)}</span>` : ""}</span></div>
      <div class="gf-body">
        <div class="gf-name" title="${esc(g.name)}">${esc(g.name)}</div>
        <div class="hint">${g.author ? `by ${esc(g.author)}` : ""}${g.updated_at ? ` · updated ${esc(ago(g.updated_at))}` : ""}</div>
        <div class="gf-types">${tags.map((t) => `<span>${esc(t)}</span>`).join("")}</div>
        <div class="gu-btns">
          ${have ? (have.current ? `<span class="tag good">Following</span>` : `<button class="btn small" data-guide="${esc(have.folder)}">Follow</button><span class="hint">Saved</span>`)
            : `<button class="btn primary small" data-gf-add="${esc(g.url)}">Add</button>`}
          <a class="btn ghost small" href="${esc(g.url)}" target="_blank" rel="noopener">Website</a>
        </div>
      </div></div>`;
  }).join("") : '<p class="empty">No guides found. Try other words or All classes.</p>';
}
$("gf-q").addEventListener("input", () => { clearTimeout(gfTimer); gfTimer = setTimeout(gfSearch, 450); });
$("gf-q").addEventListener("keydown", (e) => { if (e.key === "Enter") { clearTimeout(gfTimer); gfSearch(); } });
// any filter change searches again; a new class resets the ascendancy list
document.addEventListener("change", (e) => {
  if (!e.target.matches?.("select[data-gf]")) return;
  if (e.target.id === "gf-cls") { $("gf-asc").value = ""; gfAscOptions(); }
  gfSearch();
});
let gfStarted = false;
// nothing loads until you search, pick a class or pick a sort
const gfStart = () => {
  if (gfStarted || !G || location.hash !== "#guides") return;
  gfStarted = true;
  gfInitClass();
  if (!gfRes) $("gf-list").innerHTML = `<p class="gf-empty">Search or pick a filter to see guides from Mobalytics.</p>`;
};
PAGES.push(gfStart);
window.addEventListener("hashchange", gfStart);

// ---------- adding a guide ----------
fetch("/api/bookmarklet").then((r) => r.json()).then((d) => { $("bm-link").href = d.href; });
$("bm-link").addEventListener("click", (e) => { e.preventDefault(); toast("Don't click it here. Drag it up into your bookmarks bar."); });
$("upd-info").innerHTML = infoBtn("Paste a Mobalytics or Maxroll guide link and press Add guide. Copilot downloads the build data and shows what it found. If you already have that guide, it updates it instead.", "Adding a guide");

function showPageName(name) { if (location.hash.slice(1) !== name) history.replaceState(null, "", "#" + name); showPage(); }
async function importGuide(data) {
  showPageName("guides");
  $("import-result").innerHTML = '<p class="hint">Reading the guide...</p>';
  const r = await post("/api/guide-import", { data });
  if (r.error) { $("import-result").innerHTML = `<p class="error">${esc(r.error)}</p>`; return; }
  if (!r.new_guide) {  // a guide you already have: just bring it up to date
    const a = await post("/api/guide-import/apply", { use: false });
    $("import-result").innerHTML = a.error ? `<p class="error">${esc(a.error)}</p>`
      : `<p class="tag good">You already had ${esc(r.name)}. ${r.changed ? "It's updated now." : "It was up to date."}</p>`;
    if (r.folder === G?.folder && r.changed) { G = null; refresh(); }
    loadGuides();
    return;
  }
  const lv = (l) => Array.isArray(l) && l[0] != null ? ` · level ${l[0]}${l[1] != null ? `-${l[1]}` : "+"}` : "";
  $("import-result").innerHTML = `<div class="imp-head new"><b>Found it</b><span>${esc(r.name)}${r.ascendancy ? ` · ${esc(r.ascendancy)}` : ""}</span></div>
    <div class="imp-acts">${r.acts.map((a) => `<div class="imp-act"><span class="qr-act">A${a.act}</span><span>${a.gems.length} skills · ${a.tree_points} tree points${lv(a.levels)}</span></div>`).join("")}
    ${r.endgame ? `<div class="imp-act"><span class="qr-act">End</span><span>${esc(r.endgame.title)} · ${r.endgame.gems} skills · ${r.endgame.tree_points} tree points</span></div>` : ""}</div>
    <div class="gu-btns"><button class="btn primary" data-import-apply="1">Save and follow it</button><button class="btn" data-import-apply="0">Just save it</button></div>`;
}

document.addEventListener("click", async (e) => {
  const t = e.target;
  if (t.id === "import-btn") { const v = $("import-box").value.trim(); if (v) importGuide(v); return; }
  const gfa = t.closest("[data-gf-add]");
  if (gfa) { $("mx-link").value = gfa.dataset.gfAdd; $("import-result").scrollIntoView({ behavior: "smooth", block: "center" }); importGuide(gfa.dataset.gfAdd); return; }
  if (t.id === "mx-btn") { const v = $("mx-link").value.trim(); if (v) importGuide(v); return; }
  if (t.id === "gu-update-all") {
    t.disabled = true;
    for (const g of guList.filter((x) => x.url)) await updateGuide(g.folder);
    t.disabled = false;
    return;
  }
  const ap = t.closest("[data-import-apply]");
  if (ap) {
    const use = ap.dataset.importApply === "1";
    document.querySelectorAll("[data-import-apply]").forEach((b) => { b.disabled = true; });
    const r = await post("/api/guide-import/apply", { use });
    $("import-result").innerHTML = r.error ? `<p class="error">${esc(r.error)}</p>` : `<p class="tag good">${use ? "Saved. Copilot follows it now." : "Saved."}</p>`;
    $("mx-link").value = "";
    if (use) { G = null; if (typeof planCache !== "undefined") planCache = {}; refresh(); }
    loadGuides();
    return;
  }
  const up = t.closest("[data-update-guide]");
  if (up) { updateGuide(up.dataset.updateGuide); return; }
  const b = t.closest("[data-guide]");
  if (b && b.dataset.guide !== G?.folder) {
    await post("/api/guide", { name: b.dataset.guide });
    toast("Copilot follows the new guide now");
    G = null; if (typeof planCache !== "undefined") planCache = {};
    await refresh(); loadGuides();
  }
});
document.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.id === "mx-link") $("mx-btn").click(); });

// the bookmark opens the helper as /#import=<data>
if (location.hash.startsWith("#import=")) {
  const data = decodeURIComponent(location.hash.slice(8));
  history.replaceState(null, "", "#guides");
  window.__pendingImport = data;
}
loadGuides();
setInterval(loadGuides, 5 * 60 * 1000);  // pick up the hourly check's results
