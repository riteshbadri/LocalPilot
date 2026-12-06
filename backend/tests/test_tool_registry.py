
import unittest

from app.execution.tool_registry import (
    get_tool_handler,
    get_registered_tools,
    is_tool_registered,
)

from app.automation.file_system import (
    search_files,
    search_directories,
    list_directory,
    get_file_metadata,
)

from app.models.tool import ToolName


class TestToolRegistry(unittest.TestCase):

    def test_search_files_is_registered(self):
        handler = get_tool_handler(
            ToolName.SEARCH_FILES
        )

        self.assertIs(handler, search_files)

    def test_search_directories_is_registered(self):
        handler = get_tool_handler(
            ToolName.SEARCH_DIRECTORIES
        )

        self.assertIs(handler, search_directories)

    def test_list_directory_is_registered(self):
        handler = get_tool_handler(
            ToolName.LIST_DIRECTORY
        )

        self.assertIs(handler, list_directory)

    def test_get_file_metadata_is_registered(self):
        handler = get_tool_handler(
            ToolName.GET_FILE_METADATA
        )

        self.assertIs(handler, get_file_metadata)

    def test_all_expected_tools_are_registered(self):
        registered_tools = get_registered_tools()

        self.assertEqual(
            set(registered_tools),
            {
                ToolName.SEARCH_FILES,
                ToolName.SEARCH_DIRECTORIES,
                ToolName.LIST_DIRECTORY,
                ToolName.GET_FILE_METADATA,
            }
        )

    def test_unsupported_tool_is_rejected(self):
        with self.assertRaises(ValueError):
            get_tool_handler("delete_file")

    def test_invalid_tool_is_not_registered(self):
        self.assertFalse(
            is_tool_registered("delete_file")
        )

    def test_registered_tool_check(self):
        self.assertTrue(
            is_tool_registered(
                ToolName.SEARCH_FILES
            )
        )

    def test_search_directories_is_registered_check(self):
        self.assertTrue(
            is_tool_registered(
                ToolName.SEARCH_DIRECTORIES
            )
        )


if __name__ == "__main__":
    unittest.main()
