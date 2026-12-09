
from app.models.task import (
    TaskRequest,
    TaskState,
    TaskStatus,
)
from app.planner.planner import plan_task
from app.execution.task_runner import execute_task
from app.graph.orchestration import run_task_graph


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

    task_state = TaskState(
        request=request,
        status=TaskStatus.PLANNING,
    )
    return run_task_graph(task_state)
