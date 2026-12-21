using Safeguarding.Domain;
using Safeguarding.Domain.Matching;

namespace Safeguarding.Tests;

public sealed class MatchingTests
{
    private static readonly DateOnly Monday = new(2026, 9, 21);
    private static readonly DateOnly Tuesday = new(2026, 9, 22);
    private readonly UkCalendar _calendar = new();
    private int _next;

    private MatchResult Match(IEnumerable<CashItem> cash, IEnumerable<BankItem> bank, MatchingOptions? options = null) =>
        new MatchEngine(_calendar, options ?? MatchingOptions.Default).Match(cash, bank);

    private CashItem Cash(
        long pence, string reference = "", Scheme scheme = Scheme.FasterPayments, DateOnly? day = null, string? batch = null,
        string account = "A")
    {
        _next++;
        return new CashItem(_next, account, day ?? Monday, (day ?? Monday).ToDateTime(new TimeOnly(9, 0)).AddMinutes(_next), scheme, pence, reference, batch);
    }

    private BankItem Bank(
        long pence, string reference = "", Scheme scheme = Scheme.FasterPayments, DateOnly? day = null, string account = "A") =>
        new(++_next, account, day ?? Monday, scheme, pence, reference, "");

    private CashItem Card(long pence) => Cash(pence, scheme: Scheme.Card);

    private BankItem Settlement(long pence) => Bank(pence, scheme: Scheme.Card, day: Tuesday);

    [Theory]
    [InlineData("PP-0042", "pp 0042")]
    [InlineData("PP0042", "PP-0042")]
    public void References_match_whatever_the_case_and_punctuation(string ours, string theirs)
    {
        var result = Match([Cash(500, ours)], [Bank(500, theirs)]);
        Assert.Equal(MatchRule.Reference, Assert.Single(result.Groups).Rule);
    }

    [Fact]
    public void Same_reference_with_a_different_amount_is_never_matched()
    {
        var result = Match([Cash(540, "R1")], [Bank(450, "R1")]);
        Assert.Empty(result.Groups);
    }

    [Fact]
    public void A_second_bank_copy_stays_open()
    {
        var result = Match([Cash(-500, "R1")], [Bank(-500, "R1"), Bank(-500, "R1")]);
        Assert.Single(result.Groups);
        Assert.Single(result.OpenBank);
    }

    [Fact]
    public void A_bulk_file_matches_its_single_bank_line_only_when_the_total_agrees()
    {
        CashItem[] file = [Cash(-100, "a", Scheme.Bacs, batch: "F1"), Cash(-250, "b", Scheme.Bacs, batch: "F1")];
        Assert.Equal(MatchRule.BatchReference, Assert.Single(Match(file, [Bank(-350, "F1", Scheme.Bacs)]).Groups).Rule);
        Assert.Empty(Match(file, [Bank(-349, "F1", Scheme.Bacs)]).Groups);
    }

    [Fact]
    public void A_cut_short_reference_matches_when_only_one_payment_fits()
    {
        const string cut = "PAYOUT-20260921-12";
        CashItem one = Cash(-900, cut + "3456"), other = Cash(-800, cut + "9999");
        Assert.Equal([one.Id], Assert.Single(Match([one, other], [Bank(-900, cut)]).Groups).CashIds);
        Assert.Empty(Match([one, Cash(-900, cut + "7777")], [Bank(-900, cut)]).Groups);
    }

    [Fact]
    public void A_blank_reference_needs_the_only_payment_of_that_amount_on_both_sides()
    {
        Assert.Single(Match([Cash(1234, "x")], [Bank(1234)]).Groups);
        Assert.Empty(Match([Cash(1234, "x"), Cash(1234, "y")], [Bank(1234)]).Groups);
        Assert.Empty(Match([Cash(1234, "x")], [Bank(1234), Bank(1234)]).Groups);
    }

    [Fact]
    public void An_unknown_reference_is_evidence_against_a_match()
    {
        Assert.Empty(Match([Cash(1234, "TOPUP-1")], [Bank(1234, "SOMEONE ELSE")]).Groups);
    }

    [Fact]
    public void Accounts_never_mix()
    {
        Assert.Empty(Match([Cash(500, "R1", account: "A")], [Bank(500, "R1", account: "B")]).Groups);
    }

    [Fact]
    public void A_duplicate_and_its_reversal_cancel_out()
    {
        var result = Match([], [Bank(-500, "R1"), Bank(500, "R1")]);
        Assert.Equal(MatchRule.ReferenceTotal, Assert.Single(result.Groups).Rule);
        Assert.Empty(result.OpenBank);
    }

    [Fact]
    public void A_mistyped_receipt_closes_when_its_correction_arrives()
    {
        var result = Match([Cash(5400, "R1"), Cash(-900, "R1")], [Bank(4500, "R1")]);
        Assert.Equal(2, Assert.Single(result.Groups).CashIds.Count);
    }

    [Fact]
    public void A_settlement_is_traced_to_a_run_of_receipts()
    {
        CashItem[] cards = [Card(1711), Card(2309), Card(4127), Card(3613)];
        var result = Match(cards, [Settlement(1711 + 2309), Settlement(4127 + 3613)]);
        Assert.All(result.Groups, g => Assert.Equal(MatchRule.CutOffWindow, g.Rule));
        Assert.Empty(result.OpenCash);
    }

    [Fact]
    public void A_receipt_held_back_is_left_open()
    {
        CashItem[] cards = [Card(1711), Card(2309), Card(4127), Card(3613)];
        var result = Match(cards, [Settlement(1711 + 4127 + 3613)]);
        Assert.Equal(MatchRule.CutOffWindowLessOne, Assert.Single(result.Groups).Rule);
        Assert.Equal(cards[1], Assert.Single(result.OpenCash));
    }

    [Fact]
    public void Two_possible_answers_are_refused()
    {
        // 20 + 30 fits, and so does 30 + 20 one place along.
        var result = Match([Card(2000), Card(3000), Card(2000)], [Settlement(5000)]);
        Assert.Empty(result.Groups);
        Assert.Equal(RefusalReason.SeveralAnswers, Assert.Single(result.Refusals).Reason);
    }

    [Fact]
    public void One_answer_among_too_many_combinations_is_refused_as_luck()
    {
        long[] amounts = [1103, 2207, 3301, 4409, 5501, 6607, 7703, 8807, 9901, 1213, 2311, 3413, 4513, 5623];
        var cards = amounts.Select(Card).ToList();
        var line = Settlement(1103 + 3301 + 5501 + 7703 + 9901);
        var refusal = Assert.Single(Match(cards, [line]).Refusals);
        Assert.Equal(MatchRule.SubsetSum, refusal.Rule);
        Assert.True(refusal.Reason == RefusalReason.SeveralAnswers || refusal.ExpectedCoincidences > 0.05);

        var careless = Match(cards, [line], MatchingOptions.Default with { RefuseWeakEvidence = false });
        Assert.Single(careless.Groups);
    }

    [Fact]
    public void Two_lines_claiming_one_receipt_are_both_refused()
    {
        var result = Match([Card(1711), Card(2309)], [Settlement(1711), Settlement(1711)]);
        Assert.Empty(result.Groups);
        Assert.All(result.Refusals, r => Assert.Equal(RefusalReason.Contested, r.Reason));
        Assert.Equal(2, result.Refusals.Count);
    }

    [Fact]
    public void Card_money_is_not_expected_on_the_day_of_sale()
    {
        Assert.Empty(Match([Card(1711)], [Bank(1711, scheme: Scheme.Card, day: Monday)]).Groups);
    }

    [Fact]
    public void Round_amounts_make_coincidence_more_likely()
    {
        long[] round = [2000, 5000, 1000, 3000], odd = [2003, 4999, 1001, 2997];
        Assert.True(BatchSolver.ExpectedCoincidences(10, round) > 900 * BatchSolver.ExpectedCoincidences(10, odd));
    }

    /// <summary>
    /// Random days, shuffled. The order must not change the answer, every group must add up, and the open items must
    /// explain the gap between the two balances exactly.
    /// </summary>
    [Fact]
    public void Matching_is_order_free_and_always_proves()
    {
        for (var seed = 0; seed < 150; seed++)
        {
            var random = new Random(seed);
            var cash = Enumerable.Range(1, 40).Select(i => new CashItem(
                i, "A", Monday, Monday.ToDateTime(new TimeOnly(9, i)), (Scheme)random.Next(4),
                random.Next(1, 40) * 100 * (random.Next(4) == 0 ? -1 : 1), random.Next(3) == 0 ? "" : $"R{random.Next(30)}",
                random.Next(5) == 0 ? "F1" : null)).ToList();
            var bank = Enumerable.Range(1, 40).Select(i => new BankItem(
                i, "A", Tuesday, (Scheme)random.Next(4), random.Next(1, 80) * 100 * (random.Next(4) == 0 ? -1 : 1),
                random.Next(3) == 0 ? "" : $"R{random.Next(30)}", "")).ToList();

            var first = Match(cash, bank);
            random.Shuffle(System.Runtime.InteropServices.CollectionsMarshal.AsSpan(cash));
            random.Shuffle(System.Runtime.InteropServices.CollectionsMarshal.AsSpan(bank));
            var second = Match(cash, bank);

            Assert.Equal(first.Groups.Select(Describe), second.Groups.Select(Describe));
            Assert.All(first.Groups, g => Assert.Equal(
                cash.Where(c => g.CashIds.Contains(c.Id)).Sum(c => c.Pence),
                bank.Where(b => g.BankIds.Contains(b.Id)).Sum(b => b.Pence)));
            var position = Position.Build(
                Requirement.From([]), cash.Sum(c => c.Pence), bank.Sum(b => b.Pence), first.OpenCash, first.OpenBank);
            Assert.True(position.Proves);
        }
    }

    private static string Describe(MatchGroup g) => $"{g.Rule}:{string.Join(',', g.CashIds)}={string.Join(',', g.BankIds)}";

    [Fact]
    public void Subset_search_agrees_with_trying_everything()
    {
        var random = new Random(11);
        for (var round = 0; round < 300; round++)
        {
            var amounts = Enumerable.Range(0, random.Next(0, 11)).Select(_ => (long)random.Next(-20, 60)).ToArray();
            var target = random.Next(0, 150);
            var truth = Enumerable.Range(1, (1 << amounts.Length) - 1)
                .Count(mask => amounts.Where((_, i) => (mask & (1 << i)) != 0).Sum() == target);
            var answer = SubsetSum.Find(amounts, target);
            Assert.Equal(Math.Min(truth, 2), answer.Solutions);
            if (answer.Solutions > 0)
            {
                Assert.Equal(target, amounts.Where((_, i) => answer.Contains(i)).Sum());
            }
        }
    }
}
