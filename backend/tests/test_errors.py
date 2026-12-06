
import unittest

from pydantic import ValidationError

from app.execution.errors import classify_error
from app.models.tool import (
    SearchFilesInput,
    ToolErrorCode,
)


class TestErrorClassification(unittest.TestCase):

    def test_validation_error(self):

        try:
            SearchFilesInput.model_validate({
                "filename": "",
            })
        except ValidationError as error:

            code, message = classify_error(error)

            self.assertEqual(
                code,
                ToolErrorCode.INVALID_ARGUMENTS,
            )

    def test_permission_error(self):

        code, message = classify_error(
            PermissionError("Access denied")
        )

        self.assertEqual(
            code,
            ToolErrorCode.PERMISSION_DENIED,
        )

    def test_file_not_found(self):

        code, message = classify_error(
            FileNotFoundError("Missing file")
        )

        self.assertEqual(
            code,
            ToolErrorCode.NOT_FOUND,
        )

    def test_filesystem_error(self):

        code, message = classify_error(
            OSError("Filesystem failure")
        )

        self.assertEqual(
            code,
            ToolErrorCode.FILESYSTEM_ERROR,
        )

    def test_unexpected_error(self):

        code, message = classify_error(
            RuntimeError("Internal error")
        )

        self.assertEqual(
            code,
            ToolErrorCode.INTERNAL_ERROR,
        )


if __name__ == "__main__":
    unittest.main()
