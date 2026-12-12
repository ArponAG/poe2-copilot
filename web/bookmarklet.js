// Runs on a Mobalytics PoE 2 build page when you click the bookmark.
// It copies the guide data the page already loaded in your browser, so you can paste it into the helper.
(() => {
  const script = [...document.scripts].find((s) => s.textContent.startsWith("window.__PRELOADED_STATE__"));
  if (!script) { alert("No guide data on this page. Open a Mobalytics PoE 2 build guide first."); return; }
  const txt = script.textContent;
  const state = JSON.parse(txt.slice(txt.indexOf("=") + 1).replace(/;\s*$/, ""));
  let doc = null;
  (function find(o, depth) {
    if (doc || !o || typeof o !== "object" || depth > 12) return;
    for (const k of ["userGeneratedDocumentBySlug", "userGeneratedDocumentBySlugifiedName"]) {
      if (o[k] && o[k].data && o[k].data.content) { doc = o[k].data; return; }
    }
    for (const v of Object.values(o)) find(v, depth + 1);
  })(state, 0);
  if (!doc) { alert("Couldn't find the build data on this page."); return; }
  // keep the build data and the text widgets; drop trade queries, affix ids and page metadata
  const DROP = new Set(["poe2TradeRequest", "modifiers", "prefixes", "suffixes", "requirements", "seo", "schemaMarkup", "localization",
    "comments", "favorites", "matchingInfo", "typeData", "featured", "links", "customTrees", "customBuilders", "genericBuilder", "atlasTree",
    "squireEquipment", "tierLists", "displayMetadata", "color", "iconStyle", "display", "groupId", "version", "isShowLabel", "link",
    "isStickyInEditingMode", "isStickyInViewMode", "focusMode", "format", "style", "mode", "detail", "indent", "direction", "textFormat", "textStyle", "icon"]);
  const out = {
    source: "mobalytics-poe2", url: location.href.split("?")[0], copied_at: new Date().toISOString(),
    doc: { ...doc, content: doc.content.filter((c) => /ContentVariants|RichText/.test(c.__typename || "")) },
  };
  const json = JSON.stringify(out, (k, v) => (DROP.has(k) ? undefined : v));
  // open the helper with the data in the link (it never leaves your PC); the clipboard is the fallback
  const w = window.open(HELPER_URL + "/#import=" + encodeURIComponent(json), "poe2helper");
  if (!w) navigator.clipboard.writeText(json).then(
    () => alert("Guide copied. Paste it on PoE2 Copilot's Guide page."),
    () => prompt("Copy this and paste it in the helper:", json),
  );
})();
