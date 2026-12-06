
from app.execution.dispatcher import dispatch_tool

from app.models.task import PlannedAction
from app.models.tool import ToolResult


def execute_action(
    action: PlannedAction,
) -> ToolResult:
    """
    Execute one validated PlannedAction.

    The action is revalidated before being passed
    to the tool dispatcher.
    """

    # --------------------------------------------------------
    # 1. Check the input type
    # --------------------------------------------------------

    if not isinstance(action, PlannedAction):
        raise TypeError(
            "Expected a PlannedAction instance."
        )

    # --------------------------------------------------------
    # 2. Revalidate the action
    # --------------------------------------------------------

    validated_action = PlannedAction.model_validate(
        action.model_dump(mode="python")
    )

    # --------------------------------------------------------
    # 3. Dispatch the action
    # --------------------------------------------------------

    result = dispatch_tool(
        tool_name=validated_action.tool_name,
        arguments=validated_action.arguments,
    )

    return result
