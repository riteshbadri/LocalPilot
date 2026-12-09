import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from app.automation.file_actions import create_file
from app.automation.file_system import count_files


class TestFileCreation(unittest.TestCase):
    def test_creates_unique_text_file_without_overwriting(self):
        with tempfile.TemporaryDirectory() as temp, patch(
            "app.automation.file_actions.get_known_folder", return_value=Path(temp)
        ):
            first = create_file("Note.txt", "desktop")
            Path(first["path"]).write_text("keep this", encoding="utf-8")
            second = create_file("Note.txt", "desktop")
            self.assertEqual(Path(first["path"]).read_text(encoding="utf-8"), "keep this")
            self.assertEqual(Path(second["path"]).name, "Note (2).txt")

    def test_creates_openable_excel_package(self):
        with tempfile.TemporaryDirectory() as temp, patch(
            "app.automation.file_actions.get_known_folder", return_value=Path(temp)
        ):
            result = create_file("Workbook.xlsx", "documents")
            with ZipFile(result["path"]) as workbook:
                self.assertIn("xl/workbook.xml", workbook.namelist())
                self.assertIn("xl/worksheets/sheet1.xml", workbook.namelist())

    def test_counts_supported_photo_extensions_in_selected_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "one.JPG").write_bytes(b"")
            (root / "two.webp").write_bytes(b"")
            (root / "not-a-photo.txt").write_text("x", encoding="utf-8")
            with patch("app.execution.path_security.ensure_approved_directory_path", return_value=str(root)):
                result = count_files("photos", path=str(root))
        self.assertEqual(result["count"], 2)
        self.assertFalse(result["incomplete"])


if __name__ == "__main__":
    unittest.main()
