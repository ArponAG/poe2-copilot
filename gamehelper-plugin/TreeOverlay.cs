namespace Copilot
{
    using System.Numerics;
    using GameHelper.RemoteObjects.States.InGameStateObjects;
    using ImGuiNET;

    /// <summary>
    ///     Draws Copilot's passive tree plan over the in-game passive tree: rings on the next nodes,
    ///     the taken ones in another colour, and a line to each next node.
    /// </summary>
    public sealed class TreeOverlay : IDisposable
    {
        private readonly Func<CopilotSettings> settings;
        private readonly Dictionary<int, (Vector2 Center, float Radius)> spots = new();
        private readonly TreeIndex index = new();
        private readonly CopilotFeed<TreePlan> feed;
        private volatile bool open;
        private bool wasOpen;
        private int nodesSeen;

        public TreeOverlay(Func<CopilotSettings> settings)
        {
            this.settings = settings;
            this.feed = new CopilotFeed<TreePlan>("/api/tree-overlay", () =>
            {
                var s = this.settings();
                return (s.CopilotAddress, $"?count={Math.Clamp(s.Tree.NextCount, 1, 40)}", s.RefreshSeconds, this.open);
            });
        }

        private TreeSettings S => this.settings().Tree;

        public void RefreshSoon() => this.feed.RefreshSoon();

        public void Dispose()
        {
            this.feed.Dispose();
            this.index.Dispose();
        }

        public void DrawSettings()
        {
            var s = this.S;
            ImGui.Checkbox("Show the plan on the passive tree", ref s.Enabled);
            if (!s.Enabled)
            {
                return;
            }

            if (this.feed.Error.Length > 0)
            {
                ImGui.TextColored(CopilotCore.Warn, this.feed.Error);
            }
            else if (this.feed.Data is { } plan)
            {
                ImGui.TextDisabled($"{plan.GuideName}, act {plan.Act}. {plan.Mine.Count} taken, {plan.Guide.Count} in the guide's tree.");
            }

            if (this.index.Status.Length > 0)
            {
                ImGui.TextDisabled(this.index.Status);
            }
            else if (this.nodesSeen == 0)
            {
                ImGui.TextDisabled("Open the passive tree in game to check that node spots can be read.");
            }

            ImGui.SetNextItemWidth(120);
            if (ImGui.SliderInt("Next nodes to show", ref s.NextCount, 1, 20))
            {
                this.feed.RefreshSoon();
            }

            ImGui.Checkbox("Mark nodes you already took", ref s.ShowTaken);
            ImGui.Checkbox("Draw the path to the next nodes", ref s.ShowPath);
            ImGui.Checkbox("Mark the rest of the guide's tree", ref s.ShowRestOfGuide);

            var mode = (int)s.List;
            ImGui.SetNextItemWidth(200);
            if (ImGui.Combo("Name list", ref mode, "When spots can't be read\0Always\0Never\0"))
            {
                s.List = (ListMode)mode;
            }

            ImGui.ColorEdit4("Next nodes", ref s.NextColor, ImGuiColorEditFlags.NoInputs);
            ImGui.SameLine();
            ImGui.ColorEdit4("Taken", ref s.TakenColor, ImGuiColorEditFlags.NoInputs);
            ImGui.SameLine();
            ImGui.ColorEdit4("Path", ref s.PathColor, ImGuiColorEditFlags.NoInputs);
            ImGui.SameLine();
            ImGui.ColorEdit4("Rest of guide", ref s.GuideColor, ImGuiColorEditFlags.NoInputs);
        }

        public void Draw(ImportantUiElements? ui)
        {
            this.open = this.S.Enabled && ui != null && ui.IsPassiveSkillTreeOpen;
            if (this.open && !this.wasOpen)
            {
                this.feed.RefreshSoon(); // fresh plan each time the tree opens
            }

            if (!this.open && this.wasOpen)
            {
                this.index.Reset(); // GameHelper drops its tree cache when the tree closes
            }

            this.wasOpen = this.open;
            if (!this.open || ui == null)
            {
                return;
            }

            var plan = this.feed.Data;
            this.ReadSpots(ui, plan);
            var matched = plan != null && this.DrawPlan(plan);
            if (this.S.List == ListMode.Always || (this.S.List == ListMode.Auto && !matched))
            {
                this.DrawList(plan, matched);
            }
        }

        private void ReadSpots(ImportantUiElements ui, TreePlan? plan)
        {
            this.spots.Clear();

            // GameHelper's own list, if a future update fixes it
            foreach (var n in ui.SkillTreeNodesUiElements.ToArray())
            {
                if (n.SkillGraphId == 0)
                {
                    continue;
                }

                // the game keeps the graph id as a short, ids over 32767 come out negative
                var id = n.SkillGraphId & 0xFFFF;
                var size = n.Size;
                var radius = Math.Max(size.X, size.Y) / 2f;
                this.spots[id] = (n.Position + (size / 2f), radius < 4f ? 10f : radius);
            }

            if (this.spots.Count == 0)
            {
                this.index.Update(ui);
                if (plan != null && this.index.Count > 0)
                {
                    // only the nodes the plan needs, re-read each frame
                    foreach (var id in plan.Mine.Concat(plan.Guide).Concat(plan.Next.SelectMany(n => n.From is int f ? new[] { n.Id, f } : new[] { n.Id })))
                    {
                        if (!this.spots.ContainsKey(id) && this.index.TryGetSpot(id, out var c, out var r))
                        {
                            this.spots[id] = (c, r);
                        }
                    }
                }
            }

            var seen = Math.Max(this.spots.Count == 0 ? 0 : ui.SkillTreeNodesUiElements.Count, this.index.Count);
            if (seen > 0)
            {
                this.nodesSeen = seen;
            }
        }

        /// <summary>Returns false when none of the plan's nodes could be placed on screen.</summary>
        private bool DrawPlan(TreePlan plan)
        {
            if (this.spots.Count == 0)
            {
                return false;
            }

            var s = this.S;
            var draw = ImGui.GetBackgroundDrawList();
            var next = ImGui.ColorConvertFloat4ToU32(s.NextColor);
            var taken = ImGui.ColorConvertFloat4ToU32(s.TakenColor);
            var path = ImGui.ColorConvertFloat4ToU32(s.PathColor);
            var guide = ImGui.ColorConvertFloat4ToU32(s.GuideColor);
            var placed = 0;

            if (s.ShowRestOfGuide)
            {
                var skip = new HashSet<int>(plan.Mine);
                skip.UnionWith(plan.Next.Select(x => x.Id));
                foreach (var id in plan.Guide)
                {
                    if (!skip.Contains(id) && this.spots.TryGetValue(id, out var p))
                    {
                        draw.AddCircle(p.Center, p.Radius + 2f, guide, 0, 2f);
                        placed++;
                    }
                }
            }

            if (s.ShowTaken)
            {
                foreach (var id in plan.Mine)
                {
                    if (this.spots.TryGetValue(id, out var p))
                    {
                        draw.AddCircle(p.Center, p.Radius + 2f, taken, 0, 2f);
                        placed++;
                    }
                }
            }

            if (s.ShowPath)
            {
                foreach (var n in plan.Next)
                {
                    if (n.From is int from && this.spots.TryGetValue(from, out var a) && this.spots.TryGetValue(n.Id, out var b))
                    {
                        draw.AddLine(a.Center, b.Center, path, 4f);
                    }
                }
            }

            for (var i = 0; i < plan.Next.Count; i++)
            {
                if (!this.spots.TryGetValue(plan.Next[i].Id, out var p))
                {
                    continue;
                }

                placed++;
                draw.AddCircle(p.Center, p.Radius + 4f, next, 0, i == 0 ? 4f : 3f);
                var label = (i + 1).ToString();
                var size = ImGui.CalcTextSize(label);
                var at = p.Center + new Vector2(p.Radius * 0.7f, -p.Radius * 0.7f);
                draw.AddCircleFilled(at, Math.Max(size.X, size.Y) * 0.75f, 0xC0000000);
                draw.AddText(at - (size / 2f), next, label);
            }

            return placed > 0;
        }

        private void DrawList(TreePlan? plan, bool matched)
        {
            var s = this.S;
            ImGui.SetNextWindowPos(s.ListPos, ImGuiCond.FirstUseEver);
            ImGui.SetNextWindowBgAlpha(0.85f);
            var flags = ImGuiWindowFlags.AlwaysAutoResize | ImGuiWindowFlags.NoCollapse |
                        ImGuiWindowFlags.NoFocusOnAppearing | ImGuiWindowFlags.NoSavedSettings;
            if (ImGui.Begin("Copilot tree###CopilotTreeList", flags))
            {
                s.ListPos = ImGui.GetWindowPos();
                var err = this.feed.Error;
                if (err.Length > 0)
                {
                    ImGui.TextColored(CopilotCore.Warn, err);
                }

                if (plan == null)
                {
                    ImGui.TextDisabled(err.Length > 0 ? "No plan yet." : "Asking Copilot...");
                }
                else if (plan.Next.Count == 0)
                {
                    ImGui.TextDisabled($"Act {plan.Act}: nothing left to take in the guide's tree.");
                }
                else
                {
                    ImGui.TextDisabled($"Next points, act {plan.Act}");
                    for (var i = 0; i < plan.Next.Count; i++)
                    {
                        var n = plan.Next[i];
                        var name = n.Attr != null ? $"{n.Name} ({n.Attr})" : n.Name;
                        if (n.Big)
                        {
                            ImGui.TextColored(s.NextColor, $"{i + 1}. {name}");
                        }
                        else
                        {
                            ImGui.Text($"{i + 1}. {name}");
                        }
                    }

                    foreach (var g in plan.Goals)
                    {
                        ImGui.TextDisabled(g.Points is int p ? $"{g.Name} in {p} points" : g.Name);
                    }
                }

                if (!matched && this.spots.Count == 0)
                {
                    ImGui.TextDisabled(this.index.Status.Length > 0 ? this.index.Status : "Looking for the tree's nodes...");
                }
            }

            ImGui.End();
        }
    }
}
