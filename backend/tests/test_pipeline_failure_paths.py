import unittest
from unittest.mock import Mock, patch

from app.models.task import (
    PlannedAction,
    TaskPlan,
    TaskStatus,
    TaskType,
)
from app.models.tool import ToolName
from app.orchestrator import process_user_request
from app.planner.planner import (
    PlannerActionOutput,
    PlannerOutput,
    plan_task,
)


class TestPlannerFailurePaths(unittest.TestCase):

    def create_planner_output(self, actions):
        return PlannerOutput(
            task_type=TaskType.FILE_SEARCH,
            actions=actions,
            reasoning_summary="Test planner output",
        )

    def run_plan_task(self, planner_output):
        planner_chain = Mock()
        planner_chain.invoke.return_value = planner_output

        with patch(
            "app.planner.planner.create_planner",
            return_value=planner_chain,
        ):
            return plan_task("Please handle the requested operation")

    def test_unexpected_planner_response_type_is_rejected(self):
        planner_chain = Mock()
        planner_chain.invoke.return_value = {
            "task_type": "file_search",
            "actions": [],
        }

        with patch(
            "app.planner.planner.create_planner",
            return_value=planner_chain,
        ):
            with self.assertRaises(TypeError):
                plan_task("Find a report")

    def test_duplicate_action_keys_are_rejected(self):
        planner_output = self.create_planner_output([
            PlannerActionOutput(
                action_key="first_search",
                tool_name=ToolName.SEARCH_FILES,
                description="Find the first file",
                arguments={"filename": "report"},
            ),
            PlannerActionOutput(
                action_key="first_search",
                tool_name=ToolName.SEARCH_FILES,
                description="Find the second file",
                arguments={"filename": "invoice"},
            ),
        ])

        with self.assertRaisesRegex(
            ValueError,
            "duplicate action_key",
        ):
            self.run_plan_task(planner_output)

    def test_unknown_dependency_reference_is_rejected(self):
        planner_output = self.create_planner_output([
            PlannerActionOutput(
                action_key="file_search",
                tool_name=ToolName.SEARCH_FILES,
                description="Find a report",
                arguments={"filename": "report"},
                depends_on=["missing_action"],
            ),
        ])

        with self.assertRaisesRegex(
            ValueError,
            "unknown action reference",
        ):
            self.run_plan_task(planner_output)

    def test_directory_listing_cannot_bind_to_file_search(self):
        planner_output = self.create_planner_output([
            PlannerActionOutput(
                action_key="file_search",
                tool_name=ToolName.SEARCH_FILES,
                description="Find a report",
                arguments={"filename": "report"},
            ),
            PlannerActionOutput(
                action_key="directory_listing",
                tool_name=ToolName.LIST_DIRECTORY,
                description="List the discovered directory",
                arguments={},
                depends_on=["file_search"],
                directory_listing_from="file_search",
            ),
        ])

        with self.assertRaisesRegex(
            ValueError,
            "SEARCH_DIRECTORIES",
        ):
            self.run_plan_task(planner_output)


class TestOrchestratorFailurePaths(unittest.TestCase):

    def create_valid_plan(self):
        action = PlannedAction(
            tool_name=ToolName.SEARCH_FILES,
            description="Find a report",
            arguments={"filename": "report"},
        )

        return TaskPlan(
            task_type=TaskType.FILE_SEARCH,
            actions=[action],
        )

    def test_planning_exception_returns_sanitized_failed_state(self):
        with patch(
            "app.orchestrator.plan_task",
            side_effect=RuntimeError(
                "Sensitive provider details must not leak"
            ),
        ), patch(
            "app.orchestrator.execute_task"
        ) as mock_execute:

            task_state = process_user_request(
                "Find my report"
            )

        self.assertEqual(
            task_state.status,
            TaskStatus.FAILED,
        )

        self.assertEqual(
            task_state.error_message,
            "Task planning failed. Check the backend terminal for details and verify the Groq API configuration.",
        )

        self.assertIsNone(task_state.plan)
        self.assertEqual(task_state.results, [])
        mock_execute.assert_not_called()

        self.assertNotIn(
            "Sensitive provider details",
            task_state.error_message,
        )

    def test_execution_exception_returns_sanitized_failed_state(self):
        plan = self.create_valid_plan()

        with patch(
            "app.orchestrator.plan_task",
            return_value=plan,
        ), patch(
            "app.orchestrator.execute_task",
            side_effect=RuntimeError(
                "Sensitive internal execution details"
            ),
        ):

            task_state = process_user_request(
                "Find my report"
            )

        self.assertEqual(
            task_state.status,
            TaskStatus.FAILED,
        )

        self.assertEqual(
            task_state.error_message,
            "Task execution could not be completed.",
        )

        # Graph validation re-parses the plan before execution.
        self.assertEqual(task_state.plan, plan)
        self.assertEqual(task_state.results, [])

        self.assertNotIn(
            "Sensitive internal execution details",
            task_state.error_message,
        )

    def test_dispatch_exception_becomes_failed_tool_result(self):
        plan = self.create_valid_plan()

        with patch(
            "app.orchestrator.plan_task",
            return_value=plan,
        ), patch(
            "app.execution.executor.dispatch_tool",
            side_effect=RuntimeError(
                "Sensitive dispatcher implementation details"
            ),
        ):

            task_state = process_user_request(
                "Find my report"
            )

        self.assertEqual(
            task_state.status,
            TaskStatus.FAILED,
        )

        self.assertEqual(
            task_state.error_message,
            "1 of 1 action(s) failed.",
        )

        self.assertEqual(len(task_state.results), 1)

        result = task_state.results[0]

        self.assertFalse(result["success"])
        self.assertEqual(
            result["tool_name"],
            ToolName.SEARCH_FILES.value,
        )

        self.assertIsNotNone(result["error_code"])
        self.assertIsNotNone(result["error_message"])

        self.assertNotIn(
            "Sensitive dispatcher implementation details",
            result["error_message"],
        )


if __name__ == "__main__":
    unittest.main()
