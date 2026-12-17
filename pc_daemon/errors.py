"""Kinds of refusals a service can report; the API translates each kind, not each service."""


class ServiceError(Exception):
    """An operation was refused; the message is safe to show to the user."""


class NotFoundError(ServiceError):
    """The requested thing does not exist."""


class ConflictError(ServiceError):
    """The operation does not fit the current state or collides with other data."""


class RuleError(ServiceError):
    """The operation would break a rule."""
