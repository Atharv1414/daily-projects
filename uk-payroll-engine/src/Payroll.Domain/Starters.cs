namespace Payroll.Domain;

/// <summary>The starter checklist statement a new employee without a P45 picks.</summary>
public enum StarterStatement
{
    /// <summary>First job since 6 April, no benefits or pensions: full allowance, cumulative.</summary>
    A,

    /// <summary>Only job now, but had another since 6 April: allowance applies, but week 1/month 1.</summary>
    B,

    /// <summary>Has another job or a pension: no allowance here, basic rate on everything.</summary>
    C,
}

public static class Starters
{
    /// <summary>The code HMRC's starter guidance gives for each statement, until HMRC sends a proper one.</summary>
    public static TaxCode CodeFor(StarterStatement statement, TaxRegime regime)
    {
        var prefix = regime switch { TaxRegime.Scotland => "S", TaxRegime.Wales => "C", _ => "" };
        return statement switch
        {
            StarterStatement.A => TaxCode.Parse(prefix + "1257L"),
            StarterStatement.B => TaxCode.Parse(prefix + "1257L M1"),
            StarterStatement.C => TaxCode.Parse(prefix + "BR"),
            _ => throw new ArgumentOutOfRangeException(nameof(statement), statement, null),
        };
    }
}
