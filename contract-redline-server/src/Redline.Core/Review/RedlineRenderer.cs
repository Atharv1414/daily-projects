using System.Net;
using System.Text;
using Redline.Core.Crdt;

namespace Redline.Core.Review;

/// <summary>Turns a redline into plain text marks or into self-contained HTML.</summary>
public static class RedlineRenderer
{
    /// <summary>[+inserted+], [-struck-] and [±contested±].</summary>
    public static string ToText(IEnumerable<Segment> segments)
    {
        ArgumentNullException.ThrowIfNull(segments);
        var text = new StringBuilder();
        foreach (var s in segments)
        {
            text.Append(s.State switch
            {
                TextState.Proposed => $"[+{s.Text}+]",
                TextState.Struck => $"[-{s.Text}-]",
                TextState.Contested => $"[±{s.Text}±]",
                _ => s.Text,
            });
        }

        return text.ToString();
    }

    public static string ToHtml(string title, IEnumerable<Segment> segments)
    {
        ArgumentNullException.ThrowIfNull(segments);
        var body = new StringBuilder();
        foreach (var s in segments)
        {
            var text = Encode(s.Text);
            body.Append(s.State switch
            {
                TextState.Proposed => $"<ins data-change=\"{s.ChangeId}\" title=\"Added by {Encode(s.ProposedBy!)}\">{text}</ins>",
                TextState.Struck => $"<del data-change=\"{s.ChangeId}\" title=\"Struck by {Encode(s.StruckBy!)}\">{text}</del>",
                TextState.Contested =>
                    $"<ins data-change=\"{s.ChangeId}\" title=\"Added by {Encode(s.ProposedBy!)}\">"
                    + $"<del title=\"Struck by {Encode(s.StruckBy!)}\">{text}</del></ins>",
                _ => text,
            });
        }

        return Page(title, body.ToString());
    }

    public static string ToHtml(string title, IEnumerable<DiffPart> parts)
    {
        ArgumentNullException.ThrowIfNull(parts);
        return Page(title, string.Concat(parts.Select(p => p.Kind switch
        {
            DiffKind.Added => $"<ins>{Encode(p.Text)}</ins>",
            DiffKind.Removed => $"<del>{Encode(p.Text)}</del>",
            _ => Encode(p.Text),
        })));
    }

    private static string Encode(string text) => WebUtility.HtmlEncode(text);

    private static string Page(string title, string body) =>
        $$"""
        <!doctype html>
        <html lang="en-GB">
        <head>
        <meta charset="utf-8">
        <title>{{Encode(title)}}</title>
        <style>
        body { max-width: 46rem; margin: 2rem auto; padding: 0 1rem; font: 1.05rem/1.6 Georgia, serif; color: #1b1f24; }
        article { white-space: pre-wrap; }
        ins { color: #0b5394; text-decoration: underline; text-decoration-thickness: 2px; }
        del { color: #a61c1c; }
        </style>
        </head>
        <body>
        <h1>{{Encode(title)}}</h1>
        <article>{{body}}</article>
        </body>
        </html>
        """;
}
