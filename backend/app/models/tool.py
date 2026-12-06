
from enum import Enum
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any, Dict, List, Optional, Type

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


# ============================================================
# TOOL NAMES
# ============================================================

class ToolName(str, Enum):
    SEARCH_FILES = "search_files"
    SEARCH_DIRECTORIES = "search_directories"
    LIST_DIRECTORY = "list_directory"
    GET_FILE_METADATA = "get_file_metadata"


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

    @field_validator("filename")
    @classmethod
    def validate_filename(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Filename cannot be empty.")

        return value

    @field_validator("extension")
    @classmethod
    def normalize_extension(
        cls,
        value: Optional[str],
    ) -> Optional[str]:

        if value is None:
            return None

        value = value.strip().lower()

        if not value:
            return None

        if not value.startswith("."):
            value = f".{value}"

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


# ============================================================
# LIST DIRECTORY INPUT
# ============================================================

class ListDirectoryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Approved root folder.
    folder_name: FolderName

    # Optional nested path relative to the approved root.
    # Examples:
    # "Telegram Desktop"
    # "Projects/2026/Reports"
    relative_path: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=1024,
    )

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

    ToolName.SEARCH_DIRECTORIES: SearchDirectoriesInput,

    ToolName.LIST_DIRECTORY: ListDirectoryInput,

    ToolName.GET_FILE_METADATA: FileMetadataInput,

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
