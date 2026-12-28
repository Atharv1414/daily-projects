namespace Quayside.Gate;

/// <summary>
/// Container numbers (ISO 6346): four letters and seven digits, the last of which is a check digit.
/// It catches the typing errors that would send a lorry to collect somebody else's box.
/// </summary>
public static class ContainerNumber
{
    public static bool IsValid(string? text)
    {
        if (text is not { Length: 11 } || text[3] is not ('U' or 'J' or 'Z'))
        {
            return false;
        }

        for (int i = 0; i < text.Length; i++)
        {
            if (i < 4 ? !char.IsAsciiLetterUpper(text[i]) : !char.IsAsciiDigit(text[i]))
            {
                return false;
            }
        }

        return CheckDigit(text.AsSpan(0, 10)) == text[10] - '0';
    }

    /// <summary>Builds a valid number, for tests and demos.</summary>
    public static string Create(string owner, int serial)
    {
        string start = $"{owner}{serial:D6}";
        return $"{start}{CheckDigit(start)}";
    }

    private static int CheckDigit(ReadOnlySpan<char> start)
    {
        int sum = 0;
        for (int i = 0; i < start.Length; i++)
        {
            sum += Value(start[i]) << i;
        }

        return sum % 11 % 10;
    }

    /// <summary>A is 10 and the letters count up from there, skipping 11, 22 and 33.</summary>
    private static int Value(char c)
    {
        if (char.IsAsciiDigit(c))
        {
            return c - '0';
        }

        int value = c - 'A' + 10;
        value += value >= 11 ? 1 : 0;
        value += value >= 22 ? 1 : 0;
        return value + (value >= 33 ? 1 : 0);
    }
}
