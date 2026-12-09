"""Small tool agents that enforce capability boundaries."""

from dataclasses import dataclass
from typing import Callable

from app.models.task import PlannedAction
from app.models.tool import ToolName, ToolResult


ToolDispatcher = Callable[..., ToolResult]


@dataclass(frozen=True)
class ToolAgent:
    name: str
    supported_tools: frozenset[ToolName]

    def execute(
        self,
        action: PlannedAction,
        dispatcher: ToolDispatcher,
    ) -> ToolResult:
        if action.tool_name not in self.supported_tools:
            raise ValueError(
                f"{self.name} cannot execute {action.tool_name.value}."
            )
        return dispatcher(
            tool_name=action.tool_name,
            arguments=action.arguments,
        )


FILE_AGENT = ToolAgent(
    name="file_agent",
    supported_tools=frozenset({
        ToolName.SEARCH_FILES,
        ToolName.COUNT_FILES,
        ToolName.CREATE_FILE,
        ToolName.RESTORE_FROM_RECYCLE_BIN,
        ToolName.SEARCH_DIRECTORIES,
        ToolName.OPEN_DIRECTORY,
        ToolName.LIST_DIRECTORY,
        ToolName.GET_FILE_METADATA,
        ToolName.DELETE_TO_RECYCLE_BIN,
        ToolName.OPEN_FILE,
    }),
)

DESKTOP_AGENT = ToolAgent(
    name="desktop_agent",
    supported_tools=frozenset({
        ToolName.SEARCH_APPLICATIONS,
        ToolName.LAUNCH_APPLICATION,
        ToolName.LIST_OPEN_WINDOWS,
        ToolName.CLOSE_WINDOW,
        ToolName.OPEN_SETTINGS_PAGE,
        ToolName.OPEN_CLOCK,
    }),
)

PRODUCTIVITY_AGENT = ToolAgent(
    name="productivity_agent",
    supported_tools=frozenset({
        ToolName.ADD_TODO,
        ToolName.LIST_TODOS,
        ToolName.COMPLETE_TODO,
        ToolName.DELETE_TODO,
        ToolName.DELETE_ALL_TODOS,
        ToolName.CREATE_CALENDAR_REMINDER,
    }),
)

AGENTS = (FILE_AGENT, DESKTOP_AGENT, PRODUCTIVITY_AGENT)


def agent_for_tool(tool_name: ToolName) -> ToolAgent:
    for agent in AGENTS:
        if tool_name in agent.supported_tools:
            return agent
    raise ValueError("No registered agent supports this tool.")


def assign_action_agents(actions: list[PlannedAction]) -> dict[str, str]:
    return {
        str(action.action_id): agent_for_tool(action.tool_name).name
        for action in actions
    }
