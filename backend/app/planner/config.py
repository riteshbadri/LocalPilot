
import os
from pathlib import Path
from typing import Dict, Optional

from dotenv import load_dotenv
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


class LLMConfig(BaseModel):
    """
    Stores configuration required to initialize an LLM provider.
    """

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    provider: str = Field(
        default="groq",
        min_length=1,
    )

    model: str = Field(
        default="openai/gpt-oss-120b",
        min_length=1,
    )

    api_key: Optional[str] = None

    temperature: float = Field(
        default=0.0,
        ge=0.0,
        le=2.0,
    )

    @field_validator("provider")
    @classmethod
    def normalize_provider(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("model")
    @classmethod
    def normalize_model(cls, value: str) -> str:
        return value.strip()

    @field_validator("api_key")
    @classmethod
    def normalize_api_key(
        cls,
        value: Optional[str],
    ) -> Optional[str]:

        if value is None:
            return None

        value = value.strip()

        return value if value else None


def load_llm_config(
    environ: Optional[Dict[str, str]] = None,
) -> LLMConfig:
    """
    Load LLM configuration from environment variables.

    If no environment dictionary is supplied,
    load configuration from backend/.env.
    """

    if environ is None:

        backend_directory = Path(__file__).resolve().parents[2]

        env_file = backend_directory / ".env"

        load_dotenv(
            dotenv_path=env_file,
            override=False,
        )

        environ = os.environ

    return LLMConfig(
        provider=environ.get(
            "LLM_PROVIDER",
            "groq",
        ),

        model=environ.get(
            "LLM_MODEL",
            "openai/gpt-oss-120b",
        ),

        api_key=environ.get(
            "GROQ_API_KEY",
        ),

        temperature=environ.get(
            "LLM_TEMPERATURE",
            "0.0",
        ),
    )
