
from functools import lru_cache
from typing import List, Optional
from uuid import uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)
from langchain_core.runnables import Runnable

from app.models.task import (
    PlannedAction,
    TaskPlan,
    TaskType,
)
from app.models.tool import ToolName
from app.planner.llm_factory import create_chat_model
from app.planner.prompts import build_planner_prompt


class PlannerActionOutput(BaseModel):
    """
    Defines the action structure expected from the LLM.

    action_key is a temporary, human-readable reference.
    The application generates the actual UUID.

    directory_listing_from identifies the SEARCH_DIRECTORIES
    action whose result will supply a listing location.
    """

    model_config = ConfigDict(extra="forbid")

    action_key: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=64,
        pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,63}$",
    )

    tool_name: ToolName

    description: str = Field(
        min_length=1,
        max_length=500,
    )

    arguments: dict = Field(
        default_factory=dict,
    )

    # References to other actions' action_key values.
    depends_on: List[str] = Field(
        default_factory=list,
    )

    # Symbolic reference to the directory search that supplies
    # the location for this LIST_DIRECTORY action.
    directory_listing_from: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=64,
        pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,63}$",
    )

    @field_validator("depends_on")
    @classmethod
    def validate_dependencies(cls, values):
        normalized = []

        for value in values:
            value = value.strip()

            if not value:
                raise ValueError(
                    "Dependency references cannot be empty."
                )

            normalized.append(value)

        if len(normalized) != len(set(normalized)):
            raise ValueError(
                "Duplicate dependency references are not allowed."
            )

        return normalized


class PlannerOutput(BaseModel):
    """
    Defines the complete structured response expected from the LLM.
    """

    model_config = ConfigDict(extra="forbid")

    task_type: TaskType

    actions: List[PlannerActionOutput] = Field(
        default_factory=list,
    )

    reasoning_summary: str = Field(
        default="",
        max_length=1000,
    )

    # Retained temporarily for backward compatibility.
    list_directory_after_search: bool = False


@lru_cache(maxsize=1)
def create_planner() -> Runnable:
    """
    Create and cache the LangChain planner pipeline.

    User request -> Prompt -> Groq -> PlannerOutput

    The chain is constructed once and reused for subsequent
    planning requests.

    Each invocation still sends a new request to the LLM.
    """

    chat_model = create_chat_model()

    structured_model = chat_model.with_structured_output(
        PlannerOutput,
        method="function_calling",
    )

    planner_chain = build_planner_prompt() | structured_model

    return planner_chain


def plan_task(user_request: str) -> TaskPlan:
    """
    Generate an LLM plan and convert it into the application's
    validated TaskPlan model.

    The LLM supplies temporary action references.
    The application generates UUIDs and resolves dependencies
    and directory-listing source references.
    """

    user_request = user_request.strip()

    if not user_request:
        raise ValueError("User request cannot be empty.")

    planner = create_planner()

    result = planner.invoke({
        "user_request": user_request,
    })

    if not isinstance(result, PlannerOutput):
        raise TypeError(
            "Planner returned an unexpected result. "
            "Expected a PlannerOutput."
        )

    # --------------------------------------------------------
    # STEP 1: Assign a reference to every planner action.
    # --------------------------------------------------------

    action_keys = []

    for index, action in enumerate(result.actions):

        # Backward compatibility:
        # older planner responses may not contain action_key.
        action_key = (
            action.action_key
            if action.action_key is not None
            else f"action_{index + 1}"
        )

        action_keys.append(action_key)

    if len(action_keys) != len(set(action_keys)):
        raise ValueError(
            "Planner returned duplicate action_key values."
        )

    # --------------------------------------------------------
    # STEP 2: Generate application-owned UUIDs.
    # --------------------------------------------------------

    action_id_map = {
        action_key: uuid4()
        for action_key in action_keys
    }

    # --------------------------------------------------------
    # STEP 3: Resolve dependencies and result bindings.
    # --------------------------------------------------------

    planned_actions = []

    for action_key, action in zip(
        action_keys,
        result.actions,
    ):
        resolved_dependencies = []

        for dependency_key in action.depends_on:
            if dependency_key not in action_id_map:
                raise ValueError(
                    f"Planner action '{action_key}' depends on "
                    f"unknown action reference '{dependency_key}'."
                )

            resolved_dependencies.append(
                action_id_map[dependency_key]
            )

        directory_listing_source_id = None

        if action.directory_listing_from is not None:
            source_key = action.directory_listing_from

            if source_key not in action_id_map:
                raise ValueError(
                    f"Planner action '{action_key}' references "
                    f"unknown directory search action '{source_key}'."
                )

            directory_listing_source_id = action_id_map[source_key]

        planned_actions.append(
            PlannedAction(
                action_id=action_id_map[action_key],
                tool_name=action.tool_name,
                description=action.description,
                arguments=action.arguments,
                depends_on=resolved_dependencies,
                directory_listing_from=directory_listing_source_id,
            )
        )

    # --------------------------------------------------------
    # STEP 4: Construct and validate the final TaskPlan.
    # --------------------------------------------------------

    return TaskPlan(
        task_type=result.task_type,
        actions=planned_actions,
        reasoning_summary=result.reasoning_summary,
        list_directory_after_search=(
            result.list_directory_after_search
        ),
    )
