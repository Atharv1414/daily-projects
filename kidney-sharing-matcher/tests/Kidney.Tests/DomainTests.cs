using Kidney.Application;
using Kidney.Domain;

namespace Kidney.Tests;

public class DomainTests
{
    [Theory]
    [InlineData(BloodGroup.O, BloodGroup.AB, true)]
    [InlineData(BloodGroup.O, BloodGroup.O, true)]
    [InlineData(BloodGroup.A, BloodGroup.O, false)]
    [InlineData(BloodGroup.A, BloodGroup.AB, true)]
    [InlineData(BloodGroup.B, BloodGroup.A, false)]
    [InlineData(BloodGroup.AB, BloodGroup.A, false)]
    [InlineData(BloodGroup.AB, BloodGroup.AB, true)]
    public void Blood_groups_follow_the_ABO_rules(BloodGroup donor, BloodGroup patient, bool expected) =>
        Assert.Equal(expected, donor.CanGiveTo(patient));

    [Fact]
    public void An_antibody_to_anything_the_donor_carries_rules_the_match_out()
    {
        var donor = Given.Pair("D", donorTissue: "A1 A3 B7 B8 DR15 DR4").Donor;
        Assert.True(Compatibility.IsCompatible(donor, Given.Pair("P", antibodies: "B44 DR7").Recipient!));
        Assert.False(Compatibility.IsCompatible(donor, Given.Pair("P", antibodies: "B44 A3").Recipient!));
    }

    [Theory]
    [InlineData("A1 A2 B7 B8 DR1 DR4", 1)]
    [InlineData("A1 A3 B7 B8 DR1 DR4", 2)] // an A mismatch alone
    [InlineData("A1 A2 B7 B44 DR1 DR4", 2)]
    [InlineData("A1 A2 B44 B35 DR1 DR4", 3)]
    [InlineData("A1 A2 B7 B44 DR1 DR7", 3)]
    [InlineData("A1 A2 B44 B35 DR1 DR7", 4)]
    [InlineData("A1 A2 B7 B8 DR7 DR11", 4)]
    public void Tissue_mismatch_levels_follow_the_published_table(string donorTissue, int level)
    {
        var donor = Given.Pair("D", donorTissue: donorTissue).Donor;
        Assert.Equal(level, Compatibility.MismatchLevel(donor, Given.Pair("P").Recipient!));
    }

    [Fact]
    public void A_score_adds_waiting_sensitisation_tissue_and_age()
    {
        var from = Given.Pair("F", age: 30);
        var to = Given.Pair("T", age: 45, runs: 2, sensitisation: 91);

        // 2 runs × 50, 91% ÷ 2, no mismatches 15, ages within 20 years 3, and 0.085 for a 15-year gap
        Assert.Equal(100_000 + 45_500 + 15_000 + 3_000 + 85, MatchScore.Of(from, to));
        Assert.Equal(0, MatchScore.Of(from, Given.Altruist("A")));
    }

    [Fact]
    public void A_twenty_year_gap_still_earns_the_age_points_and_twenty_one_does_not()
    {
        var at20 = MatchScore.Of(Given.Pair("F", age: 30), Given.Pair("T", age: 50));
        var at21 = MatchScore.Of(Given.Pair("F", age: 30), Given.Pair("T", age: 51));
        Assert.Equal(3_001, at20 - at21);
    }

    [Theory]
    [InlineData("A1 A2 B7 B8")]
    [InlineData("A1 A2 A3 B7 DR1")]
    [InlineData("A1 B7 DR99")]
    public void An_incomplete_or_unknown_tissue_type_is_refused(string text) =>
        Assert.Throws<KidneyException>(() => AntigenSet.ParseTissueType(text));

    [Fact]
    public void Antigen_lists_survive_a_round_trip()
    {
        var set = AntigenSet.Parse("dr103, A1 B62 A68");
        Assert.Equal("A1 A68 B62 DR103", set.ToString());
        Assert.Equal(set, AntigenSet.Parse(set.ToString()));
    }

    [Fact]
    public void Each_exchange_is_found_once_whatever_it_starts_from()
    {
        var graph = Given.Gifts(3, (0, 1), (1, 2), (2, 0), (1, 0));
        var found = ExchangeFinder.FindAll(graph);
        Assert.Equal(2, found.Length);
        var three = Assert.Single(found, e => e.Size == 3);
        Assert.Equal([0, 1, 2], three.Members.AsEnumerable());
        Assert.Equal(1, three.BackArcs);
        Assert.Equal(three.Members.AsEnumerable(), Exchange.Create(graph, 2, 0, 1).Members);
    }

    [Fact]
    public void Both_directions_of_a_fully_connected_trio_are_different_exchanges()
    {
        var graph = Given.Gifts(3, (0, 1), (1, 2), (2, 0), (1, 0), (2, 1), (0, 2));
        var threes = ExchangeFinder.FindAll(graph).Where(e => e.Size == 3).ToArray();
        Assert.Equal(2, threes.Length);
        Assert.All(threes, e => Assert.Equal(3, e.BackArcs));
    }

    [Fact]
    public void A_chain_starts_with_its_altruist_and_never_has_two()
    {
        var graph = CompatibilityGraph.Build([Given.Altruist("A1"), Given.Altruist("A2"), Given.Pair("P1"), Given.Pair("P2")]);
        var chains = ExchangeFinder.FindAll(graph).Where(e => e.IsChain).ToArray();
        Assert.NotEmpty(chains);
        Assert.All(chains, e => Assert.True(graph.Participants[e.Members[0]].IsAltruist));
        Assert.All(chains, e => Assert.Single(e.Members, m => graph.Participants[m].IsAltruist));
        Assert.All(chains, e => Assert.True(e.IsEffectivePair)); // the altruist and the first pair could go ahead alone
    }

    [Fact]
    public void The_fingerprint_ignores_order_and_notices_change()
    {
        Participant[] people = [Given.Pair("P1"), Given.Pair("P2"), Given.Pair("P3", runs: 1)];
        var original = CompatibilityGraph.Build(people).Fingerprint();
        Assert.Equal(original, CompatibilityGraph.Build(people.Reverse()).Fingerprint());
        people[2] = people[2] with { PreviousRuns = 2 };
        Assert.NotEqual(original, CompatibilityGraph.Build(people).Fingerprint());
    }

    [Fact]
    public void Nobody_can_be_in_the_pool_twice() =>
        Assert.Throws<KidneyException>(() => CompatibilityGraph.Build([Given.Pair("P1"), Given.Pair("P1")]));

    [Fact]
    public void Made_up_pairs_cannot_give_directly_and_do_not_reject_themselves()
    {
        foreach (var pair in new PoolGenerator(3).Pairs(200))
        {
            Assert.False(Compatibility.IsCompatible(pair.Donor, pair.Recipient!));
            Assert.False(pair.Recipient!.Tissue.Overlaps(pair.Recipient.Antibodies));
            Assert.InRange(pair.Recipient.Sensitisation, 0, 100);
        }
    }
}
