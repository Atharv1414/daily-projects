using Microsoft.AspNetCore.Diagnostics;
using Microsoft.AspNetCore.Mvc;
using WardWatch.Application;
using WardWatch.Domain;

namespace WardWatch.Api;

/// <summary>Maps expected failures to RFC 9457 problem details; anything else stays a plain 500.</summary>
public sealed class ErrorHandler(IProblemDetailsService problems) : IExceptionHandler
{
    public async ValueTask<bool> TryHandleAsync(HttpContext httpContext, Exception exception, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(httpContext);
        int? status = exception switch
        {
            DomainException { Kind: DomainErrorKind.NotFound } => StatusCodes.Status404NotFound,
            DomainException { Kind: DomainErrorKind.Conflict } => StatusCodes.Status409Conflict,
            DomainException { Kind: DomainErrorKind.Forbidden } => StatusCodes.Status403Forbidden,
            DomainException { Kind: DomainErrorKind.Invalid } => StatusCodes.Status422UnprocessableEntity,
            OverloadedException => StatusCodes.Status503ServiceUnavailable,
            ValidationException or FormatException => StatusCodes.Status422UnprocessableEntity,
            BadHttpRequestException e => e.StatusCode,
            _ => null,
        };
        if (status is null)
        {
            return false;
        }

        if (exception is OverloadedException)
        {
            httpContext.Response.Headers.RetryAfter = "1";
        }

        var details = exception is ValidationException v
            ? new ProblemDetails { Status = status, Detail = v.Message, Extensions = { ["errors"] = v.Errors } }
            : new ProblemDetails { Status = status, Detail = exception.Message };
        httpContext.Response.StatusCode = status.Value;
        return await problems.TryWriteAsync(new ProblemDetailsContext { HttpContext = httpContext, ProblemDetails = details });
    }
}
