namespace Gatehouse.Core.Schemas;

/// <summary>Checks that every name exists, every arrow lands somewhere, and no rule depends on its own denial.</summary>
internal static class SchemaValidator
{
    public static IReadOnlyList<SchemaProblem> Validate(IReadOnlyDictionary<string, TypeDefinition> types)
    {
        var problems = new List<SchemaProblem>();
        foreach (var type in types.Values)
        {
            foreach (var member in type.Members.Values)
            {
                switch (member)
                {
                    case RelationMember relation:
                        CheckRelation(types, relation, problems);
                        break;
                    case PermissionMember permission:
                        CheckExpression(types, type, permission.Line, permission.Expression, problems);
                        break;
                }
            }
        }

        // The dependency graph is only meaningful once every name resolves.
        if (problems.Count == 0)
        {
            CheckNoSelfDenial(types, problems);
        }

        return problems;
    }

    private static void CheckRelation(IReadOnlyDictionary<string, TypeDefinition> types, RelationMember relation, List<SchemaProblem> problems)
    {
        foreach (var allowed in relation.Allowed)
        {
            if (!types.TryGetValue(allowed.Type, out var target))
            {
                problems.Add(new SchemaProblem(relation.Line, $"unknown type '{allowed.Type}'."));
            }
            else if (allowed.Relation is not null && !target.Members.ContainsKey(allowed.Relation))
            {
                problems.Add(new SchemaProblem(relation.Line, $"type '{allowed.Type}' has no '{allowed.Relation}'."));
            }
        }
    }

    private static void CheckExpression(
        IReadOnlyDictionary<string, TypeDefinition> types,
        TypeDefinition type,
        int line,
        Expression expression,
        List<SchemaProblem> problems)
    {
        switch (expression)
        {
            case NameExpression name when !type.Members.ContainsKey(name.Name):
                problems.Add(new SchemaProblem(line, $"type '{type.Name}' has no '{name.Name}'."));
                break;
            case ArrowExpression arrow:
                CheckArrow(types, type, line, arrow, problems);
                break;
            default:
                foreach (var (child, _) in Children(expression))
                {
                    CheckExpression(types, type, line, child, problems);
                }

                break;
        }
    }

    private static void CheckArrow(
        IReadOnlyDictionary<string, TypeDefinition> types,
        TypeDefinition type,
        int line,
        ArrowExpression arrow,
        List<SchemaProblem> problems)
    {
        if (!type.Members.TryGetValue(arrow.Relation, out var member) || member is not RelationMember relation)
        {
            problems.Add(new SchemaProblem(line, $"'{arrow.Relation}->' must start from a relation of '{type.Name}'."));
            return;
        }

        foreach (var allowed in relation.Allowed)
        {
            if (allowed.Relation is not null)
            {
                problems.Add(new SchemaProblem(line, $"'{arrow.Relation}->' cannot pass through the set {allowed}."));
            }
            else if (types.TryGetValue(allowed.Type, out var target) && !target.Members.ContainsKey(arrow.Target))
            {
                problems.Add(new SchemaProblem(line, $"'{arrow.Relation}->{arrow.Target}': type '{allowed.Type}' has no '{arrow.Target}'."));
            }
        }
    }

    /// <summary>
    /// "You may see it unless you may see it" has no answer. Recursion is fine, but not through the
    /// right-hand side of a minus: the graph of names must not have a loop that crosses a removal.
    /// </summary>
    private static void CheckNoSelfDenial(IReadOnlyDictionary<string, TypeDefinition> types, List<SchemaProblem> problems)
    {
        var edges = Dependencies(types);
        foreach (var (from, targets) in edges)
        {
            foreach (var (to, removed) in targets)
            {
                if (removed && Reaches(edges, to, from))
                {
                    problems.Add(new SchemaProblem(
                        types[from.Type].Members[from.Name].Line,
                        $"'{from}' removes '{to}', which depends on '{from}' again. That rule has no answer."));
                }
            }
        }
    }

    /// <summary>For each member, the members its answer depends on, and whether through a removal.</summary>
    public static Dictionary<MemberKey, List<(MemberKey To, bool Removed)>> Dependencies(IReadOnlyDictionary<string, TypeDefinition> types)
    {
        var edges = new Dictionary<MemberKey, List<(MemberKey, bool)>>();
        foreach (var type in types.Values)
        {
            foreach (var member in type.Members.Values)
            {
                var targets = new List<(MemberKey, bool)>();
                if (member is RelationMember relation)
                {
                    targets.AddRange(relation.Allowed.Where(a => a.Relation is not null).Select(a => (new MemberKey(a.Type, a.Relation!), false)));
                }
                else if (member is PermissionMember permission)
                {
                    Collect(type, permission.Expression, false, targets);
                }

                edges[new MemberKey(type.Name, member.Name)] = targets;
            }
        }

        return edges;
    }

    private static void Collect(TypeDefinition type, Expression expression, bool removed, List<(MemberKey, bool)> targets)
    {
        switch (expression)
        {
            case NameExpression name:
                targets.Add((new MemberKey(type.Name, name.Name), removed));
                break;
            case ArrowExpression arrow:
                targets.AddRange(((RelationMember)type.Members[arrow.Relation]).Allowed.Select(a => (new MemberKey(a.Type, arrow.Target), removed)));
                break;
            default:
                foreach (var (child, childRemoved) in Children(expression))
                {
                    Collect(type, child, removed || childRemoved, targets);
                }

                break;
        }
    }

    private static IEnumerable<(Expression Child, bool Removed)> Children(Expression expression) => expression switch
    {
        UnionExpression union => union.Parts.Select(p => (p, false)),
        IntersectionExpression intersection => intersection.Parts.Select(p => (p, false)),
        ExclusionExpression exclusion => [(exclusion.Base, false), (exclusion.Removed, true)],
        _ => [],
    };

    private static bool Reaches(Dictionary<MemberKey, List<(MemberKey To, bool Removed)>> edges, MemberKey start, MemberKey goal)
    {
        var seen = new HashSet<MemberKey> { start };
        var stack = new Stack<MemberKey>([start]);
        while (stack.TryPop(out var key))
        {
            if (key == goal)
            {
                return true;
            }

            foreach (var (to, _) in edges[key])
            {
                if (seen.Add(to))
                {
                    stack.Push(to);
                }
            }
        }

        return false;
    }
}
