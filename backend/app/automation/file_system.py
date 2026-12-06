
import os
import winreg

from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any


# ============================================================
# CONFIGURATION
# ============================================================

KNOWN_FOLDERS = {
    "documents": "Personal",
    "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
    "desktop": "Desktop",
    "pictures": "My Pictures",
    "music": "My Music",
    "videos": "My Video",
}

SEARCH_LOCATIONS = [
    "documents",
    "downloads",
    "desktop",
    "pictures",
    "music",
    "videos",
]

SKIP_DIRECTORIES = {
    "node_modules",
    ".git",
    "__pycache__",
}


# ============================================================
# 1. RESOLVE WINDOWS USER FOLDERS
# ============================================================

def get_known_folder(folder_name: str) -> Path:
    """
    Resolve a Windows user folder using the registry.

    Supports redirected folders such as OneDrive.
    """

    folder_name = folder_name.strip().lower()

    if folder_name not in KNOWN_FOLDERS:
        raise ValueError(
            f"Unsupported folder: {folder_name}"
        )

    registry_name = KNOWN_FOLDERS[folder_name]

    registry_path = (
        r"Software\Microsoft\Windows\CurrentVersion"
        r"\Explorer\User Shell Folders"
    )

    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        registry_path
    ) as key:

        folder_path, _ = winreg.QueryValueEx(
            key,
            registry_name
        )

    resolved_path = Path(
        os.path.expandvars(folder_path)
    ).resolve(strict=True)

    if not resolved_path.is_dir():
        raise FileNotFoundError(
            "The approved folder does not exist."
        )

    return resolved_path


# ============================================================
# 2. RESOLVE AND VALIDATE A NESTED DIRECTORY
# ============================================================

def resolve_approved_directory(
    folder_name: str,
    relative_path: Optional[str] = None,
) -> Path:
    """
    Resolve a directory inside an approved Windows user folder.

    The final resolved path must remain inside the approved root.

    This also prevents a symlink inside an approved folder
    from being used to access a directory outside that root.
    """

    # Resolve the approved root first.
    approved_root = get_known_folder(
        folder_name
    ).resolve(strict=True)

    # If no nested path is provided, use the root itself.
    if relative_path is None:
        candidate = approved_root

    else:
        relative_path = relative_path.strip()

        if not relative_path:
            raise ValueError(
                "Relative folder path cannot be empty."
            )

        # Normalize Windows and POSIX separators.
        normalized_path = relative_path.replace(
            "\\",
            "/"
        )

        path_parts = normalized_path.split("/")

        # Independently reject traversal components.
        if any(
            part in ("", ".", "..")
            for part in path_parts
        ):
            raise PermissionError(
                "Invalid directory path."
            )

        # Construct the candidate relative to the approved root.
        candidate = approved_root.joinpath(
            *path_parts
        )

    # Resolve symlinks and require the directory to exist.
    candidate = candidate.resolve(strict=True)

    # Ensure the resolved path is still inside the approved root.
    try:
        candidate.relative_to(approved_root)

    except ValueError:
        raise PermissionError(
            "Access denied. The directory is outside "
            "LocalPilot's approved folders."
        )

    if not candidate.is_dir():
        raise NotADirectoryError(
            "The requested path is not a directory."
        )

    return candidate


# ============================================================
# 3. LIST DIRECTORY CONTENTS
# ============================================================

def list_directory(
    folder_name: str,
    relative_path: Optional[str] = None,
) -> List[Dict]:
    """
    List files and directories inside an approved directory.

    Supports both root and nested directories.

    Examples:

        list_directory("downloads")

        list_directory(
            "downloads",
            "Telegram Desktop"
        )

        list_directory(
            "documents",
            "Projects/2026"
        )
    """

    directory = resolve_approved_directory(
        folder_name=folder_name,
        relative_path=relative_path,
    )

    results = []

    for item in directory.iterdir():

        try:
            is_directory = item.is_dir()
            is_file = item.is_file()

            # Skip entries that are neither regular files nor directories.
            if not is_directory and not is_file:
                continue

            results.append({
                "name": item.name,
                "path": str(item),
                "type": (
                    "directory"
                    if is_directory
                    else "file"
                ),
                "extension": (
                    item.suffix.lower()
                    if is_file
                    else None
                )
            })

        except OSError:
            # Skip inaccessible entries.
            continue

    return results


# ============================================================
# 4. SEARCH FILES
# ============================================================

def search_files(
    filename: str,
    locations: Optional[List[str]] = None,
    extension: Optional[str] = None
) -> List[Dict]:
    """
    Recursively search for files by partial or full name.

    If locations are not provided, search all approved folders.

    Search is case-insensitive.
    """

    if not filename or not filename.strip():
        raise ValueError(
            "Filename cannot be empty."
        )

    filename = filename.strip().casefold()

    if extension:
        extension = extension.strip().lower()

        if not extension.startswith("."):
            extension = "." + extension

    if locations is None:
        locations = SEARCH_LOCATIONS

    results = []

    for location in locations:

        location = str(
            getattr(location, "value", location)
        ).strip().lower()

        if location not in SEARCH_LOCATIONS:
            raise ValueError(
                f"Unsupported search location: {location}"
            )

        root = get_known_folder(location)

        for current_root, directories, files in os.walk(
            root,
            onerror=lambda error: None,
            followlinks=False
        ):

            # Avoid unnecessary and potentially huge directories.
            directories[:] = [
                directory
                for directory in directories
                if directory not in SKIP_DIRECTORIES
            ]

            for file in files:

                if filename not in file.casefold():
                    continue

                file_path = Path(current_root) / file

                if (
                    extension
                    and file_path.suffix.lower() != extension
                ):
                    continue

                try:
                    metadata = file_path.stat()

                    results.append({
                        "name": file,
                        "path": str(file_path),
                        "extension": file_path.suffix.lower(),
                        "size_bytes": metadata.st_size,
                        "location": location
                    })

                except OSError:
                    continue

    return results


# ============================================================
# 5. SEARCH DIRECTORIES
# ============================================================

def search_directories(
    folder_name: str,
    locations: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """
    Recursively search for directories inside approved locations.

    Matching is case-insensitive and supports partial names.

    The returned relative_path can be passed to list_directory()
    together with root_folder.

    Example result:

    {
        "folder_name": "Telegram Desktop",
        "path": "C:\\Users\\User\\Downloads\\Telegram Desktop",
        "root_folder": "downloads",
        "relative_path": "Telegram Desktop",
        "type": "directory"
    }
    """

    if not folder_name or not folder_name.strip():
        raise ValueError(
            "Folder name cannot be empty."
        )

    # This function searches by directory name, not by path.
    folder_name = folder_name.strip()

    if (
        "\x00" in folder_name
        or "/" in folder_name
        or "\\" in folder_name
    ):
        raise ValueError(
            "Provide a folder name, not a path."
        )

    normalized_name = folder_name.casefold()

    if locations is None:
        locations = SEARCH_LOCATIONS

    if not locations:
        raise ValueError(
            "At least one search location is required."
        )

    results = []

    for location in locations:

        # Pydantic FolderName enum values are also accepted.
        location = str(
            getattr(location, "value", location)
        ).strip().lower()

        if location not in SEARCH_LOCATIONS:
            raise ValueError(
                f"Unsupported search location: {location}"
            )

        try:
            root_path = get_known_folder(
                location
            ).resolve(strict=True)

        except (OSError, ValueError):
            # An unavailable approved root should not stop
            # searches in the other approved locations.
            continue

        if not root_path.is_dir():
            continue

        def handle_walk_error(error):
            # Ignore inaccessible directories and continue.
            return None

        for current_root, directories, _ in os.walk(
            root_path,
            topdown=True,
            onerror=handle_walk_error,
            followlinks=False,
        ):

            current_path = Path(current_root)

            # Exclude skipped directories and symlink directories.
            # followlinks=False prevents descending into symlinks;
            # this filter also prevents reporting them as matches.
            directories[:] = [
                directory
                for directory in directories
                if (
                    directory.casefold() not in SKIP_DIRECTORIES
                    and not (
                        current_path / directory
                    ).is_symlink()
                )
            ]

            for directory in directories:

                if normalized_name not in directory.casefold():
                    continue

                candidate = current_path / directory

                try:
                    resolved_candidate = candidate.resolve(
                        strict=True
                    )

                    # Ensure the result remains within the
                    # approved root after resolving symlinks.
                    relative_path = (
                        resolved_candidate.relative_to(root_path)
                    )

                    if not resolved_candidate.is_dir():
                        continue

                    results.append({
                        "folder_name": directory,
                        "path": str(resolved_candidate),
                        "root_folder": location,
                        "relative_path": relative_path.as_posix(),
                        "type": "directory",
                    })

                except (OSError, ValueError):
                    # Skip inaccessible paths or paths outside
                    # the approved root.
                    continue

    return results


# ============================================================
# 6. GET FILE METADATA
# ============================================================

def get_file_metadata(file_path: str) -> Dict:
    """
    Retrieve metadata for an existing file.
    """

    path = Path(file_path).resolve(strict=True)

    if not path.is_file():
        raise FileNotFoundError(
            "The requested file does not exist."
        )

    metadata = path.stat()

    return {
        "name": path.name,
        "path": str(path),
        "extension": path.suffix.lower(),
        "size_bytes": metadata.st_size,
        "size_mb": round(
            metadata.st_size / (1024 * 1024),
            2
        ),
        "modified_at": datetime.fromtimestamp(
            metadata.st_mtime
        ).isoformat(),
        "created_at": datetime.fromtimestamp(
            metadata.st_ctime
        ).isoformat()
    }
