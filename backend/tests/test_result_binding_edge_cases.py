
import unittest
from unittest.mock import patch
from uuid import uuid4

from app.execution.action_chaining import (
    DirectoryMatchAmbiguousError,
)
from app.execution.executor import execute_actions
from app.models.task import PlannedAction
from app.models.tool import (
    ToolErrorCode,
    ToolName,
    ToolResult,
    validate_tool_input,
)


class TestResultBindingEdgeCases(unittest.TestCase):

    def create_actions(self):
        search_id = uuid4()

        search_action = PlannedAction(
            action_id=search_id,
            tool_name=ToolName.SEARCH_DIRECTORIES,
            description="Find the requested directory.",
            arguments={
                "folder_name": "Reports",
            },
        )

        listing_action = PlannedAction(
            action_id=uuid4(),
            tool_name=ToolName.LIST_DIRECTORY,
            description="List the discovered directory.",
            arguments={},
            depends_on=[search_id],
            directory_listing_from=search_id,
        )

        return search_action, listing_action

    def make_match(
        self,
        root_folder="downloads",
        relative_path="Reports",
    ):
        return {
            "folder_name": "Reports",
            "root_folder": root_folder,
            "relative_path": relative_path,
            "type": "directory",
        }

    def run_with_search_result(self, search_result):
        search_action, listing_action = self.create_actions()

        dispatch_calls = []

        def fake_dispatch(tool_name, arguments):
            dispatch_calls.append((tool_name, arguments))

            # Keep the same input validation boundary
            # that the real dispatcher is expected to enforce.
            validate_tool_input(
                tool_name,
                arguments,
            )

            if tool_name == ToolName.SEARCH_DIRECTORIES:
                return search_result

            if tool_name == ToolName.LIST_DIRECTORY:
                return ToolResult(
                    success=True,
                    tool_name=ToolName.LIST_DIRECTORY,
                    data=[],
                )

            raise AssertionError(
                "Unexpected tool was dispatched."
            )

        with patch(
            "app.execution.executor.dispatch_tool",
            side_effect=fake_dispatch,
        ):
            results = execute_actions([
                search_action,
                listing_action,
            ])

        return results, dispatch_calls

    def test_failed_search_skips_dependent_listing(self):
        failed_search = ToolResult(
            success=False,
            tool_name=ToolName.SEARCH_DIRECTORIES,
            error_code=ToolErrorCode.FILESYSTEM_ERROR,
            error_message="Search failed.",
        )

        results, calls = self.run_with_search_result(
            failed_search
        )

        self.assertEqual(len(results), 2)

        self.assertFalse(results[0].success)
        self.assertFalse(results[1].success)

        # Only the search should have reached dispatch.
        self.assertEqual(len(calls), 1)
        self.assertEqual(
            calls[0][0],
            ToolName.SEARCH_DIRECTORIES,
        )

    def test_zero_matches_returns_not_found(self):
        successful_empty_search = ToolResult(
            success=True,
            tool_name=ToolName.SEARCH_DIRECTORIES,
            data=[],
        )

        results, calls = self.run_with_search_result(
            successful_empty_search
        )

        self.assertEqual(len(results), 2)
        self.assertTrue(results[0].success)
        self.assertFalse(results[1].success)

        self.assertEqual(
            results[1].tool_name,
            ToolName.LIST_DIRECTORY,
        )
        self.assertEqual(
            results[1].error_code,
            ToolErrorCode.NOT_FOUND,
        )

        # No listing dispatch should happen.
        self.assertEqual(len(calls), 1)

    def test_malformed_search_result_is_rejected(self):
        malformed_search = ToolResult(
            success=True,
            tool_name=ToolName.SEARCH_DIRECTORIES,
            data={
                "root_folder": "downloads",
                "relative_path": "Reports",
            },
        )

        results, calls = self.run_with_search_result(
            malformed_search
        )

        self.assertEqual(len(results), 2)
        self.assertTrue(results[0].success)
        self.assertFalse(results[1].success)

        self.assertEqual(
            results[1].tool_name,
            ToolName.LIST_DIRECTORY,
        )

        # The malformed result must not reach listing dispatch.
        self.assertEqual(len(calls), 1)

    def test_unapproved_root_is_rejected(self):
        search_result = ToolResult(
            success=True,
            tool_name=ToolName.SEARCH_DIRECTORIES,
            data=[
                self.make_match(
                    root_folder="system32",
                    relative_path="Reports",
                )
            ],
        )

        results, calls = self.run_with_search_result(
            search_result
        )

        self.assertEqual(len(results), 2)
        self.assertTrue(results[0].success)
        self.assertFalse(results[1].success)

        self.assertEqual(
            results[1].tool_name,
            ToolName.LIST_DIRECTORY,
        )

        # Only the original search may be dispatched.
        self.assertEqual(len(calls), 1)

    def test_path_traversal_from_search_result_is_rejected(self):
        search_result = ToolResult(
            success=True,
            tool_name=ToolName.SEARCH_DIRECTORIES,
            data=[
                self.make_match(
                    root_folder="downloads",
                    relative_path="../Documents",
                )
            ],
        )

        results, calls = self.run_with_search_result(
            search_result
        )

        self.assertEqual(len(results), 2)
        self.assertTrue(results[0].success)
        self.assertFalse(results[1].success)

        self.assertEqual(
            results[1].tool_name,
            ToolName.LIST_DIRECTORY,
        )

        # The unsafe listing arguments must fail validation
        # before they reach the listing handler.
        self.assertEqual(len(calls), 1)

    def test_multiple_matches_raise_ambiguity(self):
        search_result = ToolResult(
            success=True,
            tool_name=ToolName.SEARCH_DIRECTORIES,
            data=[
                self.make_match(
                    root_folder="downloads",
                    relative_path="Reports",
                ),
                self.make_match(
                    root_folder="documents",
                    relative_path="Reports",
                ),
            ],
        )

        search_action, listing_action = self.create_actions()

        def fake_dispatch(tool_name, arguments):
            if tool_name == ToolName.SEARCH_DIRECTORIES:
                return search_result

            raise AssertionError(
                "Listing must not execute when matches are ambiguous."
            )

        with patch(
            "app.execution.executor.dispatch_tool",
            side_effect=fake_dispatch,
        ):
            with self.assertRaises(
                DirectoryMatchAmbiguousError
            ) as context:
                execute_actions([
                    search_action,
                    listing_action,
                ])

        self.assertEqual(
            context.exception.match_count,
            2,
        )

        self.assertEqual(
            len(context.exception.execution_results),
            1,
        )


if __name__ == "__main__":
    unittest.main()
