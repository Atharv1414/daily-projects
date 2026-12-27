using Gatehouse.Core.Schemas;

namespace Gatehouse.Core.Evaluation;

/// <summary>
/// Answers "who may do that?" with set algebra: the whole set of subjects is worked out for every
/// relation on the way. It shares no code with <see cref="PermissionChecker"/>, so each tests the other.
/// </summary>
public sealed class SubjectLister(Schema schema, IRelationshipReader reader, DateTimeOffset moment, EvaluationLimits? limits = null)
{
    private static readonly IReadOnlySet<ObjectRef> Nobody = new HashSet<ObjectRef>();

    private readonly EvaluationLimits _limits = limits ?? EvaluationLimits.Default;
    private readonly Dictionary<(ObjectRef, string), IReadOnlySet<ObjectRef>> _final = [];
    private ReadBudget _budget = new(EvaluationLimits.Default);

    public IReadOnlySet<ObjectRef> List(ObjectRef resource, string permission)
    {
        if (schema.Find(resource.Type, permission) is null)
        {
            throw new UnknownPermissionException(resource.Type, permission);
        }

        _budget = new ReadBudget(_limits);
        return Solve(resource, new NameExpression(permission), 0);
    }

    /// <summary>
    /// Repeats the calculation until loops between groups stop adding people. Without loops the first
    /// pass is final.
    /// </summary>
    private IReadOnlySet<ObjectRef> Solve(ObjectRef resource, Expression expression, int depth)
    {
        var state = new Pass();
        while (true)
        {
            var result = Evaluate(state, resource, expression, depth);
            if (!state.FoundLoop || !state.Grew)
            {
                foreach (var (key, set) in state.Sets)
                {
                    _final.TryAdd(key, set);
                }

                return result;
            }

            state.Restart();
        }
    }

    private IReadOnlySet<ObjectRef> Visit(Pass state, ObjectRef resource, string name, int depth)
    {
        var key = (resource, name);
        if (_final.TryGetValue(key, out var final))
        {
            return final;
        }

        if (state.Finished.Contains(key))
        {
            return state.Sets[key];
        }

        if (!state.InProgress.Add(key))
        {
            state.FoundLoop = true;
            return state.Sets.GetValueOrDefault(key, Nobody);
        }

        _budget.CheckDepth(depth);
        var set = schema.Find(resource.Type, name) switch
        {
            RelationMember => FromRelation(state, resource, name, depth),
            PermissionMember permission => Evaluate(state, resource, permission.Expression, depth),
            _ => throw new UnknownPermissionException(resource.Type, name),
        };
        state.InProgress.Remove(key);
        state.Grew |= set.Count > state.Sets.GetValueOrDefault(key, Nobody).Count;
        state.Sets[key] = set;
        state.Finished.Add(key);
        return set;
    }

    private HashSet<ObjectRef> FromRelation(Pass state, ObjectRef resource, string name, int depth)
    {
        var direct = new HashSet<ObjectRef>();
        foreach (var stored in Active(resource, name))
        {
            if (stored.Subject.Relation is { } relation)
            {
                direct.UnionWith(Visit(state, stored.Subject.Target, relation, depth + 1));
            }
            else
            {
                direct.Add(stored.Subject.Target);
            }
        }

        return direct;
    }

    private IReadOnlySet<ObjectRef> Evaluate(Pass state, ObjectRef resource, Expression expression, int depth)
    {
        switch (expression)
        {
            case NameExpression name:
                return Visit(state, resource, name.Name, depth + 1);
            case ArrowExpression arrow:
                return Union(Active(resource, arrow.Relation).Select(next => Visit(state, next.Subject.Target, arrow.Target, depth + 1)));
            case UnionExpression union:
                return Union(union.Parts.Select(part => Evaluate(state, resource, part, depth)));
            case IntersectionExpression intersection:
                var common = new HashSet<ObjectRef>(Evaluate(state, resource, intersection.Parts[0], depth));
                foreach (var part in intersection.Parts.Skip(1))
                {
                    common.IntersectWith(Evaluate(state, resource, part, depth));
                }

                return common;
            case ExclusionExpression exclusion:
                var kept = new HashSet<ObjectRef>(Evaluate(state, resource, exclusion.Base, depth));

                // Taking away an unfinished set would leave in people who should be out, so the
                // removed side is solved completely, on its own, first.
                kept.ExceptWith(Solve(resource, exclusion.Removed, depth));
                return kept;
            default:
                throw new InvalidOperationException("Unknown expression.");
        }
    }

    private IEnumerable<StoredSubject> Active(ObjectRef resource, string relation)
    {
        _budget.Spend();
        return reader.Subjects(resource, relation, setsOnly: false).Where(s => s.ExpiresAt is null || s.ExpiresAt > moment);
    }

    private static HashSet<ObjectRef> Union(IEnumerable<IReadOnlySet<ObjectRef>> sets)
    {
        var all = new HashSet<ObjectRef>();
        foreach (var set in sets)
        {
            all.UnionWith(set);
        }

        return all;
    }

    private sealed class Pass
    {
        public Dictionary<(ObjectRef, string), IReadOnlySet<ObjectRef>> Sets { get; } = [];

        public HashSet<(ObjectRef, string)> InProgress { get; } = [];

        public HashSet<(ObjectRef, string)> Finished { get; } = [];

        public bool FoundLoop { get; set; }

        public bool Grew { get; set; }

        public void Restart()
        {
            Finished.Clear();
            InProgress.Clear();
            (FoundLoop, Grew) = (false, false);
        }
    }
}
