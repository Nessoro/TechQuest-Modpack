using System.Text.RegularExpressions;

namespace TechQuestInstaller;

internal static class DragonRiseDelivery
{
    internal const string Name = "dragonrise_reforge-1.5.1-release.jar";
    internal const long Size = 42645288;
    internal const string Sha256 = "80ef4546d78bd7e0d5733ace4aa32448dc3c899905aaedfa2cf0c706538397f9";
    internal const string Sha512 = "ed3081e59a4477f0629e7207d855752c9c5092e70b9cd0a2bc9b965dfb04f353b45c6b840d6b6326253ccfe0fc15b19ef20798012bb4ce16a08bc46d967a8162";
    internal const string SuperbWarfareSha256 = "c06b4da8258adbc7d623c5c8e36ffc642c28831ddf6c9aa9c05c10dd18997490";

    // .24 and .25 were mandatory-source candidates. .26–.29 use the earlier layout.
    internal static bool RequiredFor(Version version) =>
        version is { Major: 0, Minor: 3, Build: 3, Revision: 24 or 25 or >= 30 };

    internal static bool IsDragonRise(string name) =>
        name.StartsWith("dragonrise", StringComparison.OrdinalIgnoreCase);

    internal static bool IsOriginal(ManagedMod file) =>
        file.Name == Name && file.Size == Size && file.Sha512.Equals(Sha512, StringComparison.OrdinalIgnoreCase);

    internal static bool IsPublicDownload(Uri uri)
    {
        if (!uri.IsAbsoluteUri || uri.Scheme != Uri.UriSchemeHttps || !uri.IsDefaultPort ||
            uri.UserInfo.Length != 0 || uri.Query.Length != 0 || uri.Fragment.Length != 0) return false;
        string file = Regex.Escape(Name) + "$";
        const string component = @"[A-Za-z0-9_-][A-Za-z0-9._-]*";
        return uri.Host switch
        {
            "cdn.modrinth.com" => Regex.IsMatch(uri.AbsolutePath, @"^/data/[A-Za-z0-9]+/versions/[A-Za-z0-9]+/" + file),
            "github.com" => Regex.IsMatch(uri.AbsolutePath, $@"^/{component}/{component}/releases/download/{component}/" + file),
            _ => false
        };
    }

    internal static bool AllowsRedirect(Uri current, Uri next) =>
        (current.Host is "github.com" or "release-assets.githubusercontent.com" or "objects.githubusercontent.com") &&
        (next.Host is "release-assets.githubusercontent.com" or "objects.githubusercontent.com");
}
