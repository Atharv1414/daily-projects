using Microsoft.Extensions.Options;
using Mrp.Application;

namespace Mrp.Api.Endpoints;

/// <summary>Offset paging with a server-side cap; the response says where the next page starts.</summary>
public sealed record Page<T>(IReadOnlyList<T> Items, int Offset, int Limit, int? NextOffset);

internal static class Paging
{
    public static (int Offset, int Limit) Clamp(int? offset, int? limit, IOptions<MrpOptions> options)
    {
        var max = options.Value.MaxPageSize;
        if (offset is < 0)
        {
            throw new ValidationException(new Dictionary<string, string[]> { ["offset"] = ["Must be zero or more."] });
        }

        if (limit is < 1)
        {
            throw new ValidationException(new Dictionary<string, string[]> { ["limit"] = ["Must be at least 1."] });
        }

        return (offset ?? 0, Math.Min(limit ?? 50, max));
    }

    /// <summary>Asks the store for one extra row to know whether another page exists.</summary>
    public static Page<T> Of<T>(IReadOnlyList<T> rowsPlusOne, int offset, int limit) =>
        rowsPlusOne.Count > limit
            ? new Page<T>([.. rowsPlusOne.Take(limit)], offset, limit, offset + limit)
            : new Page<T>(rowsPlusOne, offset, limit, null);
}
