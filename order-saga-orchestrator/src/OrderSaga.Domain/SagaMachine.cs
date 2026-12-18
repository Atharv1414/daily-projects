namespace OrderSaga.Domain;

public enum SagaStatus
{
    /// <summary>Going forwards through the steps.</summary>
    Running,

    /// <summary>Undoing completed compensatable steps in reverse order.</summary>
    Compensating,

    /// <summary>Every step succeeded: the order is paid for, booked and confirmed.</summary>
    Completed,

    /// <summary>Every applied step was undone: the customer was not charged and stock is back on the shelf.</summary>
    Compensated,

    /// <summary>Out of automatic options: an operator must look. The saga keeps its position so it can be resumed.</summary>
    Stuck,
}

/// <summary>What a participant told us about one try of one step.</summary>
public enum OutcomeKind
{
    /// <summary>The step was applied (or had already been applied under the same idempotency key).</summary>
    Succeeded,

    /// <summary>Definitely not applied, worth trying again (a 503, a lock timeout).</summary>
    Transient,

    /// <summary>Definitely not applied and never will be (card declined, out of stock).</summary>
    Permanent,

    /// <summary>We do not know: the call timed out or the reply was lost. It may have been applied.</summary>
    Unknown,
}

public sealed record StepOutcome(OutcomeKind Kind, string? Reason = null, IReadOnlyDictionary<string, string>? Data = null)
{
    public static StepOutcome Ok(IReadOnlyDictionary<string, string>? data = null) => new(OutcomeKind.Succeeded, null, data);

    public static StepOutcome Transient(string reason) => new(OutcomeKind.Transient, reason);

    public static StepOutcome Permanent(string reason) => new(OutcomeKind.Permanent, reason);

    public static StepOutcome Unknown(string reason) => new(OutcomeKind.Unknown, reason);
}

/// <summary>
/// The durable state of one saga. <see cref="StepIndex"/> is the step being tried when running, and the step being
/// undone when compensating. <see cref="Attempt"/> counts failed tries of that one action.
/// </summary>
public sealed record SagaState(
    Guid Id,
    SagaStatus Status,
    int StepIndex,
    int Attempt,
    DateTimeOffset NextAttemptAt,
    bool CancelRequested,
    string? FailureReason,
    IReadOnlyDictionary<string, string> Data,
    long Version)
{
    public static SagaState Start(Guid id, DateTimeOffset now) =>
        new(id, SagaStatus.Running, 0, 0, now, false, null, new Dictionary<string, string>(StringComparer.Ordinal), 0);

    public bool IsTerminal => Status is SagaStatus.Completed or SagaStatus.Compensated;

    public bool IsActive => Status is SagaStatus.Running or SagaStatus.Compensating;
}

/// <summary>An entry for the saga's timeline: what was tried, what happened, what we decided.</summary>
public sealed record SagaEvent(Guid SagaId, DateTimeOffset At, string Action, int Attempt, OutcomeKind? Outcome, string Decision, string? Detail);

public sealed record Transition(SagaState State, SagaEvent Event);

/// <summary>
/// The pure saga state machine: no clocks, no I/O. Every decision the orchestrator makes is made here, which is why
/// all of the subtle cases (ambiguous outcomes, cancellation races, retries after the pivot) are unit-testable.
/// </summary>
public sealed class SagaMachine(SagaDefinition definition)
{
    public SagaDefinition Definition { get; } = definition ?? throw new ArgumentNullException(nameof(definition));

    /// <summary>The action the engine should perform next, or null if there is nothing to do.</summary>
    public (StepName Step, bool Compensation)? NextAction(SagaState state)
    {
        ArgumentNullException.ThrowIfNull(state);
        return state.Status switch
        {
            SagaStatus.Running => (Definition[state.StepIndex].Name, false),
            SagaStatus.Compensating => (Definition[state.StepIndex].Name, true),
            _ => null,
        };
    }

    /// <summary>
    /// Apply a pending cancellation before the next step runs. Before the pivot we undo what was done; at or after
    /// the pivot the money has (or may have) moved, so cancellation is refused upstream and ignored here.
    /// </summary>
    public Transition? ApplyCancellation(SagaState state, DateTimeOffset now)
    {
        ArgumentNullException.ThrowIfNull(state);
        if (!state.CancelRequested || !CanCancel(state))
        {
            return null;
        }

        // The current step is always in the undo set, even at Attempt == 0: an engine may have run it and died before
        // saving, leaving no trace here. Compensations are idempotent, so undoing a step that never ran is a no-op.
        // (Chaos testing found this: an "Attempt == 0 means untried" shortcut leaked held stock and live authorisations.)
        var next = BeginCompensation(state, state.StepIndex, now, "Cancelled by customer before payment capture.");
        return new Transition(next, Event(state, now, "Cancel", null, Describe(next), "customer request"));
    }

    /// <summary>
    /// Cancellation is possible only while running strictly before the pivot. Once the saga reaches the pivot a capture
    /// may already be in flight (or may have run on an engine that died before saving), so the only way back is a
    /// refund. An earlier version also allowed "at the pivot with no recorded tries"; chaos runs showed that a crash
    /// after capture makes that window lie, and those sagas ended Stuck.
    /// </summary>
    public bool CanCancel(SagaState state)
    {
        ArgumentNullException.ThrowIfNull(state);
        return state.Status == SagaStatus.Running && state.StepIndex < Definition.PivotIndex;
    }

    /// <summary>Fold the outcome of one try into the state.</summary>
    public Transition Apply(SagaState state, StepOutcome outcome, DateTimeOffset now)
    {
        ArgumentNullException.ThrowIfNull(state);
        ArgumentNullException.ThrowIfNull(outcome);
        var next = state.Status switch
        {
            SagaStatus.Running => Forward(state, outcome, now),
            SagaStatus.Compensating => Backward(state, outcome, now),
            _ => throw new InvalidOperationException($"Saga {state.Id} is {state.Status}; there is nothing to apply."),
        };

        var step = Definition[state.StepIndex].Name;
        var action = state.Status == SagaStatus.Compensating ? $"Undo{step}" : step.ToString();
        return new Transition(next with { Version = state.Version }, Event(state, now, action, outcome.Kind, Describe(next), outcome.Reason));
    }

    /// <summary>An operator resumes a stuck saga where it stopped, with a fresh attempt budget.</summary>
    public Transition Resume(SagaState state, DateTimeOffset now, string operatorName)
    {
        ArgumentNullException.ThrowIfNull(state);
        if (state.Status != SagaStatus.Stuck)
        {
            throw new InvalidOperationException("Only a stuck saga can be resumed.");
        }

        // A saga stuck while compensating has a compensation pointer; one stuck going forwards does not.
        var resumed = state.Data.ContainsKey(CompensatingMarker) ? SagaStatus.Compensating : SagaStatus.Running;
        var next = state with { Status = resumed, Attempt = 0, NextAttemptAt = now, FailureReason = null };
        return new Transition(next, Event(state, now, "Resume", null, Describe(next), $"by {operatorName}"));
    }

    internal const string CompensatingMarker = "_compensating";

    private SagaState Forward(SagaState state, StepOutcome outcome, DateTimeOffset now)
    {
        var step = Definition[state.StepIndex];
        switch (outcome.Kind)
        {
            case OutcomeKind.Succeeded:
                {
                    var data = SetFlag(Merge(state.Data, outcome.Data), AmbiguousMarker, false);
                    if (state.StepIndex == Definition.Steps.Count - 1)
                    {
                        return state with { Status = SagaStatus.Completed, Attempt = 0, Data = data, FailureReason = null };
                    }

                    var advanced = state with { StepIndex = state.StepIndex + 1, Attempt = 0, NextAttemptAt = now, Data = data };
                    return advanced;
                }

            case OutcomeKind.Permanent when state.StepIndex <= Definition.PivotIndex:
                // Definitely not applied: undo only the steps before this one.
                return BeginCompensation(state, state.StepIndex - 1, now, $"{step.Name} failed: {outcome.Reason}");

            case OutcomeKind.Permanent:
                // After the pivot there is no going back; a "permanent" failure here is a bug or an outage to fix by hand.
                return state with { Status = SagaStatus.Stuck, FailureReason = $"{step.Name} failed after payment capture: {outcome.Reason}" };

            default:
                {
                    var attempt = state.Attempt + 1;
                    if (attempt < step.MaxAttempts)
                    {
                        var delay = Definition.Backoff.Delay(state.Id, attempt);
                        // Sticky: once any try of this step had an unknown outcome, the step stays ambiguous.
                        var ambiguousSoFar = outcome.Kind == OutcomeKind.Unknown || state.Data.ContainsKey(AmbiguousMarker);
                        var data = SetFlag(state.Data, AmbiguousMarker, ambiguousSoFar);
                        return state with { Attempt = attempt, NextAttemptAt = now + delay, Data = data };
                    }

                    var ambiguous = outcome.Kind == OutcomeKind.Unknown || state.Data.ContainsKey(AmbiguousMarker);
                    if (step.Kind == StepKind.Compensatable)
                    {
                        // Any try may have been applied (a lost reply, or a crash before we saved), so undo this step too.
                        return BeginCompensation(state, state.StepIndex, now, $"{step.Name} gave up after {attempt} tries: {outcome.Reason}");
                    }

                    if (step.Kind == StepKind.Pivot && !ambiguous)
                    {
                        // Capture definitely never happened: safe to unwind.
                        return BeginCompensation(state, state.StepIndex - 1, now, $"{step.Name} gave up after {attempt} tries: {outcome.Reason}");
                    }

                    // Pivot with an unknown outcome (we might have charged the card) or a retriable step that will not
                    // go through: a person has to reconcile with the provider.
                    return state with
                    {
                        Status = SagaStatus.Stuck,
                        Attempt = attempt,
                        FailureReason = $"{step.Name} outcome unresolved after {attempt} tries: {outcome.Reason}",
                    };
                }
        }
    }

    private SagaState Backward(SagaState state, StepOutcome outcome, DateTimeOffset now)
    {
        switch (outcome.Kind)
        {
            case OutcomeKind.Succeeded:
                return NextCompensation(state, state.StepIndex - 1, now);

            case OutcomeKind.Permanent:
                // An undo that can never work (refund rejected, shipment already collected).
                return state with { Status = SagaStatus.Stuck, FailureReason = $"Undo {Definition[state.StepIndex].Name} refused: {outcome.Reason}" };

            default:
                {
                    var attempt = state.Attempt + 1;
                    if (attempt < Definition.MaxCompensationAttempts)
                    {
                        return state with { Attempt = attempt, NextAttemptAt = now + Definition.Backoff.Delay(state.Id, attempt) };
                    }

                    return state with
                    {
                        Status = SagaStatus.Stuck,
                        Attempt = attempt,
                        FailureReason = $"Undo {Definition[state.StepIndex].Name} gave up after {attempt} tries: {outcome.Reason}",
                    };
                }
        }
    }

    private SagaState BeginCompensation(SagaState state, int fromIndex, DateTimeOffset now, string reason)
    {
        var data = Merge(state.Data, new Dictionary<string, string>(StringComparer.Ordinal) { [CompensatingMarker] = "1" });
        data = SetFlag(data, AmbiguousMarker, false);
        return NextCompensation(state with { FailureReason = reason, Data = data }, fromIndex, now);
    }

    private SagaState NextCompensation(SagaState state, int fromIndex, DateTimeOffset now)
    {
        var index = fromIndex;
        while (index >= 0 && Definition[index].Kind != StepKind.Compensatable)
        {
            index--;
        }

        return index < 0
            ? state with { Status = SagaStatus.Compensated, StepIndex = 0, Attempt = 0, NextAttemptAt = now }
            : state with { Status = SagaStatus.Compensating, StepIndex = index, Attempt = 0, NextAttemptAt = now };
    }

    private const string AmbiguousMarker = "_ambiguous";

    private static Dictionary<string, string> Merge(IReadOnlyDictionary<string, string> a, IReadOnlyDictionary<string, string>? b)
    {
        var result = new Dictionary<string, string>(a, StringComparer.Ordinal);
        if (b is not null)
        {
            foreach (var (k, v) in b)
            {
                result[k] = v;
            }
        }

        return result;
    }

    private static Dictionary<string, string> SetFlag(IReadOnlyDictionary<string, string> data, string key, bool on)
    {
        var result = new Dictionary<string, string>(data, StringComparer.Ordinal);
        if (on)
        {
            result[key] = "1";
        }
        else
        {
            result.Remove(key);
        }

        return result;
    }

    private string Describe(SagaState s) => s.Status switch
    {
        SagaStatus.Running => $"run {Definition[s.StepIndex].Name}" + (s.Attempt > 0 ? $" (retry {s.Attempt})" : string.Empty),
        SagaStatus.Compensating => $"undo {Definition[s.StepIndex].Name}" + (s.Attempt > 0 ? $" (retry {s.Attempt})" : string.Empty),
        _ => s.Status.ToString(),
    };

    private static SagaEvent Event(SagaState before, DateTimeOffset now, string action, OutcomeKind? outcome, string decision, string? detail) =>
        new(before.Id, now, action, before.Attempt + 1, outcome, decision, detail);
}
