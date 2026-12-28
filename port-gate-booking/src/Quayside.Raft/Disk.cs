namespace Quayside.Raft;

/// <summary>
/// The few file operations the store needs. The simulator has its own version that loses
/// unsaved bytes in a crash, so the real recovery code is what gets tested.
/// </summary>
public interface IDisk
{
    byte[]? Read(string name);

    /// <summary>Adds bytes to the end of a file. They may be lost in a crash until <see cref="Flush"/> returns.</summary>
    void Append(string name, ReadOnlySpan<byte> bytes);

    void Flush(string name);

    /// <summary>Swaps in a whole new file. After a crash there is either the old one or the new one.</summary>
    void Replace(string name, ReadOnlySpan<byte> bytes);
}

/// <summary>Files in one folder.</summary>
public sealed class FolderDisk : IDisk, IDisposable
{
    private readonly string _folder;
    private readonly Dictionary<string, FileStream> _open = [];

    public FolderDisk(string folder)
    {
        _folder = folder;
        Directory.CreateDirectory(folder);
    }

    public byte[]? Read(string name)
    {
        Close(name);
        string path = Path.Combine(_folder, name);
        return File.Exists(path) ? File.ReadAllBytes(path) : null;
    }

    public void Append(string name, ReadOnlySpan<byte> bytes)
    {
        if (!_open.TryGetValue(name, out FileStream? stream))
        {
            stream = new FileStream(Path.Combine(_folder, name), FileMode.Append, FileAccess.Write, FileShare.Read);
            _open[name] = stream;
        }

        stream.Write(bytes);
    }

    public void Flush(string name)
    {
        if (_open.TryGetValue(name, out FileStream? stream))
        {
            stream.Flush(flushToDisk: true);
        }
    }

    public void Replace(string name, ReadOnlySpan<byte> bytes)
    {
        Close(name);
        string path = Path.Combine(_folder, name);
        string temporary = path + ".new";
        using (var stream = new FileStream(temporary, FileMode.Create, FileAccess.Write))
        {
            stream.Write(bytes);
            stream.Flush(flushToDisk: true);
        }

        File.Move(temporary, path, overwrite: true);
    }

    public void Dispose()
    {
        foreach (FileStream stream in _open.Values)
        {
            stream.Dispose();
        }

        _open.Clear();
    }

    private void Close(string name)
    {
        if (_open.Remove(name, out FileStream? stream))
        {
            stream.Dispose();
        }
    }
}
