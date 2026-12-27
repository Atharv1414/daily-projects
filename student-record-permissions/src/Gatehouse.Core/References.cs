using System.Diagnostics.CodeAnalysis;

namespace Gatehouse.Core;

/// <summary>One thing in the system, written <c>type:id</c>, for example <c>student:s-1042</c>.</summary>
public readonly record struct ObjectRef(string Type, string Id)
{
    public const int MaxIdLength = 128;

    public static ObjectRef Parse(string text) =>
        TryParse(text, out var value) ? value : throw new FormatException($"'{text}' is not a valid reference. Expected type:id.");

    public static bool TryParse([NotNullWhen(true)] string? text, out ObjectRef value)
    {
        value = default;
        var colon = text?.IndexOf(':', StringComparison.Ordinal) ?? -1;
        if (text is null || colon <= 0)
        {
            return false;
        }

        var (type, id) = (text[..colon], text[(colon + 1)..]);
        if (!Names.IsIdentifier(type) || !Names.IsObjectId(id))
        {
            return false;
        }

        value = new ObjectRef(type, id);
        return true;
    }

    public override string ToString() => $"{Type}:{Id}";
}

/// <summary>
/// Who a relationship points at: one object (<c>user:amira</c>), or everybody who holds a relation
/// on another object (<c>group:maths#member</c>).
/// </summary>
public readonly record struct SubjectRef(ObjectRef Target, string? Relation = null)
{
    public bool IsSet => Relation is not null;

    public static SubjectRef Parse(string text) =>
        TryParse(text, out var value) ? value : throw new FormatException($"'{text}' is not a valid subject. Expected type:id or type:id#relation.");

    public static bool TryParse([NotNullWhen(true)] string? text, out SubjectRef value)
    {
        value = default;
        if (text is null)
        {
            return false;
        }

        var hash = text.IndexOf('#', StringComparison.Ordinal);
        var relation = hash < 0 ? null : text[(hash + 1)..];
        if (!ObjectRef.TryParse(hash < 0 ? text : text[..hash], out var target) || (relation is not null && !Names.IsIdentifier(relation)))
        {
            return false;
        }

        value = new SubjectRef(target, relation);
        return true;
    }

    public override string ToString() => Relation is null ? Target.ToString() : $"{Target}#{Relation}";
}

/// <summary>A stored fact: <c>student:s-1042 # tutor @ user:amira</c>, optionally with an end date.</summary>
public sealed record Relationship(ObjectRef Resource, string Relation, SubjectRef Subject, DateTimeOffset? ExpiresAt = null)
{
    /// <summary>Reads <c>student:s1#tutor@user:amira</c>.</summary>
    public static Relationship Parse(string text, DateTimeOffset? expiresAt = null)
    {
        var at = text.IndexOf('@', StringComparison.Ordinal);
        var hash = text.IndexOf('#', StringComparison.Ordinal);
        if (hash < 0 || at < hash)
        {
            throw new FormatException($"'{text}' is not a relationship. Expected resource#relation@subject.");
        }

        var relation = text[(hash + 1)..at];
        if (!Names.IsIdentifier(relation))
        {
            throw new FormatException($"'{relation}' is not a valid relation name.");
        }

        return new Relationship(ObjectRef.Parse(text[..hash]), relation, SubjectRef.Parse(text[(at + 1)..]), expiresAt);
    }

    public bool IsActiveAt(DateTimeOffset moment) => ExpiresAt is null || ExpiresAt > moment;

    public override string ToString() => $"{Resource}#{Relation}@{Subject}";
}

public static class Names
{
    public static bool IsIdentifier(string text) =>
        text.Length is > 0 and <= 64 && char.IsAsciiLetterLower(text[0]) && text.All(c => char.IsAsciiLetterLower(c) || char.IsAsciiDigit(c) || c == '_');

    /// <summary>Ids are letters, digits and a few marks. Separators used by the notation (: # @) are refused.</summary>
    public static bool IsObjectId(string text) =>
        text.Length is > 0 and <= ObjectRef.MaxIdLength && text.All(c => char.IsAsciiLetterOrDigit(c) || c is '-' or '_' or '.' or '/');
}
