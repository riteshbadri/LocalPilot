
from functools import lru_cache
import logging
import re
from difflib import SequenceMatcher
from typing import List, Optional
from pathlib import Path
from uuid import uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)
from langchain_core.runnables import Runnable

from app.models.task import (
    PlannedAction,
    TaskPlan,
    TaskType,
)
from app.models.tool import ToolName
from app.planner.llm_factory import create_chat_model
from app.planner.prompts import build_planner_prompt

logger = logging.getLogger(__name__)


_SETTINGS_ALIASES = {
    "display": ("display", "resolution", "screen", "monitor"),
    "about": ("about", "device info", "device information", "laptop details", "system information", "system info"),
    "windows_update": ("windows update", "updates", "update"),
    "windows_security": ("windows security", "virus", "antivirus", "anti-virus", "defender", "protection", "threat", "security"),
    "sound": ("sound", "audio", "volume"),
    "network": ("network", "wifi", "wi-fi", "internet"),
    "bluetooth": ("bluetooth",),
    "storage": ("storage", "disk space"),
    "apps": ("apps", "installed applications", "uninstall apps"),
    "default_apps": ("default apps", "default application"),
    "date_time": ("date and time", "date/time", "clock settings", "time zone"),
    "privacy": ("privacy", "permissions"),
    "personalization": ("personalization", "wallpaper", "theme"),
    "accessibility": ("accessibility", "ease of access"),
    "microphone": ("microphone", "mic", "microphone privacy", "mic access"),
    "home": ("settings", "setting", "windows settings", "system settings"),
}

_ROOT_FOLDER_ALIASES = {
    "documents": ("documents", "document", "my documents"),
    "downloads": ("downloads", "download"),
    "desktop": ("desktop",),
    "pictures": ("pictures", "my pictures"),
    "music": ("music", "my music"),
    "videos": ("videos", "video", "my videos"),
    "favorites": ("favorites", "favourites"),
    "links": ("links",),
    "saved_games": ("saved games",),
    "searches": ("searches",),
    "3d_objects": ("3d objects", "3d objects folder"),
    "camera_roll": ("camera roll",),
    "saved_pictures": ("saved pictures",),
    "screenshots": ("screenshots", "screen shots"),
}


def _known_location(value: str) -> Optional[str]:
    normalized = value.casefold().strip(" .,:;!?")
    for location, aliases in _ROOT_FOLDER_ALIASES.items():
        for alias in aliases:
            if normalized == alias:
                return location
            if len(normalized) >= 5 and SequenceMatcher(None, normalized, alias, autojunk=False).ratio() >= 0.72:
                return location
    return None


def _extract_search_locations(text: str) -> tuple[str, list[str]]:
    """Remove approved root names from a search phrase and return their roots."""
    remaining = text
    selected = []
    aliases = sorted(
        ((alias, location) for location, variants in _ROOT_FOLDER_ALIASES.items() for alias in variants),
        key=lambda pair: len(pair[0]),
        reverse=True,
    )
    for alias, location in aliases:
        pattern = re.compile(rf"\b(?:in|from|on|within|and|,)\s+(?:(?:the|my)\s+)?{re.escape(alias)}\b", re.IGNORECASE)
        if pattern.search(remaining):
            selected.append(location)
            remaining = pattern.sub(" ", remaining)
    # Correct a misspelled location immediately following a scope preposition.
    for match in list(re.finditer(r"\b(?:in|from|on|within|and)\s+([a-z0-9]+)\b", remaining)):
        candidate = match.group(1)
        location = _known_location(candidate)
        if location:
            selected.append(location)
            remaining = remaining.replace(match.group(0), " ", 1)
    remaining = re.sub(r"\s+", " ", remaining).strip()
    return remaining, list(dict.fromkeys(selected))


def _local_plan(user_request: str) -> TaskPlan | None:
    """Handle common, low-ambiguity requests without an LLM round trip."""
    text = re.sub(r"\s+", " ", user_request.strip().casefold())
    typo_map = {
        "excek": "excel", "reent": "recent", "amny": "many", "manay": "many",
        "creaate": "create", "creat": "create", "fiel": "file", "fiels": "files",
        "priavate": "private", "prviate": "private", "downlaods": "downloads",
        "downlods": "downloads", "vidoes": "videos", "viedos": "videos",
        "phots": "photos", "phtos": "photos",
        "tow": "two", "doanlads": "downloads", "downalods": "downloads",
        "downloasd": "downloads", "notrpad": "notepad", "notepads": "notepad",
    }
    text = re.sub(
        r"\b(" + "|".join(map(re.escape, typo_map)) + r")\b",
        lambda match: typo_map[match.group(1)],
        text,
    )
    text = re.sub(r"^(?:can|could|would)\s*you(?:\s*n?take|n?take)\s+me\s+to\s+", "open ", text)
    text = re.sub(r"^(?:can|could|would)\s+you\s+(?:please\s+)?", "", text)
    text = re.sub(r"^(?:take|bring)\s+me\s+to\s+", "open ", text)
    first_word = text.split(maxsplit=1)[0] if text else ""
    command_words = ("open", "launch", "start", "close", "quit", "shut", "find", "search", "locate", "show", "list", "add", "create", "make", "delete", "remove")
    if len(first_word) >= 4:
        closest = max(command_words, key=lambda word: SequenceMatcher(None, first_word, word, autojunk=False).ratio())
        if SequenceMatcher(None, first_word, closest, autojunk=False).ratio() >= 0.78:
            text = closest + text[len(first_word):]
    text = re.sub(r"^(?:(?:can|could|would) you(?: please)?|please|i want you to|i need you to)\s+", "", text)
    text = re.sub(r"\s+please[.!?]*$", "", text).strip()

    todo_note = re.match(r"^(?:todo|to-do|task)\s*[-:]\s*(.+)$", text)
    if todo_note:
        title = todo_note.group(1).strip(" .,:;-–—")
        if title:
            return TaskPlan(
                task_type=TaskType.PRODUCTIVITY,
                actions=[PlannedAction(tool_name=ToolName.ADD_TODO, description=f"Add “{title}” to your LocalPilot todo list", arguments={"title": title[:300]})],
                reasoning_summary="Store the note as a todo item.",
            )

    # Handle several app quantities in one sentence, including compact
    # requests such as "open 3 Chrome 2 Notepads and Downloads".
    if re.match(r"^(open|launch|start)\s+", text):
        body = re.sub(r"^(open|launch|start)\s+(?:the\s+)?", "", text).strip(" .!?")
        app_aliases = {
            "google chrome": "Google Chrome", "chrome": "Google Chrome",
            "notepad": "Notepad", "brave browser": "Brave", "brave": "Brave",
            "intellij idea": "IntelliJ IDEA", "visual studio code": "Visual Studio Code",
            "vs code": "Visual Studio Code", "edge": "Microsoft Edge",
        }
        app_pattern = re.compile(
            r"(?<![a-z0-9])(?:(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+)?"
            r"(google chrome|visual studio code|intellij idea|brave browser|vs code|chrome|notepad|brave|edge)"
            r"(?:\s+(?:tabs?|windows?|instances?|times|browsers?))?(?![a-z0-9])"
        )
        number_words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                        "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
        app_matches = list(app_pattern.finditer(body))
        if len(app_matches) >= 2:
            launch_actions = []
            for match in app_matches:
                count_token = match.group(1)
                count = int(count_token) if count_token and count_token.isdigit() else number_words.get(count_token, 1)
                app_name = app_aliases[match.group(2)]
                args = {"application_name": app_name}
                if count > 1:
                    args["count"] = count
                launch_actions.append(PlannedAction(
                    tool_name=ToolName.LAUNCH_APPLICATION,
                    description=f"Open {app_name}" + (f" {count} times" if count > 1 else ""),
                    arguments=args,
                ))
            residue = app_pattern.sub(" ", body)
            residue = re.sub(r"\b(and|then|please|the|a|an)\b", " ", residue)
            residue = re.sub(r"\s+", " ", residue).strip(" .,!?:;-")
            if residue:
                remainder_plan = _local_plan(f"open {residue}")
                if remainder_plan and remainder_plan.actions:
                    launch_actions.extend(remainder_plan.actions)
                else:
                    launch_actions = []
            if launch_actions:
                return TaskPlan(
                    task_type=TaskType.DESKTOP if any(item.tool_name == ToolName.OPEN_DIRECTORY for item in launch_actions) else TaskType.APPLICATION,
                    actions=launch_actions,
                    reasoning_summary="Open each requested application and destination.",
                )
    action = None
    extra_actions = []
    task_type = TaskType.UNKNOWN

    # Split clear, independent “open X and Y” requests into separate actions.
    if re.match(r"^(open|launch|start)\s+", text) and re.search(r"\band\b|\bthen\b|,", text):
        body = re.sub(r"^(open|launch|start)\s+", "", text)
        parts = [part.strip(" .!?") for part in re.split(r"\s+and\s+|\s+then\s+|,\s*", body) if part.strip(" .!?")]
        if 2 <= len(parts) <= 5 and not re.search(r"\b(write|type|enter|search|find|after|with)\b", body):
            combined_actions = []
            for part in parts:
                part = re.sub(r"^(open|launch|start)\s+", "", part)
                part = re.sub(r"^(?:then|and)\s+", "", part)
                subplan = _local_plan(f"open {part}")
                if subplan is None or not subplan.actions:
                    combined_actions = []
                    break
                combined_actions.extend(subplan.actions)
            if combined_actions:
                return TaskPlan(
                    task_type=TaskType.DESKTOP if any(item.tool_name == ToolName.OPEN_DIRECTORY for item in combined_actions) else TaskType.APPLICATION,
                    actions=combined_actions,
                    reasoning_summary="Execute each requested open action.",
                )

    # Understand requests to list an approved root or a nested folder.
    listing_intent = bool(
        re.search(r"\b(list|show|display|view|what(?:'s| is))\b", text)
        and re.search(r"\b(items?|contents?|files?|folders?|everything)\b", text)
    ) or bool(re.search(r"\bwhat(?:'s| is)\s+(?:inside|in|on)\b", text))
    if listing_intent:
        scoped_text, locations = _extract_search_locations(text)
        query = re.sub(
            r"\b(list|show|display|view|me|what|is|are|the|all|items?|contents?|files?|folders?|everything|in|inside|within|on|under)\b",
            " ", scoped_text,
        )
        query = re.sub(r"\s+", " ", query).strip(" .,:;-'\"")
        root = _known_location(query) if query else (locations[0] if locations else None)
        if root:
            return TaskPlan(
                task_type=TaskType.DIRECTORY_LISTING,
                actions=[PlannedAction(tool_name=ToolName.LIST_DIRECTORY, description=f"Show what is in {root.replace('_', ' ')}", arguments={"folder_name": root})],
                reasoning_summary="List the selected approved folder in a readable form.",
            )
        if query:
            search_id = uuid4()
            search_arguments = {"folder_name": query}
            if locations:
                search_arguments["locations"] = locations
            return TaskPlan(
                task_type=TaskType.DIRECTORY_LISTING,
                actions=[
                    PlannedAction(action_id=search_id, tool_name=ToolName.SEARCH_DIRECTORIES, description=f"Find the folder “{query}”", arguments=search_arguments),
                    PlannedAction(tool_name=ToolName.LIST_DIRECTORY, description=f"List the contents of “{query}”", arguments={}, depends_on=[search_id], directory_listing_from=search_id),
                ],
                reasoning_summary="Find the requested folder, then list its contents.",
            )

    media_question = re.search(r"\b(how many|count|number of)\b.*\b(photos?|pictures?|images?|videos?)\b", text)
    if media_question:
        wants_photos = bool(re.search(r"\b(photos?|pictures?|images?)\b", text))
        wants_videos = bool(re.search(r"\bvideos?\b", text))
        category = "photos_and_videos" if wants_photos and wants_videos else "videos" if wants_videos else "photos"
        folder_match = re.search(r"\b(?:in|inside|within)\s+(?:the\s+)?(.+?)\s+folder\b", text)
        if folder_match and not re.search(r"\bat path\b", text):
            search_id = uuid4()
            count_id = uuid4()
            folder_name = folder_match.group(1).strip(" .,:;'")
            return TaskPlan(
                task_type=TaskType.FILE_SEARCH,
                actions=[
                    PlannedAction(action_id=search_id, tool_name=ToolName.SEARCH_DIRECTORIES, description=f"Find the {folder_name} folder", arguments={"folder_name": folder_name}),
                    PlannedAction(action_id=count_id, tool_name=ToolName.COUNT_FILES, description=f"Count {category.replace('_', ' ')} in {folder_name}", arguments={"category": category}, depends_on=[search_id], directory_listing_from=search_id),
                ],
                reasoning_summary="Find the requested folder, then count the requested media files.",
            )
        path_match = re.search(r"\bat path\s+(.+)$", text)
        arguments = {"category": category}
        if path_match:
            arguments["path"] = path_match.group(1).strip().strip('"')
        return TaskPlan(
            task_type=TaskType.FILE_SEARCH,
            actions=[PlannedAction(tool_name=ToolName.COUNT_FILES, description=f"Count {category.replace('_', ' ')} in the selected folder or approved locations", arguments=arguments)],
            reasoning_summary="Count the requested media files in approved locations.",
        )

    if re.search(r"\b(create|make|new)\b", text) and re.search(r"\b(file|document|spreadsheet|workbook|excel|word)\b", text):
        filename_match = re.search(r"\b(?:named|called|titled|with\s+name|with\s+the\s+name|name\s+it|call\s+it)\s+(.+?)(?=\s+\b(?:in|on|to|inside)\b|$)", text)
        location = "documents"
        location_match = re.search(r"\b(?:in|on|to|inside)\s+([a-z]+)\b", text)
        if location_match:
            location = _known_location(location_match.group(1)) or location
        suffix = Path(filename_match.group(1)).suffix.lower() if filename_match else ""
        if not suffix:
            suffix = ".xlsx" if re.search(r"\b(excel|spreadsheet|workbook)\b", text) else ".docx" if re.search(r"\b(word)\b", text) else ".txt"
        default_names = {".xlsx": "New Workbook.xlsx", ".docx": "New Document.docx", ".csv": "New Spreadsheet.csv", ".md": "New Document.md", ".txt": "New Text Document.txt"}
        filename = filename_match.group(1).strip(" .,!?'\"") if filename_match else default_names.get(suffix, "New Text Document.txt")
        if filename and not Path(filename).suffix:
            filename = f"{filename}{suffix}"
        return TaskPlan(
            task_type=TaskType.FILE_OPERATION,
            actions=[PlannedAction(tool_name=ToolName.CREATE_FILE, description=f"Create {filename} in {location}", arguments={"filename": filename, "location": location})],
            reasoning_summary="Create a new blank file without overwriting existing files.",
        )

    if re.search(r"\b(restore|recover)\b", text):
        if re.search(r"\b(all|everything)\b", text):
            return TaskPlan(
                task_type=TaskType.FILE_OPERATION,
                actions=[PlannedAction(tool_name=ToolName.RESTORE_FROM_RECYCLE_BIN, description="Restore eligible files from the Recycle Bin", arguments={"restore_all": True})],
                reasoning_summary="Restore Recycle Bin items whose original locations are approved LocalPilot folders.",
            )
        filename = re.sub(r"\b(restore|recover|the|file|from|recycle|bin|trash|please)\b", " ", text)
        filename = re.sub(r"\s+", " ", filename).strip(" .,:;-")
        if filename:
            return TaskPlan(
                task_type=TaskType.FILE_OPERATION,
                actions=[PlannedAction(tool_name=ToolName.RESTORE_FROM_RECYCLE_BIN, description=f"Restore {filename} from the Recycle Bin", arguments={"filename": filename})],
                reasoning_summary="Find the requested item in the Recycle Bin and restore it only to its approved original location.",
            )

    # Settings destinations accept natural aliases such as “open about in settings”.
    settings_context = any(word in text for word in ("setting", "settings", "resolution", "screen", "laptop details", "device information"))
    settings_context = settings_context or (
        re.search(r"\b(open|go to|take me to|show|view)\b", text)
        and any(alias in text for aliases in _SETTINGS_ALIASES.values() for alias in aliases)
    )
    if settings_context:
        words = re.findall(r"[a-z]+", text)
        for page, aliases in _SETTINGS_ALIASES.items():
            if page == "home" and any(alias in text for alias_set in list(_SETTINGS_ALIASES.values())[:-1] for alias in alias_set):
                continue
            direct_match = any(alias in text for alias in aliases)
            fuzzy_match = any(
                SequenceMatcher(None, word, alias.casefold(), autojunk=False).ratio() >= 0.72
                for word in words
                for alias in aliases
                if len(word) >= 4 and len(alias.split()) == 1
            )
            if direct_match or fuzzy_match:
                action = (ToolName.OPEN_SETTINGS_PAGE, {"page": page}, f"Open the {page.replace('_', ' ')} page in Windows Settings")
                task_type = TaskType.DESKTOP
                break

    if action is None and re.search(r"\b(open|launch|start)\s+(clock|alarms?|timers?)\b", text):
        action = (ToolName.OPEN_CLOCK, {}, "Open Windows Clock so you can set an alarm or timer")
        task_type = TaskType.DESKTOP

    if action is None and re.search(r"\b(add|create|make)\b", text) and re.search(r"\b(todo|to-do|task)\b", text):
        todo_match = re.search(r"\b(todo|to-do|task)\b", text)
        title = text[todo_match.end():].strip(" .,:;-–—") if todo_match else ""
        title = re.sub(r"^that\s+", "", title)
        title = re.sub(r"^(named|called|titled)\s+", "", title)
        title = re.sub(r"^(to\s+do|to)\s+", "", title)
        title = re.sub(r"\s+(todo|to-do|task)$", "", title).strip(" .,:;")
        if title:
            action = (ToolName.ADD_TODO, {"title": title[:300]}, f"Add “{title}” to your LocalPilot todo list")
            task_type = TaskType.PRODUCTIVITY
        else:
            before_todo = text[:todo_match.start()] if todo_match else ""
            title = re.sub(r"^(add|create|make)\s+(a\s+)?", "", before_todo).strip(" .,:;-–—")
            title = re.sub(r"^(named|called|titled)\s+", "", title)
            if title:
                action = (ToolName.ADD_TODO, {"title": title[:300]}, f"Add “{title}” to your LocalPilot todo list")
                task_type = TaskType.PRODUCTIVITY

    if action is None and re.search(r"\b(show|list|view|copy|print)\b.*\b(todo|to-do)s?\b|\bmy\s+todos\b", text):
        action = (ToolName.LIST_TODOS, {}, "Show your active todos")
        task_type = TaskType.PRODUCTIVITY

    if action is None and (re.match(r"^(todo|to-do|task)\s*[-:]", text) or re.search(r"[-:]\s*(todo|to-do|task)$", text)):
        title = re.sub(r"^(todo|to-do|task)\s*[-:]\s*", "", text)
        title = re.sub(r"\s*[-:]\s*(todo|to-do|task)$", "", title).strip(" .,:;-–—")
        if title:
            action = (ToolName.ADD_TODO, {"title": title[:300]}, f"Add “{title}” to your LocalPilot todo list")
            task_type = TaskType.PRODUCTIVITY

    if action is None and re.search(r"\b(delete|remove|clear)\b", text) and re.search(r"\b(all|every)\s+(my\s+)?(todos?|to-dos?|tasks?|notes?)\b", text):
        action = (ToolName.DELETE_ALL_TODOS, {}, "Delete all LocalPilot todos")
        task_type = TaskType.PRODUCTIVITY

    if action is None and re.search(r"\b(delete|remove|clear)\b", text) and re.search(r"\b(todo|to-do|task|note)\b", text):
        first = bool(re.search(r"\b(first|oldest|top)\b", text))
        if first:
            action = (ToolName.DELETE_TODO, {"first": True}, "Delete the first active todo")
        else:
            title = re.sub(r"\b(delete|remove|clear|the|my|todo|to-do|task|note|item|named|called|titled)\b", " ", text)
            title = re.sub(r"\s+", " ", title).strip(" .,:;-'")
            if title:
                action = (ToolName.DELETE_TODO, {"title": title}, f"Delete the todo “{title}”")
        if action is not None:
            task_type = TaskType.PRODUCTIVITY

    # Opening a known Windows user folder should not be sent to app discovery.
    if action is None and re.match(r"^(open|show|fetch|bring up)\s+", text):
        root_request = re.sub(r"^(open|show|fetch|bring up)\s+(the\s+)?", "", text)
        root_request = re.sub(r"\s+(folder|directory)$", "", root_request).strip(" .!? ")
        root_location = _known_location(root_request)
        if root_location:
            action = (ToolName.OPEN_DIRECTORY, {"location": root_location}, f"Open {root_location.replace('_', ' ').title()} in File Explorer")
            task_type = TaskType.DIRECTORY_LISTING

    # Showing/fetching/opening a folder means open it in Explorer.
    open_folder_intent = re.match(r"^(open|show|fetch|bring up)\s+", text) and (
        re.search(r"\b(folder|directory)\b", text)
        or re.search(r"\b(?:in|under|on)\s+(?:the\s+|my\s+)?[a-z0-9]+\b", text)
    )
    if action is None and open_folder_intent and not re.search(r"\b(at path|path)\b", text):
        query_text = re.sub(r"^(open|show|fetch|bring up)\s+(the\s+)?", "", text)
        scoped_query, locations = _extract_search_locations(query_text)
        scoped_query = re.sub(r"\b(?:in|inside|within)\s+.+?\s+folder\b", " ", scoped_query)
        query = re.sub(r"\b(the|folder|directory)\b", " ", scoped_query)
        query = re.sub(r"\s+", " ", query).strip(" .,:;-")
        root_location = _known_location(query)
        if root_location:
            action = (ToolName.OPEN_DIRECTORY, {"location": root_location}, f"Open {root_location.title()} in File Explorer")
            task_type = TaskType.DIRECTORY_LISTING
        elif query and not re.search(r"\b(settings|file|app|application)\b", query):
            search_id = uuid4()
            search_arguments = {"folder_name": query}
            if locations:
                search_arguments["locations"] = locations
            return TaskPlan(
                task_type=TaskType.DIRECTORY_LISTING,
                actions=[
                    PlannedAction(action_id=search_id, tool_name=ToolName.SEARCH_DIRECTORIES, description=f"Find the folder “{query}”", arguments=search_arguments),
                    PlannedAction(tool_name=ToolName.OPEN_DIRECTORY, description=f"Open the folder “{query}” in File Explorer", arguments={}, depends_on=[search_id], directory_listing_from=search_id),
                ],
                reasoning_summary="Find the requested folder, then open its unique match.",
            )

    if action is None and re.match(r"^open\s+(selected\s+)?(folder|directory)\s+(at\s+)?(path\s+)?", text):
        path = re.sub(r"^open\s+(selected\s+)?(folder|directory)\s+(at\s+)?(path\s+)?", "", user_request.strip(), flags=re.IGNORECASE)
        if path and re.match(r"^[A-Za-z]:[\\/]|^\\\\", path):
            action = (ToolName.OPEN_DIRECTORY, {"path": path.strip().strip('"')}, "Open the selected folder in File Explorer")
            task_type = TaskType.DIRECTORY_LISTING

    if action is None and re.match(r"^open\s+file\s+(at\s+)?(path\s+)?", text):
        path = re.sub(r"^open\s+file\s+(at\s+)?(path\s+)?", "", user_request.strip(), flags=re.IGNORECASE)
        if path:
            action = (ToolName.OPEN_FILE, {"file_path": path.strip().strip('"')}, "Open the selected file")
            task_type = TaskType.FILE_OPERATION

    if action is None and re.match(r"^delete\s+file\s+at\s+path\s+", text):
        path = re.sub(r"^delete\s+file\s+at\s+path\s+", "", user_request.strip(), flags=re.IGNORECASE).strip().strip('"')
        if path:
            action = (ToolName.DELETE_TO_RECYCLE_BIN, {"file_path": path}, "Move the selected file to the Recycle Bin")
            task_type = TaskType.FILE_OPERATION

    recent_excel_delete = re.search(r"\b(?:recent|latest|newest)\s+(\d+|one|two|three|four|five)\b.*\b(excel|workbook)s?\b", text)
    if action is None and recent_excel_delete and re.search(r"\b(delete|remove)\b", text):
        number_words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
        count_text = recent_excel_delete.group(1)
        count = int(count_text) if count_text.isdigit() else number_words[count_text]
        _, locations = _extract_search_locations(text)
        search_id = uuid4()
        search_arguments = {"filename": "xls", "extensions": [".xlsx", ".xls"], "recent_count": count}
        if locations:
            search_arguments["locations"] = locations
        delete_actions = [
            PlannedAction(
                tool_name=ToolName.DELETE_TO_RECYCLE_BIN,
                description=f"Move recent Excel file {index + 1} to the Recycle Bin after approval",
                arguments={},
                depends_on=[search_id],
                file_deletion_from=search_id,
                file_deletion_index=index,
            )
            for index in range(count)
        ]
        return TaskPlan(
            task_type=TaskType.FILE_OPERATION,
            actions=[
                PlannedAction(action_id=search_id, tool_name=ToolName.SEARCH_FILES, description=f"Find the {count} most recently modified Excel files", arguments=search_arguments),
                *delete_actions,
            ],
            reasoning_summary="Identify each recent workbook and get approval for the exact files before moving them to the Recycle Bin.",
        )

    # Resolve a deletion target first, then require approval for the exact match.
    if action is None and re.match(r"^(delete|remove)\s+", text) and re.search(r"\b(file|document|installer|image|photo|picture|spreadsheet|workbook)\b", text):
        query_text, locations = _extract_search_locations(text)
        query = re.sub(r"\b(delete|remove|the|file|document|installer|image|photo|picture|spreadsheet|workbook|please|from|my)\b", " ", query_text)
        query = re.sub(r"\s+", " ", query).strip(" .,:;-'\"")
        if query:
            search_id = uuid4()
            search_arguments = {"filename": query}
            if locations:
                search_arguments["locations"] = locations
            return TaskPlan(
                task_type=TaskType.FILE_OPERATION,
                actions=[
                    PlannedAction(action_id=search_id, tool_name=ToolName.SEARCH_FILES, description=f"Find the exact file matching “{query}”", arguments=search_arguments),
                    PlannedAction(tool_name=ToolName.DELETE_TO_RECYCLE_BIN, description=f"Move the selected “{query}” file to the Recycle Bin after approval", arguments={}, depends_on=[search_id], file_deletion_from=search_id),
                ],
                reasoning_summary="Identify the exact file before requesting approval to move it to the Recycle Bin.",
            )

    if action is None and re.match(r"^(list|show)\s+directory\s+at\s+path\s+", text):
        path = re.sub(r"^(list|show)\s+directory\s+at\s+path\s+", "", user_request.strip(), flags=re.IGNORECASE).strip().strip('"')
        if path:
            action = (ToolName.LIST_DIRECTORY, {"path": path}, "List the selected folder contents")
            task_type = TaskType.DIRECTORY_LISTING

    if action is None and re.match(r"^(close|quit|shut)\s+", text):
        all_matches = bool(re.search(r"\b(all|every|tabs?)\b", text))
        query = re.sub(r"^(close|quit|shut)\s+", "", text)
        query = re.sub(r"\b(the|all|every|open|app|application|window|windows|tabs?|files?|browsers?|in|of|them)\b", " ", query)
        count = None
        number_words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
        count_match = re.search(r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b", query)
        if count_match and ("of them" in text or re.search(r"\b(windows?|tabs?|instances?|copies|notepads?|browsers?)\b", text)):
            count = int(count_match.group(1)) if count_match.group(1).isdigit() else number_words[count_match.group(1)]
            query = query[:count_match.start()] + " " + query[count_match.end():]
        query = re.sub(r"\s+", " ", query).strip(" .,:;-'")
        if query.endswith("s") and len(query) > 4:
            query = query[:-1]
        if query:
            arguments = {"window_query": query}
            if all_matches:
                arguments["all_matches"] = True
            if count is not None:
                arguments["count"] = count
            qualifier = "all matching " if all_matches else f"{count} matching " if count else "the "
            action = (ToolName.CLOSE_WINDOW, arguments, f"Close {qualifier}{query} window(s) gracefully")
            task_type = TaskType.DESKTOP

    # Directory lookup takes precedence over generic file lookup.
    if action is None and re.search(r"\b(find|locate|search)\b", text) and re.search(r"\b(folder|directory)\b", text) and not re.search(r"\b(files?|documents?)\b", text):
        query = re.sub(r"\b(find|locate|search for|search)\b", "", text, count=1).strip()
        query = re.sub(r"\b(the\s+)?(folder|directory)\b", "", query).strip(" :")
        locations = []
        root_aliases = {
            "documents": ("documents", "document"), "downloads": ("downloads", "download"),
            "desktop": ("desktop",), "pictures": ("pictures", "my pictures"), "music": ("music",),
            "videos": ("videos",), "favorites": ("favorites",), "links": ("links",),
            "saved_games": ("saved games",), "searches": ("searches",), "3d_objects": ("3d objects",),
            "camera_roll": ("camera roll",), "saved_pictures": ("saved pictures",), "screenshots": ("screenshots",),
        }
        for root, aliases in root_aliases.items():
            for alias in aliases:
                if re.search(rf"\bin\s+{re.escape(alias)}\b", query):
                    locations.append(root)
                    query = re.sub(rf"\bin\s+{re.escape(alias)}\b", "", query).strip()
        query = re.sub(r"^(for|named|called)\s+", "", query).strip(" .")
        query, fuzzy_locations = _extract_search_locations(query)
        locations.extend(fuzzy_locations)
        known_root = _known_location(query)
        if known_root:
            action = (ToolName.OPEN_DIRECTORY, {"location": known_root}, f"Open {known_root.title()} in File Explorer")
            task_type = TaskType.DIRECTORY_LISTING
        if query:
            args = {"folder_name": query}
            if locations:
                args["locations"] = list(dict.fromkeys(locations))
            if action is None:
                action = (ToolName.SEARCH_DIRECTORIES, args, f"Find the folder “{query}”")
                task_type = TaskType.DIRECTORY_LISTING

    # A broad filename phrase can request files and folders together.
    wants_files = bool(re.search(r"\b(files?|documents?)\b", text))
    wants_directories = bool(re.search(r"\b(folders?|directories)\b", text))
    search_verb = bool(re.match(r"^(find|search|locate|show|list)\s+", text))
    if action is None and search_verb and (wants_files or wants_directories):
        scoped_text, locations = _extract_search_locations(text)
        query = re.sub(
            r"\b(find|search|locate|show|list|all|the|my|files?|documents?|folders?|directories|directory|regarding|about|related|to|that|and|or|starts?|strats?|starting|with|named|called|something|like|this|similar)\b",
            " ", scoped_text,
        )
        query = re.sub(r"\s+", " ", query).strip(" .,:;-'")
        query = re.sub(r"\bthat\b", "", query).strip()
        if query:
            if wants_files:
                file_arguments = {"filename": query}
                if locations:
                    file_arguments["locations"] = locations
                action = (ToolName.SEARCH_FILES, file_arguments, f"Find files matching “{query}”")
                if wants_directories:
                    directory_arguments = {"folder_name": query}
                    if locations:
                        directory_arguments["locations"] = locations
                    extra_actions.append((ToolName.SEARCH_DIRECTORIES, directory_arguments, f"Find folders matching “{query}”"))
                task_type = TaskType.FILE_SEARCH
            elif wants_directories:
                directory_arguments = {"folder_name": query}
                if locations:
                    directory_arguments["locations"] = locations
                action = (ToolName.SEARCH_DIRECTORIES, directory_arguments, f"Find folders matching “{query}”")
                task_type = TaskType.DIRECTORY_LISTING

    # “Locate X” commonly means a folder even when the user omits “folder”.
    if action is None and re.match(r"^locate\s+", text):
        query = re.sub(r"^locate\s+(the\s+)?", "", text).strip(" .")
        if query and not re.search(r"\b(file|app|application|program)\b", query):
            query = re.sub(r"\b(folder|directory)\b", "", query).strip(" .")
            if query:
                action = (ToolName.SEARCH_DIRECTORIES, {"folder_name": query}, f"Find the folder “{query}”")
                task_type = TaskType.DIRECTORY_LISTING

    if action is None and re.match(r"^(where is|where's|what is the path to)\s+", text) and re.search(r"\b(folder|directory)\b", text):
        query = re.sub(r"^(where is|where's|what is the path to)\s+(the\s+)?", "", text)
        query = re.sub(r"\b(folder|directory)\b", "", query).strip(" .")
        if query:
            action = (ToolName.SEARCH_DIRECTORIES, {"folder_name": query}, f"Find the path to “{query}”")
            task_type = TaskType.DIRECTORY_LISTING

    if action is None and re.search(r"\b(find|search for|locate)\b", text) and re.search(r"\bfile\b", text):
        scoped_text, locations = _extract_search_locations(text)
        query = re.sub(r"\b(find|search for|locate)\b", "", scoped_text, count=1)
        query = re.sub(r"\b(file|named|called)\b", "", query).strip(" :.")
        if query:
            arguments = {"filename": query}
            if locations:
                arguments["locations"] = locations
            action = (ToolName.SEARCH_FILES, arguments, f"Search for files matching “{query}”")
            task_type = TaskType.FILE_SEARCH

    if action is None and re.match(r"^open\s+", text) and re.search(r"\b(file|document)\b", text):
        query = re.sub(r"\b(open|the|file|document|named|called|that|starts?|starting|with)\b", " ", text)
        query = re.sub(r"\s+", " ", query).strip(" .,:;-'")
        if query:
            action = (ToolName.SEARCH_FILES, {"filename": query}, f"Find files matching “{query}”")
            task_type = TaskType.FILE_SEARCH

    if action is None and re.search(r"\b(find|locate|search for)\b", text) and re.search(r"\b(app|application|program)\b", text):
        query = re.sub(r"\b(find|locate|search for)\b|\b(app|application|program)\b", "", text).strip(" .")
        if query:
            action = (ToolName.SEARCH_APPLICATIONS, {"query": query}, f"Find the application “{query}”")
            task_type = TaskType.APPLICATION

    if action is None and re.match(r"^(open|launch|start)\s+", text) and re.search(r"\band\b|,", text):
        request_body = re.sub(r"^(open|launch|start)\s+(the\s+)?", "", text).strip(" .")
        app_names = [part.strip(" .") for part in re.split(r"\s+and\s+|,\s*", request_body) if part.strip(" .")]
        if 2 <= len(app_names) <= 5 and not re.search(r"\b(write|type|enter|search|find|then|after|with|settings|folder|file)\b", request_body):
            launch_actions = []
            for app_name in app_names:
                app_name = re.sub(r"^(the|a|an)\s+", "", app_name).strip()
                app_name = re.sub(r"\s+again$", "", app_name).strip()
                if not app_name:
                    launch_actions = []
                    break
                launch_actions.append(PlannedAction(
                    tool_name=ToolName.LAUNCH_APPLICATION,
                    description=f"Open {app_name}",
                    arguments={"application_name": app_name},
                ))
            if launch_actions:
                return TaskPlan(task_type=TaskType.APPLICATION, actions=launch_actions, reasoning_summary="Open each requested application.")

    if action is None and re.match(r"^(open|launch|start)\s+", text):
        name = re.sub(r"^(open|launch|start)\s+(the\s+)?", "", text).strip(" .")
        count = 1
        number_words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
        number_match = re.match(r"^(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b", name)
        has_count_unit = re.search(r"\b(tabs?|windows?|instances?|copies|times|browsers?)\b", name)
        if number_match and (has_count_unit or number_match.start() == 0):
            count = int(number_match.group(1)) if number_match.group(1).isdigit() else number_words[number_match.group(1)]
            name = name[:number_match.start()] + " " + name[number_match.end():]
            name = re.sub(r"\b(tabs?|windows?|instances?|copies|times|another|in|of|again|browsers?)\b", " ", name)
            name = re.sub(r"\s+", " ", name).strip(" .")
        elif re.match(r"^(another|again)\b", name):
            name = re.sub(r"^(another|again)\s+(one\s+)?", "", name).strip()
        name = re.sub(r"\s+again[!?.,]*$", "", name).strip(" .!?,-")
        if name and not any(term in name for term in ("setting", "settings", "folder", "file")):
            args = {"application_name": name}
            if count > 1:
                args["count"] = count
            action = (ToolName.LAUNCH_APPLICATION, args, f"Open {name}" + (f" {count} times" if count > 1 else ""))
            task_type = TaskType.APPLICATION

    if action is None and re.match(r"^find\s+", text) and re.search(r"\b(total|marks?)\b", text):
        scoped_text, locations = _extract_search_locations(text)
        query = re.sub(r"\b(find|all|the|file|files|document|documents|named|called)\b", " ", scoped_text)
        query = re.sub(r"\s+", " ", query).strip(" .,:;-'")
        if query:
            arguments = {"filename": query}
            if locations:
                arguments["locations"] = locations
            action = (ToolName.SEARCH_FILES, arguments, f"Find files matching “{query}”")
            task_type = TaskType.FILE_SEARCH

    if action is None:
        return None
    tool, arguments, description = action
    return TaskPlan(
        task_type=task_type,
        actions=[
            PlannedAction(tool_name=tool, description=description, arguments=arguments),
            *[PlannedAction(tool_name=extra_tool, description=extra_description, arguments=extra_arguments) for extra_tool, extra_arguments, extra_description in extra_actions],
        ],
        reasoning_summary="Matched a supported direct request locally.",
    )


class PlannerActionOutput(BaseModel):
    """
    Defines the action structure expected from the LLM.

    action_key is a temporary, human-readable reference.
    The application generates the actual UUID.

    directory_listing_from identifies the SEARCH_DIRECTORIES
    action whose result will supply a listing location.
    """

    model_config = ConfigDict(extra="forbid")

    action_key: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=64,
        pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,63}$",
    )

    tool_name: ToolName

    description: str = Field(
        min_length=1,
        max_length=500,
    )

    arguments: dict = Field(
        default_factory=dict,
    )

    # References to other actions' action_key values.
    depends_on: List[str] = Field(
        default_factory=list,
    )

    # Symbolic reference to the directory search that supplies
    # the location for this LIST_DIRECTORY action.
    directory_listing_from: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=64,
        pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,63}$",
    )

    file_deletion_from: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=64,
        pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,63}$",
    )
    file_deletion_index: Optional[int] = Field(default=None, ge=0)

    @field_validator("depends_on")
    @classmethod
    def validate_dependencies(cls, values):
        normalized = []

        for value in values:
            value = value.strip()

            if not value:
                raise ValueError(
                    "Dependency references cannot be empty."
                )

            normalized.append(value)

        if len(normalized) != len(set(normalized)):
            raise ValueError(
                "Duplicate dependency references are not allowed."
            )

        return normalized


class PlannerOutput(BaseModel):
    """
    Defines the complete structured response expected from the LLM.
    """

    model_config = ConfigDict(extra="forbid")

    task_type: TaskType

    actions: List[PlannerActionOutput] = Field(
        default_factory=list,
    )

    reasoning_summary: str = Field(
        default="",
        max_length=1000,
    )

    # Retained temporarily for backward compatibility.
    list_directory_after_search: bool = False


@lru_cache(maxsize=1)
def create_planner() -> Runnable:
    """
    Create and cache the LangChain planner pipeline.

    User request -> Prompt -> Groq -> PlannerOutput

    The chain is constructed once and reused for subsequent
    planning requests.

    Each invocation still sends a new request to the LLM.
    """

    chat_model = create_chat_model()

    structured_model = chat_model.with_structured_output(
        PlannerOutput,
        method="function_calling",
    )

    planner_chain = build_planner_prompt() | structured_model

    return planner_chain


def plan_task(user_request: str, conversation_context: Optional[str] = None) -> TaskPlan:
    """
    Generate an LLM plan and convert it into the application's
    validated TaskPlan model.

    The LLM supplies temporary action references.
    The application generates UUIDs and resolves dependencies
    and directory-listing source references.
    """

    user_request = user_request.strip()

    if not user_request:
        raise ValueError("User request cannot be empty.")

    local_plan = _local_plan(user_request)
    if local_plan is not None:
        return local_plan

    planner = create_planner()

    try:
        result = planner.invoke({
            "user_request": user_request,
            "conversation_context": (conversation_context or "")[-4000:],
        })
    except Exception:
        logger.exception("LLM task planning failed")
        raise

    if not isinstance(result, PlannerOutput):
        raise TypeError(
            "Planner returned an unexpected result. "
            "Expected a PlannerOutput."
        )

    # --------------------------------------------------------
    # STEP 1: Assign a reference to every planner action.
    # --------------------------------------------------------

    action_keys = []

    for index, action in enumerate(result.actions):

        # Backward compatibility:
        # older planner responses may not contain action_key.
        action_key = (
            action.action_key
            if action.action_key is not None
            else f"action_{index + 1}"
        )

        action_keys.append(action_key)

    if len(action_keys) != len(set(action_keys)):
        raise ValueError(
            "Planner returned duplicate action_key values."
        )

    # --------------------------------------------------------
    # STEP 2: Generate application-owned UUIDs.
    # --------------------------------------------------------

    action_id_map = {
        action_key: uuid4()
        for action_key in action_keys
    }

    # --------------------------------------------------------
    # STEP 3: Resolve dependencies and result bindings.
    # --------------------------------------------------------

    planned_actions = []

    for action_key, action in zip(
        action_keys,
        result.actions,
    ):
        resolved_dependencies = []

        for dependency_key in action.depends_on:
            if dependency_key not in action_id_map:
                raise ValueError(
                    f"Planner action '{action_key}' depends on "
                    f"unknown action reference '{dependency_key}'."
                )

            resolved_dependencies.append(
                action_id_map[dependency_key]
            )

        directory_listing_source_id = None

        if action.directory_listing_from is not None:
            source_key = action.directory_listing_from

            if source_key not in action_id_map:
                raise ValueError(
                    f"Planner action '{action_key}' references "
                    f"unknown directory search action '{source_key}'."
                )

            directory_listing_source_id = action_id_map[source_key]

        file_deletion_source_id = None
        if action.file_deletion_from is not None:
            source_key = action.file_deletion_from
            if source_key not in action_id_map:
                raise ValueError(
                    f"Planner action '{action_key}' references "
                    f"unknown file search action '{source_key}'."
                )
            file_deletion_source_id = action_id_map[source_key]

        planned_actions.append(
            PlannedAction(
                action_id=action_id_map[action_key],
                tool_name=action.tool_name,
                description=action.description,
                arguments=action.arguments,
                depends_on=resolved_dependencies,
                directory_listing_from=directory_listing_source_id,
                file_deletion_from=file_deletion_source_id,
                file_deletion_index=action.file_deletion_index,
            )
        )

    # --------------------------------------------------------
    # STEP 4: Construct and validate the final TaskPlan.
    # --------------------------------------------------------

    return TaskPlan(
        task_type=result.task_type,
        actions=planned_actions,
        reasoning_summary=result.reasoning_summary,
        list_directory_after_search=(
            result.list_directory_after_search
        ),
    )
