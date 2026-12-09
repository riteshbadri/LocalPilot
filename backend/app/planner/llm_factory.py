
from typing import Optional

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_groq import ChatGroq

from app.planner.config import LLMConfig, load_llm_config


# Keep these values centralized so they can be tuned later.
LLM_TIMEOUT_SECONDS = 30
LLM_MAX_RETRIES = 2


def create_chat_model(
    config: Optional[LLMConfig] = None,
) -> BaseChatModel:
    """
    Create and return a LangChain chat model
    based on the supplied LLM configuration.

    Includes bounded retries and an explicit request timeout.
    """

    if config is None:
        config = load_llm_config()

    if config.provider != "groq":
        raise ValueError(
            "Unsupported LLM provider: "
            f"{config.provider}. "
            "Currently supported provider: groq."
        )

    if not config.api_key:
        raise ValueError(
            "GROQ_API_KEY is missing. "
            "Please configure it in backend/.env."
        )

    chat_model = ChatGroq(
        model=config.model,
        api_key=config.api_key,
        temperature=config.temperature,
        timeout=LLM_TIMEOUT_SECONDS,
        max_retries=LLM_MAX_RETRIES,
    )

    return chat_model
