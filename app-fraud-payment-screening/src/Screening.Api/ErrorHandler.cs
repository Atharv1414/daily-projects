using Microsoft.AspNetCore.Diagnostics;
using Microsoft.AspNetCore.Mvc;
using Screening.Application;

namespace Screening.Api;

/// <summary>Turns expected failures into RFC 9457 problem details. Anything else stays a plain 500.</summary>
public sealed class ErrorHandler(IProblemDetailsService problems) : IExceptionHandler
{
    public async ValueTask<bool> TryHandleAsync(HttpContext httpContext, Exception exception, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(httpContext);
        int? status = exception switch
        {
            NotFoundException => StatusCodes.Status404NotFound,
            ConflictException => StatusCodes.Status409Conflict,
            ControlViolationException => StatusCodes.Status403Forbidden,
            OverloadedException => StatusCodes.Status503ServiceUnavailable,
            ValidationException => StatusCodes.Status422UnprocessableEntity,
            BadHttpRequestException e => e.StatusCode,
            _ => null,
        };
        if (status is null)
        {
            return false;
        }

        ProblemDetails details = exception is ValidationException v
            ? new HttpValidationProblemDetails(v.Errors.ToDictionary(kv => kv.Key, kv => kv.Value)) { Status = status, Detail = v.Message }
            : new ProblemDetails { Status = status, Detail = exception.Message };
        if (exception is OverloadedException)
        {
            httpContext.Response.Headers.RetryAfter = "1";
        }

        httpContext.Response.StatusCode = status.Value;
        return await problems.TryWriteAsync(new ProblemDetailsContext { HttpContext = httpContext, ProblemDetails = details });
    }
}
