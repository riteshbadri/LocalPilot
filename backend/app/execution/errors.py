
from pydantic import ValidationError

from app.models.tool import ToolErrorCode


def classify_error(error: Exception):
    """
    Convert Python exceptions into application-level
    error codes and safe user-facing messages.
    """

    if isinstance(error, ValidationError):
        return (
            ToolErrorCode.INVALID_ARGUMENTS,
            "The tool arguments are invalid."
        )

    if isinstance(error, PermissionError):
        return (
            ToolErrorCode.PERMISSION_DENIED,
            "Access to the requested file or folder was denied."
        )

    if isinstance(error, FileNotFoundError):
        return (
            ToolErrorCode.NOT_FOUND,
            "The requested file or folder was not found."
        )

    if isinstance(error, (ValueError, TypeError)):
        return (
            ToolErrorCode.INVALID_ARGUMENTS,
            "The requested operation contains invalid arguments."
        )

    if isinstance(error, OSError):
        return (
            ToolErrorCode.FILESYSTEM_ERROR,
            "A filesystem operation could not be completed."
        )

    return (
        ToolErrorCode.INTERNAL_ERROR,
        "An unexpected error occurred while executing the tool."
    )
