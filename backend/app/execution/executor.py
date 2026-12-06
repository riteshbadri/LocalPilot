
from typing import List

from app.execution.action_chaining import (
    create_directory_listing_action,
    DirectoryMatchAmbiguousError,
)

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
    list_directory_after_search: bool = False,
) -> List[ToolResult]:
    """
    Execute multiple planned actions sequentially.

    If list_directory_after_search is enabled:
    1. Execute search_directories.
    2. Inspect its result.
    3. Construct a listing action from a unique match.
    4. Execute the generated listing action.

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

        # Only directory-search results can trigger
        # automatic directory listing.
        if (
            list_directory_after_search
            and normalized_tool_name == ToolName.SEARCH_DIRECTORIES
            and result.success
        ):

            try:
                listing_action = create_directory_listing_action(
                    result
                )

            except DirectoryMatchAmbiguousError as error:
                # Preserve the successful search result.
                error.execution_results = list(results)
                raise

            except Exception as error:
                # Preserve the search result and record
                # the failure to construct the next action.
                error_code, error_message = classify_error(error)

                results.append(
                    ToolResult(
                        success=False,
                        tool_name=ToolName.LIST_DIRECTORY,
                        error_code=error_code,
                        error_message=error_message,
                    )
                )

                continue

            # No listing action is needed when there are
            # zero matches.
            if listing_action is None:
                continue

            # Execute the generated action through the
            # same validation and dispatch pipeline.
            try:
                listing_result = execute_action(
                    listing_action
                )

            except Exception as error:
                error_code, error_message = classify_error(error)

                listing_result = ToolResult(
                    success=False,
                    tool_name=ToolName.LIST_DIRECTORY,
                    error_code=error_code,
                    error_message=error_message,
                )

            results.append(listing_result)

    return results
