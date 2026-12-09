
import unittest

from app.execution.tool_registry import (
    get_tool_handler,
    get_registered_tools,
    is_tool_registered,
)

from app.automation.file_system import (
    search_files,
    search_directories,
    open_directory,
    list_directory,
    get_file_metadata,
)
from app.automation.applications import search_applications, launch_application
from app.automation.windows import discover_open_windows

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

    def test_open_directory_is_registered(self):
        self.assertIs(get_tool_handler(ToolName.OPEN_DIRECTORY), open_directory)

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

    def test_application_tools_are_registered(self):
        self.assertIs(
            get_tool_handler(ToolName.SEARCH_APPLICATIONS),
            search_applications,
        )
        self.assertIs(
            get_tool_handler(ToolName.LAUNCH_APPLICATION),
            launch_application,
        )

    def test_all_expected_tools_are_registered(self):
        registered_tools = get_registered_tools()

        self.assertEqual(set(registered_tools), set(ToolName))

    def test_open_windows_tool_is_registered(self):
        self.assertIs(
            get_tool_handler(ToolName.LIST_OPEN_WINDOWS),
            discover_open_windows,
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
