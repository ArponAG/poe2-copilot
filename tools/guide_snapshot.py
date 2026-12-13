"""Save a raw copy of a Mobalytics guide, one file per act selector, before parsing anything.

    python tools/guide_snapshot.py                     the guide in .env / ui_settings
    python tools/guide_snapshot.py <guide folder>

Writes guide/<folder>/raw/full.json (the whole API answer) and raw/act<N>.json per act selector:
{title, variant_id, act_text, widgets [{type, text}], build_data}. The query asks for every field the
guide page itself shows (checked against the page's own data on 2026-12-13), so the snapshot can be
compared act by act. raw/README.md holds that comparison.
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from poe2helper import mobalytics as m  # noqa: E402

QUERY = m.QUERY  # mobalytics.fetch asks for every field the guide page shows


def snapshot(folder: str) -> list[str]:
    import requests
    steps = json.loads((ROOT / "guide" / folder / "steps.json").read_text(encoding="utf-8"))
    mm = m.URL_RE.search(steps["guide"].get("url") or "")
    if not mm:
        raise SystemExit("This guide has no Mobalytics link.")
    r = requests.post(m.API, timeout=30, json={"query": QUERY, "variables": {"input": {"slug": mm["slug"], "type": mm["type"]}}}).json()
    if r.get("errors"):
        raise SystemExit("Mobalytics refused the query: " + r["errors"][0].get("message", "?"))
    doc = r["data"]["game"]["documents"]["userGeneratedDocumentBySlug"]["data"]
    raw = ROOT / "guide" / folder / "raw"
    raw.mkdir(exist_ok=True)
    (raw / "full.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    cv = next(c for c in doc["content"] if (c.get("__typename") or "").startswith("NgfDocumentCmWidgetContentVariants"))
    by = {c.get("id"): c for c in doc["content"] if c.get("id")}
    vals = {v["id"]: v for v in doc["data"]["buildVariants"]["values"]}
    written = []
    for i, v in enumerate(cv["data"]["childrenVariants"]):
        n = (re.search(r"ACT\s*(\d+)", v["title"], re.I) or [None, str(i + 1)])[1]
        out = {"title": v["title"], "variant_id": v["id"],
               "act_text": m.clean_lines(m.rich_text((v.get("description") or {}).get("value", {}).get("root"))),
               "widgets": [{"type": by[w]["__typename"], "text": m._desc(by[w].get("data") or {})}
                           for w in v.get("childrenIds") or [] if w in by],
               "build_data": vals.get(v["id"])}
        (raw / f"act{n}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        written.append(f"act{n}.json  {v['title']}")
    return written


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else json.loads((ROOT / "data" / "ui_settings.json").read_text(encoding="utf-8"))["guide"]
    print("\n".join(snapshot(name)))
