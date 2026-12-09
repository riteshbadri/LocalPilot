
import unittest
from unittest.mock import MagicMock, patch

from pydantic import ValidationError

from app.models.task import TaskPlan, TaskType
from app.planner.planner import (
    PlannerOutput,
    PlannerActionOutput,
    create_planner,
    plan_task,
)


class TestPlanner(unittest.TestCase):

    def setUp(self):
        # Prevent cached chains from leaking between tests.
        create_planner.cache_clear()

    def tearDown(self):
        create_planner.cache_clear()

    # --------------------------------------------------
    # Planner pipeline tests
    # --------------------------------------------------

    @patch("app.planner.planner.build_planner_prompt")
    @patch("app.planner.planner.create_chat_model")
    def test_create_planner_pipeline(
        self,
        mock_create_chat_model,
        mock_build_prompt,
    ):
        mock_chat_model = MagicMock()
        mock_prompt = MagicMock()
        expected_chain = MagicMock()

        mock_create_chat_model.return_value = mock_chat_model
        mock_build_prompt.return_value = mock_prompt
        mock_prompt.__or__.return_value = expected_chain

        first_result = create_planner()
        second_result = create_planner()

        # Both calls must return the same cached chain.
        self.assertIs(first_result, expected_chain)
        self.assertIs(second_result, expected_chain)

        # Model and prompt must only be constructed once.
        mock_create_chat_model.assert_called_once()
        mock_build_prompt.assert_called_once()

        mock_chat_model.with_structured_output.assert_called_once_with(
            PlannerOutput,
            method="function_calling",
        )

    @patch("app.planner.planner.build_planner_prompt")
    @patch("app.planner.planner.create_chat_model")
    def test_planner_cache_can_be_cleared(
        self,
        mock_create_chat_model,
        mock_build_prompt,
    ):
        mock_chat_model = MagicMock()
        mock_prompt = MagicMock()

        first_chain = MagicMock()
        second_chain = MagicMock()

        mock_create_chat_model.return_value = mock_chat_model
        mock_build_prompt.return_value = mock_prompt

        mock_prompt.__or__.side_effect = [
            first_chain,
            second_chain,
        ]

        first_result = create_planner()

        # Explicitly clear the cached chain.
        create_planner.cache_clear()

        second_result = create_planner()

        self.assertIs(first_result, first_chain)
        self.assertIs(second_result, second_chain)
        self.assertIsNot(first_result, second_result)

        self.assertEqual(mock_create_chat_model.call_count, 2)
        self.assertEqual(mock_build_prompt.call_count, 2)

    # --------------------------------------------------
    # Successful planning tests
    # --------------------------------------------------

    @patch("app.planner.planner.create_planner")
    def test_plan_task_returns_task_plan(self, mock_create_planner):

        expected_output = PlannerOutput(
            task_type=TaskType.FILE_SEARCH,
            reasoning_summary="Search for the requested file.",
            actions=[
                PlannerActionOutput(
                    tool_name="search_files",
                    description="Search for totalMarks.xlsx.",
                    arguments={
                        "filename": "totalMarks.xlsx",
                        "locations": ["documents"],
                    },
                )
            ],
        )

        mock_planner = MagicMock()
        mock_planner.invoke.return_value = expected_output
        mock_create_planner.return_value = mock_planner

        result = plan_task("Find totalMarks.xlsx")

        self.assertIsInstance(result, TaskPlan)
        self.assertEqual(result.task_type, TaskType.FILE_SEARCH)
        self.assertEqual(result.actions[0].tool_name, "search_files")

        self.assertEqual(
            result.actions[0].arguments["filename"],
            "totalMarks.xlsx",
        )

        self.assertIsNotNone(result.actions[0].action_id)

        mock_planner.invoke.assert_called_once_with({
            "user_request": "Find totalMarks.xlsx",
        })

    # --------------------------------------------------
    # Invalid user request tests
    # --------------------------------------------------

    @patch("app.planner.planner.create_planner")
    def test_empty_request_rejected(self, mock_create_planner):

        with self.assertRaisesRegex(
            ValueError,
            "User request cannot be empty",
        ):
            plan_task("   ")

        mock_create_planner.assert_not_called()

    # --------------------------------------------------
    # Unexpected LLM response tests
    # --------------------------------------------------

    @patch("app.planner.planner.create_planner")
    def test_unexpected_result_type_rejected(self, mock_create_planner):

        mock_planner = MagicMock()
        mock_planner.invoke.return_value = "Some unstructured text"
        mock_create_planner.return_value = mock_planner

        with self.assertRaisesRegex(
            TypeError,
            "Expected a PlannerOutput",
        ):
            plan_task("Find my report")

    # --------------------------------------------------
    # Planner-to-validation regression tests
    # --------------------------------------------------

    @patch("app.planner.planner.create_planner")
    def test_plan_task_rejects_invalid_folder(self, mock_create_planner):
        """
        Verify that invalid folder arguments from the LLM
        are rejected by the application validation layer.
        """

        invalid_output = PlannerOutput(
            task_type=TaskType.FILE_SEARCH,
            reasoning_summary="Search for a report.",
            actions=[
                PlannerActionOutput(
                    tool_name="search_files",
                    description="Search for a report.",
                    arguments={
                        "filename": "report",
                        "locations": ["system32"],
                    },
                )
            ],
        )

        mock_planner = MagicMock()
        mock_planner.invoke.return_value = invalid_output
        mock_create_planner.return_value = mock_planner

        with self.assertRaises(ValidationError):
            plan_task("Find my report")

    @patch("app.planner.planner.create_planner")
    def test_plan_task_rejects_unknown_arguments(self, mock_create_planner):
        """
        Verify that unexpected arguments from the LLM
        cannot pass through the tool contract.
        """

        invalid_output = PlannerOutput(
            task_type=TaskType.FILE_SEARCH,
            reasoning_summary="Search for a report.",
            actions=[
                PlannerActionOutput(
                    tool_name="search_files",
                    description="Search for a report.",
                    arguments={
                        "filename": "report",
                        "delete_after_search": True,
                    },
                )
            ],
        )

        mock_planner = MagicMock()
        mock_planner.invoke.return_value = invalid_output
        mock_create_planner.return_value = mock_planner

        with self.assertRaises(ValidationError):
            plan_task("Find my report")

    def test_planner_output_rejects_unsupported_tool(self):
        """
        Verify that the LLM output schema rejects
        tools that LocalPilot does not support.
        """

        with self.assertRaises(ValidationError):
            PlannerActionOutput(
                tool_name="delete_file",
                description="Delete a file.",
                arguments={
                    "file_path": "report.xlsx",
                },
            )


if __name__ == "__main__":
    unittest.main()
