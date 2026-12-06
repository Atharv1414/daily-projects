using System.Diagnostics;
using System.Threading.Channels;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using MobileRating.Application.Services;
using MobileRating.Domain;

namespace MobileRating.Application.Pipeline;

/// <summary>Totals for one pipeline run.</summary>
public sealed record PipelineReport(long Rows, int ParseErrors, IngestResult Result, TimeSpan Elapsed, int Batches)
{
    public double RowsPerSecond => Elapsed.TotalSeconds > 0 ? Rows / Elapsed.TotalSeconds : 0;
}

/// <summary>
/// Reader → partitioner → N rating workers, joined by bounded <see cref="Channel{T}"/>s.
/// Subscribers are hashed to a fixed worker (stable FNV-1a), so each subscriber's records keep their arrival order
/// while different subscribers are rated in parallel. A full channel blocks the reader: memory stays bounded however
/// large the file is.
/// </summary>
public sealed partial class IngestionPipeline(RatingService rating, IOptions<RatingOptions> options, ILogger<IngestionPipeline> logger)
{
    private readonly RatingOptions _options = options.Value;

    public async Task<PipelineReport> RunAsync(IAsyncEnumerable<ParsedRow> rows, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(rows);
        var stopwatch = Stopwatch.StartNew();
        var channels = Enumerable.Range(0, _options.Workers)
            .Select(_ => Channel.CreateBounded<UsageEvent>(new BoundedChannelOptions(_options.ChannelCapacity)
            {
                SingleReader = true,
                SingleWriter = true,
                FullMode = BoundedChannelFullMode.Wait,
            }))
            .ToArray();

        var workers = channels.Select(ch => Task.Run(() => WorkerAsync(ch.Reader, ct), ct)).ToArray();

        long total = 0;
        var parseErrors = 0;
        var parseRejections = new List<Rejection>();
        try
        {
            await foreach (var row in rows.WithCancellation(ct))
            {
                total++;
                if (row.Event is null)
                {
                    parseErrors++;
                    parseRejections.Add(new Rejection("csv", $"line {row.Line}", [row.Error ?? "unparseable"]));
                    continue;
                }

                var partition = (int)(Fnv1a(row.Event.Msisdn) % (uint)channels.Length);
                await channels[partition].Writer.WriteAsync(row.Event, ct);
            }
        }
        finally
        {
            foreach (var ch in channels)
            {
                ch.Writer.TryComplete();
            }
        }

        var results = await Task.WhenAll(workers);
        var merged = results.Aggregate(new IngestResult(0, 0, 0, 0, parseRejections), (acc, r) => acc.Merge(r.Result));
        stopwatch.Stop();
        var report = new PipelineReport(total, parseErrors, merged, stopwatch.Elapsed, results.Sum(r => r.Batches));
        LogFinished(logger, total, merged.Accepted, merged.Duplicates, merged.Rejected.Count, merged.Rerates, report.RowsPerSecond);
        return report;
    }

    private async Task<(IngestResult Result, int Batches)> WorkerAsync(ChannelReader<UsageEvent> reader, CancellationToken ct)
    {
        var result = IngestResult.Empty;
        var batches = 0;
        var batch = new List<UsageEvent>(_options.BatchSize);
        while (await reader.WaitToReadAsync(ct))
        {
            while (batch.Count < _options.BatchSize && reader.TryRead(out var e))
            {
                batch.Add(e);
            }

            if (batch.Count >= _options.BatchSize || !reader.TryPeek(out _))
            {
                result = result.Merge(await rating.IngestAsync(batch, ct));
                batches++;
                batch = new List<UsageEvent>(_options.BatchSize);
            }
        }

        if (batch.Count > 0)
        {
            result = result.Merge(await rating.IngestAsync(batch, ct));
            batches++;
        }

        return (result, batches);
    }

    internal static uint Fnv1a(string value)
    {
        var hash = 2166136261u;
        foreach (var c in value)
        {
            hash = (hash ^ c) * 16777619u;
        }

        return hash;
    }

    [LoggerMessage(Level = LogLevel.Information,
        Message = "Pipeline finished: {Rows} rows, {Accepted} accepted, {Duplicates} duplicates, {Rejected} rejected, {Rerates} re-rates ({Rate:F0} rows/s)")]
    private static partial void LogFinished(ILogger logger, long rows, int accepted, int duplicates, int rejected, int rerates, double rate);
}
