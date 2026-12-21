using Safeguarding.Domain;
using Safeguarding.Domain.Matching;

namespace Safeguarding.Tests;

public sealed class DomainTests
{
    private readonly UkCalendar _calendar = new();

    [Theory]
    [InlineData(2024, "2024-03-31")]
    [InlineData(2025, "2025-04-20")]
    [InlineData(2026, "2026-04-05")]
    [InlineData(2038, "2038-04-25")]
    public void Easter_falls_where_it_should(int year, string expected) =>
        Assert.Equal(DateOnly.Parse(expected, null), UkCalendar.EasterSunday(year));

    [Theory]
    [InlineData(2021, "2021-01-01 2021-04-02 2021-04-05 2021-05-03 2021-05-31 2021-08-30 2021-12-27 2021-12-28")]
    [InlineData(2022, "2022-01-03 2022-04-15 2022-04-18 2022-05-02 2022-05-30 2022-08-29 2022-12-26 2022-12-27")]
    [InlineData(2026, "2026-01-01 2026-04-03 2026-04-06 2026-05-04 2026-05-25 2026-08-31 2026-12-25 2026-12-28")]
    public void Holidays_move_off_the_weekend(int year, string expected) =>
        Assert.Equal(expected, string.Join(' ', _calendar.HolidaysIn(year).Order().Select(d => $"{d:yyyy-MM-dd}")));

    [Fact]
    public void Easter_weekend_ages_an_item_by_one_day()
    {
        DateOnly maundyThursday = new(2026, 4, 2), tuesday = new(2026, 4, 7);
        Assert.Equal(1, _calendar.WorkingDaysBetween(maundyThursday, tuesday));
        Assert.Equal(tuesday, _calendar.Next(maundyThursday));
    }

    [Fact]
    public void A_one_off_holiday_can_be_added()
    {
        DateOnly coronation = new(2023, 5, 8);
        Assert.True(_calendar.IsWorkingDay(coronation));
        Assert.False(new UkCalendar([coronation]).IsWorkingDay(coronation));
    }

    [Fact]
    public void One_customers_debt_never_reduces_what_is_owed_to_the_others()
    {
        var requirement = Requirement.From([10_000, -4_000, 2_500, 0]);
        Assert.Equal((12_500, 4_000, 2, 1),
            (requirement.Owed, requirement.Overdrawn, requirement.CustomersInCredit, requirement.CustomersOverdrawn));
        Assert.Equal(8_500, requirement.NettedTotal);
    }

    [Fact]
    public void Netting_would_hide_a_real_shortfall()
    {
        var position = Position.Build(Requirement.From([10_000, -4_000]), 7_000, 7_000, [], []);
        Assert.Equal(3_000, position.Shortfall);
        Assert.True(position.BankBalance > position.Requirement.NettedTotal);
    }

    [Fact]
    public void Money_in_doubt_is_not_counted()
    {
        var day = new DateOnly(2026, 9, 21);
        CashItem[] cash =
        [
            new(1, "A", day, default, Scheme.Card, 500, "", null), new(2, "A", day, default, Scheme.Bacs, -200, "", null),
        ];
        BankItem[] bank =
        [
            new(1, "A", day, Scheme.FasterPayments, 70, "", ""), new(2, "A", day, Scheme.FasterPayments, -30, "", ""),
        ];
        var position = Position.Build(Requirement.From([9_000]), 10_000, 10_000 - 500 + 200 + 70 - 30, cash, bank);
        Assert.True(position.Proves);
        Assert.Equal(10_000 - 500 - 30, position.Resource);
        Assert.False((position with { BankBalance = position.BankBalance + 1 }).Proves);
    }

    [Theory]
    [InlineData(54_00, 45_00, true)]
    [InlineData(-1_234, -1_324, true)]
    [InlineData(54_00, 54_09, false)]
    [InlineData(1_000, 100, false)]
    [InlineData(700, 700, false)]
    public void Swapped_digits_are_spotted(long a, long b, bool swapped) =>
        Assert.Equal(swapped, BreakClassifier.SwappedDigits(a, b));

    [Fact]
    public void Breaks_say_what_probably_happened()
    {
        DateOnly monday = new(2026, 9, 21), wednesday = new(2026, 9, 23);
        CashItem Cash(long id, long pence, string reference, Scheme scheme) =>
            new(id, "A", monday, default, scheme, pence, reference, null);
        BankItem Bank(long id, long pence, string reference, Scheme scheme = Scheme.FasterPayments) =>
            new(id, "A", wednesday, scheme, pence, reference, "");

        var result = new MatchResult(
            [],
            [Cash(1, 5400, "typo", Scheme.FasterPayments), Cash(2, 700, "late", Scheme.FasterPayments), Cash(3, 800, "", Scheme.Card)],
            [Bank(1, 4500, "typo"), Bank(2, -300, "copy"), Bank(3, 900, "who"), Bank(4, 5000, "", Scheme.Card)],
            [new Refusal(4, RefusalReason.SeveralAnswers, MatchRule.CutOffWindow, 0.01)]);
        var breaks = new BreakClassifier(_calendar).Classify(wednesday, result, (_, reference, _) => reference == "copy");

        BreakKind Kind(Side side, long id) => breaks.Single(b => b.Side == side && b.ItemId == id).Kind;
        Assert.Equal(BreakKind.AmountDiffers, Kind(Side.Cashbook, 1));
        Assert.Contains("swapped", breaks.First(b => b.Kind == BreakKind.AmountDiffers).Note, StringComparison.Ordinal);
        Assert.Equal(BreakKind.Overdue, Kind(Side.Cashbook, 2));
        Assert.Equal(BreakKind.InTransit, Kind(Side.Cashbook, 3));
        Assert.Equal(BreakKind.BankDuplicate, Kind(Side.Bank, 2));
        Assert.Equal(BreakKind.NotInCashbook, Kind(Side.Bank, 3));
        Assert.Equal(BreakKind.AmbiguousBatch, Kind(Side.Bank, 4));
        Assert.False(breaks[^1].NeedsAction);
    }
}
