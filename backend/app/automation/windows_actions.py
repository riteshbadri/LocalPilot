"""Constrained Windows Settings, Clock, and graceful window-close actions."""

import ctypes
import os
import re
from difflib import SequenceMatcher
from ctypes import wintypes
from pathlib import Path

from app.automation.windows import discover_open_windows
from app.models.tool import SettingsPage


SETTINGS_URIS = {
    SettingsPage.HOME: "ms-settings:",
    SettingsPage.DISPLAY: "ms-settings:display",
    SettingsPage.ABOUT: "ms-settings:about",
    SettingsPage.WINDOWS_UPDATE: "ms-settings:windowsupdate",
    SettingsPage.SOUND: "ms-settings:sound",
    SettingsPage.NETWORK: "ms-settings:network-status",
    SettingsPage.BLUETOOTH: "ms-settings:bluetooth",
    SettingsPage.STORAGE: "ms-settings:storagesense",
    SettingsPage.APPS: "ms-settings:appsfeatures",
    SettingsPage.DEFAULT_APPS: "ms-settings:defaultapps",
    SettingsPage.DATE_TIME: "ms-settings:dateandtime",
    SettingsPage.PRIVACY: "ms-settings:privacy",
    SettingsPage.PERSONALIZATION: "ms-settings:personalization",
    SettingsPage.ACCESSIBILITY: "ms-settings:easeofaccess",
    SettingsPage.WINDOWS_SECURITY: "ms-settings:windowsdefender",
    SettingsPage.MICROPHONE: "ms-settings:privacy-microphone",
}


def open_settings_page(page: SettingsPage) -> dict:
    """Open a fixed, allowlisted Windows Settings destination."""
    if os.name != "nt":
        raise OSError("Windows Settings pages are available on Windows only.")
    try:
        selected_page = SettingsPage(page)
    except (TypeError, ValueError):
        raise ValueError("Unsupported Windows Settings page.")
    uri = SETTINGS_URIS[selected_page]
    os.startfile(uri)
    return {"page": selected_page.value, "opened": True}


def open_clock() -> dict:
    """Open the Windows Clock app so the user can set an alarm or timer."""
    if os.name != "nt":
        raise OSError("Windows Clock is available on Windows only.")
    os.startfile("ms-clock:")
    return {"application": "Clock", "opened": True}


def _matches_window(query: str, window: dict) -> bool:
    title = str(window.get("title") or "").casefold()
    process = Path(str(window.get("process_path") or "")).stem.casefold()
    combined = f"{title} {process}"
    normalized_query = "".join(character for character in query if character.isalnum())
    normalized_combined = "".join(character for character in combined if character.isalnum())
    if normalized_query and normalized_query in normalized_combined:
        return True

    query_words = re.findall(r"[a-z0-9]+", query.casefold())
    candidate_words = re.findall(r"[a-z0-9]+", combined)
    if not query_words:
        return False
    for word in query_words:
        if len(word) < 4:
            if word not in candidate_words:
                return False
            continue
        if not any(
            word == candidate
            or SequenceMatcher(None, word, candidate, autojunk=False).ratio() >= 0.76
            for candidate in candidate_words
        ):
            return False
    return True


def close_window(window_query: str, all_matches: bool = False, count: int | None = None) -> dict:
    """Send WM_CLOSE to matching windows; never force-kill a process."""
    if os.name != "nt":
        raise OSError("Window management is available on Windows only.")
    query = window_query.casefold().strip()
    if not query:
        raise ValueError("A window title or application name is required.")

    windows = discover_open_windows()
    matches = [item for item in windows if _matches_window(query, item)]
    if not matches:
        raise FileNotFoundError("No open window matched that name.")
    if count is not None:
        if len(matches) < count:
            raise FileNotFoundError(f"Only {len(matches)} matching open window(s) were found; {count} were requested.")
        matches = matches[:count]
    elif not all_matches:
        # A generic app name closes the topmost matching window. Explicit
        # “all” or a count is required to close additional windows.
        matches = matches[:1]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    post_message = user32.PostMessageW
    post_message.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    post_message.restype = ctypes.c_int
    closed = []
    for window in matches:
        handle = wintypes.HWND(int(window["window_handle"], 16))
        ctypes.set_last_error(0)
        if not post_message(handle, 0x0010, 0, 0):
            raise ctypes.WinError(ctypes.get_last_error())
        closed.append({"window_id": window["window_id"], "title": window["title"]})
    return {
        "window_id": matches[0]["window_id"] if len(matches) == 1 else None,
        "title": matches[0]["title"] if len(matches) == 1 else None,
        "windows": closed,
        "closed_count": len(closed),
        "close_requested": True,
        "all_matches": all_matches,
        "method": "graceful_wm_close",
    }
