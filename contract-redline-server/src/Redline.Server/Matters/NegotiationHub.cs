using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.SignalR;
using Redline.Core.Crdt;
using Redline.Server.Endpoints;

namespace Redline.Server.Matters;

/// <summary>Live editing. A client joins with what it has, gets what it missed, then trades operations.</summary>
[Authorize]
public sealed class NegotiationHub(MatterService matters) : Hub
{
    public const string OpsMessage = "ops";

    public async Task<JoinResult> Join(string matterId, string device, Dictionary<int, long> seen)
    {
        // Subscribe only after the access check, then read again: an operation stored in between is
        // delivered twice at worst, and applying an operation twice does nothing.
        await matters.JoinAsync(matterId, User, device, new VersionVector(seen), Context.ConnectionAborted);
        await Groups.AddToGroupAsync(Context.ConnectionId, matterId, Context.ConnectionAborted);
        return await matters.JoinAsync(matterId, User, device, new VersionVector(seen), Context.ConnectionAborted);
    }

    public Task<SubmitResult> Submit(string matterId, IReadOnlyList<Op> ops) =>
        matters.SubmitAsync(matterId, User, ops, Context.ConnectionAborted, Context.ConnectionId);

    private string User => Context.User!.UserName();
}

/// <summary>Shows clients the service's own messages. Other exceptions stay hidden behind a generic one.</summary>
internal sealed class HubErrors : IHubFilter
{
    public async ValueTask<object?> InvokeMethodAsync(HubInvocationContext invocationContext, Func<HubInvocationContext, ValueTask<object?>> next)
    {
        try
        {
            return await next(invocationContext);
        }
        catch (RedlineException known)
        {
            throw new HubException(known.Message);
        }
    }
}
