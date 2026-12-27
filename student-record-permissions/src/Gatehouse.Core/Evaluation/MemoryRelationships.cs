using System.Runtime.InteropServices;

namespace Gatehouse.Core.Evaluation;

/// <summary>Relationships in memory, indexed both ways. Used by policy tests and by the impact preview.</summary>
public sealed class MemoryRelationships : IRelationshipReader
{
    private readonly Dictionary<(ObjectRef Resource, string Relation), List<StoredSubject>> _forward = [];
    private readonly Dictionary<(SubjectRef Subject, string Type, string Relation), List<StoredResource>> _backward = [];
    private readonly Dictionary<string, HashSet<ObjectRef>> _resources = new(StringComparer.Ordinal);

    public MemoryRelationships(IEnumerable<Relationship> relationships)
    {
        foreach (var item in relationships)
        {
            Add(item);
        }
    }

    public int Count { get; private set; }

    public StoredSubject? Find(ObjectRef resource, string relation, SubjectRef subject)
    {
        foreach (var stored in Forward(resource, relation))
        {
            if (stored.Subject == subject)
            {
                return stored;
            }
        }

        return null;
    }

    public IReadOnlyList<StoredSubject> Subjects(ObjectRef resource, string relation, bool setsOnly)
    {
        var all = Forward(resource, relation);
        return setsOnly && all.Exists(s => !s.Subject.IsSet) ? all.FindAll(s => s.Subject.IsSet) : all;
    }

    public IReadOnlyList<StoredResource> Resources(SubjectRef subject, string resourceType, string relation) =>
        _backward.TryGetValue((subject, resourceType, relation), out var list) ? list : [];

    public IReadOnlyCollection<ObjectRef> ResourcesOfType(string type) =>
        _resources.TryGetValue(type, out var set) ? set : [];

    private void Add(Relationship item)
    {
        ref var forward = ref CollectionsMarshal.GetValueRefOrAddDefault(_forward, (item.Resource, item.Relation), out _);
        (forward ??= []).Add(new StoredSubject(item.Subject, item.ExpiresAt));
        ref var backward = ref CollectionsMarshal.GetValueRefOrAddDefault(_backward, (item.Subject, item.Resource.Type, item.Relation), out _);
        (backward ??= []).Add(new StoredResource(item.Resource, item.ExpiresAt));
        ref var ofType = ref CollectionsMarshal.GetValueRefOrAddDefault(_resources, item.Resource.Type, out _);
        (ofType ??= []).Add(item.Resource);
        Count++;
    }

    private List<StoredSubject> Forward(ObjectRef resource, string relation) =>
        _forward.TryGetValue((resource, relation), out var list) ? list : [];
}
