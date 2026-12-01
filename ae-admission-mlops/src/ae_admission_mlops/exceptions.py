"""Custom exceptions so callers can tell data problems from registry problems."""


class MlopsError(Exception):
    """Base class for every error raised by this package."""


class DataContractError(MlopsError):
    """The data broke the contract badly enough that training must not proceed."""


class RegistryError(MlopsError):
    """The model registry refused an operation (overwrite, unknown version, tampering)."""


class IntegrityError(RegistryError):
    """A stored model file no longer matches the checksum recorded when it was registered."""
