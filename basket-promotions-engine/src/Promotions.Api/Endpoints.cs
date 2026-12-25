using System.Globalization;
using System.Security.Claims;
using System.Security.Cryptography;
using System.Text.Json;
using Microsoft.AspNetCore.Http.HttpResults;
using Microsoft.AspNetCore.Mvc;
using Promotions.Api.Persistence;
using Promotions.Core.Catalogues;
using Promotions.Core.Domain;
using Promotions.Core.Pricing;
using Promotions.Core.Returns;

namespace Promotions.Api;

public sealed record BasketRequest(
    IReadOnlyList<BasketLine> Lines,
    Nation Nation,
    bool IsMember = false,
    IReadOnlyList<string>? Coupons = null);

public sealed record QuoteResponse(int CatalogueVersion, PricedBasket Basket, IReadOnlyList<Suggestion> Suggestions);

public sealed record ReceiptResponse(
    string Id,
    int CatalogueVersion,
    string SoldAt,
    PricedBasket Receipt,
    long RefundedPence,
    IReadOnlyList<int> ReturnedPositions);

public sealed record ReturnRequest(IReadOnlyList<int> Positions, ReturnReason Reason);

public sealed record PublishRequest(Catalogue Catalogue, string Note);

public sealed record PublishResponse(int Version);

/// <param name="Baskets">Past sales replayed.</param>
/// <param name="TakingsNowPence">What those baskets cost under the live catalogue.</param>
/// <param name="TakingsProposedPence">What they would cost under the proposed one.</param>
/// <param name="Cheaper">Baskets that would cost less.</param>
/// <param name="Dearer">Baskets that would cost more.</param>
/// <param name="Offers">Money each proposed offer would give away on these baskets.</param>
public sealed record ImpactResponse(
    int Baskets,
    long TakingsNowPence,
    long TakingsProposedPence,
    int Cheaper,
    int Dearer,
    IReadOnlyList<OfferCost> Offers);

public sealed record OfferCost(string OfferId, int Times, long GivenAwayPence);

public static class Endpoints
{
    private const int ImpactSample = 500;
    private static readonly TimeZoneInfo London = TimeZoneInfo.FindSystemTimeZoneById("Europe/London");

    public static void MapPromotions(this IEndpointRouteBuilder app)
    {
        app.MapGet("/health", () => TypedResults.Ok(new { status = "ok" })).AllowAnonymous();

        var till = app.MapGroup("/v1").RequireAuthorization(Roles.Till);
        till.MapPost("/quotes", Quote);
        till.MapPost("/receipts", Sell);
        till.MapGet("/receipts/{id}", GetReceipt).WithName("GetReceipt");
        till.MapPost("/receipts/{id}/returns", Return);

        var pricing = app.MapGroup("/v1/catalogue").RequireAuthorization(Roles.Pricing);
        pricing.MapGet("/", GetCatalogue);
        pricing.MapPut("/", Publish);
        pricing.MapGet("/versions", (CatalogueStore store) => TypedResults.Ok(store.History()));
        pricing.MapPost("/impact", Impact);
    }

    private static Ok<QuoteResponse> Quote(
        BasketRequest request, CatalogueStore catalogues, PricingEngine engine, FreeItemFinder finder, TimeProvider clock)
    {
        var live = catalogues.Live();
        var basket = ToBasket(request, clock);
        return TypedResults.Ok(new QuoteResponse(
            live.Version, engine.Price(live.Catalogue, basket), finder.Find(live.Catalogue, basket)));
    }

    private static Results<CreatedAtRoute<ReceiptResponse>, Ok<ReceiptResponse>, ProblemHttpResult> Sell(
        BasketRequest request,
        [FromHeader(Name = "Idempotency-Key")] string? key,
        ClaimsPrincipal user,
        CatalogueStore catalogues,
        ReceiptStore receipts,
        PricingEngine engine,
        TimeProvider clock)
    {
        if (string.IsNullOrWhiteSpace(key) || key.Length > 100)
        {
            return Problem(400, "Send an Idempotency-Key header of up to 100 characters.");
        }

        var till = user.Identity!.Name!;
        var hash = Convert.ToHexString(SHA256.HashData(JsonSerializer.SerializeToUtf8Bytes(request, Json.Options)));
        var existing = receipts.FindByKey(till, key);
        var created = false;
        if (existing is null)
        {
            var live = catalogues.Live();
            var basket = ToBasket(request, clock);
            (existing, created) = receipts.Save(
                new NewReceipt(till, key, hash, live.Version, basket, engine.Price(live.Catalogue, basket)));
        }

        if (existing.RequestHash != hash)
        {
            return Problem(422, "That Idempotency-Key was used for a different basket.");
        }

        return created
            ? TypedResults.CreatedAtRoute(ToResponse(existing), "GetReceipt", new { id = existing.Id })
            : TypedResults.Ok(ToResponse(existing));
    }

    private static Results<Ok<ReceiptResponse>, NotFound> GetReceipt(string id, ReceiptStore receipts) =>
        receipts.Find(id) is { } receipt ? TypedResults.Ok(ToResponse(receipt)) : TypedResults.NotFound();

    private static Results<Ok<Refund>, NotFound> Return(
        string id, ReturnRequest request, CatalogueStore catalogues, ReceiptStore receipts, RefundCalculator calculator)
    {
        var positions = request.Positions.ToHashSet();
        var refund = receipts.Return(id, positions, request.Reason, sale => calculator.Calculate(
            catalogues.Get(sale.CatalogueVersion),
            sale.Basket,
            sale.Receipt,
            sale.ReturnedPositions.ToHashSet(),
            sale.RefundedPence,
            positions,
            request.Reason));
        return refund is null ? TypedResults.NotFound() : TypedResults.Ok(refund);
    }

    private static Ok<Catalogue> GetCatalogue(CatalogueStore store, HttpResponse response)
    {
        var live = store.Live();
        response.Headers.ETag = Tag(live.Version);
        return TypedResults.Ok(live.Catalogue);
    }

    private static Results<Ok<PublishResponse>, ValidationProblem, ProblemHttpResult> Publish(
        PublishRequest request,
        [FromHeader(Name = "If-Match")] string? match,
        ClaimsPrincipal user,
        CatalogueStore store,
        HttpResponse response)
    {
        if (!int.TryParse(match?.Trim('"'), NumberStyles.None, CultureInfo.InvariantCulture, out var basedOn))
        {
            return Problem(428, "Send If-Match with the ETag of the catalogue you edited.");
        }

        var problems = CatalogueValidator.Validate(request.Catalogue);
        if (problems.Count > 0)
        {
            return TypedResults.ValidationProblem(new Dictionary<string, string[]> { ["catalogue"] = [.. problems] });
        }

        if (store.Publish(request.Catalogue, basedOn, user.Identity!.Name!, request.Note) is not { } version)
        {
            return Problem(412, "Someone else has published since you read the catalogue. Read it again and reapply your change.");
        }

        response.Headers.ETag = Tag(version);
        return TypedResults.Ok(new PublishResponse(version));
    }

    /// <summary>Replays recent sales against a catalogue that has not been published yet.</summary>
    private static Results<Ok<ImpactResponse>, ValidationProblem> Impact(
        Catalogue proposed, CatalogueStore catalogues, ReceiptStore receipts, PricingEngine engine)
    {
        var problems = CatalogueValidator.Validate(proposed);
        if (problems.Count > 0)
        {
            return TypedResults.ValidationProblem(new Dictionary<string, string[]> { ["catalogue"] = [.. problems] });
        }

        var live = catalogues.Live().Catalogue;
        var known = proposed.Products.Select(p => p.Sku).Intersect(live.Products.Select(p => p.Sku)).ToHashSet();
        var results = receipts.Recent(ImpactSample)
            .Select(r => r.Basket)
            .Where(b => b.Lines.All(l => known.Contains(l.Sku)))
            .AsParallel()
            .Select(b => (Now: engine.Price(live, b), Next: engine.Price(proposed, b)))
            .ToList();
        return TypedResults.Ok(new ImpactResponse(
            results.Count,
            results.Sum(r => r.Now.TotalPence),
            results.Sum(r => r.Next.TotalPence),
            results.Count(r => r.Next.TotalPence < r.Now.TotalPence),
            results.Count(r => r.Next.TotalPence > r.Now.TotalPence),
            results.SelectMany(r => r.Next.Applied)
                .GroupBy(a => a.OfferId)
                .Select(g => new OfferCost(g.Key, g.Sum(a => a.Times), g.Sum(a => a.SavingPence)))
                .OrderByDescending(c => c.GivenAwayPence)
                .ToList()));
    }

    /// <summary>The server sets the date, in UK time, so a till with a wrong clock cannot revive an old offer.</summary>
    private static Basket ToBasket(BasketRequest request, TimeProvider clock)
    {
        if (request.Lines.Count == 0)
        {
            throw new PromotionException("The basket is empty.");
        }

        var today = DateOnly.FromDateTime(TimeZoneInfo.ConvertTime(clock.GetUtcNow(), London).DateTime);
        return new Basket(request.Lines, request.Nation, today, request.IsMember, request.Coupons);
    }

    private static ReceiptResponse ToResponse(StoredReceipt r) =>
        new(r.Id, r.CatalogueVersion, r.SoldAt, r.Receipt, r.RefundedPence, r.ReturnedPositions);

    private static string Tag(int version) => string.Create(CultureInfo.InvariantCulture, $"\"{version}\"");

    private static ProblemHttpResult Problem(int status, string detail) =>
        TypedResults.Problem(detail, statusCode: status);
}
