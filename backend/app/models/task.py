from datetime import datetime, timezone
from enum import Enum
from typing import Any, List, Dict, Optional
from uuid import UUID, uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from app.models.tool import ToolName, validate_tool_input


class TaskStatus(str, Enum):
    PENDING = "pending"
    PLANNING = "planning"
    RUNNING = "running"
    WAITING_FOR_USER = "waiting_for_user"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskType(str, Enum):
    FILE_SEARCH = "file_search"
    DIRECTORY_LISTING = "directory_listing"
    FILE_METADATA = "file_metadata"
    UNKNOWN = "unknown"


class TaskRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    request_id: UUID = Field(default_factory=uuid4)
    message: str = Field(min_length=1, max_length=5000)
    submitted_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class PlannedAction(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    action_id: UUID = Field(default_factory=uuid4)

    tool_name: ToolName

    description: str = Field(
        min_length=1,
        max_length=500,
    )

    arguments: Dict[str, Any] = Field(
        default_factory=dict,
    )

    # UUIDs of actions that must complete before this action.
    depends_on: List[UUID] = Field(
        default_factory=list,
    )

    @model_validator(mode="after")
    def validate_arguments(self):
        validated_input = validate_tool_input(
            tool_name=self.tool_name,
            arguments=self.arguments,
        )

        self.arguments = validated_input.model_dump(
            mode="json",
            exclude_none=True,
        )

        return self


class TaskPlan(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    task_type: TaskType

    actions: List[PlannedAction] = Field(
        default_factory=list,
    )

    reasoning_summary: str = Field(
        default="",
        max_length=1000,
    )

    # Retained temporarily for compatibility with the existing
    # directory-search chaining implementation.
    list_directory_after_search: bool = False

    @model_validator(mode="after")
    def validate_action_dependencies(self):

        action_ids = [
            action.action_id
            for action in self.actions
        ]

        # Every action must have a unique internal ID.
        if len(action_ids) != len(set(action_ids)):
            raise ValueError(
                "Every planned action must have a unique action_id."
            )

        known_action_ids = set(action_ids)

        # Validate that all dependency references exist.
        for action in self.actions:

            if action.action_id in action.depends_on:
                raise ValueError(
                    f"Action {action.action_id} cannot depend on itself."
                )

            if len(action.depends_on) != len(set(action.depends_on)):
                raise ValueError(
                    f"Action {action.action_id} contains duplicate dependencies."
                )

            for dependency_id in action.depends_on:

                if dependency_id not in known_action_ids:
                    raise ValueError(
                        f"Action {action.action_id} depends on "
                        f"unknown action {dependency_id}."
                    )

        # Detect circular dependencies using depth-first search.
        dependency_map = {
            action.action_id: action.depends_on
            for action in self.actions
        }

        visited = set()
        currently_visiting = set()

        def visit(action_id: UUID):

            if action_id in currently_visiting:
                raise ValueError(
                    "Circular action dependencies detected."
                )

            if action_id in visited:
                return

            currently_visiting.add(action_id)

            for dependency_id in dependency_map[action_id]:
                visit(dependency_id)

            currently_visiting.remove(action_id)
            visited.add(action_id)

        for action_id in action_ids:
            visit(action_id)

        return self

    @model_validator(mode="after")
    def validate_chaining_intent(self):

        if self.list_directory_after_search:

            search_actions = [
                action
                for action in self.actions
                if action.tool_name == ToolName.SEARCH_DIRECTORIES
            ]

            if len(search_actions) != 1:
                raise ValueError(
                    "Directory listing chaining requires "
                    "exactly one directory search action."
                )

        return self


class TaskState(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    task_id: UUID = Field(default_factory=uuid4)

    request: TaskRequest

    status: TaskStatus = TaskStatus.PENDING

    plan: Optional[TaskPlan] = None

    results: List[Dict[str, Any]] = Field(
        default_factory=list,
    )

    error_message: Optional[str] = None

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )