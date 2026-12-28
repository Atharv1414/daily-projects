using Quayside.Raft;

namespace Quayside.Simulation;

/// <summary>Thrown when the power goes in the middle of a write.</summary>
internal sealed class PowerCutException : Exception;

/// <summary>A disk that forgets what was not flushed, and can tear the last write.</summary>
internal sealed class SimulatedDisk(Random random) : IDisk
{
    private readonly Dictionary<string, List<byte>> _saved = [];
    private readonly Dictionary<string, List<byte>> _unsaved = [];

    /// <summary>When set, the next write is interrupted.</summary>
    public bool FailNextWrite { get; set; }

    public byte[]? Read(string name) => _saved.TryGetValue(name, out List<byte>? bytes) ? [.. bytes] : null;

    public void Append(string name, ReadOnlySpan<byte> bytes)
    {
        if (!_unsaved.TryGetValue(name, out List<byte>? pending))
        {
            _unsaved[name] = pending = [];
        }

        pending.AddRange(bytes);
    }

    public void Flush(string name)
    {
        MaybeCut();
        if (_unsaved.Remove(name, out List<byte>? pending))
        {
            File(name).AddRange(pending);
        }
    }

    public void Replace(string name, ReadOnlySpan<byte> bytes)
    {
        MaybeCut();
        _unsaved.Remove(name);
        _saved[name] = [.. bytes];
    }

    /// <summary>What survives: everything flushed, plus some first part of what was not.</summary>
    public void LosePower()
    {
        FailNextWrite = false;
        foreach ((string name, List<byte> pending) in _unsaved)
        {
            File(name).AddRange(pending.Take(random.Next(pending.Count + 1)));
        }

        _unsaved.Clear();
    }

    private List<byte> File(string name)
    {
        if (!_saved.TryGetValue(name, out List<byte>? bytes))
        {
            _saved[name] = bytes = [];
        }

        return bytes;
    }

    private void MaybeCut()
    {
        if (FailNextWrite)
        {
            throw new PowerCutException();
        }
    }
}
