// Passive tree view: the whole tree, your guide's path and points on top, and every class's ascendancies.
(() => {
  const svg = $("tree-svg"), box = $("tree-box"), tip = $("tree-tip");
  const R = { small: 26, attribute: 26, jewel: 34, notable: 50, keystone: 62, start: 64, ascstart: 40 };
  const ART = (name) => `/data/tree/${name}.webp`;
  // node icons ship with the app, cropped from PoB's sprite sheet by tools/make_tree_art.py
  const nodeIcon = (path) => path ? "/data/tree/icons/" + path.replace(/^Art\/2DArt\/SkillIcons\//, "").replace(/^Art\//, "")
    .replace(/\.png$/i, ".webp").replace(/ /g, "_").split("/").map(encodeURIComponent).join("/") : null;
  const img = (path, name, cls = "") => path
    ? `<img src="${nodeIcon(path)}" alt="${esc(name)}" title="${esc(name)}" loading="lazy" data-ph="${initials(name)}" data-phc="${cls}">`
    : `<span class="ph ${cls}">${initials(name)}</span>`;
  const FAR = 6000, LABELS = 14000;  // view widths where small icons, then names, stop drawing
  let V = null, MAP = null, view = null, loadedFor = null;

  // duotone toolbar icons: the main shape and a lighter second tone (opacities in tree.css)
  const TOOL_ICONS = {
    search: '<circle class="d2" cx="9" cy="9" r="4.5"/><path class="d1" fill-rule="evenodd" d="M9 2.5a6.5 6.5 0 1 0 0 13a6.5 6.5 0 1 0 0-13zM9 4.5a4.5 4.5 0 1 1 0 9a4.5 4.5 0 1 1 0-9z"/><path class="d1" d="M12.8 14.2L14.2 12.8L17.2 15.8L15.8 17.2Z"/><circle class="d1" cx="16.5" cy="16.5" r="1"/>',
    order: '<rect class="d1" x="2.5" y="3.5" width="3" height="3" rx="1"/><rect class="d1" x="2.5" y="8.5" width="3" height="3" rx="1"/><rect class="d1" x="2.5" y="13.5" width="3" height="3" rx="1"/><rect class="d2" x="8" y="3.5" width="9.5" height="3" rx="1.5"/><rect class="d2" x="8" y="8.5" width="9.5" height="3" rx="1.5"/><rect class="d2" x="8" y="13.5" width="9.5" height="3" rx="1.5"/>',
    next: '<path class="d2" fill-rule="evenodd" d="M10 4.5a5.5 5.5 0 1 0 0 11a5.5 5.5 0 1 0 0-11zM10 5.9a4.1 4.1 0 1 1 0 8.2a4.1 4.1 0 1 1 0-8.2z"/><circle class="d1" cx="10" cy="10" r="2"/><rect class="d1" x="9" y="2" width="2" height="2.8" rx="1"/><rect class="d1" x="9" y="15.2" width="2" height="2.8" rx="1"/><rect class="d1" x="2" y="9" width="2.8" height="2" rx="1"/><rect class="d1" x="15.2" y="9" width="2.8" height="2" rx="1"/>',
    whole: '<circle class="d2" cx="10" cy="10" r="7.5"/><circle class="d1" cx="10" cy="10" r="3"/>',
    fit: '<rect class="d2" x="7" y="7" width="6" height="6" rx="1.5"/><path class="d1" d="M2.5 8V4.5a2 2 0 0 1 2-2H8V4.5H4.5V8Z"/><path class="d1" d="M17.5 8V4.5a2 2 0 0 0-2-2H12V4.5H15.5V8Z"/><path class="d1" d="M2.5 12V15.5a2 2 0 0 0 2 2H8V15.5H4.5V12Z"/><path class="d1" d="M17.5 12V15.5a2 2 0 0 1-2 2H12V15.5H15.5V12Z"/>',
    panel: '<rect class="d2" x="2.5" y="3.5" width="15" height="13" rx="2.5"/><path class="d1" d="M12 3.5H15a2.5 2.5 0 0 1 2.5 2.5V14a2.5 2.5 0 0 1-2.5 2.5H12Z"/>',
    info: '<circle class="d2" cx="10" cy="10" r="7.5"/><circle class="d1" cx="10" cy="6.5" r="1.2"/><rect class="d1" x="8.9" y="9" width="2.2" height="5.5" rx="1.1"/>'
  };
  const duo = (k) => `<svg viewBox="0 0 20 20" class="duo" aria-hidden="true">${TOOL_ICONS[k]}</svg>`;
  for (const [id, k] of [["show-order-btn", "order"], ["tree-next-btn", "next"], ["tree-whole", "whole"], ["tree-fit", "fit"], ["tree-panel-btn", "panel"]]) {
    if ($(id)) $(id).innerHTML = duo(k);
  }
  document.querySelector("#tree-search > svg")?.replaceWith(Object.assign(document.createElement("span"), { className: "ts-ico", innerHTML: duo("search") }));

  window.treeNeedsReload = () => {
    if (document.querySelector("#page-tree.active")) loadTree(curAct("tree"));
    else loadedFor = null;
  };

  async function getMap(cls) {
    if (MAP && MAP.cls === cls) return MAP;
    MAP = await (await fetch("/api/tree-map?cls=" + encodeURIComponent(cls))).json();
    return MAP;
  }

  window.loadTree = async (act, force) => {
    const key = act + "|" + (S?.owned?.updated_at || "") + "|" + (S?.owned?.nodes?.length || 0) + "|" + (S?.class || "");
    if (!force && key === loadedFor) return;
    const same = loadedFor && loadedFor.split("|")[0] === String(act);
    loadedFor = key;
    V = await (await fetch("/api/tree?act=" + act)).json();
    await getMap(V.cls);
    draw();
    side();
    if (!same || !view) fit(); else setView(view);  // keep your zoom when only your points changed
  };

  // always your own character: the class and ascendancy come from the game (the guide's until it says)
  const own = () => true;
  const shownAsc = () => V.asc;
  const clsOf = (name) => (MAP.classes || []).find((c) => c.name === name);
  const ascInfo = (id) => { for (const c of MAP.classes || []) for (const a of c.ascendancies) if (a.id === id) return { ...a, cls: c.name }; return null; };
  // a node as the shown ascendancy has it (Abyssal Lich renames some of Lich's)
  function eff(n) {
    const a = n?.alt?.[shownAsc()];
    return a ? { ...n, ...a, ascendancy: shownAsc() } : n;
  }

  function status(id) {
    if (!own()) return id === MAP.start ? "taken" : "none";
    const n = V.nodes[id];
    if (n?.t === "ascstart" && n.ascendancy === V.asc && V._amine.size) return "taken";  // you start there once you ascend
    if (n?.ascendancy) return V._amine.has(id) ? "taken" : V._aguide.has(id) ? "todo" : "none";
    if (V._next.has(id)) return "next";
    if (V._mine.has(id) || id === V.start) return V._guide.has(id) || id === V.start ? "taken" : "off";
    if (V._guide.has(id)) return "todo";
    return "none";
  }

  const COLORS = {
    taken: ["#c9a24a", "#f0d27e"], todo: ["#15171c", "#a88a43"], next: ["#6cc48a", "#a6e5bb"],
    off: ["#e06a5f", "#f09a91"], later: ["#4a3f27", "#8a7238"], none: ["#1b1e25", "#3a404c"], asc: ["#1d1a14", "#7a6436"],
  };

  function draw() {
    // only the ascendancy you have (or picked) is drawn, moved from its spot on PoB's rim into the
    // middle ring where the game shows it
    const cur = shownAsc(), AS = ascInfo(cur);
    V.nodes = {};
    for (const [id, raw] of Object.entries(MAP.nodes)) {
      if (!raw.ascendancy) { V.nodes[id] = raw; continue; }
      const n = eff(raw);
      if (AS && n.ascendancy === cur) V.nodes[id] = { ...n, x: +(raw.x - AS.x).toFixed(1), y: +(raw.y - AS.y).toFixed(1) };
    }
    V._guide = new Set(own() ? V.guide : []);
    V._mine = new Set(own() ? V.mine : []);
    V._next = new Set(own() ? V.next : []);
    V._amine = new Set(own() ? V.asc_mine || [] : []);
    V._aguide = new Set(own() ? V.asc_guide || [] : []);
    V._order = new Map((own() ? V.guide : []).map((id, i) => [id, i + 1]));
    const cls = clsOf(MAP.cls), start = MAP.nodes[MAP.start];
    const out = [];
    out.push(`<defs><clipPath id="clip-c" clipPathUnits="objectBoundingBox"><circle cx=".5" cy=".5" r=".5"/></clipPath>
      <radialGradient id="next-glow"><stop offset="0%" stop-color="#6cc48a" stop-opacity=".35"/><stop offset="100%" stop-color="#6cc48a" stop-opacity="0"/></radialGradient>
      <filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="14" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>`);

    // art: your class, or the ascendancy, in the middle with the ring
    out.push(`<g class="t-art" pointer-events="none">`);
    const mid = (cls?.ascendancies || []).find((a) => a.id === cur) || (AS?.art ? AS : cls);
    if (mid?.art) out.push(`<image href="${ART(mid.art)}" x="-1500" y="-1500" width="3000" height="3000" opacity="${AS ? 0.75 : 0.5}"/>`);
    out.push(`<image href="${ART("BGTree")}" x="-2000" y="-2000" width="4000" height="4000" opacity=".8"/>`);
    if (start) {
      const deg = 90 + Math.atan2(start.y, start.x) * 180 / Math.PI;
      out.push(`<image href="${ART("BGTreeActive")}" x="-2000" y="-2000" width="4000" height="4000" transform="rotate(${deg.toFixed(1)})"/>`);
    }
    out.push(`</g>`);

    const owned = (id) => status(id) === "taken";
    const onPath = (id) => ["taken", "todo", "next", "off"].includes(status(id));
    out.push(`<g class="t-edges" fill="none" stroke-linecap="round">`);
    // plain lines share one path per look: thousands of separate paths are what made zooming out slow
    const plain = new Map();
    for (const [a, b, arc] of MAP.edges) {
      const A = V.nodes[a], B = V.nodes[b];
      if (!A || !B) continue;
      let col = A.ascendancy ? "#3b3426" : "#252a33", w = 8, dash = "", glow = false;
      if (owned(a) && owned(b)) { col = "#d9b257"; w = 18; glow = true; }
      else if ((V._next.has(a) || V._next.has(b)) && (owned(a) || owned(b) || V._next.has(a) && V._next.has(b))) { col = "#6cc48a"; w = 14; }
      else if (onPath(a) && onPath(b)) { col = "#8a7238"; w = 12; dash = "26 18"; }
      else if ((A.unlock && A.unlock !== cur) || (B.unlock && B.unlock !== cur)) dash = "10 16";
      let d;
      if (arc) {
        let [cx, cy] = arc;
        if (A.ascendancy && AS) { cx -= AS.x; cy -= AS.y; }
        // radius from the nodes themselves, so a rounding gap never stretches the arc into a U
        const r = ((Math.hypot(A.x - cx, A.y - cy) + Math.hypot(B.x - cx, B.y - cy)) / 2).toFixed(1);
        const cross = (A.x - cx) * (B.y - cy) - (A.y - cy) * (B.x - cx);
        d = `M${A.x} ${A.y}A${r} ${r} 0 0 ${cross > 0 ? 1 : 0} ${B.x} ${B.y}`;
      } else d = `M${A.x} ${A.y}L${B.x} ${B.y}`;
      if (w === 8) { const k = col + "|" + dash; plain.set(k, (plain.get(k) || "") + d); continue; }
      out.push(`<path d="${d}" stroke="${col}" stroke-width="${w}"${dash ? ` stroke-dasharray="${dash}"` : ""}${glow ? ` filter="url(#glow)"` : ""}/>`);
    }
    for (const [k, d] of plain) {
      const [col, dash] = k.split("|");
      out.push(`<path d="${d}" stroke="${col}" stroke-width="8"${dash ? ` stroke-dasharray="${dash}"` : ""}/>`);
    }
    out.push(`</g>`);

    // zoomed far out the plain nodes are drawn as dots in two paths instead of thousands of groups
    const low = [], top = [], dots = { small: "", big: "" };
    const dot = (x, y, r) => `M${x - r} ${y}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0`;
    for (const [idStr, n] of Object.entries(V.nodes)) {
      const id = +idStr;
      const st = status(id), big = n.t === "notable" || n.t === "keystone";
      let r = R[n.t] || 26;
      const isStart = n.t === "start";
      // a class start isn't a node: the ring's start marker shows it, like in the game
      if (isStart) continue;
      const locked = n.unlock && n.unlock !== cur;
      // many "off" points on an early act are just ones you took later: muted, not red
      const later = st === "off" && (V.off || []).length > 6;
      const [fill, stroke] = st === "none" && n.ascendancy ? COLORS.asc : later ? COLORS.later : COLORS[st];
      const parts = [];
      if (st === "next") parts.push(`<circle cx="${n.x}" cy="${n.y}" r="${r + 6}" fill="none" stroke="#6cc48a" class="pulse"/>`);
      if (own() && id === V.next[0]) {
        // the very next point: a wide soft ring and a "Next" tag, readable even zoomed out
        parts.push(`<circle cx="${n.x}" cy="${n.y}" r="${r + 70}" fill="url(#next-glow)" pointer-events="none"/>
          <circle cx="${n.x}" cy="${n.y}" r="${r + 26}" fill="none" stroke="#a6e5bb" stroke-width="6" opacity=".8"/>
          <text x="${n.x}" y="${n.y - r - 64}" text-anchor="middle" font-size="64" font-weight="700" fill="#a6e5bb" paint-order="stroke" stroke="#0c0d10" stroke-width="12" class="tn-next">Next</text>`);
      }
      if (n.ascendancy && st === "taken") parts.push(`<circle cx="${n.x}" cy="${n.y}" r="${r + 16}" fill="none" stroke="#ffd27a" stroke-width="3" opacity=".55" filter="url(#glow)"/>`);
      parts.push(`<circle cx="${n.x}" cy="${n.y}" r="${r}" fill="${fill}" stroke="${stroke}" stroke-width="${big || n.ascendancy ? 6 : 4}"${st === "none" ? ` opacity="${locked ? 0.35 : 0.8}"` : ""}${locked ? ` stroke-dasharray="8 8"` : ""}${st === "taken" && (big || n.ascendancy) ? ` filter="url(#glow)"` : ""}/>`);
      if (n.icon && !isStart) {
        const s = (r - 5) * 2;
        const op = st === "none" ? (locked ? 0.25 : n.ascendancy ? 0.75 : 0.55) : st === "todo" ? 0.7 : 1;
        parts.push(`<image href="${nodeIcon(n.icon)}" x="${n.x - s / 2}" y="${n.y - s / 2}" width="${s}" height="${s}" clip-path="url(#clip-c)" opacity="${op}" preserveAspectRatio="xMidYMid slice"${big || n.ascendancy || st !== "none" ? "" : ` class="ics"`}/>`);
      }
      if (st === "next") {
        parts.push(`<circle cx="${n.x + r}" cy="${n.y - r}" r="28" fill="#6cc48a" stroke="#0c0d10" stroke-width="5"/>
          <text x="${n.x + r}" y="${n.y - r + 11}" text-anchor="middle" font-size="32" font-weight="700" fill="#0c1a10">${V.next.indexOf(id) + 1}</text>`);
      }
      // names only on your path; the rest are in the tooltip
      if (big && st !== "none") {
        const col = st === "none" ? (n.ascendancy ? "#b39a62" : "#6f6b63") : st === "taken" ? "#e3c06a" : "#e7e4dc";
        parts.push(`<text x="${n.x}" y="${n.y + r + 50}" text-anchor="middle" font-size="46" fill="${col}" paint-order="stroke" stroke="#0c0d10" stroke-width="8" class="lbl">${esc(n.name)}</text>`);
      }
      const g = `<g data-id="${id}" style="cursor:pointer">${parts.join("")}</g>`;
      if (n.ascendancy || st !== "none") top.push(g);
      else { low.push(g); if (big) dots.big += dot(n.x, n.y, 44); else dots.small += dot(n.x, n.y, 24); }
      if ($("show-order").checked && V._order.has(id) && st !== "next" && n.t !== "notable") {
        top.push(`<text x="${n.x}" y="${n.y + 9}" text-anchor="middle" font-size="30" font-weight="700" fill="${st === "taken" ? "#1b1408" : "#e3c06a"}" pointer-events="none">${V._order.get(id)}</text>`);
      }
    }
    out.push(`<g class="t-low">${low.join("")}</g><g class="t-lite" pointer-events="none"><path d="${dots.small}" fill="#2a2f39"/><path d="${dots.big}" fill="#4a4f5a"/></g><g>${top.join("")}</g>`);
    svg.innerHTML = out.join("");
    if (view) setView(view);
    drawHits();
  }

  // ----- search: find a node by name or stat, ring the hits, jump to one -----
  let query = "";
  const hits = () => {
    const q = query.trim().toLowerCase();
    if (q.length < 2 || !V?.nodes) return [];
    return Object.entries(V.nodes).filter(([, n]) => n.t !== "start" && ((n.name || "").toLowerCase().includes(q)
      || (n.stats || []).some((s) => s.toLowerCase().includes(q)))).map(([id, n]) => ({ id: +id, n }));
  };
  const kindRank = { keystone: 0, notable: 1, jewel: 2, ascstart: 3, attribute: 5, small: 4 };
  function drawHits() {
    svg.querySelector(".t-hits")?.remove();
    const list = hits();
    if (list.length) {
      const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
      g.setAttribute("class", "t-hits");
      g.setAttribute("pointer-events", "none");
      g.innerHTML = list.map(({ n }) => `<circle cx="${n.x}" cy="${n.y}" r="${(R[n.t] || 26) + 16}" fill="none" stroke="#e7e4dc" stroke-width="6"/>`).join("");
      svg.appendChild(g);
    }
    const box = $("tree-search-list");
    if (!box) return;
    const top = list.slice().sort((a, b) => (kindRank[a.n.t] ?? 9) - (kindRank[b.n.t] ?? 9)).slice(0, 8);
    box.innerHTML = query.trim().length < 2 ? "" : !list.length ? `<div class="ts-none">Nothing matches</div>`
      : `<div class="ts-count">${list.length} ${list.length === 1 ? "node" : "nodes"}</div>` + top.map(({ id, n }) => `<button class="ts-hit" data-focus="${id}">
          <span class="tp-ico xs">${img(n.icon, n.name)}</span><span class="ts-txt"><b>${esc(n.name)}</b><i>${esc((n.stats || [])[0] || "")}</i></span></button>`).join("");
  }
  $("tree-search-in")?.addEventListener("input", (e) => { query = e.target.value; drawHits(); });
  $("tree-search-in")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { const f = $("tree-search-list").querySelector("[data-focus]"); if (f) centerOn(+f.dataset.focus); }
    if (e.key === "Escape") { query = ""; e.target.value = ""; drawHits(); e.target.blur(); }
  });

  // ----- pan and zoom -----
  // the whole tree is ~20k shapes, too many to redraw each frame: while you drag or scroll the drawn
  // picture just moves with a CSS transform, and it's redrawn at the new spot once you stop
  let drawn = null, settle = null;
  function setView(v, live) {
    view = v;
    clearTimeout(settle);
    if (live && drawn) {
      const k = drawn.w / v.w, px = svg.clientWidth / v.w;
      svg.style.transform = `translate(${(drawn.x - v.x) * px}px, ${(drawn.y - v.y) * px}px) scale(${k})`;
      settle = setTimeout(() => setView(view), 140);
      return;
    }
    drawn = { ...v };
    svg.style.transform = "";
    svg.setAttribute("viewBox", `${v.x} ${v.y} ${v.w} ${v.h}`);
    svg.classList.toggle("far", v.w > FAR);
    svg.classList.toggle("farther", v.w > LABELS);
  }
  function aspect(w, h, x, y) {
    const panel = $("tree-panel");
    const covered = panel && !panel.classList.contains("hidden") && panel.offsetWidth ? panel.offsetWidth + 24 : 0;
    const usable = Math.max(200, box.clientWidth - covered);
    const ratio = usable / Math.max(1, box.clientHeight);
    if (w / h > ratio) { const nh = w / ratio; y -= (nh - h) / 2; h = nh; } else { const nw = h * ratio; x -= (nw - w) / 2; w = nw; }
    w *= box.clientWidth / usable;  // leave room on the right for the panel
    return { x, y, w, h };
  }
  function zoomTo(cx, cy, size) { setView(aspect(size, size, cx - size / 2, cy - size / 2)); }
  function fit() {
    if (!MAP) return;
    const ids = own() ? [...V.guide, ...V.mine, ...V.next].filter((id) => V.nodes[id]) : [];
    if (!ids.length) { const s = MAP.nodes[MAP.start] || { x: 0, y: 0 }; return zoomTo(s.x, s.y, 6000); }
    const pts = ids.map((id) => V.nodes[id]);
    const xs = pts.map((p) => p.x), ys = pts.map((p) => p.y);
    const pad = 180;
    const x = Math.min(...xs) - pad, y = Math.min(...ys) - pad;
    setView(aspect(Math.max(...xs) - x + pad, Math.max(...ys) - y + pad, x, y));
  }
  function centerOn(id) {
    const n = V?.nodes?.[id];
    if (!n || !view) return;
    const w = Math.min(view.w, 2200), h = w * (view.h / view.w);
    setView({ x: n.x - w / 2, y: n.y - h / 2, w, h });
  }
  $("tree-fit").addEventListener("click", fit);
  $("tree-whole")?.addEventListener("click", () => zoomTo(0, 0, 27000));
  $("tree-next-btn")?.addEventListener("click", () => { if (own() && V?.next?.length) centerOn(V.next[0]); });
  $("show-order-btn").addEventListener("click", () => {
    $("show-order").checked = !$("show-order").checked;
    $("show-order-btn").classList.toggle("on", $("show-order").checked);
    if (V) draw();
  });

  box.addEventListener("wheel", (e) => {
    if (!view || e.target.closest(".tov")) return;
    e.preventDefault();
    const rect = box.getBoundingClientRect();
    const mx = view.x + ((e.clientX - rect.left) / rect.width) * view.w;
    const my = view.y + ((e.clientY - rect.top) / rect.height) * view.h;
    const k = e.deltaY > 0 ? 1.15 : 1 / 1.15;
    const w = Math.max(600, Math.min(40000, view.w * k)), h = w * (view.h / view.w), kk = w / view.w;
    setView({ x: mx - (mx - view.x) * kk, y: my - (my - view.y) * kk, w, h }, true);
  }, { passive: false });

  let drag = null;
  box.addEventListener("mousedown", (e) => { if (view && !e.target.closest(".tov")) { drag = { x: e.clientX, y: e.clientY, v: { ...view }, moved: false }; box.classList.add("dragging"); } });
  window.addEventListener("mouseup", async (e) => {
    const d = drag;
    drag = null;
    box.classList.remove("dragging");
    if (!d || d.moved) return;
    // a click without dragging: mark the node taken or not taken (only on your own tree)
    const g = e.target.closest && e.target.closest("g[data-id]");
    if (!g || !V || !own()) return;
    const id = +g.dataset.id, n = V.nodes[id];
    if (id === V.start || n?.t === "start" || n?.t === "ascstart") return;
    if (n?.ascendancy && n.ascendancy !== V.asc) return;
    const has = n?.ascendancy ? V._amine.has(id) : V._mine.has(id);
    await post("/api/owned", { kind: "node", key: id, owned: !has });
    await refresh();
    loadTree(curAct("tree"));
  });
  window.addEventListener("mousemove", (e) => {
    if (drag) {
      if (Math.abs(e.clientX - drag.x) + Math.abs(e.clientY - drag.y) < 5 && !drag.moved) return;
      drag.moved = true;
      const rect = box.getBoundingClientRect();
      setView({ ...drag.v, x: drag.v.x - ((e.clientX - drag.x) / rect.width) * drag.v.w, y: drag.v.y - ((e.clientY - drag.y) / rect.height) * drag.v.h }, true);
      tip.style.display = "none";
      return;
    }
    const g = e.target.closest && e.target.closest("g[data-id]");
    if (!g || !V) { tip.style.display = "none"; return; }
    const id = +g.dataset.id, n = V.nodes[id], st = status(id);
    let label;
    if (n.t === "start") label = (n.classes || []).join(" and ") + " start";
    else if (n.ascendancy) label = `${n.ascendancy} ascendancy` + (own() ? { taken: ", you have it", todo: ", in the guide", none: "" }[st] || "" : "");
    else if (!own()) label = n.unlock ? `Only ${n.unlock} can reach this` : "";
    else label = { taken: "You have it", todo: `In the guide (point ${V._order.get(id) || "?"})`, next: `Spend point #${V.next.indexOf(id) + 1} here`,
      off: "You have it, but the guide doesn't take it", none: n.unlock ? `Only ${n.unlock} can reach this` : "Not in the guide" }[st];
    const canClick = own() && id !== V.start && n.t !== "start" && n.t !== "ascstart" && (!n.ascendancy || n.ascendancy === V.asc);
    const has = n.ascendancy ? V._amine.has(id) : V._mine.has(id);
    tip.innerHTML = `<b>${esc(n.name)}</b>${(n.stats || []).map((s) => `<div class="st">${esc(s)}</div>`).join("")}${label ? `<div class="tg">${esc(label)}</div>` : ""}
      ${canClick ? `<div class="tg">Click to mark ${has ? "not taken" : "taken"}</div>` : ""}`;
    const r = box.getBoundingClientRect();
    tip.style.display = "block";
    tip.style.left = Math.min(e.clientX - r.left + 16, r.width - 290) + "px";
    tip.style.top = Math.min(e.clientY - r.top + 16, r.height - tip.offsetHeight - 10) + "px";
  });
  box.addEventListener("mouseleave", () => (tip.style.display = "none"));

  // ----- overlays -----
  const shortStat = (n) => (n?.stats || [])[0] || "";
  const kindLabel = (n, attr) => attr ? `+5 ${attr}` : n?.t === "keystone" ? "Keystone" : n?.t === "notable" ? "Notable" : n?.t === "attribute" ? "Attribute" : "Small passive";
  // the next notable on the guide's path at or after this node
  function toward(id) {
    const i = V.guide.indexOf(id);
    if (i < 0) return null;
    for (let j = i; j < V.guide.length; j++) {
      const n = V.nodes[V.guide[j]];
      if (n && (n.t === "notable" || n.t === "keystone")) return { id: V.guide[j], n, away: V.guide.slice(i, j + 1).filter((x) => !V._mine.has(x)).length };
    }
    return null;
  }
  const isLive = () => !!(S?.live && S.live.read_at);

  function side() {
    $("tree-info").innerHTML = infoBtn("Gold: you have it. Dashed gold: on the guide's path, not taken yet. Green with a number: spend your next points there, in that order. Red: you took it, but the guide doesn't. Click a node to mark it taken or not taken. Scroll to zoom, drag to move.", "How to read the tree");
    const ib = $("tree-info").querySelector(".info"); if (ib) ib.innerHTML = duo("info");
    const why = liveWhy();
    $("tree-live").innerHTML = isLive()
      ? `<span class="lv-dot"></span>Live from the game`
      : why.off ? `<span class="lv-dot off"></span>Live sync is off <button class="link" data-live-on>Turn on</button>`
      : why.admin ? `<span class="lv-dot off"></span>Not live <button class="link" data-restart-admin>Restart as administrator</button>`
      : `<span class="lv-dot off"></span>Not live`;
    $("tree-live").title = isLive() ? "Your points come straight from the game. Spend one and the tree updates within 2 seconds." : why.text;
    const panel = $("tree-panel");
    // the panel and the strip are about your build, so they go away while you look at another class
    panel.classList.toggle("other", !own());
    if (!own() || !V.guide.length) {
      $("tree-progress").innerHTML = ""; panel.innerHTML = ""; $("tree-notables").innerHTML = "";
      panel.classList.add("hidden");
      fitPanel();
      return;
    }
    const have = V.guide.filter((id) => V._mine.has(id)).length, total = V.guide.length;
    const f = have / Math.max(1, total), C = 2 * Math.PI * 16;
    $("tree-progress").innerHTML = `<svg viewBox="0 0 40 40" class="mini-ring"><circle cx="20" cy="20" r="16" class="mr-bg"/><circle cx="20" cy="20" r="16" class="mr-fg" stroke-dasharray="${C * f} ${C}" transform="rotate(-90 20 20)"/></svg>
      <span class="tp-line"><b>${have}<small>/${total}</small></b><span class="tp-lbl"> guide points${V.tree_act !== V.act ? ` · act ${V.tree_act} tree` : ""}</span></span>`;

    panel.classList.toggle("hidden", localStorage.getItem("treePanel") === "off");
    $("tree-panel-btn").classList.toggle("on", localStorage.getItem("treePanel") !== "off");
    panel.innerHTML = drawTop(have, total) + drawNext() + drawAsc() + drawGoal() + drawWarn() + drawLater() + drawFoot();
    drawJourney();
    fitPanel();
  }

  // the panel ends the same 16px above the bottom strip as it starts below the top bar
  function fitPanel() {
    // the top bar ends 14px before the act picker, whatever its label's width
    const pick = document.querySelector("#stage-pick .sp-cur"), bar = document.querySelector("#page-tree .tov-top");
    if (pick && bar) bar.style.right = Math.round(box.getBoundingClientRect().right - pick.getBoundingClientRect().left + 14) + "px";
    const panel = $("tree-panel"), strip = $("tree-notables").querySelector(".pp");
    const stage = box.getBoundingClientRect(), top = panel.getBoundingClientRect().top;
    const floor = strip ? strip.getBoundingClientRect().top : stage.bottom;
    panel.style.maxHeight = Math.max(160, floor - 16 - top) + "px";
  }
  window.addEventListener("resize", () => { if (V && document.querySelector("#page-tree.active")) fitPanel(); });

  // numbers in a stat line in gold, so "16% increased Damage" reads at a glance
  const statHtml = (t) => String(t).split(/([+-]?\d+(?:\.\d+)?%?)/).map((p, i) => i % 2 ? `<em>${esc(p)}</em>` : esc(p)).join("");
  const pl = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;

  // top of the panel: points waiting to be spent, and how far along the guide's tree you are
  function drawTop(have, total) {
    const pas = (S?.actions || []).find((a) => a.kind === "passive");
    const free = pas ? +(pas.title.match(/\d+/) || [1])[0] : 0;
    const spent = S?.gap?.tree?.spent || 0;
    const f = have / Math.max(1, total);
    return `<div class="tp-top">
      <div class="tp-pts ${free ? "has" : ""}">${free ? `<b>${free}</b><span>${free === 1 ? "point" : "points"} to spend</span>` : (spent ? `<b>${spent}</b><span title="The helper can't see quest points, so check the game for any left.">points spent</span>` : `<span>No points spent yet</span>`)}</div>
      <div class="tp-prog"><div><span>Guide tree</span><b>${have}<small> / ${total}</small></b></div><span class="tp-bar"><i style="width:${(f * 100).toFixed(1)}%"></i></span></div>
    </div>`;
  }

  function drawNext() {
    const info = V.next_info || V.next.map((id) => ({ id }));
    if (!info.length) return `<section class="tp-sec"><div class="tp-done">${KIND_SVG.ascendancy}<div><b>Every guide point is taken</b><span>Your next points are free until the guide's next act.</span></div></div></section>`;
    const first = info[0], n = V.nodes[first.id] || {}, tw = toward(first.id);
    const towardLine = tw && tw.id !== first.id
      ? `<button class="tp-toward" data-focus="${tw.id}"><span class="tp-ico xs">${img(tw.n.icon, tw.n.name)}</span><span>On the way to <b>${esc(tw.n.name)}</b></span><i>${pl(tw.away, "point")}</i></button>` : "";
    const action = isLive()
      ? `<div class="tp-hint"><span class="lv-dot"></span>Spend it in the game. The tree updates within 2 seconds.</div>`
      : `<button class="btn small primary" id="take-next">I took it</button>`;
    const rest = info.slice(1).map((x, i) => {
      const m = V.nodes[x.id] || {};
      return `<li data-focus="${x.id}" title="${esc((m.stats || []).join("\n"))}"><span class="tp-num">${i + 2}</span>
        <span class="tp-ico sm ${m.t || ""}">${img(m.icon, m.name)}</span>
        <span class="tp-txt"><b>${esc(x.attr ? `+5 ${x.attr}` : m.name || x.id)}</b><i>${esc(x.attr ? "Attribute" : shortStat(m))}</i></span></li>`;
    }).join("");
    return `<section class="tp-sec tp-next">
      <div class="tp-head">Your next point</div>
      <div class="tp-hero" data-focus="${first.id}">
        <span class="tp-ico big ${n.t || ""}">${img(n.icon, n.name)}</span>
        <div class="tp-main">
          <b class="tp-name">${esc(first.attr ? `+5 ${first.attr}` : n.name || first.id)}</b>
          <span class="tp-kind ${n.t || ""}">${esc(kindLabel(n, first.attr))}</span>
        </div>
      </div>
      ${(n.stats || []).length ? `<ul class="tp-stats">${n.stats.map((t) => `<li>${statHtml(t)}</li>`).join("")}</ul>` : ""}
      <button class="tp-show" data-focus="${first.id}"><svg viewBox="0 0 20 20"><circle cx="9" cy="9" r="5"/><path d="M13 13l4 4"/></svg>Show it on the tree</button>
      ${towardLine}
      ${action}
      ${rest ? `<div class="tp-sub">After that</div><ol class="tp-list">${rest}</ol>` : ""}
    </section>`;
  }

  // the ascendancy picks for this act, gold like ascendancy skills on the Skills page: a halo and runes
  const ascIco = (x, cls = "") => `<span class="tp-asc-ico ${cls} ${x.taken ? "taken" : ""}"><span class="sk-halo" aria-hidden="true"></span>`
    + `${x.taken || cls === "nx" ? `<span class="sk-runes" aria-hidden="true">${typeof SK_RUNES !== "undefined" ? SK_RUNES : ""}</span>` : ""}${img(x.icon, x.name)}</span>`;
  function drawAsc() {
    const list = V.ascendancy || [];
    if (!list.length) return "";
    const nxt = list.find((x) => !x.taken);
    return `<section class="tp-sec tp-asc">
      <div class="tp-head gold">Ascendancy<span class="tp-more">${list.filter((x) => x.taken).length}/${list.length}</span></div>
      ${list.map((x, i) => `<div class="tp-asc-row ${x.taken ? "taken" : x === nxt ? "nx" : ""}"${V.asc_guide?.[i] ? ` data-focus="${V.asc_guide[i]}"` : ""} title="${esc((x.stats || []).join("\n"))}">
        ${ascIco(x, x === nxt ? "nx" : "")}
        <span class="tp-txt"><b>${esc(x.name)}</b><i>${esc(x.taken ? "Taken" : x === nxt ? "Take it at your next trial" : "Later")}</i></span></div>`).join("")}
    </section>`;
  }

  function drawGoal() {
    const first = V.next[0];
    const g = (V.goals || []).find((x) => x.id !== first);
    if (!g) return "";
    const dots = Math.min(g.points || 0, 12);
    return `<section class="tp-sec tp-goal" data-focus="${g.id}">
      <div class="tp-head">Then aim for</div>
      <div class="tp-row">
        <span class="tp-ico md notable">${img(g.icon, g.name)}</span>
        <div class="tp-main"><b class="tp-name sm">${esc(g.name)}</b>
          <span class="tp-away">${g.points ? `<span class="tp-dots">${"<i></i>".repeat(dots)}</span>${pl(g.points, "point")} away` : "Not reachable yet"}</span></div>
      </div>
      ${(g.stats || []).length ? `<ul class="tp-stats dim">${g.stats.map((t) => `<li>${statHtml(t)}</li>`).join("")}</ul>` : ""}
    </section>`;
  }

  // points you have that this act's guide tree doesn't: a quiet list, same names grouped, the rest folded away
  let warnOpen = false;
  function drawWarn() {
    const off = (V.off || []).filter((id) => V.nodes[id]);
    if (!off.length) return "";
    const groups = [];
    for (const id of off) {
      const m = V.nodes[id], g = groups.find((x) => x.name === m.name);
      if (g) g.ids.push(id); else groups.push({ name: m.name, m, ids: [id] });
    }
    // a long list on an early act is just what you took later, not a mistake
    const later = off.length > 6;
    const shown = warnOpen ? groups : groups.slice(0, 4);
    const names = groups.map((g) => g.name);
    const ask = `My Path of Exile 2 passive tree has ${names.join(", ")}, which my build guide doesn't take. Should I refund ${off.length === 1 ? "it" : "them"} or keep ${off.length === 1 ? "it" : "them"}? Use poe2_status and poe2_live_build to see my build.`;
    return `<section class="tp-sec tp-warn">
      <div class="tp-head">${later ? "Taken after this act" : "Not on the guide's path"}<span class="tp-more muted">${off.length}</span></div>
      <div class="tp-offs">${shown.map((g) => `<div class="tp-off" data-focus="${g.ids[0]}" title="${esc(shortStat(g.m))}">
        <span class="tp-ico xs">${img(g.m.icon, g.name)}</span><span class="tp-off-n">${esc(g.name)}</span>${g.ids.length > 1 ? `<i>×${g.ids.length}</i>` : ""}</div>`).join("")}</div>
      ${groups.length > 4 ? `<button class="tp-fold" id="tp-fold">${warnOpen ? "Show less" : `Show ${groups.length - 4} more`}</button>` : ""}
      ${later ? "" : `<p class="tp-note muted">Refund ${off.length === 1 ? "it" : "them"} at a respec, or keep ${off.length === 1 ? "it" : "them"} if you like the stat.</p>
      <button class="ask-btn" data-ask="${esc(ask)}" title="Copies a question for Claude. The helper's MCP server lets Claude read your live build."><svg viewBox="0 0 20 20"><path d="M4 5h12v8H9l-4 3v-3H4z"/></svg>Ask Claude</button>`}
    </section>`;
  }

  function drawLater() {
    const na = V.next_act;
    if (!na) return "";
    const chip = (t, cls) => `<span class="tp-chip ${cls}">${esc(t)}</span>`;
    return `<section class="tp-sec tp-later">
      <div class="tp-head">Coming in act ${na.act}<span class="tp-more">+${na.more}</span></div>
      <p class="tp-note muted">The guide's tree grows to ${na.points} points.${na.drop_count ? ` It drops ${pl(na.drop_count, "point")}${na.drop.length ? ` (${esc(na.drop.join(", "))})` : ""}, so take ${na.drop_count === 1 ? "it" : "them"} last.` : ""}</p>
      ${na.add.length || na.ascendancy.length ? `<div class="tp-chips">${na.ascendancy.map((x) => chip(x, "asc")).join("")}${na.add.map((x) => chip(x, "add")).join("")}</div>` : ""}
    </section>`;
  }

  // a small note at the bottom for points the tree data doesn't have
  function drawFoot() {
    const u = V.unknown || [];
    return u.length ? `<div class="tp-foot" title="${esc(u.map((x) => "node " + x).join(", "))}">${pl(u.length, "point")} not drawn. ${u.length === 1 ? "It's" : "They're"} newer than the tree data.</div>` : "";
  }

  // bottom strip: the guide's notables in order, with the small points between them as dots
  function drawJourney() {
    const parts = [];
    let gap = [];
    for (const id of V.guide) {
      const n = V.nodes[id];
      if (!n) continue;
      if (n.t === "notable" || n.t === "keystone") {
        parts.push({ id, n, gap });
        gap = [];
      } else gap.push(id);
    }
    if (!parts.length) { $("tree-notables").innerHTML = ""; return; }
    const dot = (id) => `<i class="${V._mine.has(id) ? "on" : V._next.has(id) ? "nx" : ""}"></i>`;
    const tail = gap.length ? `<span class="pp-gap" title="${gap.length} more points after the last notable">${gap.map(dot).join("")}</span>` : "";
    $("tree-notables").innerHTML = `<div class="pp">${parts.map(({ id, n, gap }) => {
      const st = status(id);
      return `${gap.length ? `<span class="pp-gap" title="${gap.length} small point${gap.length === 1 ? "" : "s"} before ${esc(n.name)}">${gap.map(dot).join("")}</span>` : `<span class="pp-gap"></span>`}
        <div class="pp-node ${st}" data-focus="${id}" title="${esc(n.name + "\n" + (n.stats || []).join("\n"))}">
        <span class="pp-ico">${img(n.icon, n.name)}</span><span class="pp-name">${esc(n.name)}</span></div>`;
    }).join("")}${tail}${(V.ascendancy || []).map((x) => `<span class="pp-gap"></span><div class="pp-node asc ${x.taken ? "taken" : "todo"}" title="Ascendancy: ${esc(x.name)}${x.taken ? "" : " (not taken yet)"}">
        <span class="pp-ico">${x.icon ? ascIco(x) : KIND_SVG.ascendancy}</span><span class="pp-name">${esc(x.name)}</span></div>`).join("")}</div>`;
  }

  document.addEventListener("click", async (e) => {
    if (e.target.id === "take-next" && V?.next?.length) {
      await post("/api/owned", { kind: "node", key: V.next[0], owned: true });
      await refresh();
      loadTree(curAct("tree"));
      return;
    }
    if (e.target.closest("#tree-panel-btn")) {
      localStorage.setItem("treePanel", localStorage.getItem("treePanel") === "off" ? "on" : "off");
      if (V) { side(); fit(); }
      return;
    }
    if (e.target.closest("[data-ask]")) return;
    if (e.target.id === "tp-fold") { warnOpen = !warnOpen; side(); return; }
    const f = e.target.closest("[data-focus]");
    if (f && V) centerOn(+f.dataset.focus);
  });
  window.addEventListener("resize", () => { if (V && document.querySelector("#page-tree.active")) fit(); });
})();
