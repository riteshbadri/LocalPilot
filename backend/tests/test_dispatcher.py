
import unittest
from unittest.mock import patch, Mock
from pydantic import ValidationError

from app.execution.dispatcher import dispatch_tool
from app.models.tool import ToolName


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

    @patch("app.execution.dispatcher.get_tool_handler")
    def test_invalid_arguments_are_rejected(
        self,
        mock_get_handler,
    ):

        with self.assertRaises(ValidationError):
            dispatch_tool(
                ToolName.LIST_DIRECTORY,
                {
                    "folder_name": "system32"
                },
            )

        mock_get_handler.assert_not_called()

    def test_unsupported_tool_is_rejected(self):

        with self.assertRaises(ValueError):
            dispatch_tool(
                "delete_file",
                {},
            )

    @patch("app.execution.dispatcher.get_tool_handler")
    def test_handler_exception_propagates(
        self,
        mock_get_handler,
    ):

        mock_handler = Mock(
            side_effect=FileNotFoundError(
                "Test file not found"
            )
        )

        mock_get_handler.return_value = mock_handler

        with self.assertRaises(FileNotFoundError):
            dispatch_tool(
                ToolName.SEARCH_FILES,
                {
                    "filename": "missing_file"
                },
            )


if __name__ == "__main__":
    unittest.main()
