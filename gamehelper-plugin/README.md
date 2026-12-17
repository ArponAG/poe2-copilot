# Copilot plugin for GameHelper2

Shows PoE2 Copilot's advice inside the game, on top of [GameHelper2](https://github.com/Gordin/GameHelper2). It needs PoE2 Copilot running on the same PC.

## Passive tree

When the passive tree is open, the next nodes your guide wants get a numbered ring, in the order to take them, with a line to each from what you have. Nodes you already took get a ring in another colour.

## Skills

When the skills panel (G) is open, the skills on it get marks that follow the panel as it scrolls:

- Red ring: a support the guide doesn't use there ("remove", "swap: X"), or a skill it dropped.
- Amber ring with an arrow: a support to upgrade, like Magnified Area I to II.
- Blue ring: an empty socket the guide wants filled, with the support's name.
- "to 12": a gem to level. "+1 socket": a skill that needs another socket.

Under each mark it says where to get it: "in bag", "Lv 5+ uncut" or "Lv 11 uncut in stash". Hover a mark for the full line. F6 shows all the advice as a list.

## Install

1. Download `Copilot-GameHelper-Plugin-<version>.zip` from the [plugin release](../../releases) and unzip it.
2. Copy the `Copilot` folder into GameHelper's `Plugins` folder (next to the other plugins).
3. Start PoE2 Copilot, then GameHelper. Tick **Copilot** in GameHelper's plugin list.

The plugin is built against a specific GameHelper version (see the release notes). After a GameHelper update, build it again from source if it stops loading.

## Build from source

Clone GameHelper2 next to this folder (or pass its path), then:

```powershell
dotnet build Copilot.csproj -c Release -p:GameHelperDir=C:\path\to\GameHelper2
```

The build copies `Copilot.dll` into GameHelper's `Plugins\Copilot` folder.

## Read-only

The plugin only reads what GameHelper reads and Copilot's `GET /api/tree-overlay` and `GET /api/skills-overlay`. It never writes game memory and never sends keys or clicks to the game.
