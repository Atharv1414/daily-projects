using System.Globalization;
using System.Numerics;

namespace Cgt.Domain;

/// <summary>
/// An exact number of shares, held as a fraction in lowest terms.
/// A 3-for-1 consolidation of 100 shares leaves 33⅓, and matching a sale made before a split with a purchase
/// made after it divides by the ratio again. With decimals those thirds leave dust in the pool; with fractions
/// "sold everything" is exactly zero.
/// </summary>
public readonly struct Quantity : IEquatable<Quantity>, IComparable<Quantity>
{
    private readonly BigInteger numerator;
    private readonly BigInteger denominatorMinusOne; // so that default(Quantity) is a valid zero

    private Quantity(BigInteger numerator, BigInteger denominator)
    {
        if (denominator.Sign < 0)
        {
            numerator = -numerator;
            denominator = -denominator;
        }

        if (!denominator.IsOne)
        {
            var divisor = BigInteger.GreatestCommonDivisor(numerator, denominator);
            if (!divisor.IsOne)
            {
                numerator /= divisor;
                denominator /= divisor;
            }
        }

        this.numerator = numerator;
        denominatorMinusOne = denominator - BigInteger.One;
    }

    public static Quantity Zero => default;

    public static Quantity One => new(BigInteger.One, BigInteger.One);

    public bool IsZero => numerator.IsZero;

    public int Sign => numerator.Sign;

    private BigInteger Denominator => denominatorMinusOne + BigInteger.One;

    public static Quantity operator +(Quantity left, Quantity right) => left.denominatorMinusOne == right.denominatorMinusOne
        ? new(left.numerator + right.numerator, left.Denominator)
        : new((left.numerator * right.Denominator) + (right.numerator * left.Denominator), left.Denominator * right.Denominator);

    public static Quantity operator -(Quantity left, Quantity right) => left + new Quantity(-right.numerator, right.Denominator);

    public static Quantity operator *(Quantity left, Quantity right) =>
        new(left.numerator * right.numerator, left.Denominator * right.Denominator);

    public static Quantity operator /(Quantity left, Quantity right) => right.IsZero
        ? throw new DivideByZeroException()
        : new(left.numerator * right.Denominator, left.Denominator * right.numerator);

    public static bool operator ==(Quantity left, Quantity right) => left.Equals(right);

    public static bool operator !=(Quantity left, Quantity right) => !left.Equals(right);

    public static bool operator <(Quantity left, Quantity right) => left.CompareTo(right) < 0;

    public static bool operator >(Quantity left, Quantity right) => left.CompareTo(right) > 0;

    public static bool operator <=(Quantity left, Quantity right) => left.CompareTo(right) <= 0;

    public static bool operator >=(Quantity left, Quantity right) => left.CompareTo(right) >= 0;

    public static Quantity Add(Quantity left, Quantity right) => left + right;

    public static Quantity Subtract(Quantity left, Quantity right) => left - right;

    public static Quantity Multiply(Quantity left, Quantity right) => left * right;

    public static Quantity Divide(Quantity left, Quantity right) => left / right;

    public static Quantity Min(Quantity left, Quantity right) => left <= right ? left : right;

    public static Quantity From(int value) => new(value, BigInteger.One);

    public static Quantity From(decimal value)
    {
        Span<int> bits = stackalloc int[4];
        decimal.GetBits(value, bits);
        var scale = (bits[3] >> 16) & 0xFF;
        var magnitude = new BigInteger(decimal.Abs(value) * Power(scale));
        return new(value < 0 ? -magnitude : magnitude, BigInteger.Pow(10, scale));

        static decimal Power(int scale)
        {
            // decimal holds 28 digits, so scaling an already 28-digit number would overflow; share registers use at most 8.
            if (scale > 10)
            {
                throw new CgtException("A quantity can have at most 10 decimal places.");
            }

            var power = 1m;
            for (var i = 0; i < scale; i++)
            {
                power *= 10m;
            }

            return power;
        }
    }

    public static Quantity Ratio(int over, int under) => under <= 0 || over <= 0
        ? throw new CgtException("Both sides of a ratio must be positive.")
        : new(over, under);

    /// <summary>The part of an amount of money that belongs to <paramref name="part"/> out of <paramref name="whole"/>, to the nearest penny.</summary>
    public static decimal Apportion(decimal money, Quantity part, Quantity whole)
    {
        if (part == whole)
        {
            return money;
        }

        var share = part / whole;
        var pence = new BigInteger(money * 100m) * share.numerator;
        var quotient = BigInteger.DivRem(pence, share.Denominator, out var remainder);
        var twice = BigInteger.Abs(remainder) * 2;
        if (twice > share.Denominator || (twice == share.Denominator && !quotient.IsEven))
        {
            quotient += remainder.Sign;
        }

        return (decimal)quotient / 100m;
    }

    /// <summary>Price per share times this many shares, to the nearest penny.</summary>
    public decimal Times(decimal pricePerShare) =>
        decimal.Round((decimal)numerator * pricePerShare / (decimal)Denominator, 2, MidpointRounding.ToEven);

    /// <summary>The nearest decimal, for showing to people and for JSON. Never fed back into the sums.</summary>
    public decimal ToDecimal(int places = 6)
    {
        var scaled = BigInteger.DivRem(numerator * BigInteger.Pow(10, places), Denominator, out _);
        return (decimal)scaled / (decimal)BigInteger.Pow(10, places);
    }

    public BigInteger Floor() => BigInteger.DivRem(numerator, Denominator, out _);

    public bool Equals(Quantity other) => numerator == other.numerator && denominatorMinusOne == other.denominatorMinusOne;

    public override bool Equals(object? obj) => obj is Quantity other && Equals(other);

    public override int GetHashCode() => HashCode.Combine(numerator, denominatorMinusOne);

    public int CompareTo(Quantity other) => denominatorMinusOne == other.denominatorMinusOne
        ? numerator.CompareTo(other.numerator)
        : (numerator * other.Denominator).CompareTo(other.numerator * Denominator);

    public override string ToString() => ToDecimal(4).ToString("#,##0.####", CultureInfo.InvariantCulture);
}
