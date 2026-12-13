using System.Text.RegularExpressions;
using AdDecisioning.Application.Persistence;
using AdDecisioning.Domain;

namespace AdDecisioning.Application.Services;

/// <summary>Validates and stores line items, then swaps the serving book.</summary>
public sealed partial class LineItemService(AdStore store, EngineState state, TimeProvider clock)
{
    public IReadOnlyList<(LineItem Line, int Version)> List() =>
        state.Book.Select(l => (l, state.VersionOf(l.Id))).ToList();

    public (LineItem Line, int Version) Get(string id) =>
        state.Book.FirstOrDefault(l => l.Id == id) is { } line
            ? (line, state.VersionOf(id))
            : throw new NotFoundException($"Line item '{id}' does not exist.");

    public async Task<int> SaveAsync(LineItem line, int? expectedVersion, CancellationToken ct = default)
    {
        Validate(line);
        var version = await store.UpsertLineItemAsync(line, expectedVersion, clock.GetUtcNow(), ct);
        await state.ReloadAsync(ct);
        return version;
    }

    public async Task<int> SetActiveAsync(string id, bool active, int expectedVersion, CancellationToken ct = default)
    {
        var (line, _) = Get(id);
        return await SaveAsync(line with { Active = active }, expectedVersion, ct);
    }

    public static void Validate(LineItem line)
    {
        ArgumentNullException.ThrowIfNull(line);
        var errors = new List<string>();
        if (!IdPattern().IsMatch(line.Id ?? string.Empty))
        {
            errors.Add("id must be 3-64 lowercase letters, digits or hyphens.");
        }

        if (string.IsNullOrWhiteSpace(line.Advertiser) || line.Advertiser.Length > 120)
        {
            errors.Add("advertiser is required (max 120 characters).");
        }

        if (!Enum.IsDefined(line.Tier) || !Enum.IsDefined(line.Category))
        {
            errors.Add("tier or category is not recognised.");
        }

        if (line.CpmPence < 0 || line.CpmPence > 1_000_000)
        {
            errors.Add("cpmPence must be between 0 and 1,000,000 (£10,000 CPM).");
        }

        if (line.ImpressionGoal < 0)
        {
            errors.Add("impressionGoal cannot be negative.");
        }

        if (line.Tier == Tier.House && (line.ImpressionGoal != 0 || line.CpmPence != 0))
        {
            errors.Add("house lines are unpriced and uncapped: cpmPence and impressionGoal must be 0.");
        }

        if (line.Tier is Tier.Sponsorship or Tier.Guaranteed or Tier.Standard && line.ImpressionGoal == 0)
        {
            errors.Add("paid lines need an impression goal or cap.");
        }

        if (line.FlightEnd <= line.FlightStart)
        {
            errors.Add("flightEnd must be after flightStart.");
        }

        if (line.Creatives is not { Count: > 0 })
        {
            errors.Add("at least one creative is required.");
        }
        else
        {
            if (line.Creatives.Any(c => !LengthFactor.IsAllowed(c.DurationSeconds)))
            {
                errors.Add($"creative lengths must be one of {string.Join(", ", LengthFactor.AllowedDurations.Order())} seconds.");
            }

            if (line.Creatives.Select(c => c.Id).Distinct(StringComparer.Ordinal).Count() != line.Creatives.Count)
            {
                errors.Add("creative ids must be unique within a line item.");
            }
        }

        if (line.Cap is { } cap && (cap.MaxImpressions <= 0 || cap.WindowMinutes is <= 0 or > 10_080))
        {
            errors.Add("frequency cap needs maxImpressions > 0 and a window of 1 minute to 7 days.");
        }

        var t = line.Targeting;
        if (t is null)
        {
            errors.Add("targeting is required (use {} for anyone).");
        }
        else if (t.StartHour is not null != t.EndHour is not null || t.StartHour is < 0 or > 23 || t.EndHour is < 0 or > 24)
        {
            errors.Add("daypart needs both startHour and endHour, in UK hours 0-24.");
        }

        if (errors.Count > 0)
        {
            throw new ValidationException("The line item is not valid.", errors);
        }
    }

    [GeneratedRegex("^[a-z0-9][a-z0-9-]{2,63}$")]
    private static partial Regex IdPattern();
}
