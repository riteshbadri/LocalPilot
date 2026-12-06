
import unittest
from unittest.mock import patch

from app.execution.executor import execute_actions
from app.models.task import PlannedAction
from app.models.tool import ToolName, ToolResult


class TestMultiActionExecutor(unittest.TestCase):

    @patch("app.execution.executor.execute_action")
    def test_execute_multiple_actions(
        self,
        mock_execute,
    ):

        actions = [
            PlannedAction(
                tool_name=ToolName.SEARCH_FILES,
                description="Find resume",
                arguments={
                    "filename": "resume"
                },
            ),
            PlannedAction(
                tool_name=ToolName.SEARCH_FILES,
                description="Find marks",
                arguments={
                    "filename": "marks"
                },
            ),
        ]

        expected_results = [
            ToolResult(
                success=True,
                tool_name=ToolName.SEARCH_FILES,
                data=[{"name": "resume.pdf"}],
            ),
            ToolResult(
                success=True,
                tool_name=ToolName.SEARCH_FILES,
                data=[{"name": "marks.xlsx"}],
            ),
        ]

        mock_execute.side_effect = expected_results

        results = execute_actions(actions)

        self.assertEqual(
            results,
            expected_results,
        )

        self.assertEqual(
            mock_execute.call_count,
            2,
        )

    @patch("app.execution.executor.execute_action")
    def test_empty_action_list(
        self,
        mock_execute,
    ):

        results = execute_actions([])

        self.assertEqual(results, [])

        mock_execute.assert_not_called()

    @patch("app.execution.executor.execute_action")
    def test_execution_continues_after_failure(
        self,
        mock_execute,
    ):

        actions = [
            PlannedAction(
                tool_name=ToolName.SEARCH_FILES,
                description="Find resume",
                arguments={
                    "filename": "resume"
                },
            ),
            PlannedAction(
                tool_name=ToolName.SEARCH_FILES,
                description="Find marks",
                arguments={
                    "filename": "marks"
                },
            ),
            PlannedAction(
                tool_name=ToolName.SEARCH_FILES,
                description="Find reports",
                arguments={
                    "filename": "report"
                },
            ),
        ]

        mock_execute.side_effect = [
            ToolResult(
                success=True,
                tool_name=ToolName.SEARCH_FILES,
                data=[{"name": "resume.pdf"}],
            ),
            FileNotFoundError("Test failure"),
            ToolResult(
                success=True,
                tool_name=ToolName.SEARCH_FILES,
                data=[{"name": "report.pdf"}],
            ),
        ]

        results = execute_actions(actions)

        self.assertEqual(len(results), 3)

        self.assertTrue(results[0].success)

        self.assertFalse(results[1].success)

        self.assertEqual(
            results[1].error_code.value,
            "not_found",
        )

        self.assertEqual(
            results[1].error_message,
            "The requested file or folder was not found.",
        )

        self.assertTrue(results[2].success)

        self.assertEqual(
            mock_execute.call_count,
            3,
        )

    @patch("app.execution.executor.execute_action")
    def test_execution_order_is_preserved(
        self,
        mock_execute,
    ):

        actions = [
            PlannedAction(
                tool_name=ToolName.SEARCH_FILES,
                description="First action",
                arguments={
                    "filename": "first"
                },
            ),
            PlannedAction(
                tool_name=ToolName.SEARCH_FILES,
                description="Second action",
                arguments={
                    "filename": "second"
                },
            ),
        ]

        mock_execute.return_value = ToolResult(
            success=True,
            tool_name=ToolName.SEARCH_FILES,
            data=[],
        )

        execute_actions(actions)

        first_call = mock_execute.call_args_list[0]
        second_call = mock_execute.call_args_list[1]

        self.assertEqual(
            first_call.args[0].description,
            "First action",
        )

        self.assertEqual(
            second_call.args[0].description,
            "Second action",
        )


if __name__ == "__main__":
    unittest.main()
