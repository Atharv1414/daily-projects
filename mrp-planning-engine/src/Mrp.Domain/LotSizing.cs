namespace Mrp.Domain;

/// <summary>
/// How much to order once a net requirement appears. The base rule picks a quantity; the modifiers
/// (minimum and multiple) then apply in that order, the way most ERP item masters do.
/// </summary>
public abstract record LotPolicy
{
    /// <summary>Smallest quantity the supplier or the line will accept.</summary>
    public decimal Minimum { get; init; }

    /// <summary>Orders are rounded up to a multiple of this (pack size, pallet, batch).</summary>
    public decimal Multiple { get; init; }

    /// <summary>Short code stored in the database and shown in reports.</summary>
    public abstract string Code { get; }

    /// <summary>Base quantity before modifiers.</summary>
    /// <param name="net">Net requirement in the bucket being planned (always positive).</param>
    /// <param name="context">Future buckets, for rules that look ahead.</param>
    protected abstract decimal BaseQuantity(decimal net, LotContext context);

    public decimal Size(decimal net, LotContext context)
    {
        if (net <= 0)
        {
            throw new DomainException("Lot sizing needs a positive net requirement.");
        }

        var quantity = Math.Max(net, BaseQuantity(net, context));
        if (quantity < Minimum)
        {
            quantity = Minimum;
        }

        if (Multiple > 0)
        {
            quantity = Math.Ceiling(quantity / Multiple) * Multiple;
        }

        return quantity;
    }

    /// <summary>Parses the stored form, e.g. <c>L4L</c>, <c>FOQ:500</c>, <c>POQ:4</c>, <c>EOQ:75:0.25</c>, with optional <c>;min=..;mult=..</c>.</summary>
    public static LotPolicy Parse(string text)
    {
        ArgumentNullException.ThrowIfNull(text);
        var parts = text.Split(';', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
        var head = parts[0].Split(':');
        LotPolicy policy = head[0] switch
        {
            "L4L" => new LotForLot(),
            "FOQ" when head.Length == 2 => new FixedOrderQuantity(ParseDecimal(head[1])),
            "POQ" when head.Length == 2 => new PeriodOrderQuantity(int.Parse(head[1], System.Globalization.CultureInfo.InvariantCulture)),
            "EOQ" when head.Length == 3 => new EconomicOrderQuantity(ParseDecimal(head[1]), ParseDecimal(head[2])),
            _ => throw new DomainException($"Unknown lot policy '{text}'."),
        };
        foreach (var modifier in parts.Skip(1))
        {
            var kv = modifier.Split('=');
            policy = kv switch
            {
                ["min", var v] => policy with { Minimum = ParseDecimal(v) },
                ["mult", var v] => policy with { Multiple = ParseDecimal(v) },
                _ => throw new DomainException($"Unknown lot modifier '{modifier}'."),
            };
        }

        policy.Validate();
        return policy;
    }

    public string Format()
    {
        var text = Code;
        if (Minimum > 0)
        {
            text += $";min={Minimum.ToString(System.Globalization.CultureInfo.InvariantCulture)}";
        }

        if (Multiple > 0)
        {
            text += $";mult={Multiple.ToString(System.Globalization.CultureInfo.InvariantCulture)}";
        }

        return text;
    }

    public virtual void Validate()
    {
        if (Minimum < 0 || Multiple < 0)
        {
            throw new DomainException("Lot minimum and multiple cannot be negative.");
        }
    }

    private static decimal ParseDecimal(string s) =>
        decimal.Parse(s, System.Globalization.NumberStyles.Number, System.Globalization.CultureInfo.InvariantCulture);
}

/// <summary>What a look-ahead rule can see: net requirements in later buckets if nothing else is ordered.</summary>
/// <param name="FutureNet">Requirement in each later bucket (index 0 is the bucket after the one being planned).</param>
/// <param name="AnnualDemand">Gross requirement over the horizon, scaled to a year.</param>
/// <param name="UnitCost">Standard cost in pounds.</param>
public sealed record LotContext(IReadOnlyList<decimal> FutureNet, decimal AnnualDemand, decimal UnitCost);

/// <summary>Order exactly what is short. Least stock, most orders.</summary>
public sealed record LotForLot : LotPolicy
{
    public override string Code => "L4L";

    protected override decimal BaseQuantity(decimal net, LotContext context) => net;
}

/// <summary>Order a fixed quantity, several lots if one is not enough.</summary>
public sealed record FixedOrderQuantity(decimal Quantity) : LotPolicy
{
    public override string Code => $"FOQ:{Quantity.ToString(System.Globalization.CultureInfo.InvariantCulture)}";

    protected override decimal BaseQuantity(decimal net, LotContext context) => Math.Ceiling(net / Quantity) * Quantity;

    public override void Validate()
    {
        base.Validate();
        if (Quantity <= 0)
        {
            throw new DomainException("Fixed order quantity must be positive.");
        }
    }
}

/// <summary>Cover this bucket and the next <c>Periods - 1</c> buckets with one order.</summary>
public sealed record PeriodOrderQuantity(int Periods) : LotPolicy
{
    public override string Code => $"POQ:{Periods}";

    protected override decimal BaseQuantity(decimal net, LotContext context) =>
        net + context.FutureNet.Take(Periods - 1).Sum();

    public override void Validate()
    {
        base.Validate();
        if (Periods < 1)
        {
            throw new DomainException("Period order quantity needs at least one period.");
        }
    }
}

/// <summary>Wilson economic order quantity: sqrt(2DS / H), with H = unit cost x annual holding rate.</summary>
/// <param name="OrderCost">Pounds per order (setup or purchasing admin).</param>
/// <param name="HoldingRate">Annual carrying cost as a fraction of unit cost.</param>
public sealed record EconomicOrderQuantity(decimal OrderCost, decimal HoldingRate) : LotPolicy
{
    public override string Code =>
        $"EOQ:{OrderCost.ToString(System.Globalization.CultureInfo.InvariantCulture)}:{HoldingRate.ToString(System.Globalization.CultureInfo.InvariantCulture)}";

    public static decimal Wilson(decimal annualDemand, decimal orderCost, decimal unitCost, decimal holdingRate)
    {
        var holding = unitCost * holdingRate;
        if (annualDemand <= 0 || holding <= 0)
        {
            return 0;
        }

        return Math.Round((decimal)Math.Sqrt((double)(2 * annualDemand * orderCost / holding)), 0, MidpointRounding.AwayFromZero);
    }

    protected override decimal BaseQuantity(decimal net, LotContext context) =>
        Wilson(context.AnnualDemand, OrderCost, context.UnitCost, HoldingRate);

    public override void Validate()
    {
        base.Validate();
        if (OrderCost < 0 || HoldingRate <= 0)
        {
            throw new DomainException("EOQ needs a non-negative order cost and a positive holding rate.");
        }
    }
}
