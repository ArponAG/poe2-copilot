// ---------- help for new players ----------
// howTo(action) turns an advisor action into picture steps: the key to press or the mouse
// button to use, then a few words. Game words in the steps get a plain explanation on hover.

const MOUSE = (btn) => `<svg class="hw-mouse ${btn}" viewBox="0 0 20 26"><rect x="2" y="1" width="16" height="24" rx="8"/><path d="M10 1v9M2 10h16"/>${btn === "left" ? '<path class="hit" d="M3 9V8a7 7 0 017-7v9z"/>' : btn === "right" ? '<path class="hit" d="M17 9V8a7 7 0 00-7-7v9z"/>' : ""}</svg>`;
const HW_ICON = {
  drag: '<svg viewBox="0 0 20 20"><path d="M7 11V4.5a1.5 1.5 0 013 0V10m0-1.5a1.5 1.5 0 013 0V10m0-.5a1.5 1.5 0 013 0V13a5 5 0 01-5 5h-1a5 5 0 01-4-2l-2.5-3.5a1.5 1.5 0 012.3-1.9L7 12"/></svg>',
  done: '<svg viewBox="0 0 20 20"><path d="M4 10l4 4 8-8"/></svg>',
  skills: '<svg viewBox="0 0 20 20"><path d="M10 2l6 4v8l-6 4-6-4V6z"/></svg>',
  town: '<svg viewBox="0 0 20 20"><path d="M3 17h14M4 17V9l6-5 6 5v8M8 17v-4h4v4"/></svg>',
  bag: '<svg viewBox="0 0 20 20"><path d="M5 7h10l1 10H4zM7.5 7V5.5a2.5 2.5 0 015 0V7"/></svg>',
};
const key = (k) => `<kbd class="hw-key">${k}</kbd>`;

// a small picture of your bag or a stash tab with the item's cells lit, so you can find it at a glance
function whereGrid(pos, grid, big = false) {
  if (!pos || !grid || grid[0] > 24 || grid[1] > 24) return "";  // special tabs have their own layout
  const [cols, rows] = grid, [x, y, w, h] = pos;
  const cells = [];
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
    const on = c >= x && c < x + w && r >= y && r < y + h;
    cells.push(`<i class="${on ? "on" : ""}"></i>`);
  }
  return `<span class="wg ${big ? "big" : ""}" style="--c:${cols};--r:${rows}" title="Column ${x + 1}, row ${y + 1}">${cells.join("")}</span>`;
}
const whereText = (pos) => pos ? `column ${pos[0] + 1}, row ${pos[1] + 1}` : "";

// plain words for game words, shown on hover
const WORDS = {
  "uncut skill gem": "A blank gem. Right-click it to turn it into any skill gem its level allows.",
  "uncut support gem": "A blank support. Right-click it to turn it into a support gem.",
  "uncut gem": "A blank gem. Right-click it to choose what it becomes.",
  "uncut spirit gem": "A blank gem for buffs. Right-click it to choose the buff.",
  "support": "A small gem that makes one skill stronger. It sits in a socket on that skill.",
  "socket": "A free slot on a skill gem where a support goes.",
  "skills panel": "The window with all your skill gems and their supports.",
  "passive tree": "The big web of small bonuses. You get 1 point each level.",
  "passive point": "You get 1 each level. Spend it on the passive tree.",
  "scroll of wisdom": "A common scroll. Right-click it, then click an item to see its stats.",
  "weapon set 2": "Your second set of weapons. Press X to switch to it.",
  "spirit": "A pool that buffs use. Each buff keeps some spirit while it's on.",
  "notable": "A big passive with a strong bonus. The small ones lead to it.",
  "vendor": "A shop person in town. Talk to them to buy and sell.",
};
// one pass with the longest words first, so "uncut support gem" wins over "support"
const WORD_RE = new RegExp(`\\b(${Object.keys(WORDS).sort((a, b) => b.length - a.length).map((w) => w.replace(/ /g, "\\s")).join("|")})s?\\b`, "gi");
function wordify(text) {
  const seen = new Set();
  return String(text).split(WORD_RE).map((part, i) => {
    if (i % 2 === 0) return esc(part);
    let k = part.toLowerCase().replace(/\s+/g, " ");
    if (!WORDS[k]) k = k.replace(/s$/, "");
    if (seen.has(k)) return esc(part);
    seen.add(k);
    return `<span class="hw-word" data-word="${esc(WORDS[k])}">${esc(part)}</span>`;
  }).join("");
}
function howTo(a) {
  const uncutLv = (a.uncut || "").match(/Level (\d+)/)?.[1];
  const bag = { ico: key("I"), text: "Open your bag" };
  const skills = { ico: `<span class="hw-ico">${HW_ICON.skills}</span>`, text: "Open your skills panel" };
  const drag = (text) => ({ ico: `<span class="hw-ico">${HW_ICON.drag}</span>`, text });
  const right = (text) => ({ ico: MOUSE("right"), text });
  const left = (text) => ({ ico: MOUSE("left"), text });
  const done = (text) => ({ ico: `<span class="hw-ico ok">${HW_ICON.done}</span>`, text });
  // where the uncut gem is: in the stash it has to come to your bag first
  const gemSteps = (kindWord) => {
    if (a.gem_where === "stash") return [
      { ico: `<span class="hw-ico">${HW_ICON.town}</span>`, text: "Go to town and open your stash" },
      a.gem_tab ? left(`Open your gem tab and find the uncut ${kindWord} gem in the Level ${a.gem_level} row`)
        : a.pos ? { ico: whereGrid(a.pos, a.grid), text: `Find the uncut ${kindWord} gem at ${whereText(a.pos)}${a.seen_at ? ` of the tab you opened ${a.seen_at.slice(5)}` : ""}` }
        : left(`Find the uncut ${kindWord} gem in your stash`),
      { ico: `${key("Ctrl")}${MOUSE("left")}`, text: "Ctrl-click it to move it to your bag" }];
    return [a.pos ? { ico: whereGrid(a.pos, a.grid), text: `Open your bag. The gem is at ${whereText(a.pos)}` } : bag];
  };
  switch (a.kind) {
    case "cut_gem": {
      const g = a.choices?.[0]?.name;
      if (!g) return [];
      const spirit = /Spirit/i.test(a.uncut || "");
      return [...gemSteps(spirit ? "spirit" : "skill"), right(`Right-click the uncut ${spirit ? "spirit" : "skill"} gem${uncutLv ? ` (level ${uncutLv})` : ""}`), left(`Pick ${g} from the list`),
        spirit ? drag(`Put ${g} on a skill button and turn it on`) : drag(`Put ${g} on a free skill button`)];
    }
    case "level_gem":
      return [...gemSteps("skill"), right(`Right-click the uncut skill gem (level ${a.to_level})`), left(`Pick ${a.gem}`), done(`${a.gem} goes from level ${a.from_level} to ${a.to_level}`)];
    case "cut_support": {
      const cuts = a.cuts?.length ? a.cuts : a.choices?.[0] ? [{ name: a.choices[0].name, for: a.for || a.choices[0].for }] : [];
      if (!cuts.length) return [];
      const c = cuts[0];
      return [...gemSteps("support"), right("Right-click an uncut support gem"), left(`Pick ${c.name}`), drag(`Drag it into a free socket on ${c.for} in your skills panel`)]
        .concat(cuts.length > 1 ? [done(`Do the same for the other ${cuts.length - 1}, in the order shown`)] : []);
    }
    case "swap_support": {
      const sup = a.icon?.name;
      if (a.move_to) return [skills, drag(`Drag ${sup} out of ${a.for}`), drag(`Drop it into a free socket on ${a.move_to}`)];
      return [skills, drag(`Take ${sup} out of ${a.for}`)].concat(a.to ? [drag(`Put ${a.to} in that socket`)] : []);
    }
    case "drop_skill": {
      const mv = (a.moves || []).flatMap((m) => [drag(`Drag ${m.name} out of ${a.gem}`), drag(`Drop it into a free socket on ${m.to}`)])
        .concat((a.keeps || []).map((k) => drag(`Drag ${k.name} out of ${a.gem} into your bag. It goes in ${k.for} later`)));
      return [skills, ...mv, drag(`Drag ${a.gem} out of its slot and into your bag`), done("Its button on your skill bar is free for a new skill")];
    }
    case "socket_gem":
      if (a.locked) return [];  // too low a level to use it yet
      return [{ ico: key("I"), text: "Open your bag" }, skills, drag(`Drag ${a.gem} from your bag into a free skill slot`), done("Put it on your skill bar")];
    case "socket_support":
      if (!a.ready) return [];
      return [{ ico: key("I"), text: "Open your bag" }, skills, drag(`Drag ${a.support} from your bag onto ${a.for}`), done(`It sits in ${a.for}'s free socket`)];
    case "ascendancy": {
      const sk = a.icon?.name;
      if (/^Socket /.test(a.title)) return [skills, drag(`Drag ${sk} from your skills list into a free slot`), done("Put it on your skill bar")];
      return [{ ico: `<span class="hw-ico">${KIND_SVG.ascendancy}</span>`, text: "Finish an ascendancy trial (the first one is in act 2)" },
        left(`Click ${a.node} on the ascendancy tree`), done(`${sk} shows up in your skills list. No gem needed`)];
    }
    case "passive": {
      const n = a.nodes?.[0]?.name;
      return [{ ico: key("P"), text: "Open the passive tree" }, left(`Click the glowing point${n ? `: ${n}` : ""}`), done("The app sees it in 2 seconds")];
    }
    case "gear":
      if (/^Identify/.test(a.title)) return [bag, right("Right-click a scroll of wisdom"),
        a.pos ? { ico: whereGrid(a.pos, a.grid), text: `Click the ${a.title.replace(/^Identify the /, "")} at ${whereText(a.pos)}` } : left(`Click the ${a.title.replace(/^Identify the /, "")}`),
        done("The app checks it again")];
      if (/from your stash$/.test(a.title)) {
        const item = a.title.replace(/^Get the /, "").replace(/ from your stash$/, "");
        return [{ ico: `<span class="hw-ico">${HW_ICON.town}</span>`, text: "Go to town and open your stash" },
          a.pos ? { ico: whereGrid(a.pos, a.grid), text: `Find the ${item} at ${whereText(a.pos)}${a.seen_at ? ` of the tab you opened ${a.seen_at.slice(5)}` : ""}` }
            : left(`Find the ${item}${a.seen_at ? ` (in a tab you opened ${a.seen_at.slice(5)})` : ""}`),
          drag("Drag it onto the matching slot on your character"), done("The app sees it in 2 seconds")];
      }
      if (/^Equip/.test(a.title)) {
        const item = a.title.replace(/^Equip the /, "");
        return [bag].concat(a.pos ? [{ ico: whereGrid(a.pos, a.grid), text: `It's at ${whereText(a.pos)} of your bag` }] : [])
          .concat([drag(`Drag the ${item} onto the matching slot on your character`), done("The app sees it in 2 seconds")]);
      }
      if (/^Look for/.test(a.title)) return [{ ico: `<span class="hw-ico">${HW_ICON.town}</span>`, text: "Talk to the weapon vendor in town" }, { ico: `${key("Ctrl")}${key("F")}`, text: "Paste the search from the Gear page" }, left("Buy the item that lights up")];
      return [];
    default:
      return [];
  }
}

function howToHtml(a, open = true) {
  const steps = howTo(a);
  if (!steps.length) return "";
  return `<ol class="hw ${open ? "" : "closed"}">${steps.map((s, i) => `<li class="hw-step" style="--i:${i}">
    <span class="hw-n">${i + 1}</span><span class="hw-pic">${s.ico}</span><span class="hw-t">${wordify(s.text)}</span></li>`).join("")}</ol>`;
}
// a small "How?" toggle for rows that start closed
const howBtn = (a) => howTo(a).length ? `<button class="how-btn" data-how>How?</button>` : "";
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-how]");
  if (!b) return;
  e.preventDefault();
  const row = b.closest(".do-row, .sk-act");
  const list = row?.querySelector(".sa-more") || row?.querySelector(".hw");
  if (!list) return;
  list.classList.toggle("closed");
  b.classList.toggle("on", !list.classList.contains("closed"));
  (howOpen[row.dataset.howId] = !list.classList.contains("closed"));
});
const howOpen = {};  // rows you opened stay open when the page redraws

// hover text for game words: the shared tooltip in core.js shows data-word

// ---------- welcome tour, shown once ----------
const TOUR = [
  { art: '<img src="/icons/copilot.svg" alt="">', title: "Hi! I'm your PoE2 Copilot", text: "I watch your game while you play and tell you what to do next. You don't need to know the game." },
  { art: `<span class="tour-card">Skills · Gear · Tree</span>`, title: "Three pages do the work", text: "Skills says what to do with your gems. Gear shows your weakest slots and where to buy better ones. Passive tree shows the next points to take." },
  { art: `<span class="tour-steps">${key("I")}${MOUSE("right")}${MOUSE("left")}</span>`, title: "Every task shows you how", text: "The pictures show which key to press and which mouse button to click. Hover a dotted word to see what it means." },
  { art: `<span class="tour-badge">2</span>`, title: "Numbers mean something's waiting", text: "A number next to a page, or a card at the top, means there's something there for you. Click it to go there." },
];
function showTour(i = 0) {
  let box = $("tour");
  if (!box) { box = document.createElement("div"); box.id = "tour"; document.body.appendChild(box); }
  const t = TOUR[i], last = i === TOUR.length - 1;
  box.innerHTML = `<div class="tour-box" style="animation-name:${i ? "tour-next" : "tour-in"}">
    <div class="tour-art">${t.art}</div><h2>${t.title}</h2><p>${t.text}</p>
    <div class="tour-dots">${TOUR.map((_, j) => `<i class="${j === i ? "on" : ""}"></i>`).join("")}</div>
    <div class="tour-btns">${last ? "" : `<button class="btn ghost small" data-tour="skip">Skip</button>`}<button class="btn primary" data-tour="${last ? "done" : i + 1}">${last ? "Let's go" : "Next"}</button></div></div>`;
  box.classList.add("on");
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-tour]");
  if (b) {
    const v = b.dataset.tour;
    if (v === "skip" || v === "done") { $("tour").classList.remove("on"); localStorage.setItem("tourDone", "1"); }
    else showTour(+v);
    return;
  }
  if (e.target.closest("#help-btn")) showTour(0);
});
if (!localStorage.getItem("tourDone")) setTimeout(() => showTour(0), 600);

// ---------- stash: check now, forget saved tabs ----------
const stashButtons = (tabs) => `<span class="stash-btns"><button class="btn small" data-stash="check" title="Read your stash tabs again right now">Check now</button>${tabs ? `<button class="btn ghost small" data-stash="forget" title="Forget the saved tabs. Open them again in town to save them fresh">Forget saved</button>` : ""}</span>`;
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-stash]");
  if (!b) return;
  const what = b.dataset.stash, old = b.textContent;
  b.disabled = true; b.textContent = what === "check" ? "Checking..." : "Forgetting...";
  const r = await post(`/api/stash/${what}`, {});
  if (what === "check") {
    b.textContent = r.error ? "Couldn't check" : !r.running ? "Game isn't open" : r.tabs ? `${r.tabs} tab${r.tabs === 1 ? "" : "s"}, ${r.gear} gear, ${r.gems} gems` : "No tabs yet";
  } else b.textContent = "Forgotten";
  await refresh();
  setTimeout(() => { if (b.isConnected) { b.textContent = old; b.disabled = false; } }, 2500);
});
