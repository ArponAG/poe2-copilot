// Passive tree view: draws the part of the real tree around the guide's path.
(() => {
  const svg = $("tree-svg"), box = $("tree-box"), tip = $("tree-tip");
  const NS = "http://www.w3.org/2000/svg";
  const R = { small: 26, attribute: 26, jewel: 34, notable: 50, keystone: 62, start: 64 };
  let V = null, view = null, loadedFor = null;

  window.treeNeedsReload = () => {
    if (document.querySelector("#page-tree.active")) loadTree(curAct("tree"));
    else loadedFor = null;
  };

  window.loadTree = async (act, force) => {
    const key = act + "|" + (S?.owned?.updated_at || "") + "|" + (S?.owned?.nodes?.length || 0);
    if (!force && key === loadedFor) return;
    const sameAct = loadedFor && loadedFor.split("|")[0] === String(act);
    loadedFor = key;
    V = await (await fetch("/api/tree?act=" + act)).json();
    draw();
    side();
    if (!sameAct || !view) fit(); else setView(view);  // keep your zoom when only your points changed
  };

  function status(id) {
    const guide = V._guide, mine = V._mine;
    if (V._next.has(id)) return "next";
    if (mine.has(id) || id === V.start) return guide.has(id) || id === V.start ? "taken" : "off";
    if (guide.has(id)) return "todo";
    return "none";
  }

  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }

  function draw() {
    svg.innerHTML = "";
    if (!V.nodes || !Object.keys(V.nodes).length) {
      svg.innerHTML = `<text x="50%" y="50%" fill="#8e8a80" text-anchor="middle" font-size="14">The guide has no tree for this act yet.</text>`;
      svg.removeAttribute("viewBox");
      return;
    }
    V._guide = new Set(V.guide);
    V._mine = new Set(V.mine);
    V._next = new Set(V.next);
    V._order = new Map(V.guide.map((id, i) => [id, i + 1]));
    const defs = el("defs", {}, svg);
    const cp = el("clipPath", { id: "clip-c", clipPathUnits: "objectBoundingBox" }, defs);
    el("circle", { cx: 0.5, cy: 0.5, r: 0.5 }, cp);
    const ng = el("radialGradient", { id: "next-glow" }, defs);
    el("stop", { offset: "0%", "stop-color": "#6cc48a", "stop-opacity": 0.35 }, ng);
    el("stop", { offset: "100%", "stop-color": "#6cc48a", "stop-opacity": 0 }, ng);
    const glow = el("filter", { id: "glow", x: "-50%", y: "-50%", width: "200%", height: "200%" }, defs);
    el("feGaussianBlur", { stdDeviation: 14, result: "b" }, glow);
    const merge = el("feMerge", {}, glow);
    el("feMergeNode", { in: "b" }, merge);
    el("feMergeNode", { in: "SourceGraphic" }, merge);

    const gEdges = el("g", {}, svg), gNodes = el("g", {}, svg), gTop = el("g", {}, svg);
    const onPath = (id) => V._guide.has(id) || V._mine.has(id) || id === V.start;
    const owned = (id) => V._mine.has(id) || id === V.start;

    for (const e of V.edges) {
      const [a, b, arc] = e, A = V.nodes[a], B = V.nodes[b];
      let cls = "#252a33", w = 8, dash = "", glowOn = false;
      if (owned(a) && owned(b)) { cls = "#d9b257"; w = 18; glowOn = true; }
      else if ((V._next.has(a) || V._next.has(b)) && (owned(a) || owned(b) || V._next.has(a) && V._next.has(b))) { cls = "#6cc48a"; w = 14; }
      else if (onPath(a) && onPath(b)) { cls = "#8a7238"; w = 12; dash = "26 18"; }
      let d;
      if (arc) {
        const [cx, cy] = arc;
        // the radius from the node itself: the orbit table can be off for some groups, and a radius
        // smaller than half the gap makes the browser stretch the arc into a U
        const r = (Math.hypot(A.x - cx, A.y - cy) + Math.hypot(B.x - cx, B.y - cy)) / 2;
        const cross = (A.x - cx) * (B.y - cy) - (A.y - cy) * (B.x - cx);
        d = `M${A.x} ${A.y} A${r} ${r} 0 0 ${cross > 0 ? 1 : 0} ${B.x} ${B.y}`;
      } else d = `M${A.x} ${A.y} L${B.x} ${B.y}`;
      el("path", { d, stroke: cls, "stroke-width": w, fill: "none", "stroke-linecap": "round", "stroke-dasharray": dash, filter: glowOn ? "url(#glow)" : "" }, gEdges);
    }

    for (const [idStr, n] of Object.entries(V.nodes)) {
      const id = +idStr, st = status(id), r = R[n.t] || 17;
      const g = el("g", { "data-id": id, style: "cursor:pointer" }, n.t === "notable" || n.t === "keystone" || st === "next" ? gTop : gNodes);
      const colors = {
        taken: { fill: "#c9a24a", stroke: "#f0d27e" }, todo: { fill: "#15171c", stroke: "#a88a43" },
        next: { fill: "#6cc48a", stroke: "#a6e5bb" }, off: { fill: "#e06a5f", stroke: "#f09a91" }, none: { fill: "#1b1e25", stroke: "#3a404c" },
      }[st];
      if (st === "next") el("circle", { cx: n.x, cy: n.y, r: r + 6, fill: "none", stroke: "#6cc48a", class: "pulse" }, g);
      if (id === V.next[0]) {
        // the very next point: a wide soft ring and a "Next" tag, readable even zoomed out
        el("circle", { cx: n.x, cy: n.y, r: r + 70, fill: "url(#next-glow)", "pointer-events": "none" }, g);
        el("circle", { cx: n.x, cy: n.y, r: r + 26, fill: "none", stroke: "#a6e5bb", "stroke-width": 6, opacity: 0.8 }, g);
        const t = el("text", { x: n.x, y: n.y - r - 64, "text-anchor": "middle", "font-size": 64, "font-weight": 700, fill: "#a6e5bb",
          "paint-order": "stroke", stroke: "#0c0d10", "stroke-width": 12, class: "tn-next" }, g);
        t.textContent = "Next";
      }
      el("circle", { cx: n.x, cy: n.y, r, fill: colors.fill, stroke: colors.stroke, "stroke-width": n.t === "notable" || n.t === "keystone" ? 6 : 4,
        opacity: st === "none" ? 0.7 : 1, filter: st === "taken" && (n.t === "notable" || n.t === "keystone") ? "url(#glow)" : "" }, g);
      if (n.icon && n.t !== "start" && (n.t === "notable" || n.t === "keystone" || st !== "none")) {
        const s = (r - 5) * 2;
        el("image", { href: icon(n.icon), x: n.x - s / 2, y: n.y - s / 2, width: s, height: s, "clip-path": "url(#clip-c)",
          opacity: st === "none" ? 0.4 : st === "todo" ? 0.6 : 1, preserveAspectRatio: "xMidYMid slice" }, g);
      }
      if (st === "next") {
        const num = V.next.indexOf(id) + 1;
        el("circle", { cx: n.x + r, cy: n.y - r, r: 28, fill: "#6cc48a", stroke: "#0c0d10", "stroke-width": 5 }, g);
        const t = el("text", { x: n.x + r, y: n.y - r + 11, "text-anchor": "middle", "font-size": 32, "font-weight": 700, fill: "#0c1a10" }, g);
        t.textContent = num;
      }
      if (n.t === "notable" || n.t === "keystone") {
        const t = el("text", { x: n.x, y: n.y + r + 50, "text-anchor": "middle", "font-size": 46,
          fill: st === "none" ? "#5f5c55" : st === "taken" ? "#e3c06a" : "#e7e4dc", "paint-order": "stroke", stroke: "#0c0d10", "stroke-width": 8 }, g);
        t.textContent = n.name;
      }
      if ($("show-order").checked && V._order.has(id) && st !== "next") {
        const t = el("text", { x: n.x, y: n.y + 9, "text-anchor": "middle", "font-size": 30, "font-weight": 700,
          fill: st === "taken" ? "#1b1408" : "#e3c06a", "pointer-events": "none" }, gTop);
        if (n.t !== "notable") t.textContent = V._order.get(id);
      }
    }
  }

  // ----- pan and zoom -----
  function setView(v) { view = v; svg.setAttribute("viewBox", `${v.x} ${v.y} ${v.w} ${v.h}`); }
  function fit() {
    if (!V.nodes || !Object.keys(V.nodes).length) return;
    const ids = [...V.guide, ...V.mine, ...V.next].filter((id) => V.nodes[id]);
    const pts = ids.length ? ids.map((id) => V.nodes[id]) : Object.values(V.nodes);
    const xs = pts.map((p) => p.x), ys = pts.map((p) => p.y);
    const pad = 180;
    let x = Math.min(...xs) - pad, y = Math.min(...ys) - pad, w = Math.max(...xs) - x + pad, h = Math.max(...ys) - y + pad;
    const panel = $("tree-panel");
    const covered = panel && !panel.classList.contains("hidden") && panel.offsetWidth ? panel.offsetWidth + 24 : 0;
    const usable = Math.max(200, box.clientWidth - covered);
    const ratio = usable / Math.max(1, box.clientHeight);
    if (w / h > ratio) { const nh = w / ratio; y -= (nh - h) / 2; h = nh; } else { const nw = h * ratio; x -= (nw - w) / 2; w = nw; }
    w *= box.clientWidth / usable;  // leave room on the right for the panel
    setView({ x, y, w, h });
  }
  function centerOn(id) {
    const n = V.nodes[id];
    if (!n || !view) return;
    const w = Math.min(view.w, 2200), h = w * (view.h / view.w);
    setView({ x: n.x - w / 2, y: n.y - h / 2, w, h });
  }
  $("tree-fit").addEventListener("click", fit);
  $("tree-next-btn")?.addEventListener("click", () => { if (V?.next?.length) centerOn(V.next[0]); });
  $("show-order-btn").addEventListener("click", () => {
    $("show-order").checked = !$("show-order").checked;
    $("show-order-btn").classList.toggle("on", $("show-order").checked);
    if (V) draw();
  });

  box.addEventListener("wheel", (e) => {
    if (!view || e.target.closest(".tov")) return;
    e.preventDefault();
    const rect = svg.getBoundingClientRect();
    const mx = view.x + ((e.clientX - rect.left) / rect.width) * view.w;
    const my = view.y + ((e.clientY - rect.top) / rect.height) * view.h;
    const k = e.deltaY > 0 ? 1.15 : 1 / 1.15;
    const w = Math.max(600, Math.min(30000, view.w * k)), h = w * (view.h / view.w), kk = w / view.w;
    setView({ x: mx - (mx - view.x) * kk, y: my - (my - view.y) * kk, w, h });
  }, { passive: false });

  let drag = null;
  box.addEventListener("mousedown", (e) => { if (view && !e.target.closest(".tov")) { drag = { x: e.clientX, y: e.clientY, v: { ...view }, moved: false }; box.classList.add("dragging"); } });
  window.addEventListener("mouseup", async (e) => {
    const d = drag;
    drag = null;
    box.classList.remove("dragging");
    if (!d || d.moved) return;
    // a click without dragging: mark the node taken or not taken
    const g = e.target.closest && e.target.closest("g[data-id]");
    if (!g || !V) return;
    const id = +g.dataset.id;
    if (id === V.start) return;
    await post("/api/owned", { kind: "node", key: id, owned: !V._mine.has(id) });
    await refresh();
    loadTree(curAct("tree"));
  });
  window.addEventListener("mousemove", (e) => {
    if (drag) {
      if (Math.abs(e.clientX - drag.x) + Math.abs(e.clientY - drag.y) < 5 && !drag.moved) return;
      drag.moved = true;
      const rect = svg.getBoundingClientRect();
      setView({ ...drag.v, x: drag.v.x - ((e.clientX - drag.x) / rect.width) * drag.v.w, y: drag.v.y - ((e.clientY - drag.y) / rect.height) * drag.v.h });
      tip.style.display = "none";
      return;
    }
    const g = e.target.closest && e.target.closest("g[data-id]");
    if (!g || !V) { tip.style.display = "none"; return; }
    const id = +g.dataset.id, n = V.nodes[id], st = status(id);
    const label = { taken: "You have it", todo: `In the guide (point ${V._order.get(id) || "?"})`, next: `Spend point #${V.next.indexOf(id) + 1} here`,
      off: "You have it, but the guide doesn't take it", none: "Not in the guide" }[st];
    tip.innerHTML = `<b>${esc(n.name)}</b>${(n.stats || []).map((s) => `<div class="st">${esc(s)}</div>`).join("")}<div class="tg">${esc(label)}</div>
      ${id !== V.start ? `<div class="tg">Click to mark ${V._mine.has(id) ? "not taken" : "taken"}</div>` : ""}`;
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
    $("tree-live").innerHTML = isLive()
      ? `<span class="lv-dot"></span>Live from the game`
      : `<span class="lv-dot off"></span>Not live`;
    $("tree-live").title = isLive() ? "Your points come straight from the game. Spend one and the tree updates within 2 seconds." : "Start the game to sync your points, or click nodes to mark them.";
    const panel = $("tree-panel");
    if (!V.nodes || !Object.keys(V.nodes).length) {
      $("tree-progress").innerHTML = ""; panel.innerHTML = ""; $("tree-notables").innerHTML = "";
      return;
    }
    const have = V.guide.filter((id) => V._mine.has(id)).length, total = V.guide.length;
    const f = have / Math.max(1, total), C = 2 * Math.PI * 16;
    $("tree-progress").innerHTML = `<svg viewBox="0 0 40 40" class="mini-ring"><circle cx="20" cy="20" r="16" class="mr-bg"/><circle cx="20" cy="20" r="16" class="mr-fg" stroke-dasharray="${C * f} ${C}" transform="rotate(-90 20 20)"/></svg>
      <div><b>${have}<small>/${total}</small></b><span>guide points${V.tree_act !== V.act ? ` · act ${V.tree_act} tree` : ""}</span></div>`;

    panel.classList.toggle("hidden", localStorage.getItem("treePanel") === "off");
    $("tree-panel-btn").classList.toggle("on", localStorage.getItem("treePanel") !== "off");
    panel.innerHTML = drawTop(have, total) + drawNext() + drawAsc() + drawGoal() + drawWarn() + drawLater() + drawFoot();
    drawJourney();
  }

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
      ${list.map((x) => `<div class="tp-asc-row ${x.taken ? "taken" : x === nxt ? "nx" : ""}" title="${esc((x.stats || []).join("\n"))}">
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

  function drawWarn() {
    const off = (V.off || []).filter((id) => V.nodes[id]);
    if (!off.length) return "";
    const names = off.map((id) => V.nodes[id].name);
    const ask = `My Path of Exile 2 passive tree has ${names.join(", ")}, which my build guide doesn't take. Should I refund ${off.length === 1 ? "it" : "them"} or keep ${off.length === 1 ? "it" : "them"}? Use poe2_status and poe2_live_build to see my build.`;
    return `<section class="tp-sec tp-warn">
      <div class="tp-head bad">Not on the guide's path</div>
      ${off.map((id) => { const m = V.nodes[id]; return `<div class="tp-row off" data-focus="${id}">
        <span class="tp-ico sm">${img(m.icon, m.name)}</span>
        <span class="tp-txt"><b>${esc(m.name)}</b><i>${esc(shortStat(m))}</i></span></div>`; }).join("")}
      <p class="tp-note">Refund ${off.length === 1 ? "it" : "them"} at a passive respec, or keep ${off.length === 1 ? "it" : "them"} if you like the stat.</p>
      <button class="ask-btn" data-ask="${esc(ask)}" title="Copies a question for Claude. The helper's MCP server lets Claude read your live build."><svg viewBox="0 0 20 20"><path d="M4 5h12v8H9l-4 3v-3H4z"/></svg>Ask Claude</button>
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
    const f = e.target.closest("[data-focus]");
    if (f && V) centerOn(+f.dataset.focus);
  });
  window.addEventListener("resize", () => { if (V && document.querySelector("#page-tree.active")) fit(); });
})();
