using System.Text.Json;
using Microsoft.EntityFrameworkCore;
using Screening.Application.Persistence;
using Screening.Application.Pipeline;
using Screening.Domain;

namespace Screening.Application.Payments;

/// <summary>The JSON body the channel posts. Strings are validated here, not trusted.</summary>
public sealed record SubmitPayment(
    long CustomerId,
    string? SortCode,
    string? AccountNumber,
    string? PayeeName,
    AccountKind PayeeKind,
    decimal Amount,
    string? Reference,
    PaymentChannel Channel,
    bool NewDevice);

public sealed record CopCheck(string? SortCode, string? AccountNumber, string? Name, AccountKind Kind);

public sealed record CopResponse(CopOutcome Outcome, string? NameToShow);

public sealed record PaymentView(
    Guid Id,
    long CustomerId,
    string Payee,
    string PayeeName,
    decimal Amount,
    string Reference,
    DateTimeOffset SubmittedAt,
    PaymentStatus Status,
    int Score,
    CopOutcome Cop,
    IReadOnlyList<Signal> Signals);

public sealed class PaymentService(ScreeningDbContext db, ScreeningInbox queue, TimeProvider clock)
{
    public static readonly Money MaxFasterPayment = Money.FromPounds(1_000_000);

    public async Task<PaymentOutcome> SubmitAsync(SubmitPayment body, string? idempotencyKey, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(body);
        var request = Validate(body, idempotencyKey);
        return await queue.ScreenAsync(request, clock.GetUtcNow(), ct);
    }

    public async Task<PaymentView> GetAsync(Guid id, CancellationToken ct)
    {
        var p = await db.Payments.AsNoTracking().FirstOrDefaultAsync(x => x.Id == id, ct) ?? throw new NotFoundException($"Payment {id}");
        return ToView(p);
    }

    public async Task<CopResponse> CheckPayeeAsync(CopCheck check, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(check);
        if (!AccountRef.TryParse(check.SortCode, check.AccountNumber, out var account, out var error))
        {
            throw ValidationException.For("account", error);
        }

        if (string.IsNullOrWhiteSpace(check.Name))
        {
            throw ValidationException.For("name", "Enter the name on the account.");
        }

        var holder = await db.Directory.AsNoTracking()
            .FirstOrDefaultAsync(d => d.SortCode == account.SortCode && d.AccountNumber == account.AccountNumber, ct);
        var result = PayeeNameMatcher.Check(check.Name, check.Kind, holder?.HolderName, holder?.Kind ?? AccountKind.Personal);
        return new CopResponse(result.Outcome, result.NameToShow);
    }

    internal static PaymentView ToView(PaymentRow p) => new(
        p.Id,
        p.CustomerId,
        new AccountRef(p.PayeeSortCode, p.PayeeAccountNumber).ToString(),
        p.PayeeName,
        new Money(p.AmountPence).Pounds,
        p.Reference,
        p.SubmittedAt,
        p.Status,
        p.Score,
        p.CopOutcome,
        JsonSerializer.Deserialize<List<Signal>>(p.SignalsJson, ScreeningProcessor.Json) ?? []);

    internal static PaymentRequest Validate(SubmitPayment body, string? idempotencyKey)
    {
        var errors = new Dictionary<string, string[]>();
        if (string.IsNullOrWhiteSpace(idempotencyKey) || idempotencyKey.Length > 64)
        {
            errors["Idempotency-Key"] = ["Send an Idempotency-Key header of 1 to 64 characters."];
        }

        if (!AccountRef.TryParse(body.SortCode, body.AccountNumber, out var payee, out var accountError))
        {
            errors["account"] = [accountError];
        }

        var name = body.PayeeName?.Trim() ?? "";
        if (name.Length is 0 or > 140)
        {
            errors["payeeName"] = ["Payee name must be 1 to 140 characters."];
        }

        var amount = Money.FromPounds(body.Amount);
        if (body.Amount <= 0 || decimal.Round(body.Amount, 2) != body.Amount)
        {
            errors["amount"] = ["Amount must be positive with at most two decimal places."];
        }
        else if (amount > MaxFasterPayment)
        {
            errors["amount"] = [$"Faster Payments are limited to {MaxFasterPayment}."];
        }

        // Faster Payments references are 18 characters from a restricted set.
        var reference = (body.Reference ?? "").Trim();
        if (reference.Length > 18 || reference.Any(c => !(char.IsAsciiLetterOrDigit(c) || " -./&".Contains(c, StringComparison.Ordinal))))
        {
            errors["reference"] = ["Reference must be up to 18 letters, digits, spaces or - . / &."];
        }

        if (body.CustomerId <= 0)
        {
            errors["customerId"] = ["Customer id must be positive."];
        }

        if (errors.Count > 0)
        {
            throw new ValidationException(errors);
        }

        return new PaymentRequest(body.CustomerId, idempotencyKey!, payee, name, body.PayeeKind, amount, reference, body.Channel, body.NewDevice);
    }
}
