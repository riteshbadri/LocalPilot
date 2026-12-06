import unittest
from unittest.mock import patch
from uuid import uuid4

from app.execution.action_chaining import DirectoryMatchAmbiguousError
from app.execution.executor import _execute_actions_with_dependencies
from app.models.task import PlannedAction
from app.models.tool import ToolErrorCode, ToolName, ToolResult


class TestResultBindingExecutor(unittest.TestCase):

    def create_actions(self):
        search_id = uuid4()

        search_action = PlannedAction(
            action_id=search_id,
            tool_name=ToolName.SEARCH_DIRECTORIES,
            description="Find Telegram Desktop",
            arguments={
                "folder_name": "Telegram Desktop",
            },
        )

        listing_action = PlannedAction(
            action_id=uuid4(),
            tool_name=ToolName.LIST_DIRECTORY,
            description="List Telegram Desktop contents",
            arguments={},
            depends_on=[search_id],
            directory_listing_from=search_id,
        )

        return search_action, listing_action

    def test_listing_uses_search_result_arguments(self):
        search_action, listing_action = self.create_actions()
        executed_listing_actions = []

        def fake_parallel(actions):
            action = actions[0]

            if action.tool_name == ToolName.SEARCH_DIRECTORIES:
                return [
                    ToolResult(
                        success=True,
                        tool_name=ToolName.SEARCH_DIRECTORIES,
                        data=[
                            {
                                "root_folder": "downloads",
                                "relative_path": "Telegram Desktop",
                            }
                        ],
                    )
                ]

            executed_listing_actions.append(action)

            return [
                ToolResult(
                    success=True,
                    tool_name=ToolName.LIST_DIRECTORY,
                    data={"items": ["file1.txt"]},
                )
            ]

        with patch(
            "app.execution.executor._execute_actions_in_parallel",
            side_effect=fake_parallel,
        ):
            results = _execute_actions_with_dependencies(
                [search_action, listing_action]
            )

        self.assertEqual(len(results), 2)
        self.assertTrue(results[0].success)
        self.assertTrue(results[1].success)

        self.assertEqual(len(executed_listing_actions), 1)

        resolved_action = executed_listing_actions[0]

        self.assertEqual(
            resolved_action.action_id,
            listing_action.action_id,
        )

        self.assertEqual(
            resolved_action.arguments["folder_name"],
            "downloads",
        )

        self.assertEqual(
            resolved_action.arguments["relative_path"],
            "Telegram Desktop",
        )

        self.assertIsNone(
            resolved_action.directory_listing_from
        )

        self.assertEqual(
            resolved_action.depends_on,
            [],
        )

    def test_zero_matches_returns_not_found_for_listing(self):
        search_action, listing_action = self.create_actions()

        def fake_parallel(actions):
            return [
                ToolResult(
                    success=True,
                    tool_name=ToolName.SEARCH_DIRECTORIES,
                    data=[],
                )
            ]

        with patch(
            "app.execution.executor._execute_actions_in_parallel",
            side_effect=fake_parallel,
        ):
            results = _execute_actions_with_dependencies(
                [search_action, listing_action]
            )

        self.assertTrue(results[0].success)
        self.assertFalse(results[1].success)

        self.assertEqual(
            results[1].error_code,
            ToolErrorCode.NOT_FOUND,
        )

    def test_multiple_matches_raise_ambiguity_error(self):
        search_action, listing_action = self.create_actions()

        def fake_parallel(actions):
            return [
                ToolResult(
                    success=True,
                    tool_name=ToolName.SEARCH_DIRECTORIES,
                    data=[
                        {
                            "root_folder": "downloads",
                            "relative_path": "Telegram Desktop",
                        },
                        {
                            "root_folder": "documents",
                            "relative_path": "Telegram Desktop",
                        },
                    ],
                )
            ]

        with patch(
            "app.execution.executor._execute_actions_in_parallel",
            side_effect=fake_parallel,
        ):
            with self.assertRaises(
                DirectoryMatchAmbiguousError
            ) as context:
                _execute_actions_with_dependencies(
                    [search_action, listing_action]
                )

        error = context.exception

        self.assertEqual(error.match_count, 2)
        self.assertEqual(len(error.execution_results), 1)
        self.assertTrue(error.execution_results[0].success)


if __name__ == "__main__":
    unittest.main()