import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from app.automation.applications import (
    discover_applications,
    launch_application,
    search_applications,
)
from app.models.tool import ToolName, validate_tool_input


class TestApplicationDiscovery(unittest.TestCase):
    def test_discovers_start_menu_shortcut_and_stable_identifier(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            root.mkdir(parents=True)
            (root / "LocalPilot Sample.lnk").write_bytes(b"shortcut")

            with patch.dict(
                os.environ,
                {"APPDATA": temp, "PROGRAMDATA": ""},
                clear=False,
            ), patch(
                "app.automation.applications._discover_app_paths",
                return_value=[],
            ), patch(
                "app.automation.applications._discover_uninstall_entries",
                return_value=[],
            ):
                first = discover_applications()
                second = discover_applications()

        self.assertEqual(len(first), 1)
        self.assertEqual(first[0]["name"], "LocalPilot Sample")
        self.assertEqual(first[0]["application_id"], second[0]["application_id"])
        self.assertEqual(first[0]["discovery_source"], "start_menu_shortcut")

    def test_search_matches_application_alias(self):
        apps = [{
            "application_id": "trusted-app-id",
            "name": "Visual Studio Code",
            "executable_path": None,
            "shortcut_path": r"C:\ProgramData\Start Menu\VSCode.lnk",
            "discovery_source": "start_menu_shortcut",
        }]
        with patch(
            "app.automation.applications.discover_applications",
            return_value=apps,
        ):
            results = search_applications("vscode")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["application_id"], "trusted-app-id")

    def test_search_matches_common_spelling_typo(self):
        apps = [{
            "application_id": "trusted-telegram-id",
            "name": "Telegram Desktop",
            "executable_path": None,
            "shortcut_path": r"C:\ProgramData\Telegram.lnk",
            "discovery_source": "start_menu_shortcut",
        }]
        with patch(
            "app.automation.applications.discover_applications",
            return_value=apps,
        ):
            results = search_applications("teglram")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["name"], "Telegram Desktop")

    def test_search_matches_typo_in_multiword_app_name(self):
        app = {
            "application_id": "trusted-intellij-id",
            "name": "IntelliJ IDEA 2026.1.3",
            "executable_path": None,
            "shortcut_path": r"C:\ProgramData\IntelliJ.lnk",
            "discovery_source": "start_menu_shortcut",
        }
        with patch("app.automation.applications.discover_applications", return_value=[app]):
            results = search_applications("intlelij idea")
        self.assertEqual(results[0]["name"], "IntelliJ IDEA 2026.1.3")

    def test_launch_requests_multiple_instances(self):
        with tempfile.TemporaryDirectory() as temp:
            executable = Path(temp) / "notepad.exe"
            executable.write_bytes(b"test executable")
            application = {
                "application_id": "indexed-notepad",
                "name": "Notepad",
                "executable_path": str(executable),
                "shortcut_path": None,
                "discovery_source": "app_paths_registry",
            }
            with patch("app.automation.applications.discover_applications", return_value=[application]), patch(
                "app.automation.applications._is_approved_executable", return_value=True
            ), patch("app.automation.applications.subprocess.Popen") as popen:
                result = launch_application("notepad", count=3)
        self.assertEqual(result["instances_requested"], 3)
        self.assertEqual(popen.call_count, 3)

    def test_browser_suffix_does_not_block_application_match(self):
        app = {
            "application_id": "trusted-brave-id",
            "name": "Brave",
            "executable_path": None,
            "shortcut_path": r"C:\ProgramData\Brave.lnk",
            "discovery_source": "start_menu_shortcut",
        }
        with patch("app.automation.applications.discover_applications", return_value=[app]):
            results = search_applications("brave browser")
        self.assertEqual(results[0]["name"], "Brave")

    def test_launch_resolves_index_entry_and_never_uses_shell(self):
        with tempfile.TemporaryDirectory() as temp:
            executable = Path(temp) / "chrome.exe"
            executable.write_bytes(b"test executable")
            application = {
                "application_id": "indexed-chrome",
                "name": "Google Chrome",
                "executable_path": str(executable),
                "shortcut_path": None,
                "discovery_source": "app_paths_registry",
            }
            with patch(
                "app.automation.applications.discover_applications",
                return_value=[application],
            ), patch(
                "app.automation.applications._is_approved_executable",
                return_value=True,
            ), patch(
                "app.automation.applications.subprocess.Popen",
            ) as popen:
                result = launch_application("chrome")

        self.assertTrue(result["launched"])
        self.assertEqual(result["application_id"], "indexed-chrome")
        popen.assert_called_once_with([str(executable)], shell=False)

    def test_unknown_application_is_not_launched(self):
        with patch(
            "app.automation.applications.discover_applications",
            return_value=[],
        ), patch(
            "app.automation.applications.subprocess.Popen",
        ) as popen:
            with self.assertRaises(FileNotFoundError):
                launch_application("Definitely Not Installed")
        popen.assert_not_called()

    def test_application_tool_rejects_executable_paths(self):
        with self.assertRaises(ValidationError):
            validate_tool_input(
                ToolName.LAUNCH_APPLICATION,
                {"application_name": r"C:\\Windows\\System32\\calc.exe"},
            )

    def test_application_id_can_resolve_a_discovered_entry(self):
        with tempfile.TemporaryDirectory() as temp:
            shortcut_root = Path(temp) / "Programs"
            shortcut_root.mkdir()
            shortcut = shortcut_root / "Chrome.lnk"
            shortcut.write_bytes(b"shortcut")
            application = {
                "application_id": "1234567890abcdef1234",
                "name": "Google Chrome",
                "executable_path": None,
                "shortcut_path": str(shortcut),
                "discovery_source": "start_menu_shortcut",
            }
            with patch(
                "app.automation.applications.discover_applications",
                return_value=[application],
            ), patch(
                "app.automation.applications._start_menu_roots",
                return_value=[shortcut_root],
            ), patch(
                "app.automation.applications.os.startfile",
            ) as startfile:
                result = launch_application(application_id=application["application_id"])

        self.assertEqual(result["application_id"], application["application_id"])
        startfile.assert_called_once()


if __name__ == "__main__":
    unittest.main()
