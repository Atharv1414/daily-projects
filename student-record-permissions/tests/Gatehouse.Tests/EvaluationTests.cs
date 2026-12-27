using Gatehouse.Core.Evaluation;
using Gatehouse.Core.Schemas;

namespace Gatehouse.Tests;

public class EvaluationTests
{
    private const string Folders = """
        type user
        type group {
            relation member: user | group#member
            relation banned: user | group#member
            permission active = member - banned
        }
        type folder {
            relation parent: folder
            relation owner: user | group#active
            relation viewer: user | group#member
            relation blocked: user | group#member
            permission view = (viewer + owner + parent->view) - blocked
            permission audit = view & owner
        }
        """;

    private static readonly DateTimeOffset Now = TestStore.Start;
    private static readonly Schema Rules = Schema.Compile(Folders);

    [Fact]
    public void CollegePolicy_PassesItsOwnExamples()
    {
        var text = File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "policy", "college.tests"));
        var results = PolicyTests.Parse(text).Run(Schema.Compile(TestStore.CollegeRules));
        Assert.True(results.Count >= 15);
        Assert.All(results, r => Assert.True(r.Passed, $"line {r.Expectation.Line}: {r.Expectation.Scenario}"));
    }

    [Theory]
    [InlineData("allow user:a fly")]
    [InlineData("given nonsense")]
    [InlineData("perhaps user:a view student:s1")]
    public void PolicyTests_NameTheLineThatCannotBeRead(string line)
    {
        var error = Assert.Throws<FormatException>(() => PolicyTests.Parse("now 2026-01-01\n" + line));
        Assert.StartsWith("line 2:", error.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void Check_HandlesGroupsThatContainEachOther()
    {
        var data = Data("group:a#member@group:b#member", "group:b#member@group:c#member", "group:c#member@group:a#member", "group:b#member@user:ann", "folder:f#viewer@group:c#member");
        Assert.True(Check(data, "ann", "f"));
        Assert.False(Check(data, "bob", "f"));
        Assert.Equal(["user:ann"], new SubjectLister(Rules, data, Now).List(ObjectRef.Parse("group:a"), "member").Select(s => s.ToString()));
    }

    /// <summary>
    /// While a is being answered, b asks a again and gets a provisional "no". Remembering b's "no"
    /// would be wrong: b does contain ann, through a.
    /// </summary>
    [Fact]
    public void Check_DoesNotRememberAnAnswerThatWasOnlyProvisional()
    {
        var data = Data("group:a#member@group:b#member", "group:b#member@group:a#member", "group:a#member@group:z#member", "group:z#member@user:ann");
        var checker = new PermissionChecker(Rules, data, ObjectRef.Parse("user:ann"), Now);
        Assert.True(checker.Check(ObjectRef.Parse("group:a"), "member").Allowed);
        Assert.True(checker.Check(ObjectRef.Parse("group:b"), "member").Allowed);
    }

    [Fact]
    public void Check_StopsAtTheDepthLimitInsteadOfGuessing()
    {
        var facts = Enumerable.Range(0, 100).Select(i => $"folder:f{i}#parent@folder:f{i + 1}").Append("folder:f100#viewer@user:ann").ToArray();
        Assert.Throws<EvaluationLimitException>(() => Check(Data(facts), "ann", "f0"));
        Assert.True(Check(Data(facts), "ann", "f80"));
    }

    [Fact]
    public void Check_StopsAtTheReadLimit()
    {
        var facts = Enumerable.Range(0, 50).Select(i => $"folder:f#viewer@group:g{i}#member").ToArray();
        var checker = new PermissionChecker(Rules, Data(facts), ObjectRef.Parse("user:ann"), Now, limits: new EvaluationLimits(MaxReads: 20));
        Assert.Throws<EvaluationLimitException>(() => checker.Check(ObjectRef.Parse("folder:f"), "view"));
    }

    [Fact]
    public void Decision_KnowsHowLongItLasts()
    {
        var soon = Now.AddDays(3);
        var data = new MemoryRelationships(
        [
            Relationship.Parse("folder:f#viewer@user:ann"),
            Relationship.Parse("folder:f#blocked@user:ann", soon),
            Relationship.Parse("folder:g#viewer@user:ann", soon),
        ]);
        var checker = new PermissionChecker(Rules, data, ObjectRef.Parse("user:ann"), Now);

        // A "no" can run out too: the block ends, and with it the refusal.
        var blocked = checker.Check(ObjectRef.Parse("folder:f"), "view");
        Assert.Equal((false, soon), (blocked.Allowed, blocked.ValidUntil));
        var allowed = checker.Check(ObjectRef.Parse("folder:g"), "view");
        Assert.Equal((true, soon), (allowed.Allowed, allowed.ValidUntil));
        Assert.True(new PermissionChecker(Rules, data, ObjectRef.Parse("user:ann"), soon).Check(ObjectRef.Parse("folder:f"), "view").Allowed);
    }

    /// <summary>An exception to a block can end, and then the block bites: a "yes" that runs out by a double negative.</summary>
    [Fact]
    public void Decision_EndsWhenAnExceptionToABlockEnds()
    {
        var soon = Now.AddDays(3);
        var rules = Schema.Compile("type user type doc { relation reader: user relation blocked: user relation pardoned: user permission view = reader - (blocked - pardoned) }");
        var data = new MemoryRelationships(
        [
            Relationship.Parse("doc:d#reader@user:ann"),
            Relationship.Parse("doc:d#blocked@user:ann"),
            Relationship.Parse("doc:d#pardoned@user:ann", soon),
        ]);
        var before = new PermissionChecker(rules, data, ObjectRef.Parse("user:ann"), Now).Check(ObjectRef.Parse("doc:d"), "view");
        Assert.Equal((true, soon), (before.Allowed, before.ValidUntil));
        Assert.False(new PermissionChecker(rules, data, ObjectRef.Parse("user:ann"), soon).Check(ObjectRef.Parse("doc:d"), "view").Allowed);
    }

    /// <summary>
    /// Ann is banned, but only by way of a group loop that takes a second pass to see. If the ban were
    /// read half-finished, she would slip into f0, and f0 and f1 would then keep vouching for each other.
    /// </summary>
    [Fact]
    public void List_FinishesTheRemovedSideBeforeTakingItAway()
    {
        var data = Data(
            "group:g1#member@group:g2#member", "group:g2#member@group:g1#member", "group:g1#member@user:ann",
            "group:g0#member@group:g1#member", "group:g0#banned@group:g2#member",
            "folder:f0#owner@group:g0#active", "folder:f0#parent@folder:f1", "folder:f1#parent@folder:f0");
        Assert.Empty(new SubjectLister(Rules, data, Now).List(ObjectRef.Parse("folder:f0"), "view"));
        Assert.False(Check(data, "ann", "f0"));
    }

    [Fact]
    public void Explain_ShowsTheProofOrTheBlock()
    {
        var data = Data("folder:f#parent@folder:top", "folder:top#viewer@group:g#member", "group:g#member@user:ann", "group:g#member@user:bob", "folder:f#blocked@user:bob");
        var yes = Explain(data, "ann");
        Assert.True(yes.Allowed);
        Assert.Contains("group:g#member@user:ann", Flatten(yes));
        var no = Explain(data, "bob");
        Assert.False(no.Allowed);
        Assert.Contains("removed by an exclusion", Flatten(no));
    }

    /// <summary>
    /// 300 random worlds with loops, bans and end dates. Four ways to answer must agree: the
    /// checker, the subject lister, the resource lister and a slow, obvious calculation.
    /// </summary>
    [Fact]
    public void AllEvaluators_AgreeWithASlowReferenceCalculation()
    {
        var allowed = 0;
        var asked = 0;
        for (var seed = 0; seed < 300; seed++)
        {
            var data = RandomWorld(new Random(seed));
            var truth = Reference.Solve(data);
            var reader = new MemoryRelationships(data);
            var lister = new SubjectLister(Rules, reader, Now);
            var backwards = new ResourceLister(Rules, reader);
            var users = Enumerable.Range(0, 5).Select(u => new ObjectRef("user", $"u{u}")).ToList();
            var folders = Enumerable.Range(0, 5).Select(f => new ObjectRef("folder", $"f{f}")).ToList();
            foreach (var permission in new[] { "view", "audit" })
            {
                foreach (var folder in folders)
                {
                    var expected = truth[(folder, permission)];
                    Assert.True(expected.SetEquals(lister.List(folder, permission)), $"seed {seed} who {permission} {folder}");
                }

                foreach (var user in users)
                {
                    var checker = new PermissionChecker(Rules, reader, user, Now);
                    var expected = folders.Where(f => truth[(f, permission)].Contains(user)).ToList();
                    Assert.Equal(expected, folders.Where(f => checker.Check(f, permission).Allowed));
                    Assert.Equal(expected, backwards.List(user, "folder", permission, Now));
                    allowed += expected.Count;
                    asked += folders.Count;
                }
            }
        }

        // The worlds must be interesting: neither all "yes" nor all "no".
        Assert.InRange((double)allowed / asked, 0.1, 0.9);
    }

    [Fact]
    public void Decisions_StayTrueUntilTheMomentTheyPromise()
    {
        for (var seed = 0; seed < 100; seed++)
        {
            var reader = new MemoryRelationships(RandomWorld(new Random(seed)));
            foreach (var folder in Enumerable.Range(0, 5).Select(f => new ObjectRef("folder", $"f{f}")))
            {
                var user = new ObjectRef("user", $"u{seed % 5}");
                var decision = new PermissionChecker(Rules, reader, user, Now).Check(folder, "view");
                foreach (var later in new[] { 1, 2, 3, 4, 5 }.Select(d => Now.AddDays(d).AddSeconds(-1)).Where(t => t < decision.ValidUntil))
                {
                    Assert.Equal(decision.Allowed, new PermissionChecker(Rules, reader, user, later).Check(folder, "view").Allowed);
                }
            }
        }
    }

    [Fact]
    public void Impact_ListsExactlyWhoGainsAndLoses()
    {
        var data = Data("folder:f#viewer@user:ann", "folder:f#owner@user:bob", "folder:g#viewer@user:ann");
        var stricter = Schema.Compile(Folders.Replace("permission audit = view & owner", "permission audit = view", StringComparison.Ordinal)
            .Replace("(viewer + owner + parent->view) - blocked", "(owner + parent->view) - blocked", StringComparison.Ordinal));
        var impact = ImpactAnalyser.Compare(Rules, stricter, data, Now);
        Assert.Empty(impact.Gained);
        Assert.Equal(["user:ann view folder:f", "user:ann view folder:g"], impact.Lost.Select(c => c.ToString()).Order());
        Assert.NotEqual(impact.ApprovalCode(stricter), impact.ApprovalCode(Rules));
    }

    private static List<Relationship> RandomWorld(Random random)
    {
        string User() => $"user:u{random.Next(5)}";
        string Group() => $"group:g{random.Next(4)}";
        string Folder() => $"folder:f{random.Next(5)}";
        var facts = new Dictionary<string, Relationship>();
        for (var i = 0; i < 22; i++)
        {
            var fact = random.Next(10) switch
            {
                0 or 1 => $"{Group()}#member@{User()}",
                2 or 3 => $"{Group()}#member@{Group()}#member",
                4 => $"{Group()}#banned@{(random.Next(2) == 0 ? User() : Group() + "#member")}",
                5 => $"{Folder()}#owner@{Group()}#active",
                6 => $"{Folder()}#viewer@{Group()}#member",
                7 => $"{Folder()}#blocked@{(random.Next(3) == 0 ? Group() + "#member" : User())}",
                8 => $"{Folder()}#owner@{User()}",
                _ => $"{Folder()}#parent@{Folder()}",
            };
            facts[fact] = Relationship.Parse(fact, random.Next(4) == 0 ? Now.AddDays(random.Next(-2, 5)) : null);
        }

        return [.. facts.Values];
    }

    private static MemoryRelationships Data(params string[] facts) => new(facts.Select(f => Relationship.Parse(f)));

    private static bool Check(MemoryRelationships data, string user, string folder) =>
        new PermissionChecker(Rules, data, new ObjectRef("user", user), Now).Check(new ObjectRef("folder", folder), "view").Allowed;

    private static Reason Explain(MemoryRelationships data, string user) =>
        new PermissionChecker(Rules, data, new ObjectRef("user", user), Now, explain: true).Check(ObjectRef.Parse("folder:f"), "view").Reason!;

    private static List<string> Flatten(Reason reason) => [reason.Text, .. reason.Because.SelectMany(Flatten)];

    /// <summary>The folder rules written out by hand, layer by layer, repeated until nothing changes.</summary>
    private static class Reference
    {
        public static Dictionary<(ObjectRef, string), HashSet<ObjectRef>> Solve(List<Relationship> data)
        {
            var live = data.Where(r => r.IsActiveAt(Now)).ToList();
            var sets = new Dictionary<(ObjectRef, string), HashSet<ObjectRef>>();
            var groups = Enumerable.Range(0, 4).Select(g => new ObjectRef("group", $"g{g}")).ToList();
            var folders = Enumerable.Range(0, 5).Select(f => new ObjectRef("folder", $"f{f}")).ToList();
            HashSet<ObjectRef> Get(ObjectRef o, string n) => sets.TryGetValue((o, n), out var s) ? s : sets[(o, n)] = [];
            HashSet<ObjectRef> Stored(ObjectRef o, string n) =>
                [.. live.Where(r => r.Resource == o && r.Relation == n).SelectMany(r => r.Subject.Relation is { } rel ? Get(r.Subject.Target, rel) : [r.Subject.Target])];
            void Repeat(IEnumerable<ObjectRef> objects, string name, Func<ObjectRef, IEnumerable<ObjectRef>> rule)
            {
                bool grew;
                do
                {
                    grew = false;
                    foreach (var o in objects)
                    {
                        var set = Get(o, name);
                        var size = set.Count;
                        set.UnionWith(rule(o).ToList());
                        grew |= set.Count > size;
                    }
                }
                while (grew);
            }

            Repeat(groups, "member", g => Stored(g, "member"));
            Repeat(groups, "banned", g => Stored(g, "banned"));
            Repeat(groups, "active", g => Get(g, "member").Except(Get(g, "banned")));
            foreach (var relation in new[] { "owner", "viewer", "blocked" })
            {
                Repeat(folders, relation, f => Stored(f, relation));
            }

            Repeat(folders, "view", f => Get(f, "viewer").Union(Get(f, "owner"))
                .Union(live.Where(r => r.Resource == f && r.Relation == "parent").SelectMany(r => Get(r.Subject.Target, "view")))
                .Except(Get(f, "blocked")));
            Repeat(folders, "audit", f => Get(f, "view").Intersect(Get(f, "owner")));
            return sets;
        }
    }
}
