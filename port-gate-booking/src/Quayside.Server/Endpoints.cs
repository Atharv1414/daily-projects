using System.Security.Cryptography;
using System.Text;
using Quayside.Gate;
using Quayside.Raft;

namespace Quayside.Server;

public sealed record BookRequest(string Container, string Vehicle, DateTimeOffset Slot);

public sealed record MoveRequest(DateTimeOffset Slot);

public sealed record CapacityRequest(int Lorries);

public sealed record BookingPage(IReadOnlyList<Booking> Bookings, long? Next);

/// <summary>The public API and the door the other servers knock on.</summary>
public static class Endpoints
{
    private const string KeyHeader = "X-Api-Key";
    private const string RepeatHeader = "Idempotency-Key";
    private const int LongestKey = 64;
    private const int LargestPage = 100;

    public static void MapGate(this WebApplication app)
    {
        ArgumentNullException.ThrowIfNull(app);

        app.MapPost("/raft/{from:int}", (int from, List<Message> messages, HttpContext http, ReplicaHost host, ServerSettings settings) =>
        {
            if (!Same(http.Request.Headers[PeerLinks.KeyHeader], settings.ClusterKey))
            {
                return Results.Unauthorized();
            }

            host.Receive(from, messages);
            return Results.Accepted();
        }).ExcludeFromDescription();

        app.MapGet("/health", async (ReplicaHost host, CancellationToken cancel) =>
            await host.StatusAsync(cancel) is { } status ? Results.Ok(status) : Results.StatusCode(StatusCodes.Status503ServiceUnavailable));

        RouteGroupBuilder slots = app.MapGroup("/slots");
        slots.MapGet("/", (DateTimeOffset from, DateTimeOffset to, HttpContext http, ReplicaHost host, CancellationToken cancel) =>
            Read(http, host, book => book.Slots(from, to).Take(24 * 14).ToList(), cancel)).Allow();
        slots.MapPut("/{slot}", (DateTimeOffset slot, CapacityRequest body, HttpContext http, ReplicaHost host, TimeProvider time, CancellationToken cancel) =>
            Write(http, host, new SetCapacity(time.GetUtcNow(), slot, body.Lorries), cancel)).Allow(Access.Planner);
        app.MapPut("/rules", (GateRules rules, HttpContext http, ReplicaHost host, TimeProvider time, CancellationToken cancel) =>
            Write(http, host, new SetRules(time.GetUtcNow(), rules), cancel)).Allow(Access.Planner);

        RouteGroupBuilder bookings = app.MapGroup("/bookings");
        bookings.MapPost("/", (BookRequest body, HttpContext http, ReplicaHost host, TimeProvider time, CancellationToken cancel) =>
            WriteOnce(http, host, key => new Book(time.GetUtcNow(), Caller(http).Name, key, body.Container, body.Vehicle, body.Slot), cancel))
            .Allow(Access.Haulier);
        bookings.MapPut("/{id:long}/slot", (long id, MoveRequest body, HttpContext http, ReplicaHost host, TimeProvider time, CancellationToken cancel) =>
            WriteOnce(http, host, key => new Move(time.GetUtcNow(), Caller(http).Name, key, id, body.Slot), cancel))
            .Allow(Access.Haulier);
        bookings.MapDelete("/{id:long}", (long id, HttpContext http, ReplicaHost host, TimeProvider time, CancellationToken cancel) =>
            WriteOnce(http, host, key => new Cancel(time.GetUtcNow(), Caller(http).Name, key, id), cancel))
            .Allow(Access.Haulier);
        bookings.MapPost("/{id:long}/arrival", (long id, HttpContext http, ReplicaHost host, TimeProvider time, CancellationToken cancel) =>
            Write(http, host, new Arrive(time.GetUtcNow(), id), cancel)).Allow(Access.Gate);
        bookings.MapGet("/", (HttpContext http, ReplicaHost host, CancellationToken cancel, long after = 0, int limit = 50) =>
        {
            ApiKey caller = Caller(http);
            int take = Math.Clamp(limit, 1, LargestPage);
            return Read(http, host, book =>
            {
                List<Booking> page = [.. book.Bookings
                    .Where(b => b.Id > after && (caller.Access != Access.Haulier || b.Haulier == caller.Name)).Take(take + 1)];
                bool more = page.Count > take;
                return new BookingPage(page[..Math.Min(take, page.Count)], more ? page[take - 1].Id : null);
            }, cancel);
        }).Allow();

        app.MapPost("/cluster/leader/{id:int}", async (int id, HttpContext http, ReplicaHost host, CancellationToken cancel) =>
            await host.TransferAsync(id, cancel) ? Results.Accepted() : AskTheLeader(http, host)).Allow(Access.Planner);
    }

    private static void Allow(this RouteHandlerBuilder route, params Access[] access) => route.AddEndpointFilter(async (context, next) =>
    {
        HttpContext http = context.HttpContext;
        string? given = http.Request.Headers[KeyHeader];
        ApiKey? caller = http.RequestServices.GetRequiredService<ServerSettings>().ApiKeys.FirstOrDefault(k => Same(given, k.Key));
        if (caller is null)
        {
            return Results.Problem($"Send a valid key in the {KeyHeader} header.", statusCode: StatusCodes.Status401Unauthorized);
        }

        if (access.Length > 0 && !access.Contains(caller.Access))
        {
            return Results.Problem("This key may not do that.", statusCode: StatusCodes.Status403Forbidden);
        }

        http.Items[KeyHeader] = caller;
        return await next(context);
    });

    private static ApiKey Caller(HttpContext http) => (ApiKey)http.Items[KeyHeader]!;

    /// <summary>Compares hashes, so the time taken says nothing about how much of a key was right.</summary>
    private static bool Same(string? given, string expected) =>
        given is not null && CryptographicOperations.FixedTimeEquals(
            SHA256.HashData(Encoding.UTF8.GetBytes(given)), SHA256.HashData(Encoding.UTF8.GetBytes(expected)));

    private static async Task<IResult> Read<T>(HttpContext http, ReplicaHost host, Func<GateBook, T> read, CancellationToken cancel)
        where T : class =>
        await host.ReadAsync(read, cancel) is { } value ? Results.Ok(value) : AskTheLeader(http, host);

    private static Task<IResult> WriteOnce(
        HttpContext http, ReplicaHost host, Func<string, GateCommand> command, CancellationToken cancel)
    {
        string? key = http.Request.Headers[RepeatHeader];
        return string.IsNullOrWhiteSpace(key) || key.Length > LongestKey
            ? Task.FromResult(Results.Problem(
                $"Send an {RepeatHeader} header of up to {LongestKey} characters, and send the same one if you have to repeat the request.",
                statusCode: StatusCodes.Status400BadRequest))
            : Write(http, host, command(key), cancel);
    }

    private static async Task<IResult> Write(HttpContext http, ReplicaHost host, GateCommand command, CancellationToken cancel)
    {
        (Verdict verdict, GateResult? result) = await host.WriteAsync(command, cancel);
        return verdict switch
        {
            Verdict.Done => Answer(result!),
            Verdict.NotLeader => AskTheLeader(http, host),
            _ => Results.Problem(
                "The request was taken but not confirmed in time, so it may or may not have happened. Repeat it with the same key to find out.",
                statusCode: StatusCodes.Status504GatewayTimeout),
        };
    }

    private static IResult Answer(GateResult result)
    {
        int status = result.Outcome switch
        {
            Outcome.Ok => StatusCodes.Status200OK,
            Outcome.NoSuchBooking or Outcome.NoSuchSlot => StatusCodes.Status404NotFound,
            Outcome.BadRequest or Outcome.BadContainerNumber => StatusCodes.Status400BadRequest,
            _ => StatusCodes.Status409Conflict,
        };
        return result.Ok
            ? Results.Ok(result.Booking)
            : Results.Problem(
                Explain(result.Outcome),
                statusCode: status,
                extensions: new Dictionary<string, object?> { ["outcome"] = result.Outcome, ["booking"] = result.Booking });
    }

    private static string Explain(Outcome outcome) => outcome switch
    {
        Outcome.NoSuchSlot => "The terminal has not opened that hour.",
        Outcome.SlotFull => "That hour is full.",
        Outcome.ShareReached => "You already hold as much of that hour as one haulier may.",
        Outcome.SlotStarted => "That hour has already started.",
        Outcome.ContainerAlreadyBooked => "That container already has a booking.",
        Outcome.BadContainerNumber => "That is not a valid container number. Check the last digit.",
        Outcome.NoSuchBooking => "There is no such booking.",
        Outcome.BookingClosed => "That booking is finished and cannot change.",
        Outcome.TooEarly => "The lorry is too early for its slot.",
        Outcome.TooLate => "The lorry is too late for its slot.",
        Outcome.KeyReused => "That key was already used for a different request.",
        _ => "The request is not valid.",
    };

    private static IResult AskTheLeader(HttpContext http, ReplicaHost host)
    {
        if (host.LeaderElsewhere is { } leader)
        {
            return Results.Redirect(new Uri(leader, http.Request.Path + http.Request.QueryString).ToString(), preserveMethod: true);
        }

        http.Response.Headers.RetryAfter = "1";
        return Results.Problem("The servers are choosing a leader. Try again in a second.", statusCode: StatusCodes.Status503ServiceUnavailable);
    }
}
