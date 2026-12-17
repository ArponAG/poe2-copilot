namespace Copilot
{
    using Newtonsoft.Json;

    public sealed class NextNode
    {
        public int Id;
        public string Name = string.Empty;
        public bool Big;
        public string? Attr;
        public int? From;
        [JsonProperty("leads_to_name")]
        public string? LeadsToName;
    }

    public sealed class Goal
    {
        public int Id;
        public string Name = string.Empty;
        public int? Points;
    }

    public sealed class TreePlan
    {
        [JsonProperty("guide_name")]
        public string GuideName = string.Empty;
        public int Act;
        public string Cls = string.Empty;
        public List<NextNode> Next = new();
        public List<int> Mine = new();
        public List<int> Guide = new();
        public int? Start;
        public List<Goal> Goals = new();
        [JsonProperty("plugin_update")]
        public PluginUpdate? PluginUpdate;
    }

    /// <summary>Copilot sends this only when a newer plugin release is out.</summary>
    public sealed class PluginUpdate
    {
        public string Latest = string.Empty;
        public string? Url;
    }

    public sealed class SkillLine
    {
        public string Text = string.Empty;
        public string? Skill;
        public string? Support;
        public string? Where;
        public string? Note;
        [JsonProperty("on_panel")]
        public bool OnPanel;
    }

    public sealed class SlotMark
    {
        public int Slot;
        public string Kind = string.Empty;
        public string? Support;
        public string? Label;
        public string? Where;
    }

    public sealed class SkillMark
    {
        public string Skill = string.Empty;
        public List<SlotMark> Slots = new();
        public List<SlotMark> Fill = new();
        [JsonProperty("level_to")]
        public int? LevelTo;
        [JsonProperty("level_where")]
        public string? LevelWhere;
        [JsonProperty("add_socket")]
        public bool AddSocket;
        [JsonProperty("socket_for")]
        public List<string> SocketFor = new();
        public string? Drop;
    }

    public sealed class SkillGroup
    {
        public string Title = string.Empty;
        public List<SkillLine> Lines = new();
    }

    public sealed class SkillAdvice
    {
        [JsonProperty("guide_name")]
        public string GuideName = string.Empty;
        public int Act;
        public int? Level;
        [JsonProperty("prep_title")]
        public string? PrepTitle;
        [JsonProperty("prep_later")]
        public int PrepLater;
        public List<SkillGroup> Groups = new();
        public List<SkillMark> Marks = new();
        [JsonProperty("plugin_update")]
        public PluginUpdate? PluginUpdate;
    }

    /// <summary>
    ///     Polls one of PoE2 Copilot's read-only endpoints on a background task. Only GET requests to the local helper.
    /// </summary>
    public sealed class CopilotFeed<T> : IDisposable
        where T : class
    {
        private static readonly string Version =
            typeof(CopilotFeed<>).Assembly.GetName().Version is { } v ? $"{v.Major}.{v.Minor}.{v.Build}" : "1.0.0";

        private readonly HttpClient http = NewClient();
        private readonly CancellationTokenSource stop = new();
        private readonly string endpoint;
        private readonly Func<(string Address, string Query, int Seconds, bool Wanted)> getConfig;
        private volatile bool refreshNow = true;

        public CopilotFeed(string endpoint, Func<(string Address, string Query, int Seconds, bool Wanted)> getConfig)
        {
            this.endpoint = endpoint;
            this.getConfig = getConfig;
            Task.Run(this.Loop);
        }

        public T? Data { get; private set; }

        private static HttpClient NewClient()
        {
            // tells Copilot which plugin version asks, so it can say when a newer release is out
            var h = new HttpClient { Timeout = TimeSpan.FromSeconds(4) };
            h.DefaultRequestHeaders.Add("X-Copilot-Plugin", Version);
            return h;
        }

        public string Error { get; private set; } = string.Empty;

        public void RefreshSoon() => this.refreshNow = true;

        public void Dispose()
        {
            this.stop.Cancel();
            this.http.Dispose();
        }

        private static string BaseUrl(string address)
        {
            var a = address.Trim().TrimEnd('/');
            return a.StartsWith("http://", StringComparison.OrdinalIgnoreCase) ||
                   a.StartsWith("https://", StringComparison.OrdinalIgnoreCase) ? a : "http://" + a;
        }

        private async Task Loop()
        {
            var last = DateTime.MinValue;
            while (!this.stop.IsCancellationRequested)
            {
                try
                {
                    await Task.Delay(250, this.stop.Token);
                }
                catch (OperationCanceledException)
                {
                    return;
                }

                var cfg = this.getConfig();

                // only ask while its panel is open, plus one fetch at start
                var due = DateTime.UtcNow - last > TimeSpan.FromSeconds(Math.Max(1, cfg.Seconds));
                if (!this.refreshNow && !(cfg.Wanted && due))
                {
                    continue;
                }

                this.refreshNow = false;
                last = DateTime.UtcNow;
                try
                {
                    var url = $"{BaseUrl(cfg.Address)}{this.endpoint}{cfg.Query}";
                    var json = await this.http.GetStringAsync(url, this.stop.Token);
                    this.Data = JsonConvert.DeserializeObject<T>(json);
                    this.Error = string.Empty;
                }
                catch (OperationCanceledException) when (this.stop.IsCancellationRequested)
                {
                    return;
                }
                catch (HttpRequestException ex) when (ex.StatusCode == System.Net.HttpStatusCode.NotFound)
                {
                    this.Error = $"Copilot is running but doesn't have {this.endpoint} yet. Restart Copilot once.";
                }
                catch (Exception ex)
                {
                    this.Error = ex is HttpRequestException or TaskCanceledException
                        ? $"Can't reach PoE2 Copilot at {cfg.Address}. Is it running?"
                        : $"Copilot answer didn't parse: {ex.Message}";
                }
            }
        }
    }
}
