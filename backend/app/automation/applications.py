"""Discover and launch installed Windows applications via a trusted index."""

import hashlib
import os
import re
import subprocess
import winreg
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, Iterable, List, Optional


_APP_PATHS_KEY = r"Software\Microsoft\Windows\CurrentVersion\App Paths"
_UNINSTALL_KEYS = (
    r"Software\Microsoft\Windows\CurrentVersion\Uninstall",
    r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
)
_ALIASES = {
    "google chrome": {"chrome", "google chrome browser"},
    "visual studio code": {"vscode", "vs code", "code"},
    "telegram desktop": {"telegram"},
    "mozilla firefox": {"firefox"},
}
_WINDOWS_BUILT_INS = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "snipping tool": "SnippingTool.exe",
    "task manager": "Taskmgr.exe",
    "file explorer": "explorer.exe",
}


def _normalize(value: str) -> str:
    return "".join(character for character in value.casefold() if character.isalnum())


def _normalize_application_name(value: str) -> str:
    value = re.sub(r"\b(browsers?|applications?|apps?|programs?|software)\b", " ", value.casefold())
    return _normalize(value)


def _application_id(name: str, target: Path) -> str:
    identity = f"{name.casefold()}|{str(target.resolve()).casefold()}"
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20]


def _extract_executable(value: object) -> Optional[Path]:
    if not isinstance(value, str) or not value.strip():
        return None
    match = re.match(r'^"([^"]+)"|^([^,\s]+)', value.strip())
    if not match:
        return None
    raw_path = match.group(1) or match.group(2)
    raw_path = os.path.expandvars(raw_path.strip())
    path = Path(raw_path)
    return path if path.suffix.casefold() == ".exe" else None


def _approved_program_roots() -> List[Path]:
    roots = [
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
    ]
    resolved_roots = [Path(root).resolve() for root in roots if root]
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        resolved_roots.append(
            (Path(local_app_data) / "Programs").resolve()
        )
    return resolved_roots


def _is_approved_executable(path: Path) -> bool:
    try:
        resolved = path.resolve(strict=True)
        if not resolved.is_file() or resolved.suffix.casefold() != ".exe":
            return False
        return any(
            resolved.is_relative_to(root)
            for root in _approved_program_roots()
        )
    except (OSError, ValueError):
        return False


def _start_menu_roots() -> List[Path]:
    roots = []
    for base in (os.environ.get("APPDATA"), os.environ.get("PROGRAMDATA")):
        if base:
            roots.append(
                Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            )
    return roots


def _entry(
    name: str,
    source: str,
    executable_path: Optional[Path] = None,
    shortcut_path: Optional[Path] = None,
) -> Optional[dict]:
    target = executable_path or shortcut_path
    if not name.strip() or target is None:
        return None
    return {
        "application_id": _application_id(name.strip(), target),
        "name": name.strip(),
        "executable_path": str(executable_path.resolve()) if executable_path else None,
        "shortcut_path": str(shortcut_path.resolve()) if shortcut_path else None,
        "discovery_source": source,
    }


def _discover_shortcuts() -> Iterable[dict]:
    for root in _start_menu_roots():
        if not root.is_dir():
            continue
        try:
            shortcuts = root.rglob("*.lnk")
            for shortcut in shortcuts:
                try:
                    if shortcut.is_file():
                        result = _entry(
                            shortcut.stem,
                            "start_menu_shortcut",
                            shortcut_path=shortcut,
                        )
                        if result:
                            yield result
                except OSError:
                    continue
        except OSError:
            continue


def _registry_children(hive, path: str):
    try:
        with winreg.OpenKey(hive, path) as root:
            count = winreg.QueryInfoKey(root)[0]
            for index in range(count):
                try:
                    yield winreg.EnumKey(root, index)
                except OSError:
                    continue
    except OSError:
        return


def _discover_app_paths() -> Iterable[dict]:
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for registry_path in (
            _APP_PATHS_KEY,
            r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths",
        ):
            for executable_name in _registry_children(hive, registry_path):
                try:
                    with winreg.OpenKey(hive, f"{registry_path}\\{executable_name}") as key:
                        raw_path, _ = winreg.QueryValueEx(key, "")
                    executable = _extract_executable(raw_path)
                    if executable and _is_approved_executable(executable):
                        result = _entry(
                            Path(executable_name).stem,
                            "app_paths_registry",
                            executable_path=executable,
                        )
                        if result:
                            yield result
                except OSError:
                    continue


def _discover_uninstall_entries() -> Iterable[dict]:
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for registry_path in _UNINSTALL_KEYS:
            for subkey in _registry_children(hive, registry_path):
                try:
                    with winreg.OpenKey(hive, f"{registry_path}\\{subkey}") as key:
                        name, _ = winreg.QueryValueEx(key, "DisplayName")
                        icon, _ = winreg.QueryValueEx(key, "DisplayIcon")
                    executable = _extract_executable(icon)
                    if executable and _is_approved_executable(executable):
                        result = _entry(
                            str(name),
                            "uninstall_registry",
                            executable_path=executable,
                        )
                        if result:
                            yield result
                except OSError:
                    continue


def discover_applications() -> List[dict]:
    """Build a fresh index from Start Menu and approved registry sources."""
    discovered = [
        *_discover_shortcuts(),
        *_discover_app_paths(),
        *_discover_uninstall_entries(),
    ]
    unique: Dict[str, dict] = {}
    for application in discovered:
        unique.setdefault(application["application_id"], application)
    return sorted(unique.values(), key=lambda item: item["name"].casefold())


def _aliases(name: str) -> set[str]:
    normalized = _normalize(name)
    aliases = {name}
    for canonical, variants in _ALIASES.items():
        if _normalize(canonical) == normalized:
            aliases.update(variants)
        elif any(_normalize(variant) == normalized for variant in variants):
            aliases.add(canonical)
            aliases.update(variants)
    return aliases


def _match_score(query: str, application: dict) -> float:
    normalized_query = _normalize_application_name(query)
    if not normalized_query:
        return 0.0
    candidates = _aliases(application["name"])
    scores = []
    for candidate in candidates:
        normalized_candidate = _normalize_application_name(candidate)
        if normalized_query == normalized_candidate:
            scores.append(1.0)
        elif normalized_query in normalized_candidate:
            scores.append(0.90)
        else:
            whole_score = SequenceMatcher(
                None,
                normalized_query,
                normalized_candidate,
                autojunk=False,
            ).ratio()
            query_words = re.findall(r"[a-z0-9]+", normalized_query)
            candidate_words = re.findall(r"[a-z0-9]+", normalized_candidate)
            if query_words and candidate_words:
                token_scores = [
                    max(
                        SequenceMatcher(None, word, candidate_word, autojunk=False).ratio()
                        for candidate_word in candidate_words
                    )
                    for word in query_words
                ]
                # Requiring every query token avoids matching an unrelated app
                # merely because one short token happens to be similar.
                token_score = sum(token_scores) / len(token_scores)
                if all(score >= 0.72 for score in token_scores):
                    whole_score = max(whole_score, token_score)
            scores.append(whole_score)
    return max(scores, default=0.0)


def search_applications(query: str) -> List[dict]:
    if not query or not query.strip():
        raise ValueError("Application search query cannot be empty.")
    ranked = [
        (_match_score(query, application), application)
        for application in discover_applications()
    ]
    ranked = [item for item in ranked if item[0] >= 0.45]
    ranked.sort(key=lambda item: (-item[0], item[1]["name"].casefold()))
    return [application for _, application in ranked]


def launch_application(
    application_name: Optional[str] = None,
    application_id: Optional[str] = None,
    count: Optional[int] = None,
) -> dict:
    """Launch only a high-confidence match from the trusted app index."""
    count = count or 1
    if not 1 <= count <= 10:
        raise ValueError("You can open between 1 and 10 app windows at a time.")
    if application_id is None and application_name:
        builtin = _WINDOWS_BUILT_INS.get(application_name.casefold().strip())
        if builtin:
            if os.name != "nt":
                raise OSError("Windows built-in apps are available on Windows only.")
            for _ in range(count):
                subprocess.Popen([builtin], shell=False)
            return {
                "application_id": None,
                "name": application_name.strip().title(),
                "launched": True,
                "instances_requested": count,
            }

    applications = discover_applications()
    if application_id is not None:
        application = next(
            (item for item in applications if item["application_id"] == application_id),
            None,
        )
        if application is None:
            raise FileNotFoundError("The requested application was not found.")
    else:
        if not application_name:
            raise ValueError("Provide an application name or indexed identifier.")
        ranked = [
            (_match_score(application_name, application), application)
            for application in applications
        ]
        ranked.sort(key=lambda item: (-item[0], item[1]["name"].casefold()))
        if not ranked or ranked[0][0] < 0.80:
            raise FileNotFoundError("The requested application was not found.")
        if len(ranked) > 1 and ranked[1][0] >= 0.80 and ranked[0][0] - ranked[1][0] < 0.05:
            raise ValueError("Multiple applications match. Please use a more specific name.")
        application = ranked[0][1]
    executable_value = application["executable_path"]
    shortcut_value = application["shortcut_path"]

    if executable_value:
        executable = Path(executable_value)
        if not _is_approved_executable(executable):
            raise PermissionError("The application is outside approved install locations.")
        for _ in range(count):
            subprocess.Popen([str(executable)], shell=False)
    elif shortcut_value:
        shortcut = Path(shortcut_value).resolve(strict=True)
        if shortcut.suffix.casefold() != ".lnk" or not any(
            shortcut.is_relative_to(root.resolve()) for root in _start_menu_roots()
        ):
            raise PermissionError("The application shortcut is not trusted.")
        for _ in range(count):
            os.startfile(str(shortcut))
    else:
        raise FileNotFoundError("The application no longer exists.")

    return {
        "application_id": application["application_id"],
        "name": application["name"],
        "launched": True,
        "instances_requested": count,
    }
