"""Reads your character from the running PoE2 client's memory. Read-only.

Opens the game process with PROCESS_VM_READ only, so it can read but never write or inject.
Offsets and patterns come from GameHelper2 (github.com/Gordin/GameHelper2, GameOffsets/),
which keeps them up to date for each patch. When a patch moves things, update them there first.
OFFSETS_GAME names the game version they were last checked on. memsync checks the reads on any other version.

Pointer chain (PoE2 1.0, GameHelper2 3.0.2):
  pattern "Game States" -> static ptr -> GameState
  GameState + 0x50 + 4*0x10 -> InGameState
  InGameState + 0x290 -> AreaInstance
  AreaInstance + 0x5C8 -> ServerData ptr, + 0x5E8 -> local player entity
  entity components by name: Player (+0x1B0 name, +0x20C level), Actor (+0xB28 active skills)
"""

import ctypes
import ctypes.wintypes as wt
import json
import re
import struct
from pathlib import Path

PROCESS_VM_READ = 0x0010
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TH32CS_SNAPPROCESS = 0x2
TH32CS_SNAPMODULE = 0x8 | 0x10

GAME_EXES = ("PathOfExileSteam.exe", "PathOfExile.exe", "PathOfExile_x64.exe", "PathOfExileEGS.exe")

GAME_STATES_PATTERN = "48 39 2D ^ ?? ?? ?? ?? 0F 85 ?? ?? ?? ?? B9 ?? ?? ?? ?? E8 ?? ?? ?? ?? 48 8B F8 48 89 44 24 50"

OFF = {
    "gamestate_states": 0x50,      # GameStateOffset.States, 13 x (ptr, ptr)
    "ingame_index": 4,
    "ingame_area": 0x290,          # InGameStateOffset.AreaInstanceData
    "area_level": 0x0CC,
    "area_serverdata": 0x5C8,      # LocalPlayerStruct.ServerDataPtr
    "area_player": 0x5C8 + 0x20,   # LocalPlayerStruct.LocalPlayerPtr
    "sd_player_vec": 0x48,         # ServerData: StdVector of player data ptrs, the first is you
    "entity_details": 0x08,        # ItemStruct.EntityDetailsPtr
    "entity_components": 0x10,     # ItemStruct.ComponentListPtr (StdVector of ptrs)
    "details_path": 0x08,          # EntityDetails.name (StdWString)
    "details_lookup": 0x28,        # EntityDetails.ComponentLookUpPtr
    "lookup_names": 0x28,          # ComponentLookUpStruct.ComponentsNameAndIndex (StdVector, 16-byte items)
    "player_name": 0x1B0,
    "player_xp": 0x1E0,
    "player_level": 0x20C,
    "actor_skills": 0xB28,         # StdVector of (ptr, ptr)
    "skill_gepl_row": 0x48,        # ActiveSkillDetails.GrantedEffectsPerLevelDatRow
    "skill_equip_info": 0x40,
    "psd_inventories": 0x320,      # ServerDataStructure.PlayerInventories (24-byte records)
    "inv_items": 0x170,            # InventoryStruct.ItemList (StdVector of InventoryItemStruct ptrs)
    "inv_grid": 0x150,             # InventoryStruct: columns, rows (int32 x2), 12 x 5 for the bag
    "item_pos": 0x8,               # InventoryItemStruct: left, top, right, bottom cell (int32 x4)
    "base_name_row": 0x10,         # Base.DisplayNameRowPtr, name at row + 0x30
    "base_type_row": 0x18,         # Base.BaseItemTypesRowPtr, metadata id at row + 0x00
    "mods_rarity": 0x94,
    "mods_lists": 0xA0,            # implicit, explicit, enchant StdVectors of 0x40-byte mods
    "mod_values": 0x00, "mod_row": 0x28,
    # Found by diffing memory around a passive point (not in GameHelper2). PoE2 1.0, 2026-12-12.
    # [player data + 0x7910] is an object; +0x1B8 is a StdVector of u32, low 16 bits = node id
    # (the same ids as PoB2 and tree_data.json). Not sorted: the high 16 bits vary. The class start isn't in it.
    "psd_passive_obj": 0x7910,
    "passive_vec": 0x1B8,
    # Skill gems are items in inventory 47 (item-granted skills in 75). Each gem's Sockets
    # component holds support gem entity pointers from +0x20 to +0x58. Found 2026-12-12.
    "inv_skill_gems": 47,
    "inv_granted_skills": 75,
    "inv_ascendancy_skills": 76,   # skills from ascendancy nodes, like Bloodstalker from First Blood
    "sockets_first": 0x20,
    "sockets_last": 0x58,
    # +0x60/+0x68: begin and end of a byte vector with one entry per socket the gem has (2 on a fresh gem,
    # 3 after a Lesser Jeweller's Orb...). Found 2026-12-13.
    "sockets_vec": 0x60,
    "skillgem_level": 0x24,        # SkillGem component: gem level (1, 2, 3...)
    # Stats component (GameHelper2 StatsOffsets): two pointers to a struct with a StdVector of (int key, int value)
    "stats_by_items": 0x160,       # only the stats your gear changes, with their total
    "stats_by_buffs": 0x1C8,       # every other stat (and the same ones without the weapon's)
    "stats_vec": 0xF8,
}

# Stat keys: the Stats.dat row plus one, as in GameHelper2 RemoteEnums/GameStats.cs
STAT_KEYS = {"str": 562, "int": 565, "dex": 568}
# resistances: (now, uncapped, maximum). A stat at 0 isn't in the lists, and the maximum is only there when it isn't 75.
RES_KEYS = {"fire": (300, 2015, 139), "cold": (299, 2016, 141), "lightning": (301, 2017, 143), "chaos": (302, 2018, 145)}
RES_MAX = 75
# the character panel's other numbers, by name: (stat key, divisor). Per-minute rates become per second.
PANEL_KEYS = {"life": (240, 1), "energy_shield": (242, 1), "mana": (241, 1), "spirit": (15851, 1),
              "spirit_free": (28532, 1), "armour": (236, 1), "phys_reduction": (733, 1), "evasion": (277, 1),
              "evade_chance": (692, 1), "block": (941, 1), "life_regen": (243, 60), "mana_regen": (244, 60),
              "es_recharge": (245, 60), "accuracy": (23561, 1)}

# The game version (log tag and build revision, see memsync.game_version) the offsets above last read right on.
# Bump it when you check or fix them for a new patch.
OFFSETS_GAME = "1.0.0b 334262"

OFF_DEFAULT = dict(OFF)
OVERRIDES_PATH = Path(__file__).resolve().parent.parent / "data" / "offsets.json"
OVERRIDES_GAME = None  # the "game" version data/offsets.json says its offsets are for, if it says


def load_overrides(path: Path = OVERRIDES_PATH) -> dict:
    """Merge data/offsets.json into OFF, if it exists. Returns the keys it changed.

    The file holds {"game": "1.0.1 335000", "offsets": {"player_level": "0x214", ...}}. "game" is optional.
    Values may be ints or hex strings. Unknown keys and bad values are ignored, so a broken file can't stop the app.
    """
    global OVERRIDES_GAME
    OVERRIDES_GAME = None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if isinstance(data, dict) and isinstance(data.get("game"), str):
        OVERRIDES_GAME = data["game"].strip() or None
    applied = {}
    for key, val in (data.get("offsets") or {}).items() if isinstance(data, dict) else ():
        if key not in OFF:
            continue
        try:
            val = int(val, 0) if isinstance(val, str) else int(val)
        except (TypeError, ValueError):
            continue
        OFF[key] = val
        applied[key] = val
    return applied


OVERRIDES = load_overrides()


def reload_offsets(use_overrides: bool = True) -> dict:
    """Start again from the built-in offsets, then add data/offsets.json unless use_overrides is False."""
    global OVERRIDES, OVERRIDES_GAME
    OFF.clear()
    OFF.update(OFF_DEFAULT)
    if use_overrides:
        OVERRIDES = load_overrides()
    else:
        OVERRIDES, OVERRIDES_GAME = {}, None
    return OVERRIDES

# InventoryName ids from GameHelper2 RemoteEnums/InventoryName.cs
GEAR_SLOTS = {2: "Body Armour", 3: "Weapon 1", 4: "Offhand 1", 5: "Helmet", 6: "Amulet", 7: "Ring 1",
              8: "Ring 2", 9: "Gloves", 10: "Boots", 11: "Belt", 12: "Flasks", 15: "Weapon 2", 16: "Offhand 2"}
RARITY = ["Normal", "Magic", "Rare", "Unique"]


class MemError(Exception):
    pass


class _PE32(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD),
                ("th32ParentProcessID", wt.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wt.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


class _ME32(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("th32ModuleID", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("GlblcntUsage", wt.DWORD), ("ProccntUsage", wt.DWORD), ("modBaseAddr", ctypes.c_void_p),
                ("modBaseSize", wt.DWORD), ("hModule", wt.HMODULE), ("szModule", ctypes.c_wchar * 256),
                ("szExePath", ctypes.c_wchar * 260)]


k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.OpenProcess.restype = wt.HANDLE
k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
k32.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]


def find_games() -> list:
    """(pid, exe name) of every running game process."""
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    entry = _PE32(dwSize=ctypes.sizeof(_PE32))
    out = []
    try:
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile in GAME_EXES:
                out.append((entry.th32ProcessID, entry.szExeFile))
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snap)
    return out


def find_game():
    """(pid, exe name) of the running game, or None."""
    games = find_games()
    return games[0] if games else None


_DEBUG_TRIED = False


def _debug_privilege():
    """Switch on SeDebugPrivilege when Copilot runs as administrator, like .NET tools (GameHelper2) do.
    Some PCs only let an administrator read the game with it. Opening stays read-only (PROCESS_VM_READ)."""
    global _DEBUG_TRIED
    if _DEBUG_TRIED:
        return
    _DEBUG_TRIED = True
    try:
        adv = ctypes.WinDLL("advapi32", use_last_error=True)

        class LUID(ctypes.Structure):
            _fields_ = [("Low", wt.DWORD), ("High", wt.LONG)]

        class TP(ctypes.Structure):
            _fields_ = [("Count", wt.DWORD), ("Luid", LUID), ("Attr", wt.DWORD)]

        tok = wt.HANDLE()
        k32.GetCurrentProcess.restype = wt.HANDLE
        if not adv.OpenProcessToken(k32.GetCurrentProcess(), 0x0020 | 0x0008, ctypes.byref(tok)):  # adjust, query
            return
        luid = LUID()
        if adv.LookupPrivilegeValueW(None, "SeDebugPrivilege", ctypes.byref(luid)):
            tp = TP(1, luid, 0x00000002)  # SE_PRIVILEGE_ENABLED
            adv.AdjustTokenPrivileges(tok, False, ctypes.byref(tp), 0, None, None)
        k32.CloseHandle(tok)
    except Exception:
        pass


def _module(pid, name):
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, pid)
    entry = _ME32(dwSize=ctypes.sizeof(_ME32))
    try:
        ok = k32.Module32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szModule.lower() == name.lower():
                return entry.modBaseAddr, entry.modBaseSize
            ok = k32.Module32NextW(snap, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snap)
    raise MemError(f"module {name} not found")


def _pattern_regex(pattern: str):
    parts = pattern.split()
    skip = parts.index("^")
    parts = [p for p in parts if p != "^"]
    rx = b"".join(b"." if p.startswith("?") else re.escape(bytes([int(p, 16)])) for p in parts)
    return re.compile(rx, re.DOTALL), skip


_SKILL_GEMS = None


def _skill_gems() -> dict[str, str]:
    """Skill id to gem name for skill gems in gem_ids.json: ReleaseToxins -> Release Toxins."""
    global _SKILL_GEMS
    if _SKILL_GEMS is None:
        try:
            ids = json.loads((Path(__file__).parent / "gem_ids.json").read_text(encoding="utf-8"))["gems"]
        except (OSError, ValueError, KeyError):
            ids = {}
        _SKILL_GEMS = {k.rsplit("/SkillGem", 1)[1]: v["name"] for k, v in ids.items()
                       if isinstance(v, dict) and v.get("kind") == "skill" and "/SkillGem" in k}
    return _SKILL_GEMS


class Game:
    def __init__(self):
        games = find_games()
        if not games:
            raise MemError("Path of Exile 2 isn't running")
        _debug_privilege()
        self.h, err = None, 0
        for pid, exe in games:  # a leftover game process can't be read: try the next one
            self.h = k32.OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if self.h:
                self.pid, self.exe = pid, exe
                break
            err = ctypes.get_last_error()
        if not self.h:
            raise MemError(f"can't open the game process (error {err})")
        self.base, self.size = _module(self.pid, self.exe)
        self.game_states_static = self._find_static(GAME_STATES_PATTERN)

    def close(self):
        if self.h:
            k32.CloseHandle(self.h)
            self.h = None

    # --- raw reads
    def read(self, addr: int, n: int) -> bytes:
        if not addr:
            raise MemError("null pointer")
        buf = ctypes.create_string_buffer(n)
        got = ctypes.c_size_t()
        if not k32.ReadProcessMemory(self.h, ctypes.c_void_p(addr), buf, n, ctypes.byref(got)) or got.value != n:
            raise MemError(f"read failed at {addr:#x}")
        return buf.raw

    def ptr(self, addr): return struct.unpack("<Q", self.read(addr, 8))[0]
    def i32(self, addr): return struct.unpack("<i", self.read(addr, 4))[0]
    def u32(self, addr): return struct.unpack("<I", self.read(addr, 4))[0]
    def u8(self, addr): return self.read(addr, 1)[0]

    def vector(self, addr: int, item: int, limit: int = 4096) -> list[bytes]:
        first, last = struct.unpack("<QQ", self.read(addr, 16))
        n = (last - first) // item if last >= first else 0
        if n == 0 or (last - first) % item or n > limit:
            return []
        data = self.read(first, n * item)
        return [data[i * item:(i + 1) * item] for i in range(n)]

    def wstring(self, addr: int) -> str:
        buf, reserved, length, _, cap, _ = struct.unpack("<QQiiii", self.read(addr, 0x20))
        if not (0 < length <= 1000 and 0 < cap <= 1000):
            return ""
        if cap <= 8:
            raw = struct.pack("<QQ", buf, reserved)
        else:
            raw = self.read(buf, length * 2)
        return raw.decode("utf-16-le", errors="replace")[:length]

    def cstring(self, addr: int, n: int = 128) -> str:
        raw = self.read(addr, n)
        return raw.split(b"\0", 1)[0].decode("ascii", errors="replace")

    def ustring(self, addr: int, n: int = 256) -> str:
        raw = self.read(addr, n)
        end = 0
        while end + 1 < len(raw) and raw[end:end + 2] != b"\0\0":
            end += 2
        return raw[:end].decode("utf-16-le", errors="replace")

    def _find_static(self, pattern: str) -> int:
        rx, skip = _pattern_regex(pattern)
        chunk, overlap = 0x400000, 0x100
        off = 0
        while off < self.size:
            n = min(chunk + overlap, self.size - off)
            try:
                data = self.read(self.base + off, n)
            except MemError:
                off += chunk
                continue
            m = rx.search(data)
            if m:
                at = self.base + off + m.start() + skip
                return at + 4 + struct.unpack("<i", self.read(at, 4))[0]
            off += chunk
        raise MemError("Game States pattern not found (the game was probably patched)")

    # --- game objects
    def in_game_state(self) -> int:
        gs = self.ptr(self.game_states_static)
        return self.ptr(gs + OFF["gamestate_states"] + OFF["ingame_index"] * 0x10)

    def area(self) -> int:
        return self.ptr(self.in_game_state() + OFF["ingame_area"])

    def player_entity(self) -> int:
        return self.ptr(self.area() + OFF["area_player"])

    def components(self, entity: int) -> dict[str, int]:
        details = self.ptr(entity + OFF["entity_details"])
        lookup = self.ptr(details + OFF["details_lookup"])
        comps = [struct.unpack("<Q", b)[0] for b in self.vector(entity + OFF["entity_components"], 8, 256)]
        out = {}
        for rec in self.vector(lookup + OFF["lookup_names"], 16, 256):
            name_ptr, idx = struct.unpack("<Qi", rec[:12])
            if 0 <= idx < len(comps):
                out[self.cstring(name_ptr, 64)] = comps[idx]
        return out

    def player(self) -> dict:
        ent = self.player_entity()
        comps = self.components(ent)
        p = comps.get("Player")
        if not p:
            raise MemError("player component not found")
        return {"name": self.wstring(p + OFF["player_name"]), "level": self.u8(p + OFF["player_level"]),
                "xp": self.i32(p + OFF["player_xp"]), "area_level": self.u8(self.area() + OFF["area_level"]),
                "components": sorted(comps)}

    def stats(self, entity: int | None = None) -> dict[int, int]:
        """{stat key: value} for an entity (the player by default). A stat your gear changes takes the
        gear list's value, which counts the gear."""
        st = self.components(entity or self.player_entity()).get("Stats")
        if not st:
            raise MemError("stats component not found")
        out = {}
        for off in ("stats_by_buffs", "stats_by_items"):
            sp = self.ptr(st + OFF[off])
            if sp:
                out.update(struct.unpack("<ii", r) for r in self.vector(sp + OFF["stats_vec"], 8, 8192))
        return out

    def attributes(self) -> dict[str, int]:
        """{"str": n, "dex": n, "int": n}, the totals the character panel shows."""
        st = self.stats()
        return {k: st.get(STAT_KEYS[k], 0) for k in ("str", "dex", "int")}

    def panel(self, st: dict | None = None) -> dict[str, float]:
        """Life, energy shield, mana, spirit, armour, evasion, block and the like, as the character panel shows them.
        Percentages are whole numbers (evade_chance 15 is 15%). Buffs count, as in game."""
        st = st if st is not None else self.stats()
        return {k: (st.get(key, 0) if div == 1 else round(st.get(key, 0) / div, 1)) for k, (key, div) in PANEL_KEYS.items()}

    def resistances(self, st: dict | None = None) -> dict[str, dict]:
        """{"fire": {"now": n, "uncapped": n, "max": n}, ...} as the character panel shows them: fire 11% (11%)."""
        st = st if st is not None else self.stats()
        return {el: {"now": st.get(now, 0), "uncapped": st.get(unc, st.get(now, 0)), "max": st.get(mx, RES_MAX)}
                for el, (now, unc, mx) in RES_KEYS.items()}

    def skills(self) -> list[str]:
        actor = self.components(self.player_entity()).get("Actor")
        if not actor:
            return []
        names = []
        for rec in self.vector(actor + OFF["actor_skills"], 16, 128):
            sp = struct.unpack("<Q", rec[:8])[0]
            try:
                row = self.ptr(sp + OFF["skill_gepl_row"])
                info = self.u32(sp + OFF["skill_equip_info"])
                if not row:
                    continue
                names.append((self.ustring(self.ptr(row)), info >> 16))
            except MemError:
                continue
        return names

    def player_data(self) -> int:
        sd = self.ptr(self.area() + OFF["area_serverdata"])
        vec = self.vector(sd + OFF["sd_player_vec"], 8, 16)
        if not vec:
            raise MemError("no player data")
        return struct.unpack("<Q", vec[0])[0]

    def passives(self) -> list[int]:
        obj = self.ptr(self.player_data() + OFF["psd_passive_obj"])
        return sorted({struct.unpack("<I", r)[0] & 0xFFFF for r in self.vector(obj + OFF["passive_vec"], 4, 512)})

    def _gem_name(self, entity: int) -> str:
        it = self.item(entity)
        from poe2helper.gamedata import support_by_path
        named = "/SupportGem" in (it.get("path") or "") and support_by_path(it["path"])
        if named:
            return named  # "Chain I" as the guide says, not the game's "Chain"
        if it.get("base") and it["base"] != "Removed Skill":
            return it["base"]
        tail = it["path"].rsplit("/", 1)[-1]
        for prefix in ("SkillGem", "SupportGem"):
            if tail.startswith(prefix):
                tail = tail[len(prefix):]
        return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", tail)

    def _inventory_entities(self, inv_id: int) -> list[int]:
        for rec in self.vector(self.player_data() + OFF["psd_inventories"], 24, 256):
            iid, _, inv = struct.unpack("<iiQ", rec[:16])
            if iid != inv_id or not inv:
                continue
            out = []
            # special stash tabs are big: the gem tab is 250 x 2, so read up to 4096 cells
            for raw in self.vector(inv + OFF["inv_items"], 8, 4096):
                ip = struct.unpack("<Q", raw)[0]
                if ip:
                    try:
                        ent = self.ptr(ip)
                    except MemError:
                        continue
                    if ent not in out:
                        out.append(ent)
            return out
        return []

    def _inventory_places(self, inv_id: int) -> tuple[dict[int, list[int]], list[int] | None]:
        """Where each item sits: {entity: [col, row, width, height]}, and the grid size [cols, rows]."""
        for rec in self.vector(self.player_data() + OFF["psd_inventories"], 24, 256):
            iid, _, inv = struct.unpack("<iiQ", rec[:16])
            if iid != inv_id or not inv:
                continue
            places = {}
            try:
                grid = list(struct.unpack("<2i", self.read(inv + OFF["inv_grid"], 8)))
            except MemError:
                grid = None
            for raw in self.vector(inv + OFF["inv_items"], 8, 4096):
                ip = struct.unpack("<Q", raw)[0]
                if not ip:
                    continue
                try:
                    ent = self.ptr(ip)
                    if ent in places:
                        continue
                    x0, y0, x1, y1 = struct.unpack("<4i", self.read(ip + OFF["item_pos"], 16))
                except MemError:
                    continue
                if 0 <= x0 < x1 <= 512 and 0 <= y0 < y1 <= 512:
                    places[ent] = [x0, y0, x1 - x0, y1 - y0]
            return places, grid if grid and 0 < grid[0] <= 512 and 0 < grid[1] <= 512 else None
        return {}, None

    def gems(self) -> list[dict]:
        """[{name, supports, granted}] for socketed skill gems and skills from items."""
        out = []
        for inv_id, granted in ((OFF["inv_skill_gems"], False), (OFF["inv_granted_skills"], True),
                                (OFF["inv_ascendancy_skills"], "ascendancy")):
            for ent in self._inventory_entities(inv_id):
                try:
                    path = self.wstring(self.ptr(ent + OFF["entity_details"]) + OFF["details_path"])
                    if "Unusable" in path or "PlayerDefault" in path:
                        continue
                    sockets = self.components(ent).get("Sockets")
                    supports, n_sockets = [], None
                    if sockets:
                        try:
                            b, e = self.ptr(sockets + OFF["sockets_vec"]), self.ptr(sockets + OFF["sockets_vec"] + 8)
                            n_sockets = (e - b) if b and 0 < e - b <= 6 else None
                        except MemError:
                            pass
                        for off in range(OFF["sockets_first"], OFF["sockets_last"] + 1, 8):
                            sp = self.ptr(sockets + off)
                            if sp:
                                try:
                                    if "/SupportGem" in self.wstring(self.ptr(sp + OFF["entity_details"]) + OFF["details_path"]):
                                        supports.append(self._gem_name(sp))
                                except MemError:
                                    pass
                    level = None
                    sg = self.components(ent).get("SkillGem")
                    if sg:
                        lv = self.i32(sg + OFF["skillgem_level"])
                        level = lv if 0 < lv <= 40 else None
                    out.append({"name": self._gem_name(ent), "supports": supports, "granted": granted, "level": level,
                                "sockets": n_sockets})
                except MemError:
                    continue
        # some items give a skill with no gem item of its own: Urn Trap gives Release Toxins as well as Shrapnel Trap.
        # Those only show in the player's skill list, so add the ones the game data knows as a skill gem.
        have = {x["name"] for x in out}
        try:
            for skill, _ in self.skills():
                name = _skill_gems().get(skill)
                if name and name not in have:
                    have.add(name)
                    out.append({"name": name, "supports": [], "granted": True, "level": None, "sockets": None})
        except MemError:
            pass
        return out

    def bag(self) -> list[dict]:
        """Items in the main inventory (id 1), one per item: {base, path, rarity, level}, plus
        implicit/explicit/enchant mod lists like gear() has, when the item has them."""
        out = []
        places, grid = self._inventory_places(1)
        for ent in self._inventory_entities(1):
            try:
                it = self.item(ent)
            except MemError:
                continue
            m = re.search(r"\(Level (\d+)\)", it.get("base") or "")
            lv = int(m.group(1)) if m else None
            if lv is None and "/SkillGem" in it["path"]:  # a cut gem: its level sits on the gem
                try:
                    sg = self.components(ent).get("SkillGem")
                    v = self.i32(sg + OFF["skillgem_level"]) if sg else 0
                    lv = v if 0 < v <= 40 else None
                except MemError:
                    pass
            row = {"base": it.get("base") or it["path"].rsplit("/", 1)[-1], "path": it["path"],
                   "rarity": it.get("rarity", "Normal"), "level": lv,
                   "pos": places.get(ent), "grid": grid}
            row.update({k: it[k] for k in ("implicit", "explicit", "enchant") if k in it})
            out.append(row)
        return out

    # inventories that aren't a stash: bag, worn gear, flasks, skill gems, charms and the like
    NOT_STASH = {1, 12, 47, 75, 76, *range(2, 18), *range(147, 151)}

    def stash_gear(self, gear_path) -> dict[int, list[dict]]:
        """Gear and uncut gems the game holds in any other inventory, by inventory id. Stash tabs are only
        sent to the game when you open them, so this sees the tabs you opened this session."""
        out = {}
        seen = set()
        for rec in self.vector(self.player_data() + OFF["psd_inventories"], 24, 256):
            iid = struct.unpack("<i", rec[:4])[0]
            if iid in self.NOT_STASH or iid in seen:
                continue
            seen.add(iid)
            rows = []
            places, grid = self._inventory_places(iid)
            for ent in self._inventory_entities(iid):
                try:
                    it = self.item(ent)
                except MemError:
                    continue
                base = it.get("base") or it["path"].rsplit("/", 1)[-1]
                uncut = base.startswith("Uncut")
                if not uncut and not gear_path.search(it.get("path", "")):
                    continue
                row = {"base": base, "path": it["path"], "rarity": it.get("rarity", "Normal"),
                       "pos": places.get(ent), "grid": grid}
                if uncut:
                    m = re.search(r"\(Level (\d+)\)", base)
                    row["uncut"] = "support" if "Support" in base else "spirit" if "Spirit" in base else "skill"
                    row["level"] = int(m.group(1)) if m else None
                row.update({k: it[k] for k in ("implicit", "explicit", "enchant") if k in it})
                rows.append(row)
            # keep a loaded tab even with nothing we want in it: the game renumbers tabs, and an
            # empty entry replaces whatever an older tab under the same number held
            if rows or self._inventory_entities(iid):
                out[iid] = rows
        return out

    def item(self, entity: int) -> dict:
        comps = self.components(entity)
        out = {"path": self.wstring(self.ptr(entity + OFF["entity_details"]) + OFF["details_path"])}
        base = comps.get("Base")
        if base:
            try:
                out["base"] = self.ustring(self.ptr(self.ptr(base + OFF["base_name_row"]) + 0x30))
            except MemError:
                pass
        mods = comps.get("Mods")
        if mods:
            out["rarity"] = RARITY[self.i32(mods + OFF["mods_rarity"])] if 0 <= self.i32(mods + OFF["mods_rarity"]) < 4 else "?"
            for i, kind in enumerate(("implicit", "explicit", "enchant")):
                lst = []
                for rec in self.vector(mods + OFF["mods_lists"] + i * 0x18, 0x40, 64):
                    row = struct.unpack_from("<Q", rec, OFF["mod_row"])[0]
                    if not row:
                        continue
                    try:
                        vals = []
                        first, last = struct.unpack_from("<QQ", rec, 0)
                        if 0 < last - first <= 64:
                            raw = self.read(first, last - first)
                            vals = list(struct.unpack(f"<{len(raw)//4}i", raw))
                        lst.append({"id": self.ustring(self.ptr(row)), "values": vals})
                    except MemError:
                        continue
                if lst:
                    out[kind] = lst
        return out

    def gear(self) -> dict[str, dict]:
        psd = self.player_data()
        out = {}
        for rec in self.vector(psd + OFF["psd_inventories"], 24, 256):
            inv_id, _, inv = struct.unpack("<iiQ", rec[:16])
            slot = GEAR_SLOTS.get(inv_id)
            if not slot or not inv:
                continue
            items, seen = [], set()
            for raw in self.vector(inv + OFF["inv_items"], 8, 64):
                iptr = struct.unpack("<Q", raw)[0]
                # an item taller than one cell (a flask) is listed once per cell
                if not iptr or iptr in seen:
                    continue
                seen.add(iptr)
                try:
                    items.append(self.item(self.ptr(iptr)))
                except MemError:
                    continue
            if items:
                out[slot] = items if slot == "Flasks" else items[0]
        return out


if __name__ == "__main__":
    if OVERRIDES:
        print("offset overrides from data/offsets.json:", {k: hex(v) for k, v in OVERRIDES.items()})
    g = Game()
    print(f"{g.exe} pid {g.pid}, base {g.base:#x}, GameStates static {g.game_states_static:#x}")
    print(g.player())
    print("attributes", g.attributes())
    print("resistances", g.resistances())
    print("panel", g.panel())
    for name, info in g.skills():
        print(f"  skill {name!r} info {info:#x}")
    import json
    print("passives", g.passives())
    print("gems", g.gems())
    print("bag", [b["base"] for b in g.bag()])
    print(json.dumps(g.gear(), indent=1)[:1500])
    g.close()
