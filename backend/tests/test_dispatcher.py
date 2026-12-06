
import unittest
from unittest.mock import patch, Mock

from app.execution.dispatcher import dispatch_tool
from app.models.tool import ToolName, ToolErrorCode


class TestToolDispatcher(unittest.TestCase):

    @patch("app.execution.dispatcher.get_tool_handler")
    def test_dispatch_search_files(self, mock_get_handler):

        mock_handler = Mock(
            return_value=[
                {"name": "totalmarks.xlsx"}
            ]
        )

        mock_get_handler.return_value = mock_handler

        result = dispatch_tool(
            ToolName.SEARCH_FILES,
            {
                "filename": "totalmarks"
            },
        )

        mock_handler.assert_called_once_with(
            filename="totalmarks"
        )

        self.assertTrue(result.success)
        self.assertEqual(
            result.tool_name,
            ToolName.SEARCH_FILES,
        )
        self.assertEqual(
            result.data,
            [{"name": "totalmarks.xlsx"}],
        )
        self.assertIsNone(result.error_code)
        self.assertIsNone(result.error_message)

    @patch("app.execution.dispatcher.get_tool_handler")
    def test_dispatch_list_directory(self, mock_get_handler):

        mock_handler = Mock(return_value=[])

        mock_get_handler.return_value = mock_handler

        result = dispatch_tool(
            ToolName.LIST_DIRECTORY,
            {
                "folder_name": "documents"
            },
        )

        mock_handler.assert_called_once_with(
            folder_name="documents"
        )

        self.assertTrue(result.success)
        self.assertEqual(
            result.tool_name,
            ToolName.LIST_DIRECTORY,
        )
        self.assertEqual(result.data, [])
        self.assertIsNone(result.error_code)

    @patch(
        "app.execution.dispatcher.ensure_approved_file_path"
    )
    @patch("app.execution.dispatcher.get_tool_handler")
    def test_dispatch_file_metadata(
        self,
        mock_get_handler,
        mock_path_check,
    ):

        mock_path_check.return_value = (
            "C:/Users/Test/Documents/report.pdf"
        )

        mock_handler = Mock(
            return_value={
                "name": "report.pdf",
                "size_bytes": 1024,
            }
        )

        mock_get_handler.return_value = mock_handler

        result = dispatch_tool(
            ToolName.GET_FILE_METADATA,
            {
                "file_path": "C:/Users/Test/Documents/report.pdf"
            },
        )

        mock_path_check.assert_called_once()

        mock_handler.assert_called_once_with(
            file_path="C:/Users/Test/Documents/report.pdf"
        )

        self.assertTrue(result.success)
        self.assertEqual(
            result.tool_name,
            ToolName.GET_FILE_METADATA,
        )
        self.assertEqual(
            result.data["name"],
            "report.pdf",
        )

    @patch("app.execution.dispatcher.get_tool_handler")
    def test_invalid_arguments_return_failure(
        self,
        mock_get_handler,
    ):

        result = dispatch_tool(
            ToolName.LIST_DIRECTORY,
            {
                "folder_name": "system32"
            },
        )

        self.assertFalse(result.success)

        self.assertEqual(
            result.tool_name,
            ToolName.LIST_DIRECTORY,
        )

        self.assertEqual(
            result.error_code,
            ToolErrorCode.INVALID_ARGUMENTS,
        )

        self.assertEqual(
            result.error_message,
            "The tool arguments are invalid.",
        )

        self.assertIsNone(result.data)

        mock_get_handler.assert_not_called()

    def test_unsupported_tool_is_rejected(self):

        with self.assertRaises(ValueError):
            dispatch_tool(
                "delete_file",
                {},
            )

    @patch("app.execution.dispatcher.get_tool_handler")
    def test_handler_exception_returns_failure(
        self,
        mock_get_handler,
    ):

        mock_handler = Mock(
            side_effect=FileNotFoundError(
                "Sensitive internal path: C:/Users/Test/missing_file"
            )
        )

        mock_get_handler.return_value = mock_handler

        result = dispatch_tool(
            ToolName.SEARCH_FILES,
            {
                "filename": "missing_file"
            },
        )

        self.assertFalse(result.success)

        self.assertEqual(
            result.tool_name,
            ToolName.SEARCH_FILES,
        )

        self.assertEqual(
            result.error_code,
            ToolErrorCode.NOT_FOUND,
        )

        self.assertEqual(
            result.error_message,
            "The requested file or folder was not found.",
        )

        # Ensure internal paths and exception details are not exposed.
        self.assertNotIn(
            "C:/Users/Test",
            result.error_message,
        )

        self.assertIsNone(result.data)


if __name__ == "__main__":
    unittest.main()
