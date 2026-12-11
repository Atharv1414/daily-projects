using Microsoft.AspNetCore.Diagnostics;
using Microsoft.AspNetCore.Mvc;
using Timetabling.Application;
using Timetabling.Domain;

namespace Timetabling.Api;

/// <summary>Maps expected failures to RFC 9457 problem details; anything else stays a plain 500.</summary>
public sealed class ErrorHandler(IProblemDetailsService problems) : IExceptionHandler
{
    public async ValueTask<bool> TryHandleAsync(HttpContext httpContext, Exception exception, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(httpContext);
        int? status = exception switch
        {
            NotFoundException => StatusCodes.Status404NotFound,
            ConflictException => StatusCodes.Status409Conflict,
            BusyException => StatusCodes.Status503ServiceUnavailable,
            ValidationException or FormatException or ProblemException => StatusCodes.Status422UnprocessableEntity,
            BadHttpRequestException e => e.StatusCode,
            _ => null,
        };
        if (status is null)
        {
            return false;
        }

        var details = exception switch
        {
            ValidationException v => new ProblemDetails { Status = status, Detail = v.Message, Extensions = { ["errors"] = v.Errors } },
            ProblemException p => new ProblemDetails { Status = status, Detail = p.Message, Extensions = { ["errors"] = p.Errors } },
            _ => new ProblemDetails { Status = status, Detail = exception.Message },
        };
        httpContext.Response.StatusCode = status.Value;
        return await problems.TryWriteAsync(new ProblemDetailsContext { HttpContext = httpContext, ProblemDetails = details });
    }
}
