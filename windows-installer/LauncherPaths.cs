using System.Security;
using System.Text.RegularExpressions;

namespace TechQuestInstaller;

internal static class LauncherPaths
{
    internal static bool SafeComponent(string name) =>
        name.Length is > 0 and <= 180 && name is not "." and not ".." &&
        !name.EndsWith('.') && !name.EndsWith(' ') &&
        !name.Any(c => char.IsControl(c) || c is '<' or '>' or ':' or '"' or '/' or '\\' or '|' or '?' or '*') &&
        !Regex.IsMatch(name.Split('.')[0].TrimEnd(), @"^(CON|CONIN\$|CONOUT\$|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³])$",
            RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

    internal static bool SafeJar(string name) => SafeComponent(name) &&
        name.EndsWith(".jar", StringComparison.OrdinalIgnoreCase);

    internal static void RejectLinks(string path)
    {
        for (string? part = Path.GetFullPath(path); part != null; part = Path.GetDirectoryName(part))
        {
            try
            {
                if ((File.GetAttributes(part) & FileAttributes.ReparsePoint) != 0)
                    throw new SecurityException("Ссылки и точки перенаправления запрещены: " + part);
            }
            catch (FileNotFoundException) { }
            catch (DirectoryNotFoundException) { }
        }
    }

    internal static bool Exists(string path)
    {
        RejectLinks(path);
        return Path.Exists(path);
    }
}
