
import unittest
from unittest.mock import MagicMock, patch

from app.models.task import TaskPlan, TaskType
from app.planner.planner import (
    PlannerOutput,
    PlannerActionOutput,
    create_planner,
    plan_task,
)


class TestPlanner(unittest.TestCase):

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

        result = create_planner()

        mock_create_chat_model.assert_called_once()
        mock_build_prompt.assert_called_once()

        mock_chat_model.with_structured_output.assert_called_once_with(
            PlannerOutput,
            method="function_calling",
        )

        self.assertIs(result, expected_chain)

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

        self.assertEqual(
            result.task_type,
            TaskType.FILE_SEARCH,
        )

        self.assertEqual(
            result.actions[0].tool_name,
            "search_files",
        )

        self.assertEqual(
            result.actions[0].arguments["filename"],
            "totalMarks.xlsx",
        )

        # Verify that the application generated a UUID.
        self.assertIsNotNone(result.actions[0].action_id)

        mock_planner.invoke.assert_called_once_with({
            "user_request": "Find totalMarks.xlsx",
        })

    @patch("app.planner.planner.create_planner")
    def test_empty_request_rejected(self, mock_create_planner):

        with self.assertRaisesRegex(
            ValueError,
            "User request cannot be empty",
        ):
            plan_task("   ")

        mock_create_planner.assert_not_called()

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


if __name__ == "__main__":
    unittest.main()
