import unittest
from unittest.mock import Mock

from app.agents.agents import (
    DESKTOP_AGENT,
    FILE_AGENT,
    agent_for_tool,
    assign_action_agents,
)
from app.execution.executor import execute_action
from app.models.task import PlannedAction
from app.models.tool import ToolName, ToolResult


class TestAgentRouting(unittest.TestCase):
    def test_file_and_desktop_capabilities_are_separated(self):
        self.assertIs(agent_for_tool(ToolName.SEARCH_FILES), FILE_AGENT)
        self.assertIs(agent_for_tool(ToolName.LAUNCH_APPLICATION), DESKTOP_AGENT)
        self.assertIs(agent_for_tool(ToolName.LIST_OPEN_WINDOWS), DESKTOP_AGENT)
        with self.assertRaises(ValueError):
            FILE_AGENT.execute(
                PlannedAction(
                    tool_name=ToolName.LAUNCH_APPLICATION,
                    description="Launch Chrome",
                    arguments={"application_name": "Chrome"},
                ),
                Mock(),
            )

    def test_graph_assignment_maps_actions_to_capability_agents(self):
        actions = [
            PlannedAction(
                tool_name=ToolName.SEARCH_FILES,
                description="Find a report",
                arguments={"filename": "report"},
            ),
            PlannedAction(
                tool_name=ToolName.LAUNCH_APPLICATION,
                description="Open Chrome",
                arguments={"application_name": "Chrome"},
            ),
        ]

        assignments = assign_action_agents(actions)
        self.assertEqual(assignments[str(actions[0].action_id)], "file_agent")
        self.assertEqual(assignments[str(actions[1].action_id)], "desktop_agent")

    def test_executor_delegates_through_agent_to_registered_dispatch(self):
        action = PlannedAction(
            tool_name=ToolName.SEARCH_FILES,
            description="Find report",
            arguments={"filename": "report"},
        )
        expected = ToolResult(
            success=True,
            tool_name=ToolName.SEARCH_FILES,
            data=[],
        )
        dispatcher = Mock(return_value=expected)

        from unittest.mock import patch
        with patch("app.execution.executor.dispatch_tool", dispatcher):
            result = execute_action(action)

        self.assertIs(result, expected)
        dispatcher.assert_called_once_with(
            tool_name=ToolName.SEARCH_FILES,
            arguments={"filename": "report"},
        )


if __name__ == "__main__":
    unittest.main()
