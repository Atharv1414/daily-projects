using System.Globalization;
using System.Text.RegularExpressions;

namespace Payroll.Domain;

/// <summary>Which set of income tax bands applies. Welsh rates currently match the rest of the UK, but stay separate.</summary>
public enum TaxRegime
{
    RestOfUk,
    Scotland,
    Wales,
}

public enum TaxCodeKind
{
    /// <summary>A number with a suffix (L, M, N, T): that number times ten, plus nine, is tax-free.</summary>
    Allowance,

    /// <summary>K codes: the number is extra taxable pay, used to collect tax on benefits or underpayments.</summary>
    Negative,

    /// <summary>BR, D0, D1, SD0 and so on: every pound taxed at one named band's rate, no allowance.</summary>
    FlatRate,

    /// <summary>0T: no allowance, but the normal bands.</summary>
    NoAllowance,

    /// <summary>NT: no tax at all.</summary>
    NoTax,
}

/// <summary>
/// A parsed PAYE tax code such as <c>1257L</c>, <c>S1257L M1</c>, <c>K475</c>, <c>CBR</c> or <c>SD2</c>.
/// Parsing is strict: anything HMRC would not issue is rejected rather than guessed at, because a wrong code
/// silently mis-taxes someone for months.
/// </summary>
public sealed partial record TaxCode
{
    private TaxCode(string text, TaxRegime regime, TaxCodeKind kind, int number, string? flatBand, bool cumulative)
    {
        Text = text;
        Regime = regime;
        Kind = kind;
        Number = number;
        FlatBand = flatBand;
        IsCumulative = cumulative;
    }

    public string Text { get; }

    public TaxRegime Regime { get; }

    public TaxCodeKind Kind { get; }

    /// <summary>The numeric part (1257 in 1257L, 475 in K475), zero when there is none.</summary>
    public int Number { get; }

    /// <summary>For flat-rate codes, the band whose rate is applied: "basic", "higher", "intermediate"...</summary>
    public string? FlatBand { get; }

    /// <summary>False for emergency codes marked W1, M1 or X: each period is taxed on its own.</summary>
    public bool IsCumulative { get; }

    /// <summary>The yearly figure behind the code: tax-free pay for allowance codes, extra taxable pay for K codes.</summary>
    public decimal AnnualAdjustment => Kind is TaxCodeKind.Allowance or TaxCodeKind.Negative ? (Number * 10m) + 9m : 0m;

    public static TaxCode Emergency(TaxRegime regime = TaxRegime.RestOfUk) =>
        Parse((regime switch { TaxRegime.Scotland => "S", TaxRegime.Wales => "C", _ => "" }) + "1257L M1");

    public static bool TryParse(string? value, out TaxCode? code)
    {
        try
        {
            code = Parse(value);
            return true;
        }
        catch (PayrollException)
        {
            code = null;
            return false;
        }
    }

    public static TaxCode Parse(string? value)
    {
        if (string.IsNullOrWhiteSpace(value))
        {
            throw new PayrollException("A tax code is required.");
        }

        var normalised = Whitespace().Replace(value.Trim().ToUpperInvariant(), " ");
        var match = Shape().Match(normalised);
        if (!match.Success)
        {
            throw new PayrollException($"'{value}' is not a valid UK tax code.");
        }

        var regime = match.Groups["region"].Value switch
        {
            "S" => TaxRegime.Scotland,
            "C" => TaxRegime.Wales,
            _ => TaxRegime.RestOfUk,
        };
        var cumulative = !match.Groups["basis"].Success;
        var body = match.Groups["body"].Value;

        return body switch
        {
            "NT" => new TaxCode(normalised, regime, TaxCodeKind.NoTax, 0, null, cumulative),
            "0T" => new TaxCode(normalised, regime, TaxCodeKind.NoAllowance, 0, null, cumulative),
            "BR" => new TaxCode(normalised, regime, TaxCodeKind.FlatRate, 0, "basic", cumulative),
            _ when body.StartsWith('D') => new TaxCode(normalised, regime, TaxCodeKind.FlatRate, 0, FlatBandFor(regime, body), cumulative),
            _ when body.StartsWith('K') => new TaxCode(normalised, regime, TaxCodeKind.Negative, ParseNumber(body[1..]), null, cumulative),
            _ => new TaxCode(normalised, regime, TaxCodeKind.Allowance, ParseNumber(body[..^1]), null, cumulative),
        };
    }

    public override string ToString() => Text;

    private static string FlatBandFor(TaxRegime regime, string body)
    {
        // D codes count up from the band above basic. Scotland has more bands, so SD0 is intermediate, not higher.
        string[] bands = regime == TaxRegime.Scotland
            ? ["intermediate", "higher", "advanced", "top"]
            : ["higher", "additional"];
        var index = body[1] - '0';
        return index < bands.Length
            ? bands[index]
            : throw new PayrollException($"D{index} does not exist for {regime} tax codes.");
    }

    private static int ParseNumber(string digits) =>
        int.Parse(digits, NumberStyles.None, CultureInfo.InvariantCulture) is var n and >= 0 and <= 99_999
            ? n
            : throw new PayrollException($"Tax code number '{digits}' is out of range.");

    [GeneratedRegex(@"\s+")]
    private static partial Regex Whitespace();

    [GeneratedRegex(@"^(?<region>[SC])?(?<body>NT|0T|BR|D[0-9]|K[0-9]{1,5}|[0-9]{1,5}[LMNT])(?: ?(?<basis>W1|M1|X))?$")]
    private static partial Regex Shape();
}
