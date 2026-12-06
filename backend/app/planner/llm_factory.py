
from typing import Optional

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_groq import ChatGroq

from app.planner.config import LLMConfig, load_llm_config


def create_chat_model(
    config: Optional[LLMConfig] = None,
) -> BaseChatModel:
    """
    Create and return a LangChain chat model
    based on the supplied LLM configuration.

    If no configuration is supplied, load it
    from the application's environment settings.
    """

    # Step 1: Load configuration if one was not supplied.
    if config is None:
        config = load_llm_config()

    # Step 2: Check which provider was configured.
    if config.provider != "groq":
        raise ValueError(
            "Unsupported LLM provider: "
            f"{config.provider}. "
            "Currently supported provider: groq."
        )

    # Step 3: Ensure the API key is available.
    if not config.api_key:
        raise ValueError(
            "GROQ_API_KEY is missing. "
            "Please configure it in backend/.env."
        )

    # Step 4: Initialize the Groq chat model.
    chat_model = ChatGroq(
        model=config.model,
        api_key=config.api_key,
        temperature=config.temperature,
    )

    return chat_model
