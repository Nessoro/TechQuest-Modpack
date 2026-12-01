using System.Diagnostics;
using System.Globalization;
using System.Text.RegularExpressions;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;
using System.Security;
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

internal sealed partial class InstallerForm : Form
{
    private const string NeoForgeVersion = "21.1.264";
    private const string PackVersion = "0.3.3.29";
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

    private bool busy;
    private bool checkingRelease;
    private TrustedRelease? availableRelease;
    private readonly Button checkUpdates = new();
    private readonly Button applyUpdate = new();
    private readonly Button rollback = new();
    private readonly Button downloadExe = new();
    private readonly CheckBox previewUpdates = new();

    internal InstallerForm()
    {
        BuildLauncherLayout();
        browse.Click += (_, _) =>
        {
            using var dialog = new FolderBrowserDialog
            {
                Description = "Выберите отдельную папку TechQuest",
                SelectedPath = Directory.Exists(location.Text) ? location.Text : baseDir,
                ShowNewFolderButton = true
            };
            if (dialog.ShowDialog(this) == DialogResult.OK) location.Text = dialog.SelectedPath;
        };
        location.TextChanged += (_, _) => RefreshProfileStatus();
        install.Click += async (_, _) => await PrimaryActionAsync();
        verifyIntegrity.Click += async (_, _) => await RepairMissingAsync();
        checkUpdates.Click += async (_, _) => await CheckForUpdatesAsync();
        previewUpdates.CheckedChanged += async (_, _) => await CheckForUpdatesAsync();
        applyUpdate.Click += async (_, _) => await ApplyUpdateAsync();
        rollback.Click += async (_, _) => await RollbackAsync();
        downloadExe.Click += async (_, _) => await DownloadNewInstallerAsync();
        neoforge.Click += async (_, _) => await NeoForgeAsync();
        openFolder.Click += (_, _) =>
        {
            try
            {
                string path = SelectedProfile();
                if (Directory.Exists(path)) Process.Start(new ProcessStartInfo(path) { UseShellExecute = true });
            }
            catch (Exception ex) { ShowLauncherError(ex); }
        };
        cancel.Click += (_, _) => cancellation?.Cancel();
        help.Click += (_, _) => ShowInstructions();
        importDragonRise.Click += (_, _) =>
        {
            try { SelectedProfile(); ImportDragonRise(); }
            catch (Exception ex) { ShowLauncherError(ex); }
        };
        playOfficial.Click += (_, _) => LaunchMinecraftOfficially();
        FormClosing += (_, args) =>
        {
            if (!busy) return;
            args.Cancel = true;
            status.Text = "Дождитесь завершения или отмените загрузку.";
        };
        Shown += async (_, _) =>
        {
            await RecoverSelectedAsync();
            await CheckForUpdatesAsync();
        };
        location.Text = Path.Combine(baseDir, "TechQuest");
    }

    private void SetBusy(bool active, bool cancellable)
    {
        busy = active;
        neoforge.Enabled = !active;
        browse.Enabled = !active;
        location.ReadOnly = active;
        previewUpdates.Enabled = !active && !checkingRelease;
        cancel.Enabled = active && cancellable;
        UseWaitCursor = active;
        RefreshProfileStatus();
    }

    private void ShowInstructions()
    {
        MessageBox.Show(this,
            "1. Выберите отдельную папку TechQuest и нажмите основную кнопку.\n" +
            "2. Подписанные обновления меняют только проверенные управляемые моды.\n" +
            "   Миры, карты, настройки и сторонние JAR сохраняются. Резервная копия доступна для отката.\n" +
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
            ReleaseUpdates.VerifyEmbeddedPublicKey();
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
            var sampleMod = new ManagedMod("cache-test.jar",
                Convert.ToHexString(SHA512.HashData(sample)), sample.Length);
            ReleaseUpdates.VerifyFile(cacheTest, sampleMod);
            File.WriteAllBytes(cacheTest, Enumerable.Repeat((byte)0, sample.Length).ToArray());
            try { ReleaseUpdates.VerifyFile(cacheTest, sampleMod); return 25; }
            catch (InvalidDataException) { }
            File.Delete(cacheTest);
            Directory.Delete(updateProbe, recursive: true);
            Directory.Delete(probe, recursive: true);
            return 0;
        }
        catch { return 5; }
    }

    private sealed record ModFile(string Name, Uri Url, string? Sha512, string? Sha1, long Size);

    private static List<ModFile> LoadManifest(Stream packStream) => ReleaseUpdates.ParsePack(packStream).Mods
        .Select(mod => new ModFile(mod.Identity.Name, mod.Url, mod.Identity.Sha512, mod.Sha1, mod.Identity.Size)).ToList();

    private static void InstallGuideOverrides(string gameDirectory, bool applyPlayerDefaults = true,
        bool migrateExistingConfigs = true)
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
                relative == "config/openloader/packs/techquest_boss_checklist.zip" ||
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
            LauncherPaths.RejectLinks(destination);
            Directory.CreateDirectory(Path.GetDirectoryName(destination)!);
            // Protect existing player-created files; install into an empty profile.
            if (File.Exists(destination))
                continue;
            string temporary = destination + "." + Guid.NewGuid().ToString("N") + ".tmp";
            try
            {
                using var source = entry.Open();
                using (var output = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                {
                    source.CopyTo(output);
                    output.Flush(flushToDisk: true);
                }
                File.Move(temporary, destination);
            }
            finally { if (File.Exists(temporary)) File.Delete(temporary); }
        }
        if (migrateExistingConfigs)
        {
            MigrateCataclysmBossRangeCaps(gameDirectory);
            DisableMiRespawnGuideInExistingWorlds(gameDirectory);
        }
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
        LauncherPaths.RejectLinks(savesRoot);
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
            LauncherPaths.RejectLinks(configPath);
            if (!File.Exists(configPath)) continue;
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
            LauncherPaths.RejectLinks(backup);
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

    private void ImportDragonRise()
    {
        const string expectedName = "dragonrise_reforge-1.5.1-release.jar";
        const string releaseUrl = "https://www.curseforge.com/minecraft/mc-mods/sbw-drr/files/9208025";
        string gameDir = SelectedProfile();
        string modsDir = Path.Combine(gameDir, "mods");
        if (!Directory.Exists(modsDir))
            throw new InvalidDataException("Сначала установите TechQuest в отдельную папку.");
        string[] dependencies = Directory.GetFiles(modsDir, "superbwarfare-*.jar");
        if (dependencies.Length != 1 || !TransactionalMods.MatchesSha256(dependencies[0], TransactionalMods.DragonRiseSbwPin))
            throw new InvalidDataException("Для DragonRise требуется проверенный Superb Warfare.");
        string destination = Path.Combine(modsDir, expectedName);
        if (LauncherPaths.Exists(destination))
            throw new IOException("DragonRise уже установлен. Существующий файл сохранён.");
        using var dialog = new OpenFileDialog
        {
            Title = "Выберите официальный " + expectedName,
            Filter = "Minecraft NeoForge мод (*.jar)|*.jar",
            Multiselect = false
        };
        if (dialog.ShowDialog(this) != DialogResult.OK) return;
        string source = dialog.FileName;
        if (!string.Equals(Path.GetFileName(source), expectedName, StringComparison.OrdinalIgnoreCase) ||
            !TransactionalMods.MatchesSha256(source, TransactionalMods.DragonRisePin))
            throw new InvalidDataException("Выберите проверенный " + expectedName + " с CurseForge.");
        string temporary = destination + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            File.Copy(source, temporary, overwrite: false);
            if (!TransactionalMods.MatchesSha256(temporary, TransactionalMods.DragonRisePin))
                throw new InvalidDataException("SHA-256 скопированного DragonRise не совпадает.");
            LauncherPaths.RejectLinks(destination);
            File.Move(temporary, destination, overwrite: false);
        }
        finally { if (File.Exists(temporary)) File.Delete(temporary); }
        MessageBox.Show(this, "DragonRise проверен и добавлен. Источник CurseForge\n" + releaseUrl,
            "Импорт DragonRise", MessageBoxButtons.OK, MessageBoxIcon.Information);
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
        LauncherPaths.RejectLinks(configPath);
        if (!File.Exists(configPath)) return;
        string backup = configPath + ".techquest-before-0334.bak";
        if (LauncherPaths.Exists(backup)) return; // Migration already attempted; preserve that backup.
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

    private Task InstallAsync() => RunOperationAsync(async (root, token, updates) =>
    {
        using var embedded = GetEmbeddedPack();
        int count = await TransactionalMods.InstallEmbeddedAsync(root, embedded, () =>
        {
            InstallGuideOverrides(root, applyPlayerDefaults: !IsManagedProfile(root), migrateExistingConfigs: false);
        }, updates, token);
        return $"Установлено модов: {count}. Укажите эту папку в профиле NeoForge официального Minecraft Launcher.";
    });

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
