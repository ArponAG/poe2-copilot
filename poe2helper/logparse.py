"""Parse lines from PoE 2's logs/Client.txt.

Line formats, taken from a real Client.txt (see samples/client_sample.txt):

  2026/12/12 07:32:11 10237031 3ef23181 [INFO Client 16780] : MyExile (Shadow) is now level 2
  2026/12/12 07:41:26 10792703 2caa05ff [DEBUG Client 16780] Generating level 15 area "G1_town" with seed 1
  2026/12/12 07:41:27 10793062 775ae813 [INFO Client 16780] [SCENE] Set Source [Clearfell Encampment]

Level-up lines also show up for other players (party and guild members), so
level-ups are filtered by character name. Chat lines start with "#" or "@"
after the bracket, so a chat message can't fake a level-up.

"Generating level" gives the area id and the area's monster level.
"[SCENE] Set Source" gives the zone's display name. It also logs "(null)",
"(unknown)", "Atlas" (the map screen), "Interlude" and "Act 1"-style labels,
which are skipped.
"""

import re
from dataclasses import dataclass

_PREFIX = r"^(?P<time>\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}) \d+ \w+ \[\w+ Client \d+\] "

LEVEL_UP = re.compile(_PREFIX + r": (?P<name>.+?) \((?P<cls>[^)]+)\) is now level (?P<level>\d+)\s*$")
AREA = re.compile(_PREFIX + r'Generating level (?P<area_level>\d+) area "(?P<area_id>[^"]+)"')
SCENE = re.compile(_PREFIX + r"\[SCENE\] Set Source \[(?P<scene>[^\]]+)\]\s*$")
ACT_FROM_ID = re.compile(r"^G(\d+)_")
# Not zones: empty values, the Atlas screen and act/interlude title cards.
SKIP_SCENES = {"(null)", "(unknown)", "Atlas", "Interlude"}


@dataclass
class LevelUp:
    time: str
    name: str
    cls: str
    level: int


@dataclass
class AreaEntered:
    time: str
    area_id: str
    area_level: int
    act: int | None  # None for hideouts and maps


@dataclass
class ZoneName:
    time: str
    name: str


def parse_line(line: str):
    """Return a LevelUp, AreaEntered or ZoneName, or None for any other line."""
    if m := LEVEL_UP.match(line):
        return LevelUp(m["time"], m["name"], m["cls"], int(m["level"]))
    if m := AREA.match(line):
        act = ACT_FROM_ID.match(m["area_id"])
        return AreaEntered(m["time"], m["area_id"], int(m["area_level"]), int(act[1]) if act else None)
    if m := SCENE.match(line):
        scene = m["scene"]
        if scene in SKIP_SCENES or re.fullmatch(r"Act \d+", scene):
            return None
        return ZoneName(m["time"], scene)
    return None
