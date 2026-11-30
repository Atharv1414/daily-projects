using System.Globalization;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace PolicyStore.Domain;

/// <summary>An amount of sterling held as whole pence, so premiums never pick up floating-point drift.</summary>
[JsonConverter(typeof(MoneyJsonConverter))]
public readonly record struct Money(long Pence) : IComparable<Money>
{
    public static Money Zero => new(0);

    public static Money FromPounds(decimal pounds) =>
        new((long)Math.Round(pounds * 100m, 0, MidpointRounding.AwayFromZero));

    public decimal Pounds => Pence / 100m;

    public bool IsNegative => Pence < 0;

    public static Money operator +(Money a, Money b) => new(checked(a.Pence + b.Pence));

    public static Money operator -(Money a, Money b) => new(checked(a.Pence - b.Pence));

    public static Money operator -(Money a) => new(-a.Pence);

    public static bool operator <(Money a, Money b) => a.Pence < b.Pence;

    public static bool operator >(Money a, Money b) => a.Pence > b.Pence;

    public static bool operator <=(Money a, Money b) => a.Pence <= b.Pence;

    public static bool operator >=(Money a, Money b) => a.Pence >= b.Pence;

    /// <summary>Multiplies by a factor and rounds half away from zero to the nearest penny.</summary>
    public Money Times(decimal factor) =>
        new((long)Math.Round(Pence * factor, 0, MidpointRounding.AwayFromZero));

    public static Money Max(Money a, Money b) => a >= b ? a : b;

    public static Money Min(Money a, Money b) => a <= b ? a : b;

    public Money Abs() => new(Math.Abs(Pence));

    public int CompareTo(Money other) => Pence.CompareTo(other.Pence);

    /// <summary>Formats as "£1,234.50" without depending on installed cultures (the API runs in invariant mode).</summary>
    public override string ToString() =>
        (Pence < 0 ? "-£" : "£") + Math.Abs(Pounds).ToString("#,##0.00", CultureInfo.InvariantCulture);
}

/// <summary>Serialises money as a whole number of pence, which round-trips exactly.</summary>
public sealed class MoneyJsonConverter : JsonConverter<Money>
{
    public override Money Read(ref Utf8JsonReader reader, Type typeToConvert, JsonSerializerOptions options) => new(reader.GetInt64());

    public override void Write(Utf8JsonWriter writer, Money value, JsonSerializerOptions options)
    {
        ArgumentNullException.ThrowIfNull(writer);
        writer.WriteNumberValue(value.Pence);
    }
}
