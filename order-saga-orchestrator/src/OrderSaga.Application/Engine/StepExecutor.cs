using Microsoft.Data.Sqlite;
using OrderSaga.Application.Participants;
using OrderSaga.Domain;

namespace OrderSaga.Application.Engine;

/// <summary>
/// Routes a step to its participant under the step's timeout and turns every way a call can end into an outcome.
/// The rule: if we cannot prove the call did nothing, the outcome is Unknown, never Transient.
/// </summary>
public sealed class StepExecutor
{
    private readonly Dictionary<StepName, IParticipant> _routes;

    public StepExecutor(InventoryService inventory, PaymentService payments, CourierService courier, NotificationService notifications)
    {
        _routes = new()
        {
            [StepName.ReserveStock] = inventory,
            [StepName.CommitStock] = inventory,
            [StepName.AuthorisePayment] = payments,
            [StepName.CapturePayment] = payments,
            [StepName.BookCourier] = courier,
            [StepName.SendConfirmation] = notifications,
        };
    }

    public static string KeyFor(Guid sagaId, StepName step) => $"{sagaId:N}:{step}";

    public async Task<StepOutcome> RunAsync(StepDefinition step, bool compensation, StepRequest request, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(step);
        ArgumentNullException.ThrowIfNull(request);
        var participant = _routes[step.Name];
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(ct);
        timeout.CancelAfter(step.Timeout);
        try
        {
            return compensation
                ? await participant.CompensateAsync(step.Name, request, timeout.Token)
                : await participant.ExecuteAsync(step.Name, request, timeout.Token);
        }
        catch (OperationCanceledException) when (!ct.IsCancellationRequested)
        {
            return StepOutcome.Unknown($"{participant.Name} timed out after {step.Timeout.TotalSeconds:0.#}s");
        }
        catch (ServiceUnavailableException e)
        {
            return StepOutcome.Transient(e.Message);
        }
        catch (LostReplyException e)
        {
            return StepOutcome.Unknown(e.Message);
        }
        catch (SqliteException e) when (e.SqliteErrorCode is 5 or 6)
        {
            // SQLITE_BUSY / SQLITE_LOCKED: the transaction rolled back, so nothing was applied.
            return StepOutcome.Transient($"{participant.Name} busy");
        }
        catch (Exception e) when (e is not OperationCanceledException)
        {
            return StepOutcome.Unknown($"{participant.Name} failed: {e.GetType().Name}");
        }
    }
}
