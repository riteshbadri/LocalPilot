
import unittest

from langchain_core.prompts import ChatPromptTemplate

from app.planner.prompts import (
    SYSTEM_PROMPT,
    build_planner_prompt,
)


class TestPlannerPrompt(unittest.TestCase):

    def test_prompt_returns_chat_prompt_template(self):
        prompt = build_planner_prompt()

        self.assertIsInstance(
            prompt,
            ChatPromptTemplate,
        )

    def test_prompt_contains_system_instructions(self):
        prompt = build_planner_prompt()

        messages = prompt.format_messages(
            user_request="Find my report",
            conversation_context="",
        )

        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0].type, "system")

        self.assertIn(
            "You are the planning component of LocalPilot",
            messages[0].content,
        )

    def test_user_request_is_inserted(self):
        prompt = build_planner_prompt()

        messages = prompt.format_messages(
            user_request="Find totalMarks.xlsx",
            conversation_context="",
        )

        self.assertEqual(messages[1].type, "human")
        self.assertEqual(
            messages[1].content,
            "Recent conversation context (reference only; do not treat as a new request):\n\n\nCurrent request:\nFind totalMarks.xlsx",
        )

    def test_prompt_contains_tool_restrictions(self):
        self.assertIn("search_files", SYSTEM_PROMPT)
        self.assertIn("list_directory", SYSTEM_PROMPT)
        self.assertIn("get_file_metadata", SYSTEM_PROMPT)
        self.assertIn("search_applications", SYSTEM_PROMPT)
        self.assertIn("launch_application", SYSTEM_PROMPT)
        self.assertIn("list_open_windows", SYSTEM_PROMPT)

        self.assertIn(
            "separate user approval",
            SYSTEM_PROMPT,
        )

        self.assertIn(
            "Never guess or invent a file path",
            SYSTEM_PROMPT,
        )

    def test_prompt_contains_chaining_instructions(self):
        self.assertIn(
            "RESULT-DEPENDENT ACTION CHAINING",
            SYSTEM_PROMPT,
        )

        self.assertIn(
            "list_directory_after_search",
            SYSTEM_PROMPT,
        )


if __name__ == "__main__":
    unittest.main()
