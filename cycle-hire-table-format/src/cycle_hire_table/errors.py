"""Exceptions raised by the table format."""


class TableError(Exception):
    """Base class for every error raised by this package."""


class TableNotFoundError(TableError):
    """No table metadata exists at the given location."""


class TableExistsError(TableError):
    """A table already exists where one was about to be created."""


class SchemaError(TableError):
    """Data or a schema change does not fit the table schema."""


class CommitConflictError(TableError):
    """A concurrent commit changed data this operation depends on.

    Raised instead of silently overwriting another writer's work. The caller can
    re-plan the operation against the new table state and try again.
    """


class CommitRetriesExhaustedError(TableError):
    """The commit kept losing the race for the next metadata version."""


class SnapshotNotFoundError(TableError):
    """The requested snapshot id or point in time is not in the table history."""
