// ---------- the guide author's text for each act ----------
// poe2helper/guide_sections.py reads it from the guide and stores it as steps.json acts[].sections:
// what to do on arrival, the level-up and currency order, the rotation for packs and bosses,
// a line per skill, what to look for on each gear slot, and why each tree node.
// These helpers and drawings are shared by the Now, Skills, Gear and Guide pages.

// an act with no gems yet is the author's placeholder text, so it counts as empty
const actSec = (n) => { const s = actData(n)?.sections; return s && !s.draft ? s : null; };
// the act whose gems apply at act n: act 5's placeholder has none yet, so it uses act 4's
// actData already swaps in the guide tab that applies (your level's stage, or the one you picked)
const setupData = (n) => actData(n)?.gems?.length ? actData(n)
  : allStages().filter((x) => x.act <= n && x.gems.length).sort((x, y) => y.act - x.act)[0] || actData(n);
// the newest act at or before n that has this part (act 5 reuses act 4's currency order, say)
function secUpTo(n, pick) {
  for (const a of allStages().filter((x) => x.act <= n).sort((x, y) => y.act - x.act)) {
    const v = a.sections && !a.sections.draft && pick(a.sections);
    if (v && (!Array.isArray(v) || v.length)) return v;
  }
  return null;
}
const levelOrderFor = (n) => secUpTo(n, (s) => s.upgrades?.level_order) || G.steps.gem_upgrade_priority || [];
const currencyFor = (n) => secUpTo(n, (s) => s.upgrades?.currency) || [];
const gearFocusFor = (n) => secUpTo(n, (s) => s.gear?.slots) || G.assets?.gear_priorities || [];
// skills the author calls optional by act n (Duplicity: "only once you're comfortable with the rest")
const optionalFor = (n) => new Set(allStages().filter((a) => a.act <= n && a.sections && !a.sections.draft).flatMap((a) => a.sections.optional || []));
const skillNote = (n, skill) => secUpTo(n, (s) => s.skill_notes?.[skill]) || G.steps.skill_info?.[skill]?.what || "";

// the pack and boss rotation: the author's text first, else the hand-written playstyle
function rotationFor(n) {
  const r = secUpTo(n, (s) => (s.rotation?.pack?.length || s.rotation?.boss?.length) && s.rotation);
  if (r) return r;
  const p = actData(n).playstyle;
  if (!p) return null;
  const st = (list) => (list || []).map((s) => ({ skill: s, text: s, times: 1 }));
  return { pack: st(p.clear), boss: st(p.boss), pack_tips: p.clear_note ? [p.clear_note] : [], boss_tips: p.boss_note ? [p.boss_note] : [], if_stuck: [], tips: [] };
}

// sentence case for lines the author wrote in capitals, with skill names kept as they are
function calm(t) {
  t = String(t || "");
  const L = t.replace(/[^A-Za-z]/g, "");
  if (L.length < 8 || (L.match(/[A-Z]/g) || []).length / L.length < 0.6) return t;
  t = t.toLowerCase();
  t = t[0].toUpperCase() + t.slice(1);
  for (const name of Object.keys(G.assets?.skills || {})) t = t.replace(new RegExp(name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "ig"), name);
  return t;
}

// ---------- drawings ----------
// a rotation as numbered gem icons joined by arrows: "x2", "spam", optional steps dashed, a loop at the end
function rotSteps(steps, big = false) {
  if (!steps?.length) return "";
  const last = steps[steps.length - 1];
  return `<ol class="rq ${big ? "big" : ""}">${steps.map((s, i) => `${i ? '<li class="rq-arrow" aria-hidden="true"></li>' : ""}
    <li class="rq-step ${s.optional ? "opt" : ""} ${s.skill ? "" : "word"}" title="${esc([s.text, s.hint, s.optional ? "Optional" : ""].filter(Boolean).join(". "))}">
      <span class="rq-n">${i + 1}</span>
      ${s.skill ? `<span class="rq-ico hex">${hexGem(s.skill, null, "rq")}${s.times > 1 ? `<b class="rq-x">x${s.times}</b>` : ""}${s.spam ? `<b class="rq-x spam">spam</b>` : ""}</span>` : ""}
      <span class="rq-name">${esc(s.text)}</span>${s.hint ? `<small>${esc(s.hint)}</small>` : ""}${s.optional ? `<small>optional</small>` : ""}
    </li>`).join("")}${last.repeat ? `<li class="rq-loop" title="Then start again"><svg viewBox="0 0 20 20"><path d="M15 7a6 6 0 10.5 5M15 3v4h-4"/></svg>Repeat</li>` : ""}</ol>`;
}

const tipList = (lines, cls = "") => lines?.length ? `<ul class="pl-tips ${cls}">${lines.map((x) => `<li>${esc(calm(x))}</li>`).join("")}</ul>` : "";

// packs and bosses, each with the author's "why this order" folded away
// small duotone icons for the fold rows under a rotation
const PL_ICO = {
  why: '<svg viewBox="0 0 20 20"><circle class="d2" cx="10" cy="10" r="8"/><path class="d1" d="M9 8.6h2V15H9zM10 5a1.25 1.25 0 1 1 0 2.5A1.25 1.25 0 0 1 10 5z"/></svg>',
  stuck: '<svg viewBox="0 0 20 20"><path class="d2" d="M10 2.2l8.6 15H1.4z"/><path class="d1" d="M9.1 7.5h1.8l-.3 5.2H9.4zM10 13.8a1.1 1.1 0 1 1 0 2.2 1.1 1.1 0 0 1 0-2.2z"/></svg>',
  more: '<svg viewBox="0 0 20 20"><path class="d2" d="M2.5 4.2c2.6-1.1 5.2-1 7.5.6v12.6c-2.3-1.5-4.9-1.6-7.5-.6z"/><path class="d1" d="M17.5 4.2c-2.6-1.1-5.2-1-7.5.6v12.6c2.3-1.5 4.9-1.6 7.5-.6z"/></svg>',
};
const plSum = (ico, label, count) => `<summary><span class="pl-ico ${ico}">${PL_ICO[ico]}</span><span class="pl-lbl">${label}</span>${count ? `<span class="pl-count">${count}</span>` : ""}<i class="pl-chev" aria-hidden="true"></i></summary>`;

function rotationHtml(n, { tips = true, big = false } = {}) {
  const r = rotationFor(n);
  if (!r) return `<p class="empty">The guide has no rotation for this act yet.</p>`;
  // "if Eclipse is ready / isn't": one line of gems per case, each under its own label
  const alts = (key) => (r[key + "_alt"] || []).length > 1
    ? r[key + "_alt"].map((v) => `<div class="pl-alt"><span class="pl-when">${esc(calm(v.when))}</span>${rotSteps(v.steps, big)}</div>`).join("")
    : rotSteps(r[key], big);
  const row = (key, label, sub) => r[key]?.length ? `<div class="pl-rot">
      <div class="pl-rot-h"><b>${label}</b><span>${sub}</span></div>${alts(key)}
      ${tips && r[key + "_tips"]?.length ? `<details class="pl-fold">${plSum("why", "Why this order")}${tipList(r[key + "_tips"])}</details>` : ""}</div>` : "";
  return row("pack", "Packs", "Clearing groups of monsters")
    + row("boss", "Bosses", "Rares and bosses")
    + (tips && r.if_stuck?.length ? `<details class="pl-fold stuck">${plSum("stuck", "Boss too hard?", `${r.if_stuck.length} tip${r.if_stuck.length > 1 ? "s" : ""}`)}${tipList(r.if_stuck)}</details>` : "")
    + (tips && r.tips?.length ? `<details class="pl-fold">${plSum("more", "More from the guide")}${tipList(r.tips)}</details>` : "");
}

// which gem to level first, with your levels, then which currency goes on which gem
function levelOrderHtml(n) {
  const order = levelOrderFor(n), cur = currencyFor(n), lv = S?.live?.gem_levels || {};
  const own = new Set(S?.owned?.gems || []);
  const tips = (actSec(n)?.upgrades?.tips || []);
  if (!order.length && !cur.length) return `<p class="empty">The guide has no level-up order for this act.</p>`;
  return `${order.length ? `<ol class="lu" title="Put each uncut skill gem you don't need for a new skill into number 1 first, then 2, and so on.">${order.map((g, i) => `${i ? '<li class="rq-arrow" aria-hidden="true"></li>' : ""}
      <li class="lu-step ${own.has(g) ? "" : "missing"}" title="${own.has(g) ? "" : "You don't have this gem yet"}">
        <span class="lu-rank">${i + 1}</span><span class="lu-ico">${hexGem(g, lv[g] ?? null, "lu")}</span>
        <span class="lu-name">${esc(g)}</span></li>`).join("")}</ol>` : ""}
    ${cur.length ? `<div class="lu-cur">${cur.map((c) => `<div class="lu-cur-row">
        <span class="lu-orb">${c.count > 1 ? `<b>${c.count}x</b>` : ""}${esc(c.item)}</span><span class="lu-on">on</span>
        <span class="lu-cur-gems">${c.order.map((g, i) => `${i ? '<span class="lu-then">then</span>' : ""}<span class="lu-mini">${img(skillArt(g) || gemArt(g), g, "gemph")}${esc(g)}</span>`).join("")}</span></div>`).join("")}</div>` : ""}
    ${tips.length ? tipList(tips, "lu-tips") : ""}`;
}

// what to look for on each gear slot, first stat matters most
const FOCUS_SVG = { "Daggers (x2)": "weapon", "Rings and gloves": "ring", Amulet: "amulet", Boots: "boots", "Helmet and body armour": "helmet", Belt: "belt" };
function gearFocusHtml(n, { compact = false, only = null } = {}) {
  const slots = gearFocusFor(n).filter((s) => !only || s.slot === only);
  if (!slots.length) return `<p class="empty">The guide doesn't say what to look for yet.</p>`;
  const svg = (s) => (typeof SLOT_SVG !== "undefined" && SLOT_SVG[FOCUS_SVG[s.slot]]) || "";
  return `<div class="gf ${compact ? "compact" : ""}">${slots.map((s) => `<div class="gf-slot">
      <div class="gf-h"><span class="gf-ico">${svg(s)}</span><b>${esc(s.label || s.slot)}</b>${s.note ? `<span class="gf-note">${esc(s.note)}</span>` : ""}</div>
      <ol class="gf-stats">${(compact ? s.stats.slice(0, 3) : s.stats).map((t, i) => `<li class="${i === 0 ? "top" : ""}"><span>${i + 1}</span>${esc(t)}</li>`).join("")}</ol>
      ${!compact && s.tips?.length ? `<details class="pl-why gf-more"><summary>${s.tips.length} tip${s.tips.length > 1 ? "s" : ""}</summary>${tipList(s.tips, "gf-tips")}</details>` : ""}</div>`).join("")}</div>`;
}

// ---------- ahead of the guide (S.act_prep, poe2helper/actprep.py) ----------
// what later acts ask for that you can already do, each with its act. Once your act is done it also previews the next one.
const PREP_SVG = { socket: KIND_SVG.gem, level: KIND_SVG.level, currency: KIND_SVG.gem, gear: KIND_SVG.gear, tree: KIND_SVG.ascendancy, ascendancy: KIND_SVG.ascendancy };
function prepHtml(prep, { fold = 6 } = {}) {
  if (!prep?.items?.length) return "";
  const row = (x) => {
    const art = x.kind === "support" ? pairArt(x.for, x.name)
      : x.kind === "gem" ? img(skillArt(x.name) || gemArt(x.name), x.name, "gemph")
      : `<span class="aa-svg ${x.kind === "gear" ? "gear" : x.kind === "tree" ? "tree" : "gem"}">${PREP_SVG[x.kind] || KIND_SVG.tip}</span>`;
    const ready = x.held && x.fits;
    return `<li class="${x.now ? "now" : "later"} ${ready ? "held" : ""}"><span class="one">${art}</span><span class="pr-t">
      <span class="pr-h"><span class="pr-act">Act ${x.act}</span><b>${esc(x.title)}</b>${ready ? `<span class="tag good">In your bag</span>` : ""}${x.now ? "" : `<span class="pr-later">Not yet</span>`}</span>
      ${x.detail ? `<span class="pr-b">${esc(x.detail)}</span>` : ""}</span></li>`;
  };
  const shown = prep.items.slice(0, fold), rest = prep.items.slice(fold);
  const lv = prep.met ? levelText({ level_range: prep.level_range }) : "";
  return `<div class="sk-ahead pr ${prep.met ? "met" : ""}">
    <div class="sk-ahead-h">${prep.met ? `<svg viewBox="0 0 16 16"><path d="M3 8.5l3 3 7-7"/></svg>` : `<svg viewBox="0 0 16 16"><path d="M3 8h9M9 4.5L12.5 8 9 11.5"/></svg>`}
      <b>${esc(prep.title)}</b><span>${prep.met ? esc(lv) : "From later acts of the guide, things you can already do"}</span></div>
    <ul class="sk-ahead-list">${shown.map(row).join("")}</ul>
    ${rest.length ? `<details class="pr-more"><summary>${rest.length} more</summary><ul class="sk-ahead-list">${rest.map(row).join("")}</ul></details>` : ""}</div>`;
}
