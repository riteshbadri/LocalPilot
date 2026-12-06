
import unittest

from pydantic import ValidationError

from app.execution.action_chaining import (
    create_directory_listing_action,
    DirectoryMatchAmbiguousError,
)

from app.models.task import PlannedAction
from app.models.tool import (
    ToolName,
    ToolResult,
)


class TestDirectoryActionChaining(unittest.TestCase):

    def create_search_result(self, matches):
        return ToolResult(
            success=True,
            tool_name=ToolName.SEARCH_DIRECTORIES,
            data=matches,
        )

    def create_match(
        self,
        root_folder="downloads",
        relative_path="Telegram Desktop",
    ):
        return {
            "folder_name": "Telegram Desktop",
            "path": (
                "C:\\Users\\Example\\Downloads\\Telegram Desktop"
            ),
            "root_folder": root_folder,
            "relative_path": relative_path,
            "type": "directory",
        }

    def test_creates_listing_action_for_one_match(self):

        search_result = self.create_search_result([
            self.create_match()
        ])

        action = create_directory_listing_action(
            search_result
        )

        self.assertIsInstance(
            action,
            PlannedAction,
        )

        self.assertEqual(
            action.tool_name,
            ToolName.LIST_DIRECTORY,
        )

        self.assertEqual(
            action.arguments,
            {
                "folder_name": "downloads",
                "relative_path": "Telegram Desktop",
            },
        )

    def test_returns_none_when_no_matches_exist(self):

        search_result = self.create_search_result([])

        action = create_directory_listing_action(
            search_result
        )

        self.assertIsNone(action)

    def test_returns_none_when_search_failed(self):

        search_result = ToolResult(
            success=False,
            tool_name=ToolName.SEARCH_DIRECTORIES,
            error_message="Directory search failed.",
        )

        action = create_directory_listing_action(
            search_result
        )

        self.assertIsNone(action)

    def test_rejects_multiple_matches(self):

        search_result = self.create_search_result([
            self.create_match(
                root_folder="downloads",
                relative_path="Telegram Desktop",
            ),
            self.create_match(
                root_folder="documents",
                relative_path="Telegram Desktop",
            ),
        ])

        with self.assertRaises(
            DirectoryMatchAmbiguousError
        ) as context:

            create_directory_listing_action(
                search_result
            )

        self.assertEqual(
            context.exception.match_count,
            2,
        )

    def test_rejects_unapproved_root_folder(self):

        search_result = self.create_search_result([
            self.create_match(
                root_folder="system32",
            )
        ])

        with self.assertRaises(ValueError):
            create_directory_listing_action(
                search_result
            )

    def test_rejects_parent_directory_traversal(self):

        search_result = self.create_search_result([
            self.create_match(
                root_folder="downloads",
                relative_path="../Documents",
            )
        ])

        with self.assertRaises(ValidationError):
            create_directory_listing_action(
                search_result
            )

    def test_rejects_absolute_relative_path(self):

        search_result = self.create_search_result([
            self.create_match(
                root_folder="downloads",
                relative_path="C:\\Windows\\System32",
            )
        ])

        with self.assertRaises(ValidationError):
            create_directory_listing_action(
                search_result
            )

    def test_rejects_wrong_tool_result(self):

        search_result = ToolResult(
            success=True,
            tool_name=ToolName.SEARCH_FILES,
            data=[],
        )

        with self.assertRaises(ValueError):
            create_directory_listing_action(
                search_result
            )

    def test_rejects_malformed_search_data(self):

        search_result = ToolResult(
            success=True,
            tool_name=ToolName.SEARCH_DIRECTORIES,
            data={"unexpected": "dictionary"},
        )

        with self.assertRaises(ValueError):
            create_directory_listing_action(
                search_result
            )

    def test_rejects_non_dictionary_match(self):

        search_result = self.create_search_result([
            "Telegram Desktop"
        ])

        with self.assertRaises(ValueError):
            create_directory_listing_action(
                search_result
            )

    def test_rejects_missing_relative_path(self):

        match = self.create_match()
        del match["relative_path"]

        search_result = self.create_search_result([
            match
        ])

        with self.assertRaises(ValueError):
            create_directory_listing_action(
                search_result
            )

    def test_rejects_non_tool_result_input(self):

        with self.assertRaises(TypeError):
            create_directory_listing_action(
                {"success": True}
            )


if __name__ == "__main__":
    unittest.main()
