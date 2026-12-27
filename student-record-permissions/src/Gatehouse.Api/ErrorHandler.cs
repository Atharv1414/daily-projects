using Gatehouse.Core.Evaluation;
using Gatehouse.Core.Schemas;
using Gatehouse.Storage;
using Microsoft.AspNetCore.Diagnostics;
using Microsoft.AspNetCore.Mvc;

namespace Gatehouse.Api;

/// <summary>Turns known problems into problem+json. Anything unknown stays a plain 500 with no detail.</summary>
public sealed class ErrorHandler(IProblemDetailsService problems) : IExceptionHandler
{
    public async ValueTask<bool> TryHandleAsync(HttpContext httpContext, Exception exception, CancellationToken cancellationToken)
    {
        var (status, title) = exception switch
        {
            BadHttpRequestException => (StatusCodes.Status400BadRequest, "The request could not be read"),
            InvalidRequestException or UnknownPermissionException => (StatusCodes.Status400BadRequest, "Invalid request"),
            SchemaException => (StatusCodes.Status422UnprocessableEntity, "The rules have mistakes"),
            ConflictException => (StatusCodes.Status409Conflict, "Conflict"),
            EvaluationLimitException => (StatusCodes.Status422UnprocessableEntity, "Too much work"),
            _ => (0, ""),
        };
        if (status == 0)
        {
            return false;
        }

        httpContext.Response.StatusCode = status;
        return await problems.TryWriteAsync(new ProblemDetailsContext
        {
            HttpContext = httpContext,
            ProblemDetails = new ProblemDetails { Status = status, Title = title, Detail = exception.Message },
        });
    }
}
