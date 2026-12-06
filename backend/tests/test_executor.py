
import unittest
from unittest.mock import patch

from app.execution.executor import execute_action
from app.models.task import PlannedAction
from app.models.tool import ToolName, ToolResult
from pydantic import ValidationError


class TestActionExecutor(unittest.TestCase):

    @patch("app.execution.executor.dispatch_tool")
    def test_execute_search_action(self, mock_dispatch):

        expected_result = ToolResult(
            success=True,
            tool_name=ToolName.SEARCH_FILES,
            data=[
                {
                    "name": "totalmarks.xlsx"
                }
            ],
        )

        mock_dispatch.return_value = expected_result

        action = PlannedAction(
            tool_name=ToolName.SEARCH_FILES,
            description="Find totalmarks",
            arguments={
                "filename": "totalmarks"
            },
        )

        result = execute_action(action)

        mock_dispatch.assert_called_once_with(
            tool_name=ToolName.SEARCH_FILES,
            arguments={
                "filename": "totalmarks"
            },
        )

        self.assertEqual(result, expected_result)

    @patch("app.execution.executor.dispatch_tool")
    def test_execute_directory_listing_action(
        self,
        mock_dispatch,
    ):

        expected_result = ToolResult(
            success=True,
            tool_name=ToolName.LIST_DIRECTORY,
            data=[],
        )

        mock_dispatch.return_value = expected_result

        action = PlannedAction(
            tool_name=ToolName.LIST_DIRECTORY,
            description="List Documents",
            arguments={
                "folder_name": "documents"
            },
        )

        result = execute_action(action)

        self.assertEqual(result, expected_result)

    @patch("app.execution.executor.dispatch_tool")
    def test_execute_metadata_action(
        self,
        mock_dispatch,
    ):

        expected_result = ToolResult(
            success=True,
            tool_name=ToolName.GET_FILE_METADATA,
            data={
                "name": "report.pdf",
                "size_bytes": 1024,
            },
        )

        mock_dispatch.return_value = expected_result

        action = PlannedAction(
            tool_name=ToolName.GET_FILE_METADATA,
            description="Get report metadata",
            arguments={
                "file_path": (
                    "C:/Users/Test/Documents/report.pdf"
                )
            },
        )

        result = execute_action(action)

        self.assertEqual(result, expected_result)

    def test_reject_non_planned_action(self):

        with self.assertRaises(TypeError):
            execute_action(
                {
                    "tool_name": "search_files",
                    "arguments": {
                        "filename": "report"
                    },
                }
            )

    @patch("app.execution.executor.dispatch_tool")
    def test_revalidates_action_before_execution(
        self,
        mock_dispatch,
    ):

        action = PlannedAction(
            tool_name=ToolName.LIST_DIRECTORY,
            description="List Documents",
            arguments={
                "folder_name": "documents"
            },
        )

        # Simulate mutation after initial Pydantic validation.
        action.arguments["folder_name"] = "system32"

        with self.assertRaises(ValidationError):
            execute_action(action)

        # Invalid action must never reach the dispatcher.
        mock_dispatch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
