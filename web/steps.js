// ---------- pace and endgame ----------
// Two cards that used to live on the Next steps page: "Your pace" on the Now page
// (level over play time) and "Endgame" on the Guide page. Both mount into
// containers those pages' markup provides: #ns-pace and #ns-end.

const NS_SVG = {
  gear: KIND_SVG.gear, ascendancy: KIND_SVG.ascendancy,
};
let RM = null, nsKey = "";
async function drawSteps() {
  drawPace();
  if (!$("ns-end")) return;
  const key = [S.level, S.act, S.owned?.updated_at, G?.folder].join("|");
  if (key === nsKey && RM) return;
  nsKey = key;
  try { RM = await (await fetch("/api/roadmap")).json(); } catch { return; }
  if (!RM.error) drawEnd();
}
PAGES.push(drawSteps);

function drawEnd() {
  const e = RM.endgame;
  const ask = `I'm playing the ${G?.steps?.guide?.name || "build guide"} in Path of Exile 2. The guide doesn't cover the endgame yet. Based on my live build (use poe2_status, poe2_live_build and poe2_next_steps), what should I plan for the endgame: final skills and supports, gear stats, and which ascendancy nodes${e.ascendancy_order.length ? ` after ${e.ascendancy_order.at(-1)}` : ""}?`;
  $("ns-end").innerHTML = `
    <div class="card-head"><h2>Endgame</h2>${e.covered ? "" : `<span class="tag warn">The guide doesn't cover it yet</span>`}</div>
    <div class="ns-end-grid">
      <div>
        <div class="bp-sub">${e.title ? `The guide's endgame setup (${esc(e.title)})` : `Your last setup in the guide${e.setup_act ? ` (act ${e.setup_act})` : ""}`}</div>
        <div class="ns-setup">${e.setup.map((g) => `<div class="ns-sk">
          ${hexGem(g.skill, null, "ms")}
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
  // each act is labelled once, short when its stretch is narrow, so going back to an old town doesn't stack labels
  const labelled = new Set();
  let labelEnd = -Infinity;
  const band = spans.map((sp) => {
    const g = (PACE.acts || []).find((a) => a.act === sp.act), [lo, hi] = g?.levels || [];
    if (lo == null) return "";
    const top = y(Math.min(hi ?? yMax, yMax)), bot = y(lo);
    const wpx = x(sp.to) - x(sp.from), x0 = x(sp.from) + 6;
    const full = `Act ${sp.act} · guide level ${lo}-${hi ?? "+"}`, short = `Act ${sp.act}`;
    const text = labelled.has(sp.act) || x0 < labelEnd ? "" : wpx >= full.length * 6 ? full : wpx >= short.length * 6 + 6 ? short : "";
    if (text) { labelled.add(sp.act); labelEnd = x0 + text.length * 6 + 8; }
    return `<rect class="pc-band" x="${x(sp.from)}" y="${top}" width="${Math.max(2, wpx)}" height="${bot - top}"/>
      ${text ? `<text class="pc-act" x="${x0}" y="${T - 8}">${text}</text>` : ""}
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
