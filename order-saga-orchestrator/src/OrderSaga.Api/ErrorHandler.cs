using Microsoft.AspNetCore.Diagnostics;
using Microsoft.AspNetCore.Mvc;
using OrderSaga.Application;

namespace OrderSaga.Api;

/// <summary>Maps expected failures to RFC 9457 problem details; anything else stays a plain 500.</summary>
public sealed class ErrorHandler(IProblemDetailsService problems) : IExceptionHandler
{
    public async ValueTask<bool> TryHandleAsync(HttpContext httpContext, Exception exception, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(httpContext);
        int? status = exception switch
        {
            OrderSagaException { Kind: ErrorKind.NotFound } => StatusCodes.Status404NotFound,
            OrderSagaException { Kind: ErrorKind.Conflict } => StatusCodes.Status409Conflict,
            OrderSagaException { Kind: ErrorKind.Invalid } => StatusCodes.Status422UnprocessableEntity,
            ValidationException => StatusCodes.Status422UnprocessableEntity,
            BadHttpRequestException e => e.StatusCode,
            _ => null,
        };
        if (status is null)
        {
            return false;
        }

        var details = exception is ValidationException v
            ? new ProblemDetails { Status = status, Detail = v.Message, Extensions = { ["errors"] = v.Errors } }
            : new ProblemDetails { Status = status, Detail = exception.Message };
        httpContext.Response.StatusCode = status.Value;
        return await problems.TryWriteAsync(new ProblemDetailsContext { HttpContext = httpContext, ProblemDetails = details });
    }
}
