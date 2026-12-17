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
// the guide's own art first, then every skill and support Copilot ships with (G.icons)
const iconFor = (name) => G?.icons?.[name] || (G?.iconsLower || (G && (G.iconsLower = Object.fromEntries(Object.entries(G.icons || {}).map(([k, v]) => [k.toLowerCase(), v])))))?.[(name || "").toLowerCase()];
const skillArt = (name) => G?.assets?.skills?.[name]?.icon || iconFor(name);
const gemArt = (name) => G?.assets?.skills?.[name]?.gem_icon || iconFor(name);
const supportArt = (name) => G?.assets?.supports?.[name] || iconFor(name);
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
  if (!b) { if (!e.target.closest("#pop")) pop.classList.remove("on"); return; }
  e.stopPropagation();
  if (pop.classList.contains("on") && pop.dataset.for === b.dataset.info) { pop.classList.remove("on"); return; }
  pop.dataset.for = b.dataset.info;
  pop.innerHTML = (b.dataset.title ? `<b>${esc(b.dataset.title)}</b>` : "") + `<p>${esc(b.dataset.info)}</p>`;
  const r = b.getBoundingClientRect();
  const left = Math.max(12, Math.min(r.left - 8, window.innerWidth - pop.offsetWidth - 12));
  const up = r.bottom + 8 + pop.offsetHeight > window.innerHeight;
  pop.style.left = left + "px";
  pop.style.top = (up ? r.top - pop.offsetHeight - 8 : r.bottom + 8) + "px";
  pop.classList.toggle("up", up);
  pop.classList.add("on");
}, true);
window.addEventListener("scroll", () => $("pop").classList.remove("on"), true);

// ---------- tooltips: every title attribute and dotted game word gets the same soft tip ----------
let tipFor = null, tipTimer = 0;
function tipBox() {
  let t = $("tip");
  if (!t) { t = document.createElement("div"); t.id = "tip"; t.setAttribute("role", "tooltip"); document.body.appendChild(t); }
  return t;
}
function hideTip() { clearTimeout(tipTimer); tipFor = null; $("tip")?.classList.remove("on"); }
document.addEventListener("mouseover", (e) => {
  const el = e.target.closest?.("[title], [data-tip], .hw-word");
  if (el === tipFor) return;
  hideTip();
  if (!el || el.closest("#tree-svg")) return;
  // move the browser's title into data-tip, so the plain grey browser box never shows
  if (el.hasAttribute("title")) { const t = el.getAttribute("title"); el.removeAttribute("title"); if (t) el.dataset.tip = t; else delete el.dataset.tip; }
  const text = el.dataset.tip || el.dataset.word;
  if (!text) return;
  tipFor = el;
  tipTimer = setTimeout(() => {
    if (!el.isConnected) return;
    const t = tipBox(), r = el.getBoundingClientRect();
    t.textContent = text;
    const up = r.bottom + 10 + t.offsetHeight > window.innerHeight;
    t.style.left = Math.max(8, Math.min(r.left + r.width / 2 - t.offsetWidth / 2, window.innerWidth - t.offsetWidth - 8)) + "px";
    t.style.top = (up ? r.top - t.offsetHeight - 8 : r.bottom + 8) + "px";
    t.classList.toggle("up", up);
    t.classList.add("on");
  }, el.classList.contains("hw-word") ? 60 : 280);
});
document.addEventListener("mousedown", hideTip, true);
window.addEventListener("scroll", hideTip, true);

// ---------- navigation ----------
function showPage() {
  let page = (location.hash || "#skills").slice(1).split("/")[0];
  if (!$("page-" + page) || page === "build") { page = "skills"; history.replaceState(null, "", "#skills"); }  // Build check is gone  // old links, like #now or #steps
  document.querySelectorAll(".page").forEach((p) => p.classList.toggle("active", p.id === "page-" + page));
  document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("active", a.dataset.page === page));
  if (page === "tree" && window.loadTree) loadTree(curAct("tree"));
}
window.addEventListener("hashchange", showPage);

// one stage for every page: S.act is the picked stage, or your progress (S.stage_auto); S.game_act is the act you're in
function curAct(page) { return S?.act ?? 1; }
// the campaign act a page about zones and quests opens on: the picked act, or your act while an endgame stage is picked
const campAct = () => (S?.act && S.act < END_ACT ? S.act : S?.game_act) ?? 1;
async function setStage(n) {
  await post("/api/stage", { act: n === S?.stage_auto ? null : n }).catch(() => ({}));
  await refresh(true);
}
function drawActTabs() {
  document.querySelectorAll(".acts").forEach((box) => {
    const page = box.dataset.for, cur = curAct(page);
    const list = page === "skills" ? allStages() : G.steps.acts;  // only Skills has the endgame setups
    box.innerHTML = list.map((a) => `<button data-act="${a.act}" class="${a.act === cur ? "on" : ""} ${a.act === S?.stage_auto ? "cur" : ""} ${a.endgame ? "end" : ""}"
      title="${a.act === S?.stage_auto ? "Where you are" : ""}">${esc(stageName(a.act))}</button>`).join("");
  });
}
document.addEventListener("click", (e) => {
  const b = e.target.closest(".acts button");
  if (!b) return;
  setStage(+b.dataset.act);  // every page follows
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
// the sound toggle: a speaker with waves when on, crossed out when off
function drawSound() {
  const b = $("sound");
  b.innerHTML = `<svg viewBox="0 0 20 20"><path class="d1" d="M3 7.5h3l4-3.5v12l-4-3.5H3z"/>${soundOn
    ? '<path class="ln" d="M13 7.2a4 4 0 0 1 0 5.6M15.4 5a7 7 0 0 1 0 10"/>' : '<path class="ln" d="M13.5 7.5l4 5m0-5l-4 5"/>'}</svg>`;
  b.title = soundOn ? "Sound on. Click to mute" : "Sound off. Click to hear alerts";
  b.classList.toggle("on", soundOn);
}
$("sound").addEventListener("click", () => { soundOn = !soundOn; localStorage.setItem("sound", soundOn ? "on" : "off"); drawSound(); beep(false); });
drawSound();

// ---------- helpers on guide data ----------
// the guide's endgame stages ("Endgame", "Late Endgame") act like acts 7, 8... on the Skills page
const END_ACT = 7;
const endStages = () => (G.steps.endgame?.stages || []).map((x, i) => ({ ...x, act: END_ACT + i, zones: [], steps: [], endgame: true }));
// an act can follow another of the guide's tabs: the one your level is in ("lvl 15-27" before "lvl 28-40")
// or one you picked ("Level 1 - 22 (Maces)"). The server says which in S.stage_setups.
const stageOf = (a) => {
  const s = a && S?.stage_setups?.[String(a.act)];
  return s ? (a.stages || []).find((x) => !x.used && x.gems?.length && x.title.trim() === s.title) || null : null;
};
// a skill you've already set up the way a later act wants follows that act's supports (S.ahead, poe2helper/guide.py)
const withAhead = (a) => {
  const ah = S?.ahead;
  if (!a || !ah || a.act !== ah.act || !Object.keys(ah.skills || {}).length) return a;
  return { ...a, gems: (a.gems || []).map((g) => {
    const x = ah.skills[g.skill];
    return x ? { ...g, supports: x.supports, ok_supports: x.ok, ...(x.act ? { ahead: x.act } : {}) } : g;
  }) };
};
// a support that's right on this skill: in its setup, or in a later act's setup you've reached
const okSup = (g, sp) => (g.ok_supports || g.supports || []).includes(sp);
const withStage = (a) => withAhead(withStageOnly(a));
const withStageOnly = (a) => {
  const st = stageOf(a);
  if (!st) return a;
  return { ...a, gems: st.gems, sections: st.sections || a.sections, requirements: st.requirements || a.requirements,
    notes: st.notes?.length ? st.notes : a.notes, stage: st.title.trim(), early: st.title.trim(),
    stage_picked: !!S.stage_setups[String(a.act)].picked };
};
const allStages = () => [...G.steps.acts.map(withStage), ...endStages()];
const actData = (n) => withStage(G.steps.acts.find((a) => a.act === n)) || endStages().find((a) => a.act === n) || withStage(G.steps.acts[0]);
const stageName = (n) => n >= END_ACT ? calmTitle(actData(n).title) : `Act ${n}`;
const calmTitle = (t) => (t || "").toLowerCase().replace(/^./, (c) => c.toUpperCase());
const actAssets = (n) => {
  // endgame stages have their own gear (assets.endgame.stages, same order as steps' endgame stages)
  if (n >= END_ACT) return G.assets?.endgame?.stages?.[n - END_ACT] || G.assets?.endgame || {};
  const base = G.assets?.acts?.find((a) => a.act === n) || {};
  const st = stageOf(G.steps.acts.find((a) => a.act === n));
  if (!st) return base;
  // the tab's own weapon sets go with its gear
  return { ...base, ...(st.equipment && Object.keys(st.equipment).length ? { equipment: { ...st.equipment, ...(base.equipment?.weaponSet2 ? { weaponSet2: base.equipment.weaponSet2 } : {}) },
    weapon_sets: st.weapon_sets || {} } : {}),
    ...(st.gem_order?.length ? { gem_order: st.gem_order } : {}) };
};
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
  // your class once; the guide's ascendancy only when it differs from yours
  const ga = G.steps.guide.ascendancy;
  $("char-sub").textContent = [S.class, ga && ga !== S.class && `${ga} guide`].filter(Boolean).join(" · ");
  $("level").textContent = S.level ?? "?";
  // your class or ascendancy art in the round frame, and blurred behind the card
  // a generic figure shows until the art has loaded, and stays if it can't load
  if ($("char").dataset.pic !== (S.portrait || "")) {
    const want = S.portrait || "";
    $("char").dataset.pic = want;
    $("char").classList.remove("has-pic");
    $("char").style.removeProperty("--pic");
    if (want) {
      const im = new Image();
      im.onload = () => { if ($("char").dataset.pic !== want) return; $("char").style.setProperty("--pic", `url("${want}")`); $("char").classList.add("has-pic"); };
      im.src = want;
    }
  }
  $("zone").textContent = S.zone || "?";
  const lv = levelText(actData(S.game_act));
  $("zone-sub").textContent = `Act ${S.game_act ?? "?"}` + (S.area_level ? ` · area ${S.area_level}` : "");
  const gap = $("gap"), g = S.level_gap;
  if (g == null) gap.style.display = "none";
  else {
    gap.style.display = "";
    gap.className = "gap " + (g <= -3 ? "bad" : g < 0 ? "warn" : "good");
    gap.textContent = g < 0 ? `−${-g}` : g === 0 ? "even" : `+${g}`;
    gap.title = g < 0 ? `You're ${-g} level${g < -1 ? "s" : ""} under this area` : g === 0 ? "Same level as the area" : `You're ${g} level${g > 1 ? "s" : ""} over this area`;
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
  // new alerts (level ups, zone tips, guide updates) pop up as toasts
  const fresh = lastAlertId === null ? [] : S.alerts.filter((a) => a.id > lastAlertId);
  fresh.slice(-3).forEach((a) => toast(a.text));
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
    sub: S.level_gap != null && S.level_gap < 0 ? `Still ${-S.level_gap} under the area` : "Check the Skills page for what it unlocks" });
  const pg = p.live?.gem_levels || {};
  for (const [g, l] of Object.entries(S.live?.gem_levels || {}))
    if (pg[g] != null && l > pg[g]) out.push({ kind: "gem", art: img(skillArt(g) || gemArt(g), g, "gemph"), title: `${g} reached level ${l}` });
  for (const g of S.owned.gems) if (!p.owned.gems.includes(g)) out.push({ kind: "gem", art: img(skillArt(g) || gemArt(g), g, "gemph"), title: `New skill: ${g}` });
  for (const k of S.owned.supports) if (!p.owned.supports.includes(k)) {
    const [sk, sup] = k.split("/");
    out.push({ kind: "gem", art: pairArt(sk, sup), title: `${sup} socketed`, sub: `In ${sk}` });
  }
  // an old skill the app asked you to remove is gone
  for (const a of p.actions || []) if (a.kind === "drop_skill" && !S.owned.gems.includes(a.gem))
    out.push({ kind: "done", art: CHECK_ART, title: `${a.gem} removed`, sub: "Its button is free for a new skill" });
  const dn = S.owned.nodes.length - p.owned.nodes.length;
  if (dn > 0) out.push({ kind: "tree", art: NODE_ART, title: dn === 1 ? "Passive point taken" : `${dn} passive points taken`, sub: S.gap?.tree?.guide_points ? `${S.gap.tree.have} of ${S.gap.tree.guide_points} guide points` : "" });
  const was = Object.fromEntries((p.act_steps || []).map((x) => [x.id, x.status]));
  for (const x of S.act_steps || []) if (x.status === "done" && was[x.id] && was[x.id] !== "done") out.push({ kind: "done", art: CHECK_ART, title: "Done", sub: x.short || x.text });
  // new tips in "Do this next": what to do with a gem you picked up, gear in your bag, unspent points
  const tipKey = (a) => a.kind + ":" + a.title, had = new Set((p.actions || []).map(tipKey));
  for (const a of S.actions || []) {
    if (!(["cut_gem", "level_gem", "cut_support", "passive", "drop_skill"].includes(a.kind) || a.bag) || had.has(tipKey(a))) continue;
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
    if (!G || G.folder !== S.guide_folder || (S.guide_version && G.version !== S.guide_version)) {
      G = await (await fetch("/api/guide-data")).json();
      G.version = S.guide_version;
      lastKey = ""; drawGuide();
    }
    diffToasts(); drawSide(); drawAlerts(); drawSync(); drawNotice(); drawVersion(); drawStagePick();
    // redraw the rest only when something changed, so hover and scroll positions stay put
    const key = JSON.stringify([S.level, S.area_id, S.act, S.next, S.act_steps.map((s) => s.status), S.build?.saved_at, S.owned, pageAct,
      S.live?.uncut, S.live?.gem_levels, S.live?.gear, S.actions, S.act_prep]);
    if (key !== lastKey) {
      lastKey = key;
      drawActTabs();
      PAGES.forEach((draw) => { try { draw(); } catch (err) { console.error(err); } });
      if (window.treeNeedsReload) treeNeedsReload();
      tween();
      if (tipFor && !tipFor.isConnected) hideTip();
    }
    if (!$("live-sync").matches(":focus")) $("live-sync").checked = S.live_sync_on !== false;
    // the dot says whether Copilot reads the game right now
    const live = !!(S.live && S.live.read_at);
    $("conn").textContent = live ? "Live" : S.live_sync_on === false ? "Using PoB saves" : "Game not read";
    $("conn").className = "conn " + (live ? "ok" : "idle");
    $("conn").title = live ? "Copilot is reading your character from the game" : liveWhy().text;
  } catch (e) {
    console.error(e);
    $("conn").textContent = "Copilot isn't running. Open it again from the Start menu"; $("conn").className = "conn down";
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
  tree: '<svg viewBox="0 0 20 20"><path class="ln" d="M10 6v4m0 0l-5.5 4M10 10l5.5 4"/><circle class="d1" cx="10" cy="4" r="2.6"/><circle class="d1" cx="4" cy="15.5" r="2.6"/><circle class="d1" cx="16" cy="15.5" r="2.6"/></svg>',
  gem: '<svg viewBox="0 0 20 20"><path class="d2" d="M10 1.5l7.2 4.1v8.8L10 18.5l-7.2-4.1V5.6z"/><path class="d1" d="M10 5.2l4 2.3v5L10 14.8l-4-2.3v-5z"/></svg>',
  gear: '<svg viewBox="0 0 20 20"><path class="d2" d="M16.2 1.8l2 2-9.6 9.6-2-2z"/><path class="d1" d="M4.6 10.4l5 5-1.3 1.3-1.3-1.3-2.2 2.2a1.6 1.6 0 1 1-1.4-1.4l2.2-2.2-1.3-1.3z"/></svg>',
  warn: '<svg viewBox="0 0 20 20"><path class="d2" d="M10 2.2l8.6 15H1.4z"/><path class="d1" d="M9.1 7.5h1.8l-.3 5.2H9.4zM10 13.8a1.1 1.1 0 1 1 0 2.2 1.1 1.1 0 0 1 0-2.2z"/></svg>',
};
function noticeItems() {
  const acts = S.actions || [], out = [];
  // the game was patched and live sync stopped (poe2helper/memsync.py): shown until you open the Build page, once per version
  const pt = S.sync?.game?.patched, ptKey = pt && `patch-seen:${pt.version || "?"}`;
  if (pt && (location.hash || "").slice(1) === "skills") localStorage.setItem(ptKey, "1");
  if (pt && !localStorage.getItem(ptKey)) out.push({ page: "skills", kind: "warn", n: 0, text: `The game was patched${pt.label ? ` (${pt.label})` : ""}`,
    sub: pt.trying ? "Copilot can't read it yet. Your progress still comes from the game log and PoB" : "Live sync is off until Copilot is updated. Your progress still comes from the game log and PoB" });
  const pas = acts.find((a) => a.kind === "passive");
  if (pas) out.push({ page: "tree", kind: "tree", n: +(pas.title.match(/\d+/) || [1])[0], text: pas.title, sub: pas.nodes?.[0]?.name ? `Next: ${pas.nodes[0].name}` : "" });
  const uses = acts.filter((a) => ["cut_gem", "level_gem", "cut_support"].includes(a.kind) && !/^Keep /.test(a.title));
  const gems = uses.reduce((n, a) => n + Math.max(1, a.cuts?.length || 1), 0);
  if (gems) out.push({ page: "skills", kind: "gem", n: gems, text: `${gems} uncut gem${gems > 1 ? "s" : ""} to use`, sub: uses[0].title });
  // a later act's gem or support already in your bag, with a socket for it
  const held = (S.act_prep?.items || []).filter((x) => x.held && x.fits);
  if (held.length) out.push({ page: "skills", kind: "gem", n: held.length, text: `Act ${held[0].act}: ${held[0].title}`,
    sub: held.length > 1 ? `and ${held.length - 1} more already in your bag` : "It's in your bag" });
  const moves = acts.filter((a) => a.kind === "swap_support");
  if (moves.length) out.push({ page: "skills", kind: "gem", n: moves.length, text: moves.length > 1 ? `${moves.length} supports to fix` : moves[0].title, sub: "" });
  const drops = acts.filter((a) => a.kind === "drop_skill");
  if (drops.length) out.push({ page: "skills", kind: "gem", n: drops.length, text: drops.length > 1 ? `${drops.length} old skills to remove` : drops[0].title,
    sub: drops.length > 1 ? drops.map((a) => a.gem).join(", ") : `The guide drops it in act ${drops[0].drop_act ?? S.act}` });
  const bag = acts.filter((a) => a.kind === "gear" && (/^(Equip|Identify|Wear)/.test(a.title) || a.stash));
  if (bag.length) out.push({ page: "gear", kind: "gear", n: bag.length, text: bag[0].title, sub: bag.length > 1 ? `and ${bag.length - 1} more you already own` : bag[0].stash ? "In your stash" : "From your bag" });
  const lv = acts.find((a) => a.kind === "level");
  if (lv) out.push({ page: "gear", kind: "warn", n: 0, text: lv.title, sub: "" });
  return out;
}
function drawNotice() {
  const items = noticeItems(), box = $("notice");
  const page = (location.hash || "#skills").slice(1);
  // a new version of the app, downloaded and ready to install (poe2helper/selfupdate.py)
  const up = S.app_update?.status === "ready" ? `<button class="nt update" data-app-update title="Installs the new version and reopens Copilot. Your progress stays.">
    <span class="nt-ico"><svg viewBox="0 0 20 20"><path d="M10 3v9m0 0l-3.5-3.5M10 12l3.5-3.5M4 15h12"/></svg></span>
    <span class="nt-t"><b>Copilot ${esc(S.app_update.latest || "")} is ready</b><span>Click to update</span></span></button>` : "";
  // the game runs as administrator and Copilot doesn't (error 5): one click restarts Copilot as administrator
  const w = liveWhy(), adm = w.admin && !(S.live && S.live.read_at) ? `<button class="nt warn" data-restart-admin title="${esc(w.text)} Windows asks first.">
    <span class="nt-ico">${NOTICE_SVG.warn}</span><span class="nt-t"><b>Copilot can't read the game</b><span>Click to restart it as administrator</span></span></button>` : "";
  // a newer in-game plugin on GitHub than the one GameHelper runs
  const pl = S.plugin?.update ? `<a class="nt update" href="${esc(S.plugin.url || "https://github.com/ArponAG/poe2-copilot/releases")}" target="_blank" rel="noopener" title="Your GameHelper plugin is ${esc(S.plugin.version)}. Download the new zip and copy its Copilot folder into GameHelper's Plugins folder.">
    <span class="nt-ico"><svg viewBox="0 0 20 20"><path d="M10 3v9m0 0l-3.5-3.5M10 12l3.5-3.5M4 15h12"/></svg></span>
    <span class="nt-t"><b>Plugin ${esc(S.plugin.latest || "")} is out</b><span>Update the GameHelper plugin</span></span></a>` : "";
  box.hidden = (!items.length && !up && !adm && !pl) || page === "tree";
  const html = up + adm + pl + items.map((x) => `<a class="nt ${x.kind}" href="#${x.page}"><span class="nt-ico">${NOTICE_SVG[x.kind]}</span>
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

// ---------- shared gem helpers (used by Skills and the notice bar) ----------
const UNCUT_SVG = '<svg viewBox="0 0 20 20"><path d="M10 2l6 4v8l-6 4-6-4V6z"/><path d="M10 2v16M4 6l12 8M16 6L4 14" opacity=".35"/></svg>';
const NODE_SVG = '<svg viewBox="0 0 20 20"><circle cx="10" cy="10" r="6"/><circle cx="10" cy="10" r="2.2"/></svg>';
function actionArt(a) {
  const i = a.icon || {};
  if (a.kind === "cut_support" && a.for) return pairArt(a.for, (a.choices?.[0]?.name) || i.name);
  if (a.kind === "swap_support" && a.move_to) return pairArt(a.move_to, i.name);
  if (a.kind === "swap_support" && a.for) return pairArt(a.for, a.to || i.name, "swap");
  if (a.kind === "drop_skill") return `<span class="aa-drop">${img(skillArt(i.name), i.name, "gemph")}<i>&times;</i></span>`;
  if (i.type === "skill") return img(skillArt(i.name), i.name, "gemph");
  if (i.type === "support") return img(supportArt(i.name), i.name, "gemph");
  if (i.type === "uncut") return `<span class="aa-svg gem">${UNCUT_SVG}</span>`;
  if (i.type === "node") return `<span class="aa-svg tree">${NODE_SVG}</span>`;
  if (i.type === "item") return `<span class="aa-svg gear">${KIND_SVG.gear}</span>`;
  if (a.kind === "level") return `<span class="aa-svg warn">${KIND_SVG.level}</span>`;
  return `<span class="aa-svg quest">${KIND_SVG[i.name] || KIND_SVG.tip}</span>`;
}

const ownsGem = (skill) => S.owned.gems.includes(skill) || (S.gap?.skills || []).some((x) => x.skill === skill && x.have);
const ownsSup = (skill, sup) => S.owned.supports.includes(`${skill}/${sup}`);

function chain(skills) {
  return `<div class="chain">${skills.map((s, i) => `${i ? '<span class="arrow">&rsaquo;</span>' : ""}<span class="c">${img(skillArt(s), s, "gemph")}${esc(s)}</span>`).join("")}</div>`;
}

// an act's character levels as the guide gives them: "Level 15-30", "Level 52+"
function levelText(a) {
  const [lo, hi] = Array.isArray(a?.level_range) ? a.level_range : [];
  return lo == null ? "" : hi == null ? `Level ${lo}+` : `Level ${lo}-${hi}`;
}

// the stage every page shows, at the top right: click to pick another, or go back to your progress
function drawStagePick() {
  const box = $("stage-pick");
  if (!box || !G) return;
  const auto = !S.stage_pick, open = box.classList.contains("open");
  // the dot: filled gold follows your progress, hollow means you picked a stage yourself
  const html = `<button class="sp-cur ${auto ? "auto" : ""}" data-sp-toggle title="${auto ? "Every page follows your progress" : "Every page shows the stage you picked"}"><i class="sp-dot"></i>${esc(stageName(S.act))}</button>
    <div class="sp-list">${allStages().map((a) => `<button data-sp="${a.act}" class="${a.act === S.act ? "on" : ""}">${esc(stageName(a.act))}${a.act === S.stage_auto ? '<i class="sp-dot" title="Where you are"></i>' : ""}</button>`).join("")}</div>`;
  if (box.innerHTML !== html) { box.innerHTML = html; box.classList.toggle("open", open); }
}
document.addEventListener("click", (e) => {
  const box = $("stage-pick");
  if (!box) return;
  if (e.target.closest("[data-sp-toggle]")) { box.classList.toggle("open"); return; }
  const b = e.target.closest("[data-sp]");
  if (b) { box.classList.remove("open"); setStage(b.dataset.sp === "auto" ? S.stage_auto : +b.dataset.sp); return; }
  if (!e.target.closest("#stage-pick")) box.classList.remove("open");
});

// why Copilot isn't reading the game right now, in plain words
function liveWhy() {
  const g = S?.sync?.game || {}, err = g.error || "";
  if (/Live sync is off/.test(err)) return { off: true, text: "Live sync was turned off when Copilot was installed. Turn it on to read your skills, gear and tree from the game." };
  if (g.patched) return { text: "The game was patched. Live sync is off until Copilot is updated." };
  if (/in game as/.test(err)) return { text: `Copilot follows another character: ${err}.` };
  if (/access|denied|permission|error 5\b/i.test(err)) return g.admin
    ? { text: "Windows won't let Copilot read the game, even as administrator. Antivirus or a security tool may be blocking it." }
    : { admin: !!g.can_restart, text: "The game runs as administrator, so Windows won't let Copilot read it. Restart Copilot as administrator." };
  if (err) return { text: `Copilot can't read the game: ${err}` };
  return { text: "Copilot can't find the game. Start it and log in with your character." };
}
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-restart-admin]");
  if (!b) return;
  const label = b.querySelector("b") || b;
  b.disabled = true; label.textContent = "Restarting...";
  const r = await post("/api/restart-admin", {}).catch(() => ({}));
  if (!r.ok) { b.disabled = false; label.textContent = "Didn't restart. Try again"; return; }
  setTimeout(() => location.reload(), 6000);  // the new copy needs a few seconds
});
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-live-on]");
  if (!b) return;
  b.disabled = true; b.textContent = "Turning on...";
  await post("/api/memory-sync", { on: true }).catch(() => ({}));
});

// the version under the sidebar buttons, with a link to check for a new one (installed Copilot only)
function drawVersion() {
  const box = $("side-ver"), up = S.app_update;
  const ready = up?.status === "ready";
  if ($("brand-up")) $("brand-up").hidden = !ready;
  if (!box || !up) return;
  box.hidden = false;
  if (drawVersion.msg) return;
  // the version, and where updates stand: ready to install, downloading, up to date, or not checked yet
  const st = up.status, cur = esc(up.current || "");
  const html = ready ? `<button class="ver-up" data-app-update><b>Update to ${esc(up.latest || "")}</b></button><span>You have ${cur}</span>`
    : st === "downloading" || st === "available" ? `<span class="ver-cur">Version ${cur}</span><span>Downloading ${esc(up.latest || "the update")}...</span>`
    : st === "current" ? `<span class="ver-cur">Version ${cur}</span><span class="ver-ok">Up to date</span><button class="link" data-check-update>Check again</button>`
    : `<span class="ver-cur">Version ${cur}</span><button class="link" data-check-update>Check for updates</button>`;
  if (box.innerHTML !== html) box.innerHTML = html;
}
document.addEventListener("click", async (e) => {
  if (!e.target.closest("[data-check-update]")) return;
  const box = $("side-ver");
  drawVersion.msg = true;
  box.textContent = "Checking...";
  const r = await post("/api/app-update/check", {}).catch(() => ({ error: "no answer" }));
  box.textContent = r.status === "ready" ? `Copilot ${r.latest} is ready. Click Update`
    : r.error ? "Couldn't check. Try again later" : `Version ${r.current} is the newest`;
  if (r.status) S.app_update = { status: r.status, current: r.current, latest: r.latest };
  drawNotice();
  setTimeout(() => { drawVersion.msg = false; drawVersion(); }, 3500);
});

// install a downloaded update: the installer closes this app, updates it and opens it again
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-app-update]");
  if (!b) return;
  b.disabled = true;
  b.querySelector("b").textContent = "Updating...";
  const r = await post("/api/app-update/apply", {}).catch(() => ({}));
  if (!r.ok) { b.disabled = false; b.querySelector("b").textContent = "Update didn't start"; }
});

// ---------- custom dropdowns ----------
// every <select> gets a button and a menu in the app's style; the real select stays (hidden) and gets the
// change event, so the pages' own handlers keep working. Pages redraw their html, so new selects are caught as they appear.
function csLabel(sel) { return sel.selectedOptions[0]?.textContent || sel.options[0]?.textContent || ""; }
function csEnhance(sel) {
  if (sel.dataset.cs || sel.multiple || sel.closest(".no-cs")) return;
  sel.dataset.cs = "1";
  const box = document.createElement("span");
  box.className = "cs " + (sel.className || "");
  box.innerHTML = `<button type="button" class="cs-btn"><span class="cs-val"></span><i class="cs-chev" aria-hidden="true"></i></button><div class="cs-list" role="listbox"></div>`;
  sel.after(box);
  sel.classList.add("cs-hidden");
  const val = box.querySelector(".cs-val");
  const sync = () => { val.textContent = csLabel(sel); box.title = sel.title || ""; };
  sync();
  sel.addEventListener("change", sync);
  new MutationObserver(sync).observe(sel, { childList: true, subtree: true, attributes: true });  // options swapped by the page
  box.querySelector(".cs-btn").addEventListener("click", (e) => {
    e.stopPropagation();
    const open = box.classList.contains("open");
    document.querySelectorAll(".cs.open").forEach((b) => b.classList.remove("open"));
    if (open) return;
    const list = box.querySelector(".cs-list");
    list.innerHTML = [...sel.children].map((c) => c.tagName === "OPTGROUP"
      ? `<div class="cs-group">${esc(c.label)}</div>` + [...c.children].map((o) => csOpt(sel, o)).join("")
      : csOpt(sel, c)).join("");
    box.classList.add("open");
    // open upward when there's no room below
    const r = box.getBoundingClientRect();
    box.classList.toggle("up", window.innerHeight - r.bottom < Math.min(260, list.scrollHeight + 12) && r.top > 260);
    list.querySelector(".on")?.scrollIntoView({ block: "nearest" });
  });
  box.querySelector(".cs-list").addEventListener("click", (e) => {
    const o = e.target.closest("[data-v]");
    if (!o || o.classList.contains("dis")) return;
    e.stopPropagation();
    sel.value = o.dataset.v;
    box.classList.remove("open");
    sel.dispatchEvent(new Event("change", { bubbles: true }));
    sync();
  });
}
const csOpt = (sel, o) => `<div class="cs-opt ${o.value === sel.value ? "on" : ""} ${o.disabled ? "dis" : ""}" data-v="${esc(o.value)}">${esc(o.textContent)}</div>`;
document.addEventListener("click", () => document.querySelectorAll(".cs.open").forEach((b) => b.classList.remove("open")));
document.addEventListener("keydown", (e) => { if (e.key === "Escape") document.querySelectorAll(".cs.open").forEach((b) => b.classList.remove("open")); });
new MutationObserver(() => document.querySelectorAll("select:not([data-cs])").forEach(csEnhance)).observe(document.body, { childList: true, subtree: true });
document.querySelectorAll("select").forEach(csEnhance);

// the Live sync switch: on by default; off stops reading the game right away
document.addEventListener("change", async (e) => {
  if (e.target.id !== "live-sync") return;
  await post("/api/memory-sync", { on: e.target.checked }).catch(() => ({}));
  refresh();
});
