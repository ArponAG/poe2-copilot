"""What a character has: skill gems, supports (per skill) and passive points.

The log doesn't record gems or passives, so you tick them in the web UI, or a
PoB code fills them in. Saved per character in data/owned.json.
"""

import json
import os
import time
from pathlib import Path


class Owned:
    def __init__(self, path: Path, character: str):
        self.path, self.character = path, character
        data = self._all().get(character, {})
        self.gems = set(data.get("gems", []))
        self.supports = set(data.get("supports", []))   # "Skill/Support"
        self.nodes = set(data.get("nodes", []))
        self.source = data.get("source", "manual")
        self.updated_at = data.get("updated_at")

    def _all(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}

    def save(self, source: str = "manual"):
        self.source, self.updated_at = source, time.strftime("%Y-%m-%d %H:%M")
        data = self._all()
        data[self.character] = {"gems": sorted(self.gems), "supports": sorted(self.supports),
                                "nodes": sorted(self.nodes), "source": source, "updated_at": self.updated_at}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)

    def set(self, kind: str, key, owned: bool):
        target = {"gem": self.gems, "support": self.supports, "node": self.nodes}.get(kind)
        if target is None:
            raise ValueError("kind must be gem, support or node")
        if kind == "node":
            key = int(key)
        (target.add if owned else target.discard)(key)
        self.save()

    def from_build(self, build):
        """Replace everything with what a PoB code has. A build with no skill gems
        (GGG sometimes sends none to PoB2) keeps the gem ticks and only replaces the tree."""
        if build.skills:
            self.gems, self.supports = set(), set()
        for g in build.skills:
            for a in g.actives:
                self.gems.add(a)
                for s in g.supports:
                    self.supports.add(f"{a}/{s}")
        self.nodes = set(build.nodes)
        self.save("pob")

    def as_json(self) -> dict:
        return {"gems": sorted(self.gems), "supports": sorted(self.supports), "nodes": sorted(self.nodes),
                "source": self.source, "updated_at": self.updated_at}
