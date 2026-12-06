
from typing import List

from pydantic import BaseModel, ConfigDict, Field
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

    Internal identifiers are deliberately excluded.
    """

    model_config = ConfigDict(extra="forbid")

    tool_name: ToolName

    description: str = Field(
        min_length=1,
        max_length=500,
    )

    arguments: dict = Field(
        default_factory=dict,
    )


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

    # The planner requests chaining, but does not construct
    # the path for the subsequent directory-listing action.
    list_directory_after_search: bool = False


def create_planner() -> Runnable:
    """
    Create the LangChain planner pipeline.

    User request -> Prompt -> Groq -> PlannerOutput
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

    The LLM does not generate internal UUIDs.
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

    # Convert the LLM response into application-owned models.
    planned_actions = [
        PlannedAction(
            tool_name=action.tool_name,
            description=action.description,
            arguments=action.arguments,
        )
        for action in result.actions
    ]

    # Construct the final validated TaskPlan.
    return TaskPlan(
        task_type=result.task_type,
        actions=planned_actions,
        reasoning_summary=result.reasoning_summary,
        list_directory_after_search=(
            result.list_directory_after_search
        ),
    )
