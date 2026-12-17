// ---------- GUIDE ----------
// The guide at a glance: where you are, each act's steps and notes, the ascendancy and quest picks.
$("page-guide").innerHTML = `
  <div class="guide-hero" id="guide-hero"></div>
  <div class="gd-rule" id="gd-rule"></div>
  <div class="card gd-road">
    <div class="card-head"><h2>Your road through the guide</h2><span class="hint">Click an act to see its steps and notes</span></div>
    <div class="gd-acts" id="gd-acts"></div>
    <div class="gd-act" id="gd-act"></div>
  </div>
  <div class="card gd-about" id="gd-about"></div>
  <div class="gd-grid">
    <div class="card"><div class="card-head"><h2>Ascendancy</h2><span id="asc-info"></span></div><div id="ascendancy"></div></div>
    <div class="card"><div class="card-head"><h2>Quest rewards</h2><span id="quest-info"></span></div><div class="quests" id="quests"></div></div>
  </div>
  <section class="card ns-end" id="ns-end"></section>`;

let gdAct = null, gdSteps = {}, gdKey = "", gdTab = "steps";
const actLevels = (a) => {
  const [lo, hi] = Array.isArray(a.level_range) ? a.level_range : [];
  if (lo == null) return "";
  return hi == null ? `Level ${lo}+` : `Level ${lo}-${hi}`;
};
const cleanNotes = (notes) => (notes || []).map((x) => String(x).trim()).filter((x) => x && !/^\(.*\)$/.test(x) && !/^Entering ACT/i.test(x));

async function drawGuide() {
  const g = G.steps.guide;
  const A = await (await fetch("/api/ascendancy")).json();
  const acts = G.steps.acts.length;
  $("guide-hero").innerHTML = `
    <div class="gh-banner" style="${A.banner ? `background-image:linear-gradient(90deg, rgba(12,13,16,.95) 25%, rgba(12,13,16,.3) 65%, rgba(12,13,16,0)), url('${icon(A.banner)}')` : ""}">
      <div class="gh-text">
        <div class="gh-tags"><span class="role">${esc(g.class)}</span><span class="role">${esc(g.ascendancy)}</span>${infoBtn(g.status_note, "About this guide")}</div>
        <div class="gh-name">${esc(g.name)}</div>
        <div class="gh-by">by ${esc(g.author || "?")}${g.guide_updated_at ? ` · updated ${esc(fmt(g.guide_updated_at))}` : ""}</div>
        <div class="gh-stats" id="gh-stats"></div>
        <div class="gh-actions">
          ${g.url ? `<a class="btn primary" href="${esc(g.url)}" target="_blank" rel="noopener">Open the guide</a>` : ""}
          <button class="btn" data-update-guide="${esc(G.folder)}">Check for update</button>
          ${g.loot_filter ? `<a class="btn" href="${esc(g.loot_filter)}" target="_blank" rel="noopener" title="The author's item filter on pathofexile.com">Loot filter</a>` : ""}
          <a class="btn" href="#guides">All guides</a><span class="gu-status" data-status-for="${esc(G.folder)}"></span>
        </div>
      </div>
    </div>`;
  $("gd-rule").innerHTML = G.steps.golden_rule ? `<span class="gd-rule-ico">${KIND_SVG.ascendancy}</span><div><span>The guide's golden rule</span><b>${esc(G.steps.golden_rule)}</b></div>` : "";
  $("gd-rule").style.display = G.steps.golden_rule ? "" : "none";

  // ascendancy: the guide's pick order first, then the author's options, then the rest
  $("asc-info").innerHTML = infoBtn(A.note, "Ascendancy");
  const picks = A.nodes.filter((n) => n.pick).sort((a, b) => a.pick - b.pick);
  const cands = A.nodes.filter((n) => !n.pick && n.candidate), others = A.nodes.filter((n) => !n.pick && !n.candidate);
  const asc = (n, cls) => `<div class="ac ${cls} ${n.taken ? "taken" : ""}" title="${esc(n.stats.join("\n"))}">
      <span class="ac-ico">${n.pick && typeof SK_RUNES !== "undefined" ? `<span class="sk-halo" aria-hidden="true"></span><span class="sk-runes" aria-hidden="true">${SK_RUNES}</span>` : ""}${img(n.icon, n.name)}${n.pick ? `<span class="ac-n">${n.pick}</span>` : ""}</span>
      <span class="ac-name">${esc(n.name)}</span>
      <span class="ac-tag">${n.taken ? "taken" : n.pick ? "pick " + n.pick : n.candidate ? "option" : ""}</span>
      ${infoBtn([n.why, n.stats.join(" ")].filter(Boolean).join(" "), n.name)}</div>`;
  $("ascendancy").innerHTML = A.nodes.length ? `
    ${picks.length ? `<div class="gd-asc-picks">${picks.map((n) => `<div class="gd-asc-pick">${asc(n, "pick")}<div>${n.why ? `<p class="gd-asc-why">${esc(n.why)}</p>` : ""}<ul class="gd-asc-stats">${n.stats.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div></div>`).join("")}</div>` : ""}
    ${cands.length ? `<div class="bp-sub">The author's options, not decided yet</div><div class="asc-grid">${cands.map((n) => asc(n, "cand")).join("")}</div>` : ""}
    ${others.length ? `<details class="more"><summary>The other ${others.length} nodes</summary><div class="asc-grid">${others.map((n) => asc(n, "")).join("")}</div></details>` : ""}`
    : '<p class="empty">No ascendancy data.</p>';

  $("quest-info").innerHTML = infoBtn("Every campaign quest reward in the guide. Gold rows are choices, with the guide's pick. Free rows have no choice, but don't skip them: they give passive points, spirit or resistances.");
  const qs = A.quest_rewards || [];
  const row = (q) => `<div class="qr ${q.act < S.game_act ? "past" : q.act === S.game_act ? "cur" : ""} ${q.free ? "free" : "choice"}"><span class="qr-act">A${q.act}</span>
      <span class="qr-name"><span>${esc(q.quest)}<span class="hint"> · ${esc(q.zone)}</span></span>
      <span class="qr-pick ${q.pick ? "" : "none"} ${q.free ? "free" : ""}" title="${q.free ? "No choice here, everyone gets this. Don't skip the quest" : "The guide's pick"}">${q.free ? "<i>Free</i>" : "<i>Pick</i>"}${esc(q.pick || "Not picked yet")}</span></span></div>`;
  // rewards from acts you finished are folded away; the rest stay in view
  const done = qs.filter((q) => q.act < S.game_act), open = qs.filter((q) => q.act >= S.game_act);
  $("quests").innerHTML = qs.length ? open.map(row).join("")
    + (done.length ? `<details class="pl-why qr-done"><summary>${done.length} from acts you finished</summary>${done.map(row).join("")}</details>` : "")
    + (qs.every((q) => !q.pick) ? `<p class="hint gd-q-note">The author hasn't picked any rewards yet. The helper shows them here after a guide update.</p>` : "")
    : '<p class="empty">None in the guide.</p>';
  drawAbout();
  gdKey = "";
  drawRoad();
}

// strengths, weaknesses and how the class works, from the guide's overview
function drawAbout() {
  const a = G.steps.about || {};
  const has = a.strengths?.length || a.weaknesses?.length || a.basics?.length;
  $("gd-about").style.display = has ? "" : "none";
  if (!has) return;
  const basic = (t) => { const i = t.indexOf(":"); return i > 0 && i < 40 ? `<li><b>${esc(t.slice(0, i))}</b>${esc(t.slice(i + 1))}</li>` : `<li>${esc(t)}</li>`; };
  $("gd-about").innerHTML = `<div class="card-head"><h2>About this build</h2></div>
    <div class="gd-sw">
      ${a.strengths?.length ? `<div><div class="bp-sub">Good at</div><div class="gd-chips good">${a.strengths.map((x) => `<span>${esc(x)}</span>`).join("")}</div></div>` : ""}
      ${a.weaknesses?.length ? `<div><div class="bp-sub">Hard parts</div><div class="gd-chips bad">${a.weaknesses.map((x) => `<span>${esc(x)}</span>`).join("")}</div></div>` : ""}
    </div>
    ${a.basics?.length ? `<details class="pl-why gd-basics"><summary>How the class works. Read this once</summary><ul class="gd-basic-list">${a.basics.map(basic).join("")}</ul></details>` : ""}
    ${a.uniques?.length ? `<details class="pl-why"><summary>Uniques worth buying for the campaign</summary>${tipList(a.uniques)}</details>` : ""}
    ${a.tips?.length ? `<details class="pl-why"><summary>General tips</summary>${tipList(a.tips)}</details>` : ""}`;
}

// the act cards and the open act's steps; redrawn when your progress changes
async function drawRoad() {
  if (!G || !$("gd-acts")) return;
  const key = [S.game_act, S.act, G.folder, JSON.stringify((S.act_steps || []).map((x) => x.status)), S.level, gdAct].join("|");
  if (key === gdKey) return;
  gdKey = key;
  try { gdSteps = await (await fetch("/api/act-steps")).json(); } catch { /* keep the last */ }
  const open = gdAct ?? campAct();
  const total = G.steps.acts.length;
  const doneActs = G.steps.acts.filter((a) => a.act < S.game_act).length;
  const cur = gdSteps[String(S.game_act)] || [];
  $("gh-stats").innerHTML = `<span><b>Act ${S.game_act}</b> of ${total}</span><span><b>${cur.filter((x) => x.status === "done").length}/${cur.filter((x) => x.status !== "other").length}</b> steps this act</span><span><b>Level ${S.level ?? "?"}</b></span>`;

  $("gd-acts").innerHTML = G.steps.acts.map((a) => {
    const st = gdSteps[String(a.act)] || [];
    const done = st.filter((x) => x.status === "done").length;
    const empty = !a.steps.length && !a.gems.length;
    const state = a.act < S.game_act ? "past" : a.act === S.game_act ? "cur" : "later";
    const f = st.length ? done / st.length : a.act < S.game_act ? 1 : 0;
    return `<button class="gd-ac ${state} ${a.act === open ? "open" : ""} ${empty ? "empty" : ""}" data-gd-act="${a.act}">
      <span class="gd-ac-top"><b>Act ${a.act}</b>${state === "cur" ? `<span class="gd-here">You are here</span>` : state === "past" ? `<span class="gd-done">Done</span>` : ""}</span>
      <span class="gd-ac-lv">${esc(actLevels(a))}</span>
      <span class="bp-track"><i style="width:${Math.round(f * 100)}%" class="${f >= 1 ? "full" : ""}"></i></span>
      <span class="gd-ac-meta">${empty ? "Not written yet" : `${st.length} step${st.length === 1 ? "" : "s"} · ${a.gems.length} skills`}</span>
    </button>`;
  }).join("");
  drawActDetail(open);
}
PAGES.push(drawRoad);

function drawActDetail(n) {
  const a = actData(n);
  // a step in a later act isn't "now" yet, even when it has no trigger of its own
  const st = (gdSteps[String(n)] || []).map((x) => (n > (S.game_act || 1) && x.status === "now" ? { ...x, status: "later" } : x));
  const notes = cleanNotes(a.notes);
  if (!a.steps.length && !a.gems.length) {
    $("gd-act").innerHTML = `<div class="gd-empty">${esc(a.title)}: the author hasn't written this act yet.${notes.length ? ` <br>${notes.map(esc).join("<br>")}` : ""}</div>`;
    return;
  }
  const tp = (G.tree?.acts || []).find((x) => x.act === n);
  const sec = actSec(n) || {}, rot = rotationFor(n);
  // the author lists only the new notables in later acts, so the reasons add up from act 1
  const tree = { nodes: [], ascendancy: (secUpTo(n, (s) => s.tree?.ascendancy) || []), tips: sec.tree?.tips || [] };
  G.steps.acts.filter((x) => x.act <= n && x.sections && !x.sections.draft).forEach((x) => (x.sections.tree?.nodes || []).forEach((r) => {
    if (!tree.nodes.some((y) => y.name === r.name)) tree.nodes.push({ ...r, isNew: x.act === n && n > 1 });
  }));
  const tabs = [
    ["steps", "Steps", true],
    ["arrive", "When you get here", sec.entering?.length],
    ["fight", "How to fight", !!rot],
    ["level", "Level up", levelOrderFor(n).length || currencyFor(n).length],
    ["gear", "Gear focus", gearFocusFor(n).length],
    ["tree", "Tree and ascendancy", tree.nodes?.length || tree.ascendancy?.length || tree.tips?.length],
  ].filter((t) => t[2]);
  if (!tabs.some((t) => t[0] === gdTab)) gdTab = "steps";
  const reason = (r) => `<li><b>${esc(r.name)}</b><span>${esc(r.why)}</span>${r.alt ? `<i class="gd-alt">Option</i>` : ""}${r.isNew ? `<i class="gd-alt">New in act ${n}</i>` : ""}</li>`;
  const body = {
    steps: () => `<div class="gd-act-grid">
      <div>
        <ol class="gd-steps">${st.map((x) => `<li class="${x.status}">
          ${x.auto ? `<span class="gd-check auto ${x.status === "done" ? "on" : ""}" title="Done by itself when you reach the level"></span>`
            : `<button class="gd-check ${x.status === "done" ? "on" : ""}" data-step="${esc(x.id)}" data-done="${x.status !== "done"}" title="${x.status === "done" ? "Mark not done" : "Mark done"}"></button>`}
          ${kindIcon(x)}
          <span class="gd-st-txt">${esc(x.text)}${x.when ? `<span class="hint">${esc(x.when)}</span>` : ""}</span>
          ${x.status === "now" ? `<span class="gd-now">Now</span>` : ""}${x.status === "other" ? `<span class="gd-otherasc" title="Your ascendancy is different, so this step isn't for you">${esc(x.other_asc || "Other")} only</span>` : ""}</li>`).join("")}</ol>
      </div>
      <div class="gd-act-side">
        <div class="bp-sub">Skills by the end of act ${n}</div>
        <div class="gd-gems">${a.gems.map((g) => `<span class="gd-gem ${ownsGemG(g.skill) ? "own" : ""}" title="${esc(g.skill)}${g.supports?.length ? "\nSupports: " + esc(g.supports.join(", ")) : ""}">
          ${hexGem(g.skill, null, "ms")}<i>${esc(g.skill)}</i></span>`).join("")}</div>
        ${tp ? `<div class="gd-tp"><span>Passive tree</span><b>${tp.nodes.length} points</b><a href="#tree" class="link">Tree</a></div>` : ""}
        ${otherSetups(a)}
      </div>
    </div>`,
    arrive: () => `<ol class="gd-arrive">${(sec.entering || []).map((x, i) => `<li><span>${i + 1}</span>${esc(calm(x))}</li>`).join("")}</ol>
      ${sec.tips?.length ? tipList(sec.tips) : ""}`,
    fight: () => rotationHtml(n, { big: true }),
    level: () => levelOrderHtml(n),
    gear: () => `${sec.gear?.headline ? `<div class="g-headline">${KIND_SVG.tip}<span>${esc(calm(sec.gear.headline))}</span></div>` : ""}
      ${gearFocusHtml(n, { compact: true })}<a class="link gd-more" href="#gear">Compare with your gear on the Gear page</a>`,
    tree: () => `<div class="gd-why-grid">
      ${tree.nodes?.length ? `<div><div class="bp-sub">Passive tree: why these notables</div><ul class="gd-why">${tree.nodes.map(reason).join("")}</ul></div>` : ""}
      ${tree.ascendancy?.length ? `<div><div class="bp-sub">Ascendancy order</div><ul class="gd-why">${tree.ascendancy.map(reason).join("")}</ul></div>` : ""}
      </div>${tree.tips?.length ? `<details class="pl-why"><summary>More from the guide</summary>${tipList(tree.tips)}</details>` : ""}
      <a class="link gd-more" href="#tree">Open the passive tree</a>`,
  };
  $("gd-act").innerHTML = `
    <div class="gd-tabs" role="tablist">${tabs.map(([k, label]) => `<button class="${k === gdTab ? "on" : ""}" data-gd-tab="${k}" role="tab">${label}</button>`).join("")}</div>
    <div class="gd-tab-body">${body[gdTab]()}</div>
    ${notes.length ? `<details class="gd-notes"><summary>The author's notes for act ${n} <span class="hint">${notes.length} lines</span></summary>
      <ul>${notes.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>` : ""}`;
}
const ownsGemG = (name) => (S?.owned?.gems || []).includes(name);

document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-gd-tab]");
  if (t) { gdTab = t.dataset.gdTab; drawActDetail(gdAct ?? campAct()); return; }
  const b = e.target.closest("[data-gd-act]");
  if (!b) return;
  gdAct = +b.dataset.gdAct;
  drawRoad();
});

// the guide's other tabs for this act: an earlier stage ("lvl 1-5"), another path ("Level 1 - 22 (Maces)")
// or a reference build ("Guy's End of Act 2"). Copilot follows the one for your level unless you pick one.
function otherSetups(a) {
  const used = (a.stages || []).find((x) => x.used);
  const rest = (a.stages || []).filter((x) => !x.used && x.skills?.length);
  if (!rest.length) return "";
  const pick = S.setup_picks?.[String(a.act)] || "";
  const now = S.stage_setups?.[String(a.act)]?.title || (used?.title || "").trim();
  const row = (x, own) => {
    const t = x.title.trim(), lv = levelText(x), on = t === now;
    return `<div class="gd-oth"><div class="hint"><b>${own ? "The act's main tab" : "Other tab"}</b> · ${esc(t)}${lv && !/\d/.test(x.title) ? ` · ${esc(lv)}` : ""}
        ${on ? `<span class="gd-on">Following</span>` : `<button class="btn ghost sm" data-gd-follow="${a.act}" data-title="${esc(t)}">Follow this</button>`}</div>
      <div class="gd-gems small">${(x.skills || []).map((sk) => `<span class="gd-gem ${ownsGemG(sk) ? "own" : ""}" title="${esc(sk)}">${hexGem(sk, null, "ms")}<i>${esc(sk)}</i></span>`).join("")}</div></div>`;
  };
  return `<details class="gd-other"${pick ? " open" : ""}><summary>${rest.length === 1 ? "1 other tab" : `${rest.length} other tabs`} in the guide for this act</summary>
    ${used ? row(used, true) : ""}${rest.map((x) => row(x, false)).join("")}
    <p class="hint">${pick ? `You picked "${esc(pick)}". <button class="btn ghost sm" data-gd-follow="${a.act}" data-title="">Go back to by level</button>`
      : "Copilot follows the tab for your level."}</p></details>`;
}
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-gd-follow]");
  if (!b) return;
  await post("/api/stage-setup", { act: +b.dataset.gdFollow, title: b.dataset.title || null }).catch(() => ({}));
  await refresh(true);
  if (typeof drawActDetail === "function") drawActDetail(gdAct ?? campAct());
});

