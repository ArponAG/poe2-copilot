// page markup lives here so this file owns the whole page
$("page-gear").innerHTML = `
      <div class="page-head"><h1>Gear</h1><span id="gear-info"></span><span class="g-src" id="g-src"></span></div>
      <section class="g-next" id="g-next"></section>
      <div class="g-main">
        <div class="card g-doll-card">
          <div class="card-head"><h2>Your gear</h2><span id="g-sets"></span><span class="g-legend"><i class="lv3"></i>Matches the guide<i class="lv1"></i>Weak</span></div>
          <div class="g-inv" id="g-doll"></div>
        </div>
        <div class="card g-cmp" id="g-cmp"></div>
      </div>
      <section class="card g-trade" id="g-trade"></section>
      <section class="card g-spend" id="g-spend"></section>
      <section class="card g-focus">
        <div class="card-head"><h2 id="g-focus-title">What to look for</h2></div>
        <div class="g-headline" id="g-headline"></div>
        <div id="g-focus"></div>
      </section>
      <div class="g-own">
        <div class="card g-bag-card" id="g-bag"></div>
        <div class="card g-bag-card g-stash-card" id="g-stash"></div>
      </div>
      <div class="g-bottom">
        <div class="card g-dag-card">
          <div class="card-head"><h2>Dagger path</h2><span id="g-dag-info"></span></div>
          <div class="g-dpath" id="g-daggers"></div>
        </div>
        <div class="card g-rx-card">
          <div class="card-head"><h2>Vendor search</h2><span id="g-rx-info"></span></div>
          <button class="g-rx" id="g-copy-rx" title="Copy"><code id="g-rx"></code><span class="g-rx-btn"><svg viewBox="0 0 20 20"><rect x="7" y="7" width="10" height="10" rx="2"/><path d="M13 7V5a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2"/></svg><b>Copy</b></span></button>
        </div>
      </div>`;


// ---------- slots ----------
// slot icons, duotone: d1 is the main shape, d2 the lighter second tone
const SLOT_SVG = {
  weapon: '<svg viewBox="0 0 40 40"><path class="d2" d="M31 4.5l4.5 4.5-15.5 15.5-4.5-4.5z"/><path class="d1" d="M9.5 21.5l9 9-2.5 2.5-2.5-2.5-4.2 4.2a3 3 0 1 1-3-3l4.2-4.2-2.5-2.5z"/></svg>',
  helmet: '<svg viewBox="0 0 40 40"><path class="d2" d="M7 25c0-9 5.8-16 13-16s13 7 13 16v3H7z"/><path class="d1" d="M7 22h26v6H7zM13 28h4v5h-4zM23 28h4v5h-4z"/></svg>',
  body: '<svg viewBox="0 0 40 40"><path class="d2" d="M13 5l7 3.5L27 5l8 5.5-3.5 8-3.5-2.2V35H11V16.3l-3.5 2.2-3.5-8z"/><path class="d1" d="M17 8.6l3 1.5 3-1.5V35h-6z"/></svg>',
  gloves: '<svg viewBox="0 0 40 40"><path class="d2" d="M12 34V21l-3-8.5 3.2-1.2 3 6.7V7.5h3.4V18V6h3.4v12V7.5h3.4V20l2-5.5 3.2 1.2-3 9.8V34z"/><path class="d1" d="M12 28h16.6v6H12z"/></svg>',
  boots: '<svg viewBox="0 0 40 40"><path class="d2" d="M13 5h10v19l9.5 4.2V34H9V27.5l4-4z"/><path class="d1" d="M9 29h23.5v5H9z"/></svg>',
  belt: '<svg viewBox="0 0 40 40"><rect class="d2" x="3" y="15.5" width="34" height="9" rx="2.5"/><rect class="d1" x="16" y="12.5" width="8" height="15" rx="2"/></svg>',
  ring: '<svg viewBox="0 0 40 40"><path class="d2" d="M20 13a10.5 10.5 0 1 0 0 21 10.5 10.5 0 0 0 0-21zm0 4.5a6 6 0 1 1 0 12 6 6 0 0 1 0-12z"/><path class="d1" d="M15.5 12.5L20 6l4.5 6.5L20 15z"/></svg>',
  amulet: '<svg viewBox="0 0 40 40"><path class="d2" d="M9 5h3c0 9 3.4 13.8 8 15.6 4.6-1.8 8-6.6 8-15.6h3c0 11-4.6 17-11 19C13.6 22 9 16 9 5z"/><circle class="d1" cx="20" cy="29" r="6"/></svg>',
  offhand: '<svg viewBox="0 0 40 40"><path class="d2" d="M33 5l-3.5 8.5-15 15-3.5-3.5 15-15z"/><path class="d1" d="M9 27l4 4-3 3-4-4zM11 25l4 4-1.5 1.5-4-4z"/></svg>',
  trap: '<svg viewBox="0 0 40 40"><path class="d2" d="M11 26l3.5-13.5 5.5 6.5 5.5-6.5L29 26z"/><path class="d1" d="M7 25h26l-4.5 7.5h-17z"/></svg>',
};
const TICK = '<svg viewBox="0 0 16 16"><path d="M3 8.5l3 3 7-7"/></svg>';
const CROSS = '<svg viewBox="0 0 16 16"><path d="M4 4l8 8M12 4l-8 8"/></svg>';
// imp = how much an upgrade in this slot helps, used to rank the "upgrade next" cards
const SLOTS = [
  { key: "mainHand", name: "Main hand", pob: "Weapon 1", prio: "Daggers (x2)", svg: "weapon", area: "mh", imp: 1.3, weapon: true },
  { key: "helmet", name: "Helmet", pob: "Helmet", prio: "Helmet and body armour", svg: "helmet", area: "hm", imp: 0.6 },
  { key: "offHand", name: "Off hand", pob: "Weapon 2", prio: "Daggers (x2)", svg: "offhand", area: "oh", imp: 1.3, weapon: true },
  { key: "amulet", name: "Amulet", pob: "Amulet", prio: "Amulet", svg: "amulet", area: "am", imp: 0.7 },
  { key: "body", name: "Body armour", pob: "Body Armour", prio: "Helmet and body armour", svg: "body", area: "bd", imp: 0.7 },
  { key: "leftRing", name: "Left ring", pob: "Ring 1", prio: "Rings and gloves", svg: "ring", area: "r1", imp: 0.8, ring: true },
  { key: "rightRing", name: "Right ring", pob: "Ring 2", prio: "Rings and gloves", svg: "ring", area: "r2", imp: 0.8, ring: true },
  { key: "gloves", name: "Gloves", pob: "Gloves", prio: "Rings and gloves", svg: "gloves", area: "gl", imp: 0.8 },
  { key: "belt", name: "Belt", pob: "Belt", prio: "Belt", svg: "belt", area: "bt", imp: 0.5 },
  { key: "boots", name: "Boots", pob: "Boots", prio: "Boots", svg: "boots", area: "bo", imp: 0.9 },
  { key: "weaponSet2", name: "Weapon set 2", pob: "Weapon 1 Swap", prio: null, svg: "trap", area: "w2", imp: 0 },
];

// ---------- stat families: what a guide priority line asks for, and how an item line shows it ----------
const CATS = {
  phys: { label: "Physical damage", want: /physical/i, has: /Physical Damage/i },
  lightning: { label: "Lightning damage", want: /lightning/i, has: /Lightning Damage/i },
  coldfire: { label: "Cold or fire damage", want: /cold|fire/i, has: /(Cold|Fire) Damage/i },
  melee: { label: "Melee skill levels", want: /melee skills?/i, has: /Level of all Melee Skills/i },
  trap: { label: "Trap skill levels", want: /trap skills?|trap skill levels?/i, has: /Level of all Trap Skills/i },
  aspd: { label: "Attack speed", want: /attack speed/i, has: /Attack Speed/i },
  move: { label: "Movement speed", want: /movement speed/i, has: /Movement Speed/i },
  res: { label: "Resistances", want: /resist/i, has: /Resistance/i },
  life: { label: "Life", want: /max(imum)? life/i, has: /maximum Life/i },
  evasion: { label: "Evasion", want: /evasion/i, has: /Evasion/i },
  spirit: { label: "Spirit", want: /spirit/i, has: /to Spirit/i },
};
const CAT_CLS = { phys: "phys", lightning: "light", coldfire: "cold", melee: "gold", trap: "gold", aspd: "speed", move: "speed", res: "res", life: "life", evasion: "eva", spirit: "gold" };

// ---------- mod text: internal ids to the in-game line, from data/mods.json (tools/make_item_data.py) ----------
let MODS = {}, BASES = {}, BASE_BY_NAME = {}, MOD_FAMILY = {};
Promise.all([fetch("/data/mods.json").then((r) => r.json()).catch(() => ({})), fetch("/data/bases.json").then((r) => r.json()).catch(() => ({}))])
  .then(([m, b]) => {
    MODS = m; BASES = b;
    for (const [id, v] of Object.entries(m)) { const f = id.replace(/\d+_*$/, ""); if (v[0] && !MOD_FAMILY[f]) MOD_FAMILY[f] = v[0]; }
    // prefer the campaign bases ("Four...") when two share a name
    for (const [path, v] of Object.entries(b)) if (!BASE_BY_NAME[v.n] || /\/Four/.test(path)) BASE_BY_NAME[v.n] = v;
    gearKey = ""; if (S && G) { drawGear(); if (typeof drawBuildCards === "function") drawBuildCards(); }
  });

function fmtNum(v, d) {
  if (d && Math.abs(d) % 60 === 0) return (Math.round(v * 10) / 10).toString();
  return (Math.round(v * 100) / 100).toString();
}
function tidyId(id) {
  const words = id.replace(/\d+_*$/, "").replace(/_/g, " ").replace(/([a-z])([A-Z])/g, "$1 $2").replace(/\b(Local|Implicit|Display)\b/g, "").replace(/\s+/g, " ").trim().toLowerCase();
  return words.charAt(0).toUpperCase() + words.slice(1);
}
// one mod -> one or more readable lines
function modLines(id, values = []) {
  const shown = id.match(/ImplicitDisplay([A-Za-z]+?)\d*$/);
  if (shown) return [{ text: "Grants " + shown[1].replace(/([a-z])([A-Z])/g, "$1 $2"), raw: false }];
  const conv = id.match(/ImplicitDamageIs(\w+?)\d*$|Implicit(Cold|Fire|Lightning|Chaos)Damage\d*$/);
  if (conv && values[0] != null) return [{ text: `${values[0]}% of base damage is ${conv[1] || conv[2]}`, raw: false }];
  const tpl = (MODS[id] && MODS[id][0]) || MODS[id.replace(/_+$/, "")]?.[0] || MOD_FAMILY[id.replace(/\d+_*$/, "")];
  if (tpl) {
    const text = tpl.replace(/\{(\d+)(?:\/(-?[\d.e+]+))?\}/g, (m, i, d) => {
      const v = values[+i];
      if (v == null) return "#";
      return fmtNum(d ? v / +d : v, d ? +d : 0);
    });
    return text.split("\n").map((t) => ({ text: t, raw: false }));
  }
  const vals = values.length ? " " + values.join(" to ") : "";
  return [{ text: tidyId(id) + vals, raw: true }];
}
// a PoB sync line is either real text or "ModId 5" / "ModId 1/3"
function syncLine(line) {
  const m = String(line).match(/^([A-Za-z][A-Za-z0-9_]*?\d*_*)(?:\s+(-?[\d.]+(?:\/-?[\d.]+)*))?$/);
  if (m && !/\s/.test(m[1]) && (MODS[m[1]] || /[a-z][A-Z]/.test(m[1]))) return modLines(m[1], m[2] ? m[2].split("/").map(Number) : []);
  return [{ text: String(line), raw: false }];
}

// your item in one shape, from live memory or from the PoB sync
function myItems() {
  const live = S.live?.gear;
  const out = {};
  if (live && Object.keys(live).length) {
    for (const [slot, it] of Object.entries(live)) {
      const b = BASES[it.path] || BASE_BY_NAME[it.base] || {};
      const lines = (arr) => (arr || []).flatMap((m) => modLines(m.id, m.values));
      out[slot] = { base: it.base || b.n || "Unknown", name: it.base, rarity: it.rarity || "Normal", b,
        implicit: [...lines(it.enchant), ...lines(it.implicit)], explicit: lines(it.explicit) };
    }
    return { items: out, src: "live" };
  }
  for (const [slot, it] of Object.entries(S.build?.items || {})) {
    const b = BASE_BY_NAME[it.base] || {}, imp = [], exp = [];
    (it.mods || []).forEach((l) => (/Implicit/.test(String(l).split(" ")[0]) ? imp : exp).push(...syncLine(l)));
    out[slot] = { base: it.base, name: it.name, rarity: it.rarity || "Normal", b, implicit: imp, explicit: exp };
  }
  return { items: out, src: Object.keys(out).length ? "pob" : "none" };
}

function gearFor(n) {
  const eq = actAssets(n).equipment || {}, first = actAssets(1).equipment || {};
  const out = {};
  SLOTS.forEach((sl) => {
    if (eq[sl.key]) out[sl.key] = { item: eq[sl.key], from: n };
    else if (first[sl.key] && n !== 1) out[sl.key] = { item: first[sl.key], from: 1 };
  });
  return out;
}

// ---------- weapon sets: set 1 is the normal gear, sets 2 and 3 are the guide's swaps ----------
// imported guides keep them in weapon_sets {"2": {mainHand, offHand}}; older ones only have a hand-written weaponSet2
let gearSet = 1;
function setsFor(n) {
  const own = actAssets(n).weapon_sets || {}, ws = Object.keys(own).length || n === 1 ? own : actAssets(1).weapon_sets || {};
  const from = ws === own ? n : 1, out = {};
  // same_as: the author left this set empty here, so it's the one from an earlier tab
  for (const [k, { same_as, ...hands }] of Object.entries(ws))
    out[k] = { ...Object.fromEntries(Object.entries(hands).map(([h, it]) => [h, { item: it, from }])), ...(same_as ? { same_as } : {}) };
  const old = gearFor(n).weaponSet2;
  if (old && !out["2"]?.mainHand) out["2"] = { ...out["2"], mainHand: old };
  return out;
}
const setNums = (n) => [1, ...Object.keys(setsFor(n)).map(Number).sort()];
// the slots and guide items for the set you picked; the game only has a swap for set 2
const SWAP = { mainHand: "Weapon 1 Swap", offHand: "Weapon 2 Swap" };
function slotsNow(n) {
  if (setNums(n).length < 2) { gearSet = 1; return SLOTS; }
  if (!setNums(n).includes(gearSet)) gearSet = 1;
  const rest = SLOTS.filter((sl) => sl.key !== "weaponSet2");
  return gearSet === 1 ? rest : rest.map((sl) => sl.weapon ? { ...sl, weapon: false, set: gearSet, pob: gearSet === 2 ? SWAP[sl.key] : null } : sl);
}
function guideNow(n) {
  const g = gearFor(n);
  if (gearSet === 1) return g;
  const ws = setsFor(n)[gearSet] || {};
  return { ...g, mainHand: ws.mainHand, offHand: ws.offHand };
}

// dagger the guide wants for your level, and the next one
function daggerPlan() {
  const lvl = S.level || 1, bases = G.steps.dagger_bases || [];
  let now = -1;
  bases.forEach((d, i) => { if (lvl >= d.level) now = i; });
  return { bases, now, want: bases[now], next: bases[now + 1], lvl };
}

// ---------- compare one slot against the guide ----------
function wantLines(sl) {
  // the act's own list from the guide's text (play.js), else the guide-wide one
  // the guide's own slot name first ("Rings and gloves"), else any entry that names this slot, so other guides work too
  const word = { mainHand: /weapon|dagger|sword|mace|axe|bow|staff|spear|claw|flail|wand|sceptre/i, offHand: /off.?hand|shield|focus|quiver|weapon|dagger/i,
    helmet: /helm/i, body: /body|chest/i, gloves: /glove/i, boots: /boot/i, leftRing: /ring/i, rightRing: /ring/i, amulet: /amulet/i, belt: /belt/i }[sl.key];
  if (sl.set > 1) return { lines: [], note: "", tips: [] };  // the guide's stat list is for the main weapons
  const focus = gearFocusFor(curAct("gear"));
  const pr = focus.find((p) => p.slot === sl.prio) || (word && focus.find((p) => word.test(p.slot)));
  if (!pr) return { lines: [], note: "", tips: [] };
  const lines = pr.stats.map((text) => {
    const only = text.match(/\((gloves|boots|rings?|amulet)\)/i);
    if (only && !sl.name.toLowerCase().includes(only[1].toLowerCase().replace(/s$/, ""))) return null;
    const cats = Object.keys(CATS).filter((k) => CATS[k].want.test(text));
    return cats.length ? { text, cats } : null;
  }).filter(Boolean);
  return { lines, note: pr.from_item ? "" : pr.note || "", tips: pr.tips || [], from: pr.from_item ? pr.note : "" };
}
function checkSlot(sl, my, guideItem) {
  const { lines, note, tips } = wantLines(sl);
  const all = my ? [...my.implicit, ...my.explicit] : [];
  const hasCat = (c) => all.some((l) => CATS[c].has.test(l.text) && !/Thorns/i.test(l.text)) || (c === "evasion" && my?.b?.evasion > 0);
  const checks = lines.map((l, i) => ({ ...l, ok: !!my && l.cats.some(hasCat), w: lines.length - i }));
  const extra = [];
  if (sl.weapon) {
    const dp = daggerPlan(), idx = (b) => dp.bases.findIndex((d) => d.base === b);
    if (my && dp.want) {
      const isDagger = my.b?.c === "Dagger" || idx(my.base) >= 0;
      // a base the guide doesn't name (Moon Dagger) counts by its own level
      const behind = isDagger && (idx(my.base) >= 0 ? idx(my.base) < dp.now : (my.b?.l ?? 99) < dp.want.level);
      extra.push({ text: `${dp.want.base} or a newer dagger base`, label: dp.want.base, ok: isDagger && !behind, w: lines.length + 1, behind, isDagger });
    }
  }
  const swap = sl.key === "weaponSet2" || sl.set > 1;
  if (swap && guideItem && sl.pob) extra.push({ text: `${guideItem.name} on weapon set ${sl.set || 2}`, label: guideItem.name, ok: !!my && my.base === guideItem.name, w: 1 });
  const rows = [...extra, ...checks];
  const tot = rows.reduce((a, r) => a + r.w, 0), got = rows.reduce((a, r) => a + (r.ok ? r.w : 0), 0);
  let score = tot ? got / tot : my ? 1 : 0;
  if (my && my.rarity === "Normal" && !my.explicit.length && !swap) score = Math.min(score, 0.25);
  const level = !my ? 0 : score >= 0.67 ? 3 : score >= 0.34 ? 2 : 1;
  const hit = (t) => lines.some((l) => l.cats.some((c) => CATS[c].has.test(t) && !/Thorns/i.test(t)));
  return { rows, score, level, note, tips, hit };
}

// ---------- pick the 2 or 3 most useful upgrades ----------
function pickUpgrades(mine, guide) {
  const adv = (S.actions || []).filter((a) => a.kind === "gear");
  const cands = SLOTS.filter((sl) => sl.imp > 0).map((sl) => {
    const my = mine[sl.pob], c = checkSlot(sl, my, guide[sl.key]?.item);
    const reasons = [];
    let title = `Upgrade your ${sl.name.toLowerCase()}`, need = (1 - c.score) * sl.imp;
    if (!my) { reasons.push("Nothing equipped"); title = sl.ring ? "Wear a ring" : `Find ${sl.name.toLowerCase()}`; need = sl.imp * 1.1; }
    else {
      const dag = c.rows.find((r) => r.behind !== undefined);
      if (dag && !dag.isDagger) reasons.push("Not a dagger");
      if (dag?.behind) { reasons.push(`Old base for level ${S.level || 1}`); title = `Look for ${/^[AEIOU]/.test(dag.label) ? "an" : "a"} ${dag.label}`; need += 0.3; }
      if (my.rarity === "Normal" && !my.explicit.length) { reasons.push("White item, no mods"); need += 0.15; }
      c.rows.filter((r) => !r.ok && r.cats).slice(0, 2).forEach((r) => reasons.push("No " + CATS[r.cats[0]].label.toLowerCase()));
      if (sl.key === "boots" && c.rows.some((r) => r.cats?.includes("move") && !r.ok)) need += 0.3;
    }
    const a = adv.find((x) => x.slot === sl.pob);
    if (a) { title = a.title; need += 2; }
    const look = c.rows.filter((r) => !r.ok).map((r) => r.cats ? r.cats[0] : null).filter(Boolean);
    return { sl, my, c, title, reasons, need, look: [...new Set(look)], detail: a?.detail };
  }).sort((a, b) => b.need - a.need);
  // two empty ring slots read as one card
  const out = [];
  for (const x of cands) {
    if (x.need < 0.2 || out.length >= 3) break;
    if (x.sl.ring && !x.my && out.some((o) => o.sl.ring && !o.my)) { const o = out.find((o) => o.sl.ring); o.reasons = ["Both ring slots are empty"]; o.title = "Wear two rings"; continue; }
    out.push(x);
  }
  return out;
}

let gearSel = null, gearKey = "";
// what the page shows: redraw only when this changes
const gearStateKey = () => JSON.stringify([S.live?.gear || S.build?.items || null, S.level, curAct("gear"), (S.actions || []).filter((a) => a.kind === "gear"), S.bag_check || null, S.stash_check || null, S.stash_seen]);
const artOf = (my) => my?.b?.a ? icon(my.b.a) : null;
const rar = (my) => (my?.rarity || "none").toLowerCase();

function drawGear() {
  if (!S || !G) return;
  gearKey = gearStateKey();
  const n = curAct("gear"), guide = gearFor(n), { items: mine, src } = myItems();
  loadTargets();
  const ups = pickUpgrades(mine, guide);  // upgrades are always for the main set
  const slots = slotsNow(n), shown = guideNow(n), sets = setNums(n);
  $("g-sets").innerHTML = sets.length > 1 ? `<span class="g-sets-l">Weapon set</span><span class="g-seg g-sets">${sets.map((k) =>
    `<button class="${k === gearSet ? "on" : ""}" data-gset="${k}" title="Weapon set ${k}${k === 1 ? ", your main weapons" : k === 2 ? ", your swap" : ", another swap from the guide"}">${k}</button>`).join("")}</span>${
    setsFor(n)[gearSet]?.same_as ? `<span class="g-sets-same" title="This tab leaves weapon set ${gearSet} empty, so it keeps the one from ${esc(setsFor(n)[gearSet].same_as)}">Same as ${esc(setsFor(n)[gearSet].same_as)}</span>` : ""}` : "";
  if (!gearSel) gearSel = ups[0]?.sl.key || "mainHand";

  $("gear-info").innerHTML = infoBtn(G.assets?.gear_tip || "", "Gear tip");
  // where the gear comes from, short: the time only, the full date on hover
  const lastT = (S.live?.last_read || "").split(" ").pop()?.slice(0, 5);
  $("g-src").innerHTML = src === "live" && S.live.offline ? `<i class="dot"></i><span title="${esc(S.live.last_read || "")}">Last game read${lastT ? ` ${esc(lastT)}` : ""}</span>`
    : src === "live" ? `<i class="dot ok"></i>Live from the game`
    : src === "pob" ? `<i class="dot"></i>From your PoB save` : `<i class="dot off"></i>No gear yet. Start the game`;

  // upgrade next
  $("g-next").innerHTML = ups.length ? `<div class="g-next-head"><h2>Upgrade next</h2></div>
    <div class="g-next-row">${ups.map((u, i) => `<button class="g-up ${gearSel === u.sl.key ? "sel" : ""}" data-gslot="${u.sl.key}">
      <span class="g-up-n">${i + 1}</span>
      <span class="g-up-art ${rar(u.my)}">${artOf(u.my) ? `<img src="${artOf(u.my)}" alt="">` : SLOT_SVG[u.sl.svg]}</span>
      <span class="g-up-body">
        <span class="g-up-slot">${esc(u.sl.name)}</span><span class="g-up-title">${esc(u.title)}</span>
        <span class="g-up-why">${u.my ? `<b class="item-name ${rar(u.my)}">${esc(u.my.base)}</b>` : ""}${u.reasons.slice(0, 2).map((r) => `<span>${esc(r)}</span>`).join("")}</span>
        ${TRADE_CAT[u.sl.pob] ? `<span class="g-up-trade" data-trade-slot="${u.sl.key}">Find on trade</span>` : ""}
        ${u.look.length ? `<span class="g-up-look"><span class="g-k">Look for</span>${u.look.slice(0, 3).map((c) => `<span class="g-chip ${CAT_CLS[c]}">${esc(CATS[c].label)}</span>`).join("")}</span>` : ""}
      </span></button>`).join("")}</div>`
    : SLOTS.some((sl) => wantLines(sl).lines.length)
      ? `<div class="g-next-ok">${TICK}<span>Every slot matches what the guide asks for. Keep an eye on vendors for better ${daggerPlan().bases.length ? "dagger bases" : "bases"}.</span></div>`
      : `<div class="g-next-ok">${KIND_SVG?.tip || ""}<span>The guide gives no stats to check your gear against. Compare your items with the guide's items below.</span></div>`;

  // paper doll
  $("g-doll").innerHTML = slots.map((sl) => {
    const my = mine[sl.pob], c = checkSlot(sl, my, shown[sl.key]?.item), art = artOf(my);
    const tip = `${sl.name}: ${my ? `${my.base} (${my.rarity})` : "empty"}`;
    const q = (sl.imp > 0 || sl.key === "weaponSet2") ? "q" + c.level : "", up = sl.set ? -1 : ups.findIndex((u) => u.sl.key === sl.key);
    return `<button class="g-slot ${sl.area} ${my ? "has " + rar(my) : "empty"} ${q} ${gearSel === sl.key ? "sel" : ""}" data-gslot="${sl.key}" title="${esc(tip)}">
      ${up >= 0 ? `<span class="g-upn" title="Upgrade ${up + 1} in the list above">${up + 1}</span>` : ""}
      ${art ? `<img src="${art}" alt="">` : `<span class="g-sil">${SLOT_SVG[sl.svg]}</span>`}
      ${sl.imp > 0 || sl.key === "weaponSet2" ? `<span class="g-pips lv${c.level}" title="${my ? `Matches ${Math.round(c.score * 100)}% of what the guide wants` : "Empty"}"><i></i><i></i><i></i></span>` : ""}
      <span class="g-slot-name ${my ? rar(my) : ""}">${my ? esc(my.base) : esc(sl.name)}</span></button>`;
  }).join("");

  drawCompare(mine, shown, slots);
  drawTrade();
  drawBagGear(); drawStashGear();
  drawDaggers(mine);
  const gs = secUpTo(n, (s) => s.gear?.regex && s.gear) || {};
  $("g-rx").textContent = gs.regex || G.steps.vendor_regex || "(none in this guide)";
  $("g-rx-info").innerHTML = infoBtn(["Paste it into a vendor's search box, with the quotes.", ...(gs.regex_notes || []).filter((x) => !/quotation/i.test(x))].join(" "), "Vendor search");
  drawFocus(n);
}

// what the guide wants on every slot for this act
function drawFocus(n) {
  const g = actSec(n)?.gear || {};
  $("g-focus-title").textContent = n === S.act ? "What to look for" : `What to look for in act ${n}`;
  $("g-headline").innerHTML = g.headline ? `${KIND_SVG.tip}<span>${esc(calm(g.headline))}</span>` : "";
  $("g-headline").style.display = g.headline ? "" : "none";
  $("g-focus").innerHTML = gearFocusHtml(n);
}

// ---------- gear in your bag: equip, identify, wait or sell (poe2helper/bagcheck.py) ----------
const BAG_TAG = { equip: ["Equip", "ok"], identify: ["Identify", "info"], wait: ["Later", "warn"], sell: ["Sell", "off"] };
function drawBagGear() {
  const rows = S.bag_check || [];
  if (S.live?.read_at && !S.bag_check) { $("g-bag").innerHTML = `<div class="card-head"><h2>In your bag</h2></div><div class="hint">Restart the web UI to turn on the bag check.</div>`; return; }
  if (!S.live?.read_at) { $("g-bag").innerHTML = `<div class="card-head"><h2>In your bag</h2></div><div class="hint">Start the game and this lists the gear you carry.</div>`; return; }
  const n = rows.filter((r) => r.verdict === "equip").length;
  $("g-bag").innerHTML = `<div class="card-head"><h2>In your bag</h2><span class="hint">${rows.length ? (n ? `${n} to equip` : "Nothing to equip") : ""}</span></div>
    ${rows.length ? `<div class="g-bag-list">${rows.map((r) => {
      const b = BASES[r.path] || BASE_BY_NAME[r.base] || {}, [t, c] = BAG_TAG[r.verdict] || ["", ""];
      return `<div class="g-bag-row ${r.verdict}">
        <span class="g-bag-art ${(r.rarity || "normal").toLowerCase()}">${b.a ? `<img src="${icon(b.a)}" alt="">` : ""}</span>
        <span class="g-bag-text"><b class="item-name ${(r.rarity || "normal").toLowerCase()}">${esc(r.base)}</b><span>${esc(r.detail)}</span></span>
        ${["equip", "identify", "wait"].includes(r.verdict) ? whereGrid(r.pos, r.grid) || "<span></span>" : "<span></span>"}
        <span class="g-bag-tag ${c}">${t}</span></div>`;
    }).join("")}</div>` : `<div class="hint">No gear in your bag.</div>`}`;
}

// ---------- gear in stash tabs you've opened ----------
function drawStashGear() {
  const rows = S.stash_check || [], tabs = S.stash_seen || 0;
  const head = `<div class="card-head"><h2>In your stash</h2><span class="hint">${tabs ? `${tabs} tab${tabs === 1 ? "" : "s"} checked` : ""}</span>${stashButtons(tabs)}</div>`;
  if (!tabs) {
    $("g-stash").innerHTML = head + `<div class="g-stash-empty"><span class="hw-ico">${HW_ICON.town}</span>
      <div><b>Open your stash in town</b><span>Open each tab once, then press Check now.</span></div></div>`;
    return;
  }
  $("g-stash").innerHTML = head + (rows.length ? `<div class="g-bag-list">${rows.map((r) => {
      const b = BASES[r.path] || BASE_BY_NAME[r.base] || {}, [t, c] = BAG_TAG[r.verdict] || ["", ""];
      return `<div class="g-bag-row ${r.verdict}">
        <span class="g-bag-art ${(r.rarity || "normal").toLowerCase()}">${b.a ? `<img src="${icon(b.a)}" alt="">` : ""}</span>
        <span class="g-bag-text"><b class="item-name ${(r.rarity || "normal").toLowerCase()}">${esc(r.base)}</b><span>${esc(r.detail)}${r.seen_at ? ` <i class="g-seen">At ${whereText(r.pos) || "a spot"} of the tab you opened ${esc(r.seen_at.slice(5))}</i>` : ""}</span></span>
        ${whereGrid(r.pos, r.grid) || "<span></span>"}
        <span class="g-bag-tag ${c}">${r.verdict === "equip" ? "Wear it" : t}</span></div>`;
    }).join("")}</div>` : `<div class="hint">Nothing in the tabs you opened beats what you wear. Open more tabs to check them too.</div>`);
}

function itemCard(my, c) {
  if (!my) return `<div class="g-empty">Nothing equipped</div>`;
  const b = my.b || {}, base = [];
  if (b.dmg) base.push(`${b.dmg[0]} to ${b.dmg[1]} physical`);
  if (b.aps) base.push(`${b.aps} attacks per second`);
  if (b.crit) base.push(`${b.crit}% crit`);
  ["armour", "evasion", "energy_shield"].forEach((k) => b[k] && base.push(`${b[k]} ${k === "energy_shield" ? "energy shield" : k}`));
  const line = (l) => `<div class="g-ml ${l.raw ? "raw" : ""} ${c.hit(l.text) ? "hit" : ""}">${esc(l.text)}</div>`;
  return `<div class="g-tc ${rar(my)}">
    <div class="g-tc-name"><span>${esc(my.name && my.name !== my.base ? my.name : my.base)}</span>${my.name && my.name !== my.base ? `<small>${esc(my.base)}</small>` : `<small>${esc(my.rarity)}</small>`}</div>
    <div class="g-tc-body">
      ${artOf(my) ? `<div class="g-tc-art"><img src="${artOf(my)}" alt=""></div>` : ""}
      ${base.length ? `<div class="g-tc-base">Base ${esc(base.join(", "))}</div>` : ""}
      ${my.implicit.length ? `<div class="g-tc-imp">${my.implicit.map(line).join("")}</div>` : ""}
      ${my.implicit.length && my.explicit.length ? `<div class="g-tc-sep"></div>` : ""}
      ${my.explicit.length ? `<div class="g-tc-mods">${my.explicit.map(line).join("")}</div>` : `<div class="g-tc-none">No mods</div>`}
    </div></div>`;
}
function guideCard(it, from, n) {
  if (!it) return "";
  return `<div class="g-tc guide ${it.unique ? "unique" : it.icon ? "magic" : "normal"}">
    <div class="g-tc-name"><span>${esc(it.name)}</span><small>Guide item${from !== n ? `, act ${from}` : ""}</small></div>
    <div class="g-tc-body">
      ${it.icon ? `<div class="g-tc-art sm"><img src="${icon(it.icon)}" alt=""></div>` : ""}
      ${(it.mods || []).length ? `<div class="g-tc-mods">${it.mods.map((m) => `<div class="g-ml">${esc(m)}</div>`).join("")}</div>` : ""}
      ${it.note ? `<div class="g-tc-note">${esc(it.note)}</div>` : ""}
    </div></div>`;
}

// ---------- your numbers against what's fair for your level (webui.py gear_targets) ----------
let gTargets = null, gTargetsAt = 0;
function loadTargets() {
  if (Date.now() - gTargetsAt < 20000) return;
  gTargetsAt = Date.now();
  fetch("/api/gear/targets").then((r) => r.json()).then((t) => {
    const changed = JSON.stringify(t) !== JSON.stringify(gTargets);
    gTargets = t;
    if (changed && location.hash.startsWith("#gear")) { gearKey = ""; drawGear(); }
  }).catch(() => {});
}
// how much of a stat an item's mod lines give, read from their text
const MEASURE = {
  life: { label: "Life", unit: "", rx: [[/\+(\d+) to maximum Life/i, 1]] },
  res: { label: "Elemental resistances", unit: "%", rx: [[/\+(\d+)% to (?:Fire|Cold|Lightning) Resistance/i, 1], [/\+(\d+)% to all Elemental Resistances/i, 3], [/\+(\d+)% to (?:Fire|Cold|Lightning) and (?:Fire|Cold|Lightning) Resistances/i, 2]] },
  move: { label: "Movement speed", unit: "%", rx: [[/(\d+)% increased Movement Speed/i, 1]] },
  aspd: { label: "Attack speed", unit: "%", rx: [[/(\d+)% increased Attack Speed/i, 1]] },
  evasion: { label: "Evasion", unit: "%", rx: [[/(\d+)% increased Evasion Rating/i, 1], [/(\d+)% increased Evasion Rating and Energy Shield/i, 1]] },
  melee: { label: "Melee skill levels", unit: "", rx: [[/\+(\d+) to Level of all Melee Skills/i, 1]] },
  trap: { label: "Trap skill levels", unit: "", rx: [[/\+(\d+) to Level of all Trap Skills/i, 1]] },
  spirit: { label: "Spirit", unit: "", rx: [[/\+(\d+) to Spirit/i, 1]] },
  phys_pct: { label: "% physical damage", unit: "%", rx: [[/(\d+)% increased Physical Damage/i, 1]] },
};
function measure(lines, key) {
  let n = 0;
  for (const t of lines) for (const [rx, k] of MEASURE[key].rx) { const m = String(t).match(rx); if (m) { n += +m[1] * k; break; } }
  return n;
}
function numbersFor(sl, my, c, guideItem) {
  if (!gTargets || !my) return "";
  const T = gTargets.stats || {}, lines = [...my.implicit, ...my.explicit].map((l) => l.text), gl = guideItem?.mods || [];
  const keys = [...new Set(c.rows.flatMap((r) => r.cats || []))].map((k) => (sl.weapon && k === "phys" ? "phys_pct" : k)).filter((k) => MEASURE[k] && T[k])
    .filter((k) => !(k === "evasion" && ["helmet", "body", "gloves", "boots"].includes(sl.key)));  // there the guide means an evasion base: the line below checks it
  const rows = keys.map((k) => {
    const have = measure(lines, k), t = T[k], g = measure(gl, k), u = MEASURE[k].unit;
    const st = have >= t.good ? "good" : have >= t.min ? "ok" : "low";
    return { label: MEASURE[k].label, have: `${have}${u}`, min: `${t.min}${u}`, good: `${t.good}${u}+`, guide: g ? `${g}${u}` : "",
      st, gap: st === "good" ? "" : st === "ok" ? `${t.good - have}${u} short of good` : `${t.min - have}${u} below`, f: Math.min(1, have / t.good) };
  });
  // weapons: damage per second against a plain copy of the guide's base for your level
  const D = gTargets.dps || {}, dps = D.have?.[sl.pob];
  if (sl.weapon && dps != null && D.min) {
    const st = dps >= D.good ? "good" : dps >= D.min ? "ok" : "low";
    rows.unshift({ label: "Damage per second", have: String(Math.round(dps)), min: String(D.min), good: `${D.good}+`, guide: "", st,
      gap: st === "good" ? "" : st === "ok" ? `${Math.round(D.good - dps)} short of good` : `${Math.round(D.min - dps)} below`, f: Math.min(1, dps / D.good),
      tip: `A plain ${D.base} does about ${Math.round(D.min / 1.1)}. Fine is 10% more than that, good is 40% more.` });
  }
  // armour pieces: the defence type your class wants
  let def = "";
  const DF = gTargets.defence, armour = ["helmet", "body", "gloves", "boots"].includes(sl.key);
  if (armour && DF && my.b) {
    const has = [["ev", "evasion"], ["ar", "armour"], ["es", "energy_shield"]].filter(([, f]) => my.b[f] > 0).map(([k]) => k);
    const names = { ev: "Evasion", ar: "Armour", es: "Energy shield" };
    const ok = has.includes(DF.want);
    def = `<div class="g-num-def ${ok ? "good" : "low"}">${ok ? TICK : CROSS}<span>${ok ? `${esc(names[DF.want])} base, the right type for your class`
      : `${esc(has.map((k) => names[k]).join(" and ") || "No defence")} base. The guide wants ${esc(DF.label.toLowerCase())}`}</span></div>`;
  }
  if (!rows.length && !def) return "";
  const word = { good: "Good", ok: "Fine", low: "Too low" };
  return `<div class="g-nums">
    <div class="g-nums-h"><h3>Your numbers at level ${gTargets.level}</h3>${infoBtn("Fine matches the Cheap preset, Good the Solid one.", "How these are set")}</div>
    ${rows.length ? `<div class="g-num-grid"><span class="g-num-hd">Stat</span><span class="g-num-hd">You</span><span class="g-num-hd">Fine</span><span class="g-num-hd">Good</span><span class="g-num-hd"></span>
      ${rows.map((r) => `<span class="g-num-l" ${r.tip ? `title="${esc(r.tip)}"` : ""}>${esc(r.label)}${r.guide ? `<small>Guide's item: ${esc(r.guide)}</small>` : ""}</span>
        <span class="g-num-v ${r.st}"><b>${esc(r.have)}</b><span class="g-num-bar"><i style="width:${Math.round(r.f * 100)}%"></i></span></span>
        <span class="g-num-t">${esc(r.min)}</span><span class="g-num-t">${esc(r.good)}</span>
        <span class="g-num-s ${r.st}">${word[r.st]}${r.gap ? `<small>${esc(r.gap)}</small>` : ""}</span>`).join("")}</div>` : ""}
    ${def}</div>`;
}

function drawCompare(mine, guide, slots = SLOTS) {
  const n = curAct("gear"), sl = slots.find((x) => x.key === gearSel) || slots[0];
  const my = mine[sl.pob], got = guide[sl.key], c = checkSlot(sl, my, got?.item);
  // a guide item of another weapon type (a Trap where you hold a Dagger) is worth saying first
  const norm = (x) => String(x || "").toLowerCase().replace(/[^a-z]/g, "");
  const wantCls = got?.item?.cls, myCls = BASE_BY_NAME[my?.base]?.c;
  const otherType = wantCls && myCls && norm(wantCls) !== norm(myCls) ? BASE_BY_NAME[got.item.name]?.c || got.item.name : "";
  const verdict = sl.set && !sl.pob ? ["warn", "Guide only"] : !got?.item && sl.set ? ["warn", "Not in this set"] : !my ? ["bad", "Empty slot"] : otherType ? ["warn", "Other item type"] : c.level === 3 ? ["good", "Good match"] : c.level === 2 ? ["warn", "Partial match"] : ["bad", "Weak"];
  $("g-cmp").innerHTML = `
    <div class="g-cmp-head"><span class="g-cmp-ico">${SLOT_SVG[sl.svg]}</span><h2>${esc(sl.name)}${sl.set ? `, set ${sl.set}` : ""}</h2>
      <span class="g-verdict ${verdict[0]}">${verdict[1]}</span>${c.note ? infoBtn(c.note) : ""}</div>
    <div class="g-cols">
      <div class="g-col"><div class="g-col-h">You have</div>${sl.set && !sl.pob ? `<div class="g-empty">The game has two weapon sets. This one is another swap the guide offers.</div>` : itemCard(my, c)}</div>
      <div class="g-col"><div class="g-col-h">Guide wants</div>
        ${wantLines(sl).from ? `<p class="hint g-from">${esc(wantLines(sl).from)}. The author wrote no stat list for this slot.</p>` : ""}
        ${otherType ? `<p class="hint">The guide uses a ${esc(otherType.replace("TrapTool", "Trap"))} here. You hold a ${esc(myCls.replace("TrapTool", "Trap"))}.</p>` : ""}
        ${c.rows.length ? `<ul class="g-checks">${c.rows.map((r, i) => `<li class="${r.ok ? "ok" : "no"}" title="${esc(r.text)}">
          <span class="g-ck">${r.ok ? TICK : CROSS}</span>
          <span class="g-ck-t">${r.cats ? `<span class="g-dots">${r.cats.map((k) => `<i class="${CAT_CLS[k]}"></i>`).join("")}</span>` : ""}<span>${esc(r.text)}</span></span>
          <span class="g-ck-n">${i + 1}</span></li>`).join("")}</ul>`
          : `<p class="hint">The guide has no stat list for this slot.</p>`}
        ${c.tips?.length ? tipList(c.tips, "g-cmp-tips") : ""}
        ${guideCard(got?.item, got?.from, n)}
      </div>
    </div>
    ${numbersFor(sl, my, c, got?.item)}`;
}

function drawDaggers(mine) {
  const dp = daggerPlan();
  const held = { [mine["Weapon 1"]?.base]: "Main", [mine["Weapon 2"]?.base]: mine["Weapon 1"]?.base === mine["Weapon 2"]?.base ? "Both" : "Off" };
  const art = (name) => BASE_BY_NAME[name]?.a ? icon(BASE_BY_NAME[name].a) : null;
  $("g-dag-info").innerHTML = infoBtn("Check vendors when you reach each level. Upgrade the weaker dagger first, and compare total damage, not only the base.");
  $("g-daggers").innerHTML = dp.bases.map((d, i) => {
    const st = i < dp.now ? "past" : i === dp.now ? "now" : i === dp.now + 1 ? "next" : "";
    const h = held[d.base];
    return `${i === dp.now + 1 ? `<div class="g-you" title="Your level"><span>Lv ${dp.lvl}</span></div>` : ""}
      <div class="g-dp ${st}" title="${esc(d.base)}, from level ${d.level}">
      <div class="g-dp-ico">${art(d.base) ? `<img src="${art(d.base)}" alt="">` : SLOT_SVG.weapon}</div>
      <div class="g-dp-name">${esc(d.base)}</div><div class="g-dp-lvl">Lv ${d.level}</div>
      ${h ? `<span class="g-dp-tag held">${h} hand</span>` : i === dp.now + 1 ? `<span class="g-dp-tag next">Next</span>` : ""}</div>`;
  }).join("") + (dp.now === dp.bases.length - 1 ? `<div class="g-you"><span>Lv ${dp.lvl}</span></div>` : "");
}

// ---------- find a better item on the trade site: presets plus your own filters (poe2helper/trade.py) ----------
const TRADE_CAT = { "Weapon 1": 1, "Weapon 2": 1, Helmet: 1, "Body Armour": 1, Gloves: 1, Boots: 1, "Ring 1": 1, "Ring 2": 1, Amulet: 1, Belt: 1 };
const TR_CURRENCY = [["exalted", "ex"], ["divine", "div"], ["chaos", "chaos"]];
const TR_RARITY = [["nonunique", "Any but unique"], ["rare", "Rare"], ["magic", "Magic"], ["unique", "Unique"]];
const TR_SORT = [["score", "Best"], ["value", "Per ex"], ["price", "Cheapest"]];
let trPlans = {}, trBusy = "", trMsg = {}, trPicks = {}, trOpen = {}, trFound = {}, trCheck = null, trCheckIn = { text: "", price: "" }, trLimits = null, tradeLeagues = [],
  tradeLeague = localStorage.getItem("tradeLeague") || "";
let trSortBy = JSON.parse(localStorage.getItem("tradeSortBy") || "{}");  // what the trade site lists first, per slot
const sortByFor = (sl, p) => trSortBy[sl.pob] ?? p?.sorts?.[0]?.[0] ?? "";
let trOpts = JSON.parse(localStorage.getItem("tradeOpts") || "{}");  // budget, currency, instant, rarity, sort: kept between slots
if (!TR_CURRENCY.some(([v]) => v === trOpts.currency)) trOpts.currency = "exalted";
fetch("/api/trade/leagues").then((r) => r.json()).then((d) => { tradeLeagues = d.leagues || []; if (!tradeLeague) tradeLeague = tradeLeagues[0] || ""; drawTrade(); }).catch(() => {});
const loadLimits = () => fetch("/api/trade/limits").then((r) => r.json()).then((d) => { trLimits = d; drawTrade(); }).catch(() => {});
loadLimits();
setInterval(() => { if (trLimits?.blocked_for) loadLimits(); }, 30000);  // count a block down
function tradeCats(sl) {
  const cats = [...new Set(wantLines(sl).lines.flatMap((l) => l.cats))];
  return cats.length ? cats : ["life", "res"];
}
const trSlot = () => SLOTS.find((x) => x.key === gearSel) || SLOTS[0];
async function loadPlan(sl, tier = "cheap") {
  const p = await post("/api/trade/plan", { slot: sl.pob, cats: tradeCats(sl), tier, league: tradeLeague }).catch((e) => ({ error: String(e) }));
  trPlans[sl.pob] = p;
  return p;
}
const trDefence = (p) => p.useDefence === false ? null : p.defence;
// the link search: the budget in exalted value covers listings in any currency
function trBody(p) {
  const ex = (trOpts.currency || "exalted") === "exalted";
  return { category: p.category, rows: p.rows, count: p.count, level_max: p.level_max, defence: trDefence(p), sort_by: sortByFor(trSlot(), p) || null,
    price_max: trOpts.price || null, currency: trOpts.price && !ex ? trOpts.currency : null, instant: !!trOpts.instant,
    rarity: trOpts.rarity || "nonunique", league: tradeLeague };
}
// searches a ranking costs: one per price range (bands_for in trade.py)
function rankCost() {
  const b = trOpts.price ? (trOpts.currency === "exalted" ? trOpts.price : 99) : 0;
  return !b || b <= 1 ? 1 : b <= 4 ? 2 : b <= 16 ? 3 : 4;
}
// opens the tab first (so pop-up blockers allow it), then points it at the search
async function openUrl(get) {
  const w = window.open("about:blank", "_blank");
  const r = await get().catch((e) => ({ error: String(e) }));
  if (r.url && w) w.location = r.url;
  else if (r.url) window.open(r.url, "_blank");
  else w?.close();
  return r;
}
const openTrade = (p) => openUrl(() => post("/api/trade/link", trBody(p)));
// rank listings against your item: price ranges up to your budget, prices in exalted orbs (webui.py trade_pick)
function rankPicks(sl, p) {
  return post("/api/trade/pick", { slot: sl.pob, tier: p.tier, rows: p.rows, count_stats: p.count, defence: trDefence(p), level_max: p.level_max,
    instant: !!trOpts.instant, rarity: trOpts.rarity || "nonunique", league: tradeLeague, count: 20, top: 12, compact: true, ids: true,
    budget: trOpts.price || null, budget_currency: trOpts.currency || "exalted", sort_by: sortByFor(sl, p) || null }).catch((e) => ({ error: String(e) }));
}
function pickRow(x, key) {
  const open = trOpen[key], found = trFound[x.id];
  const lv = x.level ? `<span class="g-pk-tag ${x.level > (S.level || 0) ? "bad" : ""}">Lv ${x.level}</span>` : "";
  return `<tr class="g-pk-row" data-pk-open="${esc(key)}">
    <td class="g-pk-score">${x.score > 0 ? "+" : ""}${x.score}</td>
    <td><div class="g-pk-name">${esc(x.item)} ${lv}${x.corrupted ? `<span class="g-pk-tag bad">Corrupted</span>` : ""}${x.cant_wear ? `<span class="g-pk-tag bad" title="${esc(x.cant_wear)}">Can't wear</span>` : ""}${x.dps ? `<span class="g-pk-tag" title="At 20% quality, like yours here">${Math.round(x.dps)} DPS</span>` : ""}${x.ev ? `<span class="g-pk-tag" title="At 20% quality">${x.ev} evasion</span>` : ""}${x.sockets ? `<span class="g-pk-tag" title="Put a rune in it">${x.sockets} empty socket${x.sockets > 1 ? "s" : ""}</span>` : ""}</div>
      <div class="g-pk-gl"><span class="up">${esc(x.gains)}</span>${x.losses !== "none" ? `<span class="down">Loses ${esc(x.losses)}</span>` : ""}${x.cant_wear ? `<span class="down">${esc(x.cant_wear)}</span>` : ""}</div>
      ${open ? `<div class="g-pk-mods">${x.mods.split("; ").map((m) => `<div>${esc(m)}</div>`).join("")}${x.seller ? `<div class="g-pk-seller">Seller ${esc(x.seller)}</div>` : ""}</div>` : ""}</td>
    <td class="g-pk-price">${esc(x.price)}${x.ex != null && !/^[\d.]+ (Exalted|ex)$/i.test(x.price) ? `<small>${x.ex} ex</small>` : ""}</td>
    <td class="g-pk-find">${x.id ? (found?.url ? `<a class="btn sm" href="${esc(found.url)}" target="_blank" rel="noopener">Open</a>`
      : found?.error ? `<span class="error" title="${esc(found.error)}">Sold</span>`
      : `<button class="btn sm" data-pk-find="${esc(x.id)}" ${trBusy ? "disabled" : ""}>${trBusy === x.id ? "..." : "Find"}</button>`) : ""}</td></tr>`;
}
function drawPicks(r, sl) {
  if (!r) return "";
  if (r.error) return `<p class="error g-picks">${esc(r.error)}</p>`;
  const sort = trOpts.sort || "score";
  const val = (x) => sort === "value" ? -(x.per_ex ?? -1e9) : sort === "price" ? (x.ex ?? 1e9) : -x.score;
  const picks = [...(r.picks || [])].sort((a, b) => val(a) - val(b));
  const ups = picks.filter((x) => x.score > 0 && !x.cant_wear), worse = picks.filter((x) => x.score <= 0 || x.cant_wear);
  const showWorse = trOpen[`${sl.pob}:worse`];
  const rows = [...ups, ...(showWorse ? worse : [])].map((x, i) => pickRow(x, `${sl.pob}:${x.id || i}`)).join("");
  return `<div class="g-picks">
    <div class="g-picks-head"><b>${ups.length ? `${r.upgrades} upgrade${r.upgrades === 1 ? "" : "s"}` : "No upgrades"} over your ${esc(r.compared_with?.base || "empty slot")}</b>${r.compared_with?.from === "pob" ? `<span class="hint">from your last PoB sync, the game is closed</span>` : ""}
      <span class="g-seg">${TR_SORT.map(([v, t]) => `<button class="${sort === v ? "on" : ""}" data-tr-sort="${v}">${t}</button>`).join("")}</span></div>
    ${rows ? `<table class="g-pk"><tr><th></th><th>Item</th><th>Price</th><th></th></tr>${rows}</table>` : ""}
    ${worse.length ? `<button class="g-link" data-pk-open="${sl.pob}:worse">${showWorse ? "Hide" : "Show"} ${worse.length} worse</button>` : ""}
    <div class="g-picks-foot">${(r.searches || []).map((s) => `<a href="${esc(s.trade_url)}" target="_blank" rel="noopener">${esc(s.band)}</a>`).join("")}
      ${(r.notes || []).map((n) => `<span class="error">${esc(n)}</span>`).join("")}</div></div>`;
}
// paste an item copied with Ctrl+C: scored against yours, no trade search
function drawCheck() {
  const r = trCheck;
  return `<details class="g-check" ${r ? "open" : ""}><summary>Check an item you found</summary>
    <textarea id="g-check-text" rows="4" placeholder="Paste an item copied with Ctrl+C">${esc(trCheckIn.text)}</textarea>
    <div class="g-check-go"><input id="g-check-price" placeholder="Price, like 3 ex" value="${esc(trCheckIn.price)}"><button class="btn" id="g-check-btn">Check</button></div>
    ${r?.error ? `<p class="error">${esc(r.error)}</p>` : r ? `<table class="g-pk">${pickRow({ ...r.result, mods: r.item.mods.join("; ") }, "check")}</table>
      <p class="hint">Against your ${esc(r.compared_with?.base || "empty slot")}${r.too_high_level ? `. Needs level ${r.item.level}` : ""}</p>` : ""}</details>`;
}
function trAddGroup(label, list) {
  return list.length ? `<optgroup label="${esc(label)}">${list.map((x) => `<option value="${x.cat}">${esc(x.label)}</option>`).join("")}</optgroup>` : "";
}
function drawTrade() {
  const box = $("g-trade");
  if (!box || !S) return;
  const sl = trSlot();
  // trade searches are for the main set's weapons only
  if (!TRADE_CAT[sl.pob] || (sl.weapon && gearSet > 1)) { box.style.display = "none"; return; }
  box.style.display = "";
  const p = trPlans[sl.pob];
  const name = sl.weapon ? ((G.steps.dagger_bases || []).length ? "dagger" : "weapon") : sl.ring ? "ring" : sl.name.toLowerCase();
  const head = `<div class="card-head"><h2>Find ${/s$/.test(name) ? "better" : "a better"} ${esc(name)}</h2>
    ${infoBtn("On the trade site, copy the seller's whisper and paste it in game chat.", "Buying")}
    ${tradeLeagues.length > 1 ? `<select class="g-tr-league" id="g-tr-league" title="League">${tradeLeagues.map((l) => `<option ${l === tradeLeague ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>` : ""}</div>`;
  if (!p) { box.innerHTML = head + `<p class="hint">Loading...</p>`; loadPlan(sl).then(drawTrade); return; }
  if (p.error) { box.innerHTML = head + `<p class="error">${esc(p.error)}</p>`; return; }
  const statRows = p.rows.filter((r) => !["dps", "pdps", "edps"].includes(r.cat));
  const optional = statRows.filter((r) => r.on && !r.req).length;
  const msg = trMsg[sl.pob];
  const cost = rankCost(), free = trLimits?.minute, blocked = Math.ceil((trLimits?.blocked_for || 0) / 60);
  const you = p.you || {}, have = new Set(p.rows.map((r) => r.cat));
  const RES = [["fire", "Fire", "fire"], ["cold", "Cold", "cold"], ["lightning", "Lightning", "light"], ["chaos", "Chaos", "chaos"]];
  const resBits = RES.filter(([el]) => you.res?.[el]).map(([el, name, cat]) => {
    const v = you.res[el], low = v.total < v.cap;
    const shown = low ? `${v.total}/${v.cap}` : `${v.cap}/${v.cap}${v.total > v.cap ? ` (+${v.total - v.cap} spare)` : ""}`;
    return `<span class="g-mine-res ${low ? "low" : ""}" title="${v.total} before the cap">${name} ${shown}${low && !have.has(cat) ? ` <button class="g-link" data-tr-addres="${cat}" title="Add ${name.toLowerCase()} resistance to the filters">+ add</button>` : ""}</span>`;
  }).join("");
  const a = you.attrs || {};
  const youLine = resBits || you.life ? `<div class="g-mine">
      ${resBits}
      ${a.str != null ? `<span>Str ${a.str} · Dex ${a.dex} · Int ${a.int}</span>` : ""}
      ${you.life ? `<span>Life ${you.life}</span>` : ""}${you.spirit_free != null ? `<span>Spirit free ${you.spirit_free}</span>` : ""}</div>` : "";
  const sortBy = sortByFor(sl, p);
  box.innerHTML = head + youLine + `
    <div class="g-tr-bar">
      <label class="g-f"><span>Budget</span><span class="g-f-in"><input type="number" min="0" step="1" data-tr-opt="price" value="${trOpts.price ?? ""}" placeholder="any">
        <select data-tr-opt="currency">${TR_CURRENCY.map(([v, t]) => `<option value="${v}" ${trOpts.currency === v ? "selected" : ""}>${t}</option>`).join("")}</select></span></label>
      <label class="g-f"><span>Max level</span><span class="g-f-in"><input type="number" min="1" max="100" data-tr-level value="${p.level_max ?? ""}"></span></label>
      <label class="g-f"><span>Rarity</span><span class="g-f-in"><select data-tr-opt="rarity">${TR_RARITY.map(([v, t]) => `<option value="${v}" ${(trOpts.rarity || "nonunique") === v ? "selected" : ""}>${t}</option>`).join("")}</select></span></label>
      ${(p.sorts || []).length ? `<label class="g-f"><span>Sort by</span><span class="g-f-in"><select data-tr-sortby>${p.sorts.map(([v, t]) => `<option value="${v}" ${sortBy === v ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></span></label>` : ""}
      <label class="g-f g-tr-check"><span>Instant buyout</span><span class="g-f-in"><input type="checkbox" class="g-sw" data-tr-opt="instant" ${trOpts.instant ? "checked" : ""}></span></label>
    </div>
    <div class="g-seg g-tr-presets">${Object.entries(p.tiers).map(([k, t]) => `<button class="${p.tier === k ? "on" : ""}" data-tr-tier="${k}">${esc(t.label)}</button>`).join("")}</div>
    <p class="hint g-tr-note">${esc(p.tiers[p.tier]?.note || "")}${p.tier === "guide" && p.guide_item ? ` (${esc(p.guide_item)})` : ""}</p>
    <table class="g-tr-stats">
      <tr><th></th><th>${sl.weapon ? "Damage" : "Stat"}</th><th>You</th><th>Guide</th><th>At least</th><th>Must have</th></tr>
      ${p.rows.map((r, i) => `<tr class="${r.on ? "" : "off"}">
        <td><input type="checkbox" class="g-sw" data-tr-on="${i}" ${r.on ? "checked" : ""}></td>
        <td><span class="g-tr-dot ${CAT_CLS[r.cat] || ""}"></span>${esc(r.label)}</td>
        <td class="num">${r.have ?? ""}</td><td class="num">${r.guide ?? ""}</td>
        <td><input type="number" min="0" step="1" data-tr-min="${i}" value="${r.min ?? ""}" placeholder="any"></td>
        <td>${["dps", "pdps", "edps"].includes(r.cat) ? "" : `<input type="checkbox" class="g-sw sm" data-tr-req="${i}" ${r.req ? "checked" : ""}>`}</td></tr>`).join("")}
      ${p.defence_label ? `<tr class="${p.useDefence === false ? "off" : ""}"><td><input type="checkbox" class="g-sw" data-tr-def ${p.useDefence === false ? "" : "checked"}></td>
        <td><span class="g-tr-dot eva"></span>${esc(p.defence_label)} base</td><td></td><td></td><td></td><td></td></tr>` : ""}
    </table>
    <div class="g-tr-under">
      ${(p.extra || []).length ? `<select class="g-tr-add" data-tr-add><option value="">+ Add a stat</option>
        ${trAddGroup("On your item or the guide's", p.extra.filter((x) => x.have != null || x.guide != null))}
        ${trAddGroup("More", p.extra.filter((x) => x.have == null && x.guide == null))}</select>` : ""}
      ${optional > 1 ? `<span>Match <select data-tr-count>${Array.from({ length: optional }, (_, i) => i + 1).map((n) =>
        `<option ${n === Math.min(p.count || optional, optional) ? "selected" : ""}>${n}</option>`).join("")}</select> of the others</span>` : ""}
      ${sl.weapon && p.your_dps ? `<span title="The trade site shows every weapon at 20% quality, so yours is counted the same way">Yours: ${Math.round(p.your_dps / 1.1)} DPS at 20% quality</span>` : ""}
    </div>
    <div class="g-tr-go-row">
      <button class="btn primary" id="g-tr-rank" ${trBusy || blocked ? "disabled" : ""}>${trBusy === "rank" ? "Ranking..." : "Rank the best for me"}</button>
      <button class="btn" id="g-tr-open" ${trBusy ? "disabled" : ""}>${trBusy === sl.pob ? "Opening..." : "Open on the trade site"}</button>
      <span class="hint">${msg?.error ? `<span class="error">${esc(msg.error)}</span>`
        : msg ? `${msg.total != null ? `${msg.total.toLocaleString()} found. ` : "Opened in a new tab. "}<a href="${esc(msg.url)}" target="_blank" rel="noopener">Open again</a>`
        : blocked ? `<span class="error">Trade site blocked for ${blocked} min.</span> Ranking waits, opening the site still works.`
        : `Ranking uses ${cost} search${cost > 1 ? "es" : ""}${free != null ? `, ${free} free this minute` : ""}`}</span>
    </div>
    ${drawPicks(trPicks[sl.pob], sl)}
    ${drawCheck()}`;
  drawSpend();
}

// spend one budget across every slot: the mix of upgrades with the most gain for the money (webui.py trade_spend)
let spendRes = null, spendBudget = +(localStorage.getItem("spendBudget") || 0) || null;
const SLOT_LABEL = { "Weapon 1": "Dagger", "Ring 1": "Ring", "Body Armour": "Body armour" };
function drawSpend() {
  const box = $("g-spend");
  if (!box) return;
  const r = spendRes;
  const rows = r && !r.error ? (r.buy || []).map((x, i) => pickRow({ ...x, item: `${SLOT_LABEL[x.slot] || x.slot}: ${x.item}` }, `spend:${x.id || i}`)).join("") : "";
  box.innerHTML = `<div class="card-head"><h2>Spend on your whole build</h2>
      ${infoBtn("Copilot searches each slot once with your budget as the price cap, then picks the mix of upgrades that helps the most and fits the budget together. One item per slot; rings and daggers count once.", "How it picks")}</div>
    <div class="g-tr-go-row">
      <label class="g-spend-in">Budget <input type="number" min="1" step="1" id="g-spend-budget" value="${spendBudget ?? ""}" placeholder="10"> ex</label>
      <button class="btn primary" id="g-spend-go" ${trBusy ? "disabled" : ""}>${trBusy === "spend" ? "Searching every slot..." : "Plan my buys"}</button>
      <span class="hint">Uses about 8 searches and takes up to a minute</span>
    </div>
    ${r?.error ? `<p class="error">${esc(r.error)}</p>` : r ? `<div class="g-picks">
      <div class="g-picks-head"><b>${r.buy?.length ? `Buy ${r.buy.length === 1 ? "this" : `these ${r.buy.length}`} for ${r.spent_ex} ex` : "Nothing in budget beats what you wear"}</b>
        ${r.buy?.length ? `<span class="hint">${r.left_ex} ex left of ${r.budget_ex}</span>` : ""}</div>
      ${rows ? `<table class="g-pk"><tr><th></th><th>Item</th><th>Price</th><th></th></tr>${rows}</table>` : ""}
      <div class="g-picks-foot">${(r.slots || []).map((s) => `<a href="${esc(s.trade_url)}" target="_blank" rel="noopener">${esc(SLOT_LABEL[s.slot] || s.slot)}</a>`).join("")}
        ${(r.notes || []).map((n) => `<span class="error">${esc(n)}</span>`).join("")}</div></div>` : ""}`;
}
document.addEventListener("click", async (e) => {
  if (e.target.id !== "g-spend-go") return;
  spendBudget = +$("g-spend-budget").value || null;
  if (!spendBudget) { spendRes = { error: "Type a budget in exalted orbs first." }; drawSpend(); return; }
  localStorage.setItem("spendBudget", spendBudget);
  trBusy = "spend"; drawTrade();
  spendRes = await post("/api/trade/spend", { budget: spendBudget, league: tradeLeague, ids: true, count: 10 }).catch((err) => ({ error: String(err) }));
  trBusy = ""; loadLimits(); drawTrade();
});
document.addEventListener("click", async (e) => {
  const sl = trSlot(), p = trPlans[sl.pob];
  const tier = e.target.closest("[data-tr-tier]");
  if (tier) { await loadPlan(sl, tier.dataset.trTier); trMsg[sl.pob] = null; drawTrade(); return; }
  const addRes = e.target.closest("[data-tr-addres]");
  if (addRes && p) {
    const cat = addRes.dataset.trAddres, x = (p.extra || []).find((r) => r.cat === cat);
    p.rows.push({ ...(x || { cat, label: cat }), min: null, on: true, req: true });
    p.extra = (p.extra || []).filter((r) => r.cat !== cat);
    trMsg[sl.pob] = null; drawTrade(); return;
  }
  const srt = e.target.closest("[data-tr-sort]");
  if (srt) { trOpts.sort = srt.dataset.trSort; localStorage.setItem("tradeOpts", JSON.stringify(trOpts)); drawTrade(); return; }
  const find = e.target.closest("[data-pk-find]");
  if (find) {
    e.stopPropagation();
    const id = find.dataset.pkFind;
    trBusy = id; drawTrade();
    trFound[id] = await openUrl(() => post("/api/trade/find", { id }));
    trBusy = ""; loadLimits(); drawTrade();
    return;
  }
  const open = e.target.closest("[data-pk-open]");
  if (open && !e.target.closest("a")) { trOpen[open.dataset.pkOpen] = !trOpen[open.dataset.pkOpen]; drawTrade(); return; }
  if (e.target.id === "g-check-btn") {
    trCheckIn = { text: $("g-check-text").value, price: $("g-check-price").value };
    trCheck = await post("/api/trade/compare", { ...trCheckIn, league: tradeLeague })
      .catch((err) => ({ error: String(err) }));
    drawTrade();
    return;
  }
  if (e.target.id === "g-tr-rank" && p) {
    trBusy = "rank"; drawTrade();
    trPicks[sl.pob] = await rankPicks(sl, p);
    trBusy = ""; loadLimits(); drawTrade();
    return;
  }
  if (e.target.id === "g-tr-open" && p) {
    trBusy = sl.pob; drawTrade();
    trMsg[sl.pob] = await openTrade(p);
    trBusy = ""; loadLimits(); drawTrade();
    return;
  }
  // "Find on trade" on an upgrade card: pick the slot and go to its trade box
  const t = e.target.closest("[data-trade-slot]");
  if (t) {
    e.stopPropagation();
    gearSel = t.dataset.tradeSlot; drawGear();
    $("g-trade")?.scrollIntoView({ block: "start" });
  }
}, true);
document.addEventListener("change", (e) => {
  const el = e.target, sl = trSlot(), p = trPlans[sl.pob];
  if (el.id === "g-tr-league") { tradeLeague = el.value; localStorage.setItem("tradeLeague", tradeLeague); drawTrade(); return; }
  if (!p || !el.closest("#g-trade") || el.closest(".g-check")) return;
  if (el.dataset.trAdd != null) {
    const x = (p.extra || []).find((e) => e.cat === el.value);
    if (x) { p.rows.push({ ...x, min: null, on: true, req: false }); p.extra = p.extra.filter((e) => e !== x); }
    drawTrade();
    return;
  }
  if (el.dataset.trSortby != null) { trSortBy[sl.pob] = el.value; localStorage.setItem("tradeSortBy", JSON.stringify(trSortBy)); }
  else if (el.dataset.trOn != null) p.rows[+el.dataset.trOn].on = el.checked;
  else if (el.dataset.trReq != null) { const r = p.rows[+el.dataset.trReq]; r.req = el.checked; if (el.checked) r.on = true; }
  else if (el.dataset.trMin != null) p.rows[+el.dataset.trMin].min = el.value === "" ? null : +el.value;
  else if (el.dataset.trDef != null) p.useDefence = el.checked;
  else if (el.dataset.trCount != null) p.count = +el.value;
  else if (el.dataset.trLevel != null) p.level_max = el.value === "" ? null : +el.value;
  else if (el.dataset.trOpt) {
    const k = el.dataset.trOpt;
    trOpts[k] = el.type === "checkbox" ? el.checked : el.value === "" ? null : (k === "price" ? +el.value : el.value);
    localStorage.setItem("tradeOpts", JSON.stringify(trOpts));
  } else return;
  trMsg[sl.pob] = null;
  drawTrade();
});

// keep what's typed in the paste box through redraws
document.addEventListener("input", (e) => {
  if (e.target.id === "g-check-text") trCheckIn.text = e.target.value;
  if (e.target.id === "g-check-price") trCheckIn.price = e.target.value;
});

// redraw when live gear changes (the shared poll only redraws pages on level, zone and step changes)
setInterval(() => {
  if (!S || !G) return;
  if (gearStateKey() !== gearKey) drawGear();
}, 1000);

document.addEventListener("click", (e) => {
  const s = e.target.closest("[data-gset]");
  if (s) { gearSet = +s.dataset.gset; drawGear(); return; }
  const b = e.target.closest("[data-gslot]");
  if (!b) return;
  gearSel = b.dataset.gslot;
  drawGear();
});
$("g-copy-rx").addEventListener("click", async () => {
  await navigator.clipboard.writeText($("g-rx").textContent);
  const b = $("g-copy-rx");
  b.classList.add("copied"); b.querySelector("b").textContent = "Copied";
  setTimeout(() => { b.classList.remove("copied"); b.querySelector("b").textContent = "Copy"; }, 1400);
});

PAGES.push(drawGear);
