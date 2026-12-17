// page markup lives here so this file owns the whole page
document.body.insertAdjacentHTML("beforeend", `<svg class="sk-fx-defs" width="0" height="0" aria-hidden="true" focusable="false">
        <!-- spirit gems: the gem ripples like a ghost, and its smoke curls -->
        <filter id="sk-ghost" x="-20%" y="-20%" width="140%" height="140%">
          <feTurbulence type="fractalNoise" baseFrequency="0.018 0.06" numOctaves="2" seed="7" result="n">
            <animate attributeName="baseFrequency" dur="7s" values="0.018 0.06;0.026 0.085;0.018 0.06" repeatCount="indefinite"/>
          </feTurbulence>
          <feDisplacementMap in="SourceGraphic" in2="n" scale="5" xChannelSelector="R" yChannelSelector="G"/>
        </filter>
        <filter id="sk-smoke-f" x="-50%" y="-50%" width="200%" height="200%">
          <feTurbulence type="fractalNoise" baseFrequency="0.04" numOctaves="3" seed="2" result="n">
            <animate attributeName="baseFrequency" dur="6s" values="0.04;0.055;0.04" repeatCount="indefinite"/>
          </feTurbulence>
          <feDisplacementMap in="SourceGraphic" in2="n" scale="22" xChannelSelector="R" yChannelSelector="G"/>
          <feGaussianBlur stdDeviation="1.2"/>
        </filter>
      </svg>`);
$("page-skills").innerHTML = `

      <div class="page-head sk-head">
        <div class="sk-title"><h1>Skills</h1><span class="sk-where" id="sk-where"></span></div>
      </div>

      <section class="sk-play">
        <div class="card sk-rot sk-foldcard" data-fold="rot">
          <button class="card-head sk-foldhead" data-fold-btn="rot" aria-expanded="true"><h2 id="sk-rot-title">How to fight</h2><span class="hint">Press your skills in this order</span><i class="sk-chev" aria-hidden="true"></i></button>
          <div class="sk-foldbody"><div><div id="sk-rot"></div></div></div>
        </div>
        <div class="card sk-lvl sk-foldcard" data-fold="lvl">
          <button class="card-head sk-foldhead" data-fold-btn="lvl" aria-expanded="true"><h2 id="sk-lvl-title">Level-up order</h2><span class="hint">Spare uncut gems go to number 1 first</span><i class="sk-chev" aria-hidden="true"></i></button>
          <div class="sk-foldbody"><div><div id="sk-lvl"></div></div></div>
        </div>
      </section>

      <section class="card sk-todo">
        <div class="card-head">
          <h2>What to do with your gems</h2>
          <span class="sk-head-info">${infoBtn("Your bag and sockets are read from the game every 2 seconds. Ask Claude copies a question you can paste into Claude. The helper's MCP server lets Claude read your live build with poe2_status and poe2_next_actions.", "How this works")}</span>
        </div>
        <div class="sk-bag" id="sk-bag"></div>
        <div class="sk-acts" id="sk-acts"></div>
        <div id="sk-ahead"></div>
        <div class="sk-lookout" id="sk-lookout"></div>
      </section>

      <section class="sk-setup">
        <div class="sk-sec-head">
          <h2 id="sk-setup-title">Your setup</h2>
          <div class="sk-tally" id="sk-tally"></div>
          <label class="sk-tab" id="sk-tab-wrap" hidden><span>Guide tab</span><select id="sk-tab"></select></label>
          <div class="acts" data-for="skills"></div>
        </div>
        <div class="sk-groups" id="skill-cards"></div>
        <div class="sk-extra" id="sk-extra"></div>
      </section>

      <section class="sk-later">
        <details class="card sk-fold" id="sk-next-fold">
          <summary><span id="changes-title">Next act</span><span class="hint" id="changes-count"></span></summary>
          <div id="changes-box"></div>
        </details>
        <details class="card sk-fold" id="sk-opt-fold">
          <summary><span>Other options from the guide</span><span class="hint" id="sk-opt-count"></span></summary>
          <div class="sk-opts" id="sk-opts"></div>
        </details>
        <details class="card sk-fold">
          <summary><span>Gem roadmap</span><span class="hint">Supports for each skill, act by act</span></summary>
          <div class="roadmap" id="roadmap"></div>
        </details>
        <details class="card sk-fold">
          <summary><span>Full order</span><span class="hint">Every uncut gem and support in the guide's order</span></summary>
          <div class="sk-order">
            <div><h3>Uncut gem plan</h3><ol class="plan" id="gem-plan"></ol></div>
            <div><h3>Support order</h3><ol class="support-order" id="support-order"></ol>
              <h3 style="margin-top:18px">Level-up priority</h3><div id="gem-priority"></div></div>
          </div>
        </details>
      </section>`;


// ---------- helpers ----------
let planCache = {};
const info = (name) => G.steps.skill_info?.[name] || {};
const artFor = (kind, name) => kind === "gem" ? img(skillArt(name), name, "gemph") : img(supportArt(name), name, "gemph");
const ownBtn = (kind, key, val) => `data-own="${kind}" data-key="${esc(key)}" data-val="${val}"`;
const liveLv = (name) => S.live?.gem_levels?.[name];
const socketed = (skill) => S.owned.supports.filter((k) => k.startsWith(skill + "/")).map((k) => k.slice(skill.length + 1));
const ARROW = '<span class="sk-arrow"><svg viewBox="0 0 24 12"><path d="M1 6h20m-5-4 5 4-5 4"/></svg></span>';

async function planFor(n) {
  if (n === S.act) return S.gap;
  const k = n + "|" + S.owned.updated_at;
  if (!planCache[k]) planCache[k] = await (await fetch("/api/gap?act=" + n)).json();
  return planCache[k];
}

// an uncut gem drawn as a hexagon with its level
function uncutTok(kind, level, count = 1, big = false) {
  const label = kind === "support" ? "Support" : kind === "spirit" ? "Spirit" : "Skill";
  return `<span class="uncut ${kind} ${big ? "big" : ""}" title="Uncut ${label} Gem, level ${level ?? "?"}">
    <span class="u-hex"><b>${String(level ?? "?").replace(/\+$/, "")}${/\+$/.test(String(level ?? "")) ? `<sup>+</sup>` : ""}</b></span>${count > 1 ? `<span class="u-count">x${count}</span>` : ""}</span>`;
}
const uncutKind = (label) => /Support/i.test(label || "") ? "support" : /Spirit/i.test(label || "") ? "spirit" : "skill";
const uncutLevel = (label) => +((label || "").match(/Level (\d+)/) || [])[1] || null;

// gem art in a hexagon, with an optional level badge
function hexGem(name, lv, cls = "") {
  // a spirit, ascendancy or item skill brings its effect with it, wherever the gem shows
  const src = !/\bnofx\b/.test(cls) && typeof skSrcOf === "function" ? skSrcOf(name) : null;
  const plain = !src && !/\bnofx\b/.test(cls) && typeof skPlainFx === "function";
  return `<span class="sk-hex ${cls} ${src ? "fx src-" + src.from : plain ? "fx src-plain" : ""}">${src ? skFx(src, name) : plain ? skPlainFx() : ""}${artFor("gem", name)}${lv != null ? `<span class="lv">Lv ${lv}</span>` : ""}</span>`;
}
const supIco = (name, cls = "") => `<span class="sg-sup ${cls}">${artFor("support", name)}</span>`;

// ---------- section 1: what to do with your gems ----------
function drawBag() {
  const live = S.live || {};
  const uncut = live.uncut || [];
  let read = live.read_at ? `Read from the game at ${live.read_at}` : "";
  if (!live.read_at) {
    $("sk-bag").innerHTML = `<div class="bag-off">${KIND_SVG.tip}<span>The game isn't open, so the helper can't see your bag. Open it and this fills in.</span></div>`;
    return;
  }
  const toks = (list) => list.slice().sort((a, b) => (a.kind === "support") - (b.kind === "support") || b.level - a.level)
    .map((u) => `<span class="bag-item">${uncutTok(u.kind, u.level, u.count)}<span class="bag-name">${u.kind === "support" ? "Support" : u.kind === "spirit" ? "Spirit" : "Skill"}</span></span>`).join("");
  const stash = live.stash_uncut || [];
  // the stash is only read while a tab is open, so say when that was
  const seen = stash.map((u) => u.seen_at || "").sort().pop();
  if (stash.length && seen) read = `Bag read at ${live.read_at}. Stash last seen at ${seen.slice(11, 16) || seen}.`;
  $("sk-bag").innerHTML = `<span class="bag-label">In your bag</span>
    ${uncut.length ? toks(uncut) : `<span class="hint">No uncut gems right now.</span>`}
    ${stash.length ? `<span class="bag-sep"></span><span class="bag-label">In your stash</span>${toks(stash)}` : ""}
    <span class="bag-read" title="${esc(read)}"><svg viewBox="0 0 20 20"><circle cx="10" cy="10" r="7"/><path d="M10 6v4l3 2"/></svg></span>${stashButtons(S.stash_seen || 0).replace("stash-btns", "stash-btns sm")}`;
}

function skAskBtn(a) {
  const q = a.ask || `My Path of Exile 2 helper says: "${a.title}. ${a.detail || ""}" Is that right for my build?`;
  return `<button class="btn small ask" data-sk-ask="${esc(q)}" title="Copies a question to paste into Claude">${KIND_SVG.tip}Ask Claude</button>`;
}

function actionRow(a) {
  const ch = a.choices || [];
  let what = "", title = esc(a.title), sub = "", alts = [];
  if (a.kind === "level_gem") {
    what = `${uncutTok(uncutKind(a.uncut), uncutLevel(a.uncut), 1, true)}${ARROW}${hexGem(a.gem, null)}`;
    title = `Level up ${esc(a.gem)} <span class="lvl-jump">${a.from_level ?? "?"} <i>&rarr;</i> ${a.to_level ?? "?"}</span>`;
    const nx = (a.next_new || [])[0];
    sub = `Uses your Level ${uncutLevel(a.uncut) ?? "?"} uncut gem. No new guide gem fits it.`
      + (nx ? ` Your next new gem, <b>${esc(nx.name)}</b>, needs a Level ${nx.tier ?? "?"} uncut gem.` : "");
    alts = ch.filter((c) => c.name !== a.gem).map((c) => `<span class="sk-alt">${img(skillArt(c.name), c.name, "gemph")}${esc(c.name)}<small>Lv ${c.level ?? "?"}</small></span>`);
  } else if (a.kind === "cut_gem") {
    const g = ch[0]?.name || (a.title || "").replace(/^Cut /, "");
    what = `${uncutTok(uncutKind(a.uncut), uncutLevel(a.uncut), 1, true)}${ch.length ? ARROW + hexGem(g, null, "new") : ""}`;
    sub = esc(a.detail || "");
    alts = ch.slice(1).map((c) => `<span class="sk-alt">${img(skillArt(c.name), c.name, "gemph")}${esc(c.name)}${c.tier ? `<small>tier ${c.tier}</small>` : ""}</span>`);
  } else if (a.kind === "cut_support") {
    const c0 = ch[0];
    what = `${uncutTok("support", uncutLevel(a.uncut), 1, true)}${c0 ? ARROW + `<span class="sa-pair">${pairArt(a.for || c0.for, c0.name)}</span>` : ""}`;
    const cuts = a.cuts || [];
    if (cuts.length > 1) {
      // several uncut gems of one level: one cut each, in order
      title = `Cut ${cuts.length} supports`;
      sub = `One for each of your ${cuts.length} uncut gems, in this order.`;
      what = `${uncutTok("support", uncutLevel(a.uncut), cuts.length, true)}${ARROW}<span class="sa-pair">${pairArt(cuts[0].for, cuts[0].name)}</span>`;
      sub += `<ol class="gp cut-list">${cuts.map((c, i) => `${i ? '<li class="gp-arrow" aria-hidden="true">&rsaquo;</li>' : ""}<li class="gp-step ${i === 0 ? "next" : ""}"><span class="gp-n">${i + 1}</span><span class="alt-pair">${pairArt(c.for, c.name)}</span><span class="gp-t"><b>${esc(c.name)}</b><small>in ${esc(c.for)}</small></span></li>`).join("")}</ol>`;
    } else {
      if (c0) {
        title = `Cut ${esc(c0.name)}`;
        sub = `Put it in <b>${esc(a.for || c0.for)}</b>.`;
      } else sub = esc(a.detail || "");
      alts = ch.slice(1).map((c) => `<span class="sk-alt"><span class="alt-pair">${pairArt(c.for, c.name)}</span>${esc(c.name)}<small>in ${esc(c.for)}</small></span>`);
    }
  } else if (a.kind === "swap_support") {
    const from = a.icon?.name || (a.title || "").split(" isn't")[0];
    const to = a.to !== undefined ? a.to : ((a.detail || "").match(/Swap it for (.*?)\.?$/) || [])[1];
    if (a.move_to) {
      what = `<span class="sa-pair">${pairArt(a.for, from, "swap")}</span>${ARROW}<span class="sa-pair">${pairArt(a.move_to, from)}</span>`;
      title = `Move ${esc(from)} to ${esc(a.move_to)}`;
      sub = `The guide uses it in <b>${esc(a.move_to)}</b>, not ${esc(a.for)}.` + (a.to ? ` Then put ${esc(a.to)} in ${esc(a.for)}.` : "")
        + (ownsGem(a.move_to) ? "" : ` You don't have ${esc(a.move_to)} yet, so move it once you cut it.`);
    } else {
      what = `${supIco(from, "wrong")}${to ? ARROW + `<span class="sa-pair">${pairArt(a.for, to, "swap")}</span>` : ""}`;
      title = to ? `Swap ${esc(from)} for ${esc(to)}` : `Take ${esc(from)} out`;
      sub = `In <b>${esc(a.for)}</b>. The guide doesn't use ${esc(from)} there.`;
    }
  }
  else if (a.kind === "drop_skill") {
    what = `<span class="sa-drop">${hexGem(a.gem, liveLv(a.gem), "old nofx")}</span>${ARROW}<span class="sa-bag" title="Into your bag">${HW_ICON.bag || ""}</span>`;
    title = `Remove ${esc(a.gem)}`;
    sub = `The guide uses it until act ${a.last_act} and drops it in act ${a.drop_act ?? S.act}.`;
    if (a.moves?.length) sub += ` Move its support${a.moves.length > 1 ? "s" : ""} first:`
      + `<ol class="gp cut-list">${a.moves.map((m, i) => `${i ? '<li class="gp-arrow" aria-hidden="true">&rsaquo;</li>' : ""}<li class="gp-step ${i === 0 ? "next" : ""}"><span class="gp-n">${i + 1}</span><span class="alt-pair">${pairArt(m.to, m.name)}</span><span class="gp-t"><b>${esc(m.name)}</b><small>to ${esc(m.to)}</small></span></li>`).join("")}</ol>`;
    if (a.keeps?.length) sub += ` Take ${a.keeps.map((k) => `<b>${esc(k.name)}</b> out and keep it for ${esc(k.for)}`).join(", ")}. You don't have ${a.keeps.length > 1 ? "those skills" : "it"} yet.`;
  }
  else if (a.kind === "socket_gem") {  // cut already, sitting in your bag
    what = `<span class="sa-bag">${HW_ICON.bag || ""}</span>${ARROW}${hexGem(a.gem, null, "new")}`;
    sub = esc(a.detail);
  }
  else if (a.kind === "socket_support") {
    // the support, then the skill it goes in with the socket it needs: gold + when there's room, dashed when it needs a Jeweller's Orb
    what = `<span class="sa-sup">${supIco(a.support)}</span>${ARROW}<span class="sa-target">${hexGem(a.for, liveLv(a.for), "sm")}`
      + `<i class="sa-sock ${a.ready ? "add" : "need"}" title="${a.ready ? "A free socket" : "Needs one more socket: Lesser Jeweller's Orb"}">${a.ready ? "+" : ""}</i></span>`;
    sub = esc(a.detail);
  }
  else if (a.kind === "item_skill") {  // only an item gives it: equip the item
    what = `<span class="sa-asc">${hexGem(a.icon.name, null, "")}<i>${KIND_SVG.gear}</i></span>`;
    title = esc(a.title);
    sub = esc(a.detail);
  }
  else if (a.kind === "ascendancy") {
    what = `<span class="sa-asc">${hexGem(a.icon.name, null, "")}<i>${KIND_SVG.ascendancy}</i></span>`;
    title = esc(a.title);
    sub = esc(a.detail);
  }
  if (a.gem_where === "stash") title += ` <span class="from-stash">${HW_ICON.town}In your stash</span>`;
  if (a.req?.level && (S.level || 0) < a.req.level) {  // the gem won't work at your level yet
    const at = ["str", "dex", "int"].filter((k) => a.req[k]).map((k) => `${a.req[k]} ${{ str: "Str", dex: "Dex", int: "Int" }[k]}`).join(", ");
    title += ` <span class="sa-req" title="This gem level needs character level ${a.req.level}${at ? ` and ${at}` : ""}. You're level ${S.level}">Needs Lv ${a.req.level}</span>`;
  }
  if (a.attr_short?.length) {  // your Strength, Dexterity or Intelligence is too low for this gem level
    const at = a.attr_short.map(([k, need]) => `${need} ${ATTR_ABBR[k]}`).join(", ");
    title += ` <span class="sa-req" title="${esc(a.attr_short.map(([k, need, have]) => `${need} ${ATTR_ABBR[k]}, you have ${have}`).join(". "))}. The gem won't work until you have them: take attribute points on the tree or find them on gear">Needs ${at}</span>`;
    if (a.kind === "level_gem") sub += ` At level ${a.to_level} it needs ${esc(at)}, more than you have.`;
  }
  const unsure = a.unsure || a.ask;
  if (unsure) title += ` <span class="sa-call" title="The guide doesn't settle this one. Open the panel to ask Claude">Your call</span>`;
  const open = !!howOpen[a.id];
  // one control per row: How? opens the picture steps, and Ask sits at the end of them when the guide is unsure
  const steps = howToHtml(a, true);
  // by default a card is its picture and title; the words open with How? or Why?.
  // A picture list (which support goes where, in order) stays on the card.
  const list = (sub.match(/<ol[\s\S]*<\/ol>/) || [""])[0];
  const words = sub.replace(list, "").trim();
  const info = `${words ? `<div class="sa-sub">${words}</div>` : ""}${a.why ? `<div class="sa-why"><span>Why</span>${esc(a.why)}</div>` : ""}${alts.length ? `<div class="sa-alts"><span class="hint">Or</span>${alts.join("")}</div>` : ""}`;
  const more = steps || unsure || info ? `<div class="sa-more ${open ? "" : "closed"}"><div>${info ? `<div class="sa-info">${info}</div>` : ""}${steps}${unsure ? `<div class="sa-askrow"><span>The guide doesn't settle this one.</span>${skAskBtn(a)}</div>` : ""}</div></div>` : "";
  return `<div class="sk-act ${a.kind} ${a.move_to ? "move" : ""} ${unsure ? "unsure" : ""} ${a.locked ? "locked" : ""}" data-how-id="${esc(a.id)}">
    <div class="sa-what">${what}</div>
    <div class="sa-text"><div class="sa-title">${title}</div>${list ? `<div class="sa-sub">${list}</div>` : ""}</div>
    <div class="sa-side">${more ? `<button class="how-btn ${open ? "on" : ""}" data-how>${steps ? "How?" : "Why?"}</button>` : ""}</div>
    ${more}
  </div>`;
}

function drawActions() {
  const acts = (S.actions || []).filter((a) => ["ascendancy", "item_skill", "socket_gem", "socket_support", "cut_gem", "level_gem", "cut_support", "swap_support", "drop_skill"].includes(a.kind));
  // order: what your uncut gems do first, then swaps, then old skills to remove
  const later = (a) => (a.kind === "swap_support" ? 1 : a.kind === "drop_skill" ? 2 : 0);
  acts.sort((a, b) => later(a) - later(b));
  const asc = S.ascendancy || {};
  $("sk-acts").innerHTML = (asc.mismatch ? `<p class="hint sk-asc-note">You are ${/^[aeiou]/i.test(asc.mine) ? "an" : "a"} ${esc(asc.mine)}. This guide's ascendancy is ${esc(asc.guide)}, so Copilot leaves its ascendancy steps out of your advice.</p>` : "")
    + (acts.length ? acts.map((a, i) => actionRow(a).replace('<div class="sk-act', `<div style="--i:${i}" class="sk-act`)).join("") : "")
    + wishHtml(!acts.length);

  // the order to get things in: skill gems on one line, supports on the next, each as a chain
  const plan = S.gap?.gem_plan?.get_next || [];
  const gems = plan.filter((x) => x.kind === "gem").map((x) => ({ art: img(skillArt(x.name) || gemArt(x.name), x.name, "gemph"), name: x.name, sub: x.optional ? "Optional" : x.why ? "This act" : "", tip: x.why, wait: x.optional }));
  const nn = (acts.find((a) => a.kind === "level_gem" && a.next_new?.length)?.next_new || []).filter((x) => !gems.some((g) => g.name === x.name));
  nn.forEach((x) => gems.push({ art: img(skillArt(x.name) || gemArt(x.name), x.name, "gemph"), name: x.name, sub: `Level ${x.tier} uncut`, tip: `Needs a Level ${x.tier} uncut skill gem` }));
  const owned = new Set(S.owned?.gems || []);
  const sups = plan.filter((x) => x.kind === "support").sort((a, b) => (owned.has(b.for) - owned.has(a.for)) || ((a.rank ?? 99) - (b.rank ?? 99)))
    .slice(0, 7).map((x) => ({ art: `<span class="alt-pair">${pairArt(x.for, x.name)}</span>`, name: x.name, sub: `in ${x.for}`, tip: x.why, wait: !owned.has(x.for) }));
  $("sk-lookout").innerHTML = gemChain("Skill gems", gems) + gemChain("Supports", sups);
}

// what each kind of uncut gem should become when you find one (S.gem_wishlist), shown even with none in hand
function wishHtml(empty) {
  const w = S.gem_wishlist || [];
  if (!w.length) return empty ? `<div class="sk-done">${KIND_SVG.gem}<span>Nothing to do with your gems right now.</span></div>` : "";
  const card = (x) => {
    const tok = uncutTok(x.kind === "support" ? "support" : x.kind === "spirit" ? "spirit" : "skill", `${x.need_level}+`, 1, true);
    const art = x.kind === "support" ? `<span class="wl-pair">${pairArt(x.for, x.make)}</span>` : hexGem(x.make, null, x.kind === "level" ? "" : "new");
    const title = x.kind === "level" ? `Level up ${esc(x.make)}` : `Cut ${esc(x.make)}`;
    const head = x.optional ? "Uncut skill gem, optional pick" : { skill: "Uncut skill gem", spirit: "Uncut spirit gem", level: "Uncut skill gem, no new gem fits", support: "Uncut support gem" }[x.kind];
    const sub = x.kind === "level" ? `Level ${x.from_level} to ${x.need_level}. Any uncut skill gem of level ${x.need_level} or higher does it.`
      : x.kind === "support" ? `Put it in ${esc(x.for)}. Needs an uncut support gem of level ${x.need_level} or higher.`
      : `Needs an uncut ${x.kind === "spirit" ? "spirit" : "skill"} gem of level ${x.need_level} or higher.`;
    const then = x.kind === "level" ? (x.then || []).map((t) => `a level ${t.need_level} gem goes to ${esc(t.name)}`).join(", ")
      : (x.then || []).map((t) => `${esc(t.name)}${t.for ? ` in ${esc(t.for)}` : ""} (level ${t.need_level})`).join(", ");
    return `<div class="wl-card ${x.kind}" title="${esc(x.why || "")}">
      <div class="wl-head">${head}</div>
      <div class="wl-flow">${tok}${ARROW}${art}</div>
      <b>${title}</b><span>${sub}</span>${then ? `<i>${x.kind === "level" ? "Lower: " : "Then: "}${then}</i>` : ""}</div>`;
  };
  return `<div class="wl ${empty ? "empty" : ""}">
    <div class="wl-title">${!empty ? "When you find another uncut gem"
      : (S.live?.uncut?.length || S.live?.stash_uncut?.length) ? "The uncut gems you have are too low for anything the guide wants yet. When you find a better one, make it this:"
      : "No uncut gems right now. When you find one, make it this:"}</div>
    <div class="wl-grid">${w.map(card).join("")}</div></div>`;
}

// one row of the gem path: numbered steps joined by arrows, the first one marked as next
function gemChain(label, items) {
  if (!items.length) return "";
  return `<div class="gp-row"><span class="lo-label">${label}</span><ol class="gp">${items.map((x, i) =>
    `${i ? '<li class="gp-arrow" aria-hidden="true">&rsaquo;</li>' : ""}<li class="gp-step ${i === 0 ? "next" : ""} ${x.wait ? "wait" : ""}" title="${esc(x.tip || "")}">
      <span class="gp-n">${i + 1}</span>${x.art}<span class="gp-t"><b>${esc(x.name)}</b>${x.sub ? `<small>${esc(x.sub)}</small>` : ""}</span></li>`).join("")}</ol></div>`;
}

// copy an Ask question (copyText lives in core.js)
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-sk-ask]");
  if (!b) return;
  copyText(b.dataset.skAsk);
  toast({ kind: "done", art: CHECK_ART, title: "Question copied", sub: "Paste it into Claude" });
  b.lastChild.textContent = "Copied";
  setTimeout(() => { if (b.isConnected) b.lastChild.textContent = "Ask Claude"; }, 3000);
});

// ---------- section 2: your setup ----------
// where a skill comes from, when it isn't a plain skill gem: a spirit gem, an ascendancy node or a worn item
const SRC_SVG = {
  spirit: '<svg viewBox="0 0 20 20"><path d="M10 3c3 3 4 5 4 8a4 4 0 01-8 0c0-3 1-5 4-8z"/></svg>',
  ascendancy: '<svg viewBox="0 0 20 20"><path d="M10 3l2 4.5 5 .5-3.8 3.3 1.2 4.9L10 13.6 5.6 16.2l1.2-4.9L3 8l5-.5z"/></svg>',
  item: '<svg viewBox="0 0 20 20"><path d="M13 3l4 4-8 8-3 1 1-3zM5 15l-2 2"/></svg>',
};
function skSrcOf(name, g) {
  const s = (S.skill_sources || {})[name];
  if (s) return s;
  return g?.spirit ? { from: "spirit" } : null;
}
function skSrcLabel(s) {
  if (!s) return "";
  if (s.from === "item" && s.worn === false) return `Comes from ${s.label}`;  // an item you don't wear: no gem gives it
  return s.from === "spirit" ? "Spirit gem" : s.from === "ascendancy" ? (s.what ? `From ${s.what}` : "From your ascendancy") : s.what ? `From your ${s.what}` : "From an item";
}
function skSrcTip(s) {
  return s.from === "spirit" ? "A spirit gem: a buff that reserves spirit instead of a skill you press"
    : s.from === "ascendancy" ? "Comes from a node in your ascendancy, not a gem you cut"
    : s.worn === false ? `No gem gives this skill. Equip ${s.items?.length > 1 ? "one of: " + s.items.join(", ") : s.label} to get it`
    : "Comes from an item you wear. Take the item off to lose it";
}
// "Skill gem", "Spirit gem", "Ascendancy skill · From First Blood", "Item skill · From your Urn Trap"
function skTypeLine(s) {
  const t = { gem: "Skill gem", spirit: "Spirit gem", ascendancy: "Ascendancy skill", item: "Item skill" }[s?.from || "gem"];
  const from = s && s.from !== "spirit" ? ` · ${esc(skSrcLabel(s))}` : "";
  return `<span class="sk-gl-type ${s?.from || "gem"}">${t}</span>${from}`;
}
// faint golden runes that appear around an ascendancy skill's gem and fade, like an ascendancy trial's sigils
const SK_RUNES = ["M5 2v16M5 6l6-3M5 10l6-3", "M4 18V2l7 5-7 5 7 6", "M8 2v16M3 6l5 4 5-4M3 14l5-4 5 4", "M3 2l10 16M13 2L3 18M8 2v16", "M4 2v16h8M4 9h6",
  "M8 2l5 8-5 8-5-8z", "M3 4h10M8 4v14M4 18h8"]  // the last two show over the gem itself
  .map((d) => `<i><svg viewBox="0 0 16 20"><path d="${d}"/></svg></i>`).join("");
// spirit gems: soft, curling ghost sigils that rise through the smoke, warped like the gem
const SK_SIGILS = ["M8 18c-5-3-5-9 0-12 4-2 6 2 3 4-2 1-3-1-1-2", "M4 16c0-6 8-6 8-12M4 10h8", "M8 2c3 3-3 5 0 8s-3 5 0 8", "M3 14c3-8 7-8 10 0M8 4v6",
  "M5 3c6 2 6 12 0 14M11 3c-6 2-6 12 0 14", "M8 3a5 5 0 1 0 .1 0M8 8v8"]
  .map((d) => `<i><svg viewBox="0 0 16 20"><path d="${d}"/></svg></i>`).join("");
// shadow smoke that curls up from a spirit gem
// "Lv 3 uncut" on a support you still need: the uncut support gem level it's cut from, green when you have one
// the same for a skill or spirit gem you don't have yet
function gemNeed(name) {
  const g = S.gem_tiers?.[name];
  if (!g) return "";
  const have = [...(S.live?.uncut || []), ...(S.live?.stash_uncut || [])].find((u) => u.kind === g.kind && (u.level || 0) >= g.tier);
  return `<span class="ss-need ${have ? "have" : ""}" title="${have ? `Cut it from your level ${have.level} uncut ${g.kind} gem${have.where === "bag" ? " in your bag" : " in your stash"}` : `Needs an uncut ${g.kind} gem of level ${g.tier} or higher`}">Lv ${g.tier}+ uncut</span>`;
}
function supNeed(sp) {
  const t = S.sup_tiers?.[sp];
  if (!t) return "";
  const have = [...(S.live?.uncut || []), ...(S.live?.stash_uncut || [])].find((u) => u.kind === "support" && (u.level || 0) >= t);
  return `<span class="ss-need ${have ? "have" : ""}" title="${have ? `Cut it from your level ${have.level} uncut support gem${have.where === "bag" ? " in your bag" : " in your stash"}` : `Needs an uncut support gem of level ${t} or higher`}">Lv ${t}+ uncut</span>`;
}
const SK_SMOKE = `<span class="sk-smoke" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i></span>`;
// the moving bits behind a gem, by where it comes from: a spirit gem's smoke and ghost echo, an ascendancy skill's embers
function skFx(src, name) {
  if (src?.from === "spirit") return SK_SMOKE + `<span class="sk-echo" aria-hidden="true">${artFor("gem", name)}</span><span class="sk-sigils" aria-hidden="true">${SK_SIGILS}</span>`
    + `<span class="sk-smoke front" aria-hidden="true"><i></i><i></i><i></i><i></i></span>`;  // wisps in front, so the smoke wraps the gem
  if (src?.from === "ascendancy") return `<span class="sk-halo" aria-hidden="true"></span><span class="sk-runes" aria-hidden="true">${SK_RUNES}</span>`;
  if (src?.from === "item") return SK_SMOKE + SK_SHARDS + `<span class="sk-smoke front" aria-hidden="true"><i></i><i></i><i></i><i></i></span>`;
  return "";
}
// skill gems: the hexagon's outline lifts off and fades, while shards drift up. Item skills: edge smoke and shards
const SK_SHARDS = `<span class="sk-shards" aria-hidden="true">${"<i></i>".repeat(8)}</span>`;
const SK_LINE = (late) => `<span class="sk-hexline${late ? " late" : ""}" aria-hidden="true"><svg viewBox="0 0 54 60" preserveAspectRatio="none"><polygon points="27,1 53,15.5 53,44.5 27,59 1,44.5 1,15.5"/></svg></span>`;
const skPlainFx = () => SK_LINE(0) + SK_LINE(1) + SK_SHARDS;
const skSrcMark = (s) => (s ? `<i class="src-mark ${s.from}" title="${esc(skSrcTip(s))}">${SRC_SVG[s.from]}</i>` : "");

// what your Strength, Dexterity or Intelligence lacks for a gem (S.gem_attrs, from live attributes):
// red when the gem at its level now won't work, calm when only the guide's level for the act needs more
const ATTR_ABBR = { str: "Str", dex: "Dex", int: "Int" };
function attrLine(n, skill, small = false) {
  const w = S.gem_attrs?.[String(n)]?.[skill];
  if (!w) return "";
  const txt = (list) => list.map(([k, need, have]) => `${need} ${ATTR_ABBR[k]} (you have ${have})`).join(", ");
  if (w.now?.length) return `<div class="sk-attr bad ${small ? "sm" : ""}" title="A gem whose attribute needs you don't meet can't be used. Take attribute points on the tree or find them on gear.">Needs ${txt(w.now)}. It won't work until then</div>`;
  if (w.aim?.length) return `<div class="sk-attr ${small ? "sm" : ""}" title="Before you level this gem to the guide's level, get these attributes on the tree or on gear.">Lv ${w.aim_level} needs ${txt(w.aim)}</div>`;
  return "";
}

// an uncut gem you have (bag or stash) that would take this skill to the guide's level
const uncutCloses = (skill, target, lv) => {
  const kind = skSrcOf(skill)?.from === "spirit" ? "spirit" : "skill";
  return [...(S.live?.uncut || []), ...(S.live?.stash_uncut || [])].some((u) => u.kind === kind && (u.level || 0) >= target && (u.level || 0) > (lv ?? 0));
};

function setupCard(g, n) {
  const has = ownsGem(g.skill), inf = info(g.skill), st = stepFor(g.skill);
  const lv = has ? liveLv(g.skill) : null;
  const sock = has ? socketed(g.skill) : [];
  const wrong = sock.filter((s) => !okSup(g, s));
  const missing = g.supports.filter((sp) => !ownsSup(g.skill, sp));
  const otherAsc = !has && (S.gap?.skills || []).find((x) => x.skill === g.skill)?.other_asc;
  const inBag = !has && (S.live?.bag_gems || []).some((x) => x.name === g.skill);  // cut, not socketed yet
  const opt = !has && !inBag && optionalFor(n).has(g.skill);
  const state = otherAsc ? "other" : opt ? "optional" : !has ? "missing" : wrong.length ? "wrong" : missing.length ? "partial" : "ready";
  const src = skSrcOf(g.skill, g);
  const badge = g.set === "set2" ? "Weapon set 2" : g.set === "set1" ? "Weapon set 1" : "";
  const allMove = wrong.length && wrong.every((sp) => (S.actions || []).some((a) => a.kind === "swap_support" && a.move_to && a.for === g.skill && a.icon?.name === sp));
  const attrLow = has && S.gem_attrs?.[String(setupData(n).act ?? n)]?.[g.skill]?.now?.length;
  const status = attrLow ? "Attributes too low" : { other: `From the ${otherAsc} ascendancy, not yours`, optional: "Optional. Add it once the rest feels easy", missing: inBag ? ((S.actions || []).find((x) => x.kind === "socket_gem" && x.gem === g.skill && x.locked)
    ? `In your bag. Needs level ${(S.actions || []).find((x) => x.kind === "socket_gem" && x.gem === g.skill).req.level}` : "In your bag. Socket it") : src?.from === "item" && src.worn === false ? skSrcLabel(src) : "Get this gem", wrong: allMove ? "Move a support" : "Swap a support", partial: `${missing.length} support${missing.length > 1 ? "s" : ""} to get`, ready: g.ahead ? `Act ${g.ahead} setup` : "Ready" }[state];
  const low = has && g.level && lv != null && lv < g.level;
  const fix = low && uncutCloses(g.skill, g.level, lv);  // red only when you can do something about it now
  // level 1 means "keep it at level 1", unless this act's level-up order levels it again (Shroud in act 2)
  const keep1 = g.level <= 1 && !levelOrderFor(n).includes(g.skill);

  // a support in the wrong skill that another skill wants: "move" instead of "get" and "swap out"
  // supports leaving an old skill the guide dropped count as moves too
  const moves = (S.actions || []).filter((a) => a.kind === "swap_support" && a.move_to)
    .concat((S.actions || []).filter((a) => a.kind === "drop_skill").flatMap((a) => (a.moves || []).map((m) => ({ for: a.gem, move_to: m.to, icon: { name: m.name } }))));
  const rows = g.supports.map((sp) => {
    const on = ownsSup(g.skill, sp), mv = !on && moves.find((a) => a.move_to === g.skill && a.icon?.name === sp);
    return `<button class="sk-sock ${on ? "on" : "off"} ${mv ? "move" : ""}" ${ownBtn("support", g.skill + "/" + sp, !on)} title="${on ? "Socketed. Click to untick" : mv ? `It's in ${esc(mv.for)} now. Move it here` : "Not socketed yet. Click to tick it by hand"}">
      ${supIco(sp)}<span class="ss-name">${esc(sp)}</span>${!on && !mv ? supNeed(sp) : ""}<span class="ss-state">${on ? "In" : mv ? `From ${esc(mv.for)}` : "Get"}</span></button>`;
  }).concat(wrong.map((sp) => {
    const mv = moves.find((a) => a.for === g.skill && a.icon?.name === sp);
    return `<div class="sk-sock bad ${mv ? "move" : ""}" title="${mv ? `The guide uses it in ${esc(mv.move_to)}` : "Socketed, but the guide doesn't use it here"}">
      ${supIco(sp)}<span class="ss-name">${esc(sp)}</span><span class="ss-state">${mv ? `Move to ${esc(mv.move_to)}` : "Swap out"}</span></div>`;
  }));

  return `<div class="sk-card ${state} ${src ? "src-" + src.from : ""}">
    <div class="sc-top">
      <button class="sc-gem" ${ownBtn("gem", g.skill, !has)} title="${has ? "You have it. Click to untick" : "Click to tick it by hand"}">${hexGem(g.skill, lv, fix ? "low" : "")}</button>
      <div class="sc-id">
        <div class="sc-name">${esc(g.skill)}</div>
        <div class="sc-tags">${inf.role ? `<span class="role">${esc(inf.role)}</span>` : ""}${src ? `<span class="badge src ${src.from}" title="${esc(skSrcTip(src))}">${esc(skSrcLabel(src))}</span>` : ""}${badge ? `<span class="badge">${esc(badge)}</span>` : ""}${g.level && (g.level > 1 || keep1) ? `<span class="badge ${fix ? "bad" : ""}" title="${g.level <= 1 ? "The guide keeps it at level 1 for now, or it costs too much mana" : `The guide's level for this gem in this act. Yours is ${lv ?? "unknown"}.${fix ? " An uncut gem you have can raise it." : ""}`}">${g.level <= 1 ? "Keep at Lv 1" : `Aim for Lv ${g.level}`}</span>` : ""}</div>
        <div class="sc-status">${status}${state === "missing" && !inBag ? gemNeed(g.skill) : ""}${g.supports.length && has ? `<span class="sc-pips" title="${g.supports.length - missing.length} of ${g.supports.length} supports in">${g.supports.map((sp) => `<i class="${ownsSup(g.skill, sp) ? "on" : ""}"></i>`).join("")}</span>` : ""}</div>
      </div>
      <span class="sc-info">${infoBtn(skillNote(n, g.skill), g.skill)}</span>
    </div>
    ${has ? attrLine(setupData(n).act ?? n, g.skill) : ""}
    ${rows.length ? `<div class="sc-socks">${rows.join("")}</div>` : has ? `<div class="sc-nosup">No supports in this setup</div>` : ""}
    ${!has && st && !inBag ? `<div class="sc-how">${KIND_SVG.gem}<span>${esc(/-auto-/.test(st.id || "") ? st.short || st.text : st.text)}${st.act !== n ? ` <span class="hint">(act ${st.act})</span>` : ""}</span></div>` : ""}
  </div>`;
}

// ---------- your skills as the game lists them, with each socket marked: right, swap it, add one, needs a socket ----------
function skillListHtml(n, cards) {
  // with no live read (game closed, or live sync off) the rows come from your PoB save or what you marked
  const L = S.live || {}, order = L.gem_order || [];
  const want = Object.fromEntries(cards.map((g) => [g.skill, g]));
  // your act: your skills as the game lists them, plus the guide's missing ones. Another act: its setup only
  const names = n === S.act ? [...order.filter((x) => x !== "Dagger Stab"), ...cards.map((g) => g.skill).filter((x) => !order.includes(x))]
    : cards.map((g) => g.skill);
  const acts = S.actions || [];
  const drop = new Set(n === S.act ? acts.filter((a) => a.kind === "drop_skill").map((a) => a.gem) : []);
  const row = (name) => {
    const g = want[name], has = order.length ? order.includes(name) : ownsGem(name), src = skSrcOf(name, g), lv = has ? liveLv(name) : null;
    const sockets = has ? (L.gem_sockets?.[name] || 2) : 0;
    const inn = has ? (L.gem_supports?.[name] || socketed(name)) : [];
    const wanted = g?.supports || [];
    const toAdd = wanted.filter((sp) => !inn.includes(sp));
    const socks = [];
    for (let i = 0; i < Math.max(sockets, has ? Math.min(inn.length + toAdd.length, 6) : 0); i++) {
      if (i < inn.length) {
        const sp = inn[i], ok = !g || okSup(g, sp);
        const sw = !ok && acts.find((a) => a.kind === "swap_support" && a.for === name && a.icon?.name === sp);
        const tip = ok ? `${sp}: right where the guide wants it` : sw?.move_to ? `Move ${sp} to ${sw.move_to}` : sw?.to ? `Swap ${sp} for ${sw.to}` : `The guide doesn't use ${sp} here`;
        socks.push(`<span class="sk-gl-sock ${ok ? "ok" : "swap"}" title="${esc(tip)}">${supIco(sp)}</span>`);
      } else if (i < sockets) {
        const sp = toAdd[i - inn.length];
        socks.push(sp ? `<span class="sk-gl-sock add" title="${esc(`Add ${sp} here`)}">${supIco(sp)}<i>+</i></span>` : `<span class="sk-gl-sock empty" title="Empty socket"></span>`);
      } else {
        const sp = toAdd[i - inn.length];
        socks.push(`<span class="sk-gl-sock need" title="${esc(`${sp} needs one more socket. Use a Lesser Jeweller's Orb on ${name}`)}">${supIco(sp)}</span>`);
      }
    }
    // what this row needs, in a few words
    const bag = (L.bag_gems || []).find((x) => x.name === name);
    const lock = acts.find((a) => a.kind === "socket_gem" && a.gem === name && a.locked);
    const swaps = inn.filter((sp) => g && !okSup(g, sp)).length, adds = toAdd.filter((sp, i) => inn.length + i < sockets).length, needs = has ? Math.max(0, toAdd.length - Math.max(0, sockets - inn.length)) : 0;
    let note, tone;
    // an old spirit gem stays until the new one from the guide is socketed (Jagged Edge until Grim Bargain)
    const newSpirit = src?.from === "spirit" && cards.find((c) => skSrcOf(c.skill, c)?.from === "spirit" && !order.includes(c.skill));
    if (!g && has) [note, tone] = newSpirit ? [`Keep it until ${newSpirit.skill} is socketed`, "muted"]
      : src && src.from !== "spirit" ? [`Not in the guide now. ${skSrcLabel(src)}`, "muted"] : drop.has(name) ? ["Remove it", "bad"] : ["Not in the guide now", "muted"];
    else if (!has && !bag && optionalFor(n).has(name)) [note, tone] = ["Optional. Add it once the rest feels easy", "muted"];
    else if (!has) [note, tone] = bag ? [lock ? `In your bag. Needs level ${lock.req.level}` : "In your bag. Socket it", lock ? "warn" : "add"] : ["Get this gem", "add"];
    else if (S.gem_attrs?.[String(setupData(n).act ?? n)]?.[name]?.now?.length) [note, tone] = ["Attributes too low", "bad"];
    else if (swaps) [note, tone] = [`${swaps} support${swaps > 1 ? "s" : ""} to swap`, "bad"];
    else if (adds) [note, tone] = [`${adds} support${adds > 1 ? "s" : ""} to add`, "add"];
    else if (needs) [note, tone] = [`Needs a socket: Lesser Jeweller's Orb`, "warn"];
    else {
      // ready now, but the next level the guide wants needs more Str, Dex or Int
      const aim = S.gem_attrs?.[String(setupData(n).act ?? n)]?.[name];
      [note, tone] = aim?.aim?.length ? [`Lv ${aim.aim_level} needs ${aim.aim.map(([k, need]) => `${need} ${ATTR_ABBR[k]}`).join(", ")}`, "warn"] : [g?.ahead ? `Act ${g.ahead} setup` : "Ready", "good"];
    }
    return `<div class="sk-gl-row ${has ? "" : "missing"} ${tone} ${src ? "src-" + src.from : ""}">
      <div class="sk-gl-head">
        <span class="sk-gl-ico">${hexGem(name, lv, g && lv != null && g.level && lv < g.level && uncutCloses(name, g.level, lv) ? "low" : "")}</span>
        <span class="sk-gl-name"><b>${esc(name)}</b><small>${[skTypeLine(src), lv != null ? `Level ${lv}` : has ? "" : "Not socketed", g?.level > 1 ? `aim for ${g.level}` : ""].filter(Boolean).join(" · ")}</small></span>
        <div class="sk-gl-socks">${socks.join("")}</div>
        <span class="sk-gl-note ${tone}">${esc(note)}</span>
      </div>
    </div>`;
  };
  return `<div class="sk-gl">${names.map(row).join("")}</div>`;
}

// which of the guide's tabs the act follows: by your level, or one you pick (Maces instead of Swords)
function drawTabPick(n) {
  const raw = G.steps.acts.find((x) => x.act === n);
  const tabs = (raw?.stages || []).filter((x) => x.used || x.gems?.length);
  const wrap = $("sk-tab-wrap"), sel = $("sk-tab");
  if (!wrap) return;
  wrap.hidden = tabs.length < 2 || n >= END_ACT;
  if (wrap.hidden) return;
  const pick = S.setup_picks?.[String(n)] || "";
  const opts = [`<option value="">By your level</option>`, ...tabs.map((x) => {
    const lv = levelText(x);
    return `<option value="${esc(x.title.trim())}">${esc(x.title.trim())}${lv && !/\d/.test(x.title) ? ` (${esc(lv)})` : ""}</option>`;
  })].join("");
  if (sel.dataset.opts !== opts) { sel.innerHTML = opts; sel.dataset.opts = opts; }
  sel.value = pick;
  sel.dataset.act = n;
}
document.addEventListener("change", async (e) => {
  if (e.target.id !== "sk-tab") return;
  await post("/api/stage-setup", { act: +e.target.dataset.act, title: e.target.value || null }).catch(() => ({}));
  await refresh(true);
});

function drawSetup(n) {
  const a = actData(n);
  drawTabPick(n);
  $("sk-setup-title").textContent = n === S.act ? "Your setup" : n >= END_ACT ? `Setup for ${stageName(n).toLowerCase()}` : `Setup for act ${a.act}`;
  const sa = setupData(n); let cards = sa.gems;
  if (sa.stage) $("sk-setup-title").textContent += sa.stage_picked ? ` · ${sa.stage}` : ` · ${sa.stage} for your level`;
  else if (sa.act !== a.act && cards.length) $("sk-setup-title").textContent += `, using ${stageName(sa.act).toLowerCase().replace(/^act/, "act")}'s skills`;
  const groups = [
    { key: "set1", title: "Weapon set 1", sub: "Your main skills", test: (g) => g.set === "set1" },
    { key: "spirit", title: "Spirit", sub: "Buffs that reserve spirit", test: (g) => g.spirit && g.set !== "set1" && g.set !== "set2" },
    { key: "set2", title: "Weapon set 2", sub: "Boss tools", test: (g) => g.set === "set2" },
  ];
  const left = cards.filter((g) => !groups.some((x) => x.test(g)));
  // skills with no weapon set: your main skills, so they come first unless the guide splits them by set
  if (left.length) {
    const grp = { key: "other", title: cards.some((g) => g.set === "set1") ? "Other" : "Your skills", sub: "", test: (g) => left.includes(g) };
    if (cards.some((g) => g.set === "set1")) groups.push(grp); else groups.unshift(grp);
  }
  let i = 0;
  const used = groups.filter((gr) => cards.some(gr.test)).length;  // one group only: its header would repeat the tally
  if (cards.length) {
    $("skill-cards").innerHTML = skillListHtml(n, cards);
  } else $("skill-cards").innerHTML = cards.length ? groups.map((gr) => {
    const list = cards.filter(gr.test);
    if (!list.length) return "";
    if (used === 1) return `<div class="sk-grid">${list.map((g) => setupCard(g, n).replace('<div class="sk-card', `<div style="--i:${i++}" class="sk-card`)).join("")}</div>`;
    const ready = list.filter((g) => ownsGem(g.skill) && g.supports.every((sp) => ownsSup(g.skill, sp)) && !socketed(g.skill).some((x) => !okSup(g, x))).length;
    return `<div class="sk-group ${gr.key}"><div class="sk-group-h"><b>${gr.title}</b>${gr.sub ? `<span>${gr.sub}</span>` : ""}<i>${ready}/${list.length} ready</i></div>
      <div class="sk-grid">${list.map((g) => setupCard(g, n).replace('<div class="sk-card', `<div style="--i:${i++}" class="sk-card`)).join("")}</div></div>`;
  }).join("") : `<div class="card empty">The guide has no gems for ${esc(a.title)} yet.</div>`;

  // tally for a 3 second read
  let ready = 0, gems = 0, sups = 0, swaps = 0;
  const opt = optionalFor(n);
  cards = cards.filter((g) => ownsGem(g.skill) || !opt.has(g.skill));  // an optional gem you skip isn't missing
  cards.forEach((g) => {
    const has = ownsGem(g.skill);
    if (!has) { gems++; return; }
    const m = g.supports.filter((sp) => !ownsSup(g.skill, sp)).length;
    const w = socketed(g.skill).filter((s) => !okSup(g, s)).length;
    sups += m; swaps += w;
    if (!m && !w) ready++;
  });
  // nothing left for this act's setup: the Get ahead box shows what to do for the next act
  const needSock = n === S.act ? cards.filter((g) => ownsGem(g.skill)).reduce((t, g) => {
    const sock = S.live?.gem_sockets?.[g.skill] || 2, inn = socketed(g.skill).length, miss = g.supports.filter((sp) => !ownsSup(g.skill, sp)).length;
    return t + Math.max(0, inn + miss - sock);
  }, 0) : 0;
  skSetupDone = n === S.act && cards.length > 0 && !gems && !sups && !swaps && !needSock;
  const req = Object.entries(a.requirements || {}).map(([k, v]) => `${v} ${k[0].toUpperCase() + k.slice(1)}`).join(", ");
  const C = 2 * Math.PI * 7, frac = cards.length ? ready / cards.length : 0;
  const ring = `<svg class="sk-ring" viewBox="0 0 20 20"><circle class="sr-bg" cx="10" cy="10" r="7"/><circle class="sr-fg" cx="10" cy="10" r="7" stroke-dasharray="${(frac * C).toFixed(1)} ${C.toFixed(1)}"/></svg>`;
  $("sk-tally").innerHTML = cards.length ? `<span class="sk-t t-ok">${ring}<b>${ready}/${cards.length}</b> ready</span>
    ${req ? `<span class="sk-t t-req" title="The attributes your gems need for this setup. Take attribute points on the tree or find them on gear.">Gems need <b>${esc(req)}</b></span>` : ""}
    ${gems ? `<span class="sk-t t-miss"><b>${gems}</b> gem${gems > 1 ? "s" : ""} to get</span>` : ""}
    ${sups ? `<span class="sk-t t-part"><b>${sups}</b> support${sups > 1 ? "s" : ""} to get</span>` : ""}
    ${swaps ? `<span class="sk-t t-bad"><b>${swaps}</b> to swap</span>` : ""}` : "";

  // gems you have that this act's setup doesn't use
  const listView = cards.length;  // the list shows them itself
  const extra = listView ? [] : S.owned.gems.filter((x) => !cards.some((g) => g.skill === x));
  $("sk-extra").innerHTML = extra.length ? `<span class="hint">Not in this setup</span>${extra.map((x) => {
    const s = skSrcOf(x);
    return `<span class="sk-alt ${s ? "src-" + s.from : ""}" ${s ? `title="${esc(skSrcTip(s))}"` : ""}>${img(skillArt(x), x, "gemph")}${esc(x)}${liveLv(x) != null ? `<small>Lv ${liveLv(x)}</small>` : ""}${s && s.from !== "spirit" ? `<small>${esc(skSrcLabel(s).replace(/^(Comes from|From) (your )?/, "from "))}</small>` : ""}</span>`;
  }).join("")}` : "";
}

// ---------- section 3: later ----------
let skSetupDone = false;
function drawAhead(n, plan) {
  const box = $("sk-ahead");
  if (!box) return;
  // later acts' things you can already do (and the next act's preview once yours is done), from the server
  if (n === S.act && S.act >= S.game_act && S.act_prep) { box.innerHTML = prepHtml(S.act_prep); return; }
  if (!(n === S.act && skSetupDone && plan.next_act)) { box.innerHTML = ""; return; }
  const next = actData(plan.next_act), lv = S.live?.gem_levels || {};
  // gems to level toward the next act's targets
  const toLevel = (next.gems || []).filter((g) => g.level > 1 && ownsGem(g.skill) && (lv[g.skill] ?? 99) < g.level).map((g) => ({ name: g.skill, from: lv[g.skill], to: g.level }));
  const changes = plan.next_act_changes.slice(0, 5);
  box.innerHTML = `<div class="sk-ahead">
    <div class="sk-ahead-h"><svg viewBox="0 0 16 16"><path d="M3 8.5l3 3 7-7"/></svg><b>Act ${S.act}'s setup is done</b><span>Get ahead on act ${plan.next_act}</span></div>
    ${changes.length ? `<ul class="sk-ahead-list">${changes.map((c) => `<li><span class="one">${c.type === "new_skill" ? artFor("gem", c.skill) : artFor("support", c.to || c.from)}</span><span>${esc(c.text)}${c.how ? ` <span class="hint">${esc(c.how)}</span>` : ""}</span></li>`).join("")}</ul>` : ""}
    ${toLevel.length ? `<p class="sk-ahead-lv">Level up with spare uncut gems: ${toLevel.map((x) => `<b>${esc(x.name)}</b> ${x.from ?? "?"} to ${x.to}`).join(", ")}.</p>` : ""}
    ${!changes.length && !toLevel.length ? `<p class="hint">The guide has no gem changes for act ${plan.next_act}. Keep levelling and follow the route on the Overview page.</p>` : ""}
  </div>`;
}
async function drawLater(n) {
  const plan = (await planFor(n)).gem_plan;
  drawAhead(n, plan);
  $("changes-title").textContent = plan.next_act ? `Coming in act ${plan.next_act}` : "Next act";
  $("changes-count").textContent = plan.next_act_changes.length ? `${plan.next_act_changes.length} changes` : "";
  const label = { new_skill: "New", upgrade: "Upgrade", swap: "Swap", add: "Add", remove: "Drop", drop_skill: "Drop" };
  $("changes-box").innerHTML = plan.next_act_changes.length ? `<ul class="changes">${plan.next_act_changes.map((c) => `<li class="${c.type}">
      <span class="ct">${label[c.type] || c.type}</span>
      ${c.from && c.to ? `<span class="swap-pair">${artFor("support", c.from)}<span class="sw">&rsaquo;</span>${artFor("support", c.to)}</span>`
        : `<span class="one">${c.type === "new_skill" || c.type === "drop_skill" ? artFor("gem", c.skill) : artFor("support", c.to || c.from)}</span>`}
      <span class="cx">${esc(c.text)}${c.how ? `<span class="hint">${esc(c.how)}</span>` : ""}</span></li>`).join("")}</ul>`
    : `<p class="empty">${plan.next_act ? "The guide has no gem changes for the next act yet." : "This is the last act in the guide."}</p>`;
}

function drawRoadmap() {
  const acts = allStages().filter((a) => a.gems.length);
  const order = [];
  acts.forEach((a) => a.gems.forEach((g) => { if (!order.includes(g.skill)) order.push(g.skill); }));
  const cur = curAct("skills");
  $("roadmap").innerHTML = `<table class="rm"><thead><tr><th></th>${acts.map((a) => `<th class="${a.act === cur ? "cur" : ""}" data-act-pick="${a.act}">${esc(stageName(a.act))}<span>${esc(levelText(a))}</span></th>`).join("")}</tr></thead><tbody>
    ${order.map((skill) => `<tr><td class="rm-skill">${artFor("gem", skill)}<span>${esc(skill)}<span class="hint">${esc(info(skill).role || "")}</span></span></td>
      ${acts.map((a, i) => {
        const g = a.gems.find((x) => x.skill === skill);
        const prev = i ? acts[i - 1].gems.find((x) => x.skill === skill) : null;
        if (!g) return `<td class="${a.act === cur ? "cur" : ""}"><span class="rm-none"></span></td>`;
        const isNew = i > 0 && !prev;
        return `<td class="${a.act === cur ? "cur" : ""}">${isNew ? '<span class="rm-new">new</span>' : ""}<div class="rm-sups">${g.supports.map((sp) => {
          const added = prev && !prev.supports.includes(sp);
          return `<span class="rm-sup ${added ? "added" : ""}" title="${esc(sp)}${added ? " (new this act)" : ""}">${artFor("support", sp)}</span>`;
        }).join("") || '<span class="hint">in use</span>'}</div></td>`;
      }).join("")}</tr>`).join("")}
  </tbody></table>`;
}
document.addEventListener("click", (e) => {
  const th = e.target.closest("[data-act-pick]");
  if (!th) return;
  const n = +th.dataset.actPick;
  setStage(n);
});

function drawOrder(n) {
  const plan = [];
  G.steps.acts.forEach((ac) => ac.steps.forEach((s) => { if (s.kind === "gem" && s.gem) plan.push({ ...s, act: ac.act }); }));
  $("gem-plan").innerHTML = plan.map((s) => `<li class="${stepStatus(s.id) === "done" || ownsGem(s.gem) ? "done" : ""}">${img(skillArt(s.gem), s.gem, "gemph")}
    <span>${esc(s.text)}</span><span class="act-tag">act ${s.act}</span></li>`).join("");
  const order = actAssets(n).gem_order || [];
  $("support-order").innerHTML = order.length ? order.map((o) => {
    const [sup, skill] = o.split(" > ");
    return `<li class="${ownsSup(skill, sup) ? "done" : ""}">${img(supportArt(sup), sup, "gemph")}<span>${esc(sup)}</span><span class="for">on ${esc(skill)}</span></li>`;
  }).join("") : `<li style="display:block" class="empty">No order for this act yet.</li>`;
  $("gem-priority").innerHTML = chain(levelOrderFor(n));
}

// ---------- how to fight and what to level, from the guide's text for the act ----------
function drawPlay(n) {
  const where = n === S.act ? "" : n >= END_ACT ? ` in ${stageName(n).toLowerCase()}` : ` in act ${n}`;
  $("sk-rot-title").textContent = "How to fight" + where;
  $("sk-lvl-title").textContent = "Level-up order" + where;
  $("sk-rot").innerHTML = rotationHtml(n);
  $("sk-lvl").innerHTML = levelOrderHtml(n);
  const opts = actSec(n)?.gem_options || [];
  $("sk-opt-fold").style.display = opts.length ? "" : "none";
  $("sk-opt-count").textContent = opts.length ? opts.map((o) => o.title).join(", ") : "";
  $("sk-opts").innerHTML = opts.map((o) => `<div class="sk-opt"><h3>${esc(calm(o.title))}</h3>${tipList(o.lines)}</div>`).join("");
}

// ---------- page ----------
function drawSkills() {
  const n = curAct("skills");
  // a short line on what the page shows; your level and act are already in the sidebar and the act picker
  $("sk-where").textContent = (n === S.stage_auto ? "What to press, what to socket and what to cut next" : `The guide's skills for ${stageName(n).toLowerCase()}`)
    + (actData(n).stage ? ` · guide tab "${actData(n).stage}"` : "");
  drawBag();
  drawActions();
  drawPlay(n);
  drawSetup(n);
  drawLater(n);
  drawRoadmap();
  drawOrder(n);
}

PAGES.push(drawSkills);

// cards and gem rows fade in, one after another, when you open the page
window.addEventListener("hashchange", () => {
  if (location.hash !== "#skills") return;
  const p = $("page-skills");
  p.classList.remove("entering"); void p.offsetWidth; p.classList.add("entering");
  setTimeout(() => p.classList.remove("entering"), 1200);
});

// fold How to fight and Level-up order; the choice is kept between visits
const skFolds = JSON.parse(localStorage.getItem("skFolds") || "{}");
function skApplyFolds() {
  document.querySelectorAll("[data-fold]").forEach((c) => {
    const f = !!skFolds[c.dataset.fold];
    c.classList.toggle("folded", f);
    c.querySelector("[data-fold-btn]")?.setAttribute("aria-expanded", String(!f));
  });
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-fold-btn]");
  if (!b || e.target.closest(".info")) return;
  skFolds[b.dataset.foldBtn] = !skFolds[b.dataset.foldBtn];
  localStorage.setItem("skFolds", JSON.stringify(skFolds));
  skApplyFolds();
});
skApplyFolds();
