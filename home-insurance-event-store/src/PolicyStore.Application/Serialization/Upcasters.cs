using System.Text.Json.Nodes;
using PolicyStore.Domain;

namespace PolicyStore.Application.Serialization;

/// <summary>
/// v1 quotes (the 2025 launch) stored a single gross premium in pounds and no rate version. v2 stores net,
/// IPT and gross in pence plus the rating steps. Net and IPT are recovered by backing IPT out of the gross.
/// </summary>
public sealed class QuoteIssuedV1ToV2 : IEventUpcaster
{
    public string EventType => "quote-issued";

    public int FromVersion => 1;

    public JsonObject Upcast(JsonObject payload)
    {
        ArgumentNullException.ThrowIfNull(payload);
        var pounds = payload["premiumPounds"]!.GetValue<decimal>();
        var gross = Money.FromPounds(pounds);
        var net = new Money((long)Math.Round(gross.Pence / (1 + RateTable.IptRate), MidpointRounding.AwayFromZero));
        payload.Remove("premiumPounds");
        payload["premium"] = new JsonObject
        {
            ["net"] = net.Pence,
            ["ipt"] = (gross - net).Pence,
            ["gross"] = gross.Pence,
            ["steps"] = new JsonArray(),
        };
        payload["rateVersion"] = "HOME-2025.1";
        return payload;
    }
}

/// <summary>v1 claims had no peril; they are read as <see cref="Peril.Unspecified"/> rather than guessed.</summary>
public sealed class ClaimNotifiedV1ToV2 : IEventUpcaster
{
    public string EventType => "claim-notified";

    public int FromVersion => 1;

    public JsonObject Upcast(JsonObject payload)
    {
        ArgumentNullException.ThrowIfNull(payload);
        payload["peril"] = nameof(Peril.Unspecified);
        return payload;
    }
}
