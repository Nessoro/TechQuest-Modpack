using System.Security;
using System.Text.Json;

namespace TechQuestInstaller;

internal sealed class PackState
{
    public string ReleaseTag { get; set; } = "";
    public List<ManagedMod> Mods { get; set; } = new();
}

internal sealed class RollbackSnapshot
{
    public string CurrentTag { get; set; } = "";
    public string BackupId { get; set; } = "";
    public PackState Previous { get; set; } = new();
    public bool PreviousHadUnmanagedDragonRise { get; set; }
}

internal sealed class PendingTransaction
{
    public string BackupId { get; set; } = "";
    public PackState Previous { get; set; } = new();
    public PackState Desired { get; set; } = new();
    public bool PreviousStatePresent { get; set; } = true;
    public PackState? OriginalState { get; set; }
    public RollbackSnapshot? PreviousRollback { get; set; }
}

// Only TechQuest-managed mod JARs are in the transaction. Never touch the
// user's saves, screenshots, options, config, resource packs, accounts or launcher.
internal static partial class TransactionalMods
{
    private static readonly JsonSerializerOptions JsonOptions = new() { WriteIndented = true };
    private static readonly StringComparer NameComparer = StringComparer.OrdinalIgnoreCase;

    private static bool IsHash(string s) =>
        s != null && s.Length == 128 && s.All(Uri.IsHexDigit);

    private static string CanonicalRoot(string path)
    {
        if (string.IsNullOrWhiteSpace(path)) throw new ArgumentException("Choose a TechQuest installation folder.");
        string root = Path.GetFullPath(path);
        if (!Directory.Exists(root)) throw new DirectoryNotFoundException("TechQuest installation not found");
        CheckDirectory(root);
        return root;
    }

    private static void CheckDirectory(string path)
    {
        LauncherPaths.RejectLinks(path);
        if (File.Exists(path)) throw new SecurityException("Ожидается каталог: " + path);
    }

    private static string StateDirectory(string root)
    {
        CheckDirectory(root);
        string state = Path.Combine(root, ".techquest");
        CheckDirectory(state);
        Directory.CreateDirectory(state);
        CheckDirectory(state);
        CheckDirectory(Path.Combine(root, "mods"));
        return state;
    }

    private static string ManagedPath(string mods, ManagedMod file)
    {
        if (!LauncherPaths.SafeJar(file.Name) || !IsHash(file.Sha512) || file.Size is <= 0 or > 536870912)
            throw new SecurityException("Invalid installed mod record.");
        return Path.Combine(mods, file.Name);
    }

    private static void Validate(PackState state, bool allowEmpty = false)
    {
        if (state.Mods is null || state.Mods.Count > 1000 || (!allowEmpty && state.Mods.Count == 0) ||
            state.ReleaseTag is null || state.ReleaseTag.Length > 100)
            throw new SecurityException("Invalid local installation metadata");
        var seen = new HashSet<string>(NameComparer);
        foreach (var item in state.Mods)
        {
            if (item is null) throw new SecurityException("Недопустимая запись состояния установки.");
            ManagedPath("mods", item);
            if (!seen.Add(item.Name)) throw new SecurityException("Duplicate managed mod entry");
        }
    }

    private static T ReadJson<T>(string path) where T : class
    {
        LauncherPaths.RejectLinks(path);
        if (new FileInfo(path).Length > 512 * 1024)
            throw new SecurityException("Installer state is too large");
        return JsonSerializer.Deserialize<T>(File.ReadAllBytes(path))
            ?? throw new InvalidDataException("Invalid installer metadata");
    }

    private static void WriteAtomic<T>(string path, T data)
    {
        LauncherPaths.RejectLinks(path);
        string temp = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            using (var file = new FileStream(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                JsonSerializer.Serialize(file, data, JsonOptions);
                file.Flush(flushToDisk: true);
            }
            File.Move(temp, path, overwrite: true);
        }
        finally { if (File.Exists(temp)) File.Delete(temp); }
    }

    internal static PackState? GetInstalled(string path)
    {
        if (string.IsNullOrWhiteSpace(path)) return null;
        LauncherPaths.RejectLinks(path);
        if (!Directory.Exists(path)) return null;
        string root = CanonicalRoot(path);
        string dir = Path.Combine(root, ".techquest");
        if (!Directory.Exists(dir)) return null;
        CheckDirectory(dir);
        string stateFile = Path.Combine(dir, "state.json");
        if (!LauncherPaths.Exists(stateFile)) return null;
        var state = ReadJson<PackState>(stateFile);
        Validate(state);
        return state;
    }

    // Called after first successful embedded-pack install; makes a later
    // upgrade possible without ever guessing which user mods are safe to remove.
    internal static void RecordInitialInstallation(string root, Stream embeddedPack)
    {
        root = CanonicalRoot(root);
        string stateDir = StateDirectory(root);
        string stateFile = Path.Combine(stateDir, "state.json");
        using var guard = Lock(stateDir);
        if (LauncherPaths.Exists(stateFile) || HasPending(root))
            throw new IOException("Профиль уже подключён или требует восстановления.");
        var pack = ReleaseUpdates.ParsePack(embeddedPack);
        string mods = Path.Combine(root, "mods");
        foreach (var file in pack.Mods)
            ReleaseUpdates.VerifyFile(Path.Combine(mods, file.Identity.Name), file.Identity, file.Sha1);
        foreach (var file in pack.BundledMods)
            ReleaseUpdates.VerifyFile(Path.Combine(mods, file.Identity.Name), file.Identity);
        var initial = new PackState
        {
            ReleaseTag = "embedded-" + pack.VersionId,
            Mods = pack.Mods.Select(x => x.Identity)
                .Concat(pack.BundledMods.Select(x => x.Identity)).ToList()
        };
        Validate(initial);
        WriteAtomic(stateFile, initial);
    }

    private static FileStream Lock(string dir)
    {
        string path = Path.Combine(dir, "updater.lock");
        LauncherPaths.RejectLinks(path);
        return new FileStream(path, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None);
    }

    internal static bool HasPending(string root) => LauncherPaths.Exists(Path.Combine(root, ".techquest", "transaction.json"));

    internal static void RecoverPending(string root)
    {
        root = CanonicalRoot(root);
        if (!HasPending(root)) return;
        string dir = StateDirectory(root);
        using var guard = Lock(dir);
        RecoverLocked(root, dir);
    }

    private static bool SameFile(ManagedMod a, ManagedMod b) => a.Size == b.Size &&
        string.Equals(a.Sha512, b.Sha512, StringComparison.OrdinalIgnoreCase);

    private static void RecoverLocked(string root, string stateDir)
    {
        string journalFile = Path.Combine(stateDir, "transaction.json");
        if (!LauncherPaths.Exists(journalFile)) return;
        var journal = ReadJson<PendingTransaction>(journalFile);
        Validate(journal.Previous, allowEmpty: !journal.PreviousStatePresent || journal.OriginalState != null);
        if (journal.OriginalState != null) Validate(journal.OriginalState);
        Validate(journal.Desired);
        string backup = BackupPath(stateDir, journal.BackupId);
        string mods = Path.Combine(root, "mods");
        CheckDirectory(mods);
        var oldMap = journal.Previous.Mods.ToDictionary(x => x.Name, NameComparer);
        var newMap = journal.Desired.Mods.ToDictionary(x => x.Name, NameComparer);
        var changed = oldMap.Keys.Concat(newMap.Keys).Distinct(NameComparer).Where(name =>
            !oldMap.TryGetValue(name, out var a) || !newMap.TryGetValue(name, out var b) || !SameFile(a, b)).ToList();

        string stateFile = Path.Combine(stateDir, "state.json");
        string rollbackFile = Path.Combine(stateDir, "rollback.json");
        LauncherPaths.RejectLinks(stateFile);
        LauncherPaths.RejectLinks(rollbackFile);
        // Validate every destination and backup before changing any live file.
        foreach (string name in changed)
        {
            oldMap.TryGetValue(name, out var old);
            newMap.TryGetValue(name, out var next);
            if (old != null) ReleaseUpdates.VerifyFile(Path.Combine(backup, old.Name), old);
            string dest = Path.Combine(mods, name);
            if (!LauncherPaths.Exists(dest)) continue;
            try { ReleaseUpdates.VerifyFile(dest, next ?? old!); }
            catch (InvalidDataException) when (old != null && next != null)
            {
                ReleaseUpdates.VerifyFile(dest, old);
            }
        }
        foreach (string name in changed)
        {
            string dest = Path.Combine(mods, name);
            LauncherPaths.RejectLinks(dest);
            if (!oldMap.TryGetValue(name, out var old))
                File.Delete(dest);
            else
            {
                string temp = Path.Combine(stateDir, "restore-" + Guid.NewGuid().ToString("N"));
                try
                {
                    CopyDurably(Path.Combine(backup, old.Name), temp);
                    ReleaseUpdates.VerifyFile(temp, old);
                    File.Move(temp, dest, overwrite: true);
                }
                finally { if (File.Exists(temp)) File.Delete(temp); }
            }
        }
        if (journal.PreviousStatePresent) WriteAtomic(stateFile, journal.OriginalState ?? journal.Previous);
        else File.Delete(stateFile);
        if (journal.PreviousRollback is null) File.Delete(rollbackFile);
        else WriteAtomic(rollbackFile, journal.PreviousRollback);
        File.Delete(journalFile);
    }

    private static void CopyDurably(string source, string destination)
    {
        LauncherPaths.RejectLinks(source);
        LauncherPaths.RejectLinks(destination);
        using var from = File.OpenRead(source);
        using var to = new FileStream(destination, FileMode.CreateNew, FileAccess.Write, FileShare.None);
        from.CopyTo(to);
        to.Flush(flushToDisk: true);
    }

    private static string BackupPath(string dir, string id)
    {
        if (id is null || id.Length != 39 || !id.StartsWith("backup-", StringComparison.Ordinal) ||
            !id["backup-".Length..].All(Uri.IsHexDigit))
            throw new SecurityException("Unsafe backup identity");
        string backups = Path.Combine(dir, "backups");
        CheckDirectory(backups);
        string path = Path.Combine(backups, id);
        CheckDirectory(path);
        return path;
    }

    // Safe repair for the SAME exact embedded mod manifest. Never overwrites an
    // existing file, even if it fails hash verification: modified user data is
    // preserved for review. This is not an untrusted-mod migration tool.
    internal static async Task<int> RestoreMissingFromEmbeddedAsync(
        string root, Stream embedded, IProgress<string>? progress,
        CancellationToken cancellation)
    {
        var pack = ReleaseUpdates.ParsePack(embedded);
        var sources = pack.Mods.ToDictionary(x => x.Identity.Name, NameComparer);
        var bundled = pack.BundledMods.ToDictionary(x => x.Identity.Name, NameComparer);
        var expected = pack.Mods.Select(x => x.Identity)
            .Concat(pack.BundledMods.Select(x => x.Identity)).ToList();
        return await RestoreMissingCoreAsync(root, expected, async (item, destination, token) =>
        {
            if (bundled.TryGetValue(item.Name, out var asset))
                await File.WriteAllBytesAsync(destination, asset.Bytes, token);
            else
                await ReleaseUpdates.DownloadCheckedAsync(sources[item.Name].Url,
                    destination, item, sources[item.Name].Sha1, token);
        }, progress, cancellation);
    }

    internal static Task<int> RestoreMissingForTestsAsync(
        string root, List<ManagedMod> expected,
        Func<ManagedMod, string, CancellationToken, Task> fetch, CancellationToken token) =>
        RestoreMissingCoreAsync(root, expected, fetch, null, token);

    private static async Task<int> RestoreMissingCoreAsync(
        string root, List<ManagedMod> expected,
        Func<ManagedMod, string, CancellationToken, Task> fetch,
        IProgress<string>? progress, CancellationToken token)
    {
        root = CanonicalRoot(root);
        string stateDir = StateDirectory(root);
        string mods = Path.Combine(root, "mods");
        if (!Directory.Exists(mods))
            throw new DirectoryNotFoundException("Managed mods directory does not exist");
        using var guard = Lock(stateDir);
        RecoverLocked(root, stateDir);
        var state = GetInstalled(root)
            ?? throw new SecurityException("Unknown installation. Refusing to repair user mods.");
        Validate(state);
        var exact = expected.ToDictionary(x => x.Name, NameComparer);
        if (exact.Count != expected.Count || exact.Count != state.Mods.Count ||
            state.Mods.Any(x => !exact.TryGetValue(x.Name, out var other) ||
                                x.Size != other.Size ||
                                !string.Equals(x.Sha512, other.Sha512,
                                    StringComparison.OrdinalIgnoreCase)))
            throw new SecurityException("Installed version differs from embedded pack. Use a signed update.");

        var missing = new List<ManagedMod>();
        foreach (var mod in state.Mods)
        {
            string target = Path.Combine(mods, mod.Name);
            if (LauncherPaths.Exists(target))
            {
                // A modified managed JAR is never silently overwritten or deleted.
                ReleaseUpdates.VerifyFile(target, mod);
            }
            else missing.Add(mod);
        }
        if (missing.Count == 0) return 0;

        string staging = Path.Combine(stateDir, "repair-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(staging);
        try
        {
            for (int i = 0; i < missing.Count; i++)
            {
                token.ThrowIfCancellationRequested();
                var mod = missing[i];
                string temp = Path.Combine(staging, mod.Name);
                progress?.Report($"Восстановление {i + 1}/{missing.Count}: {mod.Name}");
                await fetch(mod, temp, token);
                ReleaseUpdates.VerifyFile(temp, mod);
            }
            VerifyDragonRise(mods, staging, expected);
            token.ThrowIfCancellationRequested();
            var previous = new PackState { ReleaseTag = state.ReleaseTag,
                Mods = state.Mods.Except(missing).ToList() };
            // Repair restores absent files, so the journal's previous file set
            // differs from state.json. Keep the original state on recovery.
            WriteRepairJournal(stateDir, previous, state);
            try
            {
                foreach (var mod in missing)
                {
                    LauncherPaths.RejectLinks(Path.Combine(mods, mod.Name));
                    File.Move(Path.Combine(staging, mod.Name), Path.Combine(mods, mod.Name), false);
                }
                File.Delete(Path.Combine(stateDir, "transaction.json"));
            }
            catch { RecoverLocked(root, stateDir); throw; }
            return missing.Count;
        }
        finally
        {
            if (Directory.Exists(staging)) Directory.Delete(staging, recursive: true);
        }
    }

    private static void WriteRepairJournal(string stateDir, PackState present, PackState full)
    {
        string rollback = Path.Combine(stateDir, "rollback.json");
        WriteAtomic(Path.Combine(stateDir, "transaction.json"), new PendingTransaction
        {
            Previous = present, Desired = full, OriginalState = full,
            BackupId = "backup-" + Guid.NewGuid().ToString("N"),
            PreviousRollback = LauncherPaths.Exists(rollback) ? ReadJson<RollbackSnapshot>(rollback) : null
        });
    }

    // Test-only adapter: no network needed to exercise transactional guarantees.
    internal static Task<int> ApplyForTestsAsync(
        string root, PackState desired,
        Func<ManagedMod, string, CancellationToken, Task> stage,
        CancellationToken cancellation, bool initial = false, PackState? legacyBaseline = null,
        Action? complete = null, string dragonPin = DragonRisePin, string sbwPin = DragonRiseSbwPin) =>
        ApplyAsync(root, desired, stage, null, cancellation, complete: complete, initial: initial,
            legacyBaseline: legacyBaseline, dragonPin: dragonPin, sbwPin: sbwPin);

    internal static async Task<int> UpdateAsync(
        string root, TrustedRelease release, byte[] packBytes,
        IProgress<string>? progress, CancellationToken cancellation)
    {
        using var stream = new MemoryStream(packBytes, writable: false);
        ReleaseUpdates.VerifyAsset(stream, release.Pack);
        stream.Position = 0;
        var pack = ReleaseUpdates.ParsePack(stream, requireFirstParty: true);
        if (pack.VersionId != release.VersionId)
            throw new SecurityException("Версия в подписанном манифесте не совпадает с индексом пакета.");
        return await ApplyPackAsync(root, pack, release.Tag, progress, cancellation, requireNewer: true);
    }

    internal static Task<int> InstallEmbeddedAsync(string root, Stream embedded, Action complete,
        IProgress<string>? progress, CancellationToken token)
    {
        LauncherPaths.RejectLinks(root);
        Directory.CreateDirectory(root);
        CheckDirectory(Path.Combine(root, "mods"));
        Directory.CreateDirectory(Path.Combine(root, "mods"));
        var pack = ReleaseUpdates.ParsePack(embedded, requireFirstParty: true);
        return ApplyPackAsync(root, pack, "embedded-" + pack.VersionId, progress, token, complete, initial: true);
    }

    internal static Task<int> ApplyPackAsync(string root, ReleasePack pack, string tag,
        IProgress<string>? progress, CancellationToken token, Action? complete = null,
        bool initial = false, bool requireNewer = false, PackState? legacyBaseline = null)
    {
        var sources = pack.Mods.ToDictionary(x => x.Identity.Name, NameComparer);
        var bundled = pack.BundledMods.ToDictionary(x => x.Identity.Name, NameComparer);
        return ApplyAsync(root, new PackState { ReleaseTag = tag, Mods = Identities(pack) },
            async (mod, dest, cancel) =>
            {
                if (bundled.TryGetValue(mod.Name, out var asset))
                    await File.WriteAllBytesAsync(dest, asset.Bytes, cancel);
                else
                {
                    var source = sources[mod.Name];
                    await ReleaseUpdates.DownloadCheckedAsync(source.Url, dest, mod, source.Sha1, cancel);
                }
            }, progress, token, complete: complete, initial: initial, requireNewer: requireNewer,
            legacyBaseline: legacyBaseline);
    }

    internal static List<ManagedMod> Identities(ReleasePack pack) => pack.Mods.Select(x => x.Identity)
        .Concat(pack.BundledMods.Select(x => x.Identity)).ToList();

    internal static async Task<int> RollbackAsync(
        string root, IProgress<string>? progress, CancellationToken cancellation,
        string dragonPin = DragonRisePin, string sbwPin = DragonRiseSbwPin)
    {
        root = CanonicalRoot(root);
        string dir = StateDirectory(root);
        // Read metadata now; ApplyAsync rechecks everything under the exclusive lock.
        var rollbackFile = Path.Combine(dir, "rollback.json");
        RecoverPending(root);
        if (!LauncherPaths.Exists(rollbackFile)) throw new FileNotFoundException("There is no earlier TechQuest version to restore");
        var snapshot = ReadJson<RollbackSnapshot>(rollbackFile);
        Validate(snapshot.Previous);
        string backup = BackupPath(dir, snapshot.BackupId);
        string currentTag = GetInstalled(root)?.ReleaseTag ?? "";
        if (currentTag != snapshot.CurrentTag)
            throw new SecurityException("Rollback snapshot does not match the current installation");
        return await ApplyAsync(root, snapshot.Previous,
            (item, dest, token) =>
            {
                token.ThrowIfCancellationRequested();
                string source = Path.Combine(backup, item.Name);
                ReleaseUpdates.VerifyFile(source, item);
                CopyDurably(source, dest);
                return Task.CompletedTask;
            }, progress, cancellation, expectedRollback: snapshot, dragonPin: dragonPin, sbwPin: sbwPin);
    }

    private static async Task<int> ApplyAsync(
        string root, PackState desired,
        Func<ManagedMod, string, CancellationToken, Task> stageMissing,
        IProgress<string>? progress, CancellationToken cancellation,
        RollbackSnapshot? expectedRollback = null, Action? complete = null, bool initial = false,
        bool requireNewer = false, PackState? legacyBaseline = null,
        string dragonPin = DragonRisePin, string sbwPin = DragonRiseSbwPin)
    {
        root = CanonicalRoot(root);
        string stateDir = StateDirectory(root);
        string mods = Path.Combine(root, "mods");
        if (!Directory.Exists(mods)) throw new DirectoryNotFoundException("Managed mods folder not found");
        Validate(desired);
        using var guard = Lock(stateDir);
        RecoverLocked(root, stateDir);
        string stateFile = Path.Combine(stateDir, "state.json");
        bool hasState = LauncherPaths.Exists(stateFile);
        if (hasState == initial) throw new SecurityException(initial ?
            "Профиль уже подключён." : "Сначала подключите установленную сборку TechQuest.");
        var current = hasState ? ReadJson<PackState>(stateFile) : legacyBaseline ?? new PackState();
        Validate(current, allowEmpty: initial);
        if (initial && legacyBaseline is null && Directory.EnumerateFileSystemEntries(mods).Any())
            throw new SecurityException("Для новой установки нужна пустая папка mods.");
        string rollbackFile = Path.Combine(stateDir, "rollback.json");
        if (expectedRollback != null && (current.ReleaseTag != expectedRollback.CurrentTag ||
            !LauncherPaths.Exists(rollbackFile) ||
            ReadJson<RollbackSnapshot>(rollbackFile).BackupId != expectedRollback.BackupId))
            throw new SecurityException("Установка изменилась при подготовке отката.");
        if (requireNewer && !ReleaseUpdates.IsNewer(desired.ReleaseTag, current.ReleaseTag))
            throw new SecurityException("Доступная версия должна быть новее установленной.");
        var currentDragon = current.Mods.SingleOrDefault(x => x.Name == DragonRiseDelivery.Name);
        var desiredDragon = desired.Mods.SingleOrDefault(x => x.Name == DragonRiseDelivery.Name);
        string dragonPath = Path.Combine(mods, DragonRiseDelivery.Name);
        bool adoptDragon = currentDragon == null && desiredDragon != null && LauncherPaths.Exists(dragonPath);
        var previousFiles = current;
        if (adoptDragon)
        {
            ReleaseUpdates.VerifyFile(dragonPath, desiredDragon!);
            previousFiles = IncludeDragonRise(current, desiredDragon!);
        }
        var desiredFiles = desired;
        if (expectedRollback?.PreviousHadUnmanagedDragonRise == true)
        {
            if (currentDragon == null || desiredDragon != null)
                throw new SecurityException("Сведения о DragonRise в резервной копии не совпадают.");
            desiredFiles = IncludeDragonRise(desired, currentDragon);
        }
        var oldMap = previousFiles.Mods.ToDictionary(x => x.Name, NameComparer);
        foreach (var old in current.Mods)
            ReleaseUpdates.VerifyFile(ManagedPath(mods, old), old);
        foreach (var mod in desired.Mods)
            if (!oldMap.ContainsKey(mod.Name) && LauncherPaths.Exists(Path.Combine(mods, mod.Name)))
                throw new SecurityException("Refusing to overwrite user-owned mod: " + mod.Name);

        var newMap = desiredFiles.Mods.ToDictionary(x => x.Name, NameComparer);
        var changing = desiredFiles.Mods.Where(mod =>
            !oldMap.TryGetValue(mod.Name, out var old) ||
            !SameFile(old, mod)).ToList();
        var retiring = previousFiles.Mods.Where(old =>
            !newMap.TryGetValue(old.Name, out var next) ||
            !SameFile(old, next)).ToList();

        if (hasState && changing.Count == 0 && retiring.Count == 0 && current.ReleaseTag == desired.ReleaseTag)
            return 0;

        string id = Guid.NewGuid().ToString("N");
        string stage = Path.Combine(stateDir, "pending-" + id);
        string backupId = "backup-" + id;
        string backup = BackupPath(stateDir, backupId);
        Directory.CreateDirectory(stage);
        bool journalWritten = false;
        try
        {
            int verifiedCount = 0;
            await Parallel.ForEachAsync(changing, new ParallelOptions
            {
                CancellationToken = cancellation, MaxDegreeOfParallelism = 5
            }, async (item, token) =>
            {
                string downloaded = Path.Combine(stage, item.Name);
                await stageMissing(item, downloaded, token);
                ReleaseUpdates.VerifyFile(downloaded, item);
                using (var file = new FileStream(downloaded, FileMode.Open, FileAccess.ReadWrite, FileShare.None))
                    file.Flush(flushToDisk: true);
                progress?.Report($"Проверено {Interlocked.Increment(ref verifiedCount)}/{changing.Count}: {item.Name}");
            });
            CheckDirectory(mods);
            VerifyDragonRise(mods, stage, desiredFiles.Mods, dragonPin, sbwPin);
            foreach (var old in previousFiles.Mods) ReleaseUpdates.VerifyFile(ManagedPath(mods, old), old);
            foreach (var item in changing.Where(item => !oldMap.ContainsKey(item.Name)))
                if (LauncherPaths.Exists(Path.Combine(mods, item.Name)))
                    throw new SecurityException("Обнаружен сторонний файл: " + item.Name);
            cancellation.ThrowIfCancellationRequested();
            Directory.CreateDirectory(backup);
            foreach (var old in retiring)
            {
                string copy = Path.Combine(backup, old.Name);
                CopyDurably(Path.Combine(mods, old.Name), copy);
                ReleaseUpdates.VerifyFile(copy, old);
            }
            // Durable journal is written only after all backups are verified.
            var priorSnapshot = LauncherPaths.Exists(rollbackFile) ? ReadJson<RollbackSnapshot>(rollbackFile) : null;
            WriteAtomic(Path.Combine(stateDir, "transaction.json"), new PendingTransaction
            {
                Previous = previousFiles, Desired = desiredFiles, BackupId = backupId,
                OriginalState = adoptDragon ? current : null,
                PreviousStatePresent = hasState, PreviousRollback = priorSnapshot
            });
            journalWritten = true;
            foreach (var old in retiring)
            {
                string path = Path.Combine(mods, old.Name);
                ReleaseUpdates.VerifyFile(path, old);
                File.Delete(path);
            }
            foreach (var next in changing)
            {
                LauncherPaths.RejectLinks(Path.Combine(mods, next.Name));
                File.Move(Path.Combine(stage, next.Name), Path.Combine(mods, next.Name), false);
            }
            foreach (var mod in desiredFiles.Mods)
                ReleaseUpdates.VerifyFile(Path.Combine(mods, mod.Name), mod);
            complete?.Invoke();
            WriteAtomic(stateFile, desired);
            bool canRollback = hasState || (legacyBaseline != null && current.ReleaseTag != desired.ReleaseTag);
            if (canRollback) WriteAtomic(rollbackFile, new RollbackSnapshot
            {
                CurrentTag = desired.ReleaseTag, Previous = current, BackupId = backupId,
                PreviousHadUnmanagedDragonRise = adoptDragon
            });
            File.Delete(Path.Combine(stateDir, "transaction.json"));
            journalWritten = false;
            if (priorSnapshot != null) PruneBackup(stateDir, priorSnapshot, current);
            if (!canRollback) TryRemoveEmptyDirectory(backup);
            progress?.Report("Обновление успешно установлено. Можно запустить официальный Minecraft Launcher.");
            return changing.Count;
        }
        catch
        {
            if (journalWritten)
            {
                // If recovery also fails, leave the journal and backup intact for the next launch.
                RecoverLocked(root, stateDir);
            }
            throw;
        }
        finally
        {
            if (Directory.Exists(stage)) Directory.Delete(stage, recursive: true);
        }
    }

    private static void TryRemoveEmptyDirectory(string path)
    {
        try { Directory.Delete(path); }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    private static PackState IncludeDragonRise(PackState state, ManagedMod dragon) =>
        new() { ReleaseTag = state.ReleaseTag, Mods = new List<ManagedMod>(state.Mods) { dragon } };

    internal const string DragonRisePin = DragonRiseDelivery.Sha256;
    internal const string DragonRiseSbwPin = DragonRiseDelivery.SuperbWarfareSha256;

    internal static void VerifyDragonRise(string mods, string staging, List<ManagedMod> desired,
        string dragonPin = DragonRisePin, string sbwPin = DragonRiseSbwPin)
    {
        if (Directory.EnumerateFiles(mods, "*.jar").Select(Path.GetFileName)
            .Any(name => name != null && DragonRiseDelivery.IsDragonRise(name) &&
                !NameComparer.Equals(name, DragonRiseDelivery.Name)))
            throw new SecurityException("В профиле найдена другая версия DragonRise.");
        string dragon = Path.Combine(mods, DragonRiseDelivery.Name);
        string stagedDragon = Path.Combine(staging, DragonRiseDelivery.Name);
        bool exists = LauncherPaths.Exists(dragon);
        bool staged = LauncherPaths.Exists(stagedDragon);
        if (!exists && !staged) return;
        if ((exists && !MatchesSha256(dragon, dragonPin)) || (staged && !MatchesSha256(stagedDragon, dragonPin)))
            throw new SecurityException("Контрольная сумма DragonRise не совпадает. Установка сохранена.");
        var dependency = desired.SingleOrDefault(m => m.Name.StartsWith("superbwarfare-", StringComparison.OrdinalIgnoreCase));
        if (dependency == null) throw new SecurityException("Для DragonRise требуется проверенный Superb Warfare.");
        string dependencyInStage = Path.Combine(staging, dependency.Name);
        if (!MatchesSha256(LauncherPaths.Exists(dependencyInStage) ? dependencyInStage : Path.Combine(mods, dependency.Name), sbwPin))
            throw new SecurityException("Обновление Superb Warfare несовместимо с установленным DragonRise.");
    }

    internal static bool MatchesSha256(string path, string pin)
    {
        LauncherPaths.RejectLinks(path);
        if (!File.Exists(path)) return false;
        using var stream = File.OpenRead(path);
        return Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(stream))
            .Equals(pin, StringComparison.OrdinalIgnoreCase);
    }

    private static void PruneBackup(string stateDir, RollbackSnapshot snapshot, PackState prior)
    {
        try
        {
            Validate(snapshot.Previous);
            if (snapshot.CurrentTag != prior.ReleaseTag) return;
            string dir = BackupPath(stateDir, snapshot.BackupId);
            var current = prior.Mods.ToDictionary(m => m.Name, NameComparer);
            var files = snapshot.Previous.Mods.Where(m => !current.TryGetValue(m.Name, out var other) || !SameFile(m, other)).ToList();
            if (!Directory.Exists(dir) || Directory.EnumerateFileSystemEntries(dir).Count() != files.Count) return;
            foreach (var item in files) ReleaseUpdates.VerifyFile(Path.Combine(dir, item.Name), item);
            foreach (var item in files) File.Delete(Path.Combine(dir, item.Name));
            Directory.Delete(dir);
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
        catch (SecurityException) { }
        catch (InvalidDataException) { }
    }
}
