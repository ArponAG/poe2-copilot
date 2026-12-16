// ---------- BUILD CHECK ----------
// How your build matches the guide: a score, what to fix, then the details.
// The build comes live from the game, from a PoB2 save, or from a pasted code.
$("page-build").innerHTML = `
  <div class="page-head"><h1>Build check</h1><span class="bp-src" id="bp-src"></span></div>
  <div id="report"><div class="card bp-empty">Reading your build...</div></div>
  <details class="card bp-sources" id="bp-sources">
    <summary><span>Where your build comes from</span><span class="hint" id="bp-src-sum"></span></summary>
    <div class="bp-src-list">
      <div class="bp-src-row" id="src-game">
        <span class="bp-src-ico">${KIND_SVG.level}</span>
        <div><b>Live from the game</b><span id="src-game-line">Checking...</span></div>
      </div>
      <div class="bp-src-row" id="sync-card">
        <span class="bp-src-ico"><svg viewBox="0 0 20 20"><path d="M4 10a6 6 0 0 1 10.2-4.3L16 7.5M16 3.5v4h-4M16 10a6 6 0 0 1-10.2 4.3L4 12.5M4 16.5v-4h4"/></svg></span>
        <div><b>Path of Building 2 saves</b><span id="sync-line">Checking...</span></div>
        <span id="sync-info"></span>
        <button class="btn small" id="sync-now">Sync now</button>
      </div>
      <div class="bp-src-row paste">
        <span class="bp-src-ico"><svg viewBox="0 0 20 20"><rect x="5" y="3" width="10" height="14" rx="2"/><path d="M8 3h4v2H8zM8 9h4M8 12h4"/></svg></span>
        <div class="bp-paste">
          <b>Paste a PoB code <span id="build-info"></span></b>
          <div class="paste-row">
            <textarea id="code" rows="2" spellcheck="false" placeholder="Paste your Path of Building code"></textarea>
            <select id="act" class="select" title="Compare with which act"><option value="">My act</option></select>
            <button class="btn primary" id="check">Check</button>
          </div>
          <details class="more"><summary>Compare with another PoB code</summary>
            <textarea id="guide-code" rows="2" spellcheck="false" placeholder="A friend's or another guide's code"></textarea></details>
          <span class="error" id="check-error"></span>
        </div>
      </div>
    </div>
  </details>`;

$("code").value = localStorage.getItem("pobCode") || "";
$("build-info").innerHTML = infoBtn("In Path of Building PoE2: Import/Export Build, then Generate, then Copy. Paste it here. Your gems and tree points are then filled in everywhere.", "Where to get the code");
$("check").addEventListener("click", async () => {
  const code = $("code").value.trim();
  $("check-error").textContent = "";
  if (!code) { $("check-error").textContent = "Paste your code first."; return; }
  localStorage.setItem("pobCode", code);
  $("check").disabled = true;
  try {
    const r = await post("/api/check", { code, guide_code: $("guide-code").value, act: $("act").value });
    if (r.error) { $("check-error").textContent = r.error; }
    else { drawReport({ ...r, source: r.source || ($("guide-code").value.trim() ? "second code" : "code") }); refresh(); }
  } finally { $("check").disabled = false; }
});

$("sync-info").innerHTML = infoBtn("Open Path of Building 2, sign in to your PoE account once, then Import your character and press Save (Ctrl+S). The helper sees the saved file within a few seconds. It picks the newest saved build of your class. The game's live sync wins while the game is running.", "How PoB2 sync works");
let syncSeen = null, actOptsFor = null;
function drawSync() {
  const sy = S.sync || {}, gm = sy.game || {};
  const live = gm.running && !gm.error;
  $("src-game-line").innerHTML = live ? `Reading your character now. Last read ${esc(gm.read_at || "")}.`
    : gm.patched ? esc(gm.patched.message)
    : gm.error ? `Couldn't read the game: ${esc(gm.error)}` : "The game isn't running.";
  $("src-game").classList.toggle("ok", !!live);
  $("sync-line").innerHTML = !sy.found ? "PoB2's Builds folder isn't there yet. Install PoB2 and save a build once."
    : sy.error ? `Couldn't read the last save: ${esc(sy.error)}`
    : sy.source?.startsWith("PoB2") ? `Synced <b>${esc(sy.source.slice(6))}</b> at ${esc(sy.saved_at)}`
    : "Watching. Import and save in PoB2 to sync.";
  $("sync-card").classList.toggle("ok", !!sy.source?.startsWith("PoB2") && !sy.error);
  $("bp-src-sum").textContent = live ? "Live from the game" : sy.source ? `Last: ${sy.source}` : "";
  if (G && actOptsFor !== G.folder) {
    actOptsFor = G.folder;
    $("act").innerHTML = `<option value="">My act</option>` + G.steps.acts.map((x) => `<option value="${x.act}">Act ${x.act}</option>`).join("");
  }
  const key = sy.source + sy.saved_at + "|" + (S.guide_folder || "");  // a new guide means a new comparison
  if (syncSeen !== null && key !== syncSeen && sy.source) loadLastReport();
  syncSeen = key;
}
async function loadLastReport() {
  const r = await (await fetch("/api/last-report")).json();
  if (r && r.skills) drawReport(r);
  else $("report").innerHTML = `<div class="card bp-empty"><b>No build yet</b><span>Start the game, save a build in PoB2, or paste a PoB code below.</span></div>`;
}
$("sync-now").addEventListener("click", async () => {
  $("sync-now").disabled = true;
  try { await post("/api/sync", {}); await refresh(); loadLastReport(); } finally { $("sync-now").disabled = false; }
});

// ----- the report -----
const GEAR_SLOTS = ["Weapon 1", "Weapon 2", "Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Ring 1", "Ring 2", "Belt"];
const SLOT_NAME = { "Weapon 1": "Main hand", "Weapon 2": "Off hand" };
const pct = (a, b) => (b ? Math.round((a / b) * 100) : 0);

function srcLabel(r) {
  const s = r.source || "";
  if (s === "Game") return { cls: "on", text: "Live from the game" };
  if (s.startsWith("PoB2")) return { cls: "", text: `From PoB2: ${s.slice(6)}` };
  if (s === "second code") return { cls: "", text: "Compared with a second PoB code" };
  return { cls: "", text: "From a pasted PoB code" };
}

function bigRing(f) {
  const C = 2 * Math.PI * 52;
  return `<svg viewBox="0 0 120 120" class="bp-ring"><circle cx="60" cy="60" r="52" class="bg"/>
    <circle cx="60" cy="60" r="52" class="fg" stroke-dasharray="${C * f} ${C}" transform="rotate(-90 60 60)"/>
    <text x="60" y="66">${Math.round(f * 100)}%</text></svg>`;
}
function bar(label, have, total, href) {
  const f = total ? have / total : 0;
  return `<a class="bp-bar" href="${href}"><span class="bp-bar-top"><b>${esc(label)}</b><span>${have}<small>/${total}</small></span></span>
    <span class="bp-track"><i style="width:${Math.round(f * 100)}%" class="${f >= 1 ? "full" : ""}"></i></span></a>`;
}

// what to fix, most important first
function fixList(r, guideGems) {
  const out = [];
  if (!r.class_mismatch && r.ascendancy_mismatch && r.mine.ascendancy) out.push({ tone: "warn", icon: KIND_SVG.tip, title: `You are ${/^[aeiou]/i.test(r.mine.ascendancy) ? "an" : "a"} ${r.mine.ascendancy}. The guide takes ${r.guide.ascendancy}`, detail: "Skills, supports and the passive tree still fit your class. The guide's ascendancy picks won't.", href: "#guide", cta: "Guides" });
  if (r.class_mismatch) out.push({ tone: "bad", icon: KIND_SVG.tip, title: `This character is ${/^[aeiou]/i.test(r.mine.class || "") ? "an" : "a"} ${r.mine.class}. The guide is for ${/^[aeiou]/i.test(r.guide.class || "") ? "an" : "a"} ${r.guide.class}`, detail: "Most of this check won't fit. Pick a guide for your class on the Guide page.", href: "#guide", cta: "Guides" });
  for (const s of r.skills) {
    if (s.extra_supports.length) out.push({ tone: "bad", pair: [s.skill, s.missing_supports[0] || s.extra_supports[0]], title: `${s.extra_supports.join(" and ")} in ${s.skill} ${s.extra_supports.length > 1 ? "aren't" : "isn't"} in the guide`, detail: s.missing_supports.length ? `Swap ${s.extra_supports.length > 1 ? "them" : "it"} for ${s.missing_supports.slice(0, s.extra_supports.length).join(" and ")}.` : "Swap it for one of the guide's supports when you can.", href: "#skills", cta: "Skills" });
  }
  for (const s of r.skills) {
    if (s.have && s.missing_supports.length) out.push({ tone: "", pair: [s.skill, s.missing_supports[0]], title: `Socket ${s.missing_supports.join(" and ")} in ${s.skill}`, detail: `${s.skill} has ${(guideGems[s.skill]?.length || s.missing_supports.length) - s.missing_supports.length} of its ${guideGems[s.skill]?.length || s.missing_supports.length} guide supports.`, href: "#skills", cta: "Skills" });
  }
  const t = r.tree;
  if (t.guide_points && t.next?.length) out.push({ tone: "", art: t.next[0].icon, round: true, title: `Next passive: ${t.next[0].name}`, detail: `${t.guide_points - t.have} guide points left in this act.`, href: "#tree", cta: "Tree" });
  const off = (t.different?.small || []).filter((x) => !x.name.startsWith("node ")).reduce((n, x) => n + x.count, 0) + (t.different?.notables?.length || 0);
  if (off) out.push({ tone: "bad", icon: KIND_SVG.level, title: `${off} passive point${off === 1 ? " isn't" : "s aren't"} on the guide's path`, detail: "Refund with gold at a respec, or keep them if you like the stat.", href: "#tree", cta: "Tree" });
  for (const s of r.skills) {
    if (!s.have) {
      const st = stepFor(s.skill), src = (S?.skill_sources || {})[s.skill];
      const how = src?.from === "item" && src.label ? `It comes from ${src.label}. No gem gives it.`
        : src?.from === "ascendancy" ? `It comes from ${src.what || "a node"} in your ascendancy.` : "Cut it from an uncut skill gem.";
      out.push({ tone: "warn", art: skillArt(s.skill), title: `Get ${s.skill}`, detail: src && src.from !== "spirit" ? how : st ? `Act ${st.act}: ${st.text}` : how, href: "#skills", cta: "Skills" });
    }
  }
  const items = r.items || {};
  const empty = GEAR_SLOTS.filter((k) => !items[k]);
  const white = GEAR_SLOTS.filter((k) => items[k] && (items[k].rarity || "").toLowerCase() === "normal");
  if (empty.length) out.push({ tone: "warn", icon: KIND_SVG.gear, title: `Empty: ${empty.map((k) => SLOT_NAME[k] || k).join(", ")}`, detail: "Wear anything with a stat until you find better.", href: "#gear", cta: "Gear" });
  if (white.length) out.push({ tone: "", icon: KIND_SVG.gear, title: `${white.length} white item${white.length === 1 ? "" : "s"}: ${white.map((k) => SLOT_NAME[k] || k).join(", ")}`, detail: "Any magic or rare upgrade helps. The Gear page shows what the guide wants.", href: "#gear", cta: "Gear" });
  return out;
}

function drawReport(r) {
  const act = r.act || curAct("skills");
  const gems = actData(act).gems || [];
  const guideGems = Object.fromEntries(gems.map((g) => [g.skill, g.supports || []]));
  const skOk = r.skills.filter((s) => s.have).length;
  let supTotal = 0, supOk = 0;
  r.skills.forEach((s) => { const tot = guideGems[s.skill]?.length ?? s.missing_supports.length; supTotal += tot; supOk += s.have ? tot - s.missing_supports.length : 0; });
  const t = r.tree, items = r.items || {};
  const gearHave = GEAR_SLOTS.filter((k) => items[k] && (items[k].rarity || "").toLowerCase() !== "normal").length;
  const parts = [[skOk, r.skills.length], [supOk, supTotal], [t.have, t.guide_points]].filter(([, b]) => b);
  const score = parts.length ? parts.reduce((n, [a, b]) => n + a / b, 0) / parts.length : 0;
  const src = srcLabel(r);
  $("bp-src").className = "bp-src " + src.cls;
  $("bp-src").innerHTML = `<span class="lv-dot ${src.cls ? "" : "off"}"></span>${esc(src.text)}${r.saved_at ? ` · ${esc(r.saved_at.slice(11))}` : ""}`;

  const asc = r.mine.ascendancy
    ? (r.ascendancy_mismatch ? `<span class="tag bad">${esc(r.mine.ascendancy)}, guide: ${esc(r.guide.ascendancy)}</span>` : `<span class="tag good">${esc(r.mine.ascendancy)}</span>`)
    : `<span class="tag">Ascendancy: ${esc(r.guide.ascendancy || "none")}${firstAscAct() ? ` in act ${firstAscAct()}` : ""}</span>`;
  const fixes = fixList(r, guideGems);
  const verdict = score >= 0.9 ? "On track with the guide" : score >= 0.6 ? "Close. A few things to fix" : "Behind the guide";

  $("report").innerHTML = `
  <div class="card bp-hero">
    ${bigRing(score)}
    <div class="bp-who">
      <span class="bp-verdict">${esc(verdict)}</span>
      <div class="bp-line"><b>${esc(r.mine.class)}</b><span>Level ${esc(r.mine.level ?? "?")}</span>${asc}</div>
      <span class="hint">Compared with ${esc(r.label)}</span>
    </div>
    <div class="bp-bars">
      ${bar("Skill gems", skOk, r.skills.length, "#skills")}
      ${bar("Supports", supOk, supTotal, "#skills")}
      ${t.guide_points ? bar("Passive points", t.have, t.guide_points, "#tree") : ""}
      ${bar("Gear with stats", gearHave, GEAR_SLOTS.length, "#gear")}
    </div>
  </div>

  <div class="card bp-fix">
    <div class="card-head"><h2>Fix these</h2><span class="hint">${fixes.length ? `${fixes.length} thing${fixes.length === 1 ? "" : "s"}, most important first` : ""}</span></div>
    ${fixes.length ? `<ol class="bp-fixes">${fixes.map((f, i) => `<li class="${f.tone}">
      <span class="bp-n">${i + 1}</span>
      <span class="bp-fico ${f.round ? "round" : ""} ${f.pair ? "pairbox" : ""}">${f.pair ? pairArt(f.pair[0], f.pair[1], f.tone === "bad" ? "swap" : "") : f.art ? img(f.art, f.title, "gemph") : f.icon}</span>
      <span class="bp-ftxt"><b>${esc(f.title)}</b><span>${esc(f.detail)}</span></span>
      <a class="btn small" href="${f.href}">${esc(f.cta)}</a></li>`).join("")}</ol>`
      : `<div class="bp-allgood">${KIND_SVG.ascendancy}<span>Your build matches the guide for this act.</span></div>`}
  </div>

  <div class="bp-grid">
    <div class="card">
      <div class="card-head"><h2>Skills and supports</h2><a href="#skills" class="link">Skills</a></div>
      <div class="bp-skills">${r.skills.map((s) => {
        const want = guideGems[s.skill] || s.missing_supports;
        const sup = want.map((x) => { const miss = !s.have || s.missing_supports.includes(x);
          return `<span class="bp-sup ${miss ? "need" : "have"}" title="${esc(x)}${miss ? " (missing)" : ""}">${img(supportArt(x), x, "gemph")}<i>${esc(x)}</i></span>`; }).join("")
          + s.extra_supports.map((x) => `<span class="bp-sup extra" title="${esc(x)} isn't in the guide">${img(supportArt(x), x, "gemph")}<i>${esc(x)}</i></span>`).join("");
        const src = typeof skSrcOf === "function" ? skSrcOf(s.skill) : null;  // tint the row like the Skills list
        return `<div class="bp-sk ${s.have ? "" : "no"} ${src ? "src-" + src.from : ""}">
          ${hexGem(s.skill, null, "ms")}
          <div class="bp-sk-main"><b>${esc(s.skill)}</b>${s.have ? "" : `<span class="tag warn">Not yet</span>`}
            <div class="bp-sups">${sup || `<span class="hint">No supports in the guide</span>`}</div></div></div>`;
      }).join("")}
      ${(r.skills_other_ascendancy || []).length ? `<div class="bp-extra"><span class="hint">From the ${esc(r.guide.ascendancy)} ascendancy, not yours, so not counted</span>${r.skills_other_ascendancy.map((x) => `<span class="chip">${esc(x)}</span>`).join("")}</div>` : ""}
      ${r.skills_extra.length ? `<div class="bp-extra"><span class="hint">Also socketed, not in the guide</span>${r.skills_extra.map((x) => `<span class="chip">${esc(x)}</span>`).join("")}</div>` : ""}</div>
    </div>
    <div class="col">
      <div class="card">
        <div class="card-head"><h2>Passive tree</h2><a href="#tree" class="link">Tree</a></div>
        ${t.guide_points ? `
          <div class="bp-tree-top"><b>${t.have}<small>/${t.guide_points}</small></b><span>guide points taken</span></div>
          ${t.next.length ? `<div class="bp-sub">Next</div><div class="bp-next">${t.next.map((n, i) => `<span class="bp-nn" title="${esc(n.name)}"><span class="bp-nico">${img(n.icon, n.name)}<i>${i + 1}</i></span>${esc(n.name)}</span>`).join("")}</div>` : ""}
          ${t.missing.notable_icons?.length ? `<div class="bp-sub">Notables still to get</div><div class="bp-notables">${t.missing.notable_icons.map((x) => `<span title="${esc(x.name)}">${img(x.icon, x.name)}<i>${esc(x.name)}</i></span>`).join("")}</div>` : ""}`
        : `<p class="empty">The guide has no tree for this act.</p>`}
      </div>
      <div class="card">
        <div class="card-head"><h2>Gear</h2><a href="#gear" class="link">Gear</a></div>
        <div class="bp-gear">${GEAR_SLOTS.map((k) => { const it = items[k];
          return `<div class="bp-gi ${it ? (it.rarity || "").toLowerCase() : "empty"}"><span>${esc(SLOT_NAME[k] || k)}</span><b class="item-name ${it ? esc((it.rarity || "").toLowerCase()) : ""}">${it ? esc(it.name) : "Empty"}</b></div>`; }).join("")}</div>
      </div>
    </div>
  </div>`;
}

// the act of the guide's first ascendancy pick, from its tree data
function firstAscAct() {
  return ((G?.tree?.acts || []).find((a) => (a.ascendancy || []).length) || {}).act || null;
}
