
from datetime import datetime, timezone
from typing import Callable, Optional

from app.execution.action_chaining import (
    DirectoryMatchAmbiguousError,
)

from app.execution.executor import execute_actions

from app.models.task import (
    TaskState,
    TaskStatus,
)


def execute_task(
    task_state: TaskState,
    cancellation_check: Optional[Callable[[], bool]] = None,
) -> TaskState:
    """
    Execute all actions in a TaskState's plan
    and update the task lifecycle.

    Successful action results are preserved even
    when another action fails.

    Tasks requiring directory clarification are moved
    to WAITING_FOR_USER.
    """

    if not isinstance(task_state, TaskState):
        raise TypeError(
            "Expected a TaskState instance."
        )

    if task_state.plan is None:
        raise ValueError(
            "Cannot execute a task without a plan."
        )

    allowed_statuses = {
        TaskStatus.PENDING,
        TaskStatus.PLANNING,
        TaskStatus.APPROVED,
    }

    if task_state.status == TaskStatus.APPROVED and not task_state.approval_decision:
        raise ValueError("An approved task must have an affirmative approval decision.")

    if task_state.status not in allowed_statuses:
        raise ValueError(
            "Task cannot be executed from its current "
            f"status: {task_state.status.value}"
        )

    task_state.status = TaskStatus.RUNNING
    task_state.error_message = None
    task_state.updated_at = datetime.now(timezone.utc)

    try:
        execution_options = {
            "list_directory_after_search": (
                task_state.plan.list_directory_after_search
            )
        }
        if cancellation_check is not None:
            execution_options["cancellation_check"] = cancellation_check

        results = execute_actions(task_state.plan.actions, **execution_options)

    except DirectoryMatchAmbiguousError as error:

        # Preserve the search result so the frontend
        # can eventually display the matching directories.
        task_state.results = [
            result.model_dump(mode="json")
            for result in error.execution_results
        ]

        task_state.status = TaskStatus.WAITING_FOR_USER

        task_state.error_message = (
            f"Found {error.match_count} matching directories. "
            "Please select the directory you want to open."
        )

        task_state.updated_at = datetime.now(timezone.utc)

        return task_state

    task_state.results = [
        result.model_dump(mode="json")
        for result in results
    ]

    if cancellation_check and cancellation_check():
        task_state.status = TaskStatus.CANCELLED
        task_state.error_message = "Task cancelled by user."
        task_state.updated_at = datetime.now(timezone.utc)
        return task_state

    failed_results = [
        result
        for result in results
        if not result.success
    ]

    if failed_results:
        task_state.status = TaskStatus.FAILED

        task_state.error_message = (
            f"{len(failed_results)} of "
            f"{len(results)} action(s) failed."
        )

    else:
        task_state.status = TaskStatus.COMPLETED
        task_state.error_message = None

    task_state.updated_at = datetime.now(timezone.utc)

    return task_state
