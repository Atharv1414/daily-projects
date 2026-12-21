using System.Globalization;
using System.Text;
using Safeguarding.Application.Files;
using Safeguarding.Domain;

namespace Safeguarding.Cli.Simulation;

public sealed record DayFiles(DateOnly Day, byte[] Cashbook, byte[] Ledger, IReadOnlyList<byte[]> Statements);

/// <summary>
/// Pennard Pay, a made-up UK e-money firm, and its made-up bank. Each day it writes the same files a real firm would
/// have, faults included, and keeps a private answer key that the reconciliation never sees.
/// </summary>
/// <remarks>
/// Faults: references left blank or cut at 18 characters, a card receipt held back from its settlement, amounts typed
/// with two digits swapped, payments the bank books twice, bank charges taken from customers' money, credits from
/// nobody, and receipts that never arrive. Each is put right a few days later, the way it would be in practice.
/// </remarks>
public sealed class SimulatedFirm
{
    public const string Payments = "SG-PAYMENTS";
    public const string Cards = "SG-CARDS";
    private const int Customers = 400;

    private readonly Random _random;
    private readonly UkCalendar _calendar;
    private readonly int _scale;
    private readonly long[] _balances = new long[Customers];
    private readonly Dictionary<string, long> _bankBalances = new() { [Payments] = 0, [Cards] = 0 };
    private readonly Dictionary<DateOnly, List<Action>> _later = [];
    private readonly Dictionary<string, HashSet<string>> _answers = new(StringComparer.Ordinal);
    private readonly List<(string Entry, DateTime At, long Pence)> _cardsToday = [];

    private readonly List<CashLine> _cash = [];
    private readonly List<LedgerLine> _ledger = [];
    private readonly Dictionary<string, List<StatementLine>> _bank = new() { [Payments] = [], [Cards] = [] };
    private DateOnly _day;
    private int _entry;
    private int _bankLine;
    private int _ledgerLine;

    public SimulatedFirm(int seed, UkCalendar calendar, int scale = 1)
    {
        _random = new Random(seed);
        _calendar = calendar;
        _scale = scale;
    }

    /// <summary>For each bank line, the cashbook entries it really stands for. Empty for the bank's own mistakes.</summary>
    public IReadOnlyDictionary<string, HashSet<string>> Answers => _answers;

    /// <param name="day">The day to act out. Days must be given in order.</param>
    /// <param name="funding">What the firm pays in from its own money today, or takes out when negative.</param>
    public DayFiles Next(DateOnly day, long funding)
    {
        _day = day;
        _cash.Clear();
        _ledger.Clear();
        _cardsToday.Clear();
        _bank[Payments].Clear();
        _bank[Cards].Clear();

        if (_later.Remove(day, out var due))
        {
            due.ForEach(action => action());
        }
        if (funding != 0)
        {
            var entry = Cash(Payments, Scheme.Chaps, funding, $"FUNDING-{day:yyyyMMdd}", At(9));
            Bank(Payments, Scheme.Chaps, funding, $"FUNDING-{day:yyyyMMdd}", "Own funds", entry);
        }

        TransfersIn(120 * _scale);
        CardReceipts();
        TransfersOut(90 * _scale);
        if (day.DayOfWeek is DayOfWeek.Monday or DayOfWeek.Wednesday or DayOfWeek.Friday)
        {
            BulkPayment();
        }
        Chargeback();
        MovesBetweenCustomers();
        Faults();
        return new DayFiles(day, CashbookCsv(), LedgerCsv(), [StatementXml(Payments), StatementXml(Cards)]);
    }

    private void TransfersIn(int count)
    {
        for (var i = 0; i < count; i++)
        {
            var customer = _random.Next(Customers);
            var pence = Amount(2_000, 60_000);
            var reference = Reference("TOPUP");
            var typed = Chance(0.004) ? SwapDigits(pence) : pence;
            var entry = Credit(customer, Payments, Scheme.FasterPayments, typed, reference, At(_random.Next(8, 20)));
            Bank(Payments, Scheme.FasterPayments, pence, Garble(reference), "Faster Payment in", entry);
            if (typed != pence)
            {
                In(2, () => _answers.Values.First(a => a.Contains(entry)).Add(
                    Credit(customer, Payments, Scheme.FasterPayments, pence - typed, reference, At(10))));
            }
        }
    }

    /// <summary>
    /// Takings settle the next working day in two lumps, split at a cut-off time the firm is not told. Now and then
    /// the acquirer holds a receipt back for a risk check and pays it later on its own.
    /// </summary>
    private void CardReceipts()
    {
        for (var i = 0; i < 30; i++)
        {
            var at = At(_random.Next(8, 21));
            var pence = Amount(1_000, 9_000);
            _cardsToday.Add((Credit(_random.Next(Customers), Cards, Scheme.Card, pence, "", at), at, pence));
        }

        var inOrder = _cardsToday.OrderBy(c => c.At).ThenBy(c => c.Entry, StringComparer.Ordinal).ToList();
        var cut = _random.Next(10, 21);
        foreach (var batch in new[] { inOrder[..cut], inOrder[cut..] })
        {
            var held = Chance(0.15) ? 1 : Chance(0.06) ? 2 : 0;
            for (var i = 0; i < held; i++)
            {
                var one = batch[_random.Next(1, batch.Count - 1)];
                batch.Remove(one);
                In(2, () => Bank(Cards, Scheme.Card, one.Pence, "", "CARD SETTLEMENT", one.Entry));
            }
            In(1, () => Bank(
                Cards, Scheme.Card, batch.Sum(c => c.Pence), "", "CARD SETTLEMENT", [.. batch.Select(c => c.Entry)]));
        }
    }

    private void TransfersOut(int count)
    {
        for (var i = 0; i < count; i++)
        {
            if (Spender() is not { } customer)
            {
                return;
            }
            var pence = Math.Min(Amount(1_000, 50_000), _balances[customer]);
            var reference = Reference("PAYOUT");
            var entry = Credit(customer, Payments, Scheme.FasterPayments, -pence, reference, At(_random.Next(8, 20)));
            Bank(Payments, Scheme.FasterPayments, -pence, Garble(reference), "Faster Payment out", entry);
        }
    }

    /// <summary>A business customer's payroll: many cashbook lines that the bank books as one, two days later.</summary>
    private void BulkPayment()
    {
        var file = $"BACS-{_day:yyyyMMdd}";
        var entries = new List<(string Entry, long Pence)>();
        for (var i = 0; i < 12; i++)
        {
            if (Spender() is { } customer)
            {
                var pence = Math.Min(Amount(5_000, 90_000), _balances[customer]);
                entries.Add((Credit(customer, Payments, Scheme.Bacs, -pence, Reference("PAY"), At(15), file), pence));
            }
        }
        if (entries.Count > 0)
        {
            In(2, () => Bank(
                Payments, Scheme.Bacs, -entries.Sum(e => e.Pence), file, "Bacs file", [.. entries.Select(e => e.Entry)]));
        }
    }

    /// <summary>A card payment is reversed after the customer has spent it. This is how balances go below zero.</summary>
    private void Chargeback()
    {
        if (!Chance(0.4))
        {
            return;
        }
        var customer = Array.IndexOf(_balances, _balances.Where(b => b >= 0).Min());
        var pence = Amount(4_000, 25_000);
        var reference = Reference("CHARGEBACK");
        var entry = Credit(customer, Cards, Scheme.Card, -pence, reference, At(11));
        Bank(Cards, Scheme.Card, -pence, reference, "Chargeback", entry);
    }

    private void MovesBetweenCustomers()
    {
        for (var i = 0; i < 60 * _scale; i++)
        {
            if (Spender() is { } from)
            {
                var pence = Math.Min(Amount(500, 15_000), _balances[from]);
                Ledger(from, -pence);
                Ledger(_random.Next(Customers), pence);
            }
        }
    }

    private void Faults()
    {
        if (Chance(0.20) && _bank[Payments].LastOrDefault(l => l.Pence < 0 && l.Reference.Length > 0) is { } original)
        {
            Bank(Payments, original.Scheme, original.Pence, original.Reference, original.Narrative);
            In(3, () => Bank(Payments, original.Scheme, -original.Pence, original.Reference, "Duplicate reversed"));
        }
        if (Chance(0.10))
        {
            var reference = Reference("BANKCHARGE");
            var pence = Amount(1_500, 4_500);
            Bank(Payments, Scheme.Bacs, -pence, reference, "Account charge");
            In(4, () => Bank(Payments, Scheme.Bacs, pence, reference, "Charge refunded"));
        }
        if (Chance(0.25))
        {
            var reference = Reference("INVOICE");
            var pence = Amount(5_000, 80_000);
            Bank(Payments, Scheme.FasterPayments, pence, reference, "Faster Payment in");
            var line = _bank[Payments][^1].BankRef;
            In(3, () => _answers[line].Add(Credit(
                _random.Next(Customers), Payments, Scheme.FasterPayments, pence, reference, At(14))));
        }
        if (Chance(0.12))
        {
            var customer = _random.Next(Customers);
            var reference = Reference("TOPUP");
            var pence = Amount(5_000, 40_000);
            Credit(customer, Payments, Scheme.FasterPayments, pence, reference, At(16));
            In(3, () => Credit(customer, Payments, Scheme.FasterPayments, -pence, reference, At(10)));
        }
    }

    private string Credit(
        int customer, string account, Scheme scheme, long pence, string reference, DateTime at, string? batch = null)
    {
        Ledger(customer, pence);
        return Cash(account, scheme, pence, reference, at, batch);
    }

    private void Ledger(int customer, long pence)
    {
        _balances[customer] += pence;
        _ledger.Add(new LedgerLine(Invariant($"L{++_ledgerLine:0000000}"), Invariant($"C{customer:0000}"), pence));
    }

    private string Cash(string account, Scheme scheme, long pence, string reference, DateTime at, string? batch = null)
    {
        var id = Invariant($"E{++_entry:0000000}");
        _cash.Add(new CashLine(id, account, at, scheme, pence, reference, batch));
        return id;
    }

    private void Bank(
        string account, Scheme scheme, long pence, string reference, string narrative, params string[] entries)
    {
        var bankRef = Invariant($"BK{++_bankLine:00000000}");
        _bank[account].Add(new StatementLine(bankRef, _day, scheme, pence, reference, narrative));
        _bankBalances[account] += pence;
        _answers[bankRef] = [.. entries];
    }

    private void In(int workingDays, Action action)
    {
        var day = _day;
        for (var i = 0; i < workingDays; i++)
        {
            day = _calendar.Next(day);
        }
        if (!_later.TryGetValue(day, out var actions))
        {
            _later[day] = actions = [];
        }
        actions.Add(action);
    }

    private int? Spender()
    {
        for (var i = 0; i < 20; i++)
        {
            var customer = _random.Next(Customers);
            if (_balances[customer] > 1_000)
            {
                return customer;
            }
        }
        return null;
    }

    private bool Chance(double p) => _random.NextDouble() < p;

    private DateTime At(int hour) =>
        _day.ToDateTime(new TimeOnly(hour, _random.Next(60), _random.Next(60)));

    /// <summary>People like round numbers, which is exactly what makes amounts poor evidence.</summary>
    private long Amount(int low, int high) =>
        Chance(0.45) ? Math.Max(1, _random.Next(low, high) / 500) * 500L : _random.Next(low, high);

    private string Reference(string kind) => Invariant($"{kind}-{_day:yyyyMMdd}-{_random.Next(1_000_000):000000}");

    private string Garble(string reference) => _random.NextDouble() switch
    {
        < 0.03 => "",
        < 0.07 => reference[..Domain.Matching.References.TruncatedLength],
        _ => reference,
    };

    private static long SwapDigits(long pence)
    {
        var digits = pence.ToString(CultureInfo.InvariantCulture).ToCharArray();
        for (var i = 0; i < digits.Length - 1; i++)
        {
            if (digits[i] != digits[i + 1] && digits[i + 1] != '0')
            {
                (digits[i], digits[i + 1]) = (digits[i + 1], digits[i]);
                return long.Parse(digits, CultureInfo.InvariantCulture);
            }
        }
        return pence;
    }

    private byte[] CashbookCsv()
    {
        var text = new StringBuilder(CsvFiles.CashHeader).Append('\n');
        foreach (var l in _cash)
        {
            text.Append(CultureInfo.InvariantCulture,
                $"{l.EntryId},{l.Account},{l.BookedAt:yyyy-MM-ddTHH:mm:ss},{l.Scheme},{l.Pence / 100m:0.00},{l.Reference},{l.Batch}\n");
        }
        return Encoding.UTF8.GetBytes(text.ToString());
    }

    private byte[] LedgerCsv()
    {
        var text = new StringBuilder(CsvFiles.LedgerHeader).Append('\n');
        foreach (var l in _ledger)
        {
            text.Append(CultureInfo.InvariantCulture, $"{l.EntryId},{l.Customer},{l.Pence / 100m:0.00}\n");
        }
        return Encoding.UTF8.GetBytes(text.ToString());
    }

    private byte[] StatementXml(string account)
    {
        var closing = _bankBalances[account];
        return Camt053Writer.Write(new Statement(
            $"{account}-{_day:yyyyMMdd}", account, _day, closing - _bank[account].Sum(l => l.Pence), closing, _bank[account]));
    }

    private static string Invariant(FormattableString text) => FormattableString.Invariant(text);
}
