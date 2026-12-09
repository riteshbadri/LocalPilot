from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import (
    Callable,
    Dict,
    List,
    Optional,
    Set,
    Tuple,
)
from uuid import UUID

from app.execution.action_chaining import (
    create_directory_listing_action,
    create_open_directory_action,
    create_file_deletion_action,
    DirectoryMatchAmbiguousError,
)
from app.execution.dispatcher import dispatch_tool
from app.agents.agents import agent_for_tool
from app.execution.errors import classify_error

from app.models.task import PlannedAction
from app.models.tool import (
    ToolErrorCode,
    ToolName,
    ToolResult,
)


MAX_WORKERS = 4


def execute_action(action: PlannedAction) -> ToolResult:
    """Execute one validated PlannedAction."""

    if not isinstance(action, PlannedAction):
        raise TypeError("Expected a PlannedAction instance.")

    validated_action = PlannedAction.model_validate(
        action.model_dump(mode="python")
    )

    agent = agent_for_tool(validated_action.tool_name)
    return agent.execute(validated_action, dispatch_tool)


def _execute_action_safely(
    action: PlannedAction,
    tool_name: ToolName,
) -> ToolResult:
    """Execute an action and convert unexpected exceptions into failures."""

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
    """Validate every action before execution begins."""

    validated_actions = []

    for action in actions:
        if not isinstance(action, PlannedAction):
            raise TypeError(
                "Every action must be a PlannedAction instance."
            )

        try:
            normalized_tool_name = ToolName(action.tool_name)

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
    """Validate action IDs and dependency relationships."""

    actions_by_id: Dict[UUID, PlannedAction] = {}

    for action in actions:
        if action.action_id in actions_by_id:
            raise ValueError(
                "Duplicate action IDs are not allowed."
            )

        actions_by_id[action.action_id] = action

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
    """Execute independent actions concurrently, preserving input order."""

    if not actions:
        return []

    validated_actions = _validate_actions(actions)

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

    ordered_results: List[Optional[ToolResult]] = [
        None
    ] * len(validated_actions)

    with ThreadPoolExecutor(
        max_workers=worker_count,
        thread_name_prefix="localpilot-worker",
    ) as executor:

        future_to_index = {}

        for index, (action, tool_name) in enumerate(
            validated_actions
        ):
            future = executor.submit(
                _execute_action_safely,
                action,
                tool_name,
            )

            future_to_index[future] = index

        for future in as_completed(future_to_index):
            index = future_to_index[future]
            ordered_results[index] = future.result()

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
    """Create a failure result when a prerequisite fails."""

    return ToolResult(
        success=False,
        tool_name=ToolName(action.tool_name),
        error_code=ToolErrorCode.INTERNAL_ERROR,
        error_message=(
            "Action skipped because one or more prerequisite "
            "actions did not succeed."
        ),
    )


def _resolve_bound_action(
    action: PlannedAction,
    results_by_id: Dict[UUID, ToolResult],
) -> Tuple[Optional[PlannedAction], Optional[ToolResult]]:
    """
    Resolve a result-bound directory listing action.

    Only the successful search result can supply the directory path.
    Planner-provided arguments are never used for a bound action.
    """

    source_action_id = action.directory_listing_from

    if source_action_id is None and action.file_deletion_from is not None:
        source_action_id = action.file_deletion_from
        search_result = results_by_id.get(source_action_id)
        if search_result is None:
            return None, ToolResult(
                success=False,
                tool_name=ToolName.DELETE_TO_RECYCLE_BIN,
                error_code=ToolErrorCode.INTERNAL_ERROR,
                error_message="The required file search result is unavailable.",
            )
        try:
            generated_action = create_file_deletion_action(
                search_result,
                match_index=action.file_deletion_index,
            )
            if generated_action is None:
                return None, ToolResult(
                    success=False,
                    tool_name=ToolName.DELETE_TO_RECYCLE_BIN,
                    error_code=ToolErrorCode.NOT_FOUND,
                    error_message="No unique matching file was found to delete.",
                )
            return PlannedAction(
                action_id=action.action_id,
                tool_name=ToolName.DELETE_TO_RECYCLE_BIN,
                description=action.description,
                arguments=generated_action.arguments,
            ), None
        except Exception as error:
            error_code, error_message = classify_error(error)
            return None, ToolResult(
                success=False,
                tool_name=ToolName.DELETE_TO_RECYCLE_BIN,
                error_code=error_code,
                error_message=error_message,
            )

    if source_action_id is None:
        return action, None

    search_result = results_by_id.get(source_action_id)

    if search_result is None:
        return None, ToolResult(
            success=False,
            tool_name=ToolName(action.tool_name),
            error_code=ToolErrorCode.INTERNAL_ERROR,
            error_message=(
                "The required directory search result is unavailable."
            ),
        )

    try:
        if action.tool_name == ToolName.OPEN_DIRECTORY:
            generated_action = create_open_directory_action(search_result)
            if generated_action is None:
                return None, ToolResult(
                    success=False,
                    tool_name=ToolName.OPEN_DIRECTORY,
                    error_code=ToolErrorCode.NOT_FOUND,
                    error_message="No matching folder was found.",
                )
            return PlannedAction(
                action_id=action.action_id,
                tool_name=ToolName.OPEN_DIRECTORY,
                description=action.description,
                arguments=generated_action.arguments,
            ), None

        if action.tool_name == ToolName.COUNT_FILES:
            matches = search_result.data
            if search_result.tool_name != ToolName.SEARCH_DIRECTORIES or not search_result.success or not isinstance(matches, list):
                raise ValueError("Directory counts require a successful directory search.")
            if not matches:
                return None, ToolResult(success=False, tool_name=ToolName.COUNT_FILES, error_code=ToolErrorCode.NOT_FOUND, error_message="No matching folder was found to count.")
            if len(matches) > 1:
                raise DirectoryMatchAmbiguousError(match_count=len(matches))
            match = matches[0]
            path = match.get("path") if isinstance(match, dict) else None
            if not isinstance(path, str):
                raise ValueError("The selected directory result has no trusted path.")
            arguments = {**action.arguments, "path": path}
            return PlannedAction(action_id=action.action_id, tool_name=ToolName.COUNT_FILES, description=action.description, arguments=arguments), None

        generated_action = create_directory_listing_action(
            search_result
        )

        if generated_action is None:
            return None, ToolResult(
                success=False,
                tool_name=ToolName.LIST_DIRECTORY,
                error_code=ToolErrorCode.NOT_FOUND,
                error_message=(
                    "No matching directory was found, so its "
                    "contents could not be listed."
                ),
            )

        resolved_action = PlannedAction(
            action_id=action.action_id,
            tool_name=ToolName.LIST_DIRECTORY,
            description=action.description,
            arguments=generated_action.arguments,
            depends_on=[],
            directory_listing_from=None,
        )

        return resolved_action, None

    except DirectoryMatchAmbiguousError:
        raise

    except Exception as error:
        error_code, error_message = classify_error(error)

        return None, ToolResult(
            success=False,
            tool_name=ToolName.LIST_DIRECTORY,
            error_code=error_code,
            error_message=error_message,
        )


def _execute_actions_with_dependencies(
    actions: List[PlannedAction],
    cancellation_check: Optional[Callable[[], bool]] = None,
) -> List[ToolResult]:
    """
    Execute actions in dependency-aware parallel batches.

    Result-bound actions are resolved only after their dependencies
    have completed successfully.
    """

    if not actions:
        return []

    validated_actions = _validate_actions(actions)
    actions_by_id = _validate_dependency_graph(actions)

    results_by_id: Dict[UUID, ToolResult] = {}

    pending_ids: Set[UUID] = {
        action.action_id
        for action, _ in validated_actions
    }

    while pending_ids:

        if cancellation_check and cancellation_check():
            for action, _ in validated_actions:
                if action.action_id in pending_ids:
                    results_by_id[action.action_id] = ToolResult(
                        success=False,
                        tool_name=ToolName(action.tool_name),
                        error_code=ToolErrorCode.INTERNAL_ERROR,
                        error_message="Action cancelled by user.",
                    )
                    pending_ids.remove(action.action_id)
            break

        blocked_ids = []

        # Identify actions whose dependencies have failed.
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

        if blocked_ids:
            continue

        # Identify actions whose dependencies have all succeeded.
        ready_actions = []

        for action, _ in validated_actions:
            if action.action_id not in pending_ids:
                continue

            if all(
                dependency_id in results_by_id
                and results_by_id[dependency_id].success
                for dependency_id in action.depends_on
            ):
                ready_actions.append(action)

        if not ready_actions:
            if pending_ids:
                raise RuntimeError(
                    "Unable to resolve remaining action dependencies."
                )

            break

        executable_actions = []

        # Resolve result-bound actions before execution.
        for action in ready_actions:
            try:
                resolved_action, resolution_failure = (
                    _resolve_bound_action(
                        action,
                        results_by_id,
                    )
                )

            except DirectoryMatchAmbiguousError as error:
                error.execution_results = [
                    results_by_id[planned_action.action_id]
                    for planned_action in actions
                    if planned_action.action_id in results_by_id
                ]

                raise

            if resolution_failure is not None:
                results_by_id[action.action_id] = resolution_failure
                pending_ids.remove(action.action_id)
                continue

            if resolved_action is None:
                results_by_id[action.action_id] = ToolResult(
                    success=False,
                    tool_name=ToolName(action.tool_name),
                    error_code=ToolErrorCode.INTERNAL_ERROR,
                    error_message=(
                        "The action could not be resolved for execution."
                    ),
                )

                pending_ids.remove(action.action_id)
                continue

            executable_actions.append(resolved_action)

        # Recalculate dependencies if resolution produced failures.
        if len(executable_actions) != len(ready_actions):
            continue

        if not executable_actions:
            continue

        if cancellation_check and cancellation_check():
            for action in executable_actions:
                results_by_id[action.action_id] = ToolResult(
                    success=False,
                    tool_name=ToolName(action.tool_name),
                    error_code=ToolErrorCode.INTERNAL_ERROR,
                    error_message="Action cancelled by user.",
                )
                pending_ids.remove(action.action_id)
            continue

        ready_results = _execute_actions_in_parallel(
            executable_actions
        )

        for action, result in zip(
            executable_actions,
            ready_results,
        ):
            results_by_id[action.action_id] = result
            pending_ids.remove(action.action_id)

    return [
        results_by_id[action.action_id]
        for action in actions
    ]


def _execute_actions_sequentially(
    actions: List[PlannedAction],
    list_directory_after_search: bool = False,
    cancellation_check: Optional[Callable[[], bool]] = None,
) -> List[ToolResult]:
    """Execute actions sequentially using the legacy chaining workflow."""

    validated_actions = _validate_actions(actions)

    results = []

    for action, normalized_tool_name in validated_actions:
        if cancellation_check and cancellation_check():
            results.append(ToolResult(
                success=False,
                tool_name=normalized_tool_name,
                error_code=ToolErrorCode.INTERNAL_ERROR,
                error_message="Action cancelled by user.",
            ))
            continue

        result = _execute_action_safely(
            action,
            normalized_tool_name,
        )

        results.append(result)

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
                error.execution_results = list(results)
                raise

            except Exception as error:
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

            if listing_action is None:
                continue

            if cancellation_check and cancellation_check():
                results.append(ToolResult(
                    success=False,
                    tool_name=ToolName.LIST_DIRECTORY,
                    error_code=ToolErrorCode.INTERNAL_ERROR,
                    error_message="Action cancelled by user.",
                ))
                continue

            listing_result = _execute_action_safely(
                listing_action,
                ToolName.LIST_DIRECTORY,
            )

            results.append(listing_result)

    return results


def execute_actions(
    actions: List[PlannedAction],
    list_directory_after_search: bool = False,
    cancellation_check: Optional[Callable[[], bool]] = None,
) -> List[ToolResult]:
    """
    Execute multiple planned actions.

    Legacy mode preserves the old sequential directory-listing
    workflow. Normal mode uses dependency-aware execution and
    explicit result binding.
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
            cancellation_check=cancellation_check,
        )

    return _execute_actions_with_dependencies(
        actions,
        cancellation_check=cancellation_check,
    )
