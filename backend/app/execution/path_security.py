
from pathlib import Path

from app.automation.file_system import (
    SEARCH_LOCATIONS,
    get_known_folder,
)


def ensure_approved_file_path(file_path: str) -> str:
    """
    Ensure that a file exists inside one of LocalPilot's
    approved user folders.

    Resolving the path also helps prevent a symlink from
    being used to access a file outside approved folders.
    """

    candidate = Path(file_path).expanduser().resolve(
        strict=True
    )

    if not candidate.is_file():
        raise ValueError(
            "The requested path is not a file."
        )

    for location in SEARCH_LOCATIONS:

        try:
            approved_root = get_known_folder(
                location
            ).resolve(strict=True)

        except OSError:
            # An unavailable approved folder should not
            # prevent checking the remaining folders.
            continue

        try:
            candidate.relative_to(approved_root)

            # The resolved file is inside an approved root.
            return str(candidate)

        except ValueError:
            continue

    raise PermissionError(
        "Access denied. The file is outside "
        "LocalPilot's approved folders."
    )
