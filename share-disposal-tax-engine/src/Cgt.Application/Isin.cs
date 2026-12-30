namespace Cgt.Application;

/// <summary>The international code for a security. The last digit is a check on the rest, so most mistyped codes are caught here and do not become a new, empty holding. (Some swapped letters still pass: the Luhn sum cannot see them.)</summary>
public static class Isin
{
    public static string Parse(string text)
    {
        var code = text.ToUpperInvariant();
        if (code.Length != 12 || !char.IsAsciiLetterUpper(code[0]) || !char.IsAsciiLetterUpper(code[1]) || !code.All(char.IsAsciiLetterOrDigit) || !char.IsAsciiDigit(code[11]))
        {
            throw new FormatException($"'{text}' is not an ISIN");
        }

        return CheckDigit(code[..11]) == code[11] - '0' ? code : throw new FormatException($"'{text}' fails its check digit, so it has probably been mistyped");
    }

    /// <summary>Letters become 10 to 35, then the Luhn sum used on bank cards.</summary>
    public static int CheckDigit(string firstEleven)
    {
        var digits = string.Concat(firstEleven.Select(c => char.IsAsciiDigit(c) ? c.ToString() : (c - 'A' + 10).ToString(System.Globalization.CultureInfo.InvariantCulture)));
        var sum = 0;
        for (var i = 0; i < digits.Length; i++)
        {
            var digit = digits[digits.Length - 1 - i] - '0';
            digit = i % 2 == 0 ? digit * 2 : digit;
            sum += digit > 9 ? digit - 9 : digit;
        }

        return (10 - (sum % 10)) % 10;
    }
}
