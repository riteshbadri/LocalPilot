
import unittest

from pydantic import ValidationError

from app.models.tool import (
    ToolName,
    FolderName,
    SearchFilesInput,
    ListDirectoryInput,
    FileMetadataInput,
    ToolResult,
    validate_tool_input,
)


class TestToolModels(unittest.TestCase):

    # --------------------------------------------------
    # SearchFilesInput tests
    # --------------------------------------------------

    def test_search_without_locations(self):
        search = SearchFilesInput(
            filename="totalMarks"
        )

        self.assertIsNone(search.locations)

    def test_search_with_multiple_locations(self):
        search = SearchFilesInput(
            filename="totalMarks",
            locations=[
                FolderName.DOCUMENTS,
                FolderName.DOWNLOADS,
            ],
        )

        self.assertEqual(len(search.locations), 2)

    def test_search_rejects_invalid_location(self):
        with self.assertRaises(ValidationError):
            SearchFilesInput(
                filename="totalMarks",
                locations=["system32"],
            )

    def test_search_rejects_empty_locations(self):
        with self.assertRaises(ValidationError):
            SearchFilesInput(
                filename="totalMarks",
                locations=[],
            )

    def test_search_rejects_empty_filename(self):
        with self.assertRaises(ValidationError):
            SearchFilesInput(
                filename="   "
            )

    def test_search_normalizes_extension(self):
        search = SearchFilesInput(
            filename="report",
            extension="PDF",
        )

        self.assertEqual(search.extension, ".pdf")

    def test_search_rejects_invalid_filename_type(self):
        with self.assertRaises(ValidationError):
            SearchFilesInput(
                filename=123
            )

    def test_search_rejects_invalid_locations_type(self):
        with self.assertRaises(ValidationError):
            SearchFilesInput(
                filename="report",
                locations="documents",
            )

    # --------------------------------------------------
    # ListDirectoryInput tests
    # --------------------------------------------------

    def test_directory_listing(self):
        listing = ListDirectoryInput(
            folder_name=FolderName.DOCUMENTS
        )

        self.assertEqual(
            listing.folder_name,
            FolderName.DOCUMENTS,
        )

    def test_directory_listing_rejects_invalid_folder(self):
        with self.assertRaises(ValidationError):
            ListDirectoryInput(
                folder_name="C:/Windows"
            )

    # --------------------------------------------------
    # FileMetadataInput tests
    # --------------------------------------------------

    def test_file_metadata_input(self):
        metadata = FileMetadataInput(
            file_path="C:/Users/User/Documents/report.pdf"
        )

        self.assertIn("report.pdf", metadata.file_path)

    def test_file_metadata_rejects_empty_path(self):
        with self.assertRaises(ValidationError):
            FileMetadataInput(file_path="   ")

    # --------------------------------------------------
    # ToolResult tests
    # --------------------------------------------------

    def test_tool_result_success(self):
        result = ToolResult(
            success=True,
            tool_name=ToolName.SEARCH_FILES,
            data=[],
        )

        self.assertTrue(result.success)

    def test_tool_result_failure(self):
        result = ToolResult(
            success=False,
            tool_name=ToolName.SEARCH_FILES,
            error_message="Search failed",
        )

        self.assertFalse(result.success)
        self.assertEqual(result.error_message, "Search failed")

    def test_tool_result_rejects_unsupported_tool_name(self):
        with self.assertRaises(ValidationError):
            ToolResult(
                success=True,
                tool_name="delete_file",
                data={},
            )

    # --------------------------------------------------
    # Tool input contract validation tests
    # --------------------------------------------------

    def test_validate_tool_input_rejects_invalid_folder(self):
        with self.assertRaises(ValidationError):
            validate_tool_input(
                ToolName.SEARCH_FILES,
                {
                    "filename": "report",
                    "locations": ["system32"],
                },
            )

    def test_validate_tool_input_rejects_missing_required_argument(self):
        with self.assertRaises(ValidationError):
            validate_tool_input(
                ToolName.SEARCH_FILES,
                {
                    "locations": ["documents"],
                },
            )

    def test_validate_tool_input_rejects_unknown_argument(self):
        with self.assertRaises(ValidationError):
            validate_tool_input(
                ToolName.SEARCH_FILES,
                {
                    "filename": "report",
                    "unexpected_argument": "something",
                },
            )


if __name__ == "__main__":
    unittest.main()
