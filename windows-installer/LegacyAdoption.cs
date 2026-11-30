using System.Security;
using System.Text.Json;

namespace TechQuestInstaller;

internal static partial class TransactionalMods
{
    internal static PackState MatchLegacyBaseline(string root, ReleasePack embedded)
    {
        root = CanonicalRoot(root);
        string mods = Path.Combine(root, "mods");
        CheckDirectory(mods);
        SecurityException baselineError;
        try { return MatchAccepted03322(mods); }
        catch (SecurityException ex) { baselineError = ex; }

        var expected = Identities(embedded);
        var matching = new List<ManagedMod>();
        foreach (var item in expected)
        {
            string path = ManagedPath(mods, item);
            if (!LauncherPaths.Exists(path)) continue;
            ReleaseUpdates.VerifyFile(path, item);
            matching.Add(item);
        }
        if (matching.Count < Math.Max(3, (int)Math.Ceiling(expected.Count * 0.75)))
            throw new SecurityException("Не удалось подтвердить существующую установку TechQuest.", baselineError);
        return new PackState { ReleaseTag = "embedded-" + embedded.VersionId, Mods = matching };
    }

    // Older installers did not record ownership. The only historical inventory
    // accepted here comes from the owner's exact .22 CI artifacts.
    internal static PackState MatchAccepted03322(string mods)
    {
        CheckDirectory(mods);
        using var stream = typeof(TransactionalMods).Assembly.GetManifestResourceStream("TechQuest.Legacy.03322.json")
            ?? throw new InvalidDataException("Отсутствует проверенный список файлов TechQuest 0.3.3.22.");
        using var doc = JsonDocument.Parse(stream);
        var state = new PackState { ReleaseTag = "embedded-0.3.3.22" };
        foreach (var row in doc.RootElement.GetProperty("mods").EnumerateArray())
        {
            string name = row.GetProperty("name").GetString()!;
            bool found = false;
            foreach (var variant in row.GetProperty("variants").EnumerateArray())
            {
                var candidate = new ManagedMod(name, variant.GetProperty("sha512").GetString()!,
                    variant.GetProperty("size").GetInt64());
                string path = ManagedPath(mods, candidate);
                if (!LauncherPaths.Exists(path)) break;
                try { ReleaseUpdates.VerifyFile(path, candidate); }
                catch (InvalidDataException) { continue; }
                state.Mods.Add(candidate);
                found = true;
                break;
            }
            if (!found) throw new SecurityException("Не удалось подтвердить установленную сборку. Файл отличается или отсутствует: " + name);
        }
        Validate(state);
        return state;
    }
}
