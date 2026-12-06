
from types import MappingProxyType
from typing import Any, Callable, Mapping, Tuple

from app.automation.file_system import (
    search_files,
    search_directories,
    list_directory,
    get_file_metadata,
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

    ToolName.SEARCH_DIRECTORIES: search_directories,

    ToolName.LIST_DIRECTORY: list_directory,

    ToolName.GET_FILE_METADATA: get_file_metadata,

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
