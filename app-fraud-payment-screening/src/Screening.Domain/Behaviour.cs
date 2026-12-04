namespace Screening.Domain;

/// <summary>One outbound payment attempt as the behaviour model sees it.</summary>
public readonly record struct PaymentEvent(DateTimeOffset At, Money Amount, string PayeeKey);

/// <summary>What the bank knows about one payee of one customer.</summary>
public sealed class PayeeHistory
{
    private readonly Queue<Money> _recent = new();

    public required DateTimeOffset FirstSeen { get; init; }

    /// <summary>True once a payment to this payee was released, so it stops counting as new.</summary>
    public bool Trusted { get; set; }

    public int Attempts { get; private set; }

    public IReadOnlyCollection<Money> RecentAmounts => _recent;

    public void Add(Money amount)
    {
        Attempts++;
        _recent.Enqueue(amount);
        if (_recent.Count > 5)
        {
            _recent.Dequeue();
        }
    }
}

/// <summary>
/// A customer's rolling behaviour: log-amount mean and variance (Welford), the last 24 hours of attempts for
/// velocity checks, and their payees. Mutated only by the single screening writer, so it needs no locks.
/// </summary>
public sealed class CustomerProfile(long customerId, bool vulnerable)
{
    private readonly Queue<PaymentEvent> _window = new();
    private readonly Dictionary<string, PayeeHistory> _payees = new(StringComparer.Ordinal);
    private double _mean;
    private double _m2;

    public static readonly TimeSpan Window = TimeSpan.FromHours(24);

    public long CustomerId { get; } = customerId;

    public bool Vulnerable { get; set; } = vulnerable;

    public long PaymentCount { get; private set; }

    public double LogMean => _mean;

    public double LogStdDev => PaymentCount < 2 ? 0 : Math.Sqrt(_m2 / (PaymentCount - 1));

    public PayeeHistory? Payee(string key) => _payees.GetValueOrDefault(key);

    /// <summary>Attempts in the window ending at <paramref name="now"/>, oldest first.</summary>
    public IEnumerable<PaymentEvent> Recent(DateTimeOffset now, TimeSpan span) => _window.Where(e => e.At > now - span && e.At <= now);

    /// <summary>How unusual an amount is for this customer, in standard deviations of log(pence); null with thin history.</summary>
    public double? AmountZScore(Money amount)
    {
        if (PaymentCount < 5 || amount.Pence <= 0)
        {
            return null;
        }

        var sd = Math.Max(LogStdDev, 0.25); // floor stops a very regular payer turning every change into an outlier
        return (Math.Log(amount.Pence) - _mean) / sd;
    }

    public void Record(PaymentEvent payment, bool released)
    {
        Evict(payment.At);
        _window.Enqueue(payment);

        if (payment.Amount.Pence > 0)
        {
            PaymentCount++;
            var x = Math.Log(payment.Amount.Pence);
            var delta = x - _mean;
            _mean += delta / PaymentCount;
            _m2 += delta * (x - _mean);
        }

        if (!_payees.TryGetValue(payment.PayeeKey, out var payee))
        {
            payee = new PayeeHistory { FirstSeen = payment.At };
            _payees[payment.PayeeKey] = payee;
        }

        payee.Add(payment.Amount);
        payee.Trusted |= released;
    }

    public void TrustPayee(string payeeKey)
    {
        if (_payees.TryGetValue(payeeKey, out var payee))
        {
            payee.Trusted = true;
        }
    }

    private void Evict(DateTimeOffset now)
    {
        while (_window.Count > 0 && _window.Peek().At <= now - Window)
        {
            _window.Dequeue();
        }
    }
}

/// <summary>
/// Inbound view of a receiving account: which distinct customers started paying it recently. Many unrelated
/// first-time senders in a short time is the classic money-mule pattern, and a sending bank can see it across its
/// own customer base. Only new relationships count, so a landlord or a club collecting from regular payers is not
/// mistaken for a mule.
/// </summary>
public sealed class BeneficiaryActivity
{
    private readonly Queue<(DateTimeOffset At, long Sender)> _inbound = new();

    public static readonly TimeSpan Window = TimeSpan.FromHours(24);

    public int DistinctSenders(DateTimeOffset now, long excluding)
    {
        Evict(now);
        return _inbound.Where(e => e.Sender != excluding).Select(e => e.Sender).Distinct().Count();
    }

    public void Record(DateTimeOffset at, long sender)
    {
        Evict(at);
        _inbound.Enqueue((at, sender));
    }

    private void Evict(DateTimeOffset now)
    {
        while (_inbound.Count > 0 && _inbound.Peek().At <= now - Window)
        {
            _inbound.Dequeue();
        }
    }
}
