namespace Gatehouse.Core.Schemas;

/// <summary>A kind of subject a relation accepts: <c>user</c>, or <c>group#member</c>.</summary>
public sealed record AllowedSubject(string Type, string? Relation)
{
    public override string ToString() => Relation is null ? Type : $"{Type}#{Relation}";
}

/// <summary>The right-hand side of a permission.</summary>
public abstract record Expression;

/// <summary>Everybody who holds another relation or permission on the same object.</summary>
public sealed record NameExpression(string Name) : Expression;

/// <summary><c>course->teach</c>: follow a relation to other objects, then ask them.</summary>
public sealed record ArrowExpression(string Relation, string Target) : Expression;

public sealed record UnionExpression(IReadOnlyList<Expression> Parts) : Expression;

public sealed record IntersectionExpression(IReadOnlyList<Expression> Parts) : Expression;

public sealed record ExclusionExpression(Expression Base, Expression Removed) : Expression;

public abstract record Member(string Name, int Line);

public sealed record RelationMember(string Name, int Line, IReadOnlyList<AllowedSubject> Allowed) : Member(Name, Line);

public sealed record PermissionMember(string Name, int Line, Expression Expression) : Member(Name, Line);

public sealed record TypeDefinition(string Name, int Line, IReadOnlyDictionary<string, Member> Members)
{
    public IEnumerable<PermissionMember> Permissions => Members.Values.OfType<PermissionMember>();
}

/// <summary>A relation or permission of a type, ignoring any particular object.</summary>
public readonly record struct MemberKey(string Type, string Name)
{
    public override string ToString() => $"{Type}#{Name}";
}

/// <summary>A parsed and validated rule book. Get one from <see cref="Compile"/>.</summary>
public sealed class Schema
{
    private Schema(string text, IReadOnlyDictionary<string, TypeDefinition> types)
    {
        Text = text;
        Types = types;
    }

    public string Text { get; }

    public IReadOnlyDictionary<string, TypeDefinition> Types { get; }

    /// <summary>Parses and checks a rule book.</summary>
    /// <exception cref="SchemaException">The text has a mistake. All mistakes found are listed.</exception>
    public static Schema Compile(string text)
    {
        var types = new SchemaParser(SchemaLexer.Read(text)).Parse();
        var problems = SchemaValidator.Validate(types);
        return problems.Count == 0 ? new Schema(text, types) : throw new SchemaException(problems);
    }

    public Member? Find(string type, string name) =>
        Types.TryGetValue(type, out var definition) && definition.Members.TryGetValue(name, out var member) ? member : null;

    /// <summary>Returns why a relationship cannot be stored, or null when it is fine.</summary>
    public string? Reject(Relationship relationship)
    {
        switch (Find(relationship.Resource.Type, relationship.Relation))
        {
            case null:
                return $"{relationship.Resource.Type} has no relation '{relationship.Relation}'.";
            case PermissionMember:
                return $"'{relationship.Relation}' is a permission. Permissions are worked out, not written.";
            case RelationMember relation:
                var subject = relationship.Subject;
                return relation.Allowed.Any(a => a.Type == subject.Target.Type && a.Relation == subject.Relation)
                    ? null
                    : $"{relationship.Resource.Type}#{relation.Name} accepts {string.Join(" or ", relation.Allowed)}, not {new AllowedSubject(subject.Target.Type, subject.Relation)}.";
            default:
                throw new InvalidOperationException("Unknown member kind.");
        }
    }
}

public sealed record SchemaProblem(int Line, string Message)
{
    public override string ToString() => $"line {Line}: {Message}";
}

public sealed class SchemaException(IReadOnlyList<SchemaProblem> problems)
    : Exception(string.Join(Environment.NewLine, problems))
{
    public SchemaException(int line, string message)
        : this([new SchemaProblem(line, message)])
    {
    }

    public IReadOnlyList<SchemaProblem> Problems { get; } = problems;
}
