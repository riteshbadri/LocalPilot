
from datetime import datetime, timezone
from enum import Enum
from typing import Any, List, Dict, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator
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

    message: str = Field(
        min_length=1,
        max_length=5000,
    )

    submitted_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


# class PlannedAction(BaseModel):
#     model_config = ConfigDict(
#         extra="forbid",
#         str_strip_whitespace=True,
#     )

#     action_id: UUID = Field(default_factory=uuid4)

#     tool_name: str = Field(
#         min_length=1,
#         max_length=100,
#     )

#     description: str = Field(
#         min_length=1,
#         max_length=500,
#     )

#     arguments: Dict[str, Any] = Field(
#         default_factory=dict
#     )

class PlannedAction(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    action_id: UUID = Field(
        default_factory=uuid4
    )

    tool_name: ToolName

    description: str = Field(
        min_length=1,
        max_length=500,
    )

    arguments: Dict[str, Any] = Field(
        default_factory=dict
    )

    @model_validator(mode="after")
    def validate_arguments(self):
        """
        Validate arguments against the input model
        belonging to the selected tool.
        """

        validated_input = validate_tool_input(
            tool_name=self.tool_name,
            arguments=self.arguments,
        )

        # Store normalized, JSON-compatible arguments.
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
        default_factory=list
    )

    reasoning_summary: str = Field(
        default="",
        max_length=1000,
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
        default_factory=list
    )

    error_message: Optional[str] = None

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
