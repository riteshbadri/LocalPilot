import unittest

from pydantic import ValidationError

from app.models.task import PlannedAction
from app.models.tool import ToolName


class TestActionValidation(unittest.TestCase):

    def test_valid_file_search_action(self):
        action = PlannedAction(
            tool_name="search_files",
            description="Find totalMarks",
            arguments={
                "filename": "totalMarks"
            },
        )

        self.assertEqual(
            action.tool_name,
            ToolName.SEARCH_FILES,
        )

        self.assertEqual(
            action.arguments["filename"],
            "totalMarks",
        )

    def test_search_without_locations(self):
        action = PlannedAction(
            tool_name="search_files",
            description="Search all approved folders",
            arguments={
                "filename": "totalMarks"
            },
        )

        # Unspecified locations should remain omitted.
        self.assertNotIn(
            "locations",
            action.arguments,
        )

    def test_search_with_explicit_locations(self):
        action = PlannedAction(
            tool_name="search_files",
            description="Search Documents and Downloads",
            arguments={
                "filename": "totalMarks",
                "locations": [
                    "documents",
                    "downloads",
                ],
            },
        )

        self.assertEqual(
            action.arguments["locations"],
            ["documents", "downloads"],
        )

    def test_search_normalizes_extension(self):
        action = PlannedAction(
            tool_name="search_files",
            description="Find PDF reports",
            arguments={
                "filename": "report",
                "extension": "PDF",
            },
        )

        self.assertEqual(
            action.arguments["extension"],
            ".pdf",
        )

    def test_rejects_invalid_tool_name(self):
        with self.assertRaises(ValidationError):
            PlannedAction(
                tool_name="delete_file",
                description="Delete a file",
                arguments={},
            )

    def test_rejects_arguments_for_wrong_tool(self):
        with self.assertRaises(ValidationError):
            PlannedAction(
                tool_name="search_files",
                description="Search files",
                arguments={
                    "folder_name": "documents"
                },
            )

    def test_rejects_invalid_folder(self):
        with self.assertRaises(ValidationError):
            PlannedAction(
                tool_name="list_directory",
                description="List a directory",
                arguments={
                    "folder_name": "C:/Windows"
                },
            )

    def test_valid_directory_listing_action(self):
        action = PlannedAction(
            tool_name="list_directory",
            description="List Documents",
            arguments={
                "folder_name": "documents"
            },
        )

        self.assertEqual(
            action.arguments["folder_name"],
            "documents",
        )

    def test_valid_file_metadata_action(self):
        action = PlannedAction(
            tool_name="get_file_metadata",
            description="Get report metadata",
            arguments={
                "file_path": (
                    "C:/Users/User/Documents/report.pdf"
                )
            },
        )

        self.assertIn(
            "report.pdf",
            action.arguments["file_path"],
        )


if __name__ == "__main__":
    unittest.main()