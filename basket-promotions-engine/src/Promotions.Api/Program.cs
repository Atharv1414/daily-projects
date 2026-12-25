using Microsoft.AspNetCore.Diagnostics;
using Promotions.Api;
using Promotions.Api.Persistence;
using Promotions.Core.Compliance;
using Promotions.Core.Domain;
using Promotions.Core.Pricing;
using Promotions.Core.Returns;

var builder = WebApplication.CreateBuilder(args);
var services = builder.Services;
services.AddOpenApi();
services.AddProblemDetails();
services.ConfigureHttpJsonOptions(o => Json.Configure(o.SerializerOptions));
services.AddSingleton(TimeProvider.System);
services.AddSingleton(PromotionLaw.Current);
services.AddSingleton(builder.Configuration.GetSection("Solver").Get<SolverLimits>() ?? SolverLimits.Default);
services.AddSingleton(s => new PricingEngine(s.GetRequiredService<PromotionLaw>(), s.GetRequiredService<SolverLimits>()));
services.AddSingleton<FreeItemFinder>();
services.AddSingleton<RefundCalculator>();
services.AddSingleton(new Database(
    builder.Configuration.GetConnectionString("Promotions") ?? throw new InvalidOperationException("No connection string.")));
services.AddSingleton<CatalogueStore>();
services.AddSingleton<ReceiptStore>();
services.AddAuthentication(ApiKeyHandler.SchemeName)
    .AddScheme<ApiKeyOptions, ApiKeyHandler>(
        ApiKeyHandler.SchemeName, o => builder.Configuration.GetSection("Authentication").Bind(o));
services.AddAuthorizationBuilder()
    .AddPolicy(Roles.Till, p => p.RequireRole(Roles.Till))
    .AddPolicy(Roles.Pricing, p => p.RequireRole(Roles.Pricing));

var app = builder.Build();
app.UseExceptionHandler(handler => handler.Run(async context =>
{
    var error = context.Features.Get<IExceptionHandlerFeature>()?.Error;
    var (status, detail) = error switch
    {
        PromotionException e => (StatusCodes.Status400BadRequest, e.Message),
        BadHttpRequestException => (StatusCodes.Status400BadRequest, "The request body could not be read."),
        _ => (StatusCodes.Status500InternalServerError, "Something went wrong."),
    };
    await Results.Problem(detail, statusCode: status).ExecuteAsync(context);
}));
app.UseAuthentication();
app.UseAuthorization();
app.MapOpenApi();
app.MapPromotions();

app.Services.GetRequiredService<Database>().Migrate();
app.Services.GetRequiredService<CatalogueStore>().Seed();
app.Run();
