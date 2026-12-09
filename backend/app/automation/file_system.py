
import os
import re
import winreg

from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any
from difflib import SequenceMatcher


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
# 4. FILENAME MATCHING AND RANKING HELPERS
# ============================================================

def _normalize_filename(value: str) -> str:
    """
    Normalize a filename or search query.

    Removes spaces, punctuation, underscores and hyphens.
    Keeps only lowercase alphanumeric characters.

    Examples:
        totalMarks.xlsx -> totalmarks
        total_marks     -> totalmarks
        Total Marks     -> totalmarks
    """

    value = Path(value).stem

    return "".join(
        character
        for character in value.casefold()
        if character.isalnum()
    )


def _tokenize_filename(value: str) -> List[str]:
    """
    Split filenames into searchable tokens.

    Supports:
    - Spaces
    - Underscores
    - Hyphens
    - CamelCase

    Example:
        totalMarks_backup.xlsx

    Becomes:
        ["total", "marks", "backup"]
    """

    # Separate camelCase words before converting to lowercase.
    value = re.sub(
        r"(?<=[a-z0-9])(?=[A-Z])",
        " ",
        value
    )

    # Remove the extension.
    value = Path(value).stem

    return re.findall(
        r"[a-z0-9]+",
        value.casefold()
    )


def _similarity_score(
    first: str,
    second: str
) -> float:
    """
    Calculate similarity between two strings.

    Returns a score between 0.0 and 1.0.
    """

    return SequenceMatcher(
        None,
        first,
        second,
        autojunk=False
    ).ratio()


def _token_similarity(
    query_token: str,
    candidate_token: str
) -> float:
    """
    Compare two filename tokens.

    Short tokens cannot receive high similarity merely
    because they occur inside another token.
    """

    if query_token == candidate_token:
        return 1.0

    shorter = min(
        len(query_token),
        len(candidate_token)
    )

    longer = max(
        len(query_token),
        len(candidate_token)
    )

    # Partial containment is allowed only when:
    # 1. The shorter token has at least four characters.
    # 2. It represents a meaningful portion of the longer token.
    if (
        shorter >= 4
        and longer > 0
        and (
            query_token in candidate_token
            or candidate_token in query_token
        )
        and shorter / longer >= 0.45
    ):
        return 0.90

    return _similarity_score(
        query_token,
        candidate_token
    )


def _best_token_match(
    query_token: str,
    candidate_token: str
):
    """
    Find the best matching section of a candidate token.

    This allows multiple query words to match different,
    non-overlapping sections of a compound filename token.

    Example:

        Query:
            ["ttoal", "marks"]

        Candidate:
            "totalmarks"

        Possible matches:
            ttoal -> total
            marks -> marks

    Returns:
        (score, start, end)
    """

    best_score = 0.0
    best_start = 0
    best_end = len(candidate_token)

    # First compare the complete tokens.
    full_score = _token_similarity(
        query_token,
        candidate_token
    )

    if full_score > best_score:
        best_score = full_score
        best_start = 0
        best_end = len(candidate_token)

    # Short tokens should not be matched against arbitrary
    # substrings of longer tokens.
    if len(query_token) < 3:
        return (
            best_score,
            best_start,
            best_end
        )

    # Search for a typo-tolerant substring.
    #
    # Check windows slightly shorter or longer than the query.
    minimum_length = max(
        3,
        len(query_token) - 1
    )

    maximum_length = min(
        len(candidate_token),
        len(query_token) + 1
    )

    for window_length in range(
        minimum_length,
        maximum_length + 1
    ):

        for start in range(
            0,
            len(candidate_token) - window_length + 1
        ):

            end = start + window_length

            candidate_window = candidate_token[
                start:end
            ]

            score = _similarity_score(
                query_token,
                candidate_window
            )

            if score > best_score:
                best_score = score
                best_start = start
                best_end = end

    return (
        best_score,
        best_start,
        best_end
    )


def _filename_match_score(
    query: str,
    candidate: str
) -> float:
    """
    Calculate how closely a candidate filename matches a query.

    Matching priority:
        1. Exact match
        2. Existing substring match
        3. Normalized match
        4. One-to-one fuzzy token matching

    Fuzzy matching requires sufficient query-token coverage.

    Returns:
        Float between 0.0 and 1.0.
    """

    query_casefolded = query.casefold()
    candidate_casefolded = candidate.casefold()

    query_normalized = _normalize_filename(
        query
    )

    candidate_normalized = _normalize_filename(
        candidate
    )

    # --------------------------------------------------------
    # 1. Exact filename or exact filename stem.
    # --------------------------------------------------------

    if (
        query_casefolded == candidate_casefolded
        or query_normalized == candidate_normalized
    ):
        return 1.0

    # --------------------------------------------------------
    # 2. Preserve existing case-insensitive substring matching.
    # --------------------------------------------------------

    if query_casefolded in candidate_casefolded:
        return 0.98

    # --------------------------------------------------------
    # 3. Match despite insignificant separators.
    # --------------------------------------------------------

    if (
        query_normalized
        and query_normalized in candidate_normalized
    ):
        return 0.96

    # --------------------------------------------------------
    # 4. Fuzzy token matching.
    # --------------------------------------------------------

    query_tokens = _tokenize_filename(query)

    candidate_tokens = _tokenize_filename(candidate)

    if not query_tokens or not candidate_tokens:
        return 0.0

    comparisons = []

    # Compare every query token against every candidate token.
    for query_index, query_token in enumerate(query_tokens):

        for candidate_index, candidate_token in enumerate(
            candidate_tokens
        ):

            score, start, end = _best_token_match(
                query_token,
                candidate_token
            )

            comparisons.append((
                score,
                query_index,
                candidate_index,
                start,
                end
            ))

    # Highest-confidence matches are considered first.
    comparisons.sort(
        key=lambda item: item[0],
        reverse=True
    )

    matched_queries = set()
    matched_candidate_spans = {}
    matched_scores = []

    for (
        score,
        query_index,
        candidate_index,
        start,
        end
    ) in comparisons:

        # One query token can only be matched once.
        if query_index in matched_queries:
            continue

        # Reject weak token-level matches.
        if score < 0.62:
            continue

        # A candidate token may satisfy multiple query tokens
        # only when their matched sections do not overlap.
        existing_spans = matched_candidate_spans.get(
            candidate_index,
            []
        )

        overlaps = any(
            start < existing_end
            and end > existing_start
            for existing_start, existing_end in existing_spans
        )

        if overlaps:
            continue

        matched_queries.add(query_index)

        matched_candidate_spans.setdefault(
            candidate_index,
            []
        ).append((
            start,
            end
        ))

        matched_scores.append(score)

    # --------------------------------------------------------
    # 5. Require sufficient query-token coverage.
    # --------------------------------------------------------

   # Require at least two-thirds of query tokens to match.
    #
    # 1 token:  1 required
    # 2 tokens: 2 required
    # 3 tokens: 2 required
    # 4 tokens: 3 required
    # 5 tokens: 4 required

    required_matches = max(
        1,
        (len(query_tokens) * 2 + 2) // 3
)

    if len(matched_scores) < required_matches:
        return 0.0

    coverage = (
        len(matched_scores) / len(query_tokens)
    )

    average_token_score = (
        sum(matched_scores) / len(matched_scores)
    )

    # --------------------------------------------------------
    # 6. Compare the complete normalized filename.
    # --------------------------------------------------------

    whole_name_score = _similarity_score(
        query_normalized,
        candidate_normalized
    )

    # --------------------------------------------------------
    # 7. Penalize unrelated extra filename tokens.
    # --------------------------------------------------------

    extra_tokens = max(
        0,
        len(candidate_tokens) - len(query_tokens)
    )

    extra_token_penalty = min(
        extra_tokens * 0.04,
        0.16
    )

    # --------------------------------------------------------
    # 8. Calculate final confidence.
    # --------------------------------------------------------

    final_score = (
        0.70 * average_token_score
        + 0.20 * whole_name_score
        + 0.10 * coverage
        - extra_token_penalty
    )

    return max(
        0.0,
        min(final_score, 1.0)
    )


# ============================================================
# 5. SEARCH FILES
# ============================================================

def search_files(
    filename: str,
    locations: Optional[List[str]] = None,
    extension: Optional[str] = None
) -> List[Dict]:
    """
    Recursively search for files using:

    1. Exact filename matching.
    2. Case-insensitive substring matching.
    3. Normalized filename matching.
    4. Typo-tolerant fuzzy matching.

    Results are ranked by matching quality.

    If locations are not provided, search all approved folders.

    Existing result structure is preserved.
    """

    if not filename or not filename.strip():
        raise ValueError(
            "Filename cannot be empty."
        )

    filename = filename.strip()

    if extension:
        extension = extension.strip().lower()

        if not extension.startswith("."):
            extension = "." + extension

    if locations is None:
        locations = SEARCH_LOCATIONS

    # Minimum similarity required for fuzzy matches.
    FUZZY_MATCH_THRESHOLD = 0.72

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
                if directory.casefold() not in {
                    item.casefold()
                    for item in SKIP_DIRECTORIES
                }
            ]

            for file in files:

                file_path = Path(current_root) / file

                # Apply extension filtering before fuzzy matching.
                if (
                    extension
                    and file_path.suffix.lower() != extension
                ):
                    continue

                score = _filename_match_score(
                    filename,
                    file
                )

                if score < FUZZY_MATCH_THRESHOLD:
                    continue

                try:
                    metadata = file_path.stat()

                    results.append({
                        "name": file,
                        "path": str(file_path),
                        "extension": file_path.suffix.lower(),
                        "size_bytes": metadata.st_size,
                        "location": location,
                        "_match_score": score
                    })

                except OSError:
                    continue

    # Highest matching score first.
    # Filename and path provide deterministic tie-breaking.
    results.sort(
        key=lambda result: (
            -result["_match_score"],
            result["name"].casefold(),
            result["path"].casefold()
        )
    )

    # Remove internal ranking metadata.
    # Preserve the original public result structure.
    for result in results:
        result.pop("_match_score", None)

    return results


# ============================================================
# 6. SEARCH DIRECTORIES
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
                    directory.casefold() not in {
                        item.casefold()
                        for item in SKIP_DIRECTORIES
                    }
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
# 7. GET FILE METADATA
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
