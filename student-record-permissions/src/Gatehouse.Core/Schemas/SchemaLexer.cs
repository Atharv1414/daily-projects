namespace Gatehouse.Core.Schemas;

public enum TokenKind
{
    Word,
    OpenBrace,
    CloseBrace,
    OpenBracket,
    CloseBracket,
    Colon,
    Equal,
    Plus,
    Minus,
    Ampersand,
    Arrow,
    Pipe,
    Hash,
    End,
}

public readonly record struct Token(TokenKind Kind, string Text, int Line);

/// <summary>Splits a rule book into tokens. <c>//</c> starts a comment.</summary>
public static class SchemaLexer
{
    public static IReadOnlyList<Token> Read(string text)
    {
        var tokens = new List<Token>();
        var line = 1;
        for (var i = 0; i < text.Length;)
        {
            var c = text[i];
            var next = i + 1 < text.Length ? text[i + 1] : '\0';
            if (c == '\n')
            {
                line++;
                i++;
            }
            else if (char.IsWhiteSpace(c))
            {
                i++;
            }
            else if (c == '/' && next == '/')
            {
                while (i < text.Length && text[i] != '\n')
                {
                    i++;
                }
            }
            else if (c == '-' && next == '>')
            {
                tokens.Add(new Token(TokenKind.Arrow, "->", line));
                i += 2;
            }
            else if (char.IsAsciiLetterOrDigit(c) || c == '_')
            {
                var start = i;
                while (i < text.Length && (char.IsAsciiLetterOrDigit(text[i]) || text[i] == '_'))
                {
                    i++;
                }

                tokens.Add(new Token(TokenKind.Word, text[start..i], line));
            }
            else
            {
                tokens.Add(new Token(Symbol(c, line), c.ToString(), line));
                i++;
            }
        }

        tokens.Add(new Token(TokenKind.End, "end of file", line));
        return tokens;
    }

    private static TokenKind Symbol(char c, int line) => c switch
    {
        '{' => TokenKind.OpenBrace,
        '}' => TokenKind.CloseBrace,
        '(' => TokenKind.OpenBracket,
        ')' => TokenKind.CloseBracket,
        ':' => TokenKind.Colon,
        '=' => TokenKind.Equal,
        '+' => TokenKind.Plus,
        '-' => TokenKind.Minus,
        '&' => TokenKind.Ampersand,
        '|' => TokenKind.Pipe,
        '#' => TokenKind.Hash,
        _ => throw new SchemaException(line, $"unexpected character '{c}'."),
    };
}
