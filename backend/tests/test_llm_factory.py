
import unittest
from unittest.mock import patch, MagicMock

from app.planner.config import LLMConfig
from app.planner.llm_factory import create_chat_model


class TestLLMFactory(unittest.TestCase):

    def setUp(self):
        self.config = LLMConfig(
            provider="groq",
            model="openai/gpt-oss-120b",
            api_key="test-api-key",
            temperature=0.0,
        )

    @patch("app.planner.llm_factory.ChatGroq")
    def test_create_groq_chat_model(self, mock_chat_groq):
        mock_instance = MagicMock()
        mock_chat_groq.return_value = mock_instance

        result = create_chat_model(self.config)

        mock_chat_groq.assert_called_once_with(
            model="openai/gpt-oss-120b",
            api_key="test-api-key",
            temperature=0.0,
        )

        self.assertIs(result, mock_instance)

    def test_missing_api_key_rejected(self):
        config = LLMConfig(
            provider="groq",
            model="openai/gpt-oss-120b",
            api_key=None,
            temperature=0.0,
        )

        with self.assertRaisesRegex(
            ValueError,
            "GROQ_API_KEY is missing",
        ):
            create_chat_model(config)

    def test_unsupported_provider_rejected(self):
        config = LLMConfig(
            provider="openai",
            model="some-model",
            api_key="test-api-key",
        )

        with self.assertRaisesRegex(
            ValueError,
            "Unsupported LLM provider",
        ):
            create_chat_model(config)

    @patch("app.planner.llm_factory.load_llm_config")
    @patch("app.planner.llm_factory.ChatGroq")
    def test_configuration_loaded_when_not_supplied(
        self,
        mock_chat_groq,
        mock_load_config,
    ):
        mock_load_config.return_value = self.config

        create_chat_model()

        mock_load_config.assert_called_once()
        mock_chat_groq.assert_called_once()

    @patch("app.planner.llm_factory.ChatGroq")
    def test_temperature_passed_to_provider(self, mock_chat_groq):
        config = LLMConfig(
            provider="groq",
            model="openai/gpt-oss-120b",
            api_key="test-api-key",
            temperature=0.5,
        )

        create_chat_model(config)

        mock_chat_groq.assert_called_once_with(
            model="openai/gpt-oss-120b",
            api_key="test-api-key",
            temperature=0.5,
        )


if __name__ == "__main__":
    unittest.main()
