using Microsoft.Data.Sqlite;
using PolicyStore.EventStore;

namespace PolicyStore.Application.Queries;

public sealed record PolicySummaryRow(
    string PolicyId,
    string QuoteReference,
    string? PolicyNumber,
    string HolderName,
    string Postcode,
    string Status,
    int Term,
    string? Inception,
    string? Expiry,
    long AnnualGrossPence,
    int OpenClaims,
    long PaidClaimsPence,
    int Version);

public sealed record PagedResult<T>(IReadOnlyList<T> Items, int Page, int PageSize, int Total);

public sealed record PolicyFilter(string? Status = null, string? PostcodeArea = null, string? Search = null, int Page = 1, int PageSize = 25);

public sealed record WrittenPremiumRow(
    string Month,
    long NewBusinessPence,
    long RenewalPence,
    long AdjustmentPence,
    long CancellationPence,
    long NetPence,
    long IptPence,
    long CumulativeNetPence);

public sealed record ClaimsByPerilRow(string Peril, int Claims, int Open, int Settled, int Withdrawn, long PaidPence, long AveragePaidPence, long OutstandingReservePence);

public sealed record AreaPerformanceRow(string PostcodeArea, int LivePolicies, long WrittenPence, long PaidClaimsPence, decimal? LossRatio, int Rank);

/// <summary>Reads the projected tables. These lag the event log slightly; callers can wait on a position first.</summary>
public sealed class PolicyQueries(SqliteDatabase database)
{
    public async Task<PagedResult<PolicySummaryRow>> ListAsync(PolicyFilter filter, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(filter);
        var page = Math.Max(1, filter.Page);
        var size = Math.Clamp(filter.PageSize, 1, 200);
        const string Where = """
            WHERE ($status IS NULL OR status = $status)
              AND ($area IS NULL OR postcode_area = $area)
              AND ($q IS NULL OR holder_name LIKE '%' || $q || '%' OR policy_number = $q OR quote_reference = $q)
            """;
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        int total;
        await using (var count = Bind(connection.Command($"SELECT COUNT(*) FROM policy_summary {Where}"), filter))
        {
            total = Convert.ToInt32(await count.ExecuteScalarAsync(ct).ConfigureAwait(false), System.Globalization.CultureInfo.InvariantCulture);
        }

        await using var query = Bind(connection.Command(
            $"""
            SELECT stream_id, quote_reference, policy_number, holder_name, postcode, status, term, inception, expiry,
                   annual_gross_pence, open_claims, paid_claims_pence, version
            FROM policy_summary {Where}
            ORDER BY last_position DESC LIMIT $take OFFSET $skip
            """), filter).With("$take", size).With("$skip", (page - 1) * size);
        await using var reader = await query.ExecuteReaderAsync(ct).ConfigureAwait(false);
        var items = new List<PolicySummaryRow>();
        while (await reader.ReadAsync(ct).ConfigureAwait(false))
        {
            items.Add(new PolicySummaryRow(
                reader.GetString(0)["policy-".Length..], reader.GetString(1), reader.IsDBNull(2) ? null : reader.GetString(2),
                reader.GetString(3), reader.GetString(4), reader.GetString(5), reader.GetInt32(6),
                reader.IsDBNull(7) ? null : reader.GetString(7), reader.IsDBNull(8) ? null : reader.GetString(8),
                reader.GetInt64(9), reader.GetInt32(10), reader.GetInt64(11), reader.GetInt32(12)));
        }

        return new PagedResult<PolicySummaryRow>(items, page, size, total);
    }

    /// <summary>Gross written premium by accounting month, split by movement type, with a running total.</summary>
    public async Task<IReadOnlyList<WrittenPremiumRow>> WrittenPremiumAsync(CancellationToken ct = default)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var query = connection.Command(
            """
            WITH monthly AS (
                SELECT accounting_month AS month,
                       SUM(CASE WHEN kind = 'new-business' THEN gross_pence ELSE 0 END) AS new_business,
                       SUM(CASE WHEN kind = 'renewal' THEN gross_pence ELSE 0 END) AS renewal,
                       SUM(CASE WHEN kind = 'adjustment' THEN gross_pence ELSE 0 END) AS adjustment,
                       SUM(CASE WHEN kind = 'cancellation' THEN gross_pence ELSE 0 END) AS cancellation,
                       SUM(gross_pence) AS net,
                       SUM(ipt_pence) AS ipt
                FROM premium_transactions
                GROUP BY accounting_month
            )
            SELECT month, new_business, renewal, adjustment, cancellation, net, ipt,
                   SUM(net) OVER (ORDER BY month ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS cumulative
            FROM monthly ORDER BY month
            """);
        await using var reader = await query.ExecuteReaderAsync(ct).ConfigureAwait(false);
        var rows = new List<WrittenPremiumRow>();
        while (await reader.ReadAsync(ct).ConfigureAwait(false))
        {
            rows.Add(new WrittenPremiumRow(reader.GetString(0), reader.GetInt64(1), reader.GetInt64(2), reader.GetInt64(3),
                reader.GetInt64(4), reader.GetInt64(5), reader.GetInt64(6), reader.GetInt64(7)));
        }

        return rows;
    }

    public async Task<IReadOnlyList<ClaimsByPerilRow>> ClaimsByPerilAsync(CancellationToken ct = default)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var query = connection.Command(
            """
            SELECT peril, COUNT(*),
                   SUM(status = 'Open'), SUM(status = 'Settled'), SUM(status = 'Withdrawn'),
                   SUM(paid_pence),
                   COALESCE(CAST(ROUND(AVG(CASE WHEN status = 'Settled' THEN paid_pence END)) AS INTEGER), 0),
                   SUM(reserve_pence)
            FROM claims_register GROUP BY peril ORDER BY SUM(paid_pence) DESC
            """);
        await using var reader = await query.ExecuteReaderAsync(ct).ConfigureAwait(false);
        var rows = new List<ClaimsByPerilRow>();
        while (await reader.ReadAsync(ct).ConfigureAwait(false))
        {
            rows.Add(new ClaimsByPerilRow(reader.GetString(0), reader.GetInt32(1), reader.GetInt32(2), reader.GetInt32(3),
                reader.GetInt32(4), reader.GetInt64(5), reader.GetInt64(6), reader.GetInt64(7)));
        }

        return rows;
    }

    /// <summary>Written premium against paid claims by postcode area, ranked by loss ratio (worst first).</summary>
    public async Task<IReadOnlyList<AreaPerformanceRow>> AreaPerformanceAsync(int minimumPolicies = 1, CancellationToken ct = default)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var query = connection.Command(
            """
            WITH written AS (
                SELECT s.postcode_area, SUM(t.gross_pence) AS written_pence
                FROM premium_transactions t JOIN policy_summary s ON s.stream_id = t.stream_id
                GROUP BY s.postcode_area
            ), book AS (
                SELECT postcode_area, SUM(status = 'Live') AS live, SUM(paid_claims_pence) AS paid, COUNT(policy_number) AS bound
                FROM policy_summary GROUP BY postcode_area
            )
            SELECT b.postcode_area, b.live, COALESCE(w.written_pence, 0), b.paid,
                   CASE WHEN COALESCE(w.written_pence, 0) > 0 THEN ROUND(1.0 * b.paid / w.written_pence, 4) END AS loss_ratio,
                   RANK() OVER (ORDER BY CASE WHEN COALESCE(w.written_pence, 0) > 0 THEN 1.0 * b.paid / w.written_pence END DESC) AS rnk
            FROM book b LEFT JOIN written w ON w.postcode_area = b.postcode_area
            WHERE b.bound >= $min
            ORDER BY rnk, b.postcode_area
            """).With("$min", minimumPolicies);
        await using var reader = await query.ExecuteReaderAsync(ct).ConfigureAwait(false);
        var rows = new List<AreaPerformanceRow>();
        while (await reader.ReadAsync(ct).ConfigureAwait(false))
        {
            rows.Add(new AreaPerformanceRow(reader.GetString(0), reader.GetInt32(1), reader.GetInt64(2), reader.GetInt64(3),
                reader.IsDBNull(4) ? null : (decimal)reader.GetDouble(4), reader.GetInt32(5)));
        }

        return rows;
    }

    private static SqliteCommand Bind(SqliteCommand command, PolicyFilter filter) => command
        .With("$status", string.IsNullOrWhiteSpace(filter.Status) ? null : filter.Status)
        .With("$area", string.IsNullOrWhiteSpace(filter.PostcodeArea) ? null : filter.PostcodeArea.ToUpperInvariant())
        .With("$q", string.IsNullOrWhiteSpace(filter.Search) ? null : filter.Search.Trim());
}
