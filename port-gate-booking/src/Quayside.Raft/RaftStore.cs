using System.Buffers.Binary;
using System.IO.Hashing;

namespace Quayside.Raft;

/// <summary>What a server finds on its disk when it starts.</summary>
public sealed record SavedState(HardState HardState, Snapshot? Snapshot, IReadOnlyList<LogEntry> Entries)
{
    public static readonly SavedState Empty = new(HardState.Initial, null, []);
}

/// <summary>The file is damaged in a way that a crash cannot explain.</summary>
public sealed class DamagedLogException(string message) : Exception(message);

/// <summary>
/// Votes and entries in one append-only file, with the snapshot in another. Each record is
/// length, checksum, type, body. Writing entry 7 again means "7 and everything after it are replaced".
/// </summary>
public sealed class RaftStore(IDisk disk)
{
    private const string LogFile = "log";
    private const string SnapshotFile = "snapshot";
    private const byte HardStateRecord = 1;
    private const byte EntryRecord = 2;
    private const int HeaderSize = 8;

    private HardState _hard = HardState.Initial;

    public SavedState Load()
    {
        Snapshot? snapshot = LoadSnapshot();
        byte[] bytes = disk.Read(LogFile) ?? [];
        var entries = new List<LogEntry>();
        int position = 0;
        while (NextRecord(bytes, position) is { } length)
        {
            ReadRecord(bytes.AsSpan(position + HeaderSize, length), entries);
            position += HeaderSize + length;
        }

        if (position < bytes.Length)
        {
            // The last write was cut short. Nobody was told about it, so it can go.
            disk.Replace(LogFile, bytes.AsSpan(0, position));
        }

        return new SavedState(_hard, snapshot, AfterSnapshot(snapshot, entries));
    }

    /// <summary>Saves everything in one flush. When this returns, a crash cannot undo it.</summary>
    public void Save(HardState? hardState, IReadOnlyList<LogEntry> entries)
    {
        ArgumentNullException.ThrowIfNull(entries);
        if (hardState is null && entries.Count == 0)
        {
            return;
        }

        disk.Append(LogFile, Encode(hardState, entries));
        disk.Flush(LogFile);
    }

    /// <summary>
    /// Saves a snapshot, then shortens the log. A crash in between leaves a log that starts too
    /// early, which <see cref="Load"/> handles.
    /// </summary>
    public void SaveSnapshot(Snapshot snapshot, IReadOnlyList<LogEntry> remaining)
    {
        ArgumentNullException.ThrowIfNull(snapshot);
        ArgumentNullException.ThrowIfNull(remaining);
        byte[] body = new byte[16 + snapshot.State.Length];
        BinaryPrimitives.WriteInt64LittleEndian(body, snapshot.Index);
        BinaryPrimitives.WriteInt64LittleEndian(body.AsSpan(8), snapshot.Term);
        snapshot.State.CopyTo(body, 16);
        byte[] file = new byte[4 + body.Length];
        BinaryPrimitives.WriteUInt32LittleEndian(file, Crc32.HashToUInt32(body));
        body.CopyTo(file, 4);
        disk.Replace(SnapshotFile, file);
        disk.Replace(LogFile, Encode(_hard, remaining));
    }

    private Snapshot? LoadSnapshot()
    {
        byte[]? file = disk.Read(SnapshotFile);
        if (file is null)
        {
            return null;
        }

        // Snapshots are swapped in whole, so a crash cannot leave half of one.
        if (file.Length < 20 || BinaryPrimitives.ReadUInt32LittleEndian(file) != Crc32.HashToUInt32(file.AsSpan(4)))
        {
            throw new DamagedLogException("The snapshot does not match its checksum.");
        }

        return new Snapshot(
            BinaryPrimitives.ReadInt64LittleEndian(file.AsSpan(4)),
            BinaryPrimitives.ReadInt64LittleEndian(file.AsSpan(12)),
            file[20..]);
    }

    private static List<LogEntry> AfterSnapshot(Snapshot? snapshot, List<LogEntry> entries)
    {
        if (snapshot is null || entries.Count == 0)
        {
            return entries;
        }

        LogEntry? same = entries.Find(e => e.Index == snapshot.Index);
        bool continues = same?.Term == snapshot.Term || entries[0].Index == snapshot.Index + 1;
        return continues ? entries.FindAll(e => e.Index > snapshot.Index) : [];
    }

    /// <summary>The length of the record at this position, or null at the end of the good part.</summary>
    private static int? NextRecord(byte[] bytes, int position)
    {
        int left = bytes.Length - position - HeaderSize;
        if (left < 1)
        {
            return null;
        }

        int length = BinaryPrimitives.ReadInt32LittleEndian(bytes.AsSpan(position));
        if (length < 1 || length > left)
        {
            return null;
        }

        uint expected = BinaryPrimitives.ReadUInt32LittleEndian(bytes.AsSpan(position + 4));
        if (Crc32.HashToUInt32(bytes.AsSpan(position + HeaderSize, length)) == expected)
        {
            return length;
        }

        if (length == left)
        {
            return null;
        }

        // A bad record with more after it is a failing disk. This server may have voted or confirmed
        // entries it no longer remembers, so it must not rejoin as if nothing had happened.
        throw new DamagedLogException($"The log is damaged at byte {position}, before its end.");
    }

    private void ReadRecord(ReadOnlySpan<byte> body, List<LogEntry> entries)
    {
        long first = BinaryPrimitives.ReadInt64LittleEndian(body[1..]);
        long second = BinaryPrimitives.ReadInt64LittleEndian(body[9..]);
        if (body[0] == HardStateRecord)
        {
            _hard = new HardState(first, second < 0 ? null : (int)second);
            return;
        }

        int replaced = entries.FindLastIndex(e => e.Index < first) + 1;
        entries.RemoveRange(replaced, entries.Count - replaced);
        entries.Add(new LogEntry(first, second, body[17..].ToArray()));
    }

    private byte[] Encode(HardState? hardState, IReadOnlyList<LogEntry> entries)
    {
        using var buffer = new MemoryStream();
        if (hardState is not null)
        {
            _hard = hardState;
            Write(buffer, HardStateRecord, hardState.Term, hardState.VotedFor ?? -1, []);
        }

        foreach (LogEntry entry in entries)
        {
            Write(buffer, EntryRecord, entry.Index, entry.Term, entry.Data);
        }

        return buffer.ToArray();
    }

    private static void Write(MemoryStream buffer, byte type, long first, long second, byte[] data)
    {
        byte[] record = new byte[HeaderSize + 17 + data.Length];
        Span<byte> body = record.AsSpan(HeaderSize);
        body[0] = type;
        BinaryPrimitives.WriteInt64LittleEndian(body[1..], first);
        BinaryPrimitives.WriteInt64LittleEndian(body[9..], second);
        data.CopyTo(body[17..]);
        BinaryPrimitives.WriteInt32LittleEndian(record, body.Length);
        BinaryPrimitives.WriteUInt32LittleEndian(record.AsSpan(4), Crc32.HashToUInt32(body));
        buffer.Write(record);
    }
}
