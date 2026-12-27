namespace Gatehouse.Storage;

/// <summary>The request can never work as written.</summary>
public sealed class InvalidRequestException(string message) : Exception(message);

/// <summary>The request was fine but the data is not in the state it expected.</summary>
public sealed class ConflictException(string message) : Exception(message);
