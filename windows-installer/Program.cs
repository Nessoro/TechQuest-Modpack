using System.Diagnostics;
using System.Globalization;
using System.Text.RegularExpressions;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace TechQuestInstaller;

internal static class Program
{
    [STAThread]
    private static void Main(string[] args)
    {
        if (args.Contains("--self-test", StringComparer.OrdinalIgnoreCase))
        {
            Environment.ExitCode = InstallerForm.VerifyEmbeddedPacks();
            return;
        }
        ApplicationConfiguration.Initialize();
        Application.Run(new InstallerForm());
    }
}

internal sealed class InstallerForm : Form
{
    private const string NeoForgeVersion = "21.1.264";
    private const string PackVersion = "0.3.3.22";
    private static readonly HttpClient Client = new() { Timeout = TimeSpan.FromMinutes(5) };

    private readonly TextBox location = new() { Width = 540 };
    private readonly Button browse = new() { Text = "Обзор…", Width = 110 };
    private readonly Button install = new() { Text = "1. Установить / обновить", Width = 205, Height = 45 };
    private readonly Button neoforge = new() { Text = "2. Установить NeoForge", Width = 205, Height = 45 };
    private readonly Button openFolder = new() { Text = "Открыть папку", Width = 150, Height = 37 };
    private readonly Button help = new() { Text = "Инструкция", Width = 130, Height = 37 };
    private readonly Button importDragonRise = new() { Text = "3. Добавить DragonRise", Width = 205, Height = 37 };
    private readonly Button cancel = new() { Text = "Отмена", Width = 100, Height = 37, Enabled = false };
    private readonly ProgressBar progress = new() { Width = 695, Height = 19 };
    private readonly Label status = new() { Text = "Готово к установке. Minecraft Launcher и Java 21 устанавливаются отдельно.", AutoSize = false, Width = 710, Height = 45 };
    private CancellationTokenSource? cancellation;
    private readonly string baseDir = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "TechQuest");
    private string? installedGameDir;

    internal InstallerForm()
    {
        Text = "TechQuest " + PackVersion + " — установщик Minecraft 1.21.1";
        Width = 800;
        Height = 680;
        MinimumSize = new Size(760, 660);
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = Color.FromArgb(15, 22, 34);
        ForeColor = Color.WhiteSmoke;
        Font = new Font("Segoe UI", 10F);
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;

        var title = new Label { Text = "TECHQUEST  ·  INSTALLER", Left = 30, Top = 26,
            Width = 715, Height = 43, ForeColor = Color.FromArgb(172, 236, 125),
            Font = new Font("Segoe UI", 21F, FontStyle.Bold) };
        var subtitle = new Label { Text = "Minecraft Java 1.21.1  •  NeoForge " + NeoForgeVersion +
            "  •  BuildCraft + IndustrialCraft", Left = 32, Top = 78, Width = 710, Height = 30,
            ForeColor = Color.FromArgb(175, 194, 212) };
        var heading = new Label { Text = "TechQuest " + PackVersion + " — приключения, физика и оптимизация", Left = 32, Top = 126,
            Width = 700, Height = 30, Font = new Font("Segoe UI", 12F, FontStyle.Bold) };
        var liteDesc = new Label { Text = "Сохранены все игровые моды. Ускорение: Sodium, ImmediatelyFast, More Culling,",
            Left = 36, Top = 168, Width = 706, Height = 30, ForeColor = Color.FromArgb(153, 172, 193) };
        var moreDesc = new Label { Text = "BadOptimizations, Dynamic FPS, FerriteCore и ModernFix. Без Iris и шейдеров.",
            Left = 36, Top = 197, Width = 706, Height = 30, ForeColor = Color.FromArgb(153, 172, 193) };
        var pathHeading = new Label { Text = "Папка TechQuest (новая или существующая)", Left = 32, Top = 280,
            Width = 690, Height = 26, Font = new Font("Segoe UI", 11F, FontStyle.Bold) };
        location.Location = new Point(32, 311);
        browse.Location = new Point(596, 309);
        browse.Click += (_, _) =>
        {
            using var dialog = new FolderBrowserDialog {
                Description = "Выберите папку существующего TechQuest или создайте одну новую",
                SelectedPath = Directory.Exists(location.Text) ? location.Text : baseDir,
                ShowNewFolderButton = true
            };
            if (dialog.ShowDialog(this) == DialogResult.OK)
                location.Text = dialog.SelectedPath;
        };

        var safety = new Label {
            Text = "Единый набор игровых модов для любого ПК и общего сервера.\n" +
                   "Моды скачиваются по HTTPS с проверкой SHA-512 / SHA-1.",
            Left = 32, Top = 354, Width = 710, Height = 54,
            ForeColor = Color.FromArgb(175, 194, 212)
        };

        install.Location = new Point(32, 421);
        neoforge.Location = new Point(246, 421);
        importDragonRise.Location = new Point(460, 421);
        openFolder.Location = new Point(32, 488);
        help.Location = new Point(190, 488);
        cancel.Location = new Point(330, 488);
        importDragonRise.Location = new Point(462, 488);
        progress.Location = new Point(32, 535);
        status.Location = new Point(32, 557);
        install.BackColor = Color.FromArgb(168, 227, 117);
        install.ForeColor = Color.FromArgb(18, 33, 18);
        neoforge.BackColor = Color.FromArgb(41, 56, 79);
        neoforge.ForeColor = Color.White;
        foreach (var button in new[] { install, neoforge, openFolder, browse, cancel, help, importDragonRise })
        {
            button.FlatStyle = FlatStyle.Flat;
            button.FlatAppearance.BorderSize = 0;
        }

        install.Click += async (_, _) => await InstallAsync();
        neoforge.Click += async (_, _) => await NeoForgeAsync();
        openFolder.Click += (_, _) => {
            var path = installedGameDir ?? location.Text;
            if (Directory.Exists(path))
                Process.Start(new ProcessStartInfo(path) { UseShellExecute = true });
        };
        cancel.Click += (_, _) => cancellation?.Cancel();
        help.Click += (_, _) => ShowInstructions();
        importDragonRise.Click += (_, _) => ImportDragonRise();
        Controls.AddRange(new Control[] {
            title, subtitle, heading, liteDesc, moreDesc, pathHeading, location,
            browse, safety, install, neoforge, openFolder, help, cancel, importDragonRise, progress, status
        });
        location.Text = Path.Combine(baseDir, "TechQuest");
    }

    private void SetBusy(bool busy, bool cancellable)
    {
        install.Enabled = !busy;
        neoforge.Enabled = !busy;
        importDragonRise.Enabled = !busy;
        browse.Enabled = !busy;
        location.ReadOnly = busy;
        cancel.Enabled = busy && cancellable;
        UseWaitCursor = busy;
    }

    private void ShowInstructions()
    {
        MessageBox.Show(this,
            "1. Выберите одну папку TechQuest и нажмите «Установить / обновить»; Python не нужен.\n" +
            "2. При обновлении существующего TechQuest сохранения и настройки остаются;\n" +
            "   предыдущие JAR сохраняются в .techquest-previous-mods (одна копия).\n" +
            "   Оригинальный DragonRise 1.5.1 сохраняется после проверки SHA-256; другие сторонние JAR не переносятся.\n" +
            "3. Установите Java 21, если её нет на компьютере.\n" +
            "3. Нажмите «Установить NeoForge», в его окне выберите Install client.\n" +
            "4. Откройте официальный Minecraft Launcher → Установки → NeoForge 21.1.264 → Изменить.\n" +
            "5. В «Папка игры / Game Directory» укажите выбранный здесь путь.\n" +
            "6. Запускайте профиль NeoForge, НЕ обычную ванильную Minecraft 1.21.1.\n" +
            "7. DragonRise (необязательно): скачайте официальный JAR 1.5.1 и нажмите «3. Добавить DragonRise».\n" +
            "   Проверьте самолёты на новом мире; серверу нужен тот же JAR.\n" +
            "Оптимизированный профиль: графика Fast, 16 чанков (сервер — 14), без шейдеров,\n" +
            "6 ГБ RAM при наличии 16 ГБ системной памяти.\n\n" +
            "В игре: Xaero Minimap/World Map, здоровье мобов Health Indicator TXF (HP цифрами),\n" +
            "книга «Путеводитель TechQuest» через Patchouli (в творческом режиме).\n" +
            "В режиме выживания руководство выдаётся при первом входе в мир.\n" +
            "Project MMO: большой список навыков скрыт; Left Alt — показать/скрыть.\n\n" +
            "Сервер общий; все игровые механики сохранены. Тестируйте новый мир.",
            "Как запустить TechQuest", MessageBoxButtons.OK, MessageBoxIcon.Information);
    }

    private static Stream GetEmbeddedPack()
    {
        const string name = "TechQuest.Optimized.mrpack";
        return Assembly.GetExecutingAssembly().GetManifestResourceStream(name)
            ?? throw new InvalidDataException("Сборка " + name + " не встроена в установщик.");
    }

    internal static int VerifyEmbeddedPacks()
    {
        try
        {
            using var versionPack = GetEmbeddedPack();
            using (var versionArchive = new ZipArchive(versionPack, ZipArchiveMode.Read))
            {
                var indexEntry = versionArchive.GetEntry("modrinth.index.json");
                if (indexEntry is null) return 31;
                using var versionStream = indexEntry.Open();
                using var versionDocument = JsonDocument.Parse(versionStream);
                if (versionDocument.RootElement.GetProperty("versionId").GetString() != PackVersion) return 32;
            }
            using var resource = GetEmbeddedPack();
            var mods = LoadManifest(resource);
            var fileNames = mods.Select(x => x.Name.ToLowerInvariant()).ToArray();
            string[] core = { "industrial-craft-2-nostalgia", "buildcraft", "create-", "mekanism", "incoming-3.10.4" };
            string[] optimization = { "sodium-", "immediatelyfast", "moreculling", "badoptimizations", "dynamic-fps" };
            if (core.Any(id => !fileNames.Any(n => n.Contains(id)))) return 2;
            if (optimization.Any(id => !fileNames.Any(n => n.Contains(id)))) return 3;
            if (fileNames.Any(n => n.StartsWith("iris-"))) return 4;
            var normalized = fileNames.Select(n =>
                n.Replace("-", "").Replace("_", "").Replace(" ", "")).ToArray();
            if (!normalized.Any(n => n.Contains("xaero") && n.Contains("minimap")) ||
                !normalized.Any(n => n.Contains("xaero") && n.Contains("worldmap")) ||
                !normalized.Any(n => n.Contains("healthindicator")) ||
                !normalized.Any(n => n.Contains("patchouli")))
                return 6;
            using var zipStream = GetEmbeddedPack();
            using var archive = new ZipArchive(zipStream, ZipArchiveMode.Read);
            if (archive.GetEntry("overrides/patchouli_books/techquest_guide/book.json") is null ||
                archive.GetEntry("overrides/config/openloader/packs/techquest_starter_guide.zip") is null ||
                archive.GetEntry("overrides/config/openloader/packs/techquest_micropatch_033.zip") is null ||
                archive.GetEntry("overrides/defaultconfigs/modern_industrialization-server.toml") is null ||
                 fileNames.Any(n => n.StartsWith("pmmo-", StringComparison.OrdinalIgnoreCase)) ||
                 archive.GetEntry("overrides/mods/techquest-compat-1.0.0.jar") is null ||
                 archive.GetEntry("overrides/mods/techquest-hybrid-warfare-0.2.9-SNAPSHOT.jar") is null ||
                 archive.GetEntry("overrides/TECHQUEST_HYBRID_SHA256.txt") is null ||
                 archive.Entries.Any(e =>
                     e.FullName.StartsWith("overrides/mods/techquest-rpg-core", StringComparison.OrdinalIgnoreCase) ||
                     e.FullName.StartsWith("overrides/mods/pmmo-", StringComparison.OrdinalIgnoreCase) ||
                     e.FullName.StartsWith("overrides/mods/project-mmo", StringComparison.OrdinalIgnoreCase)))
                return 7;
            string probe = Path.Combine(Path.GetTempPath(), "TechQuest-self-test-" + Guid.NewGuid().ToString("N"));
            try
            {
                InstallGuideOverrides(probe);
                string miDefault = File.ReadAllText(Path.Combine(probe, "defaultconfigs",
                    "modern_industrialization-server.toml"));
                if (!miDefault.Contains("spawnWithGuideBook = true") ||
                    !miDefault.Contains("respawnWithGuideBook = false")) return 27;
                string miWorld = Path.Combine(probe, "saves", "mi-world", "serverconfig");
                Directory.CreateDirectory(miWorld);
                string miPath = Path.Combine(miWorld, "modern_industrialization-server.toml");
                const string miOriginal = "forgeEnergyPerEu = 17\nspawnWithGuideBook = true\nrespawnWithGuideBook = true\n[recipes]\ncompostableToPlantOil = false\n";
                File.WriteAllText(miPath, miOriginal);
                InstallGuideOverrides(probe);
                string miAfter = File.ReadAllText(miPath);
                if (!miAfter.Contains("spawnWithGuideBook = true") ||
                    !miAfter.Contains("respawnWithGuideBook = false") ||
                    !miAfter.Contains("forgeEnergyPerEu = 17") ||
                    !miAfter.Contains("compostableToPlantOil = false")) return 28;
                if (File.ReadAllText(miPath + ".techquest-original.bak") != miOriginal) return 29;
                InstallGuideOverrides(probe);
                if (File.ReadAllText(miPath + ".techquest-original.bak") != miOriginal) return 30;
                string options = File.ReadAllText(Path.Combine(probe, "options.txt"));
                if (!options.Split('\n').Contains("graphicsMode:0") ||
                    !options.Split('\n').Contains("maxFps:60") ||
                    !options.Split('\n').Contains("renderDistance:16")) return 8;
                string bossPreset = File.ReadAllText(Path.Combine(probe, "config", "cataclysm-common.toml"));
                if (!bossPreset.Contains("[mobs.ender_guardian.cap_config]") ||
                    !bossPreset.Contains("range_cap = 256.0")) return 34;
                // Test the EXE's conservative migration on an existing profile.
                string rangeProbe = Path.Combine(probe, "boss-range-upgrade");
                string rangeFolder = Path.Combine(rangeProbe, "config");
                Directory.CreateDirectory(rangeFolder);
                string rangePath = Path.Combine(rangeFolder, "cataclysm-common.toml");
                const string oldRange = "[mobs.ender_golem.cap_config]\nrange_cap = 8.0\ndamage_cap = 333.0\n" +
                                        "[mobs.ender_guardian.cap_config]\nrange_cap = 12.0\n" +
                                        "[mobs.ignis.cap_config]\nrange_cap = 123.0\n";
                File.WriteAllText(rangePath, oldRange);
                MigrateCataclysmBossRangeCaps(rangeProbe);
                string newRange = File.ReadAllText(rangePath);
                if (!newRange.Contains("range_cap = 256.0") ||
                    !newRange.Contains("damage_cap = 333.0") ||
                    !newRange.Contains("range_cap = 123.0")) return 37;
                if (File.ReadAllText(rangePath + ".techquest-before-0334.bak") != oldRange) return 38;
                MigrateCataclysmBossRangeCaps(rangeProbe);
                if (File.ReadAllText(rangePath + ".techquest-before-0334.bak") != oldRange) return 39;
                File.WriteAllText(Path.Combine(probe, "options.txt"), "existing-player-settings");
                InstallGuideOverrides(probe);
                if (File.ReadAllText(Path.Combine(probe, "options.txt")) != "existing-player-settings") return 9;
                if (fileNames.Any(n => n.StartsWith("betterzoom-")))
                {
                    if (!options.Split('\n').Contains("key_key.betterzoom.zoom:key.keyboard.z") ||
                        !options.Split('\n').Contains("key_gui.xaero_enlarge_map:key.keyboard.f9") ||
                        !options.Split('\n').Contains("key_key.sophisticatedbackpacks.toggle_upgrade_1:key.keyboard.f10")) return 12;
                    string zoomConfig = Path.Combine(probe, "config", "betterzoom-client.toml");
                    if (!File.ReadAllText(zoomConfig).Contains("holdToZoom = true")) return 13;
                    File.WriteAllText(zoomConfig, "existing-player-zoom-settings");
                    InstallGuideOverrides(probe);
                    if (File.ReadAllText(zoomConfig) != "existing-player-zoom-settings") return 14;
                }
                if (fileNames.Any(n => n.StartsWith("physics-mod-")))
                {
                    string configDir = Path.Combine(probe, "config", "physicsmod");
                    string clientConfig = Path.Combine(configDir, "physics_client_config.json");
                    string localServerConfig = Path.Combine(configDir, "physics_server_config.json");
                    using var clientJson = JsonDocument.Parse(File.ReadAllText(clientConfig));
                    using var serverJson = JsonDocument.Parse(File.ReadAllText(localServerConfig));
                    if (clientJson.RootElement.GetProperty("maxPhysicsObjects").GetInt32() != 128 ||
                        clientJson.RootElement.GetProperty("blockPhysicsRange").GetDouble() != 16 ||
                        serverJson.RootElement.GetProperty("collapse").GetBoolean()) return 10;
                    File.WriteAllText(clientConfig, "existing-physics-settings");
                    File.WriteAllText(localServerConfig, "existing-collapse-settings");
                    InstallGuideOverrides(probe);
                    if (File.ReadAllText(clientConfig) != "existing-physics-settings" ||
                        File.ReadAllText(localServerConfig) != "existing-collapse-settings") return 11;
                }
                if (fileNames.Any(n => n.StartsWith("healthindicatortxf-")))
                {
                    string[] presets = { "healthindicatortxf.json5", "jade/plugins.json",
                        "explosionoverhaul/explosionoverhaul-client.toml", "incoming-client.toml" };
                    using var hud = JsonDocument.Parse(File.ReadAllText(Path.Combine(probe, "config", presets[0])));
                    if (hud.RootElement.GetProperty("position").GetString() != "TOP_CENTER" ||
                        !hud.RootElement.GetProperty("showHealth").GetBoolean()) return 17;
                    using var jade = JsonDocument.Parse(File.ReadAllText(Path.Combine(probe, "config", presets[1])));
                    if (jade.RootElement.GetProperty("minecraft").GetProperty("entity_health").GetBoolean()) return 18;
                    foreach (string relative in presets)
                        File.WriteAllText(Path.Combine(probe, "config", relative), "existing-player-settings");
                    InstallGuideOverrides(probe);
                    foreach (string relative in presets)
                        if (File.ReadAllText(Path.Combine(probe, "config", relative)) != "existing-player-settings") return 19;
                }
            }
            finally
            {
                if (Directory.Exists(probe)) Directory.Delete(probe, recursive: true);
            }
            // In-place update self-test: only the mods folder swaps, with one
            // recoverable backup and unchanged player-owned files.
            string updateProbe = Path.Combine(probe, "update");
            Directory.CreateDirectory(Path.Combine(updateProbe, "mods"));
            File.WriteAllText(Path.Combine(updateProbe, "TechQuest_НАСТРОЙКА.txt"), "managed");
            File.WriteAllText(Path.Combine(updateProbe, "mods", "old.jar"), "old");
            File.WriteAllText(Path.Combine(updateProbe, "mods", "techquest-rpg-core-0.1.0.jar"), "old-rpg");
            File.WriteAllText(Path.Combine(updateProbe, "mods", "pmmo-legacy.jar"), "old-pmmo");
            Directory.CreateDirectory(Path.Combine(updateProbe, "saves", "world1"));
            File.WriteAllText(Path.Combine(updateProbe, "saves", "world1", "level.dat"), "world");
            const string personalOptions = "key_key.jump:key.keyboard.unknown\nkey_mod.action:key.keyboard.k\nmasterVolume:0.35\ngraphicsMode:1\n";
            File.WriteAllText(Path.Combine(updateProbe, "options.txt"), personalOptions);
            string staged = Path.Combine(updateProbe, ".staged");
            Directory.CreateDirectory(staged);
            File.WriteAllText(Path.Combine(staged, "fresh.jar"), "fresh");
            // Synthetic fixture: exercise the same pinned-copy and rollback path without upstream JAR bytes.
            string activeMods = Path.Combine(updateProbe, "mods");
            string originalDragon = Path.Combine(activeMods, DragonRiseName);
            byte[] dragonFixture = Encoding.UTF8.GetBytes("synthetic DragonRise fixture");
            byte[] sbwFixture = Encoding.UTF8.GetBytes("synthetic Superb Warfare fixture");
            string dragonPin = Convert.ToHexString(SHA256.HashData(dragonFixture));
            string sbwPin = Convert.ToHexString(SHA256.HashData(sbwFixture));
            File.WriteAllBytes(originalDragon, dragonFixture);
            File.WriteAllBytes(Path.Combine(staged, "superbwarfare-fixture.jar"), sbwFixture);
            try
            {
                RetainDragonRise(activeMods, staged, new string('0', 64), sbwPin);
                return 42;
            }
            catch (InvalidDataException) { }
            if (!RetainDragonRise(activeMods, staged, dragonPin, sbwPin)) return 43;
            StageFirstPartyCompatibilityJar(staged);
            ActivateStagedMods(updateProbe, staged, () => { });
            if (!File.Exists(Path.Combine(updateProbe, "mods", "fresh.jar")) ||
                File.Exists(Path.Combine(updateProbe, "mods", "old.jar")) ||
                !File.Exists(Path.Combine(updateProbe, ".techquest-previous-mods", "old.jar")) ||
                !File.Exists(Path.Combine(updateProbe, "mods", "techquest-compat-1.0.0.jar")) ||
                !File.Exists(Path.Combine(updateProbe, "mods", "techquest-hybrid-warfare-0.2.9-SNAPSHOT.jar")) ||
                File.Exists(Path.Combine(updateProbe, "mods", "techquest-rpg-core-0.1.0.jar")) ||
                File.Exists(Path.Combine(updateProbe, "mods", "pmmo-legacy.jar"))) return 20;
            if (File.ReadAllText(Path.Combine(updateProbe, "options.txt")) != personalOptions ||
                File.ReadAllText(Path.Combine(updateProbe, "saves", "world1", "level.dat")) != "world")
                return 21;
            InstallGuideOverrides(updateProbe, applyPlayerDefaults: false);
            if (File.ReadAllText(Path.Combine(updateProbe, "options.txt")) != personalOptions) return 40;
            File.Delete(Path.Combine(updateProbe, "options.txt"));
            InstallGuideOverrides(updateProbe, applyPlayerDefaults: false);
            if (File.Exists(Path.Combine(updateProbe, "options.txt"))) return 41;
            File.WriteAllText(Path.Combine(updateProbe, "options.txt"), personalOptions);
            if (!MatchesOriginalHash(originalDragon, dragonPin)) return 44;
            // Second successful update replaces (not multiplies) the backup.
            Directory.CreateDirectory(staged);
            File.WriteAllText(Path.Combine(staged, "newer.jar"), "newer");
            File.WriteAllBytes(Path.Combine(staged, "superbwarfare-fixture.jar"), sbwFixture);
            if (!RetainDragonRise(activeMods, staged, dragonPin, sbwPin)) return 45;
            StageFirstPartyCompatibilityJar(staged);
            ActivateStagedMods(updateProbe, staged, () => { });
            if (!File.Exists(Path.Combine(updateProbe, "mods", "newer.jar")) ||
                !File.Exists(Path.Combine(updateProbe, ".techquest-previous-mods", "fresh.jar")) ||
                File.Exists(Path.Combine(updateProbe, ".techquest-previous-mods", "old.jar")) ||
                Directory.Exists(Path.Combine(updateProbe, ".techquest-backup-rotation"))) return 28;
            // A failed update must restore BOTH the current mods and prior backup.
            Directory.CreateDirectory(staged);
            File.WriteAllText(Path.Combine(staged, "failed.jar"), "bad");
            File.WriteAllBytes(Path.Combine(staged, "superbwarfare-fixture.jar"), sbwFixture);
            if (!RetainDragonRise(activeMods, staged, dragonPin, sbwPin)) return 46;
            try
            {
                ActivateStagedMods(updateProbe, staged, () => throw new IOException("rollback-test"));
                return 22;
            }
            catch (IOException) { }
            if (!File.Exists(Path.Combine(updateProbe, "mods", "newer.jar")) ||
                File.Exists(Path.Combine(updateProbe, "mods", "failed.jar")) ||
                !File.Exists(Path.Combine(updateProbe, ".techquest-previous-mods", "fresh.jar")) ||
                Directory.Exists(Path.Combine(updateProbe, ".techquest-backup-rotation")) ||
                File.ReadAllText(Path.Combine(updateProbe, "options.txt")) != personalOptions) return 23;
            if (!MatchesOriginalHash(originalDragon, dragonPin) ||
                !MatchesOriginalHash(Path.Combine(updateProbe, ".techquest-previous-mods", DragonRiseName), dragonPin)) return 47;
            // Legacy leftover rotation: preserve it without touching either
            // current mods or previous backup. A subsequent swap must work.
            string interrupted = Path.Combine(updateProbe, ".techquest-backup-rotation");
            string recovered = Path.Combine(updateProbe, ".techquest-recovered-backup");
            Directory.CreateDirectory(interrupted);
            File.WriteAllText(Path.Combine(interrupted, "retained.jar"), "retained");
            PreserveInterruptedRotation(updateProbe);
            if (Directory.Exists(interrupted) ||
                File.ReadAllText(Path.Combine(recovered, "retained.jar")) != "retained" ||
                !File.Exists(Path.Combine(updateProbe, "mods", "newer.jar")) ||
                !File.Exists(Path.Combine(updateProbe, ".techquest-previous-mods", "fresh.jar"))) return 29;
            ActivateStagedMods(updateProbe, staged, () => { });
            if (!File.Exists(Path.Combine(updateProbe, "mods", "failed.jar")) ||
                !File.Exists(Path.Combine(updateProbe, ".techquest-previous-mods", "newer.jar")) ||
                !File.Exists(Path.Combine(recovered, "retained.jar")) ||
                File.ReadAllText(Path.Combine(updateProbe, "saves", "world1", "level.dat")) != "world") return 30;
            // A second orphan must not overwrite the recovered copy.
            Directory.CreateDirectory(interrupted);
            File.WriteAllText(Path.Combine(interrupted, "second.jar"), "second");
            try { PreserveInterruptedRotation(updateProbe); return 31; }
            catch (IOException) { }
            if (!File.Exists(Path.Combine(interrupted, "second.jar")) ||
                !File.Exists(Path.Combine(recovered, "retained.jar"))) return 32;
            // Ambiguous layout: no active mods, never move or discard backups.
            Directory.Move(Path.Combine(updateProbe, "mods"), Path.Combine(updateProbe, "saved-active"));
            try { PreserveInterruptedRotation(updateProbe); return 33; }
            catch (IOException) { }
            if (!File.Exists(Path.Combine(interrupted, "second.jar")) ||
                !File.Exists(Path.Combine(updateProbe, ".techquest-previous-mods", "newer.jar"))) return 34;
            // Caching is only allowed after checking BOTH file size and SHA;
            // stale or tampered JARs are never reused.
            byte[] sample = Encoding.UTF8.GetBytes("verified-existing-jar");
            string cacheTest = Path.Combine(probe, "cache-test.jar");
            File.WriteAllBytes(cacheTest, sample);
            var sampleMod = new ModFile("cache-test.jar",
                new Uri("https://cdn.modrinth.com/data/example.jar"),
                Convert.ToHexString(SHA512.HashData(sample)), null, sample.Length);
            if (!IsVerifiedLocalJar(sampleMod, cacheTest)) return 24;
            string cacheStage = Path.Combine(probe, "cached-stage");
            Directory.CreateDirectory(cacheStage);
            if (!TryReuseVerifiedJar(sampleMod, probe, Path.Combine(probe, "missing-backup"), cacheStage) ||
                !IsVerifiedLocalJar(sampleMod, Path.Combine(cacheStage, sampleMod.Name))) return 26;
            File.Delete(Path.Combine(cacheStage, sampleMod.Name));
            File.WriteAllBytes(cacheTest, Encoding.UTF8.GetBytes("tampered-existing-jar"));
            if (IsVerifiedLocalJar(sampleMod, cacheTest)) return 25;
            if (TryReuseVerifiedJar(sampleMod, probe, Path.Combine(probe, "missing-backup"), cacheStage)) return 27;
            Directory.Delete(cacheStage, recursive: true);
            File.Delete(cacheTest);
            Directory.Delete(updateProbe, recursive: true);
            Directory.Delete(probe, recursive: true);
            return 0;
        }
        catch { return 5; }
    }

    private sealed record ModFile(string Name, Uri Url, string? Sha512, string? Sha1, long Size);

    private static List<ModFile> LoadManifest(Stream packStream)
    {
        using var archive = new ZipArchive(packStream, ZipArchiveMode.Read);
        var entry = archive.GetEntry("modrinth.index.json")
            ?? throw new InvalidDataException("Отсутствует modrinth.index.json");
        using var doc = JsonDocument.Parse(entry.Open());
        var root = doc.RootElement;
        if (root.GetProperty("game").GetString() != "minecraft")
            throw new InvalidDataException("Неподдерживаемый тип пакета.");
        var deps = root.GetProperty("dependencies");
        if (deps.GetProperty("minecraft").GetString() != "1.21.1" ||
            deps.GetProperty("neoforge").GetString() != NeoForgeVersion)
            throw new InvalidDataException("Требуется Minecraft 1.21.1 / NeoForge " + NeoForgeVersion);
        var output = new List<ModFile>();
        var known = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var file in root.GetProperty("files").EnumerateArray())
        {
            if (file.GetProperty("env").TryGetProperty("client", out var side) &&
                side.GetString() == "unsupported")
                continue;
            string path = file.GetProperty("path").GetString() ?? "";
            if (!path.StartsWith("mods/", StringComparison.Ordinal) ||
                path[5..] != Path.GetFileName(path[5..]) ||
                path.Contains('\\') || path.Contains("..", StringComparison.Ordinal) ||
                !path.EndsWith(".jar", StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("Недопустимый путь JAR в пакете: " + path);
            var name = path[5..];
            if (name.StartsWith("techquest-rpg-core", StringComparison.OrdinalIgnoreCase) ||
                name.StartsWith("pmmo-", StringComparison.OrdinalIgnoreCase) ||
                name.StartsWith("project-mmo", StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("Удалённый мод запрещён в micro3: " + name);
            if (!known.Add(name)) throw new InvalidDataException("Повтор файла: " + name);
            var downloads = file.GetProperty("downloads");
            if (downloads.GetArrayLength() < 1 ||
                !Uri.TryCreate(downloads[0].GetString(), UriKind.Absolute, out var url) ||
                url.Scheme != Uri.UriSchemeHttps ||
                (url.Host != "cdn.modrinth.com" &&
                 url.Host != "raw.githubusercontent.com" &&
                 !(url.Host == "maven.ftb.dev" &&
                   (url.AbsolutePath == "/releases/dev/ftb/mods/ftb-library-neoforge/2101.1.39/ftb-library-neoforge-2101.1.39.jar" ||
                    url.AbsolutePath == "/releases/dev/ftb/mods/ftb-ultimine-neoforge/2101.1.15/ftb-ultimine-neoforge-2101.1.15.jar") &&
                   string.IsNullOrEmpty(url.Query) && string.IsNullOrEmpty(url.Fragment)) &&
                 !(url.Host == "mediafilez.forgecdn.net" &&
                   name == "Touhou.Little.Maid-Promaid-1.21.1-neoforge-1.3.4.1.jar" &&
                   url.AbsolutePath == "/files/9341/971/Touhou.Little.Maid-Promaid-1.21.1-neoforge-1.3.4.1.jar" &&
                   string.IsNullOrEmpty(url.Query) && string.IsNullOrEmpty(url.Fragment)) &&
                 !(url.Host == "github.com" &&
                   url.AbsolutePath == "/zentixua/incoming/releases/download/v3.10.4/incoming-3.10.4.jar" &&
                   string.IsNullOrEmpty(url.Query) && string.IsNullOrEmpty(url.Fragment))))
                throw new InvalidDataException("Недоверенный URL мода: " + name);
            var hashes = file.GetProperty("hashes");
            string? sha512 = hashes.TryGetProperty("sha512", out var h512) ? h512.GetString() : null;
            string? sha1 = hashes.TryGetProperty("sha1", out var h1) ? h1.GetString() : null;
            if (url.Host == "mediafilez.forgecdn.net" && (sha512 != "4128f1cc14ed674a89ad510327099521e561350bfe521ac7c319d604111b109198cf9a0463f505ca7f392d55dd5f6cf72c2f1dff23389c03120feee4b8ac01e1" || sha1 != "1e78a83dc97f4aea250d2264a3c4ede641b5ee29"))
                throw new InvalidDataException("Promaid: неверная контрольная сумма");
            if (sha512 is null && sha1 is null)
                throw new InvalidDataException("Нет контрольной суммы для " + name);
            long size = file.TryGetProperty("fileSize", out var sizeValue) ? sizeValue.GetInt64() : 0;
            if (size <= 0 || size > 512L * 1024 * 1024)
                throw new InvalidDataException("Недопустимый размер мода: " + name);
            output.Add(new ModFile(name, url, sha512, sha1, size));
        }
        if (output.Count == 0) throw new InvalidDataException("Моды не найдены.");
        return output;
    }

    private static bool IsVerifiedLocalJar(ModFile file, string path)
    {
        if (!File.Exists(path) || new FileInfo(path).Length != file.Size)
            return false;
        try
        {
            if (file.Sha512 is not null)
            {
                using var sha = SHA512.Create();
                using var stream = File.OpenRead(path);
                if (!sha.ComputeHash(stream).AsSpan().SequenceEqual(Convert.FromHexString(file.Sha512)))
                    return false;
            }
            if (file.Sha1 is not null)
            {
                using var sha = SHA1.Create();
                using var stream = File.OpenRead(path);
                if (!sha.ComputeHash(stream).AsSpan().SequenceEqual(Convert.FromHexString(file.Sha1)))
                    return false;
            }
            return file.Sha512 is not null || file.Sha1 is not null;
        }
        catch (IOException) { return false; }
        catch (UnauthorizedAccessException) { return false; }
    }

    private static bool TryReuseVerifiedJar(ModFile file, string existingMods,
                                             string previousMods, string staging)
    {
        foreach (string folder in new[] { existingMods, previousMods })
        {
            string candidate = Path.Combine(folder, file.Name);
            if (!IsVerifiedLocalJar(file, candidate))
                continue;
            string destination = Path.Combine(staging, file.Name);
            File.Copy(candidate, destination, overwrite: true);
            if (IsVerifiedLocalJar(file, destination))
                return true;
            File.Delete(destination);
        }
        return false;
    }

    private static async Task DownloadCheckedAsync(ModFile file, string destination, CancellationToken token)
    {
        using var response = await Client.GetAsync(file.Url, HttpCompletionOption.ResponseHeadersRead, token);
        response.EnsureSuccessStatusCode();
        await using (var input = await response.Content.ReadAsStreamAsync(token))
        await using (var output = File.Create(destination))
            await input.CopyToAsync(output, token);
        if (!IsVerifiedLocalJar(file, destination))
            throw new InvalidDataException("Размер или SHA не совпадает: " + file.Name);
    }

    // Bound retries for temporary CDN/routing problems; do not alter pinned URLs or hashes.
    private static async Task DownloadWithRetryAsync(ModFile file, string destination, CancellationToken token)
    {
        for (int attempt = 1; attempt <= 3; attempt++)
        {
            token.ThrowIfCancellationRequested();
            try
            {
                await DownloadCheckedAsync(file, destination, token);
                return;
            }
            catch (Exception ex) when (attempt < 3 &&
                  (ex is HttpRequestException || ex is IOException || ex is InvalidDataException))
            {
                if (File.Exists(destination)) File.Delete(destination);
                await Task.Delay(TimeSpan.FromMilliseconds(650 * attempt * attempt), token);
            }
        }
    }

    private static void InstallGuideOverrides(string gameDirectory, bool applyPlayerDefaults = true)
    {
        // The .mrpack is a trusted embedded build artifact. Still restrict every
        // extracted path to a narrow first-party allowlist to avoid ZIP traversal.
        using var stream = GetEmbeddedPack();
        using var zip = new ZipArchive(stream, ZipArchiveMode.Read);
        string safeRoot = Path.GetFullPath(gameDirectory).TrimEnd(Path.DirectorySeparatorChar)
                          + Path.DirectorySeparatorChar;
        foreach (var entry in zip.Entries)
        {
            if (!entry.FullName.StartsWith("overrides/", StringComparison.Ordinal))
                continue;
            string relative = entry.FullName["overrides/".Length..];
            if (relative == "TECHQUEST_DEFAULT_OPTIONS.txt") relative = "options.txt";
            if (relative == "options.txt" && !applyPlayerDefaults)
                continue;
            bool allowed =
                relative.StartsWith("patchouli_books/techquest_guide/", StringComparison.Ordinal) ||
                relative == "config/openloader/packs/techquest_starter_guide.zip" ||
                relative == "config/openloader/packs/techquest_micropatch_033.zip" ||
                relative == "mods/techquest-compat-1.0.0.jar" ||
                relative == "TECHQUEST_INGAME_GUIDE.txt" ||
                relative == "options.txt" ||
                relative == "config/physicsmod/physics_client_config.json" ||
                relative == "config/physicsmod/physics_server_config.json" ||
                relative == "config/betterzoom-client.toml" ||
                
                relative == "config/incoming-client.toml" ||
                relative == "config/cataclysm-common.toml" ||
                relative == "config/inventoryessentials-common.toml" ||
                relative == "config/explosionoverhaul/explosionoverhaul-client.toml" ||
                relative == "config/jade/plugins.json" ||
                relative == "config/healthindicatortxf.json5" ||
                relative == "defaultconfigs/openpartiesandclaims-server.toml" ||
                relative == "defaultconfigs/modern_industrialization-server.toml" ||
                relative == "TECHQUEST_OPTIMIZED.txt" ||
                relative == "TECHQUEST_OPTIONAL_LOCAL_MODS.json";
            if (!allowed || relative.EndsWith("/", StringComparison.Ordinal))
                continue;
            if (relative.Contains("..", StringComparison.Ordinal) ||
                relative.Contains('\\') || Path.IsPathRooted(relative))
                throw new InvalidDataException("Invalid guide override path: " + relative);
            string destination = Path.GetFullPath(Path.Combine(gameDirectory,
                relative.Replace('/', Path.DirectorySeparatorChar)));
            if (!destination.StartsWith(safeRoot, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("Guide override escaped the install folder.");
            Directory.CreateDirectory(Path.GetDirectoryName(destination)!);
            // Protect existing player-created files; install into an empty profile.
            if (File.Exists(destination))
                continue;
            using var source = entry.Open();
            using var output = new FileStream(destination, FileMode.CreateNew, FileAccess.Write, FileShare.None);
            source.CopyTo(output);
        }
        MigrateCataclysmBossRangeCaps(gameDirectory);
        DisableMiRespawnGuideInExistingWorlds(gameDirectory);
    }


    private static void DisableMiRespawnGuideInExistingWorlds(string gameDirectory)
    {
        // Explicit one-key opt-out requested by pack owner. Preserve all world
        // data, recipes and other config keys; back up the original once.
        const string name = "modern_industrialization-server.toml";
        var candidates = new List<string>
        {
            Path.Combine(gameDirectory, "config", name) // legacy MI config location
        };
        string savesRoot = Path.Combine(gameDirectory, "saves");
        if (Directory.Exists(savesRoot))
        {
            foreach (string worldDir in Directory.EnumerateDirectories(savesRoot))
            {
                if ((File.GetAttributes(worldDir) & FileAttributes.ReparsePoint) != 0)
                    continue;
                candidates.Add(Path.Combine(worldDir, "serverconfig", name));
            }
        }
        foreach (string configPath in candidates)
        {
            if (!File.Exists(configPath) ||
                (File.GetAttributes(configPath) & FileAttributes.ReparsePoint) != 0)
                continue;
            byte[] bytes = File.ReadAllBytes(configPath);
            bool hasBom = bytes.Length >= 3 && bytes[0] == 0xEF &&
                          bytes[1] == 0xBB && bytes[2] == 0xBF;
            int offset = hasBom ? 3 : 0;
            string current = new UTF8Encoding(false, true)
                .GetString(bytes, offset, bytes.Length - offset);
            if (current.Contains('\0')) continue;
            string updated = System.Text.RegularExpressions.Regex.Replace(
                current, @"(?m)^([ \t]*respawnWithGuideBook[ \t]*=[ \t]*)true\b",
                m => m.Groups[1].Value + "false",
                System.Text.RegularExpressions.RegexOptions.IgnoreCase);
            if (updated == current)
            {
                if (current.Contains("respawnWithGuideBook", StringComparison.Ordinal))
                    continue; // already false or unknown syntax: do not alter it
                updated = "respawnWithGuideBook = false\n" + current;
            }
            string backup = configPath + ".techquest-original.bak";
            if (File.Exists(backup) &&
                (File.GetAttributes(backup) & FileAttributes.ReparsePoint) != 0)
                throw new IOException("Unsafe MI guide backup path: " + backup);
            if (!File.Exists(backup))
                File.Copy(configPath, backup, overwrite: false);
            string temporary = configPath + ".techquest-" + Guid.NewGuid().ToString("N") + ".tmp";
            byte[] payload = Encoding.UTF8.GetBytes(updated);
            if (hasBom)
                payload = new byte[] { 0xEF, 0xBB, 0xBF }.Concat(payload).ToArray();
            try
            {
                File.WriteAllBytes(temporary, payload);
                File.Move(temporary, configPath, overwrite: true);
            }
            finally
            {
                if (File.Exists(temporary)) File.Delete(temporary);
            }
        }
    }

    private void ImportDragonRise() => ImportOptionalMod(
        "DragonRise: Reforge 1.5.1", "dragonrise_reforge-1.5.1-release.jar",
        "https://www.curseforge.com/minecraft/mc-mods/sbw-drr/files/9208025",
        "superbwarfare", "TECHQUEST_DRAGONRISE_IMPORT.txt");

    private void ImportOptionalMod(string label, string expectedName, string releaseUrl,
        string dependencyPrefix, string receiptName)
    {
        try
        {
            string gameDir = Path.GetFullPath(location.Text);
            string modsDir = Path.Combine(gameDir, "mods");
            if (!IsManagedProfile(gameDir) || !Directory.Exists(modsDir) ||
                !Directory.EnumerateFiles(modsDir, "*.jar").Any())
                throw new InvalidDataException("Сначала установите TechQuest в отдельную папку.");
            if (!Directory.EnumerateFiles(modsDir, "*.jar").Any(f =>
                    Path.GetFileName(f).StartsWith(dependencyPrefix, StringComparison.OrdinalIgnoreCase)))
                throw new InvalidDataException("Не найдена обязательная зависимость: " + dependencyPrefix);
            using var dialog = new OpenFileDialog
            {
                Title = "Выберите официальный " + expectedName + " из CurseForge",
                Filter = "Minecraft NeoForge мод (*.jar)|*.jar",
                Multiselect = false
            };
            if (dialog.ShowDialog(this) != DialogResult.OK)
                return;
            string source = dialog.FileName;
            if (!string.Equals(Path.GetFileName(source), expectedName, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("Ожидается файл " + expectedName);
            var file = new FileInfo(source);
            if (file.Length < 1024 * 1024 || file.Length > 100L * 1024 * 1024)
                throw new InvalidDataException("Размер JAR не соответствует ожидаемым ограничениям.");
            using (var archive = ZipFile.OpenRead(source))
            {
                if (archive.Entries.Count == 0 || archive.Entries.Count > 30000 ||
                    !archive.Entries.Any(e =>
                        e.FullName is "META-INF/neoforge.mods.toml" or "META-INF/mods.toml"))
                    throw new InvalidDataException("Файл не похож на NeoForge мод.");
            }
            string destination = Path.Combine(modsDir, expectedName);
            if (File.Exists(destination))
                throw new IOException(label + " уже установлен. Не перезаписываем существующий мод.");
            string fingerprint;
            using (var stream = File.OpenRead(source))
                fingerprint = Convert.ToHexString(SHA256.HashData(stream));
            File.Copy(source, destination, overwrite: false);
            string receipt = label + " (user imported)\n" +
                "Official source: " + releaseUrl + "\nSHA-256 (local fingerprint, NOT independently verified): " +
                fingerprint + "\nServer: copy the exact same JAR to server/mods.\n";
            File.WriteAllText(Path.Combine(gameDir, receiptName), receipt, Encoding.UTF8);
            MessageBox.Show(this,
                label + " добавлен в этот тестовый профиль.\n" +
                "Для сервера скопируйте тот же JAR в mods.\n" +
                "Проверьте совместимость с Superb Warfare, Incoming и другими дополнениями.\n" +
                "SHA-256 — локальный отпечаток, не доказательство подлинности.",
                label + ": импорт завершён", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }
        catch (Exception ex)
        {
            MessageBox.Show(this, ex.Message,
                label + ": ошибка импорта", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }

    private static bool IsManagedProfile(string target)
    {
        return File.Exists(Path.Combine(target, "TechQuest_НАСТРОЙКА.txt")) ||
               File.Exists(Path.Combine(target, "TECHQUEST_LAUNCHER_README.txt")) ||
               File.Exists(Path.Combine(target, "TECHQUEST_OPTIMIZED.txt"));
    }

    // A legacy interrupted rotation has no journal. Never infer that it is
    // obsolete or delete it. Only park it with consent, when two independent
    // nonempty mod sets still exist. Bound recovery to a single extra directory.
    private static void PreserveInterruptedRotation(string target)
    {
        string current = Path.Combine(target, "mods");
        string previous = Path.Combine(target, ".techquest-previous-mods");
        string rotation = Path.Combine(target, ".techquest-backup-rotation");
        string recovered = Path.Combine(target, ".techquest-recovered-backup");
        if (!Directory.Exists(rotation) && !File.Exists(rotation)) return;
        if (!IsManagedProfile(target) || !Directory.Exists(rotation) ||
            !Directory.Exists(current) || !Directory.EnumerateFileSystemEntries(current).Any() ||
            !Directory.Exists(previous) || !Directory.EnumerateFileSystemEntries(previous).Any())
            throw new IOException("Нельзя автоматически восстановить резервную копию. Сохраните все папки mods и резервных копий; требуется ручная проверка.");
        foreach (string dir in new[] { target, current, previous, rotation })
            if ((File.GetAttributes(dir) & FileAttributes.ReparsePoint) != 0)
                throw new IOException("Автоматическое восстановление через ссылку на каталог запрещено: " + dir);
        if (Directory.Exists(recovered) || File.Exists(recovered))
            throw new IOException("Уже имеется сохранённая резервная копия: " + recovered +
                ". Переместите её в безопасное место перед повторной попыткой. Ничего не удаляйте.");
        Directory.Move(rotation, recovered);
    }

    private const string DragonRiseName = "dragonrise_reforge-1.5.1-release.jar";
    private const string DragonRiseSha256 = "80ef4546d78bd7e0d5733ace4aa32448dc3c899905aaedfa2cf0c706538397f9";
    private const string DragonRiseSbwSha256 = "c06b4da8258adbc7d623c5c8e36ffc642c28831ddf6c9aa9c05c10dd18997490";

    private static bool MatchesOriginalHash(string path, string expected)
    {
        if (!File.Exists(path) || (File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0)
            return false;
        using var input = File.OpenRead(path);
        return Convert.ToHexString(SHA256.HashData(input)).Equals(expected, StringComparison.OrdinalIgnoreCase);
    }

    // Only the reviewed original JAR and its pinned dependency are accepted.
    // Copy into staging, not the live mods folder; activation owns rollback.
    private static bool RetainDragonRise(string active, string staging,
        string dragonHash = DragonRiseSha256, string sbwHash = DragonRiseSbwSha256)
    {
        string source = Path.Combine(active, DragonRiseName);
        if (!Directory.Exists(active))
            return false;
        if ((File.GetAttributes(active) & FileAttributes.ReparsePoint) != 0 ||
            (File.GetAttributes(staging) & FileAttributes.ReparsePoint) != 0)
            throw new IOException("DragonRise: symlink/reparse point is not supported.");
        if (!Directory.EnumerateFileSystemEntries(active).Any(p =>
                Path.GetFileName(p).Equals(DragonRiseName, StringComparison.OrdinalIgnoreCase)))
            return false;
        if (!MatchesOriginalHash(source, dragonHash))
            throw new InvalidDataException("DragonRise: SHA-256 не совпадает; обновление отменено.");
        var dependencies = Directory.EnumerateFiles(staging, "*.jar").Where(p =>
            Path.GetFileName(p).StartsWith("superbwarfare-", StringComparison.OrdinalIgnoreCase)).ToArray();
        if (dependencies.Length != 1 || !MatchesOriginalHash(dependencies[0], sbwHash))
            throw new InvalidDataException("DragonRise: несовместимая версия Superb Warfare; обновление отменено.");
        string destination = Path.Combine(staging, DragonRiseName);
        File.Copy(source, destination, overwrite: false);
        if (!MatchesOriginalHash(destination, dragonHash))
            throw new InvalidDataException("DragonRise: ошибка проверки скопированного JAR.");
        return true;
    }

    // Verified downloads are staged before swapping mods. Keep exactly one
    // rolling backup, and park any older backup until activation succeeds.
    private static void ActivateStagedMods(string target, string staging, Action finishInstall)
    {
        string current = Path.Combine(target, "mods");
        string previous = Path.Combine(target, ".techquest-previous-mods");
        string rotation = Path.Combine(target, ".techquest-backup-rotation");
        if (Directory.Exists(rotation) || File.Exists(rotation))
            throw new IOException("Незавершённая замена резервной копии: " + rotation +
                ". Проверьте её вручную перед повторной установкой.");
        if (File.Exists(current) || File.Exists(previous))
            throw new IOException("Путь mods или резервной копии занят файлом.");
        bool hadMods = Directory.Exists(current) &&
                       Directory.EnumerateFileSystemEntries(current).Any();
        if (Directory.Exists(current) && !hadMods)
            Directory.Delete(current);
        bool olderParked = false, oldMoved = false, newMoved = false;
        try
        {
            if (hadMods && Directory.Exists(previous))
            {
                Directory.Move(previous, rotation);
                olderParked = true;
            }
            if (hadMods)
            {
                Directory.Move(current, previous);
                oldMoved = true;
            }
            Directory.Move(staging, current);
            newMoved = true;
            finishInstall();
        }
        catch
        {
            if (newMoved && Directory.Exists(current))
                Directory.Move(current, staging);
            if (oldMoved && Directory.Exists(previous))
                Directory.Move(previous, current);
            if (olderParked && Directory.Exists(rotation))
                Directory.Move(rotation, previous);
            throw;
        }
        // A successful install must not be rolled back because Windows locks
        // obsolete backup files during cleanup. Inspect rotation if retained.
        if (olderParked)
        {
            try { Directory.Delete(rotation, recursive: true); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
    }

    // Only migrate original Cataclysm defaults on a managed TechQuest profile.
    // Other values and all other TOML sections remain unchanged; never change symlinks.
    private static void MigrateCataclysmBossRangeCaps(string gameDirectory)
    {
        string configPath = Path.Combine(gameDirectory, "config", "cataclysm-common.toml");
        if (!File.Exists(configPath) ||
            (File.GetAttributes(configPath) & FileAttributes.ReparsePoint) != 0) return;
        string backup = configPath + ".techquest-before-0334.bak";
        if (File.Exists(backup)) return; // Migration already attempted; preserve that backup.
        var defaults = new Dictionary<string, double>(StringComparer.Ordinal)
        {
            ["mobs.ender_golem.cap_config"] = 8.0,
            ["mobs.ender_guardian.cap_config"] = 12.0,
            ["mobs.netherite_monstrosity.cap_config"] = 18.0,
            ["mobs.ignis.cap_config"] = 15.0,
            ["mobs.harbinger.cap_config"] = 35.0,
            ["mobs.leviathan.cap_config"] = 38.0,
            ["mobs.ancient_remnant.cap_config"] = 14.0,
            ["mobs.scylla.cap_config"] = 12.0,
            ["mobs.clawdian.cap_config"] = 12.0,
            ["mobs.maledictus.cap_config"] = 14.0,
            ["mobs.prowler"] = 15.0
        };
        string original = File.ReadAllText(configPath);
        string[] lines = original.Split('\n');
        var rangeLine = new Regex(@"^(?<prefix>[ \t]*range_cap[ \t]*=[ \t]*)(?<value>[0-9]+(?:\.[0-9]+)?)(?<suffix>[ \t]*(?:#[^\r\n]*)?\r?)$");
        string section = "";
        bool changed = false;
        for (int i = 0; i < lines.Length; i++)
        {
            string trimmed = lines[i].Trim();
            if (trimmed.StartsWith('[') && trimmed.EndsWith(']'))
            {
                section = trimmed[1..^1];
                continue;
            }
            if (!defaults.TryGetValue(section, out double expected)) continue;
            var match = rangeLine.Match(lines[i]);
            if (!match.Success ||
                !double.TryParse(match.Groups["value"].Value, NumberStyles.Float,
                                 CultureInfo.InvariantCulture, out double actual) || actual != expected)
                continue;
            lines[i] = match.Groups["prefix"].Value + "256.0" + match.Groups["suffix"].Value;
            changed = true;
        }
        if (!changed) return;
        File.Copy(configPath, backup, overwrite: false);
        string tempFile = configPath + ".techquest-tmp-" + Guid.NewGuid().ToString("N");
        try
        {
            File.WriteAllText(tempFile, string.Join("\n", lines), new UTF8Encoding(false));
            File.Move(tempFile, configPath, overwrite: true);
        }
        finally
        {
            if (File.Exists(tempFile)) File.Delete(tempFile);
        }
    }

    private static void StageFirstPartyCompatibilityJar(string staging)
    {
        // Preserve the existing Create-IC2 recipes and Better Zoom startup Mixin.
        // Always stage our verified current JAR rather than an older saved copy.
        const string filename = "techquest-compat-1.0.0.jar";
        using var pack = GetEmbeddedPack();
        using var archive = new ZipArchive(pack, ZipArchiveMode.Read);
        var item = archive.GetEntry("overrides/mods/" + filename)
            ?? throw new InvalidDataException("Встроенный TechQuest Compatibility JAR отсутствует.");
        if (item.Length < 64 || item.Length > 8 * 1024 * 1024)
            throw new InvalidDataException("Некорректный размер TechQuest Compatibility JAR.");
        using var input = item.Open();
        using var output = File.Create(Path.Combine(staging, filename));
        input.CopyTo(output);
        const string hybridName = "techquest-hybrid-warfare-0.2.9-SNAPSHOT.jar";
        var hybridEntry = archive.GetEntry("overrides/mods/" + hybridName)
            ?? throw new InvalidDataException("Hybrid Warfare JAR отсутствует.");
        var digestEntry = archive.GetEntry("overrides/TECHQUEST_HYBRID_SHA256.txt")
            ?? throw new InvalidDataException("Hybrid Warfare SHA-256 отсутствует.");
        if (hybridEntry.Length < 64 || hybridEntry.Length > 8 * 1024 * 1024 ||
            digestEntry.Length > 128 ||
            archive.Entries.Count(e => e.FullName == "overrides/TECHQUEST_HYBRID_SHA256.txt") != 1 ||
            archive.Entries.Count(e => e.FullName.StartsWith("overrides/mods/techquest-hybrid-warfare",
                StringComparison.OrdinalIgnoreCase) && e.FullName.EndsWith(".jar", StringComparison.OrdinalIgnoreCase)) != 1)
            throw new InvalidDataException("Некорректный или дублированный Hybrid Warfare JAR.");
        using var digestReader = new StreamReader(digestEntry.Open());
        string expected = digestReader.ReadToEnd().Trim();
        using var hybridInput = hybridEntry.Open();
        using var buffer = new MemoryStream();
        hybridInput.CopyTo(buffer);
        byte[] bytes = buffer.ToArray();
        if (!Convert.ToHexString(SHA256.HashData(bytes)).Equals(expected, StringComparison.OrdinalIgnoreCase))
            throw new InvalidDataException("Hybrid Warfare SHA-256 не совпадает.");
        File.WriteAllBytes(Path.Combine(staging, hybridName), bytes);
    }

    private async Task InstallAsync()
    {
        string target = Path.GetFullPath(location.Text);
        string mods = Path.Combine(target, "mods");
        string vanillaRoot = Path.GetFullPath(Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), ".minecraft"));
        if (string.Equals(target.TrimEnd('\\'), vanillaRoot.TrimEnd('\\'),
                StringComparison.OrdinalIgnoreCase))
        {
            MessageBox.Show(this, "Выберите отдельный профиль TechQuest, а не общий .minecraft.",
                "Безопасность обновления", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }
        bool updating = Directory.Exists(mods) &&
                        Directory.EnumerateFileSystemEntries(mods).Any();
        if (updating && !IsManagedProfile(target))
        {
            MessageBox.Show(this,
                "Найдены сторонние моды, но нет маркера установки TechQuest.\n" +
                "Для безопасности автоматическое обновление запрещено.",
                "Неизвестный профиль", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }
        if (updating && MessageBox.Show(this,
                "Обновить существующий TechQuest в этой же папке?\n\n" +
                "Миры и настройки сохраняются; стандартные ограничения дальности боссов Cataclysm обновятся с резервной копией.\n" +
                "Предыдущие JAR перейдут в одну резервную папку .techquest-previous-mods.\n" +
                "Предыдущая резервная папка (если есть) будет заменена.\n" +
                "Проверенный DragonRise 1.5.1 сохраняется автоматически. При несовпадении SHA-256 обновление отменяется.\n\n" +
                "Перед обновлением закройте Minecraft и сделайте копию важного мира.",
                "Обновление TechQuest", MessageBoxButtons.YesNo, MessageBoxIcon.Warning)
                != DialogResult.Yes) return;

        string interrupted = Path.Combine(target, ".techquest-backup-rotation");
        if (Directory.Exists(interrupted) || File.Exists(interrupted))
        {
            if (MessageBox.Show(this,
                    "Обнаружена незавершённая замена резервной копии.\n\n" +
                    "Если текущие и предыдущие моды сохранены, установщик переместит оставшуюся копию в .techquest-recovered-backup без удаления.\n" +
                    "Закройте Minecraft и Launcher, сохраните важные миры. Продолжить?",
                    "Восстановление обновления", MessageBoxButtons.YesNo, MessageBoxIcon.Warning,
                    MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
            try { PreserveInterruptedRotation(target); }
            catch (Exception ex)
            {
                MessageBox.Show(this, ex.Message, "Восстановление обновления",
                    MessageBoxButtons.OK, MessageBoxIcon.Error);
                return;
            }
        }

        cancellation = new CancellationTokenSource();
        SetBusy(true, true);
        string staging = Path.Combine(target, ".techquest-download-" + Guid.NewGuid().ToString("N"));
        try
        {
            using var pack = GetEmbeddedPack();
            var list = LoadManifest(pack);
            Directory.CreateDirectory(staging);
            progress.Minimum = 0;
            progress.Maximum = list.Count;
            progress.Value = 0;
            int completed = 0, reused = 0, downloaded = 0;
            // Progress<T> marshals events to WinForms' UI synchronization context.
            IProgress<(int done, string name, bool reused)> updates =
                new Progress<(int done, string name, bool reused)>(item =>
                {
                    progress.Value = Math.Min(item.done, list.Count);
                    status.Text = $"Готово {item.done}/{list.Count}: {item.name}" +
                                  (item.reused ? " (из локальных файлов)" : " (скачано)");
                });
            // A handful of concurrent downloads is faster for many small JARs
            // without overwhelming the Modrinth CDN or saturating slow links.
            await Parallel.ForEachAsync(list, new ParallelOptions
            {
                MaxDegreeOfParallelism = 5,
                CancellationToken = cancellation.Token
            }, async (mod, token) =>
            {
                string destination = Path.Combine(staging, mod.Name);
                bool fromCache = TryReuseVerifiedJar(mod, mods,
                    Path.Combine(target, ".techquest-previous-mods"), staging);
                if (fromCache)
                    Interlocked.Increment(ref reused);
                else
                {
                    await DownloadWithRetryAsync(mod, destination, token);
                    Interlocked.Increment(ref downloaded);
                }
                updates.Report((Interlocked.Increment(ref completed), mod.Name, fromCache));
            });
            RetainDragonRise(mods, staging);
            // Stage both verified first-party mods; do not stage RPG Core.
            StageFirstPartyCompatibilityJar(staging);
            cancellation.Token.ThrowIfCancellationRequested();
            ActivateStagedMods(target, staging, () =>
            {
                InstallGuideOverrides(target, applyPlayerDefaults: !updating && !IsManagedProfile(target));
                File.WriteAllText(Path.Combine(target, "TechQuest_НАСТРОЙКА.txt"),
                    "TechQuest " + PackVersion + "\n" +
                    "Minecraft Java 1.21.1, NeoForge 21.1.264.\n" +
                    "Minecraft Launcher -> Установки -> профиль NeoForge -> Папка игры:\n" +
                    target + "\nJava 21. Не используйте ванильный профиль.\n",
                    Encoding.UTF8);
            });
            installedGameDir = target;
            status.Text = $"TechQuest: {list.Count} модов, из локальных файлов {reused}, скачано {downloaded}. Профиль Launcher не меняется.";
            MessageBox.Show(this,
                (updating ? "TechQuest обновлён в существующей папке!\n\n" :
                             "TechQuest установлен!\n\n") +
                target + "\n\n" +
                (updating ? "Старые моды: .techquest-previous-mods.\n" +
                            "Ваши миры, настройки и Game Directory сохранены.\n" +
                            "Проверенный DragonRise сохранён, если был установлен. Другие дополнительные JAR не переносятся." :
                            "Установите NeoForge 21.1.264 и укажите эту папку в Launcher."),
                "TechQuest " + PackVersion, MessageBoxButtons.OK, MessageBoxIcon.Information);
        }
        catch (OperationCanceledException)
        {
            status.Text = "Установка отменена; прежние моды остались без изменений.";
        }
        catch (Exception ex)
        {
            status.Text = "Ошибка: " + ex.Message;
            MessageBox.Show(this, ex.Message,
                "Ошибка установки/обновления", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
        finally
        {
            if (Directory.Exists(staging))
            {
                try { Directory.Delete(staging, recursive: true); } catch (IOException) { }
            }
            SetBusy(false, false);
            cancellation?.Dispose();
            cancellation = null;
        }
    }

    private async Task NeoForgeAsync()
    {
        using var folder = new FolderBrowserDialog {
            Description = "Выберите папку официального Minecraft Launcher (.minecraft), где уже установлена обычная 1.21.1. Это НЕ отдельная папка модпака.",
            SelectedPath = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), ".minecraft"),
            ShowNewFolderButton = false
        };
        if (folder.ShowDialog(this) != DialogResult.OK) return;
        string launcherRoot = Path.GetFullPath(folder.SelectedPath);
        cancellation = new CancellationTokenSource();
        SetBusy(true, true);
        try
        {
            using var manifest = Assembly.GetExecutingAssembly().GetManifestResourceStream("TechQuest.NeoForge.bootstrap.json")
                ?? throw new InvalidDataException("Не найден закреплённый план установки NeoForge.");
            var bootstrap = new NeoForgeBootstrap(Client, text => status.Text = text);
            string destination = await bootstrap.PrepareAsync(NeoForgeBootstrap.ReadPlan(manifest), launcherRoot,
                Path.Combine(baseDir, "neoforge-" + NeoForgeVersion), cancellation.Token);
            try
            {
                var start = new ProcessStartInfo("javaw.exe") {
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    WorkingDirectory = Path.GetDirectoryName(destination)!
                };
                start.ArgumentList.Add("-jar");
                start.ArgumentList.Add(destination);
                Process.Start(start);
                status.Text = "NeoForge открыт. Выберите Install client и папку Launcher: " + launcherRoot;
                MessageBox.Show(this, "Установщик и 70 библиотек проверены.\nВ окне NeoForge выберите Install client и эту папку:\n" +
                    launcherRoot + "\n\nПосле установки укажите отдельную папку модпака как Game Directory в Minecraft Launcher.",
                    "Далее — официальный установщик", MessageBoxButtons.OK, MessageBoxIcon.Information);
            }
            catch (Exception)
            {
                status.Text = "Для установки NeoForge нужна Java 21.";
                MessageBox.Show(this,
                    "Не удалось открыть установщик NeoForge через Java.\n" +
                    "Установите Java 21 и запустите NeoForge installer двойным щелчком.\n\n" +
                    "Проверенный установщик сохранён в:\n" + destination,
                    "Требуется Java 21", MessageBoxButtons.OK, MessageBoxIcon.Information);
                Process.Start(new ProcessStartInfo("https://adoptium.net/temurin/releases/?version=21")
                    { UseShellExecute = true });
            }
        }
        catch (OperationCanceledException)
        {
            status.Text = "Подготовка NeoForge отменена. Проверенные библиотеки сохранены для повторной попытки.";
        }
        catch (Exception ex)
        {
            status.Text = "Ошибка установки NeoForge: " + ex.Message;
            MessageBox.Show(this, ex.Message, "Ошибка NeoForge", MessageBoxButtons.OK,
                MessageBoxIcon.Error);
        }
        finally
        {
            SetBusy(false, false);
            cancellation?.Dispose();
            cancellation = null;
        }
    }
}
