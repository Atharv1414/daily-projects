using OrderSaga.Domain;

namespace OrderSaga.Tests;

public class SagaMachineTests
{
    private static readonly DateTimeOffset T0 = new(2026, 12, 18, 9, 0, 0, TimeSpan.Zero);
    private readonly SagaMachine _machine = new(SagaDefinition.Fulfilment());

    private static SagaState Start() => SagaState.Start(Guid.Parse("6f1d0c6e-8a51-4b8e-9f4b-1d2c3e4f5a6b"), T0);

    private SagaState Run(SagaState s, params StepOutcome[] outcomes)
    {
        foreach (var o in outcomes)
        {
            s = _machine.Apply(s, o, T0).State;
        }

        return s;
    }

    private static StepOutcome[] Oks(int n) => [.. Enumerable.Repeat(StepOutcome.Ok(), n)];

    [Fact]
    public void AllStepsSucceed_Completes()
    {
        var s = Run(Start(), Oks(6));
        Assert.Equal(SagaStatus.Completed, s.Status);
        Assert.Null(_machine.NextAction(s));
    }

    [Fact]
    public void Success_MergesParticipantData()
    {
        var s = Run(Start(), StepOutcome.Ok(), StepOutcome.Ok(new Dictionary<string, string> { ["paymentId"] = "pay_1" }));
        Assert.Equal("pay_1", s.Data["paymentId"]);
        Assert.Equal((StepName.BookCourier, false), _machine.NextAction(s));
    }

    [Fact]
    public void PermanentAtFirstStep_CompensatedWithNothingToUndo()
    {
        var s = Run(Start(), StepOutcome.Permanent("out of stock"));
        Assert.Equal(SagaStatus.Compensated, s.Status);
        Assert.Contains("out of stock", s.FailureReason, StringComparison.Ordinal);
    }

    [Fact]
    public void PermanentAtCourier_UndoesEarlierStepsInReverseOnly()
    {
        var s = Run(Start(), StepOutcome.Ok(), StepOutcome.Ok(), StepOutcome.Permanent("BT postcode"));
        Assert.Equal((StepName.AuthorisePayment, true), _machine.NextAction(s));
        s = Run(s, StepOutcome.Ok());
        Assert.Equal((StepName.ReserveStock, true), _machine.NextAction(s));
        s = Run(s, StepOutcome.Ok());
        Assert.Equal(SagaStatus.Compensated, s.Status);
    }

    [Fact]
    public void TransientFailure_BacksOffThenAdvancesOnSuccess()
    {
        var s = Run(Start(), StepOutcome.Transient("503"));
        Assert.Equal(SagaStatus.Running, s.Status);
        Assert.Equal(1, s.Attempt);
        Assert.True(s.NextAttemptAt > T0);
        s = Run(s, StepOutcome.Ok());
        Assert.Equal(1, s.StepIndex);
        Assert.Equal(0, s.Attempt);
    }

    [Fact]
    public void CompensatableStepGivesUp_UndoesItselfToo()
    {
        // Five transient 503s at AuthorisePayment: an earlier try might have been applied by an engine that crashed.
        var s = Run(Start(), StepOutcome.Ok());
        s = Run(s, [.. Enumerable.Repeat(StepOutcome.Transient("503"), 5)]);
        Assert.Equal(SagaStatus.Compensating, s.Status);
        Assert.Equal((StepName.AuthorisePayment, true), _machine.NextAction(s));
    }

    [Fact]
    public void PivotWithUnknownOutcomeAfterAllTries_GoesStuckNotCompensated()
    {
        var s = Run(Start(), Oks(3));
        s = Run(s, [.. Enumerable.Repeat(StepOutcome.Unknown("timeout"), 6)]);
        Assert.Equal(SagaStatus.Stuck, s.Status);
        Assert.Contains("unresolved", s.FailureReason, StringComparison.Ordinal);
    }

    [Fact]
    public void PivotWithOnlyDefiniteRefusals_UnwindsTheEarlierSteps()
    {
        var s = Run(Start(), Oks(3));
        s = Run(s, [.. Enumerable.Repeat(StepOutcome.Transient("503"), 6)]);
        Assert.Equal(SagaStatus.Compensating, s.Status);
        Assert.Equal((StepName.BookCourier, true), _machine.NextAction(s));
    }

    [Fact]
    public void UnknownThenTransientAtPivot_StillTreatedAsAmbiguous()
    {
        var s = Run(Start(), Oks(3));
        s = Run(s, [StepOutcome.Unknown("lost reply"), .. Enumerable.Repeat(StepOutcome.Transient("503"), 5)]);
        Assert.Equal(SagaStatus.Stuck, s.Status);
    }

    [Fact]
    public void PermanentAfterPivot_IsStuckBecauseThereIsNoWayBack()
    {
        var s = Run(Start(), Oks(4));
        s = Run(s, StepOutcome.Permanent("warehouse rejected"));
        Assert.Equal(SagaStatus.Stuck, s.Status);
    }

    [Fact]
    public void StuckRetriableStep_ResumesWithFreshBudget()
    {
        var s = Run(Start(), Oks(5));
        s = Run(s, [.. Enumerable.Repeat(StepOutcome.Transient("smtp down"), 12)]);
        Assert.Equal(SagaStatus.Stuck, s.Status);
        var resumed = _machine.Resume(s, T0.AddHours(1), "ops").State;
        Assert.Equal(SagaStatus.Running, resumed.Status);
        Assert.Equal(0, resumed.Attempt);
        Assert.Equal((StepName.SendConfirmation, false), _machine.NextAction(resumed));
    }

    [Fact]
    public void StuckCompensation_ResumesCompensating()
    {
        var s = Run(Start(), StepOutcome.Ok(), StepOutcome.Ok(), StepOutcome.Permanent("no courier"));
        s = Run(s, StepOutcome.Permanent("issuer refused void"));
        Assert.Equal(SagaStatus.Stuck, s.Status);
        var resumed = _machine.Resume(s, T0, "ops").State;
        Assert.Equal((StepName.AuthorisePayment, true), _machine.NextAction(resumed));
    }

    [Fact]
    public void Resume_OnlyFromStuck()
    {
        Assert.Throws<InvalidOperationException>(() => _machine.Resume(Start(), T0, "ops"));
    }

    [Theory]
    [InlineData(0, true)]
    [InlineData(1, true)]
    [InlineData(2, true)]
    [InlineData(3, false)]
    [InlineData(4, false)]
    [InlineData(5, false)]
    public void CanCancel_OnlyBeforeThePivot(int okSteps, bool expected)
    {
        Assert.Equal(expected, _machine.CanCancel(Run(Start(), Oks(okSteps))));
    }

    [Fact]
    public void Cancellation_AlwaysUndoesTheCurrentStepToo()
    {
        // At BookCourier with no recorded tries: an engine may still have booked it and died before saving.
        var s = Run(Start(), Oks(2)) with { CancelRequested = true };
        var t = _machine.ApplyCancellation(s, T0);
        Assert.NotNull(t);
        Assert.Equal((StepName.BookCourier, true), _machine.NextAction(t.State));
        Assert.Equal("Cancel", t.Event.Action);
    }

    [Fact]
    public void Cancellation_IgnoredWithoutFlagOrAfterPivot()
    {
        Assert.Null(_machine.ApplyCancellation(Run(Start(), Oks(1)), T0));
        Assert.Null(_machine.ApplyCancellation(Run(Start(), Oks(4)) with { CancelRequested = true }, T0));
    }

    [Fact]
    public void Apply_OnFinishedSagaThrows()
    {
        var done = Run(Start(), Oks(6));
        Assert.Throws<InvalidOperationException>(() => _machine.Apply(done, StepOutcome.Ok(), T0));
    }

    [Fact]
    public void Events_DescribeTheDecision()
    {
        var t = _machine.Apply(Start(), StepOutcome.Transient("503"), T0);
        Assert.Equal("ReserveStock", t.Event.Action);
        Assert.Equal(OutcomeKind.Transient, t.Event.Outcome);
        Assert.Equal("run ReserveStock (retry 1)", t.Event.Decision);
    }
}

public class SagaDefinitionTests
{
    [Fact]
    public void Fulfilment_HasPivotAtCapture()
    {
        var d = SagaDefinition.Fulfilment();
        Assert.Equal(StepName.CapturePayment, d[d.PivotIndex].Name);
    }

    [Fact]
    public void RejectsTwoPivots()
    {
        var steps = new List<StepDefinition>
        {
            new(StepName.ReserveStock, StepKind.Pivot, 1, TimeSpan.FromSeconds(1)),
            new(StepName.CapturePayment, StepKind.Pivot, 1, TimeSpan.FromSeconds(1)),
        };
        Assert.Throws<ArgumentException>(() => new SagaDefinition(steps, 3, BackoffPolicy.Default));
    }

    [Fact]
    public void RejectsRetriableStepBeforePivot()
    {
        var steps = new List<StepDefinition>
        {
            new(StepName.SendConfirmation, StepKind.Retriable, 1, TimeSpan.FromSeconds(1)),
            new(StepName.CapturePayment, StepKind.Pivot, 1, TimeSpan.FromSeconds(1)),
        };
        Assert.Throws<ArgumentException>(() => new SagaDefinition(steps, 3, BackoffPolicy.Default));
    }

    [Theory]
    [InlineData(1)]
    [InlineData(3)]
    [InlineData(8)]
    [InlineData(30)]
    public void Backoff_IsDeterministicAndWithinCeiling(int attempt)
    {
        var policy = new BackoffPolicy(TimeSpan.FromMilliseconds(200), TimeSpan.FromSeconds(30));
        var id = Guid.NewGuid();
        var a = policy.Delay(id, attempt);
        Assert.Equal(a, policy.Delay(id, attempt));
        var ceiling = Math.Min(30_000, 200 * Math.Pow(2, attempt - 1));
        Assert.InRange(a.TotalMilliseconds, ceiling / 2, ceiling);
    }

    [Fact]
    public void FnvUnit_IsRoughlyUniform()
    {
        var below = Enumerable.Range(0, 10_000).Count(i => Fnv.Unit($"k|{i}") < 0.25);
        Assert.InRange(below, 2_300, 2_700);
    }
}
