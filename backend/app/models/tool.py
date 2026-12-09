
from enum import Enum
from datetime import datetime
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any, Dict, List, Optional, Type

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


# ============================================================
# TOOL NAMES
# ============================================================

class ToolName(str, Enum):
    SEARCH_FILES = "search_files"
    COUNT_FILES = "count_files"
    CREATE_FILE = "create_file"
    RESTORE_FROM_RECYCLE_BIN = "restore_from_recycle_bin"
    SEARCH_DIRECTORIES = "search_directories"
    OPEN_DIRECTORY = "open_directory"
    OPEN_FILE = "open_file"
    LIST_DIRECTORY = "list_directory"
    GET_FILE_METADATA = "get_file_metadata"
    SEARCH_APPLICATIONS = "search_applications"
    LAUNCH_APPLICATION = "launch_application"
    LIST_OPEN_WINDOWS = "list_open_windows"
    CLOSE_WINDOW = "close_window"
    OPEN_SETTINGS_PAGE = "open_settings_page"
    OPEN_CLOCK = "open_clock"
    DELETE_TO_RECYCLE_BIN = "delete_to_recycle_bin"
    ADD_TODO = "add_todo"
    LIST_TODOS = "list_todos"
    COMPLETE_TODO = "complete_todo"
    DELETE_TODO = "delete_todo"
    DELETE_ALL_TODOS = "delete_all_todos"
    CREATE_CALENDAR_REMINDER = "create_calendar_reminder"


class SettingsPage(str, Enum):
    HOME = "home"
    DISPLAY = "display"
    ABOUT = "about"
    WINDOWS_UPDATE = "windows_update"
    SOUND = "sound"
    NETWORK = "network"
    BLUETOOTH = "bluetooth"
    STORAGE = "storage"
    APPS = "apps"
    DEFAULT_APPS = "default_apps"
    DATE_TIME = "date_time"
    PRIVACY = "privacy"
    PERSONALIZATION = "personalization"
    ACCESSIBILITY = "accessibility"
    WINDOWS_SECURITY = "windows_security"
    MICROPHONE = "microphone"


# ============================================================
# TOOL ERROR CODES
# ============================================================

class ToolErrorCode(str, Enum):
    INVALID_ARGUMENTS = "invalid_arguments"
    PERMISSION_DENIED = "permission_denied"
    NOT_FOUND = "not_found"
    FILESYSTEM_ERROR = "filesystem_error"
    INTERNAL_ERROR = "internal_error"


# ============================================================
# APPROVED ROOT FOLDERS
# ============================================================

class FolderName(str, Enum):
    DOCUMENTS = "documents"
    DOWNLOADS = "downloads"
    DESKTOP = "desktop"
    PICTURES = "pictures"
    MUSIC = "music"
    VIDEOS = "videos"
    FAVORITES = "favorites"
    LINKS = "links"
    SAVED_GAMES = "saved_games"
    SEARCHES = "searches"
    THREE_D_OBJECTS = "3d_objects"
    CAMERA_ROLL = "camera_roll"
    SAVED_PICTURES = "saved_pictures"
    SCREENSHOTS = "screenshots"


# ============================================================
# SEARCH FILES INPUT
# ============================================================

class SearchFilesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str = Field(
        min_length=1,
        max_length=255,
    )

    locations: Optional[List[FolderName]] = Field(
        default=None,
        min_length=1,
    )

    extension: Optional[str] = Field(
        default=None,
        max_length=20,
    )
    extensions: Optional[List[str]] = Field(default=None, min_length=1, max_length=5)
    recent_count: Optional[int] = Field(default=None, ge=1, le=20)

    @field_validator("filename")
    @classmethod
    def validate_filename(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Filename cannot be empty.")

        return value

    @field_validator("extension")
    @classmethod
    def normalize_extension(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip().lower()
        if not value:
            return None
        return value if value.startswith(".") else f".{value}"

    @field_validator("extensions")
    @classmethod
    def normalize_extensions(cls, values: Optional[List[str]]) -> Optional[List[str]]:
        if values is None:
            return None
        normalized = [value.strip().lower() for value in values if value.strip()]
        normalized = [value if value.startswith(".") else f".{value}" for value in normalized]
        if not normalized:
            raise ValueError("At least one file extension is required.")
        return list(dict.fromkeys(normalized))


class CountFilesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: str = Field(default="photos", pattern=r"^(photos|videos|photos_and_videos|documents)$")
    locations: Optional[List[FolderName]] = Field(default=None, min_length=1)
    path: Optional[str] = Field(default=None, min_length=1, max_length=2048)


class CreateFileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filename: str = Field(min_length=1, max_length=180)
    location: FolderName = FolderName.DESKTOP

    @field_validator("filename")
    @classmethod
    def validate_filename(cls, value: str) -> str:
        value = value.strip()
        if not value or any(character in value for character in ('/', '\\', ':', '\x00')) or value in {".", ".."}:
            raise ValueError("Provide a file name, not a path.")
        return value


# ============================================================
# SEARCH DIRECTORIES INPUT
# ============================================================

class SearchDirectoriesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Folder name or partial folder name to search for.
    folder_name: str = Field(
        min_length=1,
        max_length=255,
    )

    # Optional approved root locations.
    # If omitted, all approved locations are searched.
    locations: Optional[List[FolderName]] = Field(
        default=None,
        min_length=1,
    )

    @field_validator("folder_name")
    @classmethod
    def validate_folder_name(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Folder name cannot be empty.")

        # This argument must be a folder name, not a path.
        if (
            "\x00" in value
            or "/" in value
            or "\\" in value
        ):
            raise ValueError(
                "Provide a folder name, not a path."
            )

        return value


class OpenDirectoryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    folder_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    locations: Optional[List[FolderName]] = Field(default=None, min_length=1)
    path: Optional[str] = Field(default=None, min_length=1, max_length=2048)
    location: Optional[FolderName] = None

    @model_validator(mode="after")
    def require_search_or_path(self):
        sources = sum(value is not None for value in (self.folder_name, self.path, self.location))
        if sources != 1:
            raise ValueError("Provide one folder name, approved path, or known folder location.")
        if self.path is not None and self.locations is not None:
            raise ValueError("Locations cannot be combined with a selected path.")
        if self.location is not None and self.locations is not None:
            raise ValueError("A known folder location cannot be combined with search locations.")
        if self.folder_name is not None:
            self.folder_name = SearchDirectoriesInput(folder_name=self.folder_name).folder_name
        return self


# ============================================================
# LIST DIRECTORY INPUT
# ============================================================

class ListDirectoryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Approved root folder.
    folder_name: Optional[FolderName] = None

    # Optional nested path relative to the approved root.
    # Examples:
    # "Telegram Desktop"
    # "Projects/2026/Reports"
    relative_path: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=1024,
    )
    path: Optional[str] = Field(default=None, min_length=1, max_length=2048)

    @model_validator(mode="after")
    def require_root_or_approved_path(self):
        if (self.folder_name is None) == (self.path is None):
            raise ValueError("Provide either a known folder or a selected approved folder path.")
        if self.path is not None and self.relative_path is not None:
            raise ValueError("A direct folder path cannot be combined with a relative path.")
        return self

    @field_validator("relative_path")
    @classmethod
    def validate_relative_path(
        cls,
        value: Optional[str],
    ) -> Optional[str]:

        if value is None:
            return None

        value = value.strip()

        if not value:
            raise ValueError(
                "Relative folder path cannot be empty."
            )

        # Reject null bytes and Windows alternate data streams.
        if "\x00" in value or ":" in value:
            raise ValueError(
                "Invalid characters in folder path."
            )

        # Parse both Windows and POSIX path formats.
        windows_path = PureWindowsPath(value)
        posix_path = PurePosixPath(value)

        # Reject absolute paths, drive paths and rooted paths.
        if (
            windows_path.is_absolute()
            or windows_path.drive
            or windows_path.root
            or posix_path.is_absolute()
        ):
            raise ValueError(
                "Only relative folder paths are allowed."
            )

        # Normalize separators for component validation.
        path_parts = value.replace("\\", "/").split("/")

        # Reject traversal and ambiguous components.
        if any(
            part in ("", ".", "..")
            for part in path_parts
        ):
            raise ValueError(
                "Invalid folder path components."
            )

        return value


# ============================================================
# FILE METADATA INPUT
# ============================================================

class FileMetadataInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_path: str = Field(
        min_length=1,
        max_length=2048,
    )

    @field_validator("file_path")
    @classmethod
    def validate_file_path(cls, value: str) -> str:

        value = value.strip()

        if not value:
            raise ValueError(
                "File path cannot be empty."
            )

        return value


class SearchApplicationsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=128)

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str) -> str:
        value = value.strip()
        if not value or any(character in value for character in ("/", "\\", ":")):
            raise ValueError("Provide an application name, not a path.")
        return value


class LaunchApplicationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    application_id: Optional[str] = Field(
        default=None,
        min_length=20,
        max_length=20,
        pattern=r"^[a-f0-9]{20}$",
    )
    application_name: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=128,
    )
    count: Optional[int] = Field(default=None, ge=1, le=10)

    @field_validator("application_name")
    @classmethod
    def validate_application_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if (
            not value
            or any(character in value for character in ("/", "\\", ":"))
            or value.casefold().endswith(".exe")
        ):
            raise ValueError("Provide an application name, not an executable path.")
        return value

    @model_validator(mode="after")
    def require_one_application_reference(self):
        if (self.application_id is None) == (self.application_name is None):
            raise ValueError("Provide one application_id or application_name.")
        return self


class ListOpenWindowsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CloseWindowInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_query: str = Field(min_length=1, max_length=160)
    all_matches: bool = False
    count: Optional[int] = Field(default=None, ge=1, le=10)

    @field_validator("window_query")
    @classmethod
    def validate_window_query(cls, value: str) -> str:
        value = value.strip()
        if not value or any(character in value for character in ("/", "\\", "\x00")):
            raise ValueError("Provide an open window name, not a path.")
        return value


class OpenSettingsPageInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: SettingsPage


class OpenClockInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DeleteToRecycleBinInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_path: str = Field(min_length=1, max_length=2048)

    @field_validator("file_path")
    @classmethod
    def validate_file_path(cls, value: str) -> str:
        value = value.strip()
        if not value or "\x00" in value:
            raise ValueError("A valid approved file path is required.")
        return value


class RestoreFromRecycleBinInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filename: Optional[str] = Field(default=None, min_length=1, max_length=255)
    restore_all: bool = False

    @model_validator(mode="after")
    def require_target_or_all(self):
        if (self.filename is None) == (not self.restore_all):
            raise ValueError("Provide a file name or explicitly request all eligible files.")
        if self.filename is not None:
            self.filename = self.filename.strip()
        return self


class OpenFileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file_path: str = Field(min_length=1, max_length=2048)

    @field_validator("file_path")
    @classmethod
    def validate_file_path(cls, value: str) -> str:
        value = value.strip()
        if not value or "\x00" in value:
            raise ValueError("A valid selected file path is required.")
        return value


class DeleteTodoInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Optional[str] = Field(default=None, min_length=1, max_length=300)
    first: bool = False

    @model_validator(mode="after")
    def require_todo_target(self):
        if self.first == (self.title is not None):
            raise ValueError("Provide a todo title or set first to true.")
        return self


class DeleteAllTodosInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AddTodoInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=300)
    due_at: Optional[datetime] = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Todo title cannot be empty.")
        return value


class ListTodosInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    include_completed: bool = False


class CompleteTodoInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=300)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Todo title cannot be empty.")
        return value


class CreateCalendarReminderInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=300)
    reminder_at: datetime
    reminder_minutes: int = Field(default=10, ge=0, le=10080)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Reminder title cannot be empty.")
        return value

    @field_validator("reminder_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Reminder time must include a timezone offset.")
        return value


# ============================================================
# TOOL RESULT
# ============================================================

class ToolResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    success: bool

    tool_name: ToolName

    data: Optional[Any] = None

    error_code: Optional[ToolErrorCode] = None

    error_message: Optional[str] = None


# ============================================================
# TOOL INPUT MODEL REGISTRY
# ============================================================

# Maps each supported tool to its input validation model.

TOOL_INPUT_MODELS: Dict[ToolName, Type[BaseModel]] = {

    ToolName.SEARCH_FILES: SearchFilesInput,

    ToolName.COUNT_FILES: CountFilesInput,

    ToolName.CREATE_FILE: CreateFileInput,

    ToolName.SEARCH_DIRECTORIES: SearchDirectoriesInput,

    ToolName.OPEN_DIRECTORY: OpenDirectoryInput,

    ToolName.OPEN_FILE: OpenFileInput,

    ToolName.LIST_DIRECTORY: ListDirectoryInput,

    ToolName.GET_FILE_METADATA: FileMetadataInput,

    ToolName.SEARCH_APPLICATIONS: SearchApplicationsInput,

    ToolName.LAUNCH_APPLICATION: LaunchApplicationInput,

    ToolName.LIST_OPEN_WINDOWS: ListOpenWindowsInput,

    ToolName.CLOSE_WINDOW: CloseWindowInput,

    ToolName.OPEN_SETTINGS_PAGE: OpenSettingsPageInput,

    ToolName.OPEN_CLOCK: OpenClockInput,

    ToolName.DELETE_TO_RECYCLE_BIN: DeleteToRecycleBinInput,

    ToolName.RESTORE_FROM_RECYCLE_BIN: RestoreFromRecycleBinInput,

    ToolName.ADD_TODO: AddTodoInput,

    ToolName.LIST_TODOS: ListTodosInput,

    ToolName.COMPLETE_TODO: CompleteTodoInput,

    ToolName.DELETE_TODO: DeleteTodoInput,

    ToolName.DELETE_ALL_TODOS: DeleteAllTodosInput,

    ToolName.CREATE_CALENDAR_REMINDER: CreateCalendarReminderInput,

}


# ============================================================
# VALIDATE TOOL INPUT
# ============================================================

def validate_tool_input(
    tool_name: ToolName,
    arguments: Dict[str, Any],
) -> BaseModel:
    """
    Validate tool arguments using the input model
    associated with the selected tool.
    """

    input_model = TOOL_INPUT_MODELS.get(tool_name)

    if input_model is None:
        raise ValueError(
            f"Unsupported tool: {tool_name}"
        )

    return input_model.model_validate(arguments)
