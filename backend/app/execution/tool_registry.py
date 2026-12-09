
from types import MappingProxyType
from typing import Any, Callable, Mapping, Tuple

from app.automation.file_system import (
    search_files,
    search_directories,
    open_directory,
    list_directory,
    get_file_metadata,
    count_files,
)
from app.automation.applications import (
    search_applications,
    launch_application,
)
from app.automation.windows import discover_open_windows
from app.automation.windows_actions import (
    close_window,
    open_settings_page,
    open_clock,
)
from app.automation.file_actions import delete_to_recycle_bin, open_file, create_file, restore_from_recycle_bin
from app.automation.productivity import (
    add_todo,
    list_todos,
    complete_todo,
    delete_todo,
    delete_all_todos,
    create_calendar_reminder,
)

from app.models.tool import ToolName


# ============================================================
# TOOL REGISTRY
# ============================================================

# Maps approved tool names to their existing implementations.
#
# MappingProxyType makes the registry read-only from outside
# this module. New tools must be deliberately added here.

TOOL_REGISTRY: Mapping[
    ToolName,
    Callable[..., Any]
] = MappingProxyType({

    ToolName.SEARCH_FILES: search_files,

    ToolName.COUNT_FILES: count_files,

    ToolName.CREATE_FILE: create_file,

    ToolName.RESTORE_FROM_RECYCLE_BIN: restore_from_recycle_bin,

    ToolName.SEARCH_DIRECTORIES: search_directories,

    ToolName.OPEN_DIRECTORY: open_directory,

    ToolName.OPEN_FILE: open_file,

    ToolName.LIST_DIRECTORY: list_directory,

    ToolName.GET_FILE_METADATA: get_file_metadata,

    ToolName.SEARCH_APPLICATIONS: search_applications,

    ToolName.LAUNCH_APPLICATION: launch_application,

    ToolName.LIST_OPEN_WINDOWS: discover_open_windows,

    ToolName.CLOSE_WINDOW: close_window,

    ToolName.OPEN_SETTINGS_PAGE: open_settings_page,

    ToolName.OPEN_CLOCK: open_clock,

    ToolName.DELETE_TO_RECYCLE_BIN: delete_to_recycle_bin,

    ToolName.ADD_TODO: add_todo,

    ToolName.LIST_TODOS: list_todos,

    ToolName.COMPLETE_TODO: complete_todo,

    ToolName.DELETE_TODO: delete_todo,

    ToolName.DELETE_ALL_TODOS: delete_all_todos,

    ToolName.CREATE_CALENDAR_REMINDER: create_calendar_reminder,

})


# ============================================================
# REGISTRY ACCESS FUNCTIONS
# ============================================================

def get_tool_handler(
    tool_name: ToolName,
) -> Callable[..., Any]:
    """
    Retrieve the Python function associated with an
    approved tool name.

    Raises ValueError if the tool is not registered.
    """

    try:
        normalized_name = ToolName(tool_name)

    except (ValueError, TypeError):
        raise ValueError(
            "Unsupported tool: "
            f"{tool_name}"
        )

    handler = TOOL_REGISTRY.get(normalized_name)

    if handler is None:
        raise ValueError(
            f"Tool is not registered: {normalized_name}"
        )

    return handler


def get_registered_tools() -> Tuple[ToolName, ...]:
    """
    Return the names of all registered tools.
    """

    return tuple(TOOL_REGISTRY.keys())


def is_tool_registered(
    tool_name: ToolName,
) -> bool:
    """
    Check whether a tool is registered.
    """

    try:
        normalized_name = ToolName(tool_name)

    except (ValueError, TypeError):
        return False

    return normalized_name in TOOL_REGISTRY
