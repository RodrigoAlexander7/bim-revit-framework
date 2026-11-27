using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;

namespace KipuBim.Connector.Projects;

/// <summary>Reglas del identificador de proyecto y de las versiones (mismas que el backend).</summary>
public static partial class ProjectRules
{
    [GeneratedRegex("^[a-z0-9][a-z0-9-]{1,62}$")]
    private static partial Regex IdPattern();

    [GeneratedRegex("^v(\\d+)$", RegexOptions.IgnoreCase)]
    private static partial Regex VersionPattern();

    [GeneratedRegex("[^a-z0-9]+")]
    private static partial Regex NonAlnum();

    public static bool IsValidId(string? id) => id is not null && IdPattern().IsMatch(id);

    /// <summary>"Edificio Cayma Nº 3" → "edificio-cayma-n-3".</summary>
    public static string Slugify(string text)
    {
        var decomposed = text.Normalize(NormalizationForm.FormD);
        var sb = new StringBuilder(decomposed.Length);
        foreach (var c in decomposed)
            if (CharUnicodeInfo.GetUnicodeCategory(c) != UnicodeCategory.NonSpacingMark) sb.Append(c);
        var slug = NonAlnum().Replace(sb.ToString().ToLowerInvariant(), "-").Trim('-');
        return slug.Length > 63 ? slug[..63].TrimEnd('-') : slug;
    }

    /// <summary>Siguiente versión sugerida: [] → v1, [v1] → v2, [v1, v3] → v4.</summary>
    public static string NextVersion(IEnumerable<string> existing)
    {
        var max = existing
            .Select(v => VersionPattern().Match(v))
            .Where(m => m.Success)
            .Select(m => int.Parse(m.Groups[1].Value, CultureInfo.InvariantCulture))
            .DefaultIfEmpty(0)
            .Max();
        return $"v{max + 1}";
    }
}
