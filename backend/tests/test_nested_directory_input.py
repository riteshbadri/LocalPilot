
import unittest

from pydantic import ValidationError

from app.models.tool import (
    ListDirectoryInput,
    validate_tool_input,
    ToolName,
)


class TestNestedDirectoryInput(unittest.TestCase):

    def test_root_directory_without_relative_path(self):
        result = ListDirectoryInput(
            folder_name="downloads"
        )

        self.assertEqual(
            result.folder_name.value,
            "downloads"
        )

        self.assertIsNone(result.relative_path)

    def test_nested_directory(self):
        result = ListDirectoryInput(
            folder_name="downloads",
            relative_path="Telegram Desktop"
        )

        self.assertEqual(
            result.relative_path,
            "Telegram Desktop"
        )

    def test_deep_nested_directory(self):
        result = ListDirectoryInput(
            folder_name="documents",
            relative_path="Projects/2026/Reports"
        )

        self.assertEqual(
            result.relative_path,
            "Projects/2026/Reports"
        )

    def test_windows_path_separators(self):
        result = ListDirectoryInput(
            folder_name="downloads",
            relative_path=r"Projects\2026"
        )

        self.assertEqual(
            result.relative_path,
            r"Projects\2026"
        )

    def test_reject_parent_directory_traversal(self):
        with self.assertRaises(ValidationError):
            ListDirectoryInput(
                folder_name="downloads",
                relative_path="../Documents"
            )

    def test_reject_nested_traversal(self):
        with self.assertRaises(ValidationError):
            ListDirectoryInput(
                folder_name="downloads",
                relative_path="Projects/../Documents"
            )

    def test_reject_absolute_windows_path(self):
        with self.assertRaises(ValidationError):
            ListDirectoryInput(
                folder_name="downloads",
                relative_path=r"C:\Users\Someone"
            )

    def test_reject_absolute_posix_path(self):
        with self.assertRaises(ValidationError):
            ListDirectoryInput(
                folder_name="downloads",
                relative_path="/Windows/System32"
            )

    def test_reject_empty_relative_path(self):
        with self.assertRaises(ValidationError):
            ListDirectoryInput(
                folder_name="downloads",
                relative_path=" "
            )

    def test_reject_unknown_arguments(self):
        with self.assertRaises(ValidationError):
            ListDirectoryInput(
                folder_name="downloads",
                relative_path="Telegram Desktop",
                arbitrary_path="C:/Windows"
            )

    def test_tool_input_validation(self):
        result = validate_tool_input(
            ToolName.LIST_DIRECTORY,
            {
                "folder_name": "downloads",
                "relative_path": "Telegram Desktop",
            }
        )

        self.assertEqual(
            result.relative_path,
            "Telegram Desktop"
        )


if __name__ == "__main__":
    unittest.main()
