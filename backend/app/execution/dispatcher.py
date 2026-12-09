
from typing import Any, Dict

from app.execution.errors import classify_error

from app.execution.path_security import (
    ensure_approved_file_path,
    ensure_approved_directory_path,
)

from app.execution.tool_registry import (
    get_tool_handler,
)

from app.models.tool import (
    ToolName,
    ToolResult,
    validate_tool_input,
)


def dispatch_tool(
    tool_name: ToolName,
    arguments: Dict[str, Any],
) -> ToolResult:
    """
    Validate and execute one registered tool.

    Execution flow:
    1. Validate the tool name.
    2. Validate arguments.
    3. Apply filesystem security checks.
    4. Retrieve the approved handler.
    5. Execute the handler.
    6. Return a structured result.
    """

    # --------------------------------------------------------
    # 1. Validate tool name
    # --------------------------------------------------------

    try:
        normalized_tool_name = ToolName(tool_name)

    except (ValueError, TypeError):
        raise ValueError(
            f"Unsupported tool: {tool_name}"
        )

    # --------------------------------------------------------
    # 2-5. Validate and execute
    # --------------------------------------------------------

    try:

        validated_input = validate_tool_input(
            normalized_tool_name,
            arguments,
        )

        validated_arguments = validated_input.model_dump(
            mode="json",
            exclude_none=True,
        )

        # Additional security check for metadata retrieval.
        if normalized_tool_name in {
            ToolName.GET_FILE_METADATA,
            ToolName.DELETE_TO_RECYCLE_BIN,
            ToolName.OPEN_FILE,
        }:

            validated_arguments["file_path"] = (
                ensure_approved_file_path(
                    validated_arguments["file_path"]
                )
            )
        if normalized_tool_name == ToolName.LIST_DIRECTORY and "path" in validated_arguments:
            validated_arguments["path"] = ensure_approved_directory_path(validated_arguments["path"])
        if normalized_tool_name == ToolName.COUNT_FILES and "path" in validated_arguments:
            validated_arguments["path"] = ensure_approved_directory_path(validated_arguments["path"])

        handler = get_tool_handler(
            normalized_tool_name
        )

        result = handler(**validated_arguments)
        search_notice = None
        if normalized_tool_name == ToolName.SEARCH_FILES and getattr(result, "incomplete", False):
            search_notice = (
                "This was a partial search because the time or result limit was reached. "
                "Narrow it to a folder such as Documents or Downloads for more results."
            )
        if normalized_tool_name == ToolName.COUNT_FILES and isinstance(result, dict) and result.get("incomplete"):
            search_notice = "The time limit was reached, so this is a partial count. Narrow the count to a folder for an exact result."

        return ToolResult(
            success=True,
            tool_name=normalized_tool_name,
            data=result,
            error_message=search_notice,
        )

    except Exception as error:

        error_code, error_message = classify_error(error)

        return ToolResult(
            success=False,
            tool_name=normalized_tool_name,
            error_code=error_code,
            error_message=error_message,
        )
