using System.Net.ServerSentEvents;
using System.Runtime.CompilerServices;
using System.Security.Claims;
using Gatehouse.Core.Schemas;
using Gatehouse.Storage;
using Microsoft.AspNetCore.Http.HttpResults;

namespace Gatehouse.Api;

public static class Endpoints
{
    private const int MaxQuestions = 500;
    private const int WatchPage = 500;
    private static readonly TimeSpan WatchPoll = TimeSpan.FromSeconds(2);

    public static void MapGatehouse(this WebApplication app)
    {
        app.MapGet("/health", (RelationshipStore store) => new { status = "ok", revision = store.Head().Revision }).AllowAnonymous();

        var read = app.MapGroup("").RequireAuthorization();
        read.MapPost("/check", (CheckDto body, PermissionService service) =>
        {
            var question = new QuestionDto(body.Subject, body.Permission, body.Resource).ToModel();
            var answers = service.Check([question], ToModel(body.Freshness));
            return new CheckResultDto(answers.Allowed[0], answers.Token);
        }).WithSummary("May this subject do this?");

        read.MapPost("/check/bulk", (BulkCheckDto body, PermissionService service) =>
        {
            if (body.Questions is not { Count: > 0 and <= MaxQuestions })
            {
                throw new InvalidRequestException($"Send between 1 and {MaxQuestions} questions.");
            }

            var answers = service.Check([.. body.Questions.Select(q => q.ToModel())], ToModel(body.Freshness));
            return new BulkCheckResultDto(answers.Allowed, answers.Token);
        }).WithSummary("Many questions, all answered from the same revision.");

        read.MapPost("/explain", (CheckDto body, PermissionService service) =>
        {
            var question = new QuestionDto(body.Subject, body.Permission, body.Resource).ToModel();
            var (decision, token) = service.Explain(question, ToModel(body.Freshness));
            DateTimeOffset? until = decision.ValidUntil == DateTimeOffset.MaxValue ? null : decision.ValidUntil;
            return new ExplainResultDto(decision.Allowed, ReasonDto.From(decision.Reason!), until, decision.Reads, token);
        }).WithSummary("The proof of a yes, or everything that was tried for a no.");

        read.MapGet("/subjects", (string permission, string resource, PermissionService service, string? atLeast, DateTimeOffset? asOf, bool latest = false, string? after = null, int limit = 100) =>
        {
            var (subjects, token) = service.WhoCan(permission, Parse.Object(resource), new Freshness(atLeast, latest, asOf));
            return Page(subjects, after, limit, token);
        }).WithSummary("Who may do this? For access reviews and subject access requests.");

        read.MapGet("/resources", (string subject, string permission, string type, PermissionService service, string? atLeast, DateTimeOffset? asOf, bool latest = false, string? after = null, int limit = 100) =>
        {
            var (resources, token) = service.WhatCan(Parse.Object(subject), permission, type, new Freshness(atLeast, latest, asOf));
            return Page(resources, after, limit, token);
        }).WithSummary("Which resources may this subject do this to?");

        read.MapGet("/schema", (RelationshipStore store, PermissionService service) =>
        {
            var (schema, revision) = store.SchemaAt(store.Head().Revision);
            return new SchemaDto(schema.Text, service.TokenFor(revision));
        });

        read.MapGet("/watch", Watch).WithSummary("Every change after a token, as server-sent events.");

        app.MapPost("/relationships", (WriteDto body, HttpRequest request, ClaimsPrincipal user, RelationshipStore store, PermissionService service) =>
        {
            var key = request.Headers["Idempotency-Key"].FirstOrDefault();
            var revision = store.Write(new WriteRequest(
                user.Identity!.Name!,
                [.. (body.Changes ?? []).Select(c => c.ToModel())],
                [.. (body.Preconditions ?? []).Select(p => p.ToModel())],
                body.Reason,
                key));
            return new TokenDto(service.TokenFor(revision));
        }).RequireAuthorization(p => p.RequireRole(Roles.CanWrite)).WithSummary("Change relationships. All or nothing.");

        var admin = app.MapGroup("/schema").RequireAuthorization(p => p.RequireRole(Roles.Admin));
        admin.MapPost("/preview", (SchemaProposalDto body, RelationshipStore store) =>
        {
            var (impact, code, _) = store.PreviewSchema(Schema.Compile(body.Rules ?? ""));
            return ImpactDto.From(impact, code);
        }).WithSummary("Who would gain and lose access under these rules? Changes nothing.");

        admin.MapPut("", (SchemaProposalDto body, ClaimsPrincipal user, RelationshipStore store, PermissionService service) =>
        {
            var (revision, _) = store.PublishSchema(Schema.Compile(body.Rules ?? ""), user.Identity!.Name!, body.ApprovalCode, body.Reason);
            return new TokenDto(service.TokenFor(revision));
        }).WithSummary("Publish rules. Needs the approval code from the preview if anybody's access changes.");
    }

    private static ServerSentEventsResult<WatchEventDto> Watch(string after, RelationshipStore store, PermissionService service, CancellationToken cancel)
    {
        // Checked before the stream starts, while an error can still be a normal response.
        var start = service.ReadToken(after);
        return TypedResults.ServerSentEvents(Changes(start, store, service, cancel));
    }

    private static async IAsyncEnumerable<SseItem<WatchEventDto>> Changes(
        long after, RelationshipStore store, PermissionService service, [EnumeratorCancellation] CancellationToken cancel)
    {
        while (!cancel.IsCancellationRequested)
        {
            // Taken before reading, so a write that lands in between still wakes the loop.
            var next = store.NextWrite;
            var page = store.HistoryAfter(after, WatchPage);
            foreach (var revision in page.GroupBy(e => e.Revision))
            {
                var first = revision.First();
                after = revision.Key;
                var token = service.TokenFor(after);
                yield return new SseItem<WatchEventDto>(
                    new WatchEventDto(
                        token,
                        first.At,
                        first.Actor,
                        first.Reason,
                        [.. revision.Where(e => e.Added).Select(e => e.Relationship.ToString())],
                        [.. revision.Where(e => !e.Added).Select(e => e.Relationship.ToString())]),
                    "change")
                { EventId = token };
            }

            if (page.Count == 0)
            {
                try
                {
                    // The signal covers this process; the timeout covers writes made by another one.
                    await next.WaitAsync(WatchPoll, cancel);
                }
                catch (TimeoutException)
                {
                }
                catch (OperationCanceledException)
                {
                    yield break;
                }
            }
        }
    }

    private static Freshness ToModel(FreshnessDto? dto) => dto?.ToModel() ?? Freshness.Any;

    private static ListResultDto Page(IReadOnlyList<ObjectRef> all, string? after, int limit, string token)
    {
        if (limit is < 1 or > 1000)
        {
            throw new InvalidRequestException("limit must be between 1 and 1000.");
        }

        var rest = after is null ? all.AsEnumerable() : all.Where(o => string.CompareOrdinal(o.ToString(), after) > 0);
        var page = rest.Take(limit + 1).Select(o => o.ToString()).ToList();
        var more = page.Count > limit;
        if (more)
        {
            page.RemoveAt(limit);
        }

        return new ListResultDto(page, all.Count, more ? page[^1] : null, token);
    }
}
