
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from app.execution.executor import (
    execute_action,
    execute_actions,
)

from app.execution.action_chaining import (
    DirectoryMatchAmbiguousError,
)

from app.models.task import PlannedAction
from app.models.tool import ToolName, ToolResult


class TestActionExecutor(unittest.TestCase):

    def create_directory_search_action(self):
        return PlannedAction(
            tool_name=ToolName.SEARCH_DIRECTORIES,
            description="Find Telegram Desktop",
            arguments={
                "folder_name": "Telegram Desktop",
            },
        )

    def create_directory_search_result(self, matches):
        return ToolResult(
            success=True,
            tool_name=ToolName.SEARCH_DIRECTORIES,
            data=matches,
        )

    def create_directory_match(self):
        return {
            "folder_name": "Telegram Desktop",
            "path": (
                "C:\\Users\\Example\\Downloads\\Telegram Desktop"
            ),
            "root_folder": "downloads",
            "relative_path": "Telegram Desktop",
            "type": "directory",
        }

    @patch("app.execution.executor.dispatch_tool")
    def test_execute_search_action(self, mock_dispatch):

        expected_result = ToolResult(
            success=True,
            tool_name=ToolName.SEARCH_FILES,
            data=[{"name": "totalmarks.xlsx"}],
        )

        mock_dispatch.return_value = expected_result

        action = PlannedAction(
            tool_name=ToolName.SEARCH_FILES,
            description="Find totalmarks",
            arguments={"filename": "totalmarks"},
        )

        result = execute_action(action)

        mock_dispatch.assert_called_once_with(
            tool_name=ToolName.SEARCH_FILES,
            arguments={"filename": "totalmarks"},
        )

        self.assertEqual(result, expected_result)

    @patch("app.execution.executor.dispatch_tool")
    def test_execute_directory_listing_action(self, mock_dispatch):

        expected_result = ToolResult(
            success=True,
            tool_name=ToolName.LIST_DIRECTORY,
            data=[],
        )

        mock_dispatch.return_value = expected_result

        action = PlannedAction(
            tool_name=ToolName.LIST_DIRECTORY,
            description="List Documents",
            arguments={"folder_name": "documents"},
        )

        result = execute_action(action)

        self.assertEqual(result, expected_result)

    @patch("app.execution.executor.dispatch_tool")
    def test_execute_metadata_action(self, mock_dispatch):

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
                "file_path": "C:/Users/Test/Documents/report.pdf"
            },
        )

        result = execute_action(action)

        self.assertEqual(result, expected_result)

    def test_reject_non_planned_action(self):

        with self.assertRaises(TypeError):
            execute_action({
                "tool_name": "search_files",
                "arguments": {
                    "filename": "report"
                },
            })

    @patch("app.execution.executor.dispatch_tool")
    def test_revalidates_action_before_execution(self, mock_dispatch):

        action = PlannedAction(
            tool_name=ToolName.LIST_DIRECTORY,
            description="List Documents",
            arguments={"folder_name": "documents"},
        )

        action.arguments["folder_name"] = "system32"

        with self.assertRaises(ValidationError):
            execute_action(action)

        mock_dispatch.assert_not_called()

    @patch("app.execution.executor.dispatch_tool")
    def test_search_then_automatically_list_directory(
        self,
        mock_dispatch,
    ):

        search_result = self.create_directory_search_result([
            self.create_directory_match()
        ])

        listing_result = ToolResult(
            success=True,
            tool_name=ToolName.LIST_DIRECTORY,
            data=[
                {
                    "name": "tdata",
                    "type": "directory",
                },
                {
                    "name": "settings.json",
                    "type": "file",
                    "extension": ".json",
                },
            ],
        )

        mock_dispatch.side_effect = [
            search_result,
            listing_result,
        ]

        search_action = self.create_directory_search_action()

        results = execute_actions(
            [search_action],
            list_directory_after_search=True,
        )

        self.assertEqual(len(results), 2)

        self.assertTrue(results[0].success)
        self.assertTrue(results[1].success)

        self.assertEqual(
            results[0].tool_name,
            ToolName.SEARCH_DIRECTORIES,
        )

        self.assertEqual(
            results[1].tool_name,
            ToolName.LIST_DIRECTORY,
        )

        self.assertEqual(
            mock_dispatch.call_count,
            2,
        )

        mock_dispatch.assert_any_call(
            tool_name=ToolName.LIST_DIRECTORY,
            arguments={
                "folder_name": "downloads",
                "relative_path": "Telegram Desktop",
            },
        )

    @patch("app.execution.executor.dispatch_tool")
    def test_no_listing_when_search_returns_no_matches(
        self,
        mock_dispatch,
    ):

        search_result = self.create_directory_search_result([])

        mock_dispatch.return_value = search_result

        results = execute_actions(
            [self.create_directory_search_action()],
            list_directory_after_search=True,
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(mock_dispatch.call_count, 1)
        self.assertTrue(results[0].success)

    @patch("app.execution.executor.dispatch_tool")
    def test_no_listing_when_search_fails(
        self,
        mock_dispatch,
    ):

        search_result = ToolResult(
            success=False,
            tool_name=ToolName.SEARCH_DIRECTORIES,
            error_message="Search failed.",
        )

        mock_dispatch.return_value = search_result

        results = execute_actions(
            [self.create_directory_search_action()],
            list_directory_after_search=True,
        )

        self.assertEqual(len(results), 1)
        self.assertFalse(results[0].success)
        self.assertEqual(mock_dispatch.call_count, 1)

    @patch("app.execution.executor.dispatch_tool")
    def test_multiple_matches_raise_clarification_error(
        self,
        mock_dispatch,
    ):

        search_result = self.create_directory_search_result([
            self.create_directory_match(),
            {
                "folder_name": "Telegram Desktop",
                "path": (
                    "C:\\Users\\Example\\Documents\\Telegram Desktop"
                ),
                "root_folder": "documents",
                "relative_path": "Telegram Desktop",
                "type": "directory",
            },
        ])

        mock_dispatch.return_value = search_result

        with self.assertRaises(
            DirectoryMatchAmbiguousError
        ) as context:

            execute_actions(
                [self.create_directory_search_action()],
                list_directory_after_search=True,
            )

        self.assertEqual(
            context.exception.match_count,
            2,
        )

        self.assertEqual(
            len(context.exception.execution_results),
            1,
        )

        self.assertEqual(
            mock_dispatch.call_count,
            1,
        )

    @patch("app.execution.executor.dispatch_tool")
    def test_listing_failure_preserves_search_result(
        self,
        mock_dispatch,
    ):

        search_result = self.create_directory_search_result([
            self.create_directory_match()
        ])

        listing_result = ToolResult(
            success=False,
            tool_name=ToolName.LIST_DIRECTORY,
            error_message="Permission denied.",
        )

        mock_dispatch.side_effect = [
            search_result,
            listing_result,
        ]

        results = execute_actions(
            [self.create_directory_search_action()],
            list_directory_after_search=True,
        )

        self.assertEqual(len(results), 2)
        self.assertTrue(results[0].success)
        self.assertFalse(results[1].success)

        self.assertEqual(
            results[0].tool_name,
            ToolName.SEARCH_DIRECTORIES,
        )

        self.assertEqual(
            results[1].tool_name,
            ToolName.LIST_DIRECTORY,
        )


if __name__ == "__main__":
    unittest.main()
