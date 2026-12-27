using Gatehouse.Core.Schemas;

namespace Gatehouse.Core.Evaluation;

/// <summary>One step of an explanation. A denied step lists everything that was tried.</summary>
public sealed record Reason(string Text, bool Allowed, IReadOnlyList<Reason> Because);

/// <summary>The answer. It cannot change before <paramref name="ValidUntil"/> unless somebody writes a change.</summary>
public sealed record Decision(bool Allowed, DateTimeOffset ValidUntil, int Reads, Reason? Reason);

/// <summary>
/// Answers "may this subject do that?" by walking from the resource towards the subject, stopping at
/// the first proof. One instance serves one subject at one revision and moment, and remembers what it
/// worked out, so checking many resources for the same person is cheap.
/// </summary>
public sealed class PermissionChecker
{
    private const int NoCycle = int.MaxValue;

    private readonly Schema _schema;
    private readonly IRelationshipReader _reader;
    private readonly ObjectRef _subject;
    private readonly DateTimeOffset _moment;
    private readonly bool _explain;
    private readonly ReadBudget _budget;
    private readonly Dictionary<Node, Outcome> _known = [];
    private readonly Dictionary<Node, int> _inProgress = [];

    public PermissionChecker(
        Schema schema, IRelationshipReader reader, ObjectRef subject, DateTimeOffset moment, bool explain = false, EvaluationLimits? limits = null)
    {
        _schema = schema;
        _reader = reader;
        _subject = subject;
        _moment = moment;
        _explain = explain;
        _budget = new ReadBudget(limits ?? EvaluationLimits.Default);
    }

    public Decision Check(ObjectRef resource, string permission)
    {
        if (_schema.Find(resource.Type, permission) is null)
        {
            throw new UnknownPermissionException(resource.Type, permission);
        }

        // A limit exceeded in an earlier question may have left nodes marked as in progress.
        _inProgress.Clear();
        var outcome = Visit(new Node(resource, permission), 0);
        return new Decision(outcome.Allowed, outcome.ValidUntil, _budget.Reads, outcome.Reason);
    }

    /// <summary>
    /// Groups can contain each other, so the walk can come back to a question it is still answering.
    /// That inner question counts as "no" for now. A "yes" found with such an assumption is still a
    /// real proof. A "no" is only final for the question the loop started from, so anything below it
    /// is not remembered: <see cref="Outcome.LoopDepth"/> says how far up the assumption reaches.
    /// </summary>
    private Outcome Visit(Node node, int depth)
    {
        if (_known.TryGetValue(node, out var known))
        {
            return known;
        }

        if (_inProgress.TryGetValue(node, out var startedAt))
        {
            return new Outcome(false, DateTimeOffset.MaxValue, startedAt, Explain($"{node}: already being worked out", false));
        }

        _budget.CheckDepth(depth);
        _inProgress.Add(node, depth);
        var outcome = _schema.Find(node.Resource.Type, node.Name) switch
        {
            RelationMember => VisitRelation(node, depth),
            PermissionMember permission => VisitPermission(node, permission, depth),
            _ => throw new UnknownPermissionException(node.Resource.Type, node.Name),
        };
        _inProgress.Remove(node);

        if (outcome.Allowed || outcome.LoopDepth >= depth)
        {
            outcome = outcome with { LoopDepth = NoCycle };
            _known.Add(node, outcome);
        }

        return outcome;
    }

    private Outcome VisitPermission(Node node, PermissionMember permission, int depth)
    {
        var inner = Evaluate(node.Resource, permission.Expression, depth);
        return inner with { Reason = Explain(node.ToString(), inner.Allowed, inner.Reason) };
    }

    private Outcome VisitRelation(Node node, int depth)
    {
        _budget.Spend();
        if (_reader.Find(node.Resource, node.Name, new SubjectRef(_subject)) is { } direct && IsActive(direct.ExpiresAt))
        {
            return new Outcome(true, direct.ExpiresAt ?? DateTimeOffset.MaxValue, NoCycle, Explain(Describe(node, direct), true));
        }

        var attempt = new Attempt(_explain);
        if (AcceptsSets(node))
        {
            _budget.Spend();
            foreach (var set in _reader.Subjects(node.Resource, node.Name, setsOnly: true).Where(s => IsActive(s.ExpiresAt)))
            {
                var member = Visit(new Node(set.Subject.Target, set.Subject.Relation!), depth + 1);
                member = member with
                {
                    ValidUntil = Earlier(member.ValidUntil, set.ExpiresAt),
                    Reason = Explain(Describe(node, set), member.Allowed, member.Reason),
                };
                if (member.Allowed)
                {
                    return member;
                }

                attempt.Failed(member);
            }
        }

        return attempt.Denied($"{node}: no relationship");
    }

    private Outcome Evaluate(ObjectRef resource, Expression expression, int depth) => expression switch
    {
        NameExpression name => Visit(new Node(resource, name.Name), depth + 1),
        ArrowExpression arrow => FollowArrow(resource, arrow, depth),
        UnionExpression union => AnyOf(resource, union, depth),
        IntersectionExpression intersection => AllOf(resource, intersection, depth),
        ExclusionExpression exclusion => Without(resource, exclusion, depth),
        _ => throw new InvalidOperationException("Unknown expression."),
    };

    private Outcome FollowArrow(ObjectRef resource, ArrowExpression arrow, int depth)
    {
        var attempt = new Attempt(_explain);
        _budget.Spend();
        foreach (var next in _reader.Subjects(resource, arrow.Relation, setsOnly: false).Where(s => IsActive(s.ExpiresAt)))
        {
            var outcome = Visit(new Node(next.Subject.Target, arrow.Target), depth + 1);
            outcome = outcome with
            {
                ValidUntil = Earlier(outcome.ValidUntil, next.ExpiresAt),
                Reason = Explain(Describe(new Node(resource, arrow.Relation), next), outcome.Allowed, outcome.Reason),
            };
            if (outcome.Allowed)
            {
                return outcome;
            }

            attempt.Failed(outcome);
        }

        return attempt.Denied($"{resource}#{arrow.Relation}->{arrow.Target}: nothing leads to {_subject}");
    }

    private Outcome AnyOf(ObjectRef resource, UnionExpression union, int depth)
    {
        var attempt = new Attempt(_explain);
        foreach (var part in union.Parts)
        {
            var outcome = Evaluate(resource, part, depth);
            if (outcome.Allowed)
            {
                return outcome;
            }

            attempt.Failed(outcome);
        }

        return attempt.Denied("none of these hold");
    }

    private Outcome AllOf(ObjectRef resource, IntersectionExpression intersection, int depth)
    {
        var validUntil = DateTimeOffset.MaxValue;
        var reasons = new List<Reason>();
        foreach (var part in intersection.Parts)
        {
            var outcome = Evaluate(resource, part, depth);
            if (outcome.Reason is not null)
            {
                reasons.Add(outcome.Reason);
            }

            if (!outcome.Allowed)
            {
                return outcome with { Reason = _explain ? new Reason("one of the required conditions fails", false, reasons) : null };
            }

            validUntil = Earlier(validUntil, outcome.ValidUntil);
        }

        return new Outcome(true, validUntil, NoCycle, _explain ? new Reason("all conditions hold", true, reasons) : null);
    }

    private Outcome Without(ObjectRef resource, ExclusionExpression exclusion, int depth)
    {
        var kept = Evaluate(resource, exclusion.Base, depth);
        if (!kept.Allowed)
        {
            return kept;
        }

        // The validator guarantees that the removed side cannot depend on anything still in progress,
        // so a "no" here is final and safe to turn into a "yes".
        var removed = Evaluate(resource, exclusion.Removed, depth);
        return removed.Allowed
            ? new Outcome(false, removed.ValidUntil, NoCycle, Explain("removed by an exclusion", false, removed.Reason))
            : new Outcome(true, Earlier(kept.ValidUntil, removed.ValidUntil), NoCycle, kept.Reason);
    }

    private bool AcceptsSets(Node node) =>
        ((RelationMember)_schema.Find(node.Resource.Type, node.Name)!).Allowed.Any(a => a.Relation is not null);

    private bool IsActive(DateTimeOffset? expiresAt) => expiresAt is null || expiresAt > _moment;

    private Reason? Explain(string text, bool allowed, Reason? because = null) =>
        _explain ? new Reason(text, allowed, because is null ? [] : [because]) : null;

    private string Describe(Node node, StoredSubject stored) => !_explain
        ? string.Empty
        : stored.ExpiresAt is { } end ? $"{node}@{stored.Subject} (until {end:yyyy-MM-dd HH:mm})" : $"{node}@{stored.Subject}";

    private static DateTimeOffset Earlier(DateTimeOffset a, DateTimeOffset? b) => b is { } other && other < a ? other : a;

    private readonly record struct Node(ObjectRef Resource, string Name)
    {
        public override string ToString() => $"{Resource}#{Name}";
    }

    private sealed record Outcome(bool Allowed, DateTimeOffset ValidUntil, int LoopDepth, Reason? Reason);

    /// <summary>Collects failed branches. The "no" they add up to lasts only as long as the shortest of them.</summary>
    private sealed class Attempt(bool explain)
    {
        private readonly List<Reason> _reasons = [];
        private DateTimeOffset _validUntil = DateTimeOffset.MaxValue;
        private int _loopDepth = NoCycle;

        public void Failed(Outcome outcome)
        {
            _validUntil = Earlier(_validUntil, outcome.ValidUntil);
            _loopDepth = Math.Min(_loopDepth, outcome.LoopDepth);
            if (outcome.Reason is not null)
            {
                _reasons.Add(outcome.Reason);
            }
        }

        public Outcome Denied(string text) => new(false, _validUntil, _loopDepth, explain ? new Reason(text, false, _reasons) : null);
    }
}

public sealed class UnknownPermissionException(string type, string name)
    : Exception($"The rules define no '{name}' for '{type}'.");
