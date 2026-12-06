
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from app.automation.file_system import (
    get_known_folder,
    list_directory,
    search_files,
    get_file_metadata,
)


class TestFileSystem(unittest.TestCase):

    # --------------------------------------------------------
    # 1. TEST get_known_folder()
    # --------------------------------------------------------

    @patch("app.automation.file_system.winreg")
    def test_get_known_folder(self, mock_winreg):

        with tempfile.TemporaryDirectory() as temp_dir:

            mock_key = mock_winreg.OpenKey.return_value.__enter__.return_value

            mock_winreg.QueryValueEx.return_value = (
                temp_dir,
                0
            )

            result = get_known_folder("documents")

            self.assertEqual(result, Path(temp_dir).resolve())
            self.assertTrue(result.is_dir())

    def test_get_known_folder_invalid_name(self):

        with self.assertRaises(ValueError):
            get_known_folder("invalid_folder")

    # --------------------------------------------------------
    # 2. TEST list_directory()
    # --------------------------------------------------------

    @patch("app.automation.file_system.get_known_folder")
    def test_list_directory(self, mock_get_folder):

        with tempfile.TemporaryDirectory() as temp_dir:

            root = Path(temp_dir)

            # Create test files and folders
            (root / "report.pdf").write_text("Test PDF")
            (root / "notes.txt").write_text("Test notes")
            (root / "Projects").mkdir()

            mock_get_folder.return_value = root

            results = list_directory("documents")

            self.assertEqual(len(results), 3)

            file_names = [
                item["name"] for item in results
            ]

            self.assertIn("report.pdf", file_names)
            self.assertIn("notes.txt", file_names)
            self.assertIn("Projects", file_names)

            # Validate file extensions
            report = next(
                item for item in results
                if item["name"] == "report.pdf"
            )

            self.assertEqual(report["type"], "file")
            self.assertEqual(report["extension"], ".pdf")

            # Validate directory type
            projects = next(
                item for item in results
                if item["name"] == "Projects"
            )

            self.assertEqual(projects["type"], "directory")
            self.assertIsNone(projects["extension"])

    # --------------------------------------------------------
    # 3. TEST search_files()
    # --------------------------------------------------------

    @patch("app.automation.file_system.get_known_folder")
    def test_search_files(self, mock_get_folder):

        with tempfile.TemporaryDirectory() as temp_dir:

            root = Path(temp_dir)

            # Create nested directories
            documents = root / "Documents"
            documents.mkdir()

            projects = documents / "Projects"
            projects.mkdir()

            # Create test files
            (documents / "totalMarks.xlsx").write_text("Marks")
            (projects / "TotalMarks_backup.xlsx").write_text("Backup")
            (documents / "notes.txt").write_text("Notes")

            mock_get_folder.return_value = documents

            results = search_files(
                filename="totalMarks",
                locations=["documents"]
            )

            self.assertEqual(len(results), 2)

            result_names = [
                item["name"] for item in results
            ]

            self.assertIn("totalMarks.xlsx", result_names)
            self.assertIn("TotalMarks_backup.xlsx", result_names)

    @patch("app.automation.file_system.get_known_folder")
    def test_search_files_with_extension(self, mock_get_folder):

        with tempfile.TemporaryDirectory() as temp_dir:

            root = Path(temp_dir)

            (root / "report.pdf").write_text("PDF")
            (root / "report.txt").write_text("Text")

            mock_get_folder.return_value = root

            results = search_files(
                filename="report",
                locations=["documents"],
                extension=".pdf"
            )

            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["name"], "report.pdf")

    def test_search_files_empty_filename(self):

        with self.assertRaises(ValueError):
            search_files("")

    def test_search_files_invalid_location(self):

        with self.assertRaises(ValueError):
            search_files(
                filename="report",
                locations=["invalid_folder"]
            )

    # --------------------------------------------------------
    # 4. TEST get_file_metadata()
    # --------------------------------------------------------

    def test_get_file_metadata(self):

        with tempfile.TemporaryDirectory() as temp_dir:

            file_path = Path(temp_dir) / "report.txt"
            file_path.write_text("Hello LocalPilot")

            result = get_file_metadata(str(file_path))

            self.assertEqual(result["name"], "report.txt")
            self.assertEqual(result["extension"], ".txt")
            self.assertEqual(
                result["size_bytes"],
                file_path.stat().st_size
            )

            self.assertIn("size_mb", result)
            self.assertIn("created_at", result)
            self.assertIn("modified_at", result)

    def test_get_file_metadata_nonexistent_file(self):

        with self.assertRaises(FileNotFoundError):
            get_file_metadata(
                "C:/LocalPilot/nonexistent_file.txt"
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
