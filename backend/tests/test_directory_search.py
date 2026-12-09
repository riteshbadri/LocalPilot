
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from app.automation.file_system import search_directories
from app.models.tool import FolderName


class TestSearchDirectories(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

        self.root = Path(self.temp_dir.name)

        # Create test directory structure.
        self.telegram = self.root / "Telegram Desktop"
        self.telegram.mkdir()

        self.projects = self.root / "Projects"
        self.projects.mkdir()

        self.telegram_backup = (
            self.projects / "Telegram Backup"
        )
        self.telegram_backup.mkdir()

        self.other_folder = self.root / "Pictures"
        self.other_folder.mkdir()
        self.work_folder = self.root / "Work Folder"
        self.work_folder.mkdir()

    def tearDown(self):
        self.temp_dir.cleanup()

    # --------------------------------------------------
    # Basic directory search tests
    # --------------------------------------------------

    @patch(
        "app.automation.file_system.get_known_folder"
    )
    def test_finds_exact_directory(self, mock_folder):

        mock_folder.return_value = self.root

        results = search_directories(
            "Telegram Desktop",
            [FolderName.DOWNLOADS],
        )

        self.assertEqual(len(results), 1)

        self.assertEqual(
            results[0]["folder_name"],
            "Telegram Desktop",
        )

        self.assertEqual(
            results[0]["root_folder"],
            "downloads",
        )

        self.assertEqual(
            results[0]["relative_path"],
            "Telegram Desktop",
        )

        self.assertEqual(
            results[0]["type"],
            "directory",
        )

    @patch(
        "app.automation.file_system.get_known_folder"
    )
    def test_partial_case_insensitive_search(self, mock_folder):

        mock_folder.return_value = self.root

        results = search_directories(
            "telegram",
            [FolderName.DOWNLOADS],
        )

        self.assertEqual(len(results), 2)

        found_names = {
            result["folder_name"]
            for result in results
        }

        self.assertEqual(
            found_names,
            {
                "Telegram Desktop",
                "Telegram Backup",
            },
        )

    @patch("app.automation.file_system.get_known_folder")
    def test_typo_tolerant_search_finds_telegram(self, mock_folder):
        mock_folder.return_value = self.root
        results = search_directories(
            "teglram",
            [FolderName.DOWNLOADS],
        )

        names = {result["folder_name"] for result in results}
        self.assertEqual(names, {"Telegram Desktop", "Telegram Backup"})

    @patch("app.automation.file_system.get_known_folder")
    def test_typo_tolerant_search_finds_folder(self, mock_folder):
        mock_folder.return_value = self.root
        results = search_directories(
            "foldr",
            [FolderName.DOWNLOADS],
        )

        self.assertEqual(
            [result["folder_name"] for result in results],
            ["Work Folder"],
        )

    @patch(
        "app.automation.file_system.get_known_folder"
    )
    def test_returns_empty_for_missing_directory(self, mock_folder):

        mock_folder.return_value = self.root

        results = search_directories(
            "FolderDoesNotExist",
            [FolderName.DOWNLOADS],
        )

        self.assertEqual(results, [])

    # --------------------------------------------------
    # Nested directory tests
    # --------------------------------------------------

    @patch(
        "app.automation.file_system.get_known_folder"
    )
    def test_returns_relative_path_for_nested_directory(
        self,
        mock_folder,
    ):

        mock_folder.return_value = self.root

        results = search_directories(
            "Telegram Backup",
            [FolderName.DOWNLOADS],
        )

        self.assertEqual(len(results), 1)

        self.assertEqual(
            results[0]["relative_path"],
            "Projects/Telegram Backup",
        )

    @patch(
        "app.automation.file_system.get_known_folder"
    )
    def test_returns_full_directory_path(self, mock_folder):

        mock_folder.return_value = self.root

        results = search_directories(
            "Telegram Desktop",
            [FolderName.DOWNLOADS],
        )

        self.assertEqual(
            Path(results[0]["path"]),
            self.telegram.resolve(),
        )

    # --------------------------------------------------
    # Input validation tests
    # --------------------------------------------------

    def test_rejects_empty_folder_name(self):

        with self.assertRaises(ValueError):
            search_directories("")

    def test_rejects_whitespace_folder_name(self):

        with self.assertRaises(ValueError):
            search_directories("   ")

    def test_rejects_path_as_folder_name(self):

        with self.assertRaises(ValueError):
            search_directories(
                "../Telegram Desktop"
            )

    def test_rejects_unsupported_location(self):

        with self.assertRaises(ValueError):
            search_directories(
                "Telegram",
                ["system32"],
            )

    def test_rejects_empty_locations(self):

        with self.assertRaises(ValueError):
            search_directories(
                "Telegram",
                [],
            )


if __name__ == "__main__":
    unittest.main()
