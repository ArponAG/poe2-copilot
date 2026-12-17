namespace Copilot
{
    using System.Numerics;
    using GameHelper;
    using GameHelper.Plugin;
    using GameHelper.RemoteEnums;
    using ImGuiNET;

    /// <summary>
    ///     PoE2 Copilot in game: the passive tree plan on the tree, and skill advice next to the skills panel.
    ///     Read-only: it reads GameHelper's view of the game and Copilot's local endpoints, and never sends
    ///     anything to the game.
    /// </summary>
    public sealed class CopilotCore : PCore<CopilotSettings>
    {
        public static readonly Vector4 Warn = new(0.93f, 0.6f, 0.3f, 1f);

        private TreeOverlay? tree;
        private SkillsAdvice? skills;

        private string SettingsPath => Path.Join(this.DllDirectory, "config", "settings.txt");

        public override string GetDescription() =>
            "PoE2 Copilot in game: the passive tree plan on the tree, and skill advice next to the skills panel. Read-only.";

        public override void OnEnable(bool isGameOpened)
        {
            if (File.Exists(this.SettingsPath))
            {
                try
                {
                    this.Settings = CopilotSettings.Load(File.ReadAllText(this.SettingsPath));
                }
                catch (Exception ex)
                {
                    Console.WriteLine($"[Copilot] Couldn't read settings, using defaults: {ex.Message}");
                    this.Settings = new();
                }
            }

            this.tree = new TreeOverlay(() => this.Settings);
            this.skills = new SkillsAdvice(() => this.Settings);
        }

        public override void OnDisable()
        {
            this.tree?.Dispose();
            this.tree = null;
            this.skills?.Dispose();
            this.skills = null;
        }

        public override void SaveSettings()
        {
            Directory.CreateDirectory(Path.GetDirectoryName(this.SettingsPath)!);
            File.WriteAllText(this.SettingsPath, this.Settings.Save());
        }

        public override void DrawSettings()
        {
            ImGui.SetNextItemWidth(200);
            var changed = ImGui.InputText("Copilot address", ref this.Settings.CopilotAddress, 200, ImGuiInputTextFlags.EnterReturnsTrue);
            ImGui.SameLine();
            if (ImGui.SmallButton("Refresh") || changed)
            {
                this.tree?.RefreshSoon();
                this.skills?.RefreshSoon();
            }

            ImGui.SetNextItemWidth(120);
            ImGui.SliderInt("Ask Copilot every (seconds)", ref this.Settings.RefreshSeconds, 2, 30);

            if (ImGui.CollapsingHeader("Passive tree", ImGuiTreeNodeFlags.DefaultOpen))
            {
                this.tree?.DrawSettings();
            }

            if (ImGui.CollapsingHeader("Skills", ImGuiTreeNodeFlags.DefaultOpen))
            {
                this.skills?.DrawSettings();
            }
        }

        public override void DrawUI()
        {
            var ui = Core.States.GameCurrentState == GameStateTypes.InGameState
                ? Core.States.InGameStateObject.GameUi
                : null;
            this.tree?.Draw(ui);
            this.skills?.Draw(ui);
        }
    }
}
