
import unittest

from app.automation.file_system import (
    _filename_match_score,
    _token_similarity,
)


class TestFuzzyPrecision(unittest.TestCase):

    def test_short_token_does_not_match_inside_long_token(self):
        score = _token_similarity("a", "total")
        self.assertLess(score, 0.62)

    def test_short_token_does_not_match_marks(self):
        score = _token_similarity("a", "marks")
        self.assertLess(score, 0.62)

    def test_typo_tolerant_total_marks(self):
        score = _filename_match_score(
            "ttoal marks",
            "totalMarks.xlsx"
        )
        self.assertGreaterEqual(score, 0.72)

    def test_multiple_typos(self):
        score = _filename_match_score(
            "radom ttoal marks",
            "random_ahh_totalmarks.xlsx"
        )
        self.assertGreaterEqual(score, 0.72)

    def test_unrelated_fonttools_filename_rejected(self):
        score = _filename_match_score(
            "total marks",
            "_a_v_a_r.py"
        )
        self.assertLess(score, 0.72)

    def test_unrelated_fonttools_filename_rejected_2(self):
        score = _filename_match_score(
            "total marks",
            "_l_c_a_r.py"
        )
        self.assertLess(score, 0.72)

    def test_exact_match_gets_highest_score(self):
        score = _filename_match_score(
            "totalMarks.xlsx",
            "totalMarks.xlsx"
        )
        self.assertEqual(score, 1.0)

    def test_normalized_match(self):
        score = _filename_match_score(
            "total marks",
            "totalMarks.xlsx"
        )
        self.assertEqual(score, 1.0)


if __name__ == "__main__":
    unittest.main()
