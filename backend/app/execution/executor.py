
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Optional, Tuple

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


# Maximum number of independent actions
# allowed to execute concurrently.
MAX_WORKERS = 4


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


def _execute_action_safely(
    action: PlannedAction,
    tool_name: ToolName,
) -> ToolResult:
    """
    Execute one action and convert unexpected exceptions
    into structured ToolResult failures.
    """

    try:
        return execute_action(action)

    except Exception as error:
        error_code, error_message = classify_error(error)

        return ToolResult(
            success=False,
            tool_name=tool_name,
            error_code=error_code,
            error_message=error_message,
        )


def _validate_actions(
    actions: List[PlannedAction],
) -> List[Tuple[PlannedAction, ToolName]]:
    """
    Validate all actions before starting execution.

    This prevents a malformed action from being discovered
    only after other actions have already started.
    """

    validated_actions = []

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

        validated_actions.append(
            (action, normalized_tool_name)
        )

    return validated_actions


def _execute_actions_in_parallel(
    actions: List[PlannedAction],
) -> List[ToolResult]:
    """
    Execute independent planned actions concurrently.

    Results are returned in the original planned-action order,
    regardless of the order in which actions finish.
    """

    if not actions:
        return []

    validated_actions = _validate_actions(actions)

    # Avoid creating a thread pool for a single action.
    if len(validated_actions) == 1:
        action, tool_name = validated_actions[0]

        return [
            _execute_action_safely(
                action,
                tool_name,
            )
        ]

    worker_count = min(
        MAX_WORKERS,
        len(validated_actions),
    )

    # Allocate result slots using original action positions.
    ordered_results: List[Optional[ToolResult]] = [
        None
    ] * len(validated_actions)

    with ThreadPoolExecutor(
        max_workers=worker_count,
        thread_name_prefix="localpilot-worker",
    ) as executor:

        future_to_index = {}

        # Submit independent actions concurrently.
        for index, (action, tool_name) in enumerate(
            validated_actions
        ):

            future = executor.submit(
                _execute_action_safely,
                action,
                tool_name,
            )

            future_to_index[future] = index

        # Collect completed actions.
        for future in as_completed(future_to_index):

            index = future_to_index[future]

            ordered_results[index] = future.result()

    # Ensure every action produced a result.
    results = []

    for result in ordered_results:

        if result is None:
            raise RuntimeError(
                "An action completed without producing a result."
            )

        results.append(result)

    return results


def _execute_actions_sequentially(
    actions: List[PlannedAction],
    list_directory_after_search: bool = False,
) -> List[ToolResult]:
    """
    Execute actions sequentially.

    Preserves existing result-dependent directory-listing
    behaviour.
    """

    validated_actions = _validate_actions(actions)

    results = []

    for action, normalized_tool_name in validated_actions:

        result = _execute_action_safely(
            action,
            normalized_tool_name,
        )

        results.append(result)

        # Only successful directory searches can trigger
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
            listing_result = _execute_action_safely(
                listing_action,
                ToolName.LIST_DIRECTORY,
            )

            results.append(listing_result)

    return results


def execute_actions(
    actions: List[PlannedAction],
    list_directory_after_search: bool = False,
) -> List[ToolResult]:
    """
    Execute multiple planned actions.

    Independent actions:
        Execute concurrently.

    Result-dependent directory listing:
        Execute sequentially.

    Individual action failures do not stop other
    independent actions from executing.
    """

    if list_directory_after_search:

        return _execute_actions_sequentially(
            actions,
            list_directory_after_search=True,
        )

    return _execute_actions_in_parallel(actions)
