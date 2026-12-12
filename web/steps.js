// ---------- NEXT STEPS ----------
// Your build's road from where you are to the endgame, act by act.
// "Right now" comes from the live advisor; the road comes from /api/roadmap.
$("page-steps").innerHTML = `
  <div class="page-head"><h1>Next steps</h1><span class="ns-where" id="ns-where"></span></div>
  <section class="ns-now" id="ns-now"></section>
  <section class="card ns-road">
    <div class="card-head"><h2>Your road to the endgame</h2><span class="hint">Every change to your build, in the order you meet it</span></div>
    <div id="ns-road"></div>
  </section>
  <section class="card ns-end" id="ns-end"></section>`;

let RM = null, nsKey = "", nsOpen = JSON.parse(localStorage.getItem("nsOpen") || "{}"), nsShowDone = {};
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

function entryRow(e) {
  const sub = [NS_LABEL[e.kind], e.zone, e.kind === "passive" && e.points ? `guide point ${e.points}` : null].filter(Boolean).join(" · ");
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
      <div class="ns-body">
        ${done.length ? `<button class="ns-toggle" data-ns-done="${a.act}">${showDone ? "Hide" : "Show"} ${done.length} done</button>` : ""}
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
  const t = ev.target.closest("[data-ns-done]");
  if (t) { nsShowDone[t.dataset.nsDone] = !nsShowDone[t.dataset.nsDone]; drawRoad2(); }
});
