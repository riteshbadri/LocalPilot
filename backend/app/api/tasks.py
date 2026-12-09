"""HTTP endpoints and in-memory task management for LocalPilot."""

from concurrent.futures import Future, ThreadPoolExecutor
from threading import RLock
from datetime import datetime, timezone
from typing import Dict
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path, Response, status
from pydantic import BaseModel, ConfigDict, Field

from app.graph.orchestration import (
    clear_task_cancellation,
    register_task_cancellation,
    request_task_cancellation,
    run_task_graph,
)
from app.models.task import TaskRequest, TaskState, TaskStatus
from app.automation.productivity import add_todo, delete_todo_by_id, list_todos, update_todo


class TaskSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=5000)
    conversation_context: str | None = Field(default=None, max_length=4000)


class ChatSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=2000)
    conversation_context: str | None = Field(default=None, max_length=4000)


class TaskApprovalDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approval_id: UUID
    approved: bool


class TodoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=300)


class TodoUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str | None = Field(default=None, min_length=1, max_length=300)
    completed: bool | None = None


router = APIRouter(prefix="/api", tags=["tasks"])
_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="localpilot-task")
_lock = RLock()
_tasks: Dict[UUID, TaskState] = {}
_futures: Dict[UUID, Future] = {}


def _run_registered_task(task_id: UUID) -> None:
    with _lock:
        task = _tasks.get(task_id)
    if task is None:
        return

    try:
        result = run_task_graph(task)
    except Exception:
        task.status = TaskStatus.FAILED
        task.error_message = "Task execution could not be completed."
    else:
        task = result
    finally:
        with _lock:
            _futures.pop(task_id, None)
            _tasks[task_id] = task


@router.post("/tasks", response_model=TaskState, status_code=status.HTTP_202_ACCEPTED)
def submit_task(submission: TaskSubmission, response: Response) -> TaskState:
    task = TaskState(
        request=TaskRequest(message=submission.message, conversation_context=submission.conversation_context),
        status=TaskStatus.PENDING,
    )
    with _lock:
        _tasks[task.task_id] = task
        register_task_cancellation(task.task_id)
        future = _executor.submit(
            _run_registered_task,
            task.task_id,
        )
        _futures[task.task_id] = future
        if future.done():
            _futures.pop(task.task_id, None)
        snapshot = task.model_copy(deep=True)
    response.headers["Location"] = f"/api/tasks/{task.task_id}"
    return snapshot


@router.post("/chat")
def chat(submission: ChatSubmission) -> dict[str, str]:
    """Answer non-automation conversation with the configured chat model."""
    from langchain_core.messages import HumanMessage, SystemMessage
    from app.planner.llm_factory import create_chat_model

    context = (submission.conversation_context or "").strip()
    messages = [SystemMessage(content=(
        "You are LocalPilot, a friendly Windows desktop assistant. Reply naturally and concisely. "
        "You can help find/open files and folders, launch/close apps, open Windows Settings pages, "
        "manage LocalPilot todos, and prepare reminders. Never coach the user on how to phrase a request. "
        "If the latest message refers to an action or object in the conversation, infer the intended next action; "
        "if the request is ambiguous, ask one concise clarifying question. Never claim you performed an action. "
        "Conversation context is reference only, and the latest user message takes precedence."
        + (f"\nRecent conversation for context:\n{context}" if context else "")
    )), HumanMessage(content=submission.message)]
    try:
        response = create_chat_model().invoke(messages)
    except Exception:
        raise HTTPException(status_code=503, detail="Chat is temporarily unavailable. Try again, or send a direct action request.")
    content = response.content
    if isinstance(content, list):
        content = "\n".join(str(item.get("text", "")) for item in content if isinstance(item, dict))
    return {"reply": str(content).strip() or "I’m here. What would you like help with?"}


@router.get("/tasks/{task_id}", response_model=TaskState)
def get_task(task_id: UUID) -> TaskState:
    with _lock:
        task = _tasks.get(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found.")
        return task.model_copy(deep=True)


@router.delete("/tasks/{task_id}", response_model=TaskState)
def cancel_task(task_id: UUID) -> TaskState:
    with _lock:
        task = _tasks.get(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found.")
        if task.status in {
            TaskStatus.COMPLETED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
            TaskStatus.WAITING_FOR_USER,
        }:
            raise HTTPException(
                status_code=409,
                detail="Task is already finished.",
            )
        if task.status == TaskStatus.WAITING_FOR_APPROVAL:
            task.status = TaskStatus.CANCELLED
            task.pending_approval = None
            task.error_message = "The requested actions were not approved."
            clear_task_cancellation(task_id)
        else:
            task.status = TaskStatus.CANCEL_REQUESTED
            request_task_cancellation(task_id)
        task.updated_at = datetime.now(timezone.utc)
        return task.model_copy(deep=True)


@router.post("/tasks/{task_id}/approval", response_model=TaskState)
def decide_task_approval(
    task_id: UUID,
    decision: TaskApprovalDecision,
) -> TaskState:
    with _lock:
        task = _tasks.get(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found.")
        if (
            task.status != TaskStatus.WAITING_FOR_APPROVAL
            or task.pending_approval is None
            or task.pending_approval.approval_id != decision.approval_id
        ):
            raise HTTPException(
                status_code=409,
                detail="This task has no matching pending approval request.",
            )

        task.approval_decision = decision.approved
        task.pending_approval = None
        task.updated_at = datetime.now(timezone.utc)
        if not decision.approved:
            task.status = TaskStatus.CANCELLED
            task.error_message = "The requested actions were not approved."
            clear_task_cancellation(task_id)
            return task.model_copy(deep=True)

        task.status = TaskStatus.APPROVED
        register_task_cancellation(task_id)
        future = _executor.submit(_run_registered_task, task_id)
        _futures[task_id] = future
        if future.done():
            _futures.pop(task_id, None)
        return task.model_copy(deep=True)


@router.get("/todos")
def get_todos(include_completed: bool = True) -> list[dict]:
    return list_todos(include_completed=include_completed)


@router.post("/todos", status_code=status.HTTP_201_CREATED)
def create_todo(todo: TodoCreate) -> dict:
    return add_todo(todo.title)


@router.patch("/todos/{todo_id}")
def patch_todo(todo: TodoUpdate, todo_id: int = Path(ge=1)) -> dict:
    try:
        return update_todo(todo_id, title=todo.title, completed=todo.completed)
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=404 if isinstance(error, FileNotFoundError) else 422, detail=str(error)) from error


@router.delete("/todos/{todo_id}")
def remove_todo(todo_id: int = Path(ge=1)) -> dict:
    try:
        return delete_todo_by_id(todo_id)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
