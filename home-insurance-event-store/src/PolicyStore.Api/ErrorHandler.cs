using Microsoft.AspNetCore.Diagnostics;
using Microsoft.AspNetCore.Mvc;
using PolicyStore.Application;
using PolicyStore.Application.Serialization;
using PolicyStore.Domain;
using PolicyStore.EventStore;

namespace PolicyStore.Api;

/// <summary>Turns expected failures into RFC 9457 problem details with a stable error code.</summary>
public sealed class ErrorHandler(IProblemDetailsService problems) : IExceptionHandler
{
    public async ValueTask<bool> TryHandleAsync(HttpContext httpContext, Exception exception, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(httpContext);
        (int Status, string Code)? mapped = exception switch
        {
            PolicyNotFoundException => (StatusCodes.Status404NotFound, "not-found"),
            KeyNotFoundException => (StatusCodes.Status404NotFound, "not-found"),
            ConcurrencyException => (StatusCodes.Status409Conflict, "version-conflict"),
            PolicyRuleException e => (StatusCodes.Status422UnprocessableEntity, e.Code),
            IdempotencyKeyReusedException => (StatusCodes.Status422UnprocessableEntity, "idempotency-key-reused"),
            InputValidationException => (StatusCodes.Status400BadRequest, "invalid-input"),
            UnknownEventException => (StatusCodes.Status500InternalServerError, "unknown-event"),
            BadHttpRequestException e => (e.StatusCode, "bad-request"),
            _ => null,
        };
        if (mapped is null)
        {
            return false;
        }

        var (status, code) = mapped.Value;
        ProblemDetails details = exception is InputValidationException v
            ? new HttpValidationProblemDetails(v.Errors.ToDictionary(kv => kv.Key, kv => kv.Value)) { Status = status, Detail = v.Message }
            : new ProblemDetails { Status = status, Detail = exception.Message };
        details.Extensions["code"] = code;
        if (exception is ConcurrencyException c)
        {
            details.Extensions["currentVersion"] = c.Actual;
        }

        httpContext.Response.StatusCode = status;
        return await problems.TryWriteAsync(new ProblemDetailsContext { HttpContext = httpContext, ProblemDetails = details });
    }
}
