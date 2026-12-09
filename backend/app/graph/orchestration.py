"""LangGraph workflow for LocalPilot task planning and execution."""

from typing import Dict, Optional, TypedDict
from threading import Event, Lock
from uuid import UUID
from datetime import datetime, timezone
import logging

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.models.task import ApprovalRequest, TaskState, TaskStatus, TaskPlan
from app.agents.agents import assign_action_agents
from app.models.tool import ToolName


class OrchestrationState(TypedDict):
    task: TaskState
    error: Optional[str]
    agent_assignments: Dict[str, str]


_cancellation_lock = Lock()
_cancellation_events: dict[UUID, Event] = {}

APPROVAL_REQUIRED_TOOLS = {
    ToolName.DELETE_TO_RECYCLE_BIN,
    ToolName.CREATE_CALENDAR_REMINDER,
}
logger = logging.getLogger(__name__)


def register_task_cancellation(task_id: UUID) -> None:
    with _cancellation_lock:
        _cancellation_events.setdefault(task_id, Event())


def request_task_cancellation(task_id: UUID) -> None:
    with _cancellation_lock:
        _cancellation_events.setdefault(task_id, Event()).set()


def clear_task_cancellation(task_id: UUID) -> None:
    with _cancellation_lock:
        _cancellation_events.pop(task_id, None)


def _is_cancelled(task_id: UUID) -> bool:
    with _cancellation_lock:
        event = _cancellation_events.get(task_id)
        return bool(event and event.is_set())


def _has_cancellation_registration(task_id: UUID) -> bool:
    with _cancellation_lock:
        return task_id in _cancellation_events


def _mark_cancelled(task: TaskState) -> None:
    task.status = TaskStatus.CANCELLED
    task.error_message = "Task cancelled by user."
    task.updated_at = datetime.now(timezone.utc)


def receive_request(state: OrchestrationState) -> dict:
    task = state["task"]
    if _is_cancelled(task.task_id):
        _mark_cancelled(task)
        return {"task": task, "error": "cancelled"}
    if task.status == TaskStatus.PENDING:
        task.status = TaskStatus.PLANNING
    return {"task": task}


def _after_receive(state: OrchestrationState) -> str:
    task = state["task"]
    if task.status == TaskStatus.APPROVED:
        return "execute"
    if task.status == TaskStatus.CANCELLED:
        return "finalize"
    return "plan"


def plan_task_node(state: OrchestrationState) -> dict:
    # Resolve through the public orchestration module so existing planner
    # injection points remain available to callers and tests.
    from app.orchestrator import plan_task

    task = state["task"]
    if _is_cancelled(task.task_id):
        _mark_cancelled(task)
        return {"task": task, "error": "cancelled"}
    try:
        if task.request.conversation_context:
            task.plan = plan_task(task.request.message, task.request.conversation_context)
        else:
            task.plan = plan_task(task.request.message)
        task.error_message = None
        return {"task": task, "error": None}
    except Exception:
        logger.exception("Task planning failed for task %s", task.task_id)
        task.status = TaskStatus.FAILED
        task.error_message = "Task planning failed. Check the backend terminal for details and verify the Groq API configuration."
        return {"task": task, "error": "planning_failed"}


def validate_plan_node(state: OrchestrationState) -> dict:
    task = state["task"]
    if _is_cancelled(task.task_id):
        _mark_cancelled(task)
        return {"task": task, "error": "cancelled"}
    try:
        if task.plan is None:
            raise ValueError("Planner did not provide a task plan.")
        task.plan = TaskPlan.model_validate(
            task.plan.model_dump(mode="python")
        )
        return {"task": task, "error": None}
    except Exception:
        task.status = TaskStatus.FAILED
        task.error_message = "The generated task plan is invalid."
        return {"task": task, "error": "validation_failed"}


def execute_actions_node(state: OrchestrationState) -> dict:
    from app.orchestrator import execute_task

    task = state["task"]
    if _is_cancelled(task.task_id):
        _mark_cancelled(task)
        return {"task": task, "error": "cancelled"}
    try:
        if _has_cancellation_registration(task.task_id):
            result = execute_task(
                task,
                cancellation_check=lambda: _is_cancelled(task.task_id),
            )
        else:
            result = execute_task(task)
        return {"task": result, "error": None}
    except Exception:
        task.status = TaskStatus.FAILED
        task.error_message = "Task execution could not be completed."
        return {"task": task, "error": "execution_failed"}


def select_agents_node(state: OrchestrationState) -> dict:
    task = state["task"]
    if task.plan is None:
        task.status = TaskStatus.FAILED
        task.error_message = "A task plan is required before agent selection."
        return {"task": task, "error": "agent_selection_failed"}
    assignments = assign_action_agents(task.plan.actions)
    task.agent_assignments = assignments
    return {"task": task, "agent_assignments": assignments, "error": None}


def _after_agent_selection(state: OrchestrationState) -> str:
    task = state["task"]
    if state.get("error"):
        return "finalize"
    if any(
        action.tool_name == ToolName.DELETE_TO_RECYCLE_BIN
        and action.file_deletion_from is not None
        for action in task.plan.actions
    ):
        return "preflight_delete"
    if any(
        action.tool_name in APPROVAL_REQUIRED_TOOLS
        for action in task.plan.actions
    ):
        return "approval"
    return "execute"


def preflight_deletion_node(state: OrchestrationState) -> dict:
    """Search delete targets before asking the user to approve an exact path."""
    from app.execution.executor import execute_actions

    task = state["task"]
    assert task.plan is not None
    search_ids = {
        action.file_deletion_from
        for action in task.plan.actions
        if action.tool_name == ToolName.DELETE_TO_RECYCLE_BIN and action.file_deletion_from is not None
    }
    searches = [
        action for action in task.plan.actions
        if action.action_id in search_ids and action.tool_name == ToolName.SEARCH_FILES
    ]
    if not searches or len(searches) != len(search_ids):
        task.status = TaskStatus.FAILED
        task.error_message = "The file deletion could not be tied to a validated file search."
        return {"task": task, "error": "delete_preflight_failed"}
    results = execute_actions(searches)
    task.results = []
    for action, result in zip(searches, results):
        item = result.model_dump(mode="json")
        item["action_id"] = str(action.action_id)
        task.results.append(item)
    results_by_id = {action.action_id: result for action, result in zip(searches, results)}
    pinned_deletions = {}
    for deletion in task.plan.actions:
        if deletion.tool_name != ToolName.DELETE_TO_RECYCLE_BIN or deletion.file_deletion_from is None:
            continue
        search_result = results_by_id.get(deletion.file_deletion_from)
        if search_result is None or not search_result.success:
            task.status = TaskStatus.FAILED
            task.error_message = "The target file could not be verified, so nothing was deleted."
            return {"task": task, "error": "delete_preflight_failed"}
        if search_result.error_message:
            task.status = TaskStatus.FAILED
            task.error_message = "The search was incomplete, so LocalPilot cannot safely identify a unique file. Narrow the search to a folder."
            return {"task": task, "error": "delete_preflight_incomplete"}
        matches = search_result.data
        if not isinstance(matches, list) or not matches:
            task.status = TaskStatus.FAILED
            task.error_message = "No matching file was found; nothing was deleted."
            return {"task": task, "error": "delete_preflight_no_match"}
        if deletion.file_deletion_index is None and len(matches) != 1:
            task.status = TaskStatus.WAITING_FOR_USER
            task.error_message = f"Found {len(matches)} files. Select the exact file to delete, or narrow the search."
            return {"task": task, "error": None}
        selected_index = deletion.file_deletion_index or 0
        if selected_index >= len(matches):
            task.status = TaskStatus.FAILED
            task.error_message = "A selected file is no longer in the verified search results. Search again before deleting."
            return {"task": task, "error": "delete_preflight_selection_missing"}
        selected = matches[selected_index]
        if not isinstance(selected, dict) or not isinstance(selected.get("path"), str):
            task.status = TaskStatus.FAILED
            task.error_message = "The selected result did not contain a safe file path. Nothing was deleted."
            return {"task": task, "error": "delete_preflight_malformed_result"}
        pinned_deletions[deletion.action_id] = deletion.model_copy(update={
            "arguments": {"file_path": selected["path"]},
            "depends_on": [],
            "file_deletion_from": None,
            "file_deletion_index": None,
        })

    # Pin the exact approved paths into the plan. Approval execution must not
    # rerun a fuzzy search and accidentally select a different file.
    replacement_actions = [pinned_deletions.get(action.action_id, action) for action in task.plan.actions]
    used_dependencies = {dependency for action in replacement_actions for dependency in action.depends_on}
    replacement_actions = [
        action for action in replacement_actions
        if action.action_id not in search_ids or action.action_id in used_dependencies
    ]
    task.plan = task.plan.model_copy(update={"actions": replacement_actions})
    return {"task": task, "error": None}


def _after_deletion_preflight(state: OrchestrationState) -> str:
    task = state["task"]
    if state.get("error") or task.status == TaskStatus.FAILED:
        return "finalize"
    if task.status == TaskStatus.WAITING_FOR_USER:
        return "finalize"
    return "approval"


def request_approval_node(state: OrchestrationState) -> dict:
    task = state["task"]
    assert task.plan is not None
    actions = [
        action for action in task.plan.actions
        if action.tool_name in APPROVAL_REQUIRED_TOOLS
    ]
    summary_parts = []
    search_results = {
        result.get("action_id"): result
        for result in task.results
        if isinstance(result, dict)
    }
    for action in actions:
        if action.tool_name == ToolName.DELETE_TO_RECYCLE_BIN:
            target_path = action.arguments.get("file_path")
            if action.file_deletion_from is not None:
                prerequisite = search_results.get(str(action.file_deletion_from))
                if prerequisite and isinstance(prerequisite.get("data"), list):
                    index = action.file_deletion_index or 0
                    if index < len(prerequisite["data"]):
                        target_path = prerequisite["data"][index].get("path")
            target_name = str(target_path).replace("/", "\\").rsplit("\\", 1)[-1] if target_path else "selected file"
            summary_parts.append(f"Move “{target_name}” to the Recycle Bin?\nLocation: {target_path or 'unavailable'}")
        else:
            summary_parts.append(action.description)
    task.pending_approval = ApprovalRequest(
        action_ids=[action.action_id for action in actions],
        summary="Please review and approve:\n" + "\n\n".join(summary_parts),
    )
    task.approval_decision = None
    task.status = TaskStatus.WAITING_FOR_APPROVAL
    task.updated_at = datetime.now(timezone.utc)
    return {"task": task}


def finalize_task_node(state: OrchestrationState) -> dict:
    task = state["task"]
    if task.status in {TaskStatus.PENDING, TaskStatus.PLANNING, TaskStatus.RUNNING}:
        task.status = TaskStatus.FAILED
        task.error_message = "Task ended without a final status."
    return {"task": task}


def _after_planning(state: OrchestrationState) -> str:
    return "finalize" if state.get("error") else "validate"


def _after_validation(state: OrchestrationState) -> str:
    return "finalize" if state.get("error") else "agents"


def build_orchestration_graph(checkpointer=None):
    graph = StateGraph(OrchestrationState)
    graph.add_node("receive_request", receive_request)
    graph.add_node("plan_task", plan_task_node)
    graph.add_node("validate_plan", validate_plan_node)
    graph.add_node("select_agents", select_agents_node)
    graph.add_node("request_approval", request_approval_node)
    graph.add_node("preflight_deletion", preflight_deletion_node)
    graph.add_node("execute_actions", execute_actions_node)
    graph.add_node("finalize_task", finalize_task_node)

    graph.add_edge(START, "receive_request")
    graph.add_conditional_edges(
        "receive_request",
        _after_receive,
        {"plan": "plan_task", "execute": "execute_actions", "finalize": "finalize_task"},
    )
    graph.add_conditional_edges(
        "plan_task",
        _after_planning,
        {"validate": "validate_plan", "finalize": "finalize_task"},
    )
    graph.add_conditional_edges(
        "validate_plan",
        _after_validation,
        {"agents": "select_agents", "finalize": "finalize_task"},
    )
    graph.add_conditional_edges(
        "select_agents",
        _after_agent_selection,
        {"preflight_delete": "preflight_deletion", "approval": "request_approval", "execute": "execute_actions", "finalize": "finalize_task"},
    )
    graph.add_conditional_edges(
        "preflight_deletion",
        _after_deletion_preflight,
        {"approval": "request_approval", "finalize": "finalize_task"},
    )
    graph.add_edge("request_approval", END)
    graph.add_edge("execute_actions", "finalize_task")
    graph.add_edge("finalize_task", END)
    return graph.compile(checkpointer=checkpointer)


_checkpointer = MemorySaver()
_orchestration_graph = build_orchestration_graph(_checkpointer)


def run_task_graph(task: TaskState) -> TaskState:
    """Run one isolated task through the compiled, checkpointed graph."""
    try:
        result = _orchestration_graph.invoke(
            {
                "task": task,
                "error": None,
                "agent_assignments": {},
            },
            config={"configurable": {"thread_id": str(task.task_id)}},
        )
        return result["task"]
    finally:
        clear_task_cancellation(task.task_id)
