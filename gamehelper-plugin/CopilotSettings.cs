namespace Copilot
{
    using System.Numerics;
    using ClickableTransparentOverlay.Win32;
    using GameHelper.Plugin;
    using Newtonsoft.Json;
    using Newtonsoft.Json.Linq;

    public sealed class CopilotSettings : IPSettings
    {
        public string CopilotAddress = "localhost:8765";
        public int RefreshSeconds = 5;

        public TreeSettings Tree = new();
        public SkillsSettings Skills = new();

        /// <summary>Reads settings.txt, and the old Copilot Tree plugin's flat settings into the tree section.</summary>
        public static CopilotSettings Load(string json)
        {
            var o = JObject.Parse(json);
            if (o["Tree"] != null)
            {
                return o.ToObject<CopilotSettings>() ?? new();
            }

            var s = new CopilotSettings { Tree = o.ToObject<TreeSettings>() ?? new() };
            s.CopilotAddress = (string?)o["CopilotAddress"] ?? s.CopilotAddress;
            s.RefreshSeconds = (int?)o["RefreshSeconds"] ?? s.RefreshSeconds;
            return s;
        }

        public string Save() => JsonConvert.SerializeObject(this, Formatting.Indented);
    }

    public sealed class TreeSettings
    {
        public bool Enabled = true;
        public int NextCount = 5;

        public bool ShowTaken = true;
        public bool ShowPath = true;
        public bool ShowRestOfGuide = false;

        // list of the next nodes by name. "Auto" shows it only when the node spots can't be read
        public ListMode List = ListMode.Auto;
        public Vector2 ListPos = new(20, 120);

        public Vector4 NextColor = new(1f, 0.78f, 0.25f, 1f);
        public Vector4 TakenColor = new(0.40f, 0.85f, 0.45f, 0.8f);
        public Vector4 PathColor = new(1f, 0.78f, 0.25f, 0.6f);
        public Vector4 GuideColor = new(0.55f, 0.70f, 1f, 0.5f);
    }

    public sealed class SkillsSettings
    {
        public bool Enabled = true;

        // rings and tags on the game's skills panel (G)
        public bool DrawOnPanel = true;

        // next to the panel, a short list of what can't be drawn on it (currency, items to find)
        public bool ShowRest = true;

        // shows the whole advice as a list any time
        public VK ToggleKey = VK.F6;

        public bool ShowLater = true;
        public Vector2 Pos = new(20, 300);
        public float Width = 420f;

        public Vector4 FixColor = new(0.95f, 0.30f, 0.30f, 1f);
        public Vector4 UpgradeColor = new(1f, 0.70f, 0.20f, 1f);
        public Vector4 FillColor = new(0.40f, 0.80f, 1f, 1f);
    }

    public enum ListMode
    {
        Auto,
        Always,
        Never,
    }
}
