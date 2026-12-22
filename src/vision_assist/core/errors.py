"""Errors that end a command with a one-line message and a documented exit code."""


class VisionAssistError(Exception):
    exit_code: int


class UserError(VisionAssistError):
    """The command cannot run as asked."""

    exit_code = 2


class BackendError(VisionAssistError):
    """A paid AI backend failed or refused the request."""

    exit_code = 3


class MediaError(VisionAssistError):
    """A file could not be read, decoded, encoded, or written."""

    exit_code = 4
