using Gatehouse.Core.Schemas;

namespace Gatehouse.Core.Evaluation;

/// <summary>
/// Answers "which students may this person see?" by walking backwards from the person. The walk ignores
/// <c>&amp;</c> and <c>-</c>, so it can only find too much; every candidate is then checked properly.
/// </summary>
public sealed class ResourceLister
{
    private readonly Schema _schema;
    private readonly IRelationshipReader _reader;
    private readonly Dictionary<MemberKey, List<Step>> _steps = [];

    public ResourceLister(Schema schema, IRelationshipReader reader)
    {
        _schema = schema;
        _reader = reader;
        foreach (var type in schema.Types.Values)
        {
            foreach (var member in type.Members.Values)
            {
                AddSteps(type, member);
            }
        }
    }

    /// <summary>Number of candidates the last walk produced, to compare with the number that passed.</summary>
    public int Candidates { get; private set; }

    public IReadOnlyList<ObjectRef> List(ObjectRef subject, string type, string permission, DateTimeOffset moment, EvaluationLimits? limits = null)
    {
        var goal = new MemberKey(type, permission);
        if (_schema.Find(type, permission) is null)
        {
            throw new UnknownPermissionException(type, permission);
        }

        var useful = Useful(goal);
        var seen = new HashSet<(ObjectRef, string)>();
        var queue = new Queue<(ObjectRef Resource, string Name)>();
        var candidates = new List<ObjectRef>();
        var budget = new ReadBudget(limits ?? EvaluationLimits.Default);

        void Reach(ObjectRef resource, string name)
        {
            if (useful.Contains(new MemberKey(resource.Type, name)) && seen.Add((resource, name)))
            {
                queue.Enqueue((resource, name));
                if (resource.Type == type && name == permission)
                {
                    candidates.Add(resource);
                }
            }
        }

        void Follow(SubjectRef from, string resourceType, string relation, string reached)
        {
            budget.Spend();
            foreach (var found in _reader.Resources(from, resourceType, relation))
            {
                if (found.ExpiresAt is null || found.ExpiresAt > moment)
                {
                    Reach(found.Resource, reached);
                }
            }
        }

        foreach (var key in useful)
        {
            if (_schema.Find(key.Type, key.Name) is RelationMember relation && relation.Allowed.Contains(new AllowedSubject(subject.Type, null)))
            {
                Follow(new SubjectRef(subject), key.Type, key.Name, key.Name);
            }
        }

        while (queue.TryDequeue(out var current))
        {
            foreach (var step in _steps.GetValueOrDefault(new MemberKey(current.Resource.Type, current.Name), []))
            {
                switch (step.Kind)
                {
                    case StepKind.SameObject:
                        Reach(current.Resource, step.Target.Name);
                        break;
                    case StepKind.ThroughSet when useful.Contains(step.Target):
                        Follow(new SubjectRef(current.Resource, current.Name), step.Target.Type, step.Target.Name, step.Target.Name);
                        break;
                    case StepKind.ThroughArrow when useful.Contains(step.Target):
                        Follow(new SubjectRef(current.Resource), step.Target.Type, step.Relation!, step.Target.Name);
                        break;
                }
            }
        }

        Candidates = candidates.Count;
        var checker = new PermissionChecker(_schema, _reader, subject, moment, limits: new EvaluationLimits(MaxReads: int.MaxValue));
        return [.. candidates.Where(c => checker.Check(c, permission).Allowed).OrderBy(c => c.Id, StringComparer.Ordinal)];
    }

    private void AddSteps(TypeDefinition type, Member member)
    {
        var target = new MemberKey(type.Name, member.Name);
        if (member is RelationMember relation)
        {
            foreach (var allowed in relation.Allowed.Where(a => a.Relation is not null))
            {
                Add(new MemberKey(allowed.Type, allowed.Relation!), new Step(StepKind.ThroughSet, target, null));
            }
        }
        else if (member is PermissionMember permission)
        {
            AddSteps(type, target, permission.Expression);
        }
    }

    private void AddSteps(TypeDefinition type, MemberKey target, Expression expression)
    {
        switch (expression)
        {
            case NameExpression name:
                Add(new MemberKey(type.Name, name.Name), new Step(StepKind.SameObject, target, null));
                break;
            case ArrowExpression arrow:
                foreach (var allowed in ((RelationMember)type.Members[arrow.Relation]).Allowed)
                {
                    Add(new MemberKey(allowed.Type, arrow.Target), new Step(StepKind.ThroughArrow, target, arrow.Relation));
                }

                break;
            case UnionExpression union:
                foreach (var part in union.Parts)
                {
                    AddSteps(type, target, part);
                }

                break;
            case IntersectionExpression intersection:
                // Whoever passes all conditions passes the first, so one branch is enough to find them.
                AddSteps(type, target, intersection.Parts[0]);
                break;
            case ExclusionExpression exclusion:
                AddSteps(type, target, exclusion.Base);
                break;
        }
    }

    private void Add(MemberKey from, Step step)
    {
        if (!_steps.TryGetValue(from, out var list))
        {
            _steps[from] = list = [];
        }

        list.Add(step);
    }

    /// <summary>Members from which the goal can be reached at all. Everything else is not worth reading.</summary>
    private HashSet<MemberKey> Useful(MemberKey goal)
    {
        var useful = new HashSet<MemberKey> { goal };
        bool grew;
        do
        {
            grew = false;
            foreach (var (from, steps) in _steps)
            {
                grew |= steps.Exists(s => useful.Contains(s.Target)) && useful.Add(from);
            }
        }
        while (grew);
        return useful;
    }

    private enum StepKind
    {
        SameObject,
        ThroughSet,
        ThroughArrow,
    }

    private sealed record Step(StepKind Kind, MemberKey Target, string? Relation);
}
