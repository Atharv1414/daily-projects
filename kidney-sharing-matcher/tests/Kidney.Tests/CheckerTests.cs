using System.Text.Json;
using Kidney.Domain;
using Kidney.Optimiser;
using Kidney.Verification;

namespace Kidney.Tests;

/// <summary>A checker that always says yes would pass every other test, so these try to get a lie past it.</summary>
public class CheckerTests
{
    private readonly CompatibilityGraph _graph = Given.RandomPool(5, 90, 4);
    private readonly Certificate _honest;

    public CheckerTests() => _honest = HierarchicalMatcher.Solve(_graph, Policy.Uk).Certificate!;

    private void AssertRejected(Certificate certificate, string because)
    {
        var verdict = CertificateChecker.Check(_graph, certificate);
        Assert.False(verdict.Holds);
        Assert.Contains(because, verdict.Problem, StringComparison.Ordinal);
    }

    private Certificate WithProof(int goal, Func<PriceNode, ProofNode> change) =>
        _honest with { Goals = _honest.Goals.SetItem(goal, _honest.Goals[goal] with { Proof = change((PriceNode)_honest.Goals[goal].Proof) }) };

    [Fact]
    public void The_honest_certificate_passes_even_after_being_written_as_json()
    {
        var copy = JsonSerializer.Deserialize<Certificate>(JsonSerializer.Serialize(_honest))!;
        Assert.True(CertificateChecker.Check(_graph, copy).Holds);
    }

    [Fact]
    public void Leaving_out_an_exchange_is_noticed() =>
        AssertRejected(_honest with { Chosen = _honest.Chosen.RemoveAt(0) }, "The plan reaches");

    [Fact]
    public void A_worse_plan_with_honest_totals_has_no_proof()
    {
        var worse = GreedyMatcher.Solve(_graph).Exchanges;
        var goals = _honest.Goals.Select(g => g with { Best = worse.Sum(e => Policy.ValueOf(g.Goal, e)) });
        AssertRejected(_honest with { Chosen = [.. worse.Select(e => e.Members)], Goals = [.. goals] }, "better result");
    }

    [Fact]
    public void Using_somebody_twice_is_noticed() =>
        AssertRejected(_honest with { Chosen = _honest.Chosen.Add(_honest.Chosen[0]) }, "in two exchanges");

    [Fact]
    public void An_impossible_exchange_is_noticed()
    {
        int[] stranger = Enumerable.Range(0, _graph.Count).Where(j => j != 0 && !_graph.HasArc(0, j)).Take(1).Prepend(0).ToArray();
        AssertRejected(_honest with { Chosen = _honest.Chosen.Add([.. stranger]) }, "not possible");
    }

    [Fact]
    public void Lowering_a_price_breaks_the_proof()
    {
        var at = ((PriceNode)_honest.Goals[1].Proof).EntryPrices.IndexOf(((PriceNode)_honest.Goals[1].Proof).EntryPrices.Max());
        AssertRejected(WithProof(1, p => p with { EntryPrices = p.EntryPrices.SetItem(at, 0) }), "below its worth");
    }

    [Fact]
    public void Raising_a_price_leaves_room_for_something_better() =>
        AssertRejected(WithProof(1, p => p with { EntryPrices = p.EntryPrices.SetItem(0, p.EntryPrices[0] + 3 * PriceNode.Denominator) }), "better result");

    [Fact]
    public void Negative_prices_are_not_allowed() =>
        AssertRejected(WithProof(0, p => p with { EntryPrices = p.EntryPrices.SetItem(0, -1) }), "negative");

    [Fact]
    public void A_group_of_three_has_to_be_three_people() =>
        AssertRejected(WithProof(0, p => p with { TrioPrices = [new TrioPrice(1, 1, 2, 5)] }), "malformed");

    [Fact]
    public void Claiming_that_nothing_is_possible_needs_proof_too() =>
        AssertRejected(WithProof(0, p => p with { ShowsImpossible = true }), "better result");

    [Fact]
    public void Goals_cannot_be_reordered() =>
        AssertRejected(_honest with { Goals = [.. _honest.Goals.Reverse()] }, "in order");

    [Fact]
    public void A_certificate_does_not_carry_over_to_another_pool()
    {
        var other = Given.RandomPool(6, 90, 4);
        Assert.False(CertificateChecker.Check(other, _honest).Holds);
    }
}
