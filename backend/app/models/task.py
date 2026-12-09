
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
    WAITING_FOR_APPROVAL = "waiting_for_approval"
    APPROVED = "approved"
    CANCEL_REQUESTED = "cancel_requested"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskType(str, Enum):
    FILE_SEARCH = "file_search"
    DIRECTORY_LISTING = "directory_listing"
    FILE_METADATA = "file_metadata"
    APPLICATION = "application"
    DESKTOP = "desktop"
    PRODUCTIVITY = "productivity"
    FILE_OPERATION = "file_operation"
    UNKNOWN = "unknown"


class TaskRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    request_id: UUID = Field(default_factory=uuid4)
    message: str = Field(min_length=1, max_length=5000)
    conversation_context: Optional[str] = Field(default=None, max_length=4000)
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

    # Bind a LIST_DIRECTORY, COUNT_FILES, or OPEN_DIRECTORY action to an
    # approved SEARCH_DIRECTORIES result.
    directory_listing_from: Optional[UUID] = None

    # For DELETE_TO_RECYCLE_BIN only: path is bound from exactly one
    # successful search_files result after the action is approved.
    file_deletion_from: Optional[UUID] = None
    file_deletion_index: Optional[int] = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_arguments(self):
        if self.directory_listing_from is not None and self.file_deletion_from is not None:
            raise ValueError("An action may use only one result binding.")

        if self.directory_listing_from is not None:
            if self.tool_name not in {ToolName.LIST_DIRECTORY, ToolName.COUNT_FILES, ToolName.OPEN_DIRECTORY}:
                raise ValueError(
                    "directory_listing_from can only be used with LIST_DIRECTORY, COUNT_FILES, or OPEN_DIRECTORY."
                )

            if self.directory_listing_from not in self.depends_on:
                raise ValueError(
                    "The directory search used for listing must "
                    "also be declared as an action dependency."
                )

            if self.tool_name in {ToolName.LIST_DIRECTORY, ToolName.OPEN_DIRECTORY} and self.arguments:
                raise ValueError(
                    "A result-bound folder action must not provide arguments. Its location is resolved from the trusted search result."
                )
            if self.tool_name == ToolName.COUNT_FILES and set(self.arguments) - {"category"}:
                raise ValueError("A result-bound count can specify only its category.")

            # Arguments are intentionally incomplete at planning
            # time. The executor will construct and validate the
            # complete LIST_DIRECTORY action after the search.
            return self

        if self.file_deletion_from is not None:
            if self.tool_name != ToolName.DELETE_TO_RECYCLE_BIN:
                raise ValueError(
                    "file_deletion_from can only be used with "
                    "DELETE_TO_RECYCLE_BIN."
                )
            if self.file_deletion_from not in self.depends_on:
                raise ValueError(
                    "The file search used for deletion must also "
                    "be declared as an action dependency."
                )
            if self.arguments:
                raise ValueError(
                    "A result-bound deletion action must not provide "
                    "its own file path."
                )
            return self

        if self.file_deletion_index is not None:
            raise ValueError("A file deletion index requires a bound file search.")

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

        actions_by_id = {
            action.action_id: action
            for action in self.actions
        }

        # Validate dependency references and result bindings.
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

            if action.directory_listing_from is not None:
                source_action = actions_by_id.get(
                    action.directory_listing_from
                )

                if source_action is None:
                    raise ValueError(
                        "The directory listing source action "
                        "does not exist in this task plan."
                    )

                if source_action.tool_name != ToolName.SEARCH_DIRECTORIES:
                    raise ValueError(
                        "A directory listing can only bind to "
                        "a SEARCH_DIRECTORIES action."
                    )

            if action.file_deletion_from is not None:
                source_action = actions_by_id.get(action.file_deletion_from)
                if source_action is None:
                    raise ValueError(
                        "The file deletion source action does not exist."
                    )
                if source_action.tool_name != ToolName.SEARCH_FILES:
                    raise ValueError(
                        "A deletion can only bind to a SEARCH_FILES action."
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


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approval_id: UUID = Field(default_factory=uuid4)
    action_ids: List[UUID] = Field(min_length=1)
    summary: str = Field(min_length=1, max_length=1000)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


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

    agent_assignments: Dict[str, str] = Field(
        default_factory=dict,
    )

    pending_approval: Optional[ApprovalRequest] = None
    approval_decision: Optional[bool] = None

    error_message: Optional[str] = None

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
