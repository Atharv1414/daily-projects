using System.Text;

namespace Cgt.Application;

/// <summary>A small RFC 4180 reader: quoted fields, doubled quotes, commas and line breaks inside quotes.</summary>
public static class Csv
{
    public static IEnumerable<(int Line, string[] Fields)> Read(TextReader reader)
    {
        var fields = new List<string>();
        var field = new StringBuilder();
        var quoted = false;
        var line = 1;
        var started = 1;
        int next;
        while ((next = reader.Read()) >= 0)
        {
            var c = (char)next;
            if (quoted)
            {
                if (c == '"' && reader.Peek() == '"')
                {
                    field.Append((char)reader.Read());
                }
                else if (c == '"')
                {
                    quoted = false;
                }
                else
                {
                    line += c == '\n' ? 1 : 0;
                    field.Append(c);
                }

                continue;
            }

            switch (c)
            {
                case '"':
                    quoted = true;
                    break;
                case ',':
                    fields.Add(field.ToString());
                    field.Clear();
                    break;
                case '\r' or '\uFEFF':
                    break;
                case '\n':
                    line++;
                    fields.Add(field.ToString());
                    field.Clear();
                    if (fields is not [""])
                    {
                        yield return (started, [.. fields]);
                    }

                    fields.Clear();
                    started = line;
                    break;
                default:
                    field.Append(c);
                    break;
            }
        }

        if (quoted)
        {
            throw new ImportException([$"line {started}: a quoted field is never closed"]);
        }

        fields.Add(field.ToString());
        if (fields is not [""])
        {
            yield return (started, [.. fields]);
        }
    }
}
