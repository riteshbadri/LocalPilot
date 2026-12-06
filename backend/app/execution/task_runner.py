
from datetime import datetime, timezone

from app.execution.executor import execute_actions

from app.models.task import (
    TaskState,
    TaskStatus,
)


def execute_task(
    task_state: TaskState,
) -> TaskState:
    """
    Execute all actions in a TaskState's plan
    and update the task lifecycle.

    Successful action results are preserved even
    when another action fails.
    """

    # --------------------------------------------------------
    # 1. Validate the task state
    # --------------------------------------------------------

    if not isinstance(task_state, TaskState):
        raise TypeError(
            "Expected a TaskState instance."
        )

    if task_state.plan is None:
        raise ValueError(
            "Cannot execute a task without a plan."
        )

    # --------------------------------------------------------
    # 2. Check whether the task can be executed
    # --------------------------------------------------------

    allowed_statuses = {
        TaskStatus.PENDING,
        TaskStatus.PLANNING,
    }

    if task_state.status not in allowed_statuses:
        raise ValueError(
            "Task cannot be executed from its current "
            f"status: {task_state.status.value}"
        )

    # --------------------------------------------------------
    # 3. Mark task as running
    # --------------------------------------------------------

    task_state.status = TaskStatus.RUNNING

    task_state.error_message = None

    task_state.updated_at = datetime.now(timezone.utc)

    # --------------------------------------------------------
    # 4. Execute all planned actions
    # --------------------------------------------------------

    results = execute_actions(
        task_state.plan.actions
    )

    # --------------------------------------------------------
    # 5. Store results
    # --------------------------------------------------------

    task_state.results = [
        result.model_dump(mode="json")
        for result in results
    ]

    # --------------------------------------------------------
    # 6. Determine final task status
    # --------------------------------------------------------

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

    # --------------------------------------------------------
    # 7. Update final timestamp
    # --------------------------------------------------------

    task_state.updated_at = datetime.now(timezone.utc)

    return task_state
