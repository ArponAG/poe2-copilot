// page markup lives here so this file owns the whole page
$("page-gear").innerHTML = `
      <div class="page-head"><h1>Gear</h1><div class="acts" data-for="gear"></div><span id="gear-info"></span><span class="g-src" id="g-src"></span></div>
      <section class="g-next" id="g-next"></section>
      <div class="g-main">
        <div class="card g-doll-card">
          <div class="card-head"><h2>Your gear</h2><span class="g-legend"><i class="lv3"></i>Matches the guide<i class="lv1"></i>Weak</span></div>
          <div class="g-inv" id="g-doll"></div>
        </div>
        <div class="card g-cmp" id="g-cmp"></div>
      </div>
      <section class="card g-trade" id="g-trade"></section>
      <section class="card g-focus">
        <div class="card-head"><h2 id="g-focus-title">What to look for</h2><span class="hint">From the guide, most important stat first</span></div>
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
const SLOT_SVG = {
  weapon: '<svg viewBox="0 0 40 40"><path d="M30 6l4 4-16 16-4 1 1-4zM12 24l4 4M9 31l3-3M7 33l2-2"/></svg>',
  helmet: '<svg viewBox="0 0 40 40"><path d="M8 24c0-8 5-15 12-15s12 7 12 15v4H8zM14 28v4M26 28v4M8 22h24"/></svg>',
  body: '<svg viewBox="0 0 40 40"><path d="M14 6l6 3 6-3 7 5-3 7-3-2v18H13V16l-3 2-3-7z"/></svg>',
  gloves: '<svg viewBox="0 0 40 40"><path d="M13 34V20l-3-8 3-1 3 7V8h3v10V6h3v12V8h3v12l2-6 3 1-3 10v9z"/></svg>',
  boots: '<svg viewBox="0 0 40 40"><path d="M14 6h9v18l9 4v6H10V28l4-4z"/></svg>',
  belt: '<svg viewBox="0 0 40 40"><rect x="4" y="16" width="32" height="8" rx="2"/><rect x="17" y="14" width="6" height="12" rx="1"/></svg>',
  ring: '<svg viewBox="0 0 40 40"><circle cx="20" cy="23" r="9"/><path d="M16 12l4-5 4 5"/></svg>',
  amulet: '<svg viewBox="0 0 40 40"><path d="M10 6c0 10 4 15 10 17 6-2 10-7 10-17"/><circle cx="20" cy="28" r="5"/></svg>',
  offhand: '<svg viewBox="0 0 40 40"><path d="M10 30l16-16 4-8-8 4-16 16 2 2zM12 28l2 2"/></svg>',
  trap: '<svg viewBox="0 0 40 40"><path d="M8 26h24l-4 6H12zM12 26l3-12 5 6 5-6 3 12"/></svg>',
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
  if (sl.key === "weaponSet2" && guideItem) extra.push({ text: `${guideItem.name} on weapon set 2`, label: guideItem.name, ok: !!my && my.base === guideItem.name, w: 1 });
  const rows = [...extra, ...checks];
  const tot = rows.reduce((a, r) => a + r.w, 0), got = rows.reduce((a, r) => a + (r.ok ? r.w : 0), 0);
  let score = tot ? got / tot : my ? 1 : 0;
  if (my && my.rarity === "Normal" && !my.explicit.length && sl.key !== "weaponSet2") score = Math.min(score, 0.25);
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
      if (dag?.behind) { reasons.push(`Old base for level ${S.level || 1}`); title = `Look for a ${dag.label}`; need += 0.3; }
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
const artOf = (my) => my?.b?.a ? icon(my.b.a) : null;
const rar = (my) => (my?.rarity || "none").toLowerCase();

function drawGear() {
  if (!S || !G) return;
  gearKey = JSON.stringify([S.live?.gear || S.build?.items || null, S.level, curAct("gear"), (S.actions || []).filter((a) => a.kind === "gear"), S.bag_check || null, S.stash_check || null, S.stash_seen]);
  const n = curAct("gear"), guide = gearFor(n), { items: mine, src } = myItems();
  loadTargets();
  const ups = pickUpgrades(mine, guide);
  if (!gearSel) gearSel = ups[0]?.sl.key || "mainHand";

  $("gear-info").innerHTML = infoBtn(G.assets?.gear_tip || "", "Gear tip");
  $("g-src").innerHTML = src === "live" && S.live.offline ? `<i class="dot"></i>From the game when you last played${S.live.last_read ? `, ${esc(S.live.last_read)}` : ""}`
    : src === "live" ? `<i class="dot ok"></i>Live from the game${S.live.read_at ? `, ${esc(S.live.read_at)}` : ""}`
    : src === "pob" ? `<i class="dot"></i>From your last PoB sync. Start the game for live gear` : `<i class="dot off"></i>No gear yet. Start the game or sync PoB`;

  // upgrade next
  $("g-next").innerHTML = ups.length ? `<div class="g-next-head"><h2>Upgrade next</h2><span class="hint">Your weakest slots against the guide</span></div>
    <div class="g-next-row">${ups.map((u, i) => `<button class="g-up ${gearSel === u.sl.key ? "sel" : ""}" data-gslot="${u.sl.key}">
      <span class="g-up-n">${i + 1}</span>
      <span class="g-up-art ${rar(u.my)}">${artOf(u.my) ? `<img src="${artOf(u.my)}" alt="">` : SLOT_SVG[u.sl.svg]}</span>
      <span class="g-up-body">
        <span class="g-up-title">${esc(u.title)}</span>
        <span class="g-up-why">${u.my ? `<b class="item-name ${rar(u.my)}">${esc(u.my.base)}</b>` : ""}${u.reasons.slice(0, 2).map((r) => `<span>${esc(r)}</span>`).join("")}</span>
        ${TRADE_CAT[u.sl.pob] ? `<span class="g-up-trade" data-trade-slot="${u.sl.key}">Find a cheap one</span>` : ""}
        ${u.look.length ? `<span class="g-up-look"><span class="g-k">Look for</span>${u.look.slice(0, 3).map((c) => `<span class="g-chip ${CAT_CLS[c]}">${esc(CATS[c].label)}</span>`).join("")}</span>` : ""}
      </span></button>`).join("")}</div>`
    : SLOTS.some((sl) => wantLines(sl).lines.length)
      ? `<div class="g-next-ok">${TICK}<span>Every slot matches what the guide asks for. Keep an eye on vendors for better ${daggerPlan().bases.length ? "dagger bases" : "bases"}.</span></div>`
      : `<div class="g-next-ok">${KIND_SVG?.tip || ""}<span>The guide gives no stats to check your gear against. Compare your items with the guide's items below.</span></div>`;

  // paper doll
  $("g-doll").innerHTML = SLOTS.map((sl) => {
    const my = mine[sl.pob], c = checkSlot(sl, my, guide[sl.key]?.item), art = artOf(my);
    const tip = `${sl.name}: ${my ? `${my.base} (${my.rarity})` : "empty"}`;
    const q = (sl.imp > 0 || sl.key === "weaponSet2") ? "q" + c.level : "", up = ups.findIndex((u) => u.sl.key === sl.key);
    return `<button class="g-slot ${sl.area} ${my ? "has " + rar(my) : "empty"} ${q} ${gearSel === sl.key ? "sel" : ""}" data-gslot="${sl.key}" title="${esc(tip)}">
      ${up >= 0 ? `<span class="g-upn" title="Upgrade ${up + 1} in the list above">${up + 1}</span>` : ""}
      ${art ? `<img src="${art}" alt="">` : `<span class="g-sil">${SLOT_SVG[sl.svg]}</span>`}
      ${sl.imp > 0 || sl.key === "weaponSet2" ? `<span class="g-pips lv${c.level}" title="${my ? `Matches ${Math.round(c.score * 100)}% of what the guide wants` : "Empty"}"><i></i><i></i><i></i></span>` : ""}
      <span class="g-slot-name ${my ? rar(my) : ""}">${my ? esc(my.base) : esc(sl.name)}</span></button>`;
  }).join("");

  drawCompare(mine, guide);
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
      <div><b>Open your stash in town</b><span>The game only shows the app a stash tab once you open it. Click through your tabs once, then press Check now. The tabs stay readable after you leave town, until you close the game.</span></div></div>`;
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
      : `${esc(has.map((k) => names[k]).join(" and ") || "No defence")} base. Your class wants ${esc(DF.label.toLowerCase())}`}</span></div>`;
  }
  if (!rows.length && !def) return "";
  const word = { good: "Good", ok: "Fine", low: "Too low" };
  return `<div class="g-nums">
    <div class="g-nums-h"><h3>Your numbers at level ${gTargets.level}</h3>${infoBtn("Fine is the least worth having at your level. Good is a real upgrade. These are the same numbers as the Cheap and Solid presets in the trade search below.", "How these are set")}</div>
    ${rows.length ? `<div class="g-num-grid"><span class="g-num-hd">Stat</span><span class="g-num-hd">You</span><span class="g-num-hd">Fine</span><span class="g-num-hd">Good</span><span class="g-num-hd"></span>
      ${rows.map((r) => `<span class="g-num-l" ${r.tip ? `title="${esc(r.tip)}"` : ""}>${esc(r.label)}${r.guide ? `<small>Guide's item: ${esc(r.guide)}</small>` : ""}</span>
        <span class="g-num-v ${r.st}"><b>${esc(r.have)}</b><span class="g-num-bar"><i style="width:${Math.round(r.f * 100)}%"></i></span></span>
        <span class="g-num-t">${esc(r.min)}</span><span class="g-num-t">${esc(r.good)}</span>
        <span class="g-num-s ${r.st}">${word[r.st]}${r.gap ? `<small>${esc(r.gap)}</small>` : ""}</span>`).join("")}</div>` : ""}
    ${def}</div>`;
}

function drawCompare(mine, guide) {
  const n = curAct("gear"), sl = SLOTS.find((x) => x.key === gearSel) || SLOTS[0];
  const my = mine[sl.pob], got = guide[sl.key], c = checkSlot(sl, my, got?.item);
  // a guide item of another weapon type (a Trap where you hold a Dagger) is worth saying first
  const norm = (x) => String(x || "").toLowerCase().replace(/[^a-z]/g, "");
  const wantCls = got?.item?.cls, myCls = BASE_BY_NAME[my?.base]?.c;
  const otherType = wantCls && myCls && norm(wantCls) !== norm(myCls) ? BASE_BY_NAME[got.item.name]?.c || got.item.name : "";
  const verdict = !my ? ["bad", "Empty slot"] : otherType ? ["warn", "Other item type"] : c.level === 3 ? ["good", "Good match"] : c.level === 2 ? ["warn", "Partial match"] : ["bad", "Weak"];
  $("g-cmp").innerHTML = `
    <div class="g-cmp-head"><span class="g-cmp-ico">${SLOT_SVG[sl.svg]}</span><h2>${esc(sl.name)}</h2>
      <span class="g-verdict ${verdict[0]}">${verdict[1]}</span>${c.note ? infoBtn(c.note) : ""}</div>
    <div class="g-cols">
      <div class="g-col"><div class="g-col-h">You have</div>${itemCard(my, c)}</div>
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
const TR_CURRENCY = [["", "Any currency (exalted value)"], ["exalted", "Exalted Orbs"], ["chaos", "Chaos Orbs"], ["divine", "Divine Orbs"], ["alch", "Orbs of Alchemy"]];
const TR_RARITY = [["nonunique", "Any but unique"], ["rare", "Rare"], ["magic", "Magic"], ["unique", "Unique"]];
let trPlans = {}, trBusy = "", trMsg = {}, trPicks = {}, tradeLeagues = [], tradeLeague = localStorage.getItem("tradeLeague") || "";
let trOpts = JSON.parse(localStorage.getItem("tradeOpts") || "{}");  // price, currency, instant, rarity: kept between slots
fetch("/api/trade/leagues").then((r) => r.json()).then((d) => { tradeLeagues = d.leagues || []; if (!tradeLeague) tradeLeague = tradeLeagues[0] || ""; drawTrade(); }).catch(() => {});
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
function trBody(p) {
  return { category: p.category, rows: p.rows, count: p.count, level_max: p.level_max, defence: p.useDefence === false ? null : p.defence,
    price_max: trOpts.price || null, currency: trOpts.currency || null, instant: !!trOpts.instant, rarity: trOpts.rarity || "nonunique", league: tradeLeague };
}
// opens the tab first (so pop-up blockers allow it), then points it at the search
async function openTrade(p) {
  const w = window.open("about:blank", "_blank");
  const r = await post("/api/trade/link", trBody(p)).catch((e) => ({ error: String(e) }));
  if (r.url && w) w.location = r.url;
  else if (r.url) window.open(r.url, "_blank");
  else w?.close();
  return r;
}
// rank listings against your item: price ranges up to your max price, prices in exalted orbs (webui.py trade_pick)
async function rankPicks(sl, p) {
  const stats = {};
  p.rows.forEach((r) => { stats[r.cat] = r.on ? (r.min ?? true) : 0; });
  const ex = !trOpts.currency || trOpts.currency === "exalted";
  const body = { slot: sl.pob, tier: p.tier, stats, min_stats: p.count, level_max: p.level_max, instant: !!trOpts.instant,
    rarity: trOpts.rarity || "nonunique", league: tradeLeague, count: 20, top: 6, compact: true,
    ...(trOpts.price && ex ? { budget: trOpts.price } : { price_max: trOpts.price || null, currency: trOpts.currency || null }) };
  return post("/api/trade/pick", body).catch((e) => ({ error: String(e) }));
}
function drawPicks(r) {
  if (!r) return "";
  if (r.error) return `<p class="error">${esc(r.error)}</p>`;
  const bands = (r.searches || []).map((s) => `<a href="${esc(s.trade_url)}" target="_blank" rel="noopener">${esc(s.band)}</a>`).join(" · ");
  const rows = (r.picks || []).map((x) => `<tr class="${x.score > 0 ? "" : "worse"}">
    <td class="g-pk-score">${x.score > 0 ? "+" : ""}${x.score}</td>
    <td class="g-pk-price">${esc(x.price)}${x.ex != null && !/Exalted/.test(x.price) ? `<small>${x.ex} ex</small>` : ""}</td>
    <td><b>${esc(x.item)}</b>${x.dps ? ` <small>${Math.round(x.dps)} dps</small>` : ""}<div class="g-pk-gl"><span class="up">${esc(x.gains)}</span>${x.losses !== "none" ? ` <span class="down">Loses ${esc(x.losses)}</span>` : ""}</div></td>
    <td class="g-pk-band">${esc(x.band || "")}${x.seller ? `<small>${esc(x.seller)}</small>` : ""}</td></tr>`).join("");
  return `<div class="g-picks">
    <p class="hint">${r.scored} listings scored against your ${esc(r.compared_with?.base || "empty slot")}, ${r.upgrades} are upgrades. Searches: ${bands}${(r.notes || []).map((n) => `<br>${esc(n)}`).join("")}</p>
    ${rows ? `<table class="g-pk"><tr><th>Score</th><th>Price</th><th>Item</th><th>Range</th></tr>${rows}</table>` : `<p class="hint">Nothing matched.</p>`}
    <p class="hint">Score +100 means every stat the guide wants goes up by a good amount for your level. Find the item in its price range's search by seller and price.</p></div>`;
}
// your item's and the guide item's number next to a stat
function trVals(r) {
  if (r.have == null && r.guide == null) return "";
  return `<small class="g-tr-vals">You ${r.have ?? 0}${r.guide != null ? ` · Guide ${r.guide}` : ""}</small>`;
}
function trAddGroup(label, list) {
  return list.length ? `<optgroup label="${esc(label)}">${list.map((x) => `<option value="${x.cat}">${esc(x.label)}${x.have != null || x.guide != null
    ? ` (${[x.have != null ? `you ${x.have}` : "", x.guide != null ? `guide ${x.guide}` : ""].filter(Boolean).join(", ")})` : ""}</option>`).join("")}</optgroup>` : "";
}
function drawTrade() {
  const box = $("g-trade");
  if (!box || !S) return;
  const sl = trSlot();
  if (!TRADE_CAT[sl.pob]) { box.style.display = "none"; return; }
  box.style.display = "";
  const p = trPlans[sl.pob];
  const name = sl.weapon ? ((G.steps.dagger_bases || []).length ? "dagger" : "weapon") : sl.ring ? "ring" : sl.name.toLowerCase();
  const head = `<div class="card-head"><h2>Find ${/s$/.test(name) ? "better" : "a better"} ${esc(name)} on the trade site</h2>
    ${infoBtn("Pick a preset, change any filter, then press Open on the trade site. It opens the official trade site with the search filled in. There, Copy the seller's whisper, paste it in game chat, and they invite you to trade. Prices are in currency orbs.", "Buying on the trade site")}
    ${tradeLeagues.length ? `<select class="g-tr-league" id="g-tr-league" title="League">${tradeLeagues.map((l) => `<option ${l === tradeLeague ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>` : ""}</div>`;
  if (!p) { box.innerHTML = head + `<p class="hint">Loading the filters...</p>`; loadPlan(sl).then(drawTrade); return; }
  if (p.error) { box.innerHTML = head + `<p class="error">${esc(p.error)}</p>`; return; }
  const statRows = p.rows.filter((r) => !["dps", "pdps", "edps"].includes(r.cat));
  const nOn = statRows.filter((r) => r.on).length;
  const msg = trMsg[sl.pob];
  box.innerHTML = head + `
    <div class="g-tr-tiers">${Object.entries(p.tiers).map(([k, t]) => `<button class="g-tr-tier ${p.tier === k ? "on" : ""}" data-tr-tier="${k}">
      <b>${esc(t.label)}</b><span>${esc(t.note)}</span></button>`).join("")}</div>
    <div class="g-tr-grid">
      <div class="g-tr-box">
        <div class="g-k">${sl.weapon ? "Damage" : p.tier === "guide" && p.guide_item ? `Stats on the guide's ${esc(p.guide_item)}` : "Stats the guide wants"}</div>
        ${p.rows.map((r, i) => `<label class="g-tr-row ${r.on ? "" : "off"}">
          <input type="checkbox" data-tr-on="${i}" ${r.on ? "checked" : ""}>
          <span class="g-tr-dot ${CAT_CLS[r.cat] || ""}"></span><span class="g-tr-l">${esc(r.label)}${trVals(r)}</span>
          <span class="g-tr-min">at least <input type="number" min="0" step="1" data-tr-min="${i}" value="${r.min ?? ""}" placeholder="any"></span></label>`).join("")}
        ${(p.extra || []).length ? `<select class="g-tr-add" data-tr-add title="Search for another stat too">
          <option value="">+ Add a stat</option>
          ${trAddGroup("On your item or the guide's", p.extra.filter((x) => x.have != null || x.guide != null))}
          ${trAddGroup("More stats", p.extra.filter((x) => x.have == null && x.guide == null))}</select>` : ""}
        ${p.defence_label ? `<label class="g-tr-row ${p.useDefence === false ? "off" : ""}"><input type="checkbox" data-tr-def ${p.useDefence === false ? "" : "checked"}>
          <span class="g-tr-dot eva"></span><span class="g-tr-l">${esc(p.defence_label)} base</span><span class="g-tr-min hint">for your class</span></label>` : ""}
        ${statRows.length > 1 ? `<div class="g-tr-count">Must have at least <select data-tr-count>${Array.from({ length: Math.max(1, nOn) }, (_, i) => i + 1).map((n) =>
          `<option ${n === Math.min(p.count || nOn, nOn) ? "selected" : ""}>${n}</option>`).join("")}</select> of the ticked stats</div>` : ""}
        ${sl.weapon && p.your_dps ? `<p class="hint">Yours does about ${Math.round(p.your_dps / 1.1)} damage per second.</p>` : ""}
      </div>
      <div class="g-tr-box">
        <div class="g-k">Item and price</div>
        <label class="g-tr-field"><span>Usable up to level</span><input type="number" min="1" max="100" data-tr-level value="${p.level_max ?? ""}"></label>
        <label class="g-tr-field"><span>Rarity</span><select data-tr-opt="rarity">${TR_RARITY.map(([v, t]) => `<option value="${v}" ${(trOpts.rarity || "nonunique") === v ? "selected" : ""}>${t}</option>`).join("")}</select></label>
        <label class="g-tr-field"><span>Max price</span><span class="g-tr-price-in"><input type="number" min="0" step="1" data-tr-opt="price" value="${trOpts.price ?? ""}" placeholder="no limit">
          <select data-tr-opt="currency">${TR_CURRENCY.map(([v, t]) => `<option value="${v}" ${(trOpts.currency || "") === v ? "selected" : ""}>${t}</option>`).join("")}</select></span></label>
        <label class="g-tr-check"><input type="checkbox" data-tr-opt="instant" ${trOpts.instant ? "checked" : ""}>Instant buyout only <span class="hint">(buy on the site, no whisper)</span></label>
      </div>
    </div>
    <div class="g-tr-go-row">
      <button class="btn primary" id="g-tr-open" ${trBusy ? "disabled" : ""}>${trBusy === sl.pob ? "Opening..." : "Open on the trade site"}</button>
      <button class="btn" id="g-tr-rank" ${trBusy ? "disabled" : ""} title="Copilot searches a few price ranges up to your max price and scores each listing against what you wear">${trBusy === "rank" ? "Ranking..." : "Rank the best for me"}</button>
      <span class="hint">${msg?.error ? `<span class="error">${esc(msg.error)}</span>` : msg ? `${msg.total.toLocaleString()} items matched. <a href="${esc(msg.url)}" target="_blank" rel="noopener">Open again</a>` : "Cheapest first. Opens in a new tab."}</span>
    </div>
    ${drawPicks(trPicks[sl.pob])}`;
}
document.addEventListener("click", async (e) => {
  const sl = trSlot(), p = trPlans[sl.pob];
  const tier = e.target.closest("[data-tr-tier]");
  if (tier) { await loadPlan(sl, tier.dataset.trTier); trMsg[sl.pob] = null; drawTrade(); return; }
  if (e.target.id === "g-tr-rank" && p) {
    trBusy = "rank"; drawTrade();
    trPicks[sl.pob] = await rankPicks(sl, p);
    trBusy = ""; drawTrade();
    return;
  }
  if (e.target.id === "g-tr-open" && p) {
    trBusy = sl.pob; drawTrade();
    trMsg[sl.pob] = await openTrade(p);
    trBusy = ""; drawTrade();
    return;
  }
  // "Find a cheap one" on an upgrade card goes straight to the trade site with the cheap preset
  const t = e.target.closest("[data-trade-slot]");
  if (t) {
    e.stopPropagation();
    gearSel = t.dataset.tradeSlot; drawGear();
    const s2 = trSlot(), w = window.open("about:blank", "_blank");
    const plan = await loadPlan(s2, "cheap");
    const r = plan.error ? plan : await post("/api/trade/link", trBody(plan)).catch((err) => ({ error: String(err) }));
    if (r.url && w) w.location = r.url; else w?.close();
    trMsg[s2.pob] = r; drawTrade();
  }
}, true);
document.addEventListener("change", (e) => {
  const el = e.target, sl = trSlot(), p = trPlans[sl.pob];
  if (el.id === "g-tr-league") { tradeLeague = el.value; localStorage.setItem("tradeLeague", tradeLeague); drawTrade(); return; }
  if (!p || !el.closest("#g-trade")) return;
  if (el.dataset.trAdd != null) {
    const x = (p.extra || []).find((e) => e.cat === el.value);
    if (x) { p.rows.push({ ...x, min: null, on: true }); p.extra = p.extra.filter((e) => e !== x); }
    drawTrade();
    return;
  }
  if (el.dataset.trOn != null) p.rows[+el.dataset.trOn].on = el.checked;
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

// redraw when live gear changes (the shared poll only redraws pages on level, zone and step changes)
setInterval(() => {
  if (!S || !G) return;
  const k = JSON.stringify([S.live?.gear || S.build?.items || null, S.level, curAct("gear"), (S.actions || []).filter((a) => a.kind === "gear")]);
  if (k !== gearKey) drawGear();
}, 1000);

document.addEventListener("click", (e) => {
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
