
from typing import Any, Dict

from app.execution.path_security import (
    ensure_approved_file_path,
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
    1. Normalize the tool name.
    2. Validate its arguments.
    3. Apply additional filesystem security checks.
    4. Retrieve the approved handler.
    5. Execute the handler.
    6. Return a structured ToolResult.
    """

    # --------------------------------------------------------
    # 1. Normalize and validate tool name
    # --------------------------------------------------------

    try:
        normalized_tool_name = ToolName(tool_name)

    except (ValueError, TypeError):
        raise ValueError(
            f"Unsupported tool: {tool_name}"
        )

    # --------------------------------------------------------
    # 2. Validate arguments again
    # --------------------------------------------------------

    validated_input = validate_tool_input(
        normalized_tool_name,
        arguments,
    )

    validated_arguments = validated_input.model_dump(
        mode="json",
        exclude_none=True,
    )

    # --------------------------------------------------------
    # 3. Apply additional security checks
    # --------------------------------------------------------

    if normalized_tool_name == ToolName.GET_FILE_METADATA:

        validated_arguments["file_path"] = (
            ensure_approved_file_path(
                validated_arguments["file_path"]
            )
        )

    # --------------------------------------------------------
    # 4. Retrieve approved handler
    # --------------------------------------------------------

    handler = get_tool_handler(
        normalized_tool_name
    )

    # --------------------------------------------------------
    # 5. Execute the operation
    # --------------------------------------------------------

    result = handler(**validated_arguments)

    # --------------------------------------------------------
    # 6. Return structured result
    # --------------------------------------------------------

    return ToolResult(
        success=True,
        tool_name=normalized_tool_name,
        data=result,
    )
