namespace Gatehouse.Core.Schemas;

/// <summary>
/// Recursive-descent parser. Different operators may not be mixed without brackets: nobody should
/// have to remember whether <c>a + b - c</c> removes c from both.
/// </summary>
internal sealed class SchemaParser(IReadOnlyList<Token> tokens)
{
    private const int MaxNesting = 32;

    private int _position;

    private Token Current => tokens[_position];

    public Dictionary<string, TypeDefinition> Parse()
    {
        var types = new Dictionary<string, TypeDefinition>(StringComparer.Ordinal);
        while (Current.Kind != TokenKind.End)
        {
            ExpectWord("type");
            var name = ExpectName("a type name");
            var members = Current.Kind == TokenKind.OpenBrace ? ParseMembers() : [];
            if (!types.TryAdd(name.Text, new TypeDefinition(name.Text, name.Line, members)))
            {
                throw new SchemaException(name.Line, $"type '{name.Text}' is defined twice.");
            }
        }

        return types.Count > 0 ? types : throw new SchemaException(1, "the rule book is empty.");
    }

    private Dictionary<string, Member> ParseMembers()
    {
        var members = new Dictionary<string, Member>(StringComparer.Ordinal);
        Expect(TokenKind.OpenBrace, "{");
        while (Current.Kind != TokenKind.CloseBrace)
        {
            var keyword = Expect(TokenKind.Word, "relation or permission");
            var name = ExpectName("a name");
            Member member = keyword.Text switch
            {
                "relation" => new RelationMember(name.Text, name.Line, ParseAllowed()),
                "permission" => new PermissionMember(name.Text, name.Line, ParsePermission()),
                _ => throw new SchemaException(keyword.Line, $"expected relation or permission, found '{keyword.Text}'."),
            };
            if (!members.TryAdd(name.Text, member))
            {
                throw new SchemaException(name.Line, $"'{name.Text}' is defined twice.");
            }
        }

        Expect(TokenKind.CloseBrace, "}");
        return members;
    }

    private List<AllowedSubject> ParseAllowed()
    {
        Expect(TokenKind.Colon, ":");
        var allowed = new List<AllowedSubject>();
        do
        {
            var type = ExpectName("a type name");
            var relation = Take(TokenKind.Hash) ? ExpectName("a relation name").Text : null;
            allowed.Add(new AllowedSubject(type.Text, relation));
        }
        while (Take(TokenKind.Pipe));
        return allowed;
    }

    private Expression ParsePermission()
    {
        Expect(TokenKind.Equal, "=");
        return ParseExpression(0);
    }

    private Expression ParseExpression(int nesting)
    {
        if (nesting > MaxNesting)
        {
            throw new SchemaException(Current.Line, "brackets are nested too deeply.");
        }

        var first = ParseTerm(nesting);
        var op = Current.Kind;
        if (op is not (TokenKind.Plus or TokenKind.Ampersand or TokenKind.Minus))
        {
            return first;
        }

        var parts = new List<Expression> { first };
        while (Take(op))
        {
            parts.Add(ParseTerm(nesting));
        }

        if (Current.Kind is TokenKind.Plus or TokenKind.Ampersand or TokenKind.Minus)
        {
            throw new SchemaException(Current.Line, "use brackets when mixing +, & and -.");
        }

        return op switch
        {
            TokenKind.Plus => new UnionExpression(parts),
            TokenKind.Ampersand => new IntersectionExpression(parts),
            _ => new ExclusionExpression(first, parts.Count == 2 ? parts[1] : new UnionExpression(parts[1..])),
        };
    }

    private Expression ParseTerm(int nesting)
    {
        if (Take(TokenKind.OpenBracket))
        {
            var inner = ParseExpression(nesting + 1);
            Expect(TokenKind.CloseBracket, ")");
            return inner;
        }

        var name = ExpectName("a relation or permission");
        return Take(TokenKind.Arrow)
            ? new ArrowExpression(name.Text, ExpectName("a name after ->").Text)
            : new NameExpression(name.Text);
    }

    private bool Take(TokenKind kind)
    {
        if (Current.Kind != kind)
        {
            return false;
        }

        _position++;
        return true;
    }

    private Token Expect(TokenKind kind, string wanted)
    {
        var token = Current;
        return Take(kind) ? token : throw new SchemaException(token.Line, $"expected {wanted}, found '{token.Text}'.");
    }

    private void ExpectWord(string word)
    {
        var token = Expect(TokenKind.Word, word);
        if (token.Text != word)
        {
            throw new SchemaException(token.Line, $"expected {word}, found '{token.Text}'.");
        }
    }

    private Token ExpectName(string wanted)
    {
        var token = Expect(TokenKind.Word, wanted);
        return Names.IsIdentifier(token.Text)
            ? token
            : throw new SchemaException(token.Line, $"'{token.Text}' is not a valid name. Use lower-case letters, digits and _.");
    }
}
