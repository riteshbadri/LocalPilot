
from enum import Enum
from typing import Any, Dict, List, Optional, Type 

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ToolName(str, Enum):
    SEARCH_FILES = "search_files"
    LIST_DIRECTORY = "list_directory"
    GET_FILE_METADATA = "get_file_metadata"

class ToolErrorCode(str, Enum):
    INVALID_ARGUMENTS = "invalid_arguments"
    PERMISSION_DENIED = "permission_denied"
    NOT_FOUND = "not_found"
    FILESYSTEM_ERROR = "filesystem_error"
    INTERNAL_ERROR = "internal_error"


class FolderName(str, Enum):
    DOCUMENTS = "documents"
    DOWNLOADS = "downloads"
    DESKTOP = "desktop"
    PICTURES = "pictures"
    MUSIC = "music"
    VIDEOS = "videos"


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
            raise ValueError("Filename cannot be empty")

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


class ListDirectoryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    folder_name: FolderName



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
            raise ValueError("File path cannot be empty")

        return value



# class ToolResult(BaseModel):
#     model_config = ConfigDict(extra="forbid")

#     success: bool

#     tool_name: ToolName

#     data: Optional[Any] = None

#     error_message: Optional[str] = None


class ToolResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    success: bool

    tool_name: ToolName

    data: Optional[Any] = None

    error_code: Optional[ToolErrorCode] = None

    error_message: Optional[str] = None




# Maps each supported tool to its input validation model.
TOOL_INPUT_MODELS: Dict[ToolName, Type[BaseModel]] = {
    ToolName.SEARCH_FILES: SearchFilesInput,
    ToolName.LIST_DIRECTORY: ListDirectoryInput,
    ToolName.GET_FILE_METADATA: FileMetadataInput,
}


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
