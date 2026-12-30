using System.Globalization;
using System.Security.Claims;
using System.Text.Json.Serialization;
using Cgt.Api;
using Cgt.Application;
using Cgt.Domain;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Diagnostics;

var builder = WebApplication.CreateBuilder(args);
builder.WebHost.ConfigureKestrel(k => k.Limits.MaxRequestBodySize = 10 * 1024 * 1024);
builder.Services.AddOpenApi();
builder.Services.AddProblemDetails();
builder.Services.ConfigureHttpJsonOptions(o => o.SerializerOptions.Converters.Add(new JsonStringEnumConverter()));
builder.Services.AddSingleton(TimeProvider.System);
builder.Services.AddSingleton(s => new SqliteStore(s.GetRequiredService<IConfiguration>().GetConnectionString("Cgt")!));
builder.Services.AddSingleton<TaxService>();
builder.Services.AddAuthentication(ApiKeyHandler.SchemeName).AddScheme<AuthenticationSchemeOptions, ApiKeyHandler>(ApiKeyHandler.SchemeName, null);
builder.Services.AddAuthorizationBuilder()
    .AddPolicy("adviser", p => p.RequireRole("adviser"))
    .AddPolicy("operations", p => p.RequireRole("operations"));

var app = builder.Build();
app.Services.GetRequiredService<SqliteStore>().Migrate();

app.UseExceptionHandler(handler => handler.Run(async context =>
{
    var error = context.Features.Get<IExceptionHandlerFeature>()?.Error;
    var result = error switch
    {
        ImportException import => Results.Problem("Nothing was loaded.", statusCode: 422, title: "The file was refused", extensions: new Dictionary<string, object?> { ["problems"] = import.Problems }),
        ShortPositionException gap => Results.Problem(gap.Message, statusCode: 409, title: "The records have a gap", extensions: new Dictionary<string, object?> { ["security"] = gap.Security, ["date"] = gap.Date, ["missingShares"] = gap.Missing.ToDecimal() }),
        CgtException or FormatException or ArgumentOutOfRangeException => Results.Problem(error.Message, statusCode: 422, title: "This cannot be worked out"),
        BadHttpRequestException bad => Results.Problem("The request could not be read.", statusCode: bad.StatusCode),
        _ => Results.Problem(statusCode: 500),
    };
    await result.ExecuteAsync(context);
}));
app.UseAuthentication();
app.UseAuthorization();
app.MapOpenApi();
app.MapGet("/health", () => Results.Ok(new { status = "ok" }));

app.MapPost("/corporate-actions", (ActionRequest request, SqliteStore store) =>
    store.AddAction(request.ToAction()) ? Results.Created() : Results.Conflict(new { error = "There is already an action of this kind for that security and day." }))
    .RequireAuthorization("operations");

app.MapPost("/investors", (NewInvestor request, SqliteStore store, ClaimsPrincipal user) =>
{
    if (string.IsNullOrWhiteSpace(request.Id) || request.Id.Length > 40 || string.IsNullOrWhiteSpace(request.Name) || request.LossesBroughtForward < 0)
    {
        throw new CgtException("An investor needs an id of up to 40 characters, a name, and losses that are not negative.");
    }

    return store.AddInvestor(new Investor(request.Id, request.Name, user.Identity!.Name!, request.LossesBroughtForward))
        ? Results.Created($"/investors/{request.Id}", null)
        : Results.Conflict(new { error = "That id is taken." });
}).RequireAuthorization("adviser");

// Everything below works on one investor, found once here. Another adviser's client looks exactly like one that does not exist.
var investors = app.MapGroup("/investors/{id}").RequireAuthorization("adviser").AddEndpointFilter(async (context, next) =>
{
    var http = context.HttpContext;
    var investor = http.RequestServices.GetRequiredService<SqliteStore>().FindInvestor((string)http.Request.RouteValues["id"]!);
    if (investor is null || investor.Adviser != http.User.Identity!.Name)
    {
        return Results.NotFound();
    }

    http.Items[nameof(Investor)] = investor;
    return await next(context);
});

investors.MapPost("/imports/{broker}", async (string broker, HttpContext http, TaxService service) =>
{
    using var reader = new StreamReader(http.Request.Body);
    var text = await reader.ReadToEndAsync(http.RequestAborted);
    using var file = new StringReader(text);
    return Results.Ok(service.Import(Current(http).Id, broker, file));
});

investors.MapPost("/voids", (VoidRequest request, HttpContext http, SqliteStore store) =>
{
    if (string.IsNullOrWhiteSpace(request.Reason))
    {
        throw new CgtException("Say why the trade is wrong.");
    }

    store.VoidTrade(Current(http).Id, request.TradeId, request.Reason, http.User.Identity!.Name!, static _ => { });
    return Results.NoContent();
});

investors.MapPut("/years/{year}/income", (string year, IncomeRequest request, HttpContext http, SqliteStore store) =>
{
    ArgumentOutOfRangeException.ThrowIfNegative(request.TaxableIncome);
    store.SetIncome(Current(http).Id, TaxYear.Parse(year), decimal.Round(request.TaxableIncome, 2));
    return Results.NoContent();
});

investors.MapGet("/years", (HttpContext http, TaxService service, TimeProvider clock) =>
    service.Statement(Current(http)).Years.Select(y => YearView.From(y, Today(clock))));

investors.MapGet("/years/{year}", (string year, HttpContext http, TaxService service, TimeProvider clock) =>
    service.Statement(Current(http)).Year(TaxYear.Parse(year)) is { } found ? Results.Ok(YearView.From(found, Today(clock))) : Results.NotFound());

investors.MapGet("/holdings", (HttpContext http, TaxService service) =>
    service.Statement(Current(http)).Holdings.Select(h => new HoldingView(h.Security, h.Quantity.ToDecimal(), h.Cost, decimal.Round(h.AverageCost, 4))));

investors.MapPost("/what-if", (WhatIfRequest request, HttpContext http, SqliteStore store, TimeProvider clock) =>
{
    var investor = Current(http);
    var quantity = Quantity.From(request.Shares);
    var trade = new Trade("what-if", "what-if", Wrapper.General, request.Kind, Isin.Parse(request.Security), request.Date, quantity, quantity.Times(request.Price), request.Costs);
    var result = SalePlanner.Try(store.Ledger(investor.Id), store.Incomes(investor.Id), trade);
    return new WhatIfView(result.GainAfter - result.GainBefore, result.TaxBefore, result.TaxAfter, [.. result.ChangedDisposals.Select(d => DisposalView.From(d, Today(clock)))]);
});

investors.MapGet("/allowance", (string security, DateOnly date, decimal price, HttpContext http, TaxService service, SqliteStore store) =>
{
    var investor = Current(http);
    var year = TaxYear.Of(date);
    var net = service.Statement(investor, date).Year(year)?.Net ?? 0m;
    var left = Math.Max(0m, RateTable.For(year).ExemptAmount - net);
    var shares = SalePlanner.MostSharesWithin(store.Ledger(investor.Id), Isin.Parse(security), date, price, left);
    return new AllowanceView(year.ToString(), left, shares.ToString(CultureInfo.InvariantCulture));
});

investors.MapPost("/years/{year}/filed", (string year, FileRequest request, HttpContext http, TaxService service) =>
{
    var (filed, isNew) = service.File(Current(http), TaxYear.Parse(year), request.AsAt);
    var view = new { filed.Version, filed.AsAt, filed.InputHash };
    return isNew ? Results.Json(view, statusCode: StatusCodes.Status201Created) : Results.Ok(view);
});

investors.MapGet("/years/{year}/amendment", (string year, DateOnly asAt, HttpContext http, TaxService service) =>
    service.CompareWithFiled(Current(http), TaxYear.Parse(year), asAt) is { } report ? Results.Ok(report) : Results.NotFound());

app.Run();

static Investor Current(HttpContext http) => (Investor)http.Items[nameof(Investor)]!;

static DateOnly Today(TimeProvider clock) => DateOnly.FromDateTime(clock.GetUtcNow().UtcDateTime);

public partial class Program;
