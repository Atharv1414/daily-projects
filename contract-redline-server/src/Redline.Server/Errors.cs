using Microsoft.AspNetCore.Diagnostics;
using Microsoft.AspNetCore.Mvc;
using Redline.Core.Review;

namespace Redline.Server;

public abstract class RedlineException(int status, string message) : Exception(message)
{
    public int Status { get; } = status;
}

public sealed class InvalidRequestException(string message) : RedlineException(StatusCodes.Status400BadRequest, message);

public sealed class AccessDeniedException(string message) : RedlineException(StatusCodes.Status403Forbidden, message);

public sealed class NotFoundException(string message) : RedlineException(StatusCodes.Status404NotFound, message);

public sealed class BusyException(string message) : RedlineException(StatusCodes.Status503ServiceUnavailable, message);

public sealed class RefusedException(Refusal refusal) : RedlineException(StatusFor(refusal.Reason), refusal.Message)
{
    private static int StatusFor(RefusalReason reason) => reason switch
    {
        RefusalReason.NotAllowed => StatusCodes.Status403Forbidden,
        RefusalReason.Malformed => StatusCodes.Status400BadRequest,
        _ => StatusCodes.Status409Conflict,
    };
}

/// <summary>Turns the service's own exceptions into problem details. Anything else stays a plain 500.</summary>
internal sealed class ErrorHandler(IProblemDetailsService problems) : IExceptionHandler
{
    public async ValueTask<bool> TryHandleAsync(HttpContext httpContext, Exception exception, CancellationToken cancellationToken)
    {
        var (status, detail) = exception switch
        {
            RedlineException known => (known.Status, known.Message),
            BadHttpRequestException bad => (bad.StatusCode, "The request could not be read."),
            _ => (0, string.Empty),
        };
        if (status == 0)
        {
            return false;
        }

        httpContext.Response.StatusCode = status;
        return await problems.TryWriteAsync(new ProblemDetailsContext
        {
            HttpContext = httpContext,
            ProblemDetails = new ProblemDetails { Status = status, Detail = detail },
        });
    }
}
