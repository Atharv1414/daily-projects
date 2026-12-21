namespace Safeguarding.Domain.Matching;

/// <summary>
/// Pairs the firm's cashbook with the bank's statement. Pure: the same items always give the same matches, whatever
/// order they arrive in. Every accepted group adds up to the penny, so a match can never hide a difference.
/// </summary>
public sealed class MatchEngine(UkCalendar calendar, MatchingOptions options)
{
    public MatchResult Match(IEnumerable<CashItem> cash, IEnumerable<BankItem> bank)
    {
        var cashByAccount = cash.ToLookup(c => c.Account, StringComparer.Ordinal);
        var bankByAccount = bank.ToLookup(b => b.Account, StringComparer.Ordinal);
        var work = new List<Pass>();
        foreach (var account in cashByAccount.Select(g => g.Key)
            .Union(bankByAccount.Select(g => g.Key), StringComparer.Ordinal).Order(StringComparer.Ordinal))
        {
            var pass = new Pass(cashByAccount[account], bankByAccount[account], calendar, options);
            pass.Run();
            work.Add(pass);
        }
        return new MatchResult(
            [.. work.SelectMany(w => w.Groups)],
            [.. work.SelectMany(w => w.Cash.Values)],
            [.. work.SelectMany(w => w.Bank.Values)],
            [.. work.SelectMany(w => w.Refusals.Values)]);
    }

    /// <summary>One account's matching. Accounts never mix: money in the wrong account is itself a finding.</summary>
    private sealed class Pass(
        IEnumerable<CashItem> cash, IEnumerable<BankItem> bank, UkCalendar calendar, MatchingOptions options)
    {
        public SortedDictionary<long, CashItem> Cash { get; } = new(cash.ToDictionary(c => c.Id));

        public SortedDictionary<long, BankItem> Bank { get; } = new(bank.ToDictionary(b => b.Id));

        public List<MatchGroup> Groups { get; } = [];

        public SortedDictionary<long, Refusal> Refusals { get; } = [];

        public void Run()
        {
            ByReference();
            ByBatchReference();
            ByTruncatedReference();
            ByReferenceTotal();
            ByAmountAndDate();
            ByCombination();
        }

        private void ByReference()
        {
            var byReference = Cash.Values
                .Where(c => c.Reference.Length > 0)
                .GroupBy(c => (References.Normalise(c.Reference), c.Pence))
                .ToDictionary(g => g.Key, g => new Queue<CashItem>(g));
            foreach (var line in Bank.Values.Where(b => b.Reference.Length > 0).ToList())
            {
                if (byReference.TryGetValue((References.Normalise(line.Reference), line.Pence), out var queue)
                    && queue.TryDequeue(out var item))
                {
                    Accept(MatchRule.Reference, [item], line);
                }
            }
        }

        private void ByBatchReference()
        {
            var batches = Cash.Values
                .Where(c => !string.IsNullOrEmpty(c.Batch))
                .GroupBy(c => References.Normalise(c.Batch!), StringComparer.Ordinal)
                .ToDictionary(g => g.Key, g => g.ToList(), StringComparer.Ordinal);
            foreach (var line in Bank.Values.ToList())
            {
                var key = References.Normalise(line.Reference);
                if (batches.TryGetValue(key, out var members) && members.Sum(m => m.Pence) == line.Pence)
                {
                    Accept(MatchRule.BatchReference, members, line);
                    batches.Remove(key);
                }
            }
        }

        /// <summary>
        /// Some banks cut a payment reference at 18 characters. The start of the reference and the exact amount
        /// together are good evidence, but only when they point at one item in each direction.
        /// </summary>
        private void ByTruncatedReference() => AcceptMutuallyUnique(
            MatchRule.TruncatedReference,
            line => line.Reference.Length == References.TruncatedLength,
            (line, item) => item.Pence == line.Pence
                && item.Reference.Length > line.Reference.Length
                && item.Reference.StartsWith(line.Reference, StringComparison.OrdinalIgnoreCase));

        /// <summary>
        /// Corrections. When every open item with one reference is taken together and the two sides agree, the story is
        /// complete: a mistyped receipt plus its correction, a bank's duplicate plus its reversal, or a credit the firm
        /// took back because the money never came.
        /// </summary>
        private void ByReferenceTotal()
        {
            var cashSide = Cash.Values.Where(c => c.Reference.Length > 0).ToLookup(c => References.Normalise(c.Reference));
            var bankSide = Bank.Values.Where(b => b.Reference.Length > 0).ToLookup(b => References.Normalise(b.Reference));
            foreach (var key in cashSide.Concat<IGrouping<string, object>>(bankSide)
                .Select(g => g.Key).Distinct().Order(StringComparer.Ordinal).ToList())
            {
                var (items, lines) = (cashSide[key].ToList(), bankSide[key].ToList());
                if (items.Count + lines.Count > 1 && items.Sum(i => i.Pence) == lines.Sum(l => l.Pence))
                {
                    Accept(MatchRule.ReferenceTotal, items, lines);
                }
            }
        }

        /// <summary>
        /// Only for lines with no reference at all. A line with a reference the firm does not know is evidence
        /// against a match, not a gap to fill in.
        /// </summary>
        private void ByAmountAndDate() => AcceptMutuallyUnique(
            MatchRule.AmountAndDate,
            line => line.Reference.Length == 0 && line.Scheme != Scheme.Card,
            (line, item) => item.Pence == line.Pence && item.Scheme == line.Scheme && Settles(item, line));

        private void AcceptMutuallyUnique(
            MatchRule rule, Func<BankItem, bool> applies, Func<BankItem, CashItem, bool> fits)
        {
            var byAmount = Cash.Values.ToLookup(c => c.Pence);
            var proposals = Bank.Values
                .Where(applies)
                .Select(line => (Line: line, Items: byAmount[line.Pence].Where(c => fits(line, c)).Take(2).ToList()))
                .Where(p => p.Items.Count == 1)
                .ToList();
            foreach (var claim in proposals.GroupBy(p => p.Items[0].Id).Where(g => g.Count() == 1).Select(g => g.Single()))
            {
                Accept(rule, claim.Items, claim.Line);
            }
        }

        /// <summary>
        /// Settlement lines are solved in rounds. Each round looks at every open line against the same receipts, then
        /// accepts only the answers that do not overlap, so the order of the lines cannot matter. Accepting some
        /// removes receipts from play, which can make another line's answer unique in the next round.
        /// </summary>
        private void ByCombination()
        {
            var progress = true;
            while (progress)
            {
                progress = false;
                var proposals = new List<(BankItem Line, BatchSolver.Proposal Proposal)>();
                Refusals.Clear();
                foreach (var line in Bank.Values.Where(b => b.Scheme == Scheme.Card && b.Pence > 0))
                {
                    var receipts = Cash.Values
                        .Where(c => c.Scheme == Scheme.Card && c.Pence > 0 && Settles(c, line))
                        .OrderBy(c => c.BookedAt).ThenBy(c => c.Id).ToList();
                    if (BatchSolver.Solve(receipts, line.Pence, options) is not { } proposal)
                    {
                        continue;
                    }
                    if (Objection(proposal) is { } reason)
                    {
                        Refusals[line.Id] = new Refusal(line.Id, reason, proposal.Rule, proposal.Coincidences);
                        continue;
                    }
                    proposals.Add((line, proposal));
                }

                var claims = proposals.SelectMany(p => p.Proposal.Items).CountBy(i => i.Id)
                    .ToDictionary(p => p.Key, p => p.Value);
                foreach (var (line, proposal) in proposals)
                {
                    var contested = options.RefuseWeakEvidence
                        ? proposal.Items.Any(i => claims[i.Id] > 1)
                        : proposal.Items.Any(i => !Cash.ContainsKey(i.Id));
                    if (contested)
                    {
                        Refusals[line.Id] = new Refusal(
                            line.Id, RefusalReason.Contested, proposal.Rule, proposal.Coincidences);
                        continue;
                    }
                    Accept(proposal.Rule, proposal.Items, line, proposal.Coincidences);
                    progress = true;
                }
            }
        }

        private RefusalReason? Objection(BatchSolver.Proposal proposal)
        {
            if (!options.RefuseWeakEvidence)
            {
                return null;
            }
            return proposal.Solutions > 1 ? RefusalReason.SeveralAnswers
                : proposal.Coincidences > options.MaxExpectedCoincidences ? RefusalReason.WeakEvidence
                : null;
        }

        /// <summary>Card money never arrives on the day of the sale, which halves the receipts in play.</summary>
        private bool Settles(CashItem item, BankItem line) =>
            (item.Scheme == Scheme.Card ? item.Day < line.Day : item.Day <= line.Day)
            && calendar.WorkingDaysBetween(item.Day, line.Day) <= options.MaxSettlementDays;

        private void Accept(MatchRule rule, IReadOnlyList<CashItem> items, BankItem line, double coincidences = 0) =>
            Accept(rule, items, [line], coincidences);

        private void Accept(
            MatchRule rule, IReadOnlyList<CashItem> items, IReadOnlyList<BankItem> lines, double coincidences = 0)
        {
            if (items.Sum(i => i.Pence) != lines.Sum(l => l.Pence))
            {
                throw new InvalidOperationException($"Rule {rule} proposed a group that does not add up.");
            }
            Groups.Add(new MatchGroup(rule, [.. items.Select(i => i.Id)], [.. lines.Select(l => l.Id)], coincidences));
            foreach (var item in items)
            {
                Cash.Remove(item.Id);
            }
            foreach (var line in lines)
            {
                Bank.Remove(line.Id);
            }
        }
    }
}

public static class References
{
    /// <summary>The longest reference a Faster Payment shows on some statements.</summary>
    public const int TruncatedLength = 18;

    /// <summary>Upper case, letters and digits only: "pp-w 0042" and "PPW0042" are the same reference.</summary>
    public static string Normalise(string reference) =>
        string.Create(reference.Count(char.IsAsciiLetterOrDigit), reference, static (span, source) =>
        {
            var i = 0;
            foreach (var c in source.Where(char.IsAsciiLetterOrDigit))
            {
                span[i++] = char.ToUpperInvariant(c);
            }
        });
}
