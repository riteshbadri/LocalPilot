
from typing import List, Optional

from app.models.task import PlannedAction
from app.models.tool import (
    FolderName,
    ToolName,
    ToolResult,
)


class DirectoryMatchAmbiguousError(Exception):
    """
    Raised when a directory search returns multiple matches.

    The task must wait for user clarification.
    """

    def __init__(
        self,
        match_count: int,
        execution_results: Optional[List[ToolResult]] = None,
    ):
        self.match_count = match_count
        self.execution_results = execution_results or []

        super().__init__(
            f"Found {match_count} matching directories. "
            "User clarification is required."
        )


def create_directory_listing_action(
    search_result: ToolResult,
) -> Optional[PlannedAction]:
    """
    Convert a successful directory-search result into
    a validated list_directory action.

    Behaviour:
    - Failed search: return None.
    - Zero matches: return None.
    - One match: construct and return PlannedAction.
    - Multiple matches: raise DirectoryMatchAmbiguousError.
    - Invalid result: raise ValueError.

    Only root_folder and relative_path are used.
    Absolute filesystem paths are ignored.
    """

    if not isinstance(search_result, ToolResult):
        raise TypeError(
            "Expected a ToolResult instance."
        )

    if search_result.tool_name != ToolName.SEARCH_DIRECTORIES:
        raise ValueError(
            "Directory listing chaining requires "
            "a search_directories result."
        )

    if not search_result.success:
        return None

    matches = search_result.data

    if not isinstance(matches, list):
        raise ValueError(
            "Directory search result must contain a list."
        )

    if len(matches) == 0:
        return None

    if len(matches) > 1:
        raise DirectoryMatchAmbiguousError(
            match_count=len(matches)
        )

    match = matches[0]

    if not isinstance(match, dict):
        raise ValueError(
            "Directory search result contains an invalid entry."
        )

    root_folder = match.get("root_folder")
    relative_path = match.get("relative_path")

    if not isinstance(root_folder, str):
        raise ValueError(
            "Directory result is missing a valid root_folder."
        )

    if not isinstance(relative_path, str):
        raise ValueError(
            "Directory result is missing a valid relative_path."
        )

    try:
        approved_folder = FolderName(root_folder)
    except (ValueError, TypeError):
        raise ValueError(
            "Directory result contains an unapproved root folder."
        )

    action = PlannedAction(
        tool_name=ToolName.LIST_DIRECTORY,
        description=(
            "List the contents of the discovered directory."
        ),
        arguments={
            "folder_name": approved_folder.value,
            "relative_path": relative_path,
        },
    )

    return action


def create_open_directory_action(
    search_result: ToolResult,
) -> Optional[PlannedAction]:
    """Open the unique directory found by a trusted folder search."""
    if not isinstance(search_result, ToolResult):
        raise TypeError("Expected a ToolResult instance.")
    if search_result.tool_name != ToolName.SEARCH_DIRECTORIES:
        raise ValueError("Directory opening requires a search_directories result.")
    if not search_result.success:
        return None
    matches = search_result.data
    if not isinstance(matches, list):
        raise ValueError("Directory search result must contain a list.")
    if not matches:
        return None
    if len(matches) > 1:
        raise DirectoryMatchAmbiguousError(match_count=len(matches))
    match = matches[0]
    if not isinstance(match, dict) or not isinstance(match.get("path"), str):
        raise ValueError("Directory search result does not contain a valid path.")
    return PlannedAction(
        tool_name=ToolName.OPEN_DIRECTORY,
        description="Open the discovered folder in File Explorer.",
        arguments={"path": match["path"]},
    )


def create_file_deletion_action(
    search_result: ToolResult,
    match_index: Optional[int] = None,
) -> Optional[PlannedAction]:
    """Bind a recycle-bin action to trusted file-search result(s)."""
    if not isinstance(search_result, ToolResult):
        raise TypeError("Expected a ToolResult instance.")
    if search_result.tool_name != ToolName.SEARCH_FILES:
        raise ValueError("File deletion binding requires a search_files result.")
    if not search_result.success:
        return None
    matches = search_result.data
    if not isinstance(matches, list):
        raise ValueError("File search result must contain a list.")
    if not matches:
        return None
    if match_index is None and len(matches) > 1:
        raise ValueError(
            "Several files matched. Refine the file name before deleting."
        )
    if match_index is not None and not 0 <= match_index < len(matches):
        raise ValueError("The selected file result no longer exists.")
    match = matches[match_index or 0]
    if not isinstance(match, dict) or not isinstance(match.get("path"), str):
        raise ValueError("File search result does not contain a valid file path.")

    return PlannedAction(
        tool_name=ToolName.DELETE_TO_RECYCLE_BIN,
        description="Move the uniquely matched file to the Recycle Bin.",
        arguments={"file_path": match["path"]},
    )
