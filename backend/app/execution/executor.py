
from typing import List

from app.execution.dispatcher import dispatch_tool

from app.models.task import PlannedAction
from app.models.tool import ToolResult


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

    Each action is executed independently.
    If one action fails, its failure is recorded and
    execution continues with the remaining actions.
    """

    results = []

    for action in actions:

        try:
            result = execute_action(action)

        except Exception as error:

            # Record this action's failure without
            # stopping the remaining actions.
            result = ToolResult(
                success=False,
                tool_name=action.tool_name,
                error_message=str(error),
            )

        results.append(result)

    return results
