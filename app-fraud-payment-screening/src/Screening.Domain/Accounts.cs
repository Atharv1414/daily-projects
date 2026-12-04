namespace Screening.Domain;

/// <summary>A UK account identified by a six-digit sort code and an eight-digit account number.</summary>
public readonly record struct AccountRef(string SortCode, string AccountNumber)
{
    /// <summary>Accepts the forms people type ("20-00-00", "20 00 00", a 7-digit legacy account number) and normalises them.</summary>
    public static bool TryParse(string? sortCode, string? accountNumber, out AccountRef account, out string error)
    {
        account = default;
        var sort = Digits(sortCode);
        var number = Digits(accountNumber);
        if (sort.Length != 6)
        {
            error = "Sort code must have 6 digits.";
            return false;
        }

        if (number.Length == 7)
        {
            number = "0" + number;
        }

        if (number.Length != 8)
        {
            error = "Account number must have 8 digits.";
            return false;
        }

        account = new AccountRef(sort, number);
        error = "";
        return true;
    }

    public static AccountRef Parse(string sortCode, string accountNumber) =>
        TryParse(sortCode, accountNumber, out var account, out var error) ? account : throw new FormatException(error);

    /// <summary>Stable string key for dictionaries and database columns.</summary>
    public string Key => $"{SortCode}-{AccountNumber}";

    public override string ToString() => $"{SortCode[..2]}-{SortCode[2..4]}-{SortCode[4..]} {AccountNumber}";

    private static string Digits(string? value) =>
        value is null ? "" : new string([.. value.Where(c => c is not (' ' or '-'))]) is var s && s.All(char.IsAsciiDigit) ? s : "";
}

public enum AccountKind
{
    Personal,
    Business,
}

public enum PaymentChannel
{
    Mobile,
    Web,
    Telephone,
    Branch,
}
