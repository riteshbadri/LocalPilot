import os
import winreg
import pydantic
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict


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
    ).resolve()

    if not resolved_path.is_dir():
        raise FileNotFoundError(
            f"Folder does not exist: {resolved_path}"
        )

    return resolved_path


# ============================================================
# 2. LIST DIRECTORY CONTENTS
# ============================================================

def list_directory(folder_name: str) -> List[Dict]:
    """
    List files and directories inside a known user folder.
    """

    directory = get_known_folder(folder_name)

    results = []

    for item in directory.iterdir():

        try:
            results.append({
                "name": item.name,
                "path": str(item),
                "type": (
                    "directory"
                    if item.is_dir()
                    else "file"
                ),
                "extension": (
                    item.suffix.lower()
                    if item.is_file()
                    else None
                )
            })

        except OSError:
            continue

    return results


# ============================================================
# 3. SEARCH FILES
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

        location = location.strip().lower()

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
# 6. GET FILE METADATA
# ============================================================

def get_file_metadata(file_path: str) -> Dict:
    """
    Retrieve metadata for an existing file.
    """

    path = Path(file_path).resolve()

    if not path.is_file():
        raise FileNotFoundError(
            f"File does not exist: {path}"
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


