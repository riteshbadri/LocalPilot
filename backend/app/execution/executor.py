
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import (
    Dict,
    List,
    Optional,
    Set,
    Tuple,
)
from uuid import UUID

from app.execution.action_chaining import (
    create_directory_listing_action,
    DirectoryMatchAmbiguousError,
)
from app.execution.dispatcher import dispatch_tool
from app.execution.errors import classify_error

from app.models.task import PlannedAction
from app.models.tool import (
    ToolErrorCode,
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
    Validate every action before execution begins.

    This prevents malformed actions from being discovered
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


def _validate_dependency_graph(
    actions: List[PlannedAction],
) -> Dict[UUID, PlannedAction]:
    """
    Validate action IDs and dependency relationships.

    Checks:
    - Duplicate action IDs.
    - Unknown dependency IDs.
    - Self-dependencies.
    - Duplicate dependencies.
    - Circular dependencies.

    Returns a mapping of action_id -> PlannedAction.
    """

    actions_by_id: Dict[UUID, PlannedAction] = {}

    # Build the action lookup.
    for action in actions:

        if action.action_id in actions_by_id:
            raise ValueError(
                "Duplicate action IDs are not allowed."
            )

        actions_by_id[action.action_id] = action

    # Validate dependency references.
    for action in actions:

        if len(action.depends_on) != len(set(action.depends_on)):
            raise ValueError(
                "Duplicate action dependencies are not allowed."
            )

        for dependency_id in action.depends_on:

            if dependency_id not in actions_by_id:
                raise ValueError(
                    "An action references an unknown dependency."
                )

            if dependency_id == action.action_id:
                raise ValueError(
                    "An action cannot depend on itself."
                )

    # Detect cycles using depth-first search.
    visited: Set[UUID] = set()
    active: Set[UUID] = set()

    def visit(action_id: UUID) -> None:

        if action_id in active:
            raise ValueError(
                "Circular action dependencies detected."
            )

        if action_id in visited:
            return

        active.add(action_id)

        action = actions_by_id[action_id]

        for dependency_id in action.depends_on:
            visit(dependency_id)

        active.remove(action_id)
        visited.add(action_id)

    for action_id in actions_by_id:
        visit(action_id)

    return actions_by_id


def _execute_actions_in_parallel(
    actions: List[PlannedAction],
) -> List[ToolResult]:
    """
    Execute a group of independent actions concurrently.

    Results are returned in the original group order,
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


def _create_dependency_failure_result(
    action: PlannedAction,
) -> ToolResult:
    """
    Create a failure result when an action cannot execute
    because one or more prerequisite actions failed.
    """

    return ToolResult(
        success=False,
        tool_name=ToolName(action.tool_name),
        error_code=ToolErrorCode.INTERNAL_ERROR,
        error_message=(
            "Action skipped because one or more prerequisite "
            "actions did not succeed."
        ),
    )


def _execute_actions_with_dependencies(
    actions: List[PlannedAction],
) -> List[ToolResult]:
    """
    Execute actions in dependency-aware parallel batches.

    An action becomes eligible only after all dependencies
    have completed successfully.

    Independent actions execute concurrently.

    If a dependency fails, dependent actions are skipped.
    Unrelated actions continue executing.

    Final results preserve the original planned-action order.
    """

    if not actions:
        return []

    validated_actions = _validate_actions(actions)

    actions_by_id = _validate_dependency_graph(actions)

    # Store results using application-generated action IDs.
    results_by_id: Dict[UUID, ToolResult] = {}

    pending_ids: Set[UUID] = {
        action.action_id
        for action, _ in validated_actions
    }

    while pending_ids:

        # Identify actions blocked by failed prerequisites.
        blocked_ids = []

        for action_id in pending_ids:

            action = actions_by_id[action_id]

            dependency_results = [
                results_by_id[dependency_id]
                for dependency_id in action.depends_on
                if dependency_id in results_by_id
            ]

            all_dependencies_finished = (
                len(dependency_results) == len(action.depends_on)
            )

            has_failed_dependency = any(
                not result.success
                for result in dependency_results
            )

            if (
                all_dependencies_finished
                and has_failed_dependency
            ):
                blocked_ids.append(action_id)

        # Mark blocked actions without executing their tools.
        for action_id in blocked_ids:

            action = actions_by_id[action_id]

            results_by_id[action_id] = (
                _create_dependency_failure_result(action)
            )

            pending_ids.remove(action_id)

        # Important:
        # Recalculate dependencies after marking blocked actions.
        # This propagates failures through multi-level chains.
        if blocked_ids:
            continue

        # Find actions whose dependencies have all succeeded.
        ready_actions = []

        for action, tool_name in validated_actions:

            if action.action_id not in pending_ids:
                continue

            dependencies = action.depends_on

            if all(
                dependency_id in results_by_id
                and results_by_id[dependency_id].success
                for dependency_id in dependencies
            ):
                ready_actions.append(action)

        # No remaining action can execute.
        if not ready_actions:

            if pending_ids:
                raise RuntimeError(
                    "Unable to resolve remaining action dependencies."
                )

            break

        # Execute currently eligible actions concurrently.
        ready_results = _execute_actions_in_parallel(
            ready_actions
        )

        for action, result in zip(
            ready_actions,
            ready_results,
        ):

            results_by_id[action.action_id] = result
            pending_ids.remove(action.action_id)

    # Return results in the original plan order.
    return [
        results_by_id[action.action_id]
        for action in actions
    ]


def _execute_actions_sequentially(
    actions: List[PlannedAction],
    list_directory_after_search: bool = False,
) -> List[ToolResult]:
    """
    Execute actions sequentially.

    Preserves the existing result-dependent directory-listing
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

    Legacy directory-listing mode:
        Preserves the existing sequential workflow.

    Normal mode:
        Uses dependency-aware parallel execution.
    """

    if list_directory_after_search:

        validated_actions = _validate_actions(actions)

        if any(
            action.depends_on
            for action, _ in validated_actions
        ):
            raise ValueError(
                "Legacy directory chaining cannot be combined "
                "with explicit action dependencies."
            )

        return _execute_actions_sequentially(
            actions,
            list_directory_after_search=True,
        )

    return _execute_actions_with_dependencies(actions)
