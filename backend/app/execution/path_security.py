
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

    unresolved_candidate = Path(file_path).expanduser()
    if unresolved_candidate.is_symlink() or (
        hasattr(unresolved_candidate, "is_junction")
        and unresolved_candidate.is_junction()
    ):
        raise PermissionError("Symbolic links cannot be used for file operations.")

    candidate = unresolved_candidate.resolve(strict=True)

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


def ensure_approved_directory_path(directory_path: str) -> str:
    candidate_path = Path(directory_path).expanduser()
    if candidate_path.is_symlink() or (
        hasattr(candidate_path, "is_junction") and candidate_path.is_junction()
    ):
        raise PermissionError("Symbolic links cannot be used for directory operations.")
    candidate = candidate_path.resolve(strict=True)
    if not candidate.is_dir():
        raise ValueError("The requested path is not a folder.")
    for location in SEARCH_LOCATIONS:
        try:
            root = get_known_folder(location).resolve(strict=True)
            candidate.relative_to(root)
            return str(candidate)
        except ValueError:
            continue
        except OSError:
            continue
    raise PermissionError("Access denied. The folder is outside LocalPilot's approved folders.")
