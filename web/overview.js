// ---------- OVERVIEW ----------
// A page to glance at now and then: the act route (main story only, or every zone), the permanent buffs
// from quests, time per act and the level pace chart (steps.js draws #ns-pace).
$("page-overview").innerHTML = `
  <div class="page-head"><h1>Overview</h1><span class="hint">Your run at a glance</span></div>
  <section class="card ov-route-card">
    <div class="ov-route-head">
      <div class="ov-route-t"><h2 id="ov-route-title">Act route</h2><span class="hint" id="ov-route-pos"></span></div>
      <div class="ov-mode" id="ov-mode" title="Main story skips the side zones. Full shows every zone">
        <button data-ov-mode="main">Main story</button><button data-ov-mode="full">Full</button>
      </div>
    </div>
    <div class="ov-acts" id="ov-acts"></div>
    <div id="ov-next"></div>
    <div id="ov-prep"></div>
    <div id="ov-route"></div>
    <div id="ov-skipped"></div>
    <div class="ov-legend"><span><i class="tz-dot sm passed"></i>Visited</span><span><i class="tz-dot sm here"></i>You are here</span><span><i class="tz-dot sm town"></i>Town</span><span><i class="tz-dot sm opt"></i>Optional</span><span><i class="tz-dot sm opt worth"></i>Optional, worth it</span><span class="tpin sm buff">${'<svg viewBox="0 0 20 20"><path d="M10 3l2 4.5 5 .5-3.8 3.3 1.2 4.9L10 13.6 5.6 16.2l1.2-4.9L3 8l5-.5z"/></svg>'}</span>Quest reward<span class="tpin sm gate"><svg viewBox="0 0 20 20"><path d="M10 2l7 3v5c0 4-3 7-7 8-4-1-7-4-7-8V5z"/></svg></span>Do before this zone</div>
  </section>
  <section class="card ov-buffs-card">
    <div class="card-head"><h2>Permanent buffs from quests</h2><span class="hint">Rewards you keep for the whole game. Don't skip them</span></div>
    <div id="ov-missed"></div>
    <div class="ov-totals" id="ov-totals"></div>
    <div class="ov-buffs" id="ov-buffs"></div>
  </section>
  <div class="ov-two">
    <section class="card"><div class="card-head"><h2>Time per act</h2><span class="hint">Play time, breaks left out</span></div><div id="ov-time"></div></section>
    <section class="card ns-pace" id="ns-pace"></section>
  </div>`;

let ovHist = null, ovKey = "", ovAct = null, ovOptional = {}, ovRouteShown = "";
let ovMode = localStorage.getItem("ovRouteMode") || "main";  // main story only unless you pick Full
// zones you can skip, from the wiki's quest pages (web/data/optional_zones.json)
fetch("/data/optional_zones.json").then((r) => r.json()).then((d) => { ovOptional = d; ovKey = ""; drawOverview(); }).catch(() => {});
const ovRouteAct = () => ovAct ?? campAct();
async function loadOvHistory() {
  try { ovHist = await (await fetch("/api/history")).json(); } catch { /* keep the last */ }
  ovKey = ""; drawOverview();
}

// what a reward gives, for the totals and its icon
const BUFF_KINDS = [
  { k: "points", re: /Two Weapon Set Passive Skill Points/i, label: "Weapon points", n: () => 2, cls: "gold" },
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
// did you do a quest? A boss or NPC talks in Client.txt when you meet them, so a quest named after
// someone you heard counts as done. A quest nobody in the log ever talked for can't be checked.
const ovNorm = (s) => (s || "").toLowerCase().replace(/^the /, "").trim();
function questState(q, reached) {
  const b = ovNorm(q.quest);
  const hits = (list) => (list || []).find((h) => { const a = ovNorm(h); return a === b || b.startsWith(a + "'") || a.startsWith(b + ","); });
  const who = hits(ovHist?.heard);
  if (who) { q._who = who; return "done"; }
  const checkable = hits(ovHist?.heard_any);
  if (checkable && q.act < S.game_act) return "missed";
  if (reached(q)) return checkable ? "open" : "reached";
  return "later";
}
// your own "I got it" ticks, per character, kept in this browser
const ovGotKey = () => "ovGot:" + (S?.character || "");
function ovGot() { try { return JSON.parse(localStorage.getItem(ovGotKey()) || "{}"); } catch { return {}; } }
const ovQKey = (q) => `${q.act}|${q.quest}|${q.zone}`;
const fmtMin = (m) => (m >= 60 ? `${Math.floor(m / 60)}h ${String(Math.round(m % 60)).padStart(2, "0")}m` : `${Math.round(m)}m`);

function drawOverview() {
  if (!S || !G || !$("ov-route")) return;
  const mine = ovGot();
  const key = JSON.stringify([mine, S.character, ovAct, ovMode, S.area_id, S.level, S.game_act, S.act, S.visited?.length, S.act_steps?.map((x) => x.status), S.act_prep, ovHist?.points?.length, ovHist?.heard?.length, G.folder, S.owned?.nodes?.length]);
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
  drawOvRoute(acts);
  $("ov-prep").innerHTML = ovRouteAct() >= S.game_act ? prepHtml(S.act_prep) : "";

  // ---- permanent buffs
  const qs = (G.steps.quest_rewards || []).filter((q) => q.act <= (acts[acts.length - 1]?.act || 99) || q.free);
  const zoneId = {};
  G.steps.acts.forEach((a) => (a.zones || []).forEach((z) => { zoneId[z.name] = z.area_id; }));
  const reached = (q) => q.act < S.game_act || (q.act === S.game_act && visited.has(zoneId[q.zone]));
  const tot = {}, state = new Map(qs.map((q) => [q, mine[ovQKey(q)] ? "mine" : questState(q, reached)]));
  const has = (q) => ["done", "reached", "mine"].includes(state.get(q));
  qs.forEach((q) => {
    const b = buffOf(q.pick);
    if (!b) return;
    tot[b.k] = tot[b.k] || { ...b, got: 0, all: 0 };
    tot[b.k].all += b.amount;
    if (has(q)) tot[b.k].got += b.amount;
  });
  const missed = qs.filter((q) => state.get(q) === "missed");
  $("ov-missed").innerHTML = missed.length ? `<div class="ov-missed"><span class="ov-ico">${KIND_SVG.tip}</span>
    <span>You may have skipped ${missed.length === 1 ? "a reward" : `${missed.length} rewards`}: ${missed.map((q) => `<b>${esc(q.quest)}</b> in ${esc(q.zone)}`).join(", ")}. Go back for ${missed.length === 1 ? "it" : "them"} at any time.</span></div>` : "";
  $("ov-totals").innerHTML = BUFF_KINDS.filter((b) => tot[b.k]).map((b) => {
    const t = tot[b.k], u = b.pct ? "%" : "", pct = Math.round((t.got / t.all) * 100);
    return `<div class="ov-total ${b.cls} ${t.got >= t.all ? "full" : ""}"><span class="ov-ico ${b.cls}">${BUFF_SVG[b.k] || BUFF_SVG.res}</span>
      <div class="ov-total-n"><b>+${t.got}${u}</b><span>/ ${t.all}${u}</span></div><small>${esc(b.label)}</small>
      <span class="ov-total-bar"><i data-w="${pct}"></i></span></div>`;
  }).join("");
  // the bars fill in from empty, once, when they're drawn
  requestAnimationFrame(() => $("ov-totals").querySelectorAll("i[data-w]").forEach((i) => { i.style.width = i.dataset.w + "%"; }));
  const byAct = {};
  qs.forEach((q) => (byAct[q.act] = byAct[q.act] || []).push(q));
  const STATUS = { done: ["done", "Done"], mine: ["done", "Got it"], reached: ["maybe", "Reached"], missed: ["miss", "Missed?"] };
  $("ov-buffs").innerHTML = Object.keys(byAct).sort((a, b) => a - b).map((n) => {
    const list = byAct[n], got = list.filter(has).length;
    return `<div class="ov-bact ${+n < S.game_act ? "past" : +n === S.game_act ? "cur" : ""}">
      <div class="ov-bact-h"><span>Act ${n}</span><small>${got} of ${list.length}</small><i class="ov-bact-bar"><b style="width:${Math.round(got / list.length * 100)}%"></b></i></div>
      ${list.map((q, k) => {
        const b = buffOf(q.pick), st = state.get(q);
        const ico = b ? (BUFF_SVG[b.k] || BUFF_SVG.res) : BUFF_SVG.other;
        const tip = { mine: "You ticked this one", done: `Done. Your game log shows you met ${q._who}`, reached: "You reached this zone. The game log can't show if you took it",
          missed: `No sign of ${q.quest} in your game log. Go back to ${q.zone}`, open: `Not done yet. It's in ${q.zone}` }[st] || `${q.quest} in ${q.zone}`;
        const [cls, label] = STATUS[st] || (q.free ? ["free", "Free"] : ["pick", "Your pick"]);
        return `<div class="ov-buff ${has(q) ? "got" : ""} ${st}" style="--i:${k}" title="${esc(tip)}">
          <span class="ov-ico ${b?.cls || "other"}">${ico}</span>
          <span class="ov-buff-t"><b>${esc(q.pick || "Not picked yet")}</b><small>${esc(q.quest)} · ${esc(q.zone)}</small></span>
          <span class="ov-st ${cls}">${["done", "reached", "mine"].includes(st) ? TICK_SVG : ""}${label}</span>
          <button class="ov-got ${st === "mine" ? "on" : ""}" data-ov-got="${esc(ovQKey(q))}" title="${st === "mine" ? "Untick" : "Tick it when you got it"}">${TICK_SVG}</button></div>`;
      }).join("")}</div>`;
  }).join("");

  // ---- time per act
  const maxT = Math.max(1, ...Object.values(perAct));
  $("ov-time").innerHTML = Object.keys(perAct).length ? `<div class="ov-bars">${Object.keys(perAct).sort((a, b) => a - b).map((n) =>
    `<div class="ov-bar ${+n === S.game_act ? "cur" : ""}"><span class="ov-bar-l">Act ${n}</span>
      <span class="ov-bar-t"><i style="width:${Math.max(2, (perAct[n] / maxT) * 100)}%"></i></span><span class="ov-bar-v">${fmtMin(perAct[n])}</span></div>`).join("")}</div>`
    : `<p class="empty">No history yet. Play a bit and it fills in.</p>`;
}
// ---------- one act's zones in order, with the guide's steps and quest rewards pinned to their zone ----------
const OV_PIN = {
  gear: KIND_SVG.gear, level: KIND_SVG.level, ascendancy: KIND_SVG.ascendancy, tip: KIND_SVG.tip, quest: KIND_SVG.quest,
  gate: '<svg viewBox="0 0 20 20"><path d="M10 2l7 3v5c0 4-3 7-7 8-4-1-7-4-7-8V5z"/></svg>',
  buff: '<svg viewBox="0 0 20 20"><path d="M10 3l2 4.5 5 .5-3.8 3.3 1.2 4.9L10 13.6 5.6 16.2l1.2-4.9L3 8l5-.5z"/></svg>',
};
function drawOvRoute(acts) {
  const n = ovRouteAct(), a = actData(n);
  // act tabs, and the main story / full switch
  // each act tab shows how much of its route you've walked
  const seenAll = new Set(S.visited || []);
  $("ov-acts").innerHTML = acts.map((x) => {
    const zs = (actData(x.act).zones || []).filter((z) => !z.town);
    const pct = x.act < S.game_act ? 100 : zs.length ? Math.round(zs.filter((z) => seenAll.has(z.area_id)).length / zs.length * 100) : 0;
    return `<button data-ov-act="${x.act}" class="${x.act === n ? "on" : ""} ${x.act === S.game_act ? "cur" : ""} ${x.act < S.game_act ? "past" : ""}"
      title="${x.act === S.game_act ? "Your act" : x.act < S.game_act ? "Done" : ""}"><span class="ov-act-l">Act ${x.act}${x.level_range?.[0] != null ? `<small>${x.level_range[0]}${x.level_range[1] ? `-${x.level_range[1]}` : "+"}</small>` : ""}</span>
      <i class="ov-act-bar"><b style="width:${pct}%"></b></i></button>`;
  }).join("");
  $("ov-mode").querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.ovMode === ovMode));
  $("ov-route-title").textContent = `Act ${a.act} route`;
  if (!a.zones?.length) {
    $("ov-route").innerHTML = `<p class="empty">No zones for this act in the guide yet.</p>`;
    ["ov-route-pos", "ov-next", "ov-skipped"].forEach((id) => { $(id).innerHTML = ""; });
    return;
  }
  const visited = new Set(S.visited || []);
  // main story: side zones out, unless you're standing in one
  const skipped = ovMode === "main" ? a.zones.filter((z) => ovOptional[z.name] && z.area_id !== S.area_id) : [];
  const zones = a.zones.filter((z) => !skipped.includes(z));
  const hereIdx = zones.findIndex((z) => z.area_id === S.area_id);
  const pinsAt = {};
  const add = (zid, p) => zid && (pinsAt[zid] = pinsAt[zid] || []).push(p);
  (a.steps || []).forEach((st) => {
    if (st.trigger?.area_id) add(st.trigger.area_id, { title: st.short || st.text, cls: st.kind, art: st.kind === "gem" && st.gem ? skillArt(st.gem) : null, done: stepStatus(st.id) === "done" });
    if (st.before_zone) add(st.before_zone, { title: st.short || st.text, cls: "gate", done: stepStatus(st.id) === "done" });
  });
  const byName = Object.fromEntries(a.zones.map((z) => [z.name, z.area_id]));
  const rewards = (G.steps.quest_rewards || []).filter((q) => q.act === a.act);
  rewards.forEach((q) => add(byName[q.zone], { title: `${q.quest}: ${q.pick || "reward"}`, cls: "buff", done: visited.has(byName[q.zone]) }));
  // even rows: 14 zones on a card that fits 10 become two rows of 7, not 10 and 4
  const perRow = Math.max(4, Math.floor(($("ov-route").clientWidth || 1000) / 96));
  const cols = Math.ceil(zones.length / Math.ceil(zones.length / perRow));
  // the zones slide in one after another when you open an act, not on every refresh
  const enter = ovRouteShown !== `${a.act}|${ovMode}`;
  ovRouteShown = `${a.act}|${ovMode}`;
  $("ov-route").innerHTML = `<div class="ov-track ${enter ? "enter" : ""}" style="grid-template-columns:repeat(${cols},minmax(0,1fr))">${zones.map((z, i) => {
    const passed = visited.has(z.area_id) || (hereIdx >= 0 && i < hereIdx);
    const here = z.area_id === S.area_id;
    const pins = pinsAt[z.area_id] || [];
    const opt = ovOptional[z.name];
    return `<div class="tz ${passed ? "passed" : ""} ${here ? "here" : ""} ${z.town ? "town" : ""} ${opt ? "optional" : ""} ${opt?.worth ? "worth" : ""}" style="--i:${i}" ${opt ? `title="${esc((opt.worth ? "Optional, but worth it. " : "Optional. ") + opt.why)}"` : ""}>
      <div class="tz-pins">${pins.slice(0, 3).map((p) => `<span class="tpin ${p.cls} ${p.done ? "done" : ""}" title="${esc(p.title)}">${p.art ? `<img src="${icon(p.art)}" alt="">` : OV_PIN[p.cls] || OV_PIN.tip}</span>`).join("")}</div>
      <div class="tz-dot"></div>
      <div class="tz-name">${esc(z.name)}</div>
      <div class="tz-lvl">${z.town ? "town" : opt ? `${opt.worth ? "optional, worth it" : "optional"} · ${z.area_level ?? ""}` : z.area_level ?? ""}</div>
    </div>`;
  }).join("")}</div>`;
  const real = zones.filter((z) => !z.town), at = real.findIndex((z) => z.area_id === S.area_id);
  const seen = real.filter((z) => visited.has(z.area_id)).length;
  $("ov-route-pos").innerHTML = at >= 0 ? `Zone <b>${at + 1}</b> of ${real.length}` : `${seen} of ${real.length} zones visited`;
  // where to go next: the first zone after you that you haven't been to, and what's waiting there
  let next = null;
  if (a.act === S.game_act) {
    const after = zones.slice(Math.max(0, hereIdx + 1)).filter((z) => !z.town);
    next = after.find((z) => !visited.has(z.area_id)) || null;
  } else if (a.act > S.game_act) next = real[0];
  const np = next ? (pinsAt[next.area_id] || []).filter((p) => !p.done) : [];
  $("ov-next").innerHTML = next ? `<div class="ov-next">
    <span class="ov-next-go"><svg viewBox="0 0 20 20"><path d="M4 10h11M11 5l5 5-5 5"/></svg></span>
    <div class="ov-next-main"><span class="ov-next-k">${a.act === S.game_act ? "Next zone" : "Act starts in"}</span>
      <span class="ov-next-n"><b>${esc(next.name)}</b>${next.area_level ? `<span class="ov-next-lvl">area level ${next.area_level}</span>` : ""}</span></div>
    ${np.length ? `<div class="ov-next-do">${np.slice(0, 3).map((p) => `<span class="ov-chip ${p.cls}"><span class="tpin ${p.cls}">${p.art ? `<img src="${icon(p.art)}" alt="">` : OV_PIN[p.cls] || OV_PIN.tip}</span>${esc(p.title)}</span>`).join("")}</div>` : ""}</div>` : "";
  // what main story leaves out, so a reward isn't lost without you knowing
  const lost = skipped.map((z) => {
    const r = rewards.filter((q) => q.zone === z.name && q.pick).map((q) => q.pick);
    return `<b>${esc(z.name)}</b>${r.length ? ` (${esc(r.join(", "))})` : ""}`;
  });
  $("ov-skipped").innerHTML = lost.length ? `<p class="ov-skip">Main story skips ${lost.join(", ")}. Pick Full to see ${skipped.length === 1 ? "it" : "them"}.</p>` : "";
}
document.addEventListener("click", (e) => {
  const g = e.target.closest("[data-ov-got]");
  if (g) {
    const mine = ovGot(), k = g.dataset.ovGot;
    if (mine[k]) delete mine[k]; else mine[k] = true;
    localStorage.setItem(ovGotKey(), JSON.stringify(mine));
    drawOverview();
    return;
  }
  const m = e.target.closest("[data-ov-mode]");
  if (m) { ovMode = m.dataset.ovMode; localStorage.setItem("ovRouteMode", ovMode); drawOverview(); return; }
  const b = e.target.closest("[data-ov-act]");
  if (!b) return;
  ovAct = +b.dataset.ovAct === campAct() ? null : +b.dataset.ovAct;
  drawOverview();
});
const TICK_SVG = '<svg viewBox="0 0 16 16"><path d="M3 8.5l3 3 7-7"/></svg>';
PAGES.push(drawOverview);
window.addEventListener("resize", () => { if (document.querySelector("#page-overview.active")) { ovKey = ""; drawOverview(); } });
loadOvHistory();
setInterval(loadOvHistory, 60 * 1000);
