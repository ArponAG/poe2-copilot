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
  <div class="gd-grid">
    <div class="card"><div class="card-head"><h2>Ascendancy</h2><span id="asc-info"></span></div><div id="ascendancy"></div></div>
    <div class="card"><div class="card-head"><h2>Quest rewards</h2><span id="quest-info"></span></div><div class="quests" id="quests"></div></div>
  </div>
  <details class="card gd-manage" id="gd-manage">
    <summary><span>Guides: add a build or update</span><span class="hint" id="gd-manage-sum"></span></summary>
    <div class="gd-manage-grid">
      <div>
        <div class="bp-sub">Your guides</div>
        <div class="guide-list" id="guide-list"></div>
      </div>
      <div class="upd-card">
        <div class="bp-sub">Add a build or update this one <span id="upd-info"></span></div>
        <div class="imp-src">
          <div class="imp-src-h"><span class="imp-logo mx">M</span><b>Maxroll</b><span class="hint">Paste the guide or planner link</span></div>
          <div class="imp-row"><input id="mx-link" type="url" spellcheck="false" placeholder="maxroll.gg/poe2/build-guides/..."><button class="btn primary small" id="mx-btn">Add build</button></div>
        </div>
        <div class="imp-src">
          <div class="imp-src-h"><span class="imp-logo mb">m</span><b>Mobalytics</b><span class="hint">Their site blocks links, so use the bookmark</span></div>
          <div class="upd-steps">
            <div class="upd-step"><span class="upd-n">1</span><a class="btn small" id="bm-link" href="#" title="Drag me to your bookmarks bar">PoE2 Copilot: copy guide</a><span class="hint">Drag it to your bookmarks bar (once)</span></div>
            <div class="upd-step"><span class="upd-n">2</span><span>Open the guide page and click the bookmark</span></div>
          </div>
          <details class="more"><summary>Or paste the copied data</summary><textarea id="import-box" rows="2" spellcheck="false" placeholder="Paste here"></textarea>
            <button class="btn small" id="import-btn">Read it</button></details>
        </div>
        <p class="imp-note">The app reads each act's skills, supports, passive tree and gear. A guide's written tips aren't in the build data, so steps come out simple, like "Get Boneshatter".</p>
        <div id="import-result"></div>
      </div>
    </div>
  </details>
  <section class="card ns-end" id="ns-end"></section>`;

let gdAct = null, gdSteps = {}, gdKey = "";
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
          <button class="btn" id="guide-status-btn">Check for update</button><span id="guide-status"></span>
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
      <span class="ac-ico">${img(n.icon, n.name)}${n.pick ? `<span class="ac-n">${n.pick}</span>` : ""}</span>
      <span class="ac-name">${esc(n.name)}</span>
      <span class="ac-tag">${n.taken ? "taken" : n.pick ? "pick " + n.pick : n.candidate ? "option" : ""}</span>
      ${infoBtn(n.stats.join(" "), n.name)}</div>`;
  $("ascendancy").innerHTML = A.nodes.length ? `
    ${picks.length ? `<div class="gd-asc-picks">${picks.map((n) => `<div class="gd-asc-pick">${asc(n, "pick")}<ul class="gd-asc-stats">${n.stats.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>`).join("")}</div>` : ""}
    ${cands.length ? `<div class="bp-sub">The author's options, not decided yet</div><div class="asc-grid">${cands.map((n) => asc(n, "cand")).join("")}</div>` : ""}
    ${others.length ? `<details class="more"><summary>The other ${others.length} nodes</summary><div class="asc-grid">${others.map((n) => asc(n, "")).join("")}</div></details>` : ""}`
    : '<p class="empty">No ascendancy data.</p>';

  $("guide-list").innerHTML = S.guides.map((n) => `<button class="gl ${n === G.folder ? "on" : ""}" data-guide="${esc(n)}"><span class="gl-dot"></span>${esc(n)}</button>`).join("");
  $("gd-manage-sum").textContent = `${S.guides.length} guide${S.guides.length === 1 ? "" : "s"}`;
  $("quest-info").innerHTML = infoBtn("Quest reward picks from the guide. A question mark means the guide hasn't picked one yet.");
  const qs = A.quest_rewards || [];
  $("quests").innerHTML = qs.length ? qs.map((q) => `<div class="qr ${q.act < S.act ? "past" : q.act === S.act ? "cur" : ""}"><span class="qr-act">A${q.act}</span>
      <span class="qr-name">${esc(q.quest)}<span class="hint">${esc(q.zone)}</span></span>
      <span class="qr-pick ${q.pick ? "" : "none"}">${esc(q.pick || "Not picked yet")}</span></div>`).join("")
    + (qs.every((q) => !q.pick) ? `<p class="hint gd-q-note">The author hasn't picked any rewards yet. The helper shows them here after a guide update.</p>` : "")
    : '<p class="empty">None in the guide.</p>';
  gdKey = "";
  drawRoad();
}

// the act cards and the open act's steps; redrawn when your progress changes
async function drawRoad() {
  if (!G || !$("gd-acts")) return;
  const key = [S.act, G.folder, JSON.stringify((S.act_steps || []).map((x) => x.status)), S.level, gdAct].join("|");
  if (key === gdKey) return;
  gdKey = key;
  try { gdSteps = await (await fetch("/api/act-steps")).json(); } catch { /* keep the last */ }
  const open = gdAct ?? S.act ?? 1;
  const total = G.steps.acts.length;
  const doneActs = G.steps.acts.filter((a) => a.act < S.act).length;
  const cur = gdSteps[String(S.act)] || [];
  $("gh-stats").innerHTML = `<span><b>Act ${S.act}</b> of ${total}</span><span><b>${cur.filter((x) => x.status === "done").length}/${cur.length}</b> steps this act</span><span><b>Level ${S.level ?? "?"}</b></span>`;

  $("gd-acts").innerHTML = G.steps.acts.map((a) => {
    const st = gdSteps[String(a.act)] || [];
    const done = st.filter((x) => x.status === "done").length;
    const empty = !a.steps.length && !a.gems.length;
    const state = a.act < S.act ? "past" : a.act === S.act ? "cur" : "later";
    const f = st.length ? done / st.length : a.act < S.act ? 1 : 0;
    return `<button class="gd-ac ${state} ${a.act === open ? "open" : ""} ${empty ? "empty" : ""}" data-gd-act="${a.act}">
      <span class="gd-ac-top"><b>Act ${a.act}</b>${state === "cur" ? `<span class="gd-here">You are here</span>` : state === "past" ? `<span class="gd-done">Done</span>` : ""}</span>
      <span class="gd-ac-lv">${esc(actLevels(a))}</span>
      <span class="bp-track"><i style="width:${Math.round(f * 100)}%" class="${f >= 1 ? "full" : ""}"></i></span>
      <span class="gd-ac-meta">${empty ? "Not written yet" : `${st.length} steps · ${a.gems.length} skills`}</span>
    </button>`;
  }).join("");
  drawActDetail(open);
}
PAGES.push(drawRoad);

function drawActDetail(n) {
  const a = actData(n);
  // a step in a later act isn't "now" yet, even when it has no trigger of its own
  const st = (gdSteps[String(n)] || []).map((x) => (n > (S.act || 1) && x.status === "now" ? { ...x, status: "later" } : x));
  const notes = cleanNotes(a.notes);
  if (!a.steps.length && !a.gems.length) {
    $("gd-act").innerHTML = `<div class="gd-empty">${esc(a.title)}: the author hasn't written this act yet.${notes.length ? ` <br>${notes.map(esc).join("<br>")}` : ""}</div>`;
    return;
  }
  const tp = (G.tree?.acts || []).find((x) => x.act === n);
  $("gd-act").innerHTML = `
    <div class="gd-act-grid">
      <div>
        <div class="bp-sub">${esc(a.title)}: steps</div>
        <ol class="gd-steps">${st.map((x) => `<li class="${x.status}">
          ${x.auto ? `<span class="gd-check auto ${x.status === "done" ? "on" : ""}" title="Done by itself when you reach the level"></span>`
            : `<button class="gd-check ${x.status === "done" ? "on" : ""}" data-step="${esc(x.id)}" data-done="${x.status !== "done"}" title="${x.status === "done" ? "Mark not done" : "Mark done"}"></button>`}
          ${kindIcon(x)}
          <span class="gd-st-txt">${esc(x.text)}${x.when ? `<span class="hint">${esc(x.when)}</span>` : ""}</span>
          ${x.status === "now" ? `<span class="gd-now">Now</span>` : ""}</li>`).join("")}</ol>
      </div>
      <div class="gd-act-side">
        <div class="bp-sub">Skills by the end of act ${n}</div>
        <div class="gd-gems">${a.gems.map((g) => `<span class="gd-gem ${ownsGemG(g.skill) ? "own" : ""}" title="${esc(g.skill)}${g.supports?.length ? "\nSupports: " + esc(g.supports.join(", ")) : ""}">
          <span class="ms-hex">${img(skillArt(g.skill), g.skill, "gemph")}</span><i>${esc(g.skill)}</i></span>`).join("")}</div>
        ${tp ? `<div class="gd-tp"><span>Passive tree</span><b>${tp.nodes.length} points</b><a href="#tree" class="link">Tree</a></div>` : ""}
        ${a.playstyle ? `<div class="gd-play"><div class="bp-sub">How to fight</div><p><b>Packs.</b> ${esc(a.playstyle.clear_note || "")}</p><p><b>Bosses.</b> ${esc(a.playstyle.boss_note || "")}</p></div>` : ""}
      </div>
    </div>
    ${notes.length ? `<details class="gd-notes"><summary>The author's notes for act ${n} <span class="hint">${notes.length} lines</span></summary>
      <ul>${notes.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>` : ""}`;
}
const ownsGemG = (name) => (S?.owned?.gems || []).includes(name);

document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-gd-act]");
  if (!b) return;
  gdAct = +b.dataset.gdAct;
  drawRoad();
});

// ---------- guide update (re-pull) ----------
fetch("/api/bookmarklet").then((r) => r.json()).then((d) => { $("bm-link").href = d.href; });
$("bm-link").addEventListener("click", (e) => { e.preventDefault(); });
$("upd-info").innerHTML = infoBtn("The guide page blocks scripts, so a bookmark copies the guide data your browser already loaded and opens the helper with it. You then see what changed and press Apply. Works for any Mobalytics PoE 2 build guide, so you can add new guides the same way.", "Updating a guide");
async function importGuide(data) {
  showPageName("guide");
  $("gd-manage").open = true;
  $("import-result").innerHTML = '<p class="hint">Reading the guide...</p>';
  const r = await post("/api/guide-import", { data });
  if (r.error) { $("import-result").innerHTML = `<p class="error">${esc(r.error)}</p>`; return; }
  drawImport(r);
}
function showPageName(name) { if (location.hash.slice(1) !== name) history.replaceState(null, "", "#" + name); showPage(); }
function drawImport(d) {
  const chip = (name, cls) => `<span class="ichip ${cls}">${img(skillArt(name) || supportArt(name), name, "gemph")}${esc(name)}</span>`;
  if (d.new_guide) {
    $("import-result").innerHTML = `<div class="imp-head new"><b>New guide</b><span>${esc(d.name)}</span></div>
      <div class="imp-acts">${d.acts.map((a) => `<div class="imp-act"><span class="qr-act">A${a.act}</span><span>${a.gems.length} gems · ${a.tree_points} tree points</span></div>`).join("")}</div>
      <button class="btn primary" id="import-apply">Add this guide</button>`;
    return;
  }
  const changed = d.acts.filter((a) => a.changed);
  $("import-result").innerHTML = `
    <div class="imp-head ${d.changed ? "" : "same"}"><b>${d.changed ? "Changes found" : "No changes"}</b>
      <span>${d.updated.old !== d.updated.new ? `${esc(fmt(d.updated.old || d.updated.new))} → ${esc(fmt(d.updated.new))}` : `updated ${esc(fmt(d.updated.new))}`}</span></div>
    ${changed.map((a) => `<div class="imp-act-card"><div class="imp-act-title"><span class="qr-act">A${a.act}</span>${esc(a.title)}${a.new_act ? '<span class="ct">new</span>' : ""}</div>
      ${a.skills_added.length ? `<div class="imp-row"><span class="imp-k plus">+</span>${a.skills_added.map((x) => chip(x, "add")).join("")}</div>` : ""}
      ${a.skills_removed.length ? `<div class="imp-row"><span class="imp-k minus">-</span>${a.skills_removed.map((x) => chip(x, "rem")).join("")}</div>` : ""}
      ${a.supports.map((sp) => `<div class="imp-row"><span class="imp-k">${img(skillArt(sp.skill), sp.skill, "gemph")}</span>${sp.added.map((x) => chip(x, "add")).join("")}${sp.removed.map((x) => chip(x, "rem")).join("")}</div>`).join("")}
      ${a.tree.added || a.tree.removed ? `<div class="imp-row"><span class="imp-k">${KIND_SVG.level}</span><span class="hint">Tree ${a.tree.old} → ${a.tree.new} points</span></div>` : ""}
      ${a.gear.map((g) => `<div class="imp-row"><span class="imp-k">${KIND_SVG.gear}</span><span class="hint">${esc(g.slot)}: ${esc(g.old || "none")} → ${esc(g.new || "none")}</span></div>`).join("")}
      ${a.notes.added.length || a.notes.removed.length ? `<div class="imp-row"><span class="imp-k">${KIND_SVG.tip}</span><span class="hint">${a.notes.added.length} new lines in the notes</span>${infoBtn(a.notes.added.join("\n"), "New in the guide's notes")}</div>` : ""}
    </div>`).join("")}
    ${d.acts.some((a) => a.notes.baseline) ? '<p class="hint">The notes are saved now, so the next update can show what changed in them.</p>' : ""}
    <button class="btn primary" id="import-apply">${d.changed ? "Apply" : "Save anyway"}</button>`;
}
document.addEventListener("click", async (e) => {
  if (e.target.id === "import-btn") { const t = $("import-box").value.trim(); if (t) importGuide(t); return; }
  if (e.target.id === "mx-btn") { const t = $("mx-link").value.trim(); if (t) importGuide(t); return; }
  if (e.target.id === "import-apply") {
    e.target.disabled = true;
    const r = await post("/api/guide-import/apply", {});
    $("import-result").innerHTML = r.error ? `<p class="error">${esc(r.error)}</p>` : '<p class="tag good">Guide updated</p>';
    G = null; if (typeof planCache !== "undefined") planCache = {}; refresh();
  }
});
// the bookmark opens the helper as /#import=<data>
if (location.hash.startsWith("#import=")) {
  const data = decodeURIComponent(location.hash.slice(8));
  history.replaceState(null, "", "#guide");
  window.__pendingImport = data;
}

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-guide]");
  if (b && b.dataset.guide !== G.folder) { await post("/api/guide", { name: b.dataset.guide }); G = null; refresh(); return; }
  if (e.target.id === "guide-status-btn") {
    $("guide-status").innerHTML = '<span class="hint">Checking...</span>';
    const r = await (await fetch("/api/guide-status")).json();
    $("guide-status").innerHTML = r.error ? `<span class="tag bad" title="${esc(r.error)}">Couldn't check</span>`
      : r.changed ? `<span class="tag warn">Updated ${esc(fmt(r.live_updated_at))}</span>` : `<span class="tag good">Up to date</span>`;
  }
});
document.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.id === "mx-link") $("mx-btn").click(); });
