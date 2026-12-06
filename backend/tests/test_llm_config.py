
import unittest

from pydantic import ValidationError

from app.planner.config import LLMConfig, load_llm_config


class TestLLMConfig(unittest.TestCase):

    def test_default_configuration(self):
        config = load_llm_config({})

        self.assertEqual(config.provider, "groq")
        self.assertEqual(config.model, "openai/gpt-oss-120b")
        self.assertEqual(config.temperature, 0.0)
        self.assertIsNone(config.api_key)

    def test_custom_configuration(self):
        config = load_llm_config({
            "LLM_PROVIDER": "groq",
            "LLM_MODEL": "openai/gpt-oss-120b",
            "GROQ_API_KEY": "test-api-key",
            "LLM_TEMPERATURE": "0.2",
        })

        self.assertEqual(config.provider, "groq")
        self.assertEqual(config.model, "openai/gpt-oss-120b")
        self.assertEqual(config.api_key, "test-api-key")
        self.assertEqual(config.temperature, 0.2)

    def test_provider_normalization(self):
        config = LLMConfig(provider=" GROQ ")

        self.assertEqual(config.provider, "groq")

    def test_model_normalization(self):
        config = LLMConfig(model="  openai/gpt-oss-120b  ")

        self.assertEqual(config.model, "openai/gpt-oss-120b")

    def test_empty_api_key_becomes_none(self):
        config = LLMConfig(api_key="   ")

        self.assertIsNone(config.api_key)

    def test_temperature_below_zero_rejected(self):
        with self.assertRaises(ValidationError):
            LLMConfig(temperature=-0.5)

    def test_temperature_above_two_rejected(self):
        with self.assertRaises(ValidationError):
            LLMConfig(temperature=2.5)

    def test_invalid_temperature_rejected(self):
        with self.assertRaises(ValidationError):
            load_llm_config({
                "LLM_TEMPERATURE": "invalid"
            })


if __name__ == "__main__":
    unittest.main()
