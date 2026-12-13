// ---------- OVERVIEW ----------
// A page to glance at now and then: your numbers, the acts in order, the permanent buffs from quests,
// time per act and the level pace chart (steps.js draws #ns-pace).
$("page-overview").innerHTML = `
  <div class="page-head"><h1>Overview</h1><span class="hint">Your run at a glance</span></div>
  <div class="ov-stats" id="ov-stats"></div>
  <section class="card ov-road-card">
    <div class="card-head"><h2>The acts</h2><span class="hint">What comes after what</span></div>
    <div class="ov-road" id="ov-road"></div>
  </section>
  <section class="card ov-route-card">
    <div class="card-head"><h2 id="ov-route-title">Act route</h2><span class="hint" id="ov-route-pos"></span></div>
    <div id="ov-route"></div>
    <div class="ov-legend"><span><i class="tz-dot sm passed"></i>Visited</span><span><i class="tz-dot sm here"></i>You are here</span><span><i class="tz-dot sm town"></i>Town</span><span><i class="tz-dot sm opt"></i>Optional</span><span><i class="tz-dot sm opt worth"></i>Optional, worth it</span><span class="tpin sm buff">${'<svg viewBox="0 0 20 20"><path d="M10 3l2 4.5 5 .5-3.8 3.3 1.2 4.9L10 13.6 5.6 16.2l1.2-4.9L3 8l5-.5z"/></svg>'}</span>Quest reward<span class="tpin sm gate"><svg viewBox="0 0 20 20"><path d="M10 2l7 3v5c0 4-3 7-7 8-4-1-7-4-7-8V5z"/></svg></span>Do before this zone</div>
  </section>
  <section class="card ov-buffs-card">
    <div class="card-head"><h2>Permanent buffs from quests</h2><span class="hint">Rewards you keep for the whole game. Don't skip them</span></div>
    <div class="ov-totals" id="ov-totals"></div>
    <div class="ov-buffs" id="ov-buffs"></div>
  </section>
  <div class="ov-two">
    <section class="card"><div class="card-head"><h2>Time per act</h2><span class="hint">Play time, breaks left out</span></div><div id="ov-time"></div></section>
    <section class="card ns-pace" id="ns-pace"></section>
  </div>`;

let ovHist = null, ovKey = "", ovAct = null, ovOptional = {};
// zones you can skip, from the wiki's quest pages (web/data/optional_zones.json)
fetch("/data/optional_zones.json").then((r) => r.json()).then((d) => { ovOptional = d; ovKey = ""; drawOverview(); }).catch(() => {});
const ovRouteAct = () => ovAct ?? S.act ?? 1;
async function loadOvHistory() {
  try { ovHist = await (await fetch("/api/history")).json(); } catch { /* keep the last */ }
  ovKey = ""; drawOverview();
}

// what a reward gives, for the totals and its icon
const BUFF_KINDS = [
  { k: "points", re: /Two Weapon Set Passive Skill Points/i, label: "Weapon set points", n: () => 2, cls: "gold" },
  { k: "spirit", re: /\+(\d+) to Spirit/i, label: "Spirit", n: (m) => +m[1], cls: "spirit" },
  { k: "life", re: /\+(\d+) to maximum Life/i, label: "Life", n: (m) => +m[1], cls: "life" },
  { k: "fire", re: /\+?(\d+)% to Fire Resistance/i, label: "Fire res", n: (m) => +m[1], cls: "fire", pct: true },
  { k: "cold", re: /\+?(\d+)% to Cold Resistance/i, label: "Cold res", n: (m) => +m[1], cls: "cold", pct: true },
  { k: "lightning", re: /\+?(\d+)% to Lightning Resistance/i, label: "Lightning res", n: (m) => +m[1], cls: "light", pct: true },
];
const BUFF_SVG = {
  points: '<svg viewBox="0 0 20 20"><circle cx="10" cy="10" r="6"/><circle cx="10" cy="10" r="2"/></svg>',
  spirit: '<svg viewBox="0 0 20 20"><path d="M10 3c3 3 4 5 4 8a4 4 0 01-8 0c0-3 1-5 4-8z"/></svg>',
  life: '<svg viewBox="0 0 20 20"><path d="M10 16s-6-3.5-6-8a3.5 3.5 0 016-2.4A3.5 3.5 0 0116 8c0 4.5-6 8-6 8z"/></svg>',
  res: '<svg viewBox="0 0 20 20"><path d="M10 3l6 2.5v4.5c0 3.5-2.5 6-6 7-3.5-1-6-3.5-6-7V5.5z"/></svg>',
  other: '<svg viewBox="0 0 20 20"><path d="M10 3l2 4.5 5 .5-3.8 3.3 1.2 4.9L10 13.6 5.6 16.2l1.2-4.9L3 8l5-.5z"/></svg>',
};
function buffOf(text) {
  for (const b of BUFF_KINDS) { const m = (text || "").match(b.re); if (m) return { ...b, amount: b.n(m) }; }
  return null;
}
const fmtMin = (m) => (m >= 60 ? `${Math.floor(m / 60)}h ${String(Math.round(m % 60)).padStart(2, "0")}m` : `${Math.round(m)}m`);

function drawOverview() {
  if (!S || !G || !$("ov-stats")) return;
  const key = JSON.stringify([ovAct, S.area_id, S.level, S.act, S.visited?.length, S.act_steps?.map((x) => x.status), ovHist?.points?.length, G.folder, S.owned?.nodes?.length]);
  if (key === ovKey) return;
  ovKey = key;
  const acts = G.steps.acts.filter((a) => a.gems?.length || a.steps?.length);
  const visited = new Set(S.visited || []);
  const pts = ovHist?.points || [];
  const playMin = pts.length ? pts[pts.length - 1].min : 0;

  // time per act from the zone history: each stretch counts for the act you were in
  const perAct = {};
  let cur = null, from = 0;
  for (const p of pts) {
    if (p.kind === "area" && p.act) { if (cur != null) perAct[cur] = (perAct[cur] || 0) + (p.min - from); cur = p.act; from = p.min; }
  }
  if (cur != null) perAct[cur] = (perAct[cur] || 0) + (playMin - from);
  // levels in the last 2 hours of play
  const recent = pts.filter((p) => p.kind === "level" && p.min >= playMin - 120);
  const pace = recent.length >= 2 ? (recent[recent.length - 1].level - recent[0].level) / Math.max(0.5, (recent[recent.length - 1].min - recent[0].min) / 60) : null;

  // ---- numbers
  const doneSteps = (S.act_steps || []).length;
  const actDone = (S.act_steps || []).filter((x) => x.status === "done").length;
  const spent = S.gap?.tree?.spent ?? Math.max(0, (S.owned?.nodes?.length || 1) - 1);
  const tile = (big, small, cls = "") => `<div class="ov-tile ${cls}"><b>${big}</b><span>${small}</span></div>`;
  $("ov-stats").innerHTML = [
    tile(S.level ?? "?", "Level", "gold"),
    tile(`Act ${S.act}`, `of ${acts.length}`),
    tile(playMin ? fmtMin(playMin) : "?", "Play time"),
    tile(pace != null ? pace.toFixed(1) : "?", "Levels per hour lately"),
    tile(`${actDone}/${doneSteps}`, `Steps done in act ${S.act}`),
    tile(spent, "Passive points spent"),
    tile((S.owned?.gems || []).length, "Skill gems"),
    tile(visited.size, "Zones visited"),
  ].join("");

  // ---- the road of acts
  $("ov-road").innerHTML = acts.map((a, i) => {
    const st = a.act < S.act ? "past" : a.act === S.act ? "cur" : "later";
    const [lo, hi] = a.level_range || [];
    const zs = (a.zones || []).filter((z) => !z.town);
    const seen = zs.filter((z) => visited.has(z.area_id)).length;
    const f = zs.length ? seen / zs.length : st === "past" ? 1 : 0;
    return `${i ? `<span class="ov-arrow" aria-hidden="true">&rsaquo;</span>` : ""}<button class="ov-act ${st} ${a.act === ovRouteAct() ? "open" : ""}" data-ov-act="${a.act}" title="Show the act ${a.act} route">
      <div class="ov-act-top"><b>Act ${a.act}</b>${st === "cur" ? `<span class="gd-here">You are here</span>` : st === "past" ? `<span class="gd-done">Done</span>` : ""}</div>
      <div class="ov-act-lv">${lo != null ? `Level ${lo}${hi ? `-${hi}` : "+"}` : ""}</div>
      <span class="bp-track"><i style="width:${Math.round(f * 100)}%" class="${f >= 1 ? "full" : ""}"></i></span>
      <div class="ov-act-meta">${zs.length ? `${seen}/${zs.length} zones` : ""}${perAct[a.act] ? ` · ${fmtMin(perAct[a.act])}` : ""}</div>
      <div class="ov-act-gems">${(a.gems || []).slice(0, 6).map((g) => `<span title="${esc(g.skill)}">${img(skillArt(g.skill), g.skill, "gemph")}</span>`).join("")}</div>
    </button>`;
  }).join("");

  drawOvRoute();

  // ---- permanent buffs
  const qs = (G.steps.quest_rewards || []).filter((q) => q.act <= (acts[acts.length - 1]?.act || 99) || q.free);
  const zoneId = {};
  G.steps.acts.forEach((a) => (a.zones || []).forEach((z) => { zoneId[z.name] = z.area_id; }));
  const reached = (q) => q.act < S.act || (q.act === S.act && visited.has(zoneId[q.zone]));
  const tot = {};
  qs.forEach((q) => {
    const b = buffOf(q.pick);
    if (!b) return;
    tot[b.k] = tot[b.k] || { ...b, got: 0, all: 0 };
    tot[b.k].all += b.amount;
    if (reached(q)) tot[b.k].got += b.amount;
  });
  $("ov-totals").innerHTML = BUFF_KINDS.filter((b) => tot[b.k]).map((b) => {
    const t = tot[b.k], u = b.pct ? "%" : "";
    return `<div class="ov-total ${b.cls}"><span class="ov-ico">${BUFF_SVG[b.k] || BUFF_SVG.res}</span>
      <span><b>+${t.got}${u}</b> of +${t.all}${u}</span><small>${esc(b.label)}</small>
      <span class="bp-track"><i style="width:${Math.round((t.got / t.all) * 100)}%"></i></span></div>`;
  }).join("");
  const byAct = {};
  qs.forEach((q) => (byAct[q.act] = byAct[q.act] || []).push(q));
  $("ov-buffs").innerHTML = Object.keys(byAct).sort((a, b) => a - b).map((n) => `
    <div class="ov-bact ${+n < S.act ? "past" : +n === S.act ? "cur" : ""}"><div class="ov-bact-h">Act ${n}</div>
      ${byAct[n].map((q) => {
        const b = buffOf(q.pick), got = reached(q);
        const ico = b ? (BUFF_SVG[b.k] || BUFF_SVG.res) : BUFF_SVG.other;
        return `<div class="ov-buff ${got ? "got" : ""}" title="${esc(q.quest)} in ${esc(q.zone)}">
          <span class="ov-ico ${b?.cls || "other"}">${ico}</span>
          <span class="ov-buff-t"><b>${esc(q.pick || "Not picked yet")}</b><small>${esc(q.quest)} · ${esc(q.zone)}</small></span>
          <span class="ov-tag ${q.free ? "free" : "pick"}">${q.free ? "Free" : "Your pick"}</span>
          ${got ? `<span class="ov-got" title="You've reached this zone">${TICK_SVG}</span>` : ""}</div>`;
      }).join("")}</div>`).join("");

  // ---- time per act
  const maxT = Math.max(1, ...Object.values(perAct));
  $("ov-time").innerHTML = Object.keys(perAct).length ? `<div class="ov-bars">${Object.keys(perAct).sort((a, b) => a - b).map((n) =>
    `<div class="ov-bar ${+n === S.act ? "cur" : ""}"><span class="ov-bar-l">Act ${n}</span>
      <span class="ov-bar-t"><i style="width:${Math.max(2, (perAct[n] / maxT) * 100)}%"></i></span><span class="ov-bar-v">${fmtMin(perAct[n])}</span></div>`).join("")}</div>`
    : `<p class="empty">No history yet. Play a bit and it fills in.</p>`;
}
// ---------- one act's zones in order, with the guide's steps and quest rewards pinned to their zone ----------
const OV_PIN = {
  gear: KIND_SVG.gear, level: KIND_SVG.level, ascendancy: KIND_SVG.ascendancy, tip: KIND_SVG.tip, quest: KIND_SVG.quest,
  gate: '<svg viewBox="0 0 20 20"><path d="M10 2l7 3v5c0 4-3 7-7 8-4-1-7-4-7-8V5z"/></svg>',
  buff: '<svg viewBox="0 0 20 20"><path d="M10 3l2 4.5 5 .5-3.8 3.3 1.2 4.9L10 13.6 5.6 16.2l1.2-4.9L3 8l5-.5z"/></svg>',
};
function drawOvRoute() {
  const n = ovRouteAct(), a = actData(n);
  $("ov-route-title").textContent = `Act ${a.act} route`;
  if (!a.zones?.length) { $("ov-route").innerHTML = `<p class="empty">No zones for this act in the guide yet.</p>`; $("ov-route-pos").textContent = ""; return; }
  const visited = new Set(S.visited || []);
  const zones = a.zones;
  const hereIdx = zones.findIndex((z) => z.area_id === S.area_id);
  const pinsAt = {};
  const add = (zid, p) => zid && (pinsAt[zid] = pinsAt[zid] || []).push(p);
  (a.steps || []).forEach((st) => {
    if (st.trigger?.area_id) add(st.trigger.area_id, { title: st.short || st.text, cls: st.kind, art: st.kind === "gem" && st.gem ? skillArt(st.gem) : null, done: stepStatus(st.id) === "done" });
    if (st.before_zone) add(st.before_zone, { title: st.short || st.text, cls: "gate", done: stepStatus(st.id) === "done" });
  });
  const byName = Object.fromEntries(zones.map((z) => [z.name, z.area_id]));
  (G.steps.quest_rewards || []).filter((q) => q.act === a.act).forEach((q) => add(byName[q.zone], { title: `${q.quest}: ${q.pick || "reward"}`, cls: "buff", done: visited.has(byName[q.zone]) }));
  $("ov-route").innerHTML = `<div class="ov-track">${zones.map((z, i) => {
    const passed = visited.has(z.area_id) || (hereIdx >= 0 && i < hereIdx);
    const here = z.area_id === S.area_id;
    const pins = pinsAt[z.area_id] || [];
    const opt = ovOptional[z.name];
    return `<div class="tz ${passed ? "passed" : ""} ${here ? "here" : ""} ${z.town ? "town" : ""} ${opt ? "optional" : ""} ${opt?.worth ? "worth" : ""}" ${opt ? `title="${esc((opt.worth ? "Optional, but worth it. " : "Optional. ") + opt.why)}"` : ""}>
      <div class="tz-pins">${pins.slice(0, 3).map((p) => `<span class="tpin ${p.cls} ${p.done ? "done" : ""}" title="${esc(p.title)}">${p.art ? `<img src="${icon(p.art)}" alt="">` : OV_PIN[p.cls] || OV_PIN.tip}</span>`).join("")}</div>
      <div class="tz-dot"></div>
      <div class="tz-name">${esc(z.name)}</div>
      <div class="tz-lvl">${z.town ? "town" : opt ? `${opt.worth ? "optional, worth it" : "optional"} · ${z.area_level ?? ""}` : z.area_level ?? ""}</div>
    </div>`;
  }).join("")}</div>`;
  const real = zones.filter((z) => !z.town), at = real.findIndex((z) => z.area_id === S.area_id);
  const seen = real.filter((z) => visited.has(z.area_id)).length;
  $("ov-route-pos").innerHTML = at >= 0 ? `Zone <b>${at + 1}</b> of ${real.length}` : `${seen} of ${real.length} zones visited`;
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-ov-act]");
  if (!b) return;
  ovAct = +b.dataset.ovAct === S.act ? null : +b.dataset.ovAct;
  drawOverview();
});
const TICK_SVG = '<svg viewBox="0 0 16 16"><path d="M3 8.5l3 3 7-7"/></svg>';
PAGES.push(drawOverview);
loadOvHistory();
setInterval(loadOvHistory, 60 * 1000);
