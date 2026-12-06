
from datetime import datetime, timezone

from app.models.task import (
    TaskRequest,
    TaskState,
    TaskStatus,
)
from app.planner.planner import plan_task
from app.execution.task_runner import execute_task


def process_user_request(
    user_request: str,
) -> TaskState:
    """
    Process a user request through the complete backend pipeline.

    User request -> Task creation -> LLM planning
    -> Tool execution -> Final TaskState
    """

    # --------------------------------------------------------
    # 1. Create and validate the incoming request
    # --------------------------------------------------------

    request = TaskRequest(
        message=user_request,
    )

    # --------------------------------------------------------
    # 2. Create the initial task state
    # --------------------------------------------------------

    task_state = TaskState(
        request=request,
        status=TaskStatus.PLANNING,
    )

    # --------------------------------------------------------
    # 3. Generate the execution plan
    # --------------------------------------------------------

    try:
        task_plan = plan_task(
            request.message,
        )

        task_state.plan = task_plan

    except Exception:
        task_state.status = TaskStatus.FAILED

        # Do not expose API keys, internal exceptions,
        # or implementation details to the UI.
        task_state.error_message = (
            "Task planning failed. Please try again."
        )

        task_state.updated_at = datetime.now(timezone.utc)

        return task_state

    # --------------------------------------------------------
    # 4. Execute the generated plan
    # --------------------------------------------------------

    try:
        task_state = execute_task(
            task_state,
        )

    except Exception:
        task_state.status = TaskStatus.FAILED

        task_state.error_message = (
            "Task execution could not be completed."
        )

        task_state.updated_at = datetime.now(timezone.utc)

    # --------------------------------------------------------
    # 5. Return the final task state
    # --------------------------------------------------------

    return task_state
