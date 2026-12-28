using Quayside.Raft;

namespace Quayside.Tests;

public class RaftNodeTests
{
    [Fact]
    public void Election_MajorityReachable_ElectsOneLeaderEverybodyFollows()
    {
        var net = new Net(3);
        net.Elect(1);
        net.Tick(1, 3);
        Assert.All(net.Nodes.Values, n => Assert.Equal(1, n.Leader));
        Assert.All(net.Nodes.Values, n => Assert.Equal(1, n.Term));
    }

    [Fact]
    public void Election_AloneInAThreeServerCluster_NeverRaisesItsTerm()
    {
        var net = new Net(3);
        net.CutOff.Add(1);
        net.Tick(1, 500);
        Assert.Equal(Role.TrialCandidate, net[1].Role);
        Assert.Equal(0, net[1].Term);
    }

    [Fact]
    public void Election_ServerReturnsAfterBeingCutOff_DoesNotDisturbTheLeader()
    {
        var net = new Net(3);
        net.Elect(1);
        net.CutOff.Add(3);
        net.Tick(3, 200);
        net.CutOff.Clear();
        net.Tick(3, 40); // It asks for votes, but the others still hear from server 1.
        net.Tick(1, 3);
        Assert.Equal(Role.Leader, net[1].Role);
        Assert.Equal(1, net[1].Term);
        Assert.Equal(1, net[3].Leader);
    }

    [Theory]
    [InlineData(new long[] { 1, 1 }, new long[] { 1, 1, 1 }, false)] // shorter
    [InlineData(new long[] { 1, 2 }, new long[] { 1, 1, 1 }, true)] // shorter but newer
    [InlineData(new long[] { 1, 1, 1 }, new long[] { 1, 2 }, false)] // longer but older
    [InlineData(new long[] { 1, 1 }, new long[] { 1, 1 }, true)]
    public void Vote_DependsOnWhoseLogIsNewer(long[] candidate, long[] voter, bool granted)
    {
        var node = new RaftNode(1, [1, 2, 3], new RaftOptions(), Net.Log(2, voter), new Random(1));
        node.Receive(2, new VoteRequest(3, candidate.Length, candidate[^1], Trial: false));
        VoteResponse answer = Assert.IsType<VoteResponse>(Assert.Single(node.TakeReady().Messages).Message);
        Assert.Equal(granted, answer.Granted);
    }

    [Fact]
    public void Vote_SecondCandidateInTheSameTerm_IsRefused()
    {
        var node = new RaftNode(1, [1, 2, 3], new RaftOptions(), SavedState.Empty, new Random(1));
        node.Receive(2, new VoteRequest(1, 0, 0, Trial: false));
        node.Receive(3, new VoteRequest(1, 0, 0, Trial: false));
        node.Receive(2, new VoteRequest(1, 0, 0, Trial: false));
        Ready ready = node.TakeReady();
        Assert.Equal(new HardState(1, 2), ready.HardState);
        Assert.Equal([true, false, true], ready.Messages.Select(m => ((VoteResponse)m.Message).Granted));
    }

    [Fact]
    public void Vote_AfterRestart_IsRemembered()
    {
        var saved = new SavedState(new HardState(4, 2), null, []);
        var node = new RaftNode(1, [1, 2, 3], new RaftOptions(), saved, new Random(1));
        node.Receive(3, new VoteRequest(4, 9, 3, Trial: false));
        Assert.False(((VoteResponse)node.TakeReady().Messages[0].Message).Granted);
    }

    [Fact]
    public void Propose_MajorityHasIt_IsAppliedEverywhereInOrder()
    {
        var net = new Net(3);
        net.Elect(1);
        net[1].Propose([10]);
        net[1].Propose([20]);
        net.Tick(1, 3);
        Assert.All(net.Applied.Values, log => Assert.Equal([[], [10], [20]], log.Select(e => e.Data)));
    }

    [Fact]
    public void Propose_WithoutAMajority_IsNeverConfirmed()
    {
        var net = new Net(3);
        net.Elect(1);
        net.CutOff.UnionWith([2, 3]);
        Assert.NotNull(net[1].Propose([10]));
        net.Tick(1, 5);
        Assert.DoesNotContain(net.Applied[1], e => e.Data.Length > 0);
    }

    [Fact]
    public void Propose_OnAFollower_IsRefused()
    {
        var net = new Net(3);
        net.Elect(1);
        Assert.Null(net[2].Propose([10]));
    }

    [Fact]
    public void Leader_CannotReachAMajority_StepsDown()
    {
        var net = new Net(3);
        net.Elect(1);
        net.CutOff.Add(1);
        net.Tick(1, 31);
        Assert.NotEqual(Role.Leader, net[1].Role);
    }

    [Fact]
    public void Follower_WithEntriesThatWereNeverConfirmed_HasThemReplaced()
    {
        var net = new Net(3);
        net.Elect(1);
        net.CutOff.Add(1);
        net[1].Propose([99]);
        net.Tick(3, 15); // Until server 3 has not heard from the leader for a while, it will not vote.
        net.Elect(2);
        net[2].Propose([7]);
        net.Run();
        net.CutOff.Clear();
        net.Tick(2, 6);
        Assert.DoesNotContain(net.Applied[1], e => e.Data is [99]);
        Assert.Contains(net.Applied[1], e => e.Data is [7]);
    }

    [Fact]
    public void Append_ArrivesLate_DoesNotShortenTheLog()
    {
        var node = new RaftNode(1, [1, 2, 3], new RaftOptions(), Net.Log(1, 1, 1, 1), new Random(1));
        node.Receive(2, new AppendRequest(1, 0, 0, [new LogEntry(1, 1, [1])], 0, 1));
        Assert.Equal(3, node.LastIndex);
    }

    [Fact]
    public void Append_GapInTheLog_IsRefusedWithAHint()
    {
        var node = new RaftNode(1, [1, 2, 3], new RaftOptions(), Net.Log(1, 1, 1), new Random(1));
        node.Receive(2, new AppendRequest(1, 8, 1, [], 8, 1));
        AppendResponse answer = Assert.IsType<AppendResponse>(node.TakeReady().Messages[0].Message);
        Assert.Equal((false, 3L), (answer.Success, answer.Index));
        Assert.Equal(0, node.Commit);
    }

    [Fact]
    public void Append_ConflictingTerm_SkipsTheWholeTerm()
    {
        var node = new RaftNode(1, [1, 2, 3], new RaftOptions(), Net.Log(3, 1, 3, 3, 3), new Random(1));
        node.Receive(2, new AppendRequest(4, 4, 2, [], 0, 1));
        Assert.Equal(2, Assert.IsType<AppendResponse>(node.TakeReady().Messages[0].Message).Index);
    }

    [Fact]
    public void Commit_OnlyCoversWhatTheMessageProved()
    {
        // The follower holds an old third entry that the leader has not vouched for.
        var node = new RaftNode(1, [1, 2, 3], new RaftOptions(), Net.Log(1, 1, 1, 1), new Random(1));
        node.Receive(2, new AppendRequest(2, 2, 1, [], 3, 1));
        Assert.Equal(2, node.Commit);
    }

    /// <summary>Figure 8 of the Raft paper: a majority holds an old entry, and it is still not safe.</summary>
    [Fact]
    public void Commit_OldTermOnAMajority_WaitsForAnEntryOfThisTerm()
    {
        var node = new RaftNode(1, [1, 2, 3, 4, 5], new RaftOptions { MaxEntriesPerMessage = 1 }, Net.Log(3, 1, 2), new Random(1));
        for (int i = 0; i < 40 && node.Role == Role.Follower; i++)
        {
            node.Tick();
        }

        node.Receive(2, new VoteResponse(4, true, Trial: true));
        node.Receive(3, new VoteResponse(4, true, Trial: true));
        node.Receive(2, new VoteResponse(4, true, Trial: false));
        node.Receive(3, new VoteResponse(4, true, Trial: false));
        Assert.Equal(Role.Leader, node.Role);
        node.Receive(2, new AppendResponse(4, true, 2, 0));
        node.Receive(3, new AppendResponse(4, true, 2, 0));
        Assert.Equal(0, node.Commit);
        node.Receive(2, new AppendResponse(4, true, 3, 0));
        node.Receive(3, new AppendResponse(4, true, 3, 0));
        Assert.Equal(3, node.Commit);
    }

    [Fact]
    public void Read_MajorityAnswers_IsConfirmed()
    {
        var net = new Net(3);
        net.Elect(1);
        Assert.True(net[1].RequestRead(5));
        Assert.Empty(net.Reads);
        net.Run();
        Assert.Equal([new ReadOutcome(5, true)], net.Reads);
    }

    [Fact]
    public void Read_LeaderIsCutOff_FailsInsteadOfAnsweringFromOldData()
    {
        var net = new Net(3);
        net.Elect(1);
        net.CutOff.Add(1);
        net[1].RequestRead(5);
        net.Tick(1, 31);
        Assert.Equal([new ReadOutcome(5, false)], net.Reads);
    }

    [Fact]
    public void Read_NewLeaderBeforeItsFirstCommit_IsRefused()
    {
        var node = new RaftNode(1, [1, 2, 3], new RaftOptions(), Net.Log(1, 1), new Random(1));
        node.Receive(2, new TakeOver(1));
        node.Receive(2, new VoteResponse(2, true, Trial: false));
        Assert.Equal(Role.Leader, node.Role);
        Assert.False(node.RequestRead(1));
    }

    [Fact]
    public void Transfer_FollowerIsUpToDate_TakesOverAtOnce()
    {
        var net = new Net(3);
        net.Elect(1);
        Assert.True(net[1].TransferTo(3));
        Assert.Null(net[1].Propose([1]));
        net.Run();
        Assert.Equal(Role.Leader, net[3].Role);
        Assert.Equal(Role.Follower, net[1].Role);
    }

    [Fact]
    public void Transfer_SuccessorIsDown_LeaderCarriesOn()
    {
        var net = new Net(3);
        net.Elect(1);
        net.CutOff.Add(3);
        net[1].TransferTo(3);
        net.Tick(1, 20);
        Assert.NotNull(net[1].Propose([1]));
    }

    [Fact]
    public void Snapshot_FollowerIsFarBehind_IsBroughtUpToDate()
    {
        var net = new Net(3);
        net.Elect(1);
        net.CutOff.Add(3);
        for (byte i = 0; i < 20; i++)
        {
            net[1].Propose([i]);
        }

        net.Run();
        net[1].Compact(new Snapshot(net[1].Commit, 1, [42]));
        net.CutOff.Clear();
        net.Tick(1, 6);
        Assert.Equal(net[1].Commit, net[3].Commit);
        Assert.Equal(net[1].SnapshotIndex, net[3].SnapshotIndex);
        net[1].Propose([77]);
        net.Tick(1, 4);
        Assert.Contains(net.Applied[3], e => e.Data is [77]);
    }

    [Fact]
    public void Snapshot_PastTheAppliedEntries_IsRefused()
    {
        var net = new Net(3);
        net.Elect(1);
        Assert.Throws<InvalidOperationException>(() => net[1].Compact(new Snapshot(50, 1, [])));
    }

    [Fact]
    public void SingleServer_ConfirmsOnItsOwn()
    {
        var net = new Net(1);
        net.Elect(1);
        net[1].Propose([5]);
        net[1].RequestRead(1);
        net.Run();
        Assert.Contains(net.Applied[1], e => e.Data is [5]);
        Assert.True(net.Reads.Single().Confirmed);
    }

    [Fact]
    public void Message_FromAStranger_IsIgnored()
    {
        var node = new RaftNode(1, [1, 2, 3], new RaftOptions(), SavedState.Empty, new Random(1));
        node.Receive(9, new AppendRequest(50, 0, 0, [], 0, 1));
        Assert.Equal(0, node.Term);
    }
}
