// ---------- NEXT STEPS ----------
// Your build's road from where you are to the endgame, act by act.
// "Right now" comes from the live advisor; the road comes from /api/roadmap.
$("page-steps").innerHTML = `
  <div class="page-head"><h1>Next steps</h1><span class="ns-where" id="ns-where"></span></div>
  <section class="ns-now" id="ns-now"></section>
  <section class="card ns-pace" id="ns-pace"></section>
  <section class="card ns-road">
    <div class="card-head"><h2>Your road to the endgame</h2><span class="hint">Every change to your build, in the order you meet it</span></div>
    <div id="ns-road"></div>
  </section>
  <section class="card ns-end" id="ns-end"></section>`;

let RM = null, nsKey = "", nsOpen = JSON.parse(localStorage.getItem("nsOpen") || "{}"), nsShowDone = {};
let nsView = localStorage.getItem("nsView") || "kind";
// the groups in the "By kind" view, in this order
const NS_GROUPS = [
  { key: "gem", title: "Skill gems", kinds: ["gem"], ico: '<svg viewBox="0 0 20 20"><path d="M10 2l7 4v8l-7 4-7-4V6z"/></svg>' },
  { key: "support", title: "Supports", kinds: ["support"], ico: '<svg viewBox="0 0 20 20"><circle cx="10" cy="10" r="6"/></svg>' },
  { key: "passive", title: "Passive points", kinds: ["passive"], ico: '<svg viewBox="0 0 20 20"><circle cx="10" cy="4" r="2"/><circle cx="4" cy="15" r="2"/><circle cx="16" cy="15" r="2"/><path d="M10 6v4l-5 4m5-4l5 4"/></svg>' },
  { key: "step", title: "Guide steps", kinds: ["step", "quest"], ico: '<svg viewBox="0 0 20 20"><path d="M4 10l4 4 8-8"/></svg>' },
];
const NS_SVG = {
  gear: KIND_SVG.gear, level: KIND_SVG.level, tip: KIND_SVG.tip, quest: KIND_SVG.quest, ascendancy: KIND_SVG.ascendancy,
  drop: '<svg viewBox="0 0 20 20"><path d="M5 10h10"/></svg>',
};
const NS_LABEL = { step: "Guide step", gem: "Skill", support: "Support", passive: "Passive", quest: "Quest reward" };

async function drawSteps() {
  if (!$("ns-road")) return;
  const key = [S.level, S.act, S.owned?.updated_at, JSON.stringify((S.act_steps || []).map((x) => x.status)), G?.folder].join("|");
  drawNow();
  if (key === nsKey && RM) return;
  nsKey = key;
  try { RM = await (await fetch("/api/roadmap")).json(); } catch { return; }
  if (RM.error) { $("ns-road").innerHTML = `<p class="error">${esc(RM.error)}</p>`; return; }
  $("ns-where").innerHTML = `Level <b>${esc(S.level ?? "?")}</b> · Act <b>${esc(RM.act)}</b>`;
  drawRoad2();
  drawEnd();
  drawPace();
}
PAGES.push(drawSteps);

// the top: what the advisor says to do this minute, up to 3 cards
function drawNow() {
  const acts = (S.actions || []).slice(0, 3);
  const live = S.live && S.live.read_at;
  if (!acts.length) { $("ns-now").innerHTML = ""; return; }
  $("ns-now").innerHTML = `<div class="ns-now-head"><h2>Right now</h2><span class="do-src ${live ? "on" : ""}">${live ? "Live from the game" : "From your last sync"}</span></div>
    <div class="ns-now-grid">${acts.map((a, i) => `<div class="ns-nc ${i === 0 ? "first" : ""} ${a.unsure ? "unsure" : ""}">
      <span class="ns-nc-art">${typeof actionArt === "function" ? actionArt(a) : ""}</span>
      <div class="ns-nc-body"><b>${esc(a.title)}</b><span>${esc(a.detail || "")}</span></div>
      ${typeof actionButton === "function" ? actionButton(a, false) : ""}</div>`).join("")}</div>`;
}

function entryArt(e) {
  if (e.kind === "passive") return `<span class="ns-art round">${img(e.icon, e.title)}</span>`;
  if (e.kind === "support") return `<span class="ns-art pairbox">${pairArt(e.skill, e.support)}</span>`;
  if (e.kind === "gem") return `<span class="ns-art ${e.drop ? "drop" : ""}">${img(skillArt(e.skill) || gemArt(e.skill), e.skill, "gemph")}</span>`;
  if (e.kind === "step" && e.gem) return `<span class="ns-art">${img(gemArt(e.gem) || skillArt(e.gem), e.gem, "gemph")}</span>`;
  if (e.kind === "quest") return `<span class="ns-art svg">${NS_SVG.quest}</span>`;
  return `<span class="ns-art svg">${NS_SVG[e.sub] || NS_SVG.tip}</span>`;
}

function entryRow(e, byKind) {
  const sub = [byKind ? (e.level ? `Lv ${e.level}` : null) : NS_LABEL[e.kind], e.zone, e.kind === "passive" && e.points ? `guide point ${e.points}` : null].filter(Boolean).join(" · ");
  const check = e.kind === "step" && !e.auto
    ? `<button class="gd-check ${e.status === "done" ? "on" : ""}" data-step="${esc(e.id)}" data-done="${e.status !== "done"}" title="${e.status === "done" ? "Mark not done" : "Mark done"}"></button>`
    : `<span class="gd-check auto ${e.status === "done" ? "on" : ""}" title="${e.status === "done" ? "Done. The helper saw it" : "The helper ticks this when it sees it"}"></span>`;
  const href = { support: "#skills", gem: "#skills", passive: "#tree" }[e.kind] || (e.sub === "gear" ? "#gear" : "");
  return `<li class="ns-e ${e.status} ${e.drop ? "drop" : ""}" ${e.kind === "passive" && e.stats ? `title="${esc(e.stats.join("\n"))}"` : ""}>
    ${check}${entryArt(e)}
    <span class="ns-e-txt"><b>${esc(e.title)}</b><span>${esc(sub)}</span></span>
    ${e.status === "now" ? `<span class="ns-now-tag">Now</span>` : ""}
    ${href && e.status !== "done" ? `<a class="ns-go" href="${href}" title="Open">&rsaquo;</a>` : ""}</li>`;
}

function drawRoad2() {
  const lvl = S.level || 1;
  $("ns-road").innerHTML = `<div class="ns-acts">${RM.acts.map((a) => {
    const open = nsOpen[a.act] ?? (a.state === "current" || (a.state === "later" && a.act === RM.act + 1));
    const lv = a.levels[1] ? `Level ${a.levels[0]}-${a.levels[1]}` : `Level ${a.levels[0]}+`;
    const f = a.total ? a.done / a.total : 0;
    const head = `<button class="ns-ah" data-ns-act="${a.act}">
      <span class="ns-dot ${a.state}"></span>
      <span class="ns-ah-title"><b>Act ${a.act}</b><span>${esc(lv)}</span></span>
      ${a.state === "current" ? `<span class="gd-here">You are here</span>` : a.state === "past" ? `<span class="gd-done">Done</span>` : "<span></span>"}
      <span class="ns-ah-prog">${a.empty ? "Not written yet" : `${a.done}/${a.total}`}</span>
      ${a.empty ? "<span></span>" : `<span class="bp-track"><i style="width:${Math.round(f * 100)}%" class="${f >= 1 ? "full" : ""}"></i></span>`}
      <span class="ns-chev ${open ? "open" : ""}">&rsaquo;</span></button>`;
    if (!open || a.empty) return `<div class="ns-act ${a.state}">${head}</div>`;

    const done = a.entries.filter((e) => e.status === "done");
    const showDone = nsShowDone[a.act];
    const list = a.entries.filter((e) => showDone || e.status !== "done");
    const bar = `<div class="ns-bar">
        <div class="ns-view"><button class="${nsView === "kind" ? "on" : ""}" data-ns-view="kind">By kind</button><button class="${nsView === "level" ? "on" : ""}" data-ns-view="level">By level</button></div>
        ${done.length ? `<button class="ns-toggle" data-ns-done="${a.act}">${showDone ? "Hide" : "Show"} ${done.length} done</button>` : ""}</div>`;
    if (nsView === "kind") {
      const groups = NS_GROUPS.map((g) => {
        const all = a.entries.filter((e) => g.kinds.includes(e.kind));
        if (!all.length) return "";
        const rows = all.filter((e) => showDone || e.status !== "done");
        const gd = all.filter((e) => e.status === "done").length;
        return `<div class="ns-grp ${g.key} ${gd === all.length ? "full" : ""}">
          <div class="ns-grp-h"><span class="ns-grp-ico">${g.ico}</span><b>${g.title}</b><span>${gd}/${all.length}</span></div>
          ${rows.length ? `<ol class="ns-list">${rows.map((e) => entryRow(e, true)).join("")}</ol>` : `<p class="ns-grp-done">All done</p>`}</div>`;
      }).join("");
      return `<div class="ns-act ${a.state} open">${head}<div class="ns-body">${bar}<div class="ns-grps">${groups}</div></div></div>`;
    }
    // group by level, with a "you are here" line in the current act
    let html = "", lastLv = null, hereDone = a.state !== "current";
    for (const e of list) {
      if (!hereDone && (e.level || 0) > lvl) {
        html += `<li class="ns-here"><span>You are here · level ${esc(lvl)}</span></li>`;
        hereDone = true;
      }
      if (e.level !== lastLv) { html += `<li class="ns-lv"><span>Lv ${esc(e.level ?? "?")}</span></li>`; lastLv = e.level; }
      html += entryRow(e);
    }
    if (!hereDone) html += `<li class="ns-here"><span>You are here · level ${esc(lvl)}</span></li>`;
    return `<div class="ns-act ${a.state} open">${head}
      <div class="ns-body">${bar}
        <ol class="ns-list">${html}</ol>
      </div></div>`;
  }).join("")}</div>`;
}

function drawEnd() {
  const e = RM.endgame;
  const ask = `I'm playing the ${G?.steps?.guide?.name || "build guide"} in Path of Exile 2. The guide doesn't cover the endgame yet. Based on my live build (use poe2_status, poe2_live_build and poe2_next_steps), what should I plan for the endgame: final skills and supports, gear stats, and which ascendancy nodes after Prospero's Blade?`;
  $("ns-end").innerHTML = `
    <div class="card-head"><h2>Endgame</h2>${e.covered ? "" : `<span class="tag warn">The guide doesn't cover it yet</span>`}</div>
    <div class="ns-end-grid">
      <div>
        <div class="bp-sub">Your last setup in the guide${e.setup_act ? ` (act ${e.setup_act})` : ""}</div>
        <div class="ns-setup">${e.setup.map((g) => `<div class="ns-sk">
          <span class="ms-hex">${img(skillArt(g.skill), g.skill, "gemph")}</span>
          <div><b>${esc(g.skill)}</b><div class="bp-sups">${g.supports.map((x) => `<span class="bp-sup have">${img(supportArt(x), x, "gemph")}<i>${esc(x)}</i></span>`).join("") || `<span class="hint">No supports</span>`}</div></div></div>`).join("")}</div>
      </div>
      <div class="ns-end-side">
        ${e.dagger ? `<div class="bp-sub">Last dagger</div><div class="ns-fact"><span class="ns-art svg">${NS_SVG.gear}</span><div><b>${esc(e.dagger.base)}</b><span>from level ${esc(e.dagger.level)}</span></div></div>` : ""}
        <div class="bp-sub">Ascendancy</div>
        <div class="ns-fact"><span class="ns-art svg">${NS_SVG.ascendancy}</span><div><b>${esc(e.ascendancy_order.join(", ") || "Not picked")}</b><span>${e.ascendancy_options.length ? `Then one of: ${esc(e.ascendancy_options.join(", "))}` : ""}</span></div></div>
        ${e.covered ? "" : `<p class="tp-note muted">${esc(e.note)}</p>
          <button class="ask-btn" data-ask="${esc(ask)}" title="Copies a question for Claude. The helper's MCP server lets Claude read your live build."><svg viewBox="0 0 20 20"><path d="M4 5h12v8H9l-4 3v-3H4z"/></svg>Ask Claude for an endgame plan</button>`}
      </div>
    </div>`;
}

document.addEventListener("click", (ev) => {
  const h = ev.target.closest("[data-ns-act]");
  if (h) {
    const n = +h.dataset.nsAct, a = RM.acts.find((x) => x.act === n);
    const was = nsOpen[n] ?? (a.state === "current" || (a.state === "later" && n === RM.act + 1));
    nsOpen[n] = !was;
    localStorage.setItem("nsOpen", JSON.stringify(nsOpen));
    drawRoad2();
    return;
  }
  const v = ev.target.closest("[data-ns-view]");
  if (v) { nsView = v.dataset.nsView; localStorage.setItem("nsView", nsView); drawRoad2(); return; }
  const t = ev.target.closest("[data-ns-done]");
  if (t) { nsShowDone[t.dataset.nsDone] = !nsShowDone[t.dataset.nsDone]; drawRoad2(); }
});

// ---------- your pace: level over play time, against the area level ----------
let PACE = null, paceAt = 0;
async function drawPace() {
  const box = $("ns-pace");
  if (!box || !box.clientWidth) return;
  if (!PACE || Date.now() - paceAt > 20000) {
    try { PACE = await (await fetch("/api/history")).json(); paceAt = Date.now(); } catch { return; }
  }
  const pts = PACE.points || [];
  if (pts.length < 2) { box.innerHTML = `<div class="card-head"><h2>Your pace</h2></div><p class="empty">Level up a few times and your pace shows up here.</p>`; return; }
  const W = Math.max(320, box.clientWidth - 40), H = 210, L = 34, R = 74, T = 22, B = 26;
  const end = pts[pts.length - 1].min, xMax = Math.max(end, 1);
  const zone = pts.filter((p) => p.kind === "area" && p.act != null && !/town/i.test(p.area_id));
  const yMax = Math.max(...pts.map((p) => p.level), ...zone.map((p) => p.area_level)) + 2;
  const x = (m) => L + (m / xMax) * (W - L - R), y = (v) => T + (1 - v / yMax) * (H - T - B);
  // step lines: hold the last value until the next point
  const steps = (arr, val) => arr.map((p, i) => `${i ? "H" : "M"}${x(p.min).toFixed(1)} ${i ? "V" : ""}${y(val(p)).toFixed(1)}`).join(" ").replace(/M([\d.]+) ([\d.]+)/, "M$1 $2") + ` H${x(end).toFixed(1)}`;
  const lvPts = pts.filter((p, i) => i === 0 || p.level !== pts[i - 1].level);
  // act spans and the guide's level range for each
  const spans = [];
  for (const p of zone) {
    const last = spans[spans.length - 1];
    if (last && last.act === p.act) last.to = p.min; else { if (last) last.to = p.min; spans.push({ act: p.act, from: p.min, to: p.min }); }
  }
  if (spans.length) spans[spans.length - 1].to = end;
  const band = spans.map((sp) => {
    const g = (PACE.acts || []).find((a) => a.act === sp.act), [lo, hi] = g?.levels || [];
    if (lo == null) return "";
    const top = y(Math.min(hi ?? yMax, yMax)), bot = y(lo);
    return `<rect class="pc-band" x="${x(sp.from)}" y="${top}" width="${Math.max(2, x(sp.to) - x(sp.from))}" height="${bot - top}"/>
      <text class="pc-act" x="${x(sp.from) + 6}" y="${T - 8}">Act ${sp.act} · guide level ${lo}-${hi ?? "+"}</text>
      <line class="pc-sep" x1="${x(sp.from)}" x2="${x(sp.from)}" y1="${T - 4}" y2="${H - B}"/>`;
  }).join("");
  const ticks = [];
  for (let v = 0; v <= yMax; v += yMax > 30 ? 10 : 5) ticks.push(v);
  const step = xMax > 600 ? 120 : xMax > 240 ? 60 : 30, xt = [];
  for (let m = 0; m <= xMax; m += step) xt.push(m);
  const hm = (m) => m >= 60 ? `${Math.floor(m / 60)}h${m % 60 ? " " + Math.round(m % 60) + "m" : ""}` : `${Math.round(m)}m`;
  const last = pts[pts.length - 1], lastZone = zone[zone.length - 1];
  const gap = lastZone ? last.level - lastZone.area_level : null;
  box.innerHTML = `<div class="card-head"><h2>Your pace</h2><span class="hint">Play time, breaks over 15 minutes left out</span></div>
    <div class="pc-stats"><div><b>${hm(end)}</b><span>played</span></div><div><b>${last.level}</b><span>level</span></div>
      ${gap != null ? `<div class="${gap <= -3 ? "bad" : gap < 0 ? "warn" : "good"}"><b>${gap > 0 ? "+" : ""}${gap}</b><span>vs the area</span></div>` : ""}
      <div><b>${lvPts.length > 1 ? hm((last.min - lvPts[0].min) / Math.max(1, lvPts.length - 1)) : "-"}</b><span>per level</span></div></div>
    <div class="pc-wrap"><svg class="pc" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">
      ${ticks.map((v) => `<line class="pc-grid" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="pc-tick" x="${L - 8}" y="${y(v) + 4}">${v}</text>`).join("")}
      ${xt.map((m) => `<text class="pc-tick x" x="${x(m)}" y="${H - 6}">${hm(m)}</text>`).join("")}
      ${band}
      ${zone.length ? `<path class="pc-area" d="${steps(zone, (p) => p.area_level)}"/>` : ""}
      <path class="pc-you" d="${steps(lvPts, (p) => p.level)}"/>
      ${lvPts.map((p) => `<circle class="pc-dot" cx="${x(p.min)}" cy="${y(p.level)}" r="3"/>`).join("")}
      ${lastZone ? `<text class="pc-end area" x="${x(end) + 8}" y="${y(lastZone.area_level) + 4}">Area ${lastZone.area_level}</text>` : ""}
      <text class="pc-end you" x="${x(end) + 8}" y="${y(last.level) + 4}">You ${last.level}</text>
      <line class="pc-cross" id="pc-cross" y1="${T}" y2="${H - B}" x1="0" x2="0"/>
      <rect class="pc-hit" x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}"/>
    </svg><div class="pc-tip" id="pc-tip"></div></div>`;
  const svg = box.querySelector(".pc"), tip = $("pc-tip"), cross = $("pc-cross");
  svg.querySelector(".pc-hit").addEventListener("mousemove", (ev) => {
    const r = svg.getBoundingClientRect(), m = ((ev.clientX - r.left - L) / (W - L - R)) * xMax;
    let p = pts[0];
    for (const q of pts) if (q.min <= m) p = q;
    const z = [...zone].reverse().find((q) => q.min <= m);
    cross.setAttribute("x1", ev.clientX - r.left); cross.setAttribute("x2", ev.clientX - r.left); cross.style.opacity = 1;
    tip.innerHTML = `<b>${hm(m)} in</b><span>Level ${p.level}</span>${z ? `<span>${esc(zoneName(z.area_id))} · area ${z.area_level}</span>` : ""}<i>${esc(p.at)}</i>`;
    tip.style.left = Math.min(ev.clientX - r.left + 14, W - 170) + "px"; tip.style.opacity = 1;
  });
  svg.querySelector(".pc-hit").addEventListener("mouseleave", () => { tip.style.opacity = 0; cross.style.opacity = 0; });
}
// redraw when the card's width changes: window resizes, and the page opening (it has no width while hidden)
new ResizeObserver((es) => {
  const w = Math.round(es[0].contentRect.width);
  if (w === drawPace.w) return;  // height changes from our own redraw don't count
  drawPace.w = w; clearTimeout(drawPace.t); drawPace.t = setTimeout(drawPace, 120);
}).observe($("ns-pace"));
