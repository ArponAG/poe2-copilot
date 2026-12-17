namespace Copilot
{
    using System.Numerics;
    using System.Reflection;
    using System.Runtime.InteropServices;
    using GameHelper;
    using GameHelper.RemoteObjects.States.InGameStateObjects;
    using GameHelper.RemoteObjects.UiElement;

    /// <summary>
    ///     Finds the passive tree's node UI elements and their graph ids. GameHelper's own node list stays empty
    ///     since patch 0.5.x because its SkillInfo offset is stale, so this reads the id itself. Read-only.
    /// </summary>
    public sealed class TreeIndex : IDisposable
    {
        // (node element -> skill info ptr, skill info -> passive row ptr, row -> graph id). First one is from patch 0.5.5,
        // second is GameHelper's old layout, in case a GameHelper or game update puts it back.
        private static readonly (int Info, int Row, int Id)[] Layouts = { (0x2C8, 0x0, 0x30), (0x2A0, 0x8, 0x30) };

        private const BindingFlags Any = BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public;
        private static readonly FieldInfo? ContainerField = typeof(ImportantUiElements).GetField("passiveskilltreenodes", Any);
        private static readonly FieldInfo? TreeCacheField = typeof(ImportantUiElements).GetField("passiveSkillTreeCache", Any);
        private static readonly FieldInfo? ChildrenField = typeof(UiElementBase).GetField("childrenAddresses", Any);

        private readonly object gate = new();
        private readonly object handleGate = new();
        private Dictionary<int, UiElementBase> nodes = new();
        private IntPtr builtFor;
        private Task? building;
        private DateTime nextTry;
        private IntPtr handle;
        private uint handlePid;

        public string Status { get; private set; } = string.Empty;

        public int Count => this.nodes.Count;

        public void Dispose()
        {
            this.Reset();
            lock (this.handleGate)
            {
                this.CloseHandle();
            }
        }

        /// <summary>Drops the index (the tree closed, GameHelper clears its tree cache then).</summary>
        public void Reset()
        {
            lock (this.gate)
            {
                this.nodes = new();
                this.builtFor = IntPtr.Zero;
            }
        }

        /// <summary>Call every frame while the tree is open. Starts a background build when needed.</summary>
        public void Update(ImportantUiElements ui)
        {
            if (ContainerField?.GetValue(ui) is not UiElementBase container || container.Address == IntPtr.Zero)
            {
                this.Status = "Can't find the passive tree in GameHelper.";
                return;
            }

            if (this.building != null || (this.builtFor == container.Address && this.nodes.Count > 0) || DateTime.UtcNow < this.nextTry)
            {
                return;
            }

            var cache = TreeCacheField?.GetValue(ui);
            if (cache == null || ChildrenField?.GetValue(container) is not IntPtr[] groups)
            {
                this.Status = "GameHelper changed, can't read the tree's nodes.";
                return;
            }

            var addr = container.Address;
            this.nextTry = DateTime.UtcNow.AddSeconds(3);
            this.building = Task.Run(() =>
            {
                try
                {
                    this.Build(addr, (IntPtr[])groups.Clone(), cache);
                }
                catch (Exception ex)
                {
                    this.Status = $"Reading the tree failed: {ex.Message}";
                }
                finally
                {
                    this.building = null;
                }
            });
        }

        /// <summary>Centre and radius on screen. Re-reads the node so pan and zoom stay current.</summary>
        public bool TryGetSpot(int id, out Vector2 center, out float radius)
        {
            center = default;
            radius = 0;
            UiElementBase? el;
            lock (this.gate)
            {
                if (!this.nodes.TryGetValue(id, out el))
                {
                    return false;
                }
            }

            el.Address = el.Address; // forceUpdate element, this re-reads it
            var size = el.Size;
            center = el.Position + (size / 2f);
            radius = Math.Max(size.X, size.Y) / 2f;
            if (radius < 4f)
            {
                radius = 10f;
            }

            return true;
        }

        private static UiElementBase NewElement(IntPtr address, object cache) =>
            (UiElementBase)Activator.CreateInstance(typeof(UiElementBase), Any, null, new[] { (object)address, cache }, null)!;

        private void Build(IntPtr containerAddr, IntPtr[] groups, object cache)
        {
            // leaves of every child group are the node frames
            var leaves = new List<UiElementBase>();
            void Walk(UiElementBase e, int depth)
            {
                if (e.TotalChildrens == 0)
                {
                    leaves.Add(e);
                    return;
                }

                for (var i = 0; i < e.TotalChildrens && depth < 6; i++)
                {
                    if (e[i] is { } c)
                    {
                        Walk(c, depth + 1);
                    }
                }
            }

            foreach (var g in groups)
            {
                Walk(NewElement(g, cache), 0);
            }

            var best = new Dictionary<int, UiElementBase>();
            var bestLayout = -1;
            for (var l = 0; l < Layouts.Length; l++)
            {
                var found = new Dictionary<int, UiElementBase>();
                foreach (var leaf in leaves)
                {
                    var id = this.ReadId(leaf.Address, Layouts[l]);
                    if (id > 0)
                    {
                        found.TryAdd(id, leaf);
                    }
                }

                if (found.Count > best.Count)
                {
                    best = found;
                    bestLayout = l;
                }
            }

            // the real tree has thousands of nodes, a wrong offset gives a handful of junk values
            if (best.Count < 200)
            {
                this.Status = $"Found {leaves.Count} tree elements but couldn't read node ids (offsets out of date?).";
                return;
            }

            lock (this.gate)
            {
                this.nodes = best;
                this.builtFor = containerAddr;
            }

            this.Status = $"Found {best.Count} nodes on the tree (layout {bestLayout + 1}).";
        }

        private int ReadId(IntPtr element, (int Info, int Row, int Id) layout)
        {
            var info = this.ReadPtr(element + layout.Info);
            var row = info == IntPtr.Zero ? IntPtr.Zero : this.ReadPtr(info + layout.Row);
            if (row == IntPtr.Zero)
            {
                return 0;
            }

            var buf = new byte[2];
            return this.Read(row + layout.Id, buf) ? BitConverter.ToUInt16(buf, 0) : 0;
        }

        private IntPtr ReadPtr(IntPtr address)
        {
            var buf = new byte[8];
            if (!this.Read(address, buf))
            {
                return IntPtr.Zero;
            }

            var v = BitConverter.ToInt64(buf, 0);
            return v is > 0x10000 and < 0x7FFFFFFFFFFF ? (IntPtr)v : IntPtr.Zero;
        }

        private bool Read(IntPtr address, byte[] buf)
        {
            var pid = Core.Process.Pid;
            if (pid == 0)
            {
                return false;
            }

            IntPtr h;
            lock (this.handleGate)
            {
                if (this.handle == IntPtr.Zero || this.handlePid != pid)
                {
                    this.CloseHandle();
                    this.handle = OpenProcess(ProcessVmRead, false, pid);
                    this.handlePid = pid;
                }

                h = this.handle;
            }

            return h != IntPtr.Zero && ReadProcessMemory(h, address, buf, buf.Length, out var read) && read == buf.Length;
        }

        private void CloseHandle()
        {
            if (this.handle != IntPtr.Zero)
            {
                CloseHandleNative(this.handle);
                this.handle = IntPtr.Zero;
            }
        }

        private const uint ProcessVmRead = 0x0010; // read only, nothing else

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern IntPtr OpenProcess(uint access, bool inherit, uint pid);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool ReadProcessMemory(IntPtr process, IntPtr address, byte[] buffer, nint size, out nint read);

        [DllImport("kernel32.dll", EntryPoint = "CloseHandle")]
        private static extern bool CloseHandleNative(IntPtr handle);
    }
}
