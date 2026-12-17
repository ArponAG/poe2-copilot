namespace Copilot
{
    using System.Numerics;
    using ClickableTransparentOverlay.Win32;
    using GameHelper.RemoteObjects.States.InGameStateObjects;
    using GameHelper.RemoteObjects.UiElement;
    using GameHelper.Utils;
    using ImGuiNET;

    /// <summary>
    ///     Copilot's skill and support advice, drawn on the game's skills panel (G): rings on the sockets to change,
    ///     tags for gem levels and sockets to add. What can't be drawn shows as a short list next to the panel, and
    ///     the whole advice as a list on a hotkey. Reading the hotkey only checks the keyboard, nothing goes to the game.
    /// </summary>
    public sealed class SkillsAdvice : IDisposable
    {
        private const string CanDoNow = "Can do now";
        private static readonly Vector4 Head = new(1f, 0.78f, 0.25f, 1f);
        private static readonly Vector4 WhereColor = new(0.55f, 0.8f, 1f, 1f);

        private readonly Func<CopilotSettings> settings;
        private readonly CopilotFeed<SkillAdvice> feed;
        private readonly SkillsPanelFinder finder = new();
        private volatile bool open;
        private bool wasOpen;
        private bool toggled;

        public SkillsAdvice(Func<CopilotSettings> settings)
        {
            this.settings = settings;
            this.feed = new CopilotFeed<SkillAdvice>("/api/skills-overlay", () =>
            {
                var s = this.settings();
                return (s.CopilotAddress, string.Empty, s.RefreshSeconds, this.open);
            });
        }

        private SkillsSettings S => this.settings().Skills;

        public void RefreshSoon() => this.feed.RefreshSoon();

        public void Dispose() => this.feed.Dispose();

        public void DrawSettings()
        {
            var s = this.S;
            ImGui.Checkbox("Show skill advice", ref s.Enabled);
            if (!s.Enabled)
            {
                return;
            }

            if (this.feed.Error.Length > 0)
            {
                ImGui.TextColored(CopilotCore.Warn, this.feed.Error);
            }

            ImGui.Checkbox("Mark gems and sockets on the skills panel (G)", ref s.DrawOnPanel);
            ImGui.Checkbox("List the rest next to the panel", ref s.ShowRest);
            ImGuiHelper.NonContinuousEnumComboBox("Full list key", ref s.ToggleKey);
            ImGui.Checkbox("Include what a later act lets you do now", ref s.ShowLater);
            ImGui.SetNextItemWidth(120);
            ImGui.SliderFloat("List width", ref s.Width, 280f, 700f, "%.0f");
            ImGui.ColorEdit4("Fix", ref s.FixColor, ImGuiColorEditFlags.NoInputs);
            ImGui.SameLine();
            ImGui.ColorEdit4("Upgrade", ref s.UpgradeColor, ImGuiColorEditFlags.NoInputs);
            ImGui.SameLine();
            ImGui.ColorEdit4("Fill", ref s.FillColor, ImGuiColorEditFlags.NoInputs);
        }

        public void Draw(ImportantUiElements? ui)
        {
            var s = this.S;
            if (!s.Enabled)
            {
                this.open = false;
                return;
            }

            if ((int)s.ToggleKey != 0 && Utils.IsKeyPressedAndNotTimeout(s.ToggleKey))
            {
                this.toggled = !this.toggled;
            }

            var panel = ui != null ? this.finder.Find(ui) : null;
            this.open = this.toggled || panel != null;
            if (this.open && !this.wasOpen)
            {
                this.feed.RefreshSoon();
            }

            this.wasOpen = this.open;
            if (!this.open)
            {
                return;
            }

            var advice = this.feed.Data;
            var drawn = panel != null && s.DrawOnPanel && advice != null ? this.DrawMarks(advice) : null;

            // the full list on the key; with the panel open, only what the panel doesn't show
            if (this.toggled)
            {
                this.DrawList(advice, panel, null);
            }
            else if (panel != null && (drawn == null || s.ShowRest))
            {
                this.DrawList(advice, panel, drawn);
            }
        }

        /// <summary>Draws the marks on the panel and returns the skills it found rows for.</summary>
        private HashSet<string> DrawMarks(SkillAdvice advice)
        {
            var found = new HashSet<string>(this.finder.Rows.Keys);
            var view = this.finder.View;
            if (view == null || advice.Marks.Count == 0)
            {
                return found;
            }

            var s = this.S;
            var fix = ImGui.ColorConvertFloat4ToU32(s.FixColor);
            var up = ImGui.ColorConvertFloat4ToU32(s.UpgradeColor);
            var fill = ImGui.ColorConvertFloat4ToU32(s.FillColor);
            var where = ImGui.ColorConvertFloat4ToU32(WhereColor);
            var draw = ImGui.GetBackgroundDrawList();
            var (vMin, vMax) = SkillsPanelFinder.Rect(view);
            draw.PushClipRect(vMin, vMax, true);
            string? tip = null;

            foreach (var m in advice.Marks)
            {
                if (!this.finder.Rows.TryGetValue(m.Skill, out var row))
                {
                    continue;
                }

                var (rMin, rMax) = SkillsPanelFinder.Rect(row.Row);
                if (rMax.Y < vMin.Y || rMin.Y > vMax.Y)
                {
                    continue; // scrolled out of view
                }

                if (m.Drop != null && row.Gem != null)
                {
                    var (c, r) = Circle(row.Gem);
                    draw.AddCircle(c, r + 3f, fix, 0, 3f);
                    Tag(draw, new Vector2(c.X, c.Y + r + 4f), "remove skill", fix, null, where);
                    tip ??= Hover(row.Gem, $"Remove {m.Skill}: {m.Drop}");
                }

                foreach (var x in m.Slots)
                {
                    var sock = row.Socket(x.Slot);
                    if (sock == null)
                    {
                        continue;
                    }

                    var (c, r) = Circle(sock);
                    var bad = x.Kind is "remove" or "swap" or "move";
                    var col = bad ? fix : up;
                    draw.AddCircle(c, r + 2f, col, 0, 3f);
                    var text = x.Kind switch
                    {
                        "remove" => "remove",
                        "swap" => x.Label ?? "swap",
                        "move" => x.Label ?? "move",
                        "upgrade" => x.Label ?? "upgrade",
                        _ => $"swap: {x.Label}",
                    };
                    if (x.Kind == "upgrade")
                    {
                        Arrow(draw, c + new Vector2(r * 0.8f, -r * 0.8f), r * 0.35f, up);
                    }

                    Tag(draw, new Vector2(c.X, c.Y + r + 4f), text, col, x.Where, where);
                    tip ??= Hover(sock, $"{x.Support} on {m.Skill}: {text}{(x.Where != null ? $" ({x.Where})" : string.Empty)}");
                }

                foreach (var x in m.Fill)
                {
                    var sock = row.Socket(x.Slot);
                    if (sock == null)
                    {
                        continue;
                    }

                    var (c, r) = Circle(sock);
                    draw.AddCircle(c, r + 2f, fill, 0, 3f);
                    Tag(draw, new Vector2(c.X, c.Y + r + 4f), x.Support ?? string.Empty, fill, x.Where, where);
                    tip ??= Hover(sock, $"Put {x.Support} in {m.Skill}{(x.Where != null ? $" ({x.Where})" : string.Empty)}");
                }

                if (m.LevelTo is int to && row.Level != null)
                {
                    // just under the level number, clear of the DPS box to its right
                    var (lMin, lMax) = SkillsPanelFinder.Rect(row.Level);
                    var text = $"to {to}";
                    var at = new Vector2((lMin.X + lMax.X) / 2f, lMax.Y + 2f);
                    var size = Tag(draw, at, text, up, null, where);
                    if (m.LevelWhere != null)
                    {
                        var min = new Vector2(at.X - (size.X / 2f), at.Y);
                        tip ??= Hover(min, min + size, $"Level {m.Skill} to {to} ({m.LevelWhere})");
                    }
                }

                if (m.AddSocket)
                {
                    var n = row.SocketCount;
                    var spot = n < 5 ? row.Row[2 + n] : null;
                    if (spot != null)
                    {
                        var (c, r) = Circle(spot);
                        draw.AddCircle(c, r, up, 0, 2f);
                        Tag(draw, c - new Vector2(0f, ImGui.GetFontSize() / 2f), "+1 socket", up, null, where);
                        tip ??= Hover(spot, m.SocketFor.Count > 0
                            ? $"Add a socket to {m.Skill} for {string.Join(", ", m.SocketFor)}"
                            : $"Add a socket to {m.Skill}");
                    }
                }
            }

            draw.PopClipRect();
            if (tip != null)
            {
                ImGui.SetTooltip(tip);
            }

            return found;
        }

        private static (Vector2 Center, float Radius) Circle(UiElementBase e)
        {
            var size = e.Size;
            return (e.Position + (size / 2f), Math.Max(8f, Math.Max(size.X, size.Y) / 2f));
        }

        private static void Arrow(ImDrawListPtr draw, Vector2 at, float r, uint col)
        {
            draw.AddCircleFilled(at, r * 1.4f, 0xD0000000);
            draw.AddTriangleFilled(at + new Vector2(0f, -r), at + new Vector2(r, r * 0.6f), at + new Vector2(-r, r * 0.6f), col);
        }

        /// <summary>One or two short lines on a dark box, centred under a point. Returns the box size.</summary>
        private static Vector2 Tag(ImDrawListPtr draw, Vector2 topCenter, string line1, uint col1, string? line2, uint col2)
        {
            var s1 = ImGui.CalcTextSize(line1);
            var s2 = line2 != null ? ImGui.CalcTextSize(line2) : Vector2.Zero;
            var w = Math.Max(s1.X, s2.X) + 8f;
            var h = s1.Y + s2.Y + 4f;
            var min = new Vector2(topCenter.X - (w / 2f), topCenter.Y);
            draw.AddRectFilled(min, min + new Vector2(w, h), 0xD0000000, 3f);
            draw.AddText(new Vector2(topCenter.X - (s1.X / 2f), topCenter.Y + 2f), col1, line1);
            if (line2 != null)
            {
                draw.AddText(new Vector2(topCenter.X - (s2.X / 2f), topCenter.Y + 2f + s1.Y), col2, line2);
            }

            return new Vector2(w, h);
        }

        private static string? Hover(UiElementBase e, string text) => Hover(e.Position, e.Position + e.Size, text);

        private static string? Hover(Vector2 min, Vector2 max, string text) =>
            ImGui.IsMouseHoveringRect(min, max, false) ? text : null;

        /// <summary>The advice as a list. With <paramref name="drawn" />, only lines the panel doesn't show.</summary>
        private void DrawList(SkillAdvice? a, UiElementBase? panel, HashSet<string>? drawn)
        {
            var s = this.S;
            var groups = new List<(string Title, List<SkillLine> Lines)>();
            if (a != null)
            {
                foreach (var g in a.Groups)
                {
                    if (!s.ShowLater && g.Title == CanDoNow)
                    {
                        continue;
                    }

                    var lines = drawn == null
                        ? g.Lines
                        : g.Lines.Where(l => !l.OnPanel || (l.Skill != null && !drawn.Contains(l.Skill))).ToList();
                    if (lines.Count > 0)
                    {
                        groups.Add((g.Title == CanDoNow && a.PrepTitle != null ? a.PrepTitle : g.Title, lines));
                    }
                }
            }

            var err = this.feed.Error;
            var update = a?.PluginUpdate;
            if (drawn != null && a != null && groups.Count == 0 && err.Length == 0 && update == null)
            {
                return; // the panel shows it all
            }

            if (panel != null)
            {
                // just right of the game's panel, it moves with it
                ImGui.SetNextWindowPos(new Vector2(panel.Position.X + panel.Size.X + 8f, panel.Position.Y + (panel.Size.Y * 0.08f)), ImGuiCond.Always);
            }
            else
            {
                ImGui.SetNextWindowPos(s.Pos, ImGuiCond.FirstUseEver);
            }

            ImGui.SetNextWindowSizeConstraints(new Vector2(s.Width, 0), new Vector2(s.Width, 2000));
            ImGui.SetNextWindowBgAlpha(0.88f);
            var flags = ImGuiWindowFlags.AlwaysAutoResize | ImGuiWindowFlags.NoCollapse |
                        ImGuiWindowFlags.NoFocusOnAppearing | ImGuiWindowFlags.NoSavedSettings;
            if (ImGui.Begin("Copilot skills###CopilotSkills", flags))
            {
                if (panel == null)
                {
                    s.Pos = ImGui.GetWindowPos();
                }

                // only shows the line, nothing is opened or downloaded
                if (update != null && update.Latest.Length > 0)
                {
                    ImGui.TextColored(WhereColor, $"Plugin update {update.Latest} on GitHub");
                }

                if (err.Length > 0)
                {
                    ImGui.TextColored(CopilotCore.Warn, err);
                }

                if (a == null)
                {
                    ImGui.TextDisabled(err.Length > 0 ? "No advice yet." : "Asking Copilot...");
                }
                else if (groups.Count == 0)
                {
                    if (drawn == null)
                    {
                        ImGui.TextDisabled($"Act {a.Act}: your skills match the guide.");
                    }
                }
                else
                {
                    DrawGroups(groups);
                    if (s.ShowLater && a.PrepLater > 0 && drawn == null)
                    {
                        ImGui.TextDisabled($"{a.PrepLater} more once you level up.");
                    }
                }
            }

            ImGui.End();
        }

        private static void DrawGroups(List<(string Title, List<SkillLine> Lines)> groups)
        {
            ImGui.PushTextWrapPos(0f);
            for (var i = 0; i < groups.Count; i++)
            {
                if (i > 0)
                {
                    ImGui.Spacing();
                }

                ImGui.TextColored(Head, groups[i].Title);
                foreach (var l in groups[i].Lines)
                {
                    ImGui.Bullet();
                    ImGui.SameLine();
                    ImGui.TextWrapped(l.Text);
                    if (l.Where == null && l.Note == null)
                    {
                        continue;
                    }

                    ImGui.Indent();
                    if (l.Where != null)
                    {
                        ImGui.TextColored(WhereColor, l.Note != null ? $"{l.Where}. {l.Note}" : l.Where);
                    }
                    else
                    {
                        ImGui.TextDisabled(l.Note);
                    }

                    ImGui.Unindent();
                }
            }

            ImGui.PopTextWrapPos();
        }
    }
}
