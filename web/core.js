// PoE2 Copilot page. Polls /api/state every second; guide data is loaded once.
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

let S = null;            // live state
const PAGES = [];        // each page file pushes its draw function; called when the state changes
let G = null;            // guide data: steps, assets, tree
let lastAlertId = null;
let soundOn = localStorage.getItem("sound") === "on";
let audio = null;
const pageAct = { skills: null, gear: null, tree: null };  // null = follow your act

// ---------- icons ----------
const icon = (path) => (path ? `/icon/${path.split("/").map(encodeURIComponent).join("/")}` : null);
function initials(name) { return esc((name || "?").split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase()); }
function img(path, name, cls = "") {
  if (!path) return `<span class="ph ${cls}">${initials(name)}</span>`;
  return `<img src="${icon(path)}" alt="${esc(name)}" title="${esc(name)}" loading="lazy" data-ph="${initials(name)}" data-phc="${cls}">`;
}
// an icon that fails to load becomes a placeholder with the name's initials
document.addEventListener("error", (e) => {
  const t = e.target;
  if (t.tagName !== "IMG" || !t.dataset.ph) return;
  const ph = document.createElement("span");
  ph.className = "ph " + (t.dataset.phc || "");
  ph.title = t.title;
  ph.textContent = t.dataset.ph;
  t.replaceWith(ph);
}, true);
// a skill's hexagon with a support on its corner: "this support goes in this skill"
function pairArt(skill, support, cls = "") {
  return `<span class="pair ${cls}" title="${esc(support)} in ${esc(skill)}"><span class="pair-sk">${img(skillArt(skill) || gemArt(skill), skill, "gemph")}</span><span class="pair-sup">${img(supportArt(support), support, "gemph")}</span></span>`;
}
const skillArt = (name) => G?.assets?.skills?.[name]?.icon;
const gemArt = (name) => G?.assets?.skills?.[name]?.gem_icon;
const supportArt = (name) => G?.assets?.supports?.[name];
const KIND_SVG = {
  gem: '<svg viewBox="0 0 20 20"><path d="M10 2l6 4v8l-6 4-6-4V6z"/></svg>',
  gear: '<svg viewBox="0 0 20 20"><path d="M4 16L14 6m-2-3l5 5-2 2-5-5zM3 17l2-1 1-2-1-1-2 1z"/></svg>',
  level: '<svg viewBox="0 0 20 20"><path d="M10 16V4m-5 5l5-5 5 5"/></svg>',
  ascendancy: '<svg viewBox="0 0 20 20"><path d="M10 2l2.5 5 5.5.8-4 3.9.9 5.5L10 14.6 5.1 17.2l.9-5.5-4-3.9 5.5-.8z"/></svg>',
  tip: '<svg viewBox="0 0 20 20"><circle cx="10" cy="10" r="7"/><path d="M10 9v5m0-8v.5"/></svg>',
  quest: '<svg viewBox="0 0 20 20"><path d="M6 3h8v14l-4-3-4 3z"/></svg>',
};
function kindIcon(step, big = false) {
  const art = step.kind === "gem" && step.gem ? gemArt(step.gem) || skillArt(step.gem) : null;
  return `<span class="kind-ico ${esc(step.kind)} ${big ? "big" : ""}">${art ? `<img src="${icon(art)}" alt="">` : KIND_SVG[step.kind] || KIND_SVG.tip}</span>`;
}

// ---------- info buttons: details only when you ask ----------
const infoBtn = (text, title = "") => text ? `<button class="info" data-info="${esc(text)}" data-title="${esc(title)}" aria-label="More info">i</button>` : "";
document.addEventListener("click", (e) => {
  const b = e.target.closest(".info");
  const pop = $("pop");
  if (!b) { if (!e.target.closest("#pop")) pop.style.display = "none"; return; }
  e.stopPropagation();
  if (pop.style.display === "block" && pop.dataset.for === b.dataset.info) { pop.style.display = "none"; return; }
  pop.dataset.for = b.dataset.info;
  pop.innerHTML = (b.dataset.title ? `<b>${esc(b.dataset.title)}</b>` : "") + `<p>${esc(b.dataset.info)}</p>`;
  pop.style.display = "block";
  const r = b.getBoundingClientRect();
  const left = Math.min(r.left, window.innerWidth - pop.offsetWidth - 12);
  const top = r.bottom + 8 + pop.offsetHeight > window.innerHeight ? r.top - pop.offsetHeight - 8 : r.bottom + 8;
  pop.style.left = left + "px";
  pop.style.top = top + "px";
}, true);
window.addEventListener("scroll", () => ($("pop").style.display = "none"), true);

// ---------- navigation ----------
function showPage() {
  let page = (location.hash || "#now").slice(1).split("/")[0];
  if (!$("page-" + page)) { page = "now"; history.replaceState(null, "", "#now"); }  // old links, like #steps
  document.querySelectorAll(".page").forEach((p) => p.classList.toggle("active", p.id === "page-" + page));
  document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("active", a.dataset.page === page));
  if (page === "tree" && window.loadTree) loadTree(curAct("tree"));
}
window.addEventListener("hashchange", showPage);

function curAct(page) { return pageAct[page] ?? S?.act ?? 1; }
function drawActTabs() {
  document.querySelectorAll(".acts").forEach((box) => {
    const page = box.dataset.for, cur = curAct(page);
    box.innerHTML = G.steps.acts.map((a) => `<button data-act="${a.act}" class="${a.act === cur ? "on" : ""} ${a.act === S?.act ? "cur" : ""}"
      title="${a.act === S?.act ? "Your act" : ""}">${a.act === 5 ? "Act 5-6" : "Act " + a.act}</button>`).join("");
  });
}
document.addEventListener("click", (e) => {
  const b = e.target.closest(".acts button");
  if (!b) return;
  const page = b.closest(".acts").dataset.for;
  pageAct[page] = +b.dataset.act === S?.act ? null : +b.dataset.act;
  drawActTabs();
  if (page === "skills") drawSkills();
  if (page === "gear") drawGear();
  if (page === "tree") loadTree(curAct("tree"));
});

// ---------- sound ----------
function beep(warn) {
  if (!soundOn) return;
  audio = audio || new AudioContext();
  const o = audio.createOscillator(), g = audio.createGain();
  o.frequency.value = warn ? 440 : 880;
  g.gain.setValueAtTime(0.12, audio.currentTime);
  g.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + (warn ? 0.6 : 0.25));
  o.connect(g).connect(audio.destination);
  o.start(); o.stop(audio.currentTime + 0.6);
}
function drawSound() { $("sound").textContent = soundOn ? "Sound on" : "Sound off"; }
$("sound").addEventListener("click", () => { soundOn = !soundOn; localStorage.setItem("sound", soundOn ? "on" : "off"); drawSound(); beep(false); });
drawSound();

// ---------- helpers on guide data ----------
const actData = (n) => G.steps.acts.find((a) => a.act === n) || G.steps.acts[0];
const actAssets = (n) => G.assets?.acts?.find((a) => a.act === n) || {};
const actTitle = (n) => actData(n).title;
const zoneName = (id) => { for (const a of G.steps.acts) { const z = a.zones.find((z) => z.area_id === id); if (z) return z.name; } return id; };
function stepFor(skill) {
  for (const a of G.steps.acts) for (const s of a.steps) if (s.gem === skill) return { ...s, act: a.act };
  return null;
}
function stepStatus(id) {
  const all = [...(S?.act_steps || []), ...(S?.next || [])];
  return all.find((s) => s.id === id)?.status;
}

// ---------- sidebar ----------
function drawSide() {
  $("char-name").textContent = S.character;
  $("char-sub").textContent = [S.class, G.steps.guide.ascendancy && `${G.steps.guide.ascendancy} build`].filter(Boolean).join(" · ");
  $("level").textContent = S.level ?? "?";
  $("zone").textContent = S.zone || "?";
  $("zone-sub").textContent = actTitle(S.act) + (S.area_level ? ` · area level ${S.area_level}` : "");
  const gap = $("gap"), g = S.level_gap;
  if (g == null) gap.style.display = "none";
  else {
    gap.style.display = "";
    gap.className = "gap " + (g <= -3 ? "bad" : g < 0 ? "warn" : "good");
    gap.textContent = g < 0 ? `${-g} under the area` : g === 0 ? "Same level as the area" : `${g} over the area`;
  }
  document.title = `Lv ${S.level ?? "?"} · ${S.zone || "PoE2 Copilot"}`;
}

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-own]");
  if (!b) return;
  e.preventDefault();
  b.disabled = true;
  await post("/api/owned", { kind: b.dataset.own, key: b.dataset.key, owned: b.dataset.val === "true" });
  await refresh();
});

function drawAlerts() {
  const items = [...S.alerts].reverse();
  const fresh = lastAlertId === null ? [] : S.alerts.filter((a) => a.id > lastAlertId);
  $("alerts").innerHTML = items.length ? items.map((a) => `<li class="${fresh.includes(a) ? "fresh" : ""}"><span class="t">${esc(a.time)}</span>
    <span class="${a.kind === "warn" ? "warn" : ""}">${esc(a.text)}</span></li>`).join("") : `<li class="empty">Nothing yet. Level up or change zones.</li>`;
  if (fresh.length) beep(fresh.some((a) => a.kind === "warn"));
  lastAlertId = S.alerts.length ? S.alerts[S.alerts.length - 1].id : lastAlertId ?? 0;
}

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-step]");
  if (!b) return;
  // tick the box and fade the row before the page redraws without it
  const done = b.dataset.done === "true";
  if (done) {
    b.classList.add("ticked");
    (b.closest("li") || b.closest("[class*='-row']"))?.classList.add("leaving");
  }
  await Promise.all([post("/api/step", { id: b.dataset.step, done }), new Promise((r) => setTimeout(r, done ? 380 : 0))]);
  refresh();
});

// ---------- motion: bars and rings grow from where they were ----------
const TW = {};
function tween() {
  document.querySelectorAll(".bp-track > i, .meter > span, .ring-fg, .xp-bar > i").forEach((el, i) => {
    const k = (el.closest("[id]")?.id || "") + ":" + i, svg = el instanceof SVGElement;
    const to = svg ? el.getAttribute("stroke-dasharray") : el.style.width;
    if (!to) return;
    const from = TW[k] ?? (svg ? "0 " + to.split(" ")[1] : "0%");
    TW[k] = to;
    if (from === to) return;
    const set = (v) => { if (svg) el.style.strokeDasharray = v; else el.style.width = v; };
    el.style.transition = "none"; set(from); el.getBoundingClientRect();
    el.style.transition = ""; requestAnimationFrame(() => set(to));
  });
}

// ---------- toasts: say what just changed in the game ----------
let prevS = null;
function toast(t) {
  let box = $("toasts");
  if (!box) { box = document.createElement("div"); box.id = "toasts"; document.body.appendChild(box); }
  const el = document.createElement("div");
  el.className = "toast " + (t.kind || "");
  el.innerHTML = `<span class="toast-art">${t.art || ""}</span><span class="toast-text"><b>${esc(t.title)}</b>${t.sub ? `<span>${esc(t.sub)}</span>` : ""}</span>`;
  const bye = () => { el.classList.add("out"); setTimeout(() => el.remove(), 300); };
  el.addEventListener("click", bye);
  box.appendChild(el);
  setTimeout(bye, t.kind === "level" ? 7000 : 5000);
}
const LEVEL_ART = '<svg viewBox="0 0 20 20"><path d="M10 16V4M5 9l5-5 5 5"/></svg>';
const CHECK_ART = '<svg viewBox="0 0 20 20"><path d="M4 10l4 4 8-8"/></svg>';
const NODE_ART = '<svg viewBox="0 0 20 20"><circle cx="10" cy="10" r="6"/><circle cx="10" cy="10" r="2.2"/></svg>';
function diffToasts() {
  const p = prevS;
  prevS = S;
  if (!p || p.character !== S.character || !G) return;
  const out = [];
  if (p.level && S.level > p.level) out.push({ kind: "level", art: LEVEL_ART, title: `Level ${S.level}`,
    sub: S.level_gap != null && S.level_gap < 0 ? `Still ${-S.level_gap} under the area` : "Check the Now page for what it unlocks" });
  const pg = p.live?.gem_levels || {};
  for (const [g, l] of Object.entries(S.live?.gem_levels || {}))
    if (pg[g] != null && l > pg[g]) out.push({ kind: "gem", art: img(skillArt(g) || gemArt(g), g, "gemph"), title: `${g} reached level ${l}` });
  for (const g of S.owned.gems) if (!p.owned.gems.includes(g)) out.push({ kind: "gem", art: img(skillArt(g) || gemArt(g), g, "gemph"), title: `New skill: ${g}` });
  for (const k of S.owned.supports) if (!p.owned.supports.includes(k)) {
    const [sk, sup] = k.split("/");
    out.push({ kind: "gem", art: pairArt(sk, sup), title: `${sup} socketed`, sub: `In ${sk}` });
  }
  const dn = S.owned.nodes.length - p.owned.nodes.length;
  if (dn > 0) out.push({ kind: "tree", art: NODE_ART, title: dn === 1 ? "Passive point taken" : `${dn} passive points taken`, sub: S.gap?.tree?.guide_points ? `${S.gap.tree.have} of ${S.gap.tree.guide_points} guide points` : "" });
  const was = Object.fromEntries((p.act_steps || []).map((x) => [x.id, x.status]));
  for (const x of S.act_steps || []) if (x.status === "done" && was[x.id] && was[x.id] !== "done") out.push({ kind: "done", art: CHECK_ART, title: "Done", sub: x.short || x.text });
  // new tips in "Do this next": what to do with a gem you picked up, gear in your bag, unspent points
  const tipKey = (a) => a.kind + ":" + a.title, had = new Set((p.actions || []).map(tipKey));
  for (const a of S.actions || []) {
    if (!(["cut_gem", "level_gem", "cut_support", "passive"].includes(a.kind) || a.bag) || had.has(tipKey(a))) continue;
    const sub = a.kind === "passive" ? a.detail : a.bag ? (a.detail || "").split(". ")[0].replace(/\.?$/, ".") : a.uncut ? `For your ${a.uncut}.` : a.detail;
    out.push({ kind: a.kind === "passive" ? "tree" : "gem", art: typeof actionArt === "function" ? actionArt(a) : "", title: a.title, sub });
  }
  if (!out.length) return;
  const show = out.length > 4 ? [...out.slice(0, 3), { kind: "done", art: CHECK_ART, title: `And ${out.length - 3} more changes` }] : out;
  show.forEach((t, i) => setTimeout(() => toast(t), i * 180));
  if (!S.alerts.some((a) => a.id > (lastAlertId ?? 0))) beep(false);
}

// ---------- data ----------
function fmt(iso) { return new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }); }
async function post(url, body) {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  return r.json();
}
let lastKey = "";
async function refresh() {
  try {
    S = await (await fetch("/api/state")).json();
    if (!G || G.folder !== S.guide_folder) { G = await (await fetch("/api/guide-data")).json(); lastKey = ""; drawGuide(); }
    diffToasts(); drawSide(); drawAlerts(); drawSync(); drawNotice();
    // redraw the rest only when something changed, so hover and scroll positions stay put
    const key = JSON.stringify([S.level, S.area_id, S.act, S.next, S.act_steps.map((s) => s.status), S.build?.saved_at, S.owned, pageAct,
      S.live?.uncut, S.live?.gem_levels, S.live?.gear, S.actions]);
    if (key !== lastKey) {
      const actChanged = lastKey && JSON.parse(lastKey)[2] !== S.act;
      lastKey = key;
      if (actChanged) drawRoute.scrolled = false;
      drawActTabs();
      PAGES.forEach((draw) => { try { draw(); } catch (err) { console.error(err); } });
      if (window.treeNeedsReload) treeNeedsReload();
      tween();
    }
    $("conn").textContent = "Live"; $("conn").className = "conn ok";
  } catch (e) {
    console.error(e);
    $("conn").textContent = "Not connected. Is webui.py running?"; $("conn").className = "conn down";
  }
}

// copy text, also where the clipboard API is blocked (old method first)
async function copyText(text) {
  const ta = document.createElement("textarea");
  ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
  document.body.appendChild(ta); ta.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
  ta.remove();
  if (!ok) { try { await navigator.clipboard.writeText(text); ok = true; } catch (e) { ok = false; } }
  return ok;
}

// ---------- notice bar and nav badges: things waiting on you, on every page ----------
const NOTICE_SVG = {
  tree: '<svg viewBox="0 0 20 20"><circle cx="10" cy="4" r="2"/><circle cx="4" cy="15" r="2"/><circle cx="16" cy="15" r="2"/><path d="M10 6v4m0 0l-5 4m5-4l5 4"/></svg>',
  gem: '<svg viewBox="0 0 20 20"><path d="M10 2l6 4v8l-6 4-6-4V6z"/></svg>',
  gear: '<svg viewBox="0 0 20 20"><path d="M4 16L14 6m-2-3l5 5-2 2-5-5zM3 17l2-1 1-2-1-1-2 1z"/></svg>',
  warn: '<svg viewBox="0 0 20 20"><path d="M10 3l8 14H2zM10 8v4M10 14.5v.5"/></svg>',
};
function noticeItems() {
  const acts = S.actions || [], out = [];
  const pas = acts.find((a) => a.kind === "passive");
  if (pas) out.push({ page: "tree", kind: "tree", n: +(pas.title.match(/\d+/) || [1])[0], text: pas.title, sub: pas.nodes?.[0]?.name ? `Next: ${pas.nodes[0].name}` : "" });
  const uses = acts.filter((a) => ["cut_gem", "level_gem", "cut_support"].includes(a.kind) && !/^Keep /.test(a.title));
  const gems = uses.reduce((n, a) => n + Math.max(1, a.cuts?.length || 1), 0);
  if (gems) out.push({ page: "skills", kind: "gem", n: gems, text: `${gems} uncut gem${gems > 1 ? "s" : ""} to use`, sub: uses[0].title });
  const moves = acts.filter((a) => a.kind === "swap_support");
  if (moves.length) out.push({ page: "skills", kind: "gem", n: moves.length, text: moves.length > 1 ? `${moves.length} supports to fix` : moves[0].title, sub: "" });
  const bag = acts.filter((a) => a.kind === "gear" && (/^(Equip|Identify|Wear)/.test(a.title) || a.stash));
  if (bag.length) out.push({ page: "gear", kind: "gear", n: bag.length, text: bag[0].title, sub: bag.length > 1 ? `and ${bag.length - 1} more you already own` : bag[0].stash ? "In your stash" : "From your bag" });
  const lv = acts.find((a) => a.kind === "level");
  if (lv) out.push({ page: "now", kind: "warn", n: 0, text: lv.title, sub: "" });
  return out;
}
function drawNotice() {
  const items = noticeItems(), box = $("notice");
  const page = (location.hash || "#now").slice(1);
  box.hidden = !items.length || page === "tree";
  const html = items.map((x) => `<a class="nt ${x.kind}" href="#${x.page}"><span class="nt-ico">${NOTICE_SVG[x.kind]}</span>
    <span class="nt-t"><b>${esc(x.text)}</b>${x.sub ? `<span>${esc(x.sub)}</span>` : ""}</span></a>`).join("");
  if (html !== drawNotice.last) { box.innerHTML = html; drawNotice.last = html; }  // redraw only on change, so the fade-in plays once
  // a count on each nav link that has something waiting
  const counts = {};
  items.forEach((x) => { if (x.n) counts[x.page] = (counts[x.page] || 0) + x.n; });
  document.querySelectorAll("#nav a[data-page]").forEach((a) => {
    let b = a.querySelector(".nav-badge");
    const n = counts[a.dataset.page];
    if (!n) { b?.remove(); return; }
    if (!b) { b = document.createElement("span"); b.className = "nav-badge"; a.appendChild(b); }
    if (b.textContent !== String(n)) { b.textContent = n; b.classList.remove("bump"); void b.offsetWidth; b.classList.add("bump"); }
    b.classList.toggle("tree", a.dataset.page === "tree");
  });
}
window.addEventListener("hashchange", () => S && drawNotice());
