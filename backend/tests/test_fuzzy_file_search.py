import unittest
import tempfile

from pathlib import Path
from unittest.mock import patch

from app.automation.file_system import search_files


class TestFuzzyFileSearch(unittest.TestCase):

    def setUp(self):

        self.temp_directory = tempfile.TemporaryDirectory()

        self.root = Path(
            self.temp_directory.name
        )

        # Create test files.
        (self.root / "totalMarks.xlsx").write_text("Marks")
        (self.root / "TotalMarks_backup.xlsx").write_text("Backup")
        (self.root / "random_ahh_totalmarks.xlsx").write_text("Random")
        (self.root / "report.pdf").write_text("Report")
        (self.root / "meeting_notes.docx").write_text("Meeting")

        self.folder_patch = patch(
            "app.automation.file_system.get_known_folder",
            return_value=self.root
        )

        self.folder_patch.start()

    def tearDown(self):

        self.folder_patch.stop()

        self.temp_directory.cleanup()

    def test_exact_filename_match(self):

        results = search_files(
            filename="totalMarks.xlsx",
            locations=["documents"]
        )

        self.assertGreaterEqual(len(results), 1)

        self.assertEqual(
            results[0]["name"],
            "totalMarks.xlsx"
        )

    def test_case_insensitive_matching(self):

        results = search_files(
            filename="TOTALMARKS",
            locations=["documents"]
        )

        names = [
            result["name"]
            for result in results
        ]

        self.assertIn("totalMarks.xlsx", names)

    def test_normalized_matching(self):

        results = search_files(
            filename="total marks",
            locations=["documents"]
        )

        names = [
            result["name"]
            for result in results
        ]

        self.assertIn("totalMarks.xlsx", names)

    def test_fuzzy_matching_with_typo(self):

        results = search_files(
            filename="ttoal marks",
            locations=["documents"]
        )

        names = [
            result["name"]
            for result in results
        ]

        self.assertIn("totalMarks.xlsx", names)

    def test_multiple_typos(self):

        results = search_files(
            filename="radom ttoal marks",
            locations=["documents"]
        )

        names = [
            result["name"]
            for result in results
        ]

        self.assertIn(
            "random_ahh_totalmarks.xlsx",
            names
        )

        self.assertIn(
            "totalMarks.xlsx",
            names
        )

    def test_fuzzy_results_are_ranked(self):

        results = search_files(
            filename="radom ttoal marks",
            locations=["documents"]
        )

        self.assertGreaterEqual(
            len(results),
            2
        )

        self.assertEqual(
            results[0]["name"],
            "random_ahh_totalmarks.xlsx"
        )

    def test_extension_filter_with_fuzzy_matching(self):

        results = search_files(
            filename="ttoal marks",
            locations=["documents"],
            extension=".xlsx"
        )

        for result in results:
            self.assertEqual(
                result["extension"],
                ".xlsx"
            )

        names = [
            result["name"]
            for result in results
        ]

        self.assertIn(
            "totalMarks.xlsx",
            names
        )

    def test_unrelated_filename_does_not_match(self):

        results = search_files(
            filename="zzzzzzzzzz",
            locations=["documents"]
        )

        self.assertEqual(
            results,
            []
        )

    def test_result_structure_is_preserved(self):

        results = search_files(
            filename="totalMarks",
            locations=["documents"]
        )

        self.assertGreater(len(results), 0)

        expected_keys = {
            "name",
            "path",
            "extension",
            "size_bytes",
            "location"
        }

        for result in results:
            self.assertEqual(
                set(result.keys()),
                expected_keys
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)