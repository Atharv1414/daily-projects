using Gatehouse.Core.Schemas;
using Gatehouse.Storage;
using Microsoft.Data.Sqlite;

namespace Gatehouse.Tests;

public sealed class StoreTests : IDisposable
{
    private readonly TestStore _t = new();

    public void Dispose() => _t.Dispose();

    /// <summary>
    /// The case the tokens exist for. Tess is taken off the student, and then a note about her is written.
    /// An answer from a few seconds ago would show it to her.
    /// </summary>
    [Fact]
    public void Token_PreventsAnAnswerFromBeforeTheRemoval()
    {
        _t.Put("student:s1#tutor@user:tess");
        Assert.True(_t.Can("user:tess", "view_profile", "student:s1"));
        var token = _t.Remove("student:s1#tutor@user:tess");

        Assert.True(_t.Can("user:tess", "view_profile", "student:s1", Freshness.Any));
        Assert.False(_t.Can("user:tess", "view_profile", "student:s1", new Freshness(AtLeast: token)));
    }

    [Fact]
    public void WithoutAToken_AnswersAreNeverOlderThanTheLimit()
    {
        _t.Put("student:s1#tutor@user:tess");
        Assert.True(_t.Can("user:tess", "view_profile", "student:s1"));
        _t.Remove("student:s1#tutor@user:tess");
        _t.Time.Now += TimeSpan.FromSeconds(4.9);
        Assert.True(_t.Can("user:tess", "view_profile", "student:s1", Freshness.Any));
        _t.Time.Now += TimeSpan.FromSeconds(0.1);
        Assert.False(_t.Can("user:tess", "view_profile", "student:s1", Freshness.Any));
    }

    [Fact]
    public void CachedYes_EndsWithTheRelationship()
    {
        _t.PutUntil("student:s1#guardian@user:mum", TestStore.Start.AddSeconds(3));
        Assert.True(_t.Can("user:mum", "view_attendance", "student:s1", Freshness.Any));
        _t.Time.Now += TimeSpan.FromSeconds(2.9);
        Assert.True(_t.Can("user:mum", "view_attendance", "student:s1", Freshness.Any));
        Assert.Equal(1, _t.Service.Cache.Hits);
        _t.Time.Now += TimeSpan.FromSeconds(0.1);
        Assert.False(_t.Can("user:mum", "view_attendance", "student:s1", Freshness.Any));
    }

    [Fact]
    public void AsOf_AnswersWithThePeopleTheRulesAndTheEndDatesOfThatDay()
    {
        _t.PutUntil("student:s1#guardian@user:mum", TestStore.Start.AddDays(10));
        _t.Time.Now += TimeSpan.FromDays(20);
        _t.Remove("student:s1#guardian@user:mum");
        var strict = TestStore.CollegeRules.Replace("view_attendance = self + guardian +", "view_attendance = self +", StringComparison.Ordinal);
        _t.Store.PublishSchema(Schema.Compile(strict), "test", _t.Store.PreviewSchema(Schema.Compile(strict)).Code);

        Assert.True(_t.Can("user:mum", "view_attendance", "student:s1", new Freshness(AsOf: TestStore.Start.AddDays(5))));
        Assert.False(_t.Can("user:mum", "view_attendance", "student:s1", new Freshness(AsOf: TestStore.Start.AddDays(15))));
        Assert.False(_t.Can("user:mum", "view_attendance", "student:s1"));
        Assert.Throws<InvalidRequestException>(() => _t.Can("user:mum", "view_attendance", "student:s1", new Freshness(AsOf: TestStore.Start.AddYears(1))));
        Assert.Throws<InvalidRequestException>(() => _t.Can("user:mum", "view_attendance", "student:s1", new Freshness(AsOf: TestStore.Start.AddYears(-1))));
    }

    [Fact]
    public void Write_IsAllOrNothing()
    {
        var head = _t.Store.Head().Revision;
        Assert.Throws<InvalidRequestException>(() => _t.Put("student:s1#tutor@user:tess", "student:s1#tutor@college:north"));
        Assert.Equal(head, _t.Store.Head().Revision);
        Assert.False(_t.Can("user:tess", "view_profile", "student:s1"));
    }

    [Fact]
    public void Write_ChecksPreconditionsInTheSameTransaction()
    {
        var move = new WriteRequest(
            "test",
            [new Change(ChangeKind.Create, Relationship.Parse("student:s1#tutor@user:tom"))],
            [new Precondition(Relationship.Parse("student:s1#tutor@user:tess"), MustExist: false)]);
        _t.Put("student:s1#tutor@user:tess");
        Assert.Throws<ConflictException>(() => _t.Store.Write(move));
        _t.Remove("student:s1#tutor@user:tess");
        _t.Store.Write(move);
        Assert.Throws<ConflictException>(() => _t.Store.Write(move));
    }

    [Fact]
    public void Create_ReplacesARelationshipThatHasEnded()
    {
        _t.PutUntil("student:s1#guardian@user:mum", TestStore.Start.AddDays(1));
        var again = new WriteRequest("test", [new Change(ChangeKind.Create, Relationship.Parse("student:s1#guardian@user:mum"))]);
        Assert.Throws<ConflictException>(() => _t.Store.Write(again));
        _t.Time.Now += TimeSpan.FromDays(2);
        _t.Store.Write(again);
        Assert.True(_t.Can("user:mum", "view_profile", "student:s1"));
    }

    [Fact]
    public void IdempotencyKey_ReplaysOrRefuses()
    {
        var request = new WriteRequest("sync", [new Change(ChangeKind.Create, Relationship.Parse("student:s1#tutor@user:tess"))], IdempotencyKey: "k1");
        var first = _t.Store.Write(request);
        Assert.Equal(first, _t.Store.Write(request));
        Assert.Throws<ConflictException>(() => _t.Store.Write(request with { Reason = "other" }));
        Assert.Throws<ConflictException>(() => _t.Store.Write(request with { Actor = "someone-else" }));
    }

    [Fact]
    public async Task ConcurrentCreates_OnlyOneWins()
    {
        var request = new WriteRequest("test", [new Change(ChangeKind.Create, Relationship.Parse("student:s1#tutor@user:tess"))]);
        var results = await Task.WhenAll(Enumerable.Range(0, 12).Select(_ => Task.Run(() =>
        {
            try
            {
                _t.Store.Write(request);
                return true;
            }
            catch (ConflictException)
            {
                return false;
            }
        })));
        Assert.Single(results, won => won);
    }

    [Theory]
    [InlineData("DELETE FROM relationships")]
    [InlineData("UPDATE relationships SET subject_id = 'mallory'")]
    [InlineData("UPDATE relationships SET added_in = 1")]
    [InlineData("DELETE FROM revisions")]
    [InlineData("UPDATE schemas SET body = ''")]
    public void History_CannotBeEditedEvenWithSql(string sql)
    {
        _t.Put("student:s1#tutor@user:tess");
        using var connection = _t.Database.Open();
        using var command = connection.CreateCommand();
        command.CommandText = sql;
        var error = Assert.Throws<SqliteException>(() => command.ExecuteNonQuery());
        Assert.Contains("history is permanent", error.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void Publish_NeedsTheCodeOfTheCurrentImpact()
    {
        _t.Put("college:n#safeguarding_trained@user:tess", "student:s1#college@college:n", "student:s1#tutor@user:tom", "student:s1#tutor@user:tess");
        var loose = Schema.Compile(TestStore.CollegeRules.Replace("(tutor & college->safeguarding_trained)", "tutor", StringComparison.Ordinal));
        var (impact, code, _) = _t.Store.PreviewSchema(loose);
        Assert.Equal("user:tom view_safeguarding student:s1", Assert.Single(impact.Gained).ToString());
        Assert.Throws<ConflictException>(() => _t.Store.PublishSchema(loose, "test", null));

        // Another untrained tutor arrives after the preview, so the approval no longer covers everybody.
        _t.Put("student:s2#tutor@user:tim");
        Assert.Throws<ConflictException>(() => _t.Store.PublishSchema(loose, "test", code));
        _t.Store.PublishSchema(loose, "test", _t.Store.PreviewSchema(loose).Code);
        Assert.True(_t.Can("user:tom", "view_safeguarding", "student:s1"));
    }

    [Fact]
    public void Publish_RefusesRulesThatCannotHoldTheData()
    {
        _t.Put("student:s1#tutor@user:tess");
        var error = Assert.Throws<ConflictException>(() => _t.Store.PublishSchema(Schema.Compile("type user type student { relation self: user }"), "test", null));
        Assert.Contains("cannot hold existing data", error.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void ReplacingAnEndDate_KeepsTheOldOneInHistory()
    {
        var start = _t.PutUntil("student:s1#guardian@user:mum", TestStore.Start.AddDays(5));
        _t.PutUntil("student:s1#guardian@user:mum", TestStore.Start.AddDays(9));
        var events = _t.Store.HistoryAfter(_t.Service.ReadToken(start) - 1, 100);
        Assert.Equal([true, false, true], events.Select(e => e.Added));
        Assert.Equal(TestStore.Start.AddDays(9), events[2].Relationship.ExpiresAt);
    }

    [Fact]
    public void HistoryPages_NeverSplitOneWrite()
    {
        var from = _t.Store.Head().Revision;
        _t.Put([.. Enumerable.Range(0, 10).Select(i => $"student:s{i}#tutor@user:tess")]);
        _t.Put("student:x#tutor@user:tess");
        Assert.Equal(10, _t.Store.HistoryAfter(from, 3).Count);
    }

    [Fact]
    public void Tokens_FromAnotherStoreOrTheFutureAreRefused()
    {
        using var other = new TestStore();
        Assert.Throws<InvalidRequestException>(() => _t.Service.ReadToken(other.Put("student:s1#tutor@user:tess")));
        Assert.Throws<InvalidRequestException>(() => _t.Service.ReadToken(_t.Service.TokenFor(999)));
        Assert.Throws<InvalidRequestException>(() => _t.Service.ReadToken("nonsense"));
    }

    [Fact]
    public void ClockSteppingBack_DoesNotReorderHistory()
    {
        _t.Put("student:s1#tutor@user:tess");
        _t.Time.Now -= TimeSpan.FromHours(1);
        _t.Put("student:s2#tutor@user:tess");
        Assert.Equal(TestStore.Start, _t.Store.Head().CommittedAt);
    }

    [Fact]
    public void Cache_StaysWithinItsSizeAndDoesNotChangeAnswers()
    {
        _t.Put([.. Enumerable.Range(0, 60).Where(i => i % 3 == 0).Select(i => $"student:s{i}#tutor@user:tess")]);
        var small = _t.NewService(cache: 20);
        for (var round = 0; round < 3; round++)
        {
            for (var i = 0; i < 60; i++)
            {
                Assert.Equal(i % 3 == 0, small.Check([TestStore.Ask("user:tess", "view_profile", $"student:s{i}")], Freshness.Any).Allowed[0]);
                Assert.True(small.Cache.Count <= 20);
            }
        }
    }

    [Fact]
    public void DatabaseAndMemory_GiveTheSameAnswersForAWholeCollege()
    {
        var generator = new Cli.CollegeGenerator(300);
        var facts = generator.Generate().ToList();
        _t.Store.Import("test", facts);
        var memory = _t.Store.Load(_t.Store.Head().Revision);
        Assert.Equal(facts.Count, memory.Count);
        var teacher = generator.Teachers[0];
        var expected = new Core.Evaluation.ResourceLister(Schema.Compile(TestStore.CollegeRules), memory).List(teacher, "student", "view_attendance", TestStore.Start);
        Assert.NotEmpty(expected);
        Assert.Equal(expected, _t.Service.WhatCan(teacher, "view_attendance", "student", Freshness.Now).Resources);
    }
}
