using System.IO.Compression;
using System.Security;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using TechQuestInstaller;

static void Assert(bool test, string message)
{
    if (!test) throw new Exception("Updater test failed: " + message);
}
static ManagedMod Identity(string name, byte[] bytes) =>
    new(name, Convert.ToHexString(SHA512.HashData(bytes)).ToLowerInvariant(), bytes.Length);

static MemoryStream FakePack(params (ManagedMod identity, byte[] contents)[] mods)
{
    var stream = new MemoryStream();
    using (var zip = new ZipArchive(stream, ZipArchiveMode.Create, leaveOpen: true))
    {
        var index = new
        {
            game = "minecraft",
            versionId = "0.3.3-alpha",
            dependencies = new Dictionary<string, string> {
                ["minecraft"] = "1.21.1", ["neoforge"] = "21.1.264"
            },
            files = mods.Select(x => new
            {
                path = "mods/" + x.identity.Name,
                fileSize = x.identity.Size,
                hashes = new { sha512 = x.identity.Sha512,
                    sha1 = Convert.ToHexString(SHA1.HashData(x.contents)).ToLowerInvariant() },
                env = new { client = "required", server = "required" },
                downloads = new[] { "https://cdn.modrinth.com/data/test/fake.jar" }
            }).ToArray()
        };
        using var writer = new StreamWriter(zip.CreateEntry("modrinth.index.json").Open(), new UTF8Encoding(false));
        writer.Write(JsonSerializer.Serialize(index));
    }
    stream.Position = 0;
    return stream;
}

static void Reject<T>(Action action, string message) where T : Exception
{
    try { action(); }
    catch (T) { return; }
    throw new Exception("Updater accepted: " + message);
}

static MemoryStream DragonRisePack(bool include = true, string side = "required", string? url = null,
    int fileSize = (int)DragonRiseDelivery.Size, string sha512 = DragonRiseDelivery.Sha512,
    string version = "0.3.3.30")
{
    var stream = new MemoryStream();
    using (var zip = new ZipArchive(stream, ZipArchiveMode.Create, leaveOpen: true))
    using (var writer = new StreamWriter(zip.CreateEntry("modrinth.index.json").Open(), new UTF8Encoding(false)))
    {
        writer.Write(JsonSerializer.Serialize(new
        {
            game = "minecraft", versionId = version,
            dependencies = new Dictionary<string, string> { ["minecraft"] = "1.21.1", ["neoforge"] = "21.1.264" },
            files = new[]
            {
                new
                {
                    path = "mods/baseline.jar", fileSize = 4096,
                    hashes = new { sha1 = new string('b', 40), sha512 = new string('b', 128) },
                    env = new { client = "required", server = "required" },
                    downloads = new[] { "https://cdn.modrinth.com/data/test/baseline.jar" }
                },
                new
                {
                    path = "mods/" + DragonRiseDelivery.Name, fileSize,
                    hashes = new { sha1 = new string('a', 40), sha512 },
                    env = new { client = "required", server = side },
                    downloads = new[] { url ?? "https://github.com/TestAuthor/DragonRise/releases/download/v1.5.1/" + DragonRiseDelivery.Name }
                }
            }.Take(include ? 2 : 1).ToArray(),
        }));
    }
    stream.Position = 0;
    return stream;
}

if (args is ["--pack", var packageFile])
{
    using var package = File.OpenRead(packageFile);
    var parsed = ReleaseUpdates.ParsePack(package, requireFirstParty: true);
    Assert(ReleaseUpdates.TryVersion(parsed.VersionId, out _) && parsed.Mods.Count >= 100,
        "real pack has its four-part version and locked client mods");
    Console.WriteLine($"Distribution pack {parsed.VersionId}: {parsed.Mods.Count} verified source records, {parsed.BundledMods.Count} first-party JARs.");
    return;
}

if (args is [var action, var realPack, var profile] && action is "--install" or "--upgrade")
{
    using var package = File.OpenRead(realPack);
    var progress = new Progress<string>(Console.WriteLine);
    if (action == "--install")
    {
        Console.WriteLine("Real pinned clean installation into " + profile);
        int count = await TransactionalMods.InstallEmbeddedAsync(profile, package, () => { }, progress,
            CancellationToken.None);
        Assert(count >= 100, "real clean installation fetched the complete pack");
    }
    else
    {
        var pack = ReleaseUpdates.ParsePack(package, requireFirstParty: true);
        var baseline = TransactionalMods.MatchLegacyBaseline(profile, pack);
        Assert(baseline.ReleaseTag == "embedded-0.3.3.22", "original accepted .22 inventory authenticated");
        int count = await TransactionalMods.ApplyPackAsync(profile, pack, "embedded-" + pack.VersionId, progress,
            CancellationToken.None, initial: true, legacyBaseline: baseline);
        Assert(count <= 2, "accepted .22 profile keeps all unchanged JARs");
        int restored = await TransactionalMods.RollbackAsync(profile, progress, CancellationToken.None);
        Assert(restored == count && TransactionalMods.GetInstalled(profile)?.ReleaseTag == baseline.ReleaseTag,
            "verified real profile restored");
        Console.WriteLine($"Real .22 upgrade and rollback succeeded; fetched {count} changed JARs.");
    }
    foreach (var mod in TransactionalMods.GetInstalled(profile)!.Mods)
        ReleaseUpdates.VerifyFile(Path.Combine(profile, "mods", mod.Name), mod);
    return;
}

using (var dragonPack = DragonRisePack())
    Assert(ReleaseUpdates.ParsePack(dragonPack).Mods.Single(item => DragonRiseDelivery.IsDragonRise(item.Identity.Name)).Identity.Size == DragonRiseDelivery.Size,
        "exact mandatory DragonRise release index");
using (var dragonPack = DragonRisePack(include: false))
    Reject<SecurityException>(() => ReleaseUpdates.ParsePack(dragonPack), "mandatory DragonRise omitted");
foreach (string version in new[] { "0.3.3.22", "0.3.3.23", "0.3.3.26", "0.3.3.27", "0.3.3.28", "0.3.3.29" })
{
    using var historical = DragonRisePack(include: false, version: version);
    Assert(ReleaseUpdates.ParsePack(historical).VersionId == version, "historical package " + version);
}
foreach (string version in new[] { "0.3.3.24", "0.3.3.25", "0.3.3.31" })
{
    using var mandatory = DragonRisePack(include: false, version: version);
    Reject<SecurityException>(() => ReleaseUpdates.ParsePack(mandatory), "mandatory DragonRise omitted from " + version);
}
using (var dragonPack = DragonRisePack(side: "optional"))
    Reject<SecurityException>(() => ReleaseUpdates.ParsePack(dragonPack), "server marked optional");
using (var dragonPack = DragonRisePack(sha512: new string('f', 128)))
    Reject<SecurityException>(() => ReleaseUpdates.ParsePack(dragonPack), "wrong original SHA-512");
using (var dragonPack = DragonRisePack(url: "https://mediafilez.forgecdn.net/files/9208/25/" + DragonRiseDelivery.Name))
    Reject<SecurityException>(() => ReleaseUpdates.ParsePack(dragonPack), "unapproved CurseForge CDN");
using (var dragonPack = DragonRisePack(fileSize: 1))
    Reject<SecurityException>(() => ReleaseUpdates.ParsePack(dragonPack), "wrong original size");

ReleaseUpdates.VerifyEmbeddedPublicKey();
Assert(ReleaseUpdates.IsNewer("v0.3.3.100", "embedded-0.3.3.99"), "numeric versions");
Assert(!ReleaseUpdates.IsNewer("v0.3.3.22", "embedded-0.3.3.23"), "no downgrade");
foreach (string path in new[] { "nul.jar", "COM1.jar", "mod:stream.jar", "other\\mod.jar", "test.jar " })
    Assert(!LauncherPaths.SafeJar(path), "forbidden Windows filename: " + path);

// Signature verifier rejects tampering without installing anything.
using (var rsa = RSA.Create(3072))
{
    byte[] payload = Encoding.UTF8.GetBytes("release manifest");
    string publicKey = rsa.ExportRSAPublicKeyPem();
    byte[] sig = rsa.SignData(payload, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
    ReleaseUpdates.VerifySignature(payload, sig, publicKey);
    payload[0] ^= 1;
    bool rejected = false;
    try { ReleaseUpdates.VerifySignature(payload, sig, publicKey); }
    catch (SecurityException) { rejected = true; }
    Assert(rejected, "tampered release signature must fail closed");

    var content = Encoding.UTF8.GetBytes("release file");
    var sha256 = Convert.ToHexString(SHA256.HashData(content));
    var sha512 = Convert.ToHexString(SHA512.HashData(content));
    byte[] manifest = JsonSerializer.SerializeToUtf8Bytes(new
    {
        schema = 2, repository = "Nessoro/TechQuest-Modpack", tag = "v0.3.3.23", versionId = "0.3.3.23",
        prerelease = false,
        pack = new { name = "TechQuest_0.3.3.23.mrpack", size = content.Length, sha256, sha512 },
        installer = new { name = "TechQuest_0.3.3.23.exe", size = content.Length, sha256, sha512 }
    });
    byte[] manifestSig = rsa.SignData(manifest, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
    const string prefix = "https://github.com/Nessoro/TechQuest-Modpack/releases/download/v0.3.3.23/";
    var packUrl = new Uri(prefix + "TechQuest_0.3.3.23.mrpack");
    var exeUrl = new Uri(prefix + "TechQuest_0.3.3.23.exe");
    TrustedRelease Verify(string tag, bool preview, byte[] signature, Uri? url = null) =>
        ReleaseUpdates.ParseSignedRelease(manifest, signature, publicKey, tag, preview, url ?? packUrl, exeUrl);
    var release = Verify("v0.3.3.23", false, manifestSig);
    using var artifact = new MemoryStream(content);
    ReleaseUpdates.VerifyAsset(artifact, release.Pack);
    artifact.Position = 0;
    Reject<SecurityException>(() => ReleaseUpdates.VerifyAsset(artifact, release.Pack with { Sha512 = new string('f', 128) }),
        "invalid SHA-512 with matching SHA-256");
    Reject<SecurityException>(() => Verify("v0.3.3.23", false, Array.Empty<byte>()), "unsigned release");
    Reject<SecurityException>(() => Verify("v0.3.3.23", true, manifestSig), "rewritten channel");
    Reject<SecurityException>(() => Verify("v0.3.3.25", false, manifestSig), "rewritten tag");
    Reject<SecurityException>(() => Verify("v0.3.3.23", false, manifestSig, new Uri("https://github.com/elsewhere")),
        "rewritten asset origin");
}

string root = Path.Combine(Path.GetTempPath(), "techquest-update-test-" + Guid.NewGuid().ToString("N"));
Directory.CreateDirectory(root);
try
{
    string mods = Path.Combine(root, "mods");
    Directory.CreateDirectory(mods);
    Directory.CreateDirectory(Path.Combine(root, "saves", "my-world"));
    Directory.CreateDirectory(Path.Combine(root, "config"));
    File.WriteAllText(Path.Combine(root, "saves", "my-world", "level.dat"), "player-world");
    File.WriteAllText(Path.Combine(root, "config", "user.toml"), "private-user-settings");
    File.WriteAllText(Path.Combine(root, "options.txt"), "private-user-options");
    File.WriteAllText(Path.Combine(mods, "manual.jar"), "user-installed-mod");

    var oldBytes = Encoding.UTF8.GetBytes("old-mod-bytes");
    var sameBytes = Encoding.UTF8.GetBytes("unchanged-mod");
    var newBytes = Encoding.UTF8.GetBytes("replacement-mod");
    var old = Identity("old.jar", oldBytes);
    var same = Identity("same.jar", sameBytes);
    var next = Identity("next.jar", newBytes);
    File.WriteAllBytes(Path.Combine(mods, old.Name), oldBytes);
    File.WriteAllBytes(Path.Combine(mods, same.Name), sameBytes);
    using (var pack = FakePack((old, oldBytes), (same, sameBytes)))
        TransactionalMods.RecordInitialInstallation(root, pack);

    var start = TransactionalMods.GetInstalled(root)!;
    Assert(start.Mods.Count == 2, "initial managed state");
    File.Delete(Path.Combine(mods, same.Name));
    int repaired = await TransactionalMods.RestoreMissingForTestsAsync(
        root, start.Mods, (file, path, ct) =>
        {
            Assert(file.Name == same.Name, "restore should fetch only missing managed JAR");
            File.WriteAllBytes(path, sameBytes);
            return Task.CompletedTask;
        }, CancellationToken.None);
    Assert(repaired == 1, "one missing managed JAR restored");
    Assert(File.ReadAllBytes(Path.Combine(mods, same.Name)).SequenceEqual(sameBytes),
        "restoration has verified bytes");
    bool userModifiedRejected = false;
    File.WriteAllText(Path.Combine(mods, same.Name), "manually changed mod");
    try
    {
        await TransactionalMods.RestoreMissingForTestsAsync(root, start.Mods,
            (file, path, ct) => throw new Exception("unexpected fetch"), CancellationToken.None);
    }
    catch (InvalidDataException) { userModifiedRejected = true; }
    Assert(userModifiedRejected, "repair refuses to overwrite modified JAR");
    Assert(File.ReadAllText(Path.Combine(mods, same.Name)) == "manually changed mod",
        "modified JAR remains untouched");
    File.WriteAllBytes(Path.Combine(mods, same.Name), sameBytes);
    Assert(!start.Mods.Any(x => x.Name == "manual.jar"), "unmanaged mod is not tracked");

    var desired = new PackState { ReleaseTag = "v0.3.3-micro3-preview", Mods = new() { same, next } };
    bool failed = false;
    try
    {
        await TransactionalMods.ApplyForTestsAsync(root, desired,
            (item, path, ct) => throw new IOException("controlled download failure"),
            CancellationToken.None);
    }
    catch (IOException) { failed = true; }
    Assert(failed, "download failure was exercised");
    Assert(File.Exists(Path.Combine(mods, "old.jar")), "old mod survives staged download failure");
    Assert(TransactionalMods.GetInstalled(root)!.ReleaseTag == start.ReleaseTag,
        "failed update has no state mutation");

    try
    {
        await TransactionalMods.ApplyForTestsAsync(root, desired, (item, path, ct) =>
        {
            File.WriteAllBytes(path, new byte[newBytes.Length]);
            return Task.CompletedTask;
        }, CancellationToken.None);
        throw new Exception("Corrupted download was accepted");
    }
    catch (InvalidDataException) { }
    Assert(TransactionalMods.GetInstalled(root)!.ReleaseTag == start.ReleaseTag &&
        !File.Exists(Path.Combine(mods, next.Name)), "same-sized corrupted download leaves the installation intact");

    File.WriteAllText(Path.Combine(mods, next.Name), "local third-party collision");
    try
    {
        await TransactionalMods.ApplyForTestsAsync(root, desired,
            (_, _, _) => throw new Exception("download of a colliding path"), CancellationToken.None);
        throw new Exception("Unmanaged collision was accepted");
    }
    catch (SecurityException) { }
    Assert(File.ReadAllText(Path.Combine(mods, next.Name)) == "local third-party collision",
        "unmanaged collision remains unchanged");
    File.Delete(Path.Combine(mods, next.Name));

    int changed = await TransactionalMods.ApplyForTestsAsync(root, desired,
        (item, path, ct) =>
        {
            if (item.Name != next.Name) throw new Exception("unexpected download");
            File.WriteAllBytes(path, newBytes);
            return Task.CompletedTask;
        }, CancellationToken.None);
    Assert(changed == 1, "only one changed mod downloaded");
    Assert(!File.Exists(Path.Combine(mods, "old.jar")), "retired managed mod removed");
    Assert(File.ReadAllBytes(Path.Combine(mods, "next.jar")).SequenceEqual(newBytes),
        "new managed mod installed");
    Assert(TransactionalMods.GetInstalled(root)!.ReleaseTag == desired.ReleaseTag,
        "state advanced after successful transaction");

    int restored = await TransactionalMods.RollbackAsync(root, null, CancellationToken.None);
    Assert(restored == 1, "rollback restored old mod");
    Assert(File.ReadAllBytes(Path.Combine(mods, "old.jar")).SequenceEqual(oldBytes),
        "old bytes restored");
    Assert(!File.Exists(Path.Combine(mods, "next.jar")), "new managed mod removed by rollback");
    Assert(TransactionalMods.GetInstalled(root)!.ReleaseTag == start.ReleaseTag,
        "rollback state restored");

    // Simulate a hard crash after journal creation and partial deletion.
    string stateDir = Path.Combine(root, ".techquest");
    string id = "backup-" + Guid.NewGuid().ToString("N");
    string backup = Path.Combine(stateDir, "backups", id);
    Directory.CreateDirectory(backup);
    File.Copy(Path.Combine(mods, "old.jar"), Path.Combine(backup, "old.jar"));
    File.WriteAllText(Path.Combine(stateDir, "transaction.json"),
        JsonSerializer.Serialize(new PendingTransaction
        {
            Previous = start, Desired = desired, BackupId = id
        }));
    File.Delete(Path.Combine(mods, "old.jar"));
    File.WriteAllBytes(Path.Combine(mods, "next.jar"), Encoding.UTF8.GetBytes("user-replaced-file"));
    bool unsafeRecoveryBlocked = false;
    try { TransactionalMods.RecoverPending(root); }
    catch (InvalidDataException) { unsafeRecoveryBlocked = true; }
    catch (SecurityException) { unsafeRecoveryBlocked = true; }
    Assert(unsafeRecoveryBlocked, "crash recovery refuses to delete unexpected user bytes");
    Assert(File.ReadAllText(Path.Combine(mods, "next.jar")) == "user-replaced-file",
        "unexpected user file preserved");
    File.WriteAllBytes(Path.Combine(mods, "next.jar"), newBytes);
    TransactionalMods.RecoverPending(root);
    Assert(File.Exists(Path.Combine(mods, "old.jar")), "journal recovery restored the mod");
    Assert(!File.Exists(Path.Combine(mods, "next.jar")), "journal recovery removed partial update");
    Assert(!File.Exists(Path.Combine(stateDir, "transaction.json")), "journal cleared after recovery");

    Assert(File.ReadAllText(Path.Combine(root, "saves", "my-world", "level.dat")) == "player-world",
        "save data preserved");
    Assert(File.ReadAllText(Path.Combine(root, "config", "user.toml")) == "private-user-settings",
        "user config preserved");
    Assert(File.ReadAllText(Path.Combine(root, "options.txt")) == "private-user-options",
        "player options preserved");
    Assert(File.ReadAllText(Path.Combine(mods, "manual.jar")) == "user-installed-mod",
        "unmanaged local mods preserved");

    // The first-party techquest-compat JAR is inside mrpack overrides, not its download list.
    using (var compatPack = FakePack((old, oldBytes)))
    {
        using (var zip = new ZipArchive(compatPack, ZipArchiveMode.Update, leaveOpen: true))
        {
            using var outStream = zip.CreateEntry("overrides/mods/techquest-compat-1.0.0.jar").Open();
            outStream.Write(Encoding.UTF8.GetBytes("trusted-compat-fixture"));
        }
        compatPack.Position = 0;
        var unpacked = ReleaseUpdates.ParsePack(compatPack);
        Assert(unpacked.BundledMods.Count == 1 &&
               unpacked.BundledMods[0].Identity.Name == "techquest-compat-1.0.0.jar",
               "first-party bundled compatibility JAR is tracked");
    }

    using (var malformed = new MemoryStream())
    {
        using (var zip = new ZipArchive(malformed, ZipArchiveMode.Create, leaveOpen: true))
        {
            using var writer = new StreamWriter(zip.CreateEntry("modrinth.index.json").Open());
            writer.Write("""
                {"game":"minecraft","versionId":"0.3.3-alpha",
                "dependencies":{"minecraft":"1.21.1","neoforge":"21.1.264"},
                "files":[{"path":"mods/../../steal.jar","fileSize":10,
                "env":{"client":"required"},"hashes":{"sha512":"aaa"},
                "downloads":["https://evil.example/steal.jar"]}]}
                """);
        }
        malformed.Position = 0;
        bool blocked = false;
        try { ReleaseUpdates.ParsePack(malformed); }
        catch (SecurityException) { blocked = true; }
        Assert(blocked, "pack path traversal rejected");
    }

    string clean = Path.Combine(root, "clean");
    string cleanMods = Path.Combine(clean, "mods");
    Directory.CreateDirectory(cleanMods);
    string cleanState = Path.Combine(clean, ".techquest");
    string initialBackup = "backup-" + Guid.NewGuid().ToString("N");
    Directory.CreateDirectory(Path.Combine(cleanState, "backups", initialBackup));
    var initial = new PackState { ReleaseTag = "embedded-0.3.3.23", Mods = new() { next } };
    File.WriteAllText(Path.Combine(cleanState, "transaction.json"), JsonSerializer.Serialize(new PendingTransaction
    {
        Previous = new PackState(), Desired = initial, BackupId = initialBackup, PreviousStatePresent = false
    }));
    File.WriteAllBytes(Path.Combine(cleanMods, next.Name), newBytes);
    File.WriteAllText(Path.Combine(clean, "options.txt"), "key_key.jump:key.keyboard.z");
    TransactionalMods.RecoverPending(clean);
    Assert(!File.Exists(Path.Combine(cleanMods, next.Name)) && TransactionalMods.GetInstalled(clean) == null,
        "interrupted first installation leaves no ownership state or partial JAR");
    int installed = await TransactionalMods.ApplyForTestsAsync(clean, initial, (_, path, _) =>
    {
        File.WriteAllBytes(path, newBytes);
        return Task.CompletedTask;
    }, CancellationToken.None, initial: true);
    Assert(installed == 1 && TransactionalMods.GetInstalled(clean)!.ReleaseTag == initial.ReleaseTag,
        "clean install after recovery");
    Assert(File.ReadAllText(Path.Combine(clean, "options.txt")) == "key_key.jump:key.keyboard.z", "keybindings survive");

    string legacy = Path.Combine(root, "legacy");
    string legacyMods = Path.Combine(legacy, "mods");
    Directory.CreateDirectory(legacyMods);
    File.WriteAllBytes(Path.Combine(legacyMods, old.Name), oldBytes);
    File.WriteAllBytes(Path.Combine(legacyMods, same.Name), sameBytes);
    Directory.CreateDirectory(Path.Combine(legacy, "XaeroWorldMap"));
    File.WriteAllText(Path.Combine(legacy, "XaeroWorldMap", "region.dat"), "player-map");
    File.WriteAllText(Path.Combine(legacy, "options.txt"), "soundCategory_master:0.42\ngraphicsMode:1");
    File.WriteAllText(Path.Combine(legacyMods, "manual.jar"), "third party");
    var oldState = new PackState { ReleaseTag = "embedded-0.3.3.22", Mods = new() { old, same } };
    Assert(await TransactionalMods.ApplyForTestsAsync(legacy, desired, (item, path, _) =>
    {
        Assert(item.Name == next.Name, "legacy transition downloads only the changed file");
        File.WriteAllBytes(path, newBytes);
        return Task.CompletedTask;
    }, CancellationToken.None, initial: true, legacyBaseline: oldState) == 1, "verified legacy transition");
    Assert(await TransactionalMods.RollbackAsync(legacy, null, CancellationToken.None) == 1 &&
        TransactionalMods.GetInstalled(legacy)!.ReleaseTag == oldState.ReleaseTag, "rollback to legacy version");
    Assert(File.ReadAllText(Path.Combine(legacy, "options.txt")) == "soundCategory_master:0.42\ngraphicsMode:1" &&
        File.ReadAllText(Path.Combine(legacy, "XaeroWorldMap", "region.dat")) == "player-map" &&
        File.ReadAllText(Path.Combine(legacyMods, "manual.jar")) == "third party", "legacy player data preserved");

    string dragonPath = Path.Combine(legacyMods, "dragonrise_reforge-1.5.1-release.jar");
    var sbw = Identity("superbwarfare-pinned.jar", newBytes);
    string sbwPath = Path.Combine(legacyMods, sbw.Name);
    File.WriteAllBytes(dragonPath, oldBytes);
    File.WriteAllBytes(sbwPath, newBytes);
    string dragonHash = Convert.ToHexString(SHA256.HashData(oldBytes));
    string sbwHash = Convert.ToHexString(SHA256.HashData(newBytes));
    TransactionalMods.VerifyDragonRise(legacyMods, legacy, new() { sbw }, dragonHash, sbwHash);
    File.WriteAllBytes(Path.Combine(legacy, sbw.Name), sameBytes);
    Reject<SecurityException>(() => TransactionalMods.VerifyDragonRise(legacyMods, legacy,
        new() { sbw }, dragonHash, sbwHash), "incompatible replacement Superb Warfare");
    Assert(File.ReadAllBytes(dragonPath).SequenceEqual(oldBytes), "verified local DragonRise bytes preserved");

    var managedDragon = Identity(DragonRiseDelivery.Name, oldBytes);
    var requiredDragon = new PackState { ReleaseTag = "embedded-0.3.3.25", Mods = new() { managedDragon, sbw } };
    var optionalDragon = new PackState { ReleaseTag = "embedded-0.3.3.23", Mods = new() { sbw } };
    string dragonRoot = Path.Combine(root, "dragon-managed-transition");
    string dragonMods = Path.Combine(dragonRoot, "mods");
    Directory.CreateDirectory(dragonMods);
    File.WriteAllText(Path.Combine(dragonRoot, "options.txt"), "existing custom home");
    Task DownloadDragonFixture(ManagedMod item, string path, CancellationToken _)
    {
        File.WriteAllBytes(path, item.Name == managedDragon.Name ? oldBytes : newBytes);
        return Task.CompletedTask;
    }
    Assert(await TransactionalMods.ApplyForTestsAsync(dragonRoot, optionalDragon, DownloadDragonFixture,
        CancellationToken.None, initial: true, dragonPin: dragonHash, sbwPin: sbwHash) == 1, "old profile installed");
    Assert(await TransactionalMods.ApplyForTestsAsync(dragonRoot, requiredDragon, DownloadDragonFixture,
        CancellationToken.None, dragonPin: dragonHash, sbwPin: sbwHash) == 1, "DragonRise automatically downloaded");
    string managedDragonPath = Path.Combine(dragonMods, managedDragon.Name);
    Assert(File.ReadAllBytes(managedDragonPath).SequenceEqual(oldBytes), "original downloaded at its pinned identity");
    await TransactionalMods.RollbackAsync(dragonRoot, null, CancellationToken.None, dragonHash, sbwHash);
    Assert(!File.Exists(managedDragonPath), "rollback restores the old profile which had no DragonRise");
    File.WriteAllBytes(managedDragonPath, oldBytes);
    try
    {
        await TransactionalMods.ApplyForTestsAsync(dragonRoot, requiredDragon,
            (_, _, _) => throw new Exception("existing original must not be downloaded"), CancellationToken.None,
            dragonPin: dragonHash, sbwPin: sbwHash, complete: () => throw new IOException("fixture interruption"));
        throw new Exception("could not exercise the rollback journal");
    }
    catch (IOException) { }
    Assert(File.ReadAllBytes(managedDragonPath).SequenceEqual(oldBytes) &&
        TransactionalMods.GetInstalled(dragonRoot)!.Mods.Count == 1,
        "failed promotion restores ownership and preserves original");
    Assert(await TransactionalMods.ApplyForTestsAsync(dragonRoot, requiredDragon,
        (_, _, _) => throw new Exception("existing original must not be downloaded"), CancellationToken.None,
        dragonPin: dragonHash, sbwPin: sbwHash) == 0, "promotion reuses existing original");
    Assert(TransactionalMods.GetInstalled(dragonRoot)!.Mods.Count == 2, "original tracked as mandatory");
    Assert(await TransactionalMods.RollbackAsync(dragonRoot, null, CancellationToken.None, dragonHash, sbwHash) == 0 &&
        TransactionalMods.GetInstalled(dragonRoot)!.Mods.Count == 1, "rollback restores unmanaged ownership");
    Assert(File.ReadAllBytes(managedDragonPath).SequenceEqual(oldBytes) &&
        File.ReadAllText(Path.Combine(dragonRoot, "options.txt")) == "existing custom home",
        "original and user options survive adoption and rollback");

    if (!OperatingSystem.IsWindows())
    {
        string link = Path.Combine(root, "unsafe-link");
        Directory.CreateSymbolicLink(link, legacy);
        Reject<SecurityException>(() => LauncherPaths.RejectLinks(Path.Combine(link, "mods", "old.jar")),
            "symlink in a profile ancestor");
    }
    Console.WriteLine("Updater tests passed: clean and legacy installs, signatures, differential updates, corruption, rollback, crash recovery, DragonRise, player data and paths.");
}
finally
{
    Directory.Delete(root, recursive: true);
}
