using System.IO.Compression;
using System.Net;
using System.Security;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace TechQuestInstaller;

// Release signatures are verified against a public key embedded in the EXE.
// No passwords, Minecraft session data, browser profiles, cookies or access tokens are read.
internal sealed record TrustedRelease(
    string Tag, string VersionId, ReleaseAsset Pack, ReleaseAsset Installer);

internal sealed record ReleaseAsset(Uri Url, long Size, string Sha256, string Sha512);

internal sealed record ManagedMod(string Name, string Sha512, long Size);
internal sealed record DownloadMod(ManagedMod Identity, Uri Url, string? Sha1);
internal sealed record BundledMod(ManagedMod Identity, byte[] Bytes);
internal sealed record ReleasePack(
    string VersionId, List<DownloadMod> Mods, List<BundledMod> BundledMods);

internal static class ReleaseUpdates
{
    private const string Repo = "Nessoro/TechQuest-Modpack";
    private const string ReleasesApi = "https://api.github.com/repos/Nessoro/TechQuest-Modpack/releases?per_page=20";
    private const string KeyResource = "TechQuest.Update.PublicKey.pem";
    private static readonly HttpClient Client = CreateClient();

    private static HttpClient CreateClient()
    {
        var client = new HttpClient(new HttpClientHandler
        {
            UseCookies = false,
            UseDefaultCredentials = false,
            AllowAutoRedirect = false
        }) { Timeout = TimeSpan.FromMinutes(5) };
        client.DefaultRequestHeaders.UserAgent.ParseAdd("TechQuest-Installer/0.3.3");
        return client;
    }

    private static bool SafeHost(Uri url, bool modDownload)
    {
        if (!url.IsAbsoluteUri || url.Scheme != Uri.UriSchemeHttps || !url.IsDefaultPort || url.UserInfo.Length > 0 || url.Fragment.Length > 0)
            return false;
        string host = url.DnsSafeHost.ToLowerInvariant();
        if (host is "api.github.com" or "github.com" or "release-assets.githubusercontent.com"
            or "objects.githubusercontent.com")
            return true;
        return modDownload && (host is "cdn.modrinth.com" or "raw.githubusercontent.com" or "maven.ftb.dev" or "mediafilez.forgecdn.net");
    }

    private static async Task<HttpResponseMessage> OpenAsync(
        Uri url, bool modDownload, CancellationToken cancellation, bool dragonRise = false)
    {
        for (int redirects = 0; redirects <= 5; redirects++)
        {
            if (!SafeHost(url, modDownload)) throw new SecurityException("Blocked download host: " + url.Host);
            using var request = new HttpRequestMessage(HttpMethod.Get, url);
            var response = await Client.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, cancellation);
            if ((int)response.StatusCode is 301 or 302 or 303 or 307 or 308)
            {
                Uri? next = response.Headers.Location;
                response.Dispose();
                if (next is null) throw new HttpRequestException("Redirect without Location");
                next = next.IsAbsoluteUri ? next : new Uri(url, next);
                if (dragonRise && !DragonRiseDelivery.AllowsRedirect(url, next))
                    throw new SecurityException("Недопустимое перенаправление при скачивании DragonRise.");
                url = next;
                continue;
            }
            if (response.IsSuccessStatusCode) return response;
            try { response.EnsureSuccessStatusCode(); }
            finally { response.Dispose(); }
        }
        throw new SecurityException("Too many download redirects");
    }

    internal static async Task<byte[]> GetLimitedAsync(Uri url, int maxBytes, CancellationToken token)
    {
        using var response = await OpenAsync(url, false, token);
        if (response.Content.Headers.ContentLength > maxBytes)
            throw new InvalidDataException("Remote metadata is too large.");
        await using var input = await response.Content.ReadAsStreamAsync(token);
        using var output = new MemoryStream();
        byte[] buffer = new byte[32768];
        int read;
        while ((read = await input.ReadAsync(buffer, token)) != 0)
        {
            if (output.Length + read > maxBytes) throw new InvalidDataException("Remote metadata size exceeded.");
            output.Write(buffer, 0, read);
        }
        return output.ToArray();
    }

    internal static async Task DownloadCheckedAsync(
        Uri url, string destination, ManagedMod expected, string? sha1, CancellationToken token)
    {
        LauncherPaths.RejectLinks(destination);
        bool dragonRise = DragonRiseDelivery.IsDragonRise(expected.Name);
        if (!SafeHost(url, true) || (dragonRise && !DragonRiseDelivery.IsPublicDownload(url)))
            throw new SecurityException("Источник файла не разрешён.");
        using var response = await OpenAsync(url, true, token, dragonRise);
        if (response.Content.Headers.ContentLength > expected.Size)
            throw new InvalidDataException("Unexpected download size");
        await using (var source = await response.Content.ReadAsStreamAsync(token))
        await using (var dest = new FileStream(destination, FileMode.CreateNew, FileAccess.Write, FileShare.None))
        {
            byte[] buffer = new byte[65536];
            long written = 0;
            int count;
            while ((count = await source.ReadAsync(buffer, token)) > 0)
            {
                written += count;
                if (written > expected.Size) throw new InvalidDataException("Download exceeds manifest size");
                await dest.WriteAsync(buffer.AsMemory(0, count), token);
            }
            if (written != expected.Size) throw new InvalidDataException("Truncated mod download");
        }
        VerifyFile(destination, expected, sha1);
    }

    internal static void VerifyFile(string path, ManagedMod mod, string? sha1 = null)
    {
        LauncherPaths.RejectLinks(path);
        if (!File.Exists(path))
            throw new SecurityException("Missing or redirected managed mod: " + mod.Name);
        var file = new FileInfo(path);
        if (file.Length != mod.Size) throw new InvalidDataException("Modified managed mod: " + mod.Name);
        using var stream = File.OpenRead(path);
        if (!SHA512.HashData(stream).AsSpan().SequenceEqual(Convert.FromHexString(mod.Sha512)))
            throw new InvalidDataException("SHA-512 mismatch: " + mod.Name);
        if (DragonRiseDelivery.IsOriginal(mod))
        {
            stream.Position = 0;
            if (!SHA256.HashData(stream).AsSpan().SequenceEqual(Convert.FromHexString(DragonRiseDelivery.Sha256)))
                throw new InvalidDataException("SHA-256 DragonRise не совпадает.");
        }
        if (sha1 != null)
        {
            stream.Position = 0;
            if (!SHA1.HashData(stream).AsSpan().SequenceEqual(Convert.FromHexString(sha1)))
                throw new InvalidDataException("SHA-1 mismatch: " + mod.Name);
        }
    }

    private static bool IsHash(string? value, int length) =>
        value is not null && value.Length == length &&
        value.All(c => (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'));

    private static bool SafeName(string value) => LauncherPaths.SafeJar(value);

    internal static bool TryVersion(string? value, out Version version)
    {
        version = new Version(0, 0, 0, 0);
        if (value is null) return false;
        if (value.StartsWith("embedded-", StringComparison.Ordinal)) value = value[9..];
        else if (value.StartsWith('v')) value = value[1..];
        if (!Regex.IsMatch(value, @"^0\.3\.3\.[1-9][0-9]{0,8}$", RegexOptions.CultureInvariant)) return false;
        version = Version.Parse(value);
        return true;
    }

    internal static bool IsNewer(string release, string installed) =>
        TryVersion(release, out var next) && TryVersion(installed, out var current) && next > current;

    private static Uri Asset(JsonElement release, string name, string tag)
    {
        var assets = release.GetProperty("assets").EnumerateArray()
            .Where(a => a.GetProperty("name").GetString() == name).ToArray();
        string expected = "https://github.com/" + Repo + "/releases/download/" + tag + "/" + name;
        if (assets.Length != 1 || assets[0].GetProperty("browser_download_url").GetString() != expected)
            throw new SecurityException("Отсутствует или подменён файл релиза: " + name);
        return new Uri(expected);
    }

    private static string ReadPublicKey()
    {
        using var stream = typeof(ReleaseUpdates).Assembly.GetManifestResourceStream(KeyResource)
            ?? throw new SecurityException("Updater public key is missing from the installer.");
        using var reader = new StreamReader(stream, Encoding.ASCII);
        return reader.ReadToEnd();
    }

    internal static void VerifySignature(byte[] content, byte[] signature, string publicKeyPem)
    {
        using var rsa = RSA.Create();
        rsa.ImportFromPem(publicKeyPem);
        if (rsa.KeySize != 3072 || signature.Length != 384 ||
            !rsa.VerifyData(content, signature, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1))
            throw new SecurityException("Update signature is invalid. No update will be installed.");
    }

    internal static void VerifyEmbeddedPublicKey()
    {
        using var rsa = RSA.Create();
        rsa.ImportFromPem(ReadPublicKey());
        if (rsa.KeySize != 3072) throw new SecurityException("Ожидается публичный ключ RSA-3072.");
    }

    internal static async Task<TrustedRelease?> CheckAsync(bool includePreview, CancellationToken token)
    {
        byte[] releases = await GetLimitedAsync(new Uri(ReleasesApi), 512 * 1024, token);
        using var doc = JsonDocument.Parse(releases);
        var candidates = doc.RootElement.EnumerateArray()
            .Where(r => !r.GetProperty("draft").GetBoolean() &&
                        (includePreview || !r.GetProperty("prerelease").GetBoolean()))
            .Select(r => (Release: r, Tag: r.GetProperty("tag_name").GetString() ?? ""))
            .Where(r => r.Tag.StartsWith('v') && TryVersion(r.Tag, out _))
            .OrderByDescending(r => Version.Parse(r.Tag[1..]));
        foreach (var (release, tag) in candidates)
        {
            var names = release.GetProperty("assets").EnumerateArray()
                .Select(a => a.GetProperty("name").GetString()).ToHashSet(StringComparer.Ordinal);
            bool manifest = names.Contains("techquest-release.json");
            bool signature = names.Contains("techquest-release.sig");
            if (!manifest && !signature) continue;
            byte[] bytes = await GetLimitedAsync(Asset(release, "techquest-release.json", tag), 16 * 1024, token);
            byte[] signed = await GetLimitedAsync(Asset(release, "techquest-release.sig", tag), 1024, token);
            string version = tag[1..];
            return ParseSignedRelease(bytes, Convert.FromBase64String(Encoding.ASCII.GetString(signed).Trim()),
                ReadPublicKey(), tag, release.GetProperty("prerelease").GetBoolean(),
                Asset(release, $"TechQuest_{version}.mrpack", tag), Asset(release, $"TechQuest_{version}.exe", tag));
        }
        return null;
    }

    internal static TrustedRelease ParseSignedRelease(byte[] bytes, byte[] signature, string publicKey,
        string tag, bool preview, Uri packUrl, Uri installerUrl)
    {
        VerifySignature(bytes, signature, publicKey);
        using var doc = JsonDocument.Parse(bytes);
        var data = doc.RootElement;
        string version = data.GetProperty("versionId").GetString() ?? "";
        if (!TryVersion(version, out var parsed) || version != parsed.ToString() || tag != "v" + version ||
            data.GetProperty("schema").GetInt32() != 2 || data.GetProperty("repository").GetString() != Repo ||
            data.GetProperty("tag").GetString() != tag || data.GetProperty("prerelease").GetBoolean() != preview)
            throw new SecurityException("Подписанный манифест не соответствует релизу.");
        return new TrustedRelease(tag, version,
            ReadAsset(data.GetProperty("pack"), packUrl, $"TechQuest_{version}.mrpack", tag, 64 * 1024 * 1024),
            ReadAsset(data.GetProperty("installer"), installerUrl, $"TechQuest_{version}.exe", tag, 250 * 1024 * 1024));
    }

    private static ReleaseAsset ReadAsset(JsonElement data, Uri url, string name, string tag, long max)
    {
        long size = data.GetProperty("size").GetInt64();
        string sha256 = data.GetProperty("sha256").GetString() ?? "";
        string sha512 = data.GetProperty("sha512").GetString() ?? "";
        if (data.GetProperty("name").GetString() != name || size <= 0 || size > max ||
            !IsHash(sha256, 64) || !IsHash(sha512, 128) ||
            url.AbsoluteUri != $"https://github.com/{Repo}/releases/download/{tag}/{name}")
            throw new SecurityException("Недопустимое описание подписанного файла: " + name);
        return new ReleaseAsset(url, size, sha256, sha512);
    }

    internal static void VerifyAsset(Stream stream, ReleaseAsset asset)
    {
        if (stream.Length != asset.Size ||
            !SHA256.HashData(stream).AsSpan().SequenceEqual(Convert.FromHexString(asset.Sha256)))
            throw new SecurityException("Размер или SHA-256 скачанного файла не совпадает.");
        stream.Position = 0;
        if (!SHA512.HashData(stream).AsSpan().SequenceEqual(Convert.FromHexString(asset.Sha512)))
            throw new SecurityException("SHA-512 скачанного файла не совпадает.");
    }

    internal static async Task<byte[]> DownloadPackAsync(TrustedRelease release, CancellationToken token)
    {
        byte[] bytes = await GetLimitedAsync(release.Pack.Url, checked((int)release.Pack.Size), token);
        using var stream = new MemoryStream(bytes, writable: false);
        VerifyAsset(stream, release.Pack);
        return bytes;
    }

    internal static ReleasePack ParsePack(Stream contents, bool requireFirstParty = false)
    {
        using var archive = new ZipArchive(contents, ZipArchiveMode.Read, leaveOpen: true);
        var entries = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var item in archive.Entries)
        {
            string path = item.FullName.TrimEnd('/');
            if (!entries.Add(path) || !path.Split('/').All(LauncherPaths.SafeComponent) ||
                ((item.ExternalAttributes >> 16) & 0xf000) == 0xa000 ||
                (item.ExternalAttributes & (int)FileAttributes.ReparsePoint) != 0)
                throw new SecurityException("Недопустимый путь в пакете.");
        }
        var entry = archive.GetEntry("modrinth.index.json")
            ?? throw new InvalidDataException("Missing modrinth.index.json");
        if (entry.Length > 16 * 1024 * 1024) throw new InvalidDataException("Pack index too large");
        using var stream = entry.Open();
        using var doc = JsonDocument.Parse(stream);
        var root = doc.RootElement;
        var deps = root.GetProperty("dependencies");
        if (root.GetProperty("game").GetString() != "minecraft" ||
            deps.GetProperty("minecraft").GetString() != "1.21.1" ||
            deps.GetProperty("neoforge").GetString() != "21.1.264")
            throw new SecurityException("Unexpected Minecraft/NeoForge version");
        string version = root.GetProperty("versionId").GetString() ?? "";
        var mods = new List<DownloadMod>();
        var unique = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var file in root.GetProperty("files").EnumerateArray())
        {
            string? side = file.GetProperty("env").GetProperty("client").GetString();
            if (side is not ("required" or "optional" or "unsupported"))
                throw new SecurityException("Недопустимое назначение файла в индексе.");
            string path = file.GetProperty("path").GetString() ?? "";
            if (!path.StartsWith("mods/", StringComparison.Ordinal) || !SafeName(path[5..]) ||
                !unique.Add(path[5..]))
                throw new SecurityException("Unsafe or duplicate mod path");
            string name = path[5..];
            if (name.StartsWith("techquest-rpg-core", StringComparison.OrdinalIgnoreCase) ||
                name.StartsWith("pmmo-", StringComparison.OrdinalIgnoreCase) ||
                name.StartsWith("project-mmo", StringComparison.OrdinalIgnoreCase))
                throw new SecurityException("Управление этим JAR запрещено: " + name);
            var hash = file.GetProperty("hashes");
            string sha512 = hash.GetProperty("sha512").GetString() ?? "";
            string? sha1 = hash.TryGetProperty("sha1", out var one) ? one.GetString() : null;
            long size = file.GetProperty("fileSize").GetInt64();
            if (!IsHash(sha512, 128) || (sha1 != null && !IsHash(sha1, 40)) ||
                size is <= 0 or > 536870912)
                throw new SecurityException("Invalid mod hashes/size");
            var downloads = file.GetProperty("downloads");
            string? url = downloads.GetArrayLength() == 1 ? downloads[0].GetString() : null;
            if (!Uri.TryCreate(url, UriKind.Absolute, out var uri) ||
                !IsManagedSource(uri, path[5..], sha512, sha1))
                throw new SecurityException("Untrusted mod URL");
            var identity = new ManagedMod(name, sha512.ToLowerInvariant(), size);
            if (DragonRiseDelivery.IsDragonRise(name) && (!DragonRiseDelivery.IsOriginal(identity) ||
                sha1 == null || side != "required" || file.GetProperty("env").GetProperty("server").GetString() != "required"))
                throw new SecurityException("В пакете указана несовместимая версия DragonRise.");
            if (side != "unsupported") mods.Add(new DownloadMod(identity, uri, sha1));
        }
        if (TryVersion(version, out var packVersion) && DragonRiseDelivery.RequiredFor(packVersion) &&
            !mods.Any(item => DragonRiseDelivery.IsOriginal(item.Identity)))
            throw new SecurityException("В пакете отсутствует обязательный DragonRise.");
        var bundled = new List<BundledMod>();
        foreach (var embedded in archive.Entries)
        {
            if (!embedded.FullName.StartsWith("overrides/mods/", StringComparison.Ordinal))
                continue;
            string name = embedded.FullName["overrides/mods/".Length..];
            // Only the declared first-party JARs are managed from overrides.
            if (name is not ("techquest-compat-1.0.0.jar" or "techquest-hybrid-warfare-0.2.9-SNAPSHOT.jar") ||
                !SafeName(name) || !unique.Add(name) ||
                embedded.Length is <= 0 or > 16 * 1024 * 1024)
                throw new SecurityException("Invalid bundled TechQuest mod");
            using var bundledStream = embedded.Open();
            using var memory = new MemoryStream();
            bundledStream.CopyTo(memory);
            byte[] data = memory.ToArray();
            if (data.LongLength != embedded.Length)
                throw new InvalidDataException("Truncated bundled TechQuest JAR");
            bundled.Add(new BundledMod(
                new ManagedMod(name, Convert.ToHexString(SHA512.HashData(data)).ToLowerInvariant(),
                    data.LongLength), data));
        }
        var hybrid = bundled.SingleOrDefault(m => m.Identity.Name.StartsWith("techquest-hybrid-warfare-", StringComparison.Ordinal));
        var digest = archive.GetEntry("overrides/TECHQUEST_HYBRID_SHA256.txt");
        if (hybrid is not null || digest is not null)
        {
            if (hybrid is null || digest is null || digest.Length > 128)
                throw new SecurityException("Отсутствует контрольная сумма Hybrid Warfare.");
            using var reader = new StreamReader(digest.Open(), Encoding.ASCII);
            if (!reader.ReadToEnd().Trim().Equals(Convert.ToHexString(SHA256.HashData(hybrid.Bytes)), StringComparison.OrdinalIgnoreCase))
                throw new SecurityException("SHA-256 Hybrid Warfare не совпадает.");
        }
        if (requireFirstParty && bundled.Count != 2)
            throw new SecurityException("В пакете отсутствуют обязательные JAR TechQuest Compatibility или Hybrid Warfare.");
        if (mods.Count == 0 || mods.Count + bundled.Count > 1000)
            throw new InvalidDataException("Invalid mod count");
        return new ReleasePack(version, mods, bundled);
    }

    internal static bool IsManagedSource(Uri uri, string name, string? sha512, string? sha1)
    {
        if (!SafeHost(uri, true) || !string.IsNullOrEmpty(uri.Query)) return false;
        if (DragonRiseDelivery.IsDragonRise(name))
            return name == DragonRiseDelivery.Name && sha512 == DragonRiseDelivery.Sha512 &&
                DragonRiseDelivery.IsPublicDownload(uri);
        return uri.Host switch
        {
            "cdn.modrinth.com" => uri.AbsolutePath.StartsWith("/data/", StringComparison.Ordinal),
            "raw.githubusercontent.com" => Regex.IsMatch(uri.AbsolutePath,
                @"^/Nessoro/TechQuest-Modpack/[a-f0-9]{40}/manual-mods/[^/]+\.jar$"),
            "github.com" => uri.AbsolutePath == "/zentixua/incoming/releases/download/v3.10.4/incoming-3.10.4.jar",
            "maven.ftb.dev" => uri.AbsolutePath is
                "/releases/dev/ftb/mods/ftb-library-neoforge/2101.1.39/ftb-library-neoforge-2101.1.39.jar" or
                "/releases/dev/ftb/mods/ftb-ultimine-neoforge/2101.1.15/ftb-ultimine-neoforge-2101.1.15.jar",
            "mediafilez.forgecdn.net" => uri.AbsolutePath == "/files/9341/971/Touhou.Little.Maid-Promaid-1.21.1-neoforge-1.3.4.1.jar" &&
                name == "Touhou.Little.Maid-Promaid-1.21.1-neoforge-1.3.4.1.jar" &&
                sha1 == "1e78a83dc97f4aea250d2264a3c4ede641b5ee29" &&
                sha512 == "4128f1cc14ed674a89ad510327099521e561350bfe521ac7c319d604111b109198cf9a0463f505ca7f392d55dd5f6cf72c2f1dff23389c03120feee4b8ac01e1",
            _ => false
        };
    }

    internal static async Task<string> DownloadInstallerAsync(
        TrustedRelease release, string baseDir, CancellationToken token)
    {
        if (!TryVersion(release.VersionId, out var version) ||
            release.VersionId != version.ToString() || release.Tag != "v" + release.VersionId)
            throw new SecurityException("Недопустимый тег установщика.");
        string dir = Path.Combine(baseDir, "verified-updates");
        LauncherPaths.RejectLinks(dir);
        Directory.CreateDirectory(dir);
        string dest = Path.Combine(dir, $"TechQuest_{release.VersionId}.exe");
        if (LauncherPaths.Exists(dest))
        {
            using var existing = File.OpenRead(dest);
            VerifyAsset(existing, release.Installer);
            return dest;
        }
        string temp = Path.Combine(dir, Guid.NewGuid().ToString("N") + ".tmp");
        try
        {
            using var response = await OpenAsync(release.Installer.Url, false, token);
            if (response.Content.Headers.ContentLength > release.Installer.Size)
                throw new InvalidDataException("Installer too large");
            await using (var source = await response.Content.ReadAsStreamAsync(token))
            await using (var target = new FileStream(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                byte[] buffer = new byte[65536];
                int count;
                long size = 0;
                while ((count = await source.ReadAsync(buffer, token)) > 0)
                {
                    size += count;
                    if (size > release.Installer.Size) throw new InvalidDataException("Installer too large");
                    await target.WriteAsync(buffer.AsMemory(0, count), token);
                }
            }
            using (var stream = File.OpenRead(temp)) VerifyAsset(stream, release.Installer);
            LauncherPaths.RejectLinks(dest);
            File.Move(temp, dest, overwrite: false);
            return dest;
        }
        finally { if (File.Exists(temp)) File.Delete(temp); }
    }
}
