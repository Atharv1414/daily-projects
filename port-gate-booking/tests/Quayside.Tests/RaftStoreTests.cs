using Quayside.Raft;

namespace Quayside.Tests;

public class RaftStoreTests
{
    private static readonly LogEntry[] Three = [new(1, 1, [1]), new(2, 1, [2, 2]), new(3, 2, [])];

    private static void Same(IEnumerable<LogEntry> expected, IEnumerable<LogEntry> actual) =>
        Assert.Equal(expected.Select(Text), actual.Select(Text));

    private static string Text(LogEntry e) => $"{e.Index}/{e.Term}/{Convert.ToHexString(e.Data)}";

    [Fact]
    public void Load_NothingSaved_IsEmpty() => Assert.Equal(SavedState.Empty with { Entries = [] }, new RaftStore(new MemoryDisk()).Load() with { Entries = [] });

    [Fact]
    public void Load_AfterSave_GivesTheSameBack()
    {
        var disk = new MemoryDisk();
        new RaftStore(disk).Save(new HardState(2, 3), Three);
        SavedState saved = new RaftStore(disk).Load();
        Assert.Equal(new HardState(2, 3), saved.HardState);
        Same(Three, saved.Entries);
    }

    [Fact]
    public void Save_AnEarlierIndexAgain_ReplacesEverythingAfterIt()
    {
        var disk = new MemoryDisk();
        var store = new RaftStore(disk);
        store.Save(null, Three);
        store.Save(null, [new LogEntry(2, 3, [9])]);
        Same([Three[0], new LogEntry(2, 3, [9])], new RaftStore(disk).Load().Entries);
    }

    [Fact]
    public void Load_LastWriteCutAnywhere_KeepsEverythingBeforeIt()
    {
        var whole = new MemoryDisk();
        var store = new RaftStore(whole);
        store.Save(new HardState(1, 1), Three[..2]);
        int safe = whole.Files["log"].Length;
        store.Save(null, Three[2..]);
        byte[] bytes = whole.Files["log"];
        for (int length = safe; length < bytes.Length; length++)
        {
            var disk = new MemoryDisk { Files = { ["log"] = bytes[..length] } };
            Same(Three[..2], new RaftStore(disk).Load().Entries);
            Assert.Equal(safe, disk.Files["log"].Length); // The torn part must go, or the next write would follow it.
        }
    }

    [Fact]
    public void Load_DamageBeforeTheEnd_RefusesToStart()
    {
        var disk = new MemoryDisk();
        new RaftStore(disk).Save(new HardState(1, 1), Three);
        disk.Files["log"][10] ^= 0xFF;
        Assert.Throws<DamagedLogException>(() => new RaftStore(disk).Load());
    }

    [Fact]
    public void Load_DamagedSnapshot_RefusesToStart()
    {
        var disk = new MemoryDisk();
        new RaftStore(disk).SaveSnapshot(new Snapshot(2, 1, [1, 2, 3]), []);
        disk.Files["snapshot"][^1] ^= 1;
        Assert.Throws<DamagedLogException>(() => new RaftStore(disk).Load());
    }

    [Fact]
    public void SaveSnapshot_ShortensTheLogAndKeepsTheVote()
    {
        var disk = new MemoryDisk();
        var store = new RaftStore(disk);
        store.Save(new HardState(5, 2), Three);
        store.SaveSnapshot(new Snapshot(2, 1, [7]), Three[2..]);
        SavedState saved = new RaftStore(disk).Load();
        Assert.Equal(new HardState(5, 2), saved.HardState);
        Assert.Equal((2L, 1L), (saved.Snapshot!.Index, saved.Snapshot.Term));
        Same(Three[2..], saved.Entries);
    }

    [Theory]
    [InlineData(1, true)] // our own snapshot: entry 3 continues it
    [InlineData(9, false)] // a leader's snapshot that disagrees with our entry 2, so entry 3 is worthless
    public void Load_PowerCutBetweenSnapshotAndLog_KeepsOnlyEntriesThatContinueIt(long term, bool kept)
    {
        var before = new MemoryDisk();
        new RaftStore(before).Save(null, Three);
        var after = new MemoryDisk();
        new RaftStore(after).SaveSnapshot(new Snapshot(2, term, [7]), []);
        var disk = new MemoryDisk { Files = { ["log"] = before.Files["log"], ["snapshot"] = after.Files["snapshot"] } };
        Same(kept ? Three[2..] : [], new RaftStore(disk).Load().Entries);
    }

    [Fact]
    public void FolderDisk_SurvivesReopening()
    {
        string folder = Directory.CreateTempSubdirectory("quayside-test-").FullName;
        try
        {
            using (var disk = new FolderDisk(folder))
            {
                var store = new RaftStore(disk);
                store.Load();
                store.Save(new HardState(3, null), Three);
                store.SaveSnapshot(new Snapshot(1, 1, [4]), Three[1..]);
                store.Save(null, [new LogEntry(4, 3, [8])]);
            }

            using var again = new FolderDisk(folder);
            SavedState saved = new RaftStore(again).Load();
            Same([.. Three[1..], new LogEntry(4, 3, [8])], saved.Entries);
            Assert.Null(saved.HardState.VotedFor);
        }
        finally
        {
            Directory.Delete(folder, recursive: true);
        }
    }
}
