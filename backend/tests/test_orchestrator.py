
import unittest
from unittest.mock import patch, Mock

from pydantic import ValidationError

from app.orchestrator import process_user_request
from app.models.task import (
    TaskPlan,
    TaskRequest,
    TaskState,
    TaskStatus,
    TaskType,
)


class TestOrchestrator(unittest.TestCase):

    def create_test_plan(self):
        return TaskPlan(
            task_type=TaskType.FILE_SEARCH,
            actions=[],
            reasoning_summary="Search for the requested file.",
        )

    @patch("app.orchestrator.execute_task")
    @patch("app.orchestrator.plan_task")
    def test_successful_request_pipeline(
        self,
        mock_plan_task,
        mock_execute_task,
    ):
        mock_plan_task.return_value = self.create_test_plan()

        def complete_task(task_state):
            task_state.status = TaskStatus.COMPLETED
            return task_state

        mock_execute_task.side_effect = complete_task

        result = process_user_request(
            "Find my totalmarks file."
        )

        mock_plan_task.assert_called_once_with(
            "Find my totalmarks file."
        )

        mock_execute_task.assert_called_once()

        self.assertIsInstance(result, TaskState)
        self.assertEqual(result.status, TaskStatus.COMPLETED)
        self.assertIsNotNone(result.plan)

        self.assertEqual(
            result.request.message,
            "Find my totalmarks file.",
        )

    @patch("app.orchestrator.execute_task")
    @patch("app.orchestrator.plan_task")
    def test_task_plan_is_attached_before_execution(
        self,
        mock_plan_task,
        mock_execute_task,
    ):
        test_plan = self.create_test_plan()
        mock_plan_task.return_value = test_plan

        def inspect_task(task_state):
            self.assertEqual(
                task_state.status,
                TaskStatus.PLANNING,
            )

            self.assertEqual(
                task_state.plan,
                test_plan,
            )

            task_state.status = TaskStatus.COMPLETED
            return task_state

        mock_execute_task.side_effect = inspect_task

        result = process_user_request(
            "Find my report."
        )

        self.assertEqual(
            result.status,
            TaskStatus.COMPLETED,
        )

    @patch("app.orchestrator.execute_task")
    @patch("app.orchestrator.plan_task")
    def test_planning_failure_returns_failed_task(
        self,
        mock_plan_task,
        mock_execute_task,
    ):
        mock_plan_task.side_effect = RuntimeError(
            "Internal API error"
        )

        result = process_user_request(
            "Find my report."
        )

        self.assertEqual(
            result.status,
            TaskStatus.FAILED,
        )

        self.assertEqual(
            result.error_message,
            "Task planning failed. Check the backend terminal for details and verify the Groq API configuration.",
        )

        self.assertIsNone(result.plan)

        mock_execute_task.assert_not_called()

    @patch("app.orchestrator.execute_task")
    @patch("app.orchestrator.plan_task")
    def test_execution_failure_returns_failed_task(
        self,
        mock_plan_task,
        mock_execute_task,
    ):
        mock_plan_task.return_value = self.create_test_plan()

        mock_execute_task.side_effect = RuntimeError(
            "Internal execution error"
        )

        result = process_user_request(
            "Find my report."
        )

        self.assertEqual(
            result.status,
            TaskStatus.FAILED,
        )

        self.assertEqual(
            result.error_message,
            "Task execution could not be completed.",
        )

        self.assertIsNotNone(result.plan)

    @patch("app.orchestrator.execute_task")
    @patch("app.orchestrator.plan_task")
    def test_empty_request_is_rejected(
        self,
        mock_plan_task,
        mock_execute_task,
    ):
        with self.assertRaises(ValidationError):
            process_user_request("")

        mock_plan_task.assert_not_called()
        mock_execute_task.assert_not_called()

    @patch("app.orchestrator.execute_task")
    @patch("app.orchestrator.plan_task")
    def test_planning_failure_does_not_expose_internal_error(
        self,
        mock_plan_task,
        mock_execute_task,
    ):
        mock_plan_task.side_effect = RuntimeError(
            "Sensitive internal details"
        )

        result = process_user_request(
            "Find my report."
        )

        self.assertNotIn(
            "Sensitive internal details",
            result.error_message,
        )


if __name__ == "__main__":
    unittest.main()
