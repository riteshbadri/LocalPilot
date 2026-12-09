import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.automation import windows_actions


class TestWindowMatching(unittest.TestCase):
    def test_matches_app_name_inside_window_title(self):
        window = {"title": "Adobe Acrobat Pro - Brave", "process_path": None}
        self.assertTrue(windows_actions._matches_window("brave", window))

    def test_typo_tolerant_app_title_match(self):
        window = {"title": "Untitled - Notepad", "process_path": None}
        self.assertTrue(windows_actions._matches_window("notepd", window))

    def test_close_count_posts_close_only_to_requested_matches(self):
        windows = [
            {"window_id": f"id-{index}", "title": f"Untitled - Notepad {index}", "window_handle": hex(100 + index)}
            for index in range(3)
        ]
        post_message = MagicMock(return_value=1)
        user32 = SimpleNamespace(PostMessageW=post_message)
        with patch.object(windows_actions, "os", SimpleNamespace(name="nt")), patch.object(
            windows_actions, "discover_open_windows", return_value=windows
        ), patch.object(windows_actions.ctypes, "WinDLL", return_value=user32):
            result = windows_actions.close_window("notepad", count=2)

        self.assertEqual(result["closed_count"], 2)
        self.assertEqual(len(result["windows"]), 2)
        self.assertEqual(post_message.call_count, 2)


if __name__ == "__main__":
    unittest.main()
