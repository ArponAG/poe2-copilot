namespace Copilot
{
    using System.Numerics;
    using GameHelper.RemoteObjects.States.InGameStateObjects;
    using GameHelper.RemoteObjects.UiElement;

    /// <summary>One skill's row on the skills panel.</summary>
    public sealed class SkillRow
    {
        public SkillRow(UiElementBase row, UiElementBase? level, UiElementBase? gem)
        {
            this.Row = row;
            this.Level = level;
            this.Gem = gem;
        }

        public UiElementBase Row { get; }

        /// <summary>The level number next to "Level:".</summary>
        public UiElementBase? Level { get; }

        /// <summary>The skill gem's icon.</summary>
        public UiElementBase? Gem { get; }

        /// <summary>A support socket, 0 = the first. Null when the skill doesn't have that socket.</summary>
        public UiElementBase? Socket(int i)
        {
            var s = i >= 0 && i < 5 ? this.Row[2 + i] : null;
            return s != null && s.IsVisible ? s : null;
        }

        public int SocketCount => Enumerable.Range(0, 5).Count(i => this.Socket(i) != null);
    }

    /// <summary>
    ///     Finds the game's skills panel (G) and its skill rows. Read-only. Layout from patch 1.0 (GameHelper 3.0.8):
    ///     the panel is GameHelper's left panel with 3 children and a 3rd child with 1. Its list is
    ///     panel/2/0/1/1/0, one row per skill: row/0 is the header (5 = name, 7 = level), row/1 the gem,
    ///     row/2..6 the support sockets.
    /// </summary>
    public sealed class SkillsPanelFinder
    {
        private readonly Dictionary<string, SkillRow> rows = new();
        private IntPtr panelFor;
        private bool isSkills;
        private DateTime nextScan;

        public UiElementBase? Panel { get; private set; }

        /// <summary>The scrolling part of the panel; rows outside it are hidden.</summary>
        public UiElementBase? View { get; private set; }

        public IReadOnlyDictionary<string, SkillRow> Rows => this.rows;

        /// <summary>Returns the panel when the skills panel is open, and keeps its rows up to date.</summary>
        public UiElementBase? Find(ImportantUiElements ui)
        {
            var left = ui.LeftPanel;
            if (left.Address == IntPtr.Zero || !left.IsVisible)
            {
                this.Panel = null;
                return null;
            }

            // the shape doesn't change while the same panel stays open
            if (left.Address != this.panelFor)
            {
                this.panelFor = left.Address;
                this.isSkills = left.TotalChildrens == 3 && left[2] is { } body && body.TotalChildrens == 1;
                this.rows.Clear();
                this.nextScan = DateTime.MinValue;
            }

            this.Panel = this.isSkills ? left : null;
            if (this.Panel != null && DateTime.UtcNow >= this.nextScan)
            {
                this.nextScan = DateTime.UtcNow.AddSeconds(1);
                this.Scan(ui, left);
            }

            return this.Panel;
        }

        // re-read the rows each second, so swapped gems and sockets show up
        private void Scan(ImportantUiElements ui, UiElementBase panel)
        {
            this.rows.Clear();
            this.View = panel[2]?[0]?[1];
            var listAddress = this.View?[1]?[0]?.Address ?? IntPtr.Zero;
            var list = listAddress == IntPtr.Zero ? null : ui.GetPanelAt(listAddress);
            if (list == null)
            {
                return;
            }

            for (var i = 0; i < list.TotalChildrens; i++)
            {
                var row = list[i];
                var head = row?[0];
                if (row == null || head == null || !row.IsVisible || head.TotalChildrens < 8)
                {
                    continue;
                }

                var name = UiElementBase.ReadLabelText(head[5]?.Address ?? IntPtr.Zero).Trim();
                if (name.Length > 0 && !this.rows.ContainsKey(name))
                {
                    this.rows[name] = new SkillRow(row, head[7], row[1]);
                }
            }
        }

        public static (Vector2 Min, Vector2 Max) Rect(UiElementBase e) => (e.Position, e.Position + e.Size);
    }
}
