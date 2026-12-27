using System.Security.Cryptography;
using System.Text;
using Gatehouse.Core.Schemas;

namespace Gatehouse.Core.Evaluation;

public sealed record AccessChange(ObjectRef Subject, string Permission, ObjectRef Resource)
{
    public override string ToString() => $"{Subject} {Permission} {Resource}";
}

/// <summary>Who gains and who loses access if one rule book replaces another.</summary>
public sealed record Impact(IReadOnlyList<AccessChange> Gained, IReadOnlyList<AccessChange> Lost, int Compared)
{
    /// <summary>
    /// Identifies exactly this list of changes for exactly these rules. Whoever publishes must quote it, so what goes
    /// live is what was looked at.
    /// </summary>
    public string ApprovalCode(Schema schema)
    {
        using var hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        void Append(string line) => hash.AppendData(Encoding.UTF8.GetBytes(line + "\n"));
        Append(schema.Text);
        foreach (var (sign, changes) in new[] { ("+", Gained), ("-", Lost) })
        {
            foreach (var line in changes.Select(c => c.ToString()).Order(StringComparer.Ordinal))
            {
                Append(sign + line);
            }
        }

        return Convert.ToHexStringLower(hash.GetHashAndReset())[..16];
    }
}

/// <summary>Works out every permission of every resource under both rule books and compares.</summary>
public static class ImpactAnalyser
{
    public static Impact Compare(Schema current, Schema proposed, IRelationshipReader reader, DateTimeOffset moment)
    {
        var unlimited = new EvaluationLimits(MaxReads: int.MaxValue);
        var before = new SubjectLister(current, reader, moment, unlimited);
        var after = new SubjectLister(proposed, reader, moment, unlimited);
        var gained = new List<AccessChange>();
        var lost = new List<AccessChange>();
        var compared = 0;

        foreach (var type in current.Types.Keys.Union(proposed.Types.Keys).Order(StringComparer.Ordinal))
        {
            var permissions = PermissionsOf(current, type).Union(PermissionsOf(proposed, type)).Order(StringComparer.Ordinal).ToList();
            foreach (var resource in permissions.Count == 0 ? [] : reader.ResourcesOfType(type))
            {
                foreach (var permission in permissions)
                {
                    var old = ListOrNobody(before, current, resource, permission);
                    var next = ListOrNobody(after, proposed, resource, permission);
                    gained.AddRange(next.Where(s => !old.Contains(s)).Select(s => new AccessChange(s, permission, resource)));
                    lost.AddRange(old.Where(s => !next.Contains(s)).Select(s => new AccessChange(s, permission, resource)));
                    compared++;
                }
            }
        }

        return new Impact(gained, lost, compared);
    }

    private static IEnumerable<string> PermissionsOf(Schema schema, string type) =>
        schema.Types.TryGetValue(type, out var definition) ? definition.Permissions.Select(p => p.Name) : [];

    private static IReadOnlySet<ObjectRef> ListOrNobody(SubjectLister lister, Schema schema, ObjectRef resource, string permission) =>
        schema.Find(resource.Type, permission) is null ? new HashSet<ObjectRef>() : lister.List(resource, permission);
}
