
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from app.execution.path_security import (
    ensure_approved_file_path,
)


class TestPathSecurity(unittest.TestCase):

    @patch(
        "app.execution.path_security.SEARCH_LOCATIONS",
        ["documents"],
    )
    def test_file_inside_approved_folder(self):

        with tempfile.TemporaryDirectory() as temp_dir:

            root = Path(temp_dir)
            file_path = root / "report.pdf"
            file_path.write_text("test")

            with patch(
                "app.execution.path_security.get_known_folder",
                return_value=root,
            ):

                result = ensure_approved_file_path(
                    str(file_path)
                )

            self.assertEqual(
                result,
                str(file_path.resolve()),
            )

    @patch(
        "app.execution.path_security.SEARCH_LOCATIONS",
        ["documents"],
    )
    def test_file_outside_approved_folder_rejected(self):

        with tempfile.TemporaryDirectory() as temp_dir:

            root = Path(temp_dir)
            approved_folder = root / "Documents"
            approved_folder.mkdir()

            outside_file = root / "secret.txt"
            outside_file.write_text("test")

            with patch(
                "app.execution.path_security.get_known_folder",
                return_value=approved_folder,
            ):

                with self.assertRaises(PermissionError):
                    ensure_approved_file_path(
                        str(outside_file)
                    )

    @patch(
        "app.execution.path_security.SEARCH_LOCATIONS",
        ["documents"],
    )
    def test_directory_is_rejected(self):

        with tempfile.TemporaryDirectory() as temp_dir:

            root = Path(temp_dir)

            with patch(
                "app.execution.path_security.get_known_folder",
                return_value=root,
            ):

                with self.assertRaises(ValueError):
                    ensure_approved_file_path(
                        str(root)
                    )

    def test_nonexistent_file_is_rejected(self):

        with tempfile.TemporaryDirectory() as temp_dir:

            missing_file = (
                Path(temp_dir) / "missing.pdf"
            )

            with self.assertRaises(FileNotFoundError):
                ensure_approved_file_path(
                    str(missing_file)
                )


if __name__ == "__main__":
    unittest.main()
