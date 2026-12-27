using System.Globalization;
using Gatehouse.Core.Evaluation;
using Gatehouse.Core.Schemas;

namespace Gatehouse.Storage;

public sealed record PermissionOptions
{
    /// <summary>How old an answer may be when the caller did not ask for anything fresher.</summary>
    public TimeSpan Staleness { get; init; } = TimeSpan.FromSeconds(5);

    public int CacheCapacity { get; init; } = 200_000;
}

/// <summary>How fresh an answer has to be. At most one of the choices is set.</summary>
/// <param name="AtLeast">Include the write that returned this token.</param>
/// <param name="Latest">Include everything committed so far.</param>
/// <param name="AsOf">Answer as the system would have at this moment in the past, with the rules of that day.</param>
public sealed record Freshness(string? AtLeast = null, bool Latest = false, DateTimeOffset? AsOf = null)
{
    public static Freshness Any { get; } = new();

    public static Freshness Now { get; } = new(Latest: true);
}

public sealed record Question(ObjectRef Subject, string Permission, ObjectRef Resource);

public sealed record Answers(IReadOnlyList<bool> Allowed, string Token);

/// <summary>Chooses the revision to answer from, then answers. This is the only class callers need.</summary>
public sealed class PermissionService(RelationshipStore store, TimeProvider time, PermissionOptions options)
{
    private readonly DecisionCache _cache = new(options.CacheCapacity);
    private volatile Recent _recent = new(0, DateTimeOffset.MinValue);

    public DecisionCache Cache => _cache;

    public string TokenFor(long revision) => string.Create(CultureInfo.InvariantCulture, $"{store.Id}.{revision}");

    public Answers Check(IReadOnlyList<Question> questions, Freshness freshness)
    {
        var (revision, moment) = Choose(freshness);
        var (schema, _) = store.SchemaAt(revision);
        var answers = new bool?[questions.Count];
        for (var i = 0; i < questions.Count; i++)
        {
            answers[i] = _cache.Find(KeyFor(revision, questions[i]), moment);
        }

        if (Array.Exists(answers, a => a is null))
        {
            store.Read(revision, reader =>
            {
                // One checker per person: questions about the same person share what was worked out.
                foreach (var group in Enumerable.Range(0, questions.Count).Where(i => answers[i] is null).GroupBy(i => questions[i].Subject))
                {
                    var checker = new PermissionChecker(schema, reader, group.Key, moment);
                    foreach (var i in group)
                    {
                        var decision = checker.Check(questions[i].Resource, questions[i].Permission);
                        answers[i] = decision.Allowed;
                        _cache.Remember(KeyFor(revision, questions[i]), decision.Allowed, moment, decision.ValidUntil);
                    }
                }

                return true;
            });
        }

        return new Answers([.. answers.Select(a => a!.Value)], TokenFor(revision));
    }

    public (Decision Decision, string Token) Explain(Question question, Freshness freshness) =>
        Evaluate(freshness, (schema, reader, moment) =>
            new PermissionChecker(schema, reader, question.Subject, moment, explain: true).Check(question.Resource, question.Permission));

    public (IReadOnlyList<ObjectRef> Subjects, string Token) WhoCan(string permission, ObjectRef resource, Freshness freshness) =>
        Evaluate(freshness, (schema, reader, moment) =>
            (IReadOnlyList<ObjectRef>)[.. new SubjectLister(schema, reader, moment).List(resource, permission).OrderBy(s => s.ToString(), StringComparer.Ordinal)]);

    public (IReadOnlyList<ObjectRef> Resources, string Token) WhatCan(ObjectRef subject, string permission, string type, Freshness freshness) =>
        Evaluate(freshness, (schema, reader, moment) => new ResourceLister(schema, reader).List(subject, type, permission, moment));

    /// <summary>Reads the revision out of a token, refusing tokens from another store or from the future.</summary>
    public long ReadToken(string token)
    {
        var parts = token.Split('.');
        if (parts.Length != 2 || parts[0] != store.Id || !long.TryParse(parts[1], NumberStyles.None, CultureInfo.InvariantCulture, out var revision))
        {
            throw new InvalidRequestException("The token was not issued by this service.");
        }

        return revision <= _recent.Revision || revision <= store.Head().Revision
            ? revision
            : throw new InvalidRequestException("The token is newer than the data. Was the database restored from a backup?");
    }

    private (T Result, string Token) Evaluate<T>(Freshness freshness, Func<Schema, IRelationshipReader, DateTimeOffset, T> work)
    {
        var (revision, moment) = Choose(freshness);
        var (schema, _) = store.SchemaAt(revision);
        return (store.Read(revision, reader => work(schema, reader, moment)), TokenFor(revision));
    }

    private (long Revision, DateTimeOffset Moment) Choose(Freshness freshness)
    {
        var now = time.GetUtcNow();
        var asked = (freshness.AtLeast is null ? 0 : 1) + (freshness.Latest ? 1 : 0) + (freshness.AsOf is null ? 0 : 1);
        if (asked > 1)
        {
            throw new InvalidRequestException("Choose one of: a token, the latest data, or a moment in the past.");
        }

        if (freshness.AsOf is { } past)
        {
            return past <= now
                ? (store.RevisionAt(past).Revision, past)
                : throw new InvalidRequestException("asOf is in the future.");
        }

        if (freshness.Latest)
        {
            return (Refresh(now), now);
        }

        var recent = _recent;
        var revision = now - recent.ChosenAt < options.Staleness ? recent.Revision : Refresh(now);
        if (freshness.AtLeast is { } token && ReadToken(token) > revision)
        {
            revision = Refresh(now);
        }

        return (revision, now);
    }

    private long Refresh(DateTimeOffset now)
    {
        var head = store.Head().Revision;
        _recent = new Recent(head, now);
        return head;
    }

    private static DecisionKey KeyFor(long revision, Question q) => new(revision, q.Resource, q.Permission, q.Subject);

    private sealed record Recent(long Revision, DateTimeOffset ChosenAt);
}
