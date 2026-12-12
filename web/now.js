// page markup lives here so this file owns the whole page
$("page-now").innerHTML = `
      <div class="nw">
        <div class="card nw-do" id="nw-do"></div>
        <div class="nw-side">
          <div class="card ring-card" id="act-progress"></div>
          <div class="card nw-next" id="nw-guide"></div>
        </div>
        <div class="card track-card nw-route" id="route-card"><div class="track-head"><h2 id="route-title">Route</h2><span id="route-pos"></span></div><div class="track" id="route"></div></div>
        <div class="nw-build">
          <a class="card nw-b" href="#skills" id="nw-skills"></a>
          <a class="card nw-b" href="#tree" id="nw-tree"></a>
          <a class="card nw-b" href="#gear" id="nw-gear"></a>
        </div>
        <section class="card ns-pace nw-pace" id="ns-pace"></section>
        <div class="card nw-play">
          <div class="card-head"><h2>How to fight</h2><span id="rule-info"></span></div>
          <div id="playstyle"></div>
        </div>
        <div class="card alerts-card nw-alerts">
          <div class="card-head"><h2>Alerts</h2></div>
          <ul class="alerts" id="alerts"></ul>
        </div>
      </div>`;


// ---------- NOW ----------
const shortOf = (st) => st.short || st.text;
function whenChip(st) {
  const t = st.trigger || {};
  if (st.min_level) return `<span class="chip-ico gate">${KIND_SVG.level}Lv ${st.min_level} before ${esc(zoneName(st.before_zone))}</span>`;
  if (t.level) return `<span class="chip-ico">${KIND_SVG.level}Level ${t.level}</span>`;
  if (t.area_id) return `<span class="chip-ico"><svg viewBox="0 0 20 20"><path d="M10 18s6-5.2 6-10a6 6 0 10-12 0c0 4.8 6 10 6 10z"/><circle cx="10" cy="8" r="2"/></svg>${esc(zoneName(t.area_id))}</span>`;
  return "";
}

// ---------- do this next: the advisor's ranked actions ----------
const ACTION_TAG = {
  cut_gem: ["Gem", "gem"], level_gem: ["Gem", "gem"], cut_support: ["Support", "gem"], swap_support: ["Support", "gem"],
  passive: ["Tree", "tree"], step: ["Guide", "quest"], gear: ["Gear", "gear"], level: ["Level", "warn"],
};
const UNCUT_SVG = '<svg viewBox="0 0 20 20"><path d="M10 2l6 4v8l-6 4-6-4V6z"/><path d="M10 2v16M4 6l12 8M16 6L4 14" opacity=".35"/></svg>';
const NODE_SVG = '<svg viewBox="0 0 20 20"><circle cx="10" cy="10" r="6"/><circle cx="10" cy="10" r="2.2"/></svg>';
function actionArt(a) {
  const i = a.icon || {};
  if (a.kind === "cut_support" && a.for) return pairArt(a.for, (a.choices?.[0]?.name) || i.name);
  if (a.kind === "swap_support" && a.move_to) return pairArt(a.move_to, i.name);
  if (a.kind === "swap_support" && a.for) return pairArt(a.for, a.to || i.name, "swap");
  if (i.type === "skill") return img(skillArt(i.name), i.name, "gemph");
  if (i.type === "support") return img(supportArt(i.name), i.name, "gemph");
  if (i.type === "uncut") return `<span class="aa-svg gem">${UNCUT_SVG}</span>`;
  if (i.type === "node") return `<span class="aa-svg tree">${NODE_SVG}</span>`;
  if (i.type === "item") return `<span class="aa-svg gear">${KIND_SVG.gear}</span>`;
  if (a.kind === "level") return `<span class="aa-svg warn">${KIND_SVG.level}</span>`;
  return `<span class="aa-svg quest">${KIND_SVG[i.name] || KIND_SVG.tip}</span>`;
}
function actionButton(a, big) {
  const cls = `btn ${big ? "primary big" : "small"}`;
  if (a.kind === "step") return a.auto ? "" : `<button class="${cls}" data-step="${esc(a.step)}" data-done="true">Done</button>`;
  if (a.kind === "passive") return `<a class="${cls}" href="#tree">Show on tree</a>`;
  if (a.kind === "gear") return `<a class="${cls}" href="#gear">Gear</a>`;
  if (["cut_gem", "level_gem", "cut_support", "swap_support"].includes(a.kind)) return `<a class="${cls}" href="#skills">Skills</a>`;
  return "";
}
const askBtn = (a) => a.ask ? `<button class="ask-btn" data-ask="${esc(a.ask)}" title="Copies a question for Claude. The helper's MCP server lets Claude read your live build.">
  <svg viewBox="0 0 20 20"><path d="M4 5h12v8H9l-4 3v-3H4z"/></svg>Ask Claude</button>` : "";
function choiceChips(a) {
  const ch = (a.choices || []).slice(1, 4);
  if (!ch.length) return "";
  return `<div class="aa-alt"><span>Or</span>${ch.map((c) => {
    const art = a.kind === "cut_support" ? supportArt(c.name) : skillArt(c.name);
    const sub = c.for ? `in ${c.for}` : c.level != null ? `lv ${c.level}` : c.act && c.act !== S.act ? `act ${c.act}` : "";
    return `<span class="alt" title="${esc(c.name)}${c.tier ? " (tier " + c.tier + ")" : ""}">${img(art, c.name, "gemph")}${esc(c.name)}${sub ? `<i>${esc(sub)}</i>` : ""}</span>`;
  }).join("")}</div>`;
}
function drawDo() {
  const acts = S.actions || [];
  const live = S.live && S.live.read_at;
  const head = `<div class="do-head"><h2>Do this next</h2><span class="do-src ${live ? "on" : ""}">${live ? "Live from the game" : "From your last sync"}</span></div>`;
  if (!acts.length) { $("nw-do").innerHTML = head + `<div class="do-empty">Nothing to do right now. Keep playing.</div>`; return; }
  const [top, ...rest] = acts;
  const [tag, tcls] = ACTION_TAG[top.kind] || ["", ""];
  const lvl = top.kind === "level_gem" ? `<span class="lv-jump"><b>${top.from_level}</b><i></i><b>${top.to_level}</b></span>` : "";
  const fresh = drawDo.last != null && drawDo.last !== top.title;
  drawDo.last = top.title;
  $("nw-do").innerHTML = head + `
    <div class="do-top ${top.unsure ? "unsure" : ""} ${fresh ? "enter" : ""}">
      <span class="do-art ${tcls}">${actionArt(top)}</span>
      <div class="do-text">
        <div class="do-tags"><span class="tagk ${tcls}">${tag}</span>${top.uncut ? `<span class="uncut-chip">${UNCUT_SVG}${esc(top.uncut)}</span>` : ""}</div>
        <div class="do-title">${esc(top.title)}${lvl}</div>
        <div class="do-detail">${esc(top.detail)}</div>
        ${howToHtml(top)}
        ${top.why ? `<div class="do-why"><span>Why</span>${esc(top.why)}</div>` : ""}
        ${choiceChips(top)}
      </div>
      <div class="do-act">${actionButton(top, true)}${askBtn(top)}</div>
    </div>
    <div class="do-list">${rest.map((a) => {
      const [t, c] = ACTION_TAG[a.kind] || ["", ""];
      const open = !!howOpen[a.id];
      return `<div class="do-row ${a.unsure ? "unsure" : ""}" data-how-id="${esc(a.id)}">
        <span class="dr-art ${c}">${actionArt(a)}</span>
        <div class="dr-text"><b>${esc(a.title)}</b><span>${esc(a.detail)}${a.why ? ` <em class="dr-why">Why: ${esc(a.why)}</em>` : ""}</span></div>
        <span class="tagk ${c}">${t}</span>
        <div class="dr-act">${howBtn(a).replace('class="how-btn"', `class="how-btn ${open ? "on" : ""}"`)}${askBtn(a)}${actionButton(a, false)}</div>
        ${howToHtml(a, open)}
      </div>`;
    }).join("")}</div>`;
}
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-ask]");
  if (!b) return;
  const ok = await copyText(b.dataset.ask);
  b.classList.add("copied");
  const old = b.innerHTML;
  b.innerHTML = ok ? "Copied. Paste it to Claude" : "Couldn't copy";
  setTimeout(() => { b.classList.remove("copied"); b.innerHTML = old; }, 1800);
});

// the guide's next steps after the one in "Do this next"
function drawGuideNext() {
  const steps = S.next || [];
  const top = steps.find((x) => x.status === "now") || steps[0];
  const rest = steps.filter((x) => x !== top).slice(0, 5);
  $("nw-guide").innerHTML = `<div class="card-head"><h2>Then in the guide</h2><span class="hint">${esc(actTitle(S.act).replace(/\s*\(.*\)/, ""))}</span></div>
    ${rest.length ? `<ol class="gs">${rest.map((x) => `<li class="${x.status}" title="${esc(x.text)}">
      ${x.auto ? '<span class="check auto"></span>' : `<button class="check" data-step="${esc(x.id)}" data-done="true" title="Mark done"></button>`}
      ${kindIcon(x)}<span class="gs-t">${esc(shortOf(x))}</span>${whenChip(x)}</li>`).join("")}</ol>`
      : `<p class="empty">That's every step for this act.</p>`}`;
}

// total experience for each level (PoE2 uses the PoE1 table); index = level
const XP = [0, 0, 525, 1760, 3781, 7184, 12186, 19324, 29377, 43181, 61693, 85990, 117506, 157384, 207736, 269997,
  346462, 439268, 551295, 685171, 843709, 1030734, 1249629, 1504995, 1800847, 2142652, 2535122, 2984677, 3496798,
  4080655, 4742836, 5490247, 6334393, 7283446, 8384398, 9541110, 10874351, 12361842, 14018289, 15859432, 17905634,
  20171471, 22679999, 25456123, 28517857, 31897771, 35621447, 39721017, 44225461, 49176560, 54607467, 60565335,
  67094245, 74247659, 82075627, 90631041, 99984974, 110197515, 121340161, 133497202, 146749362, 161191120,
  176922628, 194049893, 212684946, 232956711, 255001620, 278952403, 304972236, 333233648, 363906163, 397194041,
  433312945, 472476370, 514937180, 560961898, 610815862, 664824416, 723298169, 786612664, 855129128, 929261318,
  1009443795, 1096169525, 1189918242, 1291270350, 1400795257, 1519130326, 1646943474, 1784977296, 1934009687, 2094900291];
// how far into the current level you are, 0 to 1, or null without live data
function xpFrac() {
  const x = S.live?.xp, l = S.level;
  if (x == null || !l || l >= XP.length - 1 || x < XP[l]) return null;
  return Math.min(1, (x - XP[l]) / (XP[l + 1] - XP[l]));
}

function drawActProgress() {
  const a = actData(S.act);
  const [lo, hiRaw] = a.level_range;
  const hi = hiRaw || lo + 10, lvl = S.level || lo, xf = xpFrac();
  const frac = (v) => Math.max(0, Math.min(1, (v - lo) / (hi - lo)));
  const R = 64, C = 2 * Math.PI * R, SWEEP = 0.75;   // a 270 degree ring
  const pt = (f) => { const ang = (135 + 270 * f) * Math.PI / 180; return [80 + R * Math.cos(ang), 80 + R * Math.sin(ang)]; };
  const marks = a.steps.filter((x) => (x.trigger?.level || x.min_level) > lo && (x.trigger?.level || x.min_level) < hi);
  const done = S.act_steps.filter((x) => x.status === "done").length;
  const zonesSeen = S.visited.filter((v) => a.zones.some((z) => z.area_id === v)).length;
  const t = S.gap.tree;
  $("act-progress").innerHTML = `
    <div class="ring-wrap">
      <svg viewBox="0 0 160 160" class="ring">
        <circle cx="80" cy="80" r="${R}" class="ring-bg" stroke-dasharray="${C * SWEEP} ${C}" transform="rotate(135 80 80)"/>
        <circle cx="80" cy="80" r="${R}" class="ring-fg" stroke-dasharray="${(C * SWEEP * frac(lvl + (xf || 0))).toFixed(2)} ${C}" transform="rotate(135 80 80)"/>
        ${marks.map((m) => { const l = m.trigger?.level || m.min_level; const [x, y] = pt(frac(l)); return `<circle cx="${x}" cy="${y}" r="5" class="ring-mark ${m.min_level ? "gate" : ""} ${lvl >= l ? "hit" : ""}"><title>Level ${l}: ${esc(shortOf(m))}</title></circle>`; }).join("")}
        <text x="80" y="82" class="ring-num">${lvl}</text>
        <text x="80" y="104" class="ring-sub">of ${hiRaw ?? "?"}</text>
      </svg>
      <div class="ring-act">${esc(a.title.replace(/\s*\(.*\)/, ""))}</div>
    </div>
    ${xf != null ? `<div class="xp-line" title="${(S.live.xp - XP[lvl]).toLocaleString()} of ${(XP[lvl + 1] - XP[lvl]).toLocaleString()} experience"><span class="xp-bar"><i style="width:${(xf * 100).toFixed(1)}%"></i></span><span>${Math.floor(xf * 100)}% to level ${lvl + 1}</span></div>` : ""}
    <div class="mini-stats">
      <div title="Guide steps done this act"><svg viewBox="0 0 20 20"><path d="M4 10l4 4 8-8"/></svg><b>${done}/${S.act_steps.length}</b></div>
      <div title="Zones seen this act"><svg viewBox="0 0 20 20"><path d="M10 18s6-5.2 6-10a6 6 0 10-12 0c0 4.8 6 10 6 10z"/></svg><b>${zonesSeen}/${a.zones.length}</b></div>
      <div title="Guide tree points taken"><svg viewBox="0 0 20 20"><circle cx="10" cy="4" r="2"/><circle cx="4" cy="15" r="2"/><circle cx="16" cy="15" r="2"/><path d="M10 6v4l-5 4m5-4l5 4"/></svg><b>${t.guide_points ? `${t.have}/${t.guide_points}` : "-"}</b></div>
    </div>`;
}

const PIN_SVG = {
  gear: KIND_SVG.gear, level: KIND_SVG.level, ascendancy: KIND_SVG.ascendancy, tip: KIND_SVG.tip, quest: KIND_SVG.quest,
  gate: '<svg viewBox="0 0 20 20"><path d="M10 2l7 3v5c0 4-3 7-7 8-4-1-7-4-7-8V5z"/></svg>',
};
function pinIcon(st, cls) {
  const art = st.kind === "gem" && st.gem ? skillArt(st.gem) : null;
  return art ? `<img src="${icon(art)}" alt="">` : PIN_SVG[cls] || PIN_SVG.tip;
}
function drawRoute() {
  const a = actData(S.act);
  if (!a.zones.length) { $("route").innerHTML = `<p class="empty">No zones for this act in the guide yet.</p>`; return; }
  // a zone the guide doesn't list yet (new in this game version): put it in by area level
  let zones = a.zones;
  const [rlo, rhi] = a.level_range;
  const sideArea = S.area_act == null && S.area_id && !/^(Hideout|Map)/i.test(S.area_id) && S.area_level >= rlo && S.area_level <= (rhi || 99);
  if (S.area_id && (S.area_act === a.act || sideArea) && !zones.some((z) => z.area_id === S.area_id)) {
    zones = [...zones];
    const at = zones.findIndex((z) => !z.town && z.area_level > (S.area_level || 0));
    zones.splice(at < 0 ? zones.length : at, 0, { area_id: S.area_id, name: S.zone || S.area_id, area_level: S.area_level, extra: true, side: sideArea });
  }
  const hereIdx = zones.findIndex((z) => z.area_id === S.area_id);
  const pinsAt = {};
  const add = (zid, p) => (pinsAt[zid] = pinsAt[zid] || []).push(p);
  a.steps.forEach((st) => {
    if (st.trigger?.area_id) add(st.trigger.area_id, { st, cls: st.kind });
    if (st.before_zone) add(st.before_zone, { st, cls: "gate" });
    if (st.trigger?.level) {
      const z = a.zones.find((z) => !z.town && z.area_level >= st.trigger.level) || a.zones[a.zones.length - 1];
      add(z.area_id, { st, cls: st.kind });
    }
  });
  $("route").innerHTML = `<div class="track-line">${zones.map((z, i) => {
    const passed = S.visited.includes(z.area_id) || (hereIdx >= 0 && i < hereIdx);
    const here = z.area_id === S.area_id;
    const pins = pinsAt[z.area_id] || [];
    return `<div class="tz ${passed ? "passed" : ""} ${here ? "here" : ""} ${z.town ? "town" : ""} ${z.extra ? "extra" : ""}" ${z.extra ? 'title="Not in the guide\'s zone list yet"' : ""}>
      <div class="tz-pins">${pins.map((p) => `<span class="tpin ${p.cls} ${stepStatus(p.st.id) === "done" ? "done" : ""}" title="${esc(shortOf(p.st))}">${pinIcon(p.st, p.cls)}</span>`).join("")}</div>
      <div class="tz-dot">${here ? '<span class="you">You</span>' : ""}</div>
      <div class="tz-name">${esc(z.name)}</div>
      <div class="tz-lvl">${z.town ? "town" : z.side ? "side area" : z.area_level}</div>
    </div>`;
  }).join("")}</div>`;
  const real = zones.filter((z) => !z.town), at = real.findIndex((z) => z.area_id === S.area_id);
  $("route-title").textContent = `Act ${a.act} route`;
  $("route-pos").innerHTML = at >= 0 ? `Zone <b>${at + 1}</b> of ${real.length}` : `${real.length} zones`;
}

const ownsGem = (skill) => S.owned.gems.includes(skill);
const ownsSup = (skill, sup) => S.owned.supports.includes(`${skill}/${sup}`);
const tracked = () => S.owned.gems.length > 0 || S.owned.nodes.length > 0;

// ---------- your build at a glance ----------
function drawBuildCards() {
  const a = actData(S.act), lv = (S.live && S.live.gem_levels) || {};
  const gems = a.gems;
  const haveN = gems.filter((g) => ownsGem(g.skill)).length;
  const supT = gems.reduce((n, g) => n + g.supports.length, 0);
  const supN = gems.reduce((n, g) => n + g.supports.filter((sp) => ownsSup(g.skill, sp)).length, 0);
  $("nw-skills").innerHTML = `<div class="b-head"><h2>Skills</h2><span class="b-num">${haveN}<small>/${gems.length}</small></span></div>
    <div class="b-gems">${gems.map((g) => { const has = ownsGem(g.skill); return `<span class="bg ${has ? "on" : ""}" title="${esc(g.skill)}${has ? "" : " (missing)"}">
      <span class="bg-hex">${img(skillArt(g.skill), g.skill, "gemph")}${has && lv[g.skill] ? `<i class="bg-lv">${lv[g.skill]}</i>` : ""}</span>
      <span class="bg-dots">${g.supports.map((sp) => `<i class="${ownsSup(g.skill, sp) ? "on" : ""}"></i>`).join("")}</span></span>`; }).join("")}</div>
    <div class="b-foot"><span>${supN}/${supT} supports</span><span class="b-go">Open</span></div>`;

  const t = S.gap.tree, pct = t.guide_points ? Math.round((100 * t.have) / t.guide_points) : 0;
  $("nw-tree").innerHTML = `<div class="b-head"><h2>Passive tree</h2><span class="b-num">${t.have}<small>/${t.guide_points || "-"}</small></span></div>
    <span class="meter"><span style="width:${pct}%"></span></span>
    <div class="b-nodes">${t.next.slice(0, 3).map((n, i) => `<span class="bn ${n.notable ? "big" : ""}" title="${esc((n.stats || []).join("\n"))}"><i>${i + 1}</i>${esc(n.name)}</span>`).join("") || '<span class="hint">Every guide point taken</span>'}</div>
    <div class="b-foot"><span>Next points in the guide's order</span><span class="b-go">Open</span></div>`;

  const gear = (S.live && S.live.gear) || {};
  const SL = [["Weapon 1", "Main hand"], ["Weapon 2", "Off hand"], ["Helmet", "Helmet"], ["Body Armour", "Body"], ["Gloves", "Gloves"],
    ["Boots", "Boots"], ["Amulet", "Amulet"], ["Ring 1", "Ring"], ["Ring 2", "Ring"], ["Belt", "Belt"]];
  const white = SL.filter(([k]) => gear[k]?.rarity === "Normal").length, empty = SL.filter(([k]) => !gear[k]).length;
  const artFor = (it) => (typeof BASE_BY_NAME !== "undefined" && BASE_BY_NAME[it.base]?.a) ? icon(BASE_BY_NAME[it.base].a) : null;
  $("nw-gear").innerHTML = `<div class="b-head"><h2>Gear</h2><span class="b-num">${SL.length - empty}<small>/${SL.length}</small></span></div>
    <div class="b-slots">${SL.map(([k, label]) => { const it = gear[k], art = it && artFor(it);
      return `<span class="bs ${it ? (it.rarity || "").toLowerCase() : "none"}" title="${esc(label)}: ${esc(it ? `${it.base} (${it.rarity})` : "empty")}">${art ? `<img src="${art}" alt="">` : `<i>${esc(it ? it.base : label)}</i>`}</span>`; }).join("")}</div>
    <div class="b-foot"><span>${Object.keys(gear).length ? `${white} white, ${empty} empty` : "Start the game to see your gear"}</span><span class="b-go">Open</span></div>`;
}

function chain(skills) {
  return `<div class="chain">${skills.map((s, i) => `${i ? '<span class="arrow">&rsaquo;</span>' : ""}<span class="c">${img(skillArt(s), s, "gemph")}${esc(s)}</span>`).join("")}</div>`;
}
function iconChain(skills) {
  return `<div class="ichain">${skills.map((s, i) => `${i ? '<span class="ia"></span>' : ""}<span class="ic" title="${esc(s)}">${img(skillArt(s), s, "gemph")}</span>`).join("")}</div>`;
}
function drawPlaystyle() {
  const p = actData(S.act).playstyle;
  $("rule-info").innerHTML = infoBtn(G.steps.golden_rule, "Golden rule");
  $("playstyle").innerHTML = p ? `
    <div class="rot"><div class="rot-h">Packs ${infoBtn(p.clear_note)}</div>${iconChain(p.clear)}</div>
    <div class="rot"><div class="rot-h">Bosses ${infoBtn(p.boss_note)}</div>${iconChain(p.boss)}</div>` : `<p class="empty">No rotation for this act in the guide yet.</p>`;
}

PAGES.push(() => { drawDo(); drawGuideNext(); drawActProgress(); drawRoute(); drawBuildCards(); drawPlaystyle(); });
