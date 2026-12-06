
from typing import List

from app.execution.dispatcher import dispatch_tool
from app.execution.errors import classify_error

from app.models.task import PlannedAction
from app.models.tool import (
    ToolName,
    ToolResult,
)


def execute_action(
    action: PlannedAction,
) -> ToolResult:
    """
    Execute one validated PlannedAction.
    """

    if not isinstance(action, PlannedAction):
        raise TypeError(
            "Expected a PlannedAction instance."
        )

    # Revalidate the action before execution.
    validated_action = PlannedAction.model_validate(
        action.model_dump(mode="python")
    )

    return dispatch_tool(
        tool_name=validated_action.tool_name,
        arguments=validated_action.arguments,
    )


def execute_actions(
    actions: List[PlannedAction],
) -> List[ToolResult]:
    """
    Execute multiple planned actions sequentially.

    An individual action failure does not stop
    other valid actions from executing.
    """

    results = []

    for action in actions:

        if not isinstance(action, PlannedAction):
            raise TypeError(
                "Every action must be a PlannedAction instance."
            )

        try:
            normalized_tool_name = ToolName(
                action.tool_name
            )

        except (ValueError, TypeError):
            raise ValueError(
                "A planned action contains an unsupported tool name."
            )

        try:

            result = execute_action(action)

        except Exception as error:

            error_code, error_message = classify_error(error)

            result = ToolResult(
                success=False,
                tool_name=normalized_tool_name,
                error_code=error_code,
                error_message=error_message,
            )

        results.append(result)

    return results
