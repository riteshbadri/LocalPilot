
import unittest
from unittest.mock import patch

from app.execution.action_chaining import (
    DirectoryMatchAmbiguousError,
)

from app.execution.task_runner import execute_task

from app.models.task import (
    TaskRequest,
    TaskPlan,
    TaskState,
    TaskStatus,
    TaskType,
    PlannedAction,
)

from app.models.tool import ToolName, ToolResult


class TestTaskRunner(unittest.TestCase):

    def create_task_state(self):

        plan = TaskPlan(
            task_type=TaskType.FILE_SEARCH,
            actions=[
                PlannedAction(
                    tool_name=ToolName.SEARCH_FILES,
                    description="Find resume",
                    arguments={"filename": "resume"},
                ),
                PlannedAction(
                    tool_name=ToolName.SEARCH_FILES,
                    description="Find marks",
                    arguments={"filename": "marks"},
                ),
            ],
        )

        return TaskState(
            request=TaskRequest(
                message="Find my resume and marks file"
            ),
            status=TaskStatus.PLANNING,
            plan=plan,
        )

    def create_chained_task_state(self):

        plan = TaskPlan(
            task_type=TaskType.DIRECTORY_LISTING,
            actions=[
                PlannedAction(
                    tool_name=ToolName.SEARCH_DIRECTORIES,
                    description="Find Telegram Desktop",
                    arguments={
                        "folder_name": "Telegram Desktop",
                    },
                ),
            ],
            list_directory_after_search=True,
        )

        return TaskState(
            request=TaskRequest(
                message=(
                    "Find Telegram Desktop and list its files"
                )
            ),
            status=TaskStatus.PLANNING,
            plan=plan,
        )

    @patch("app.execution.task_runner.execute_actions")
    def test_successful_task(self, mock_execute_actions):

        task = self.create_task_state()

        mock_execute_actions.return_value = [
            ToolResult(
                success=True,
                tool_name=ToolName.SEARCH_FILES,
                data=[{"name": "resume.pdf"}],
            ),
            ToolResult(
                success=True,
                tool_name=ToolName.SEARCH_FILES,
                data=[{"name": "marks.xlsx"}],
            ),
        ]

        updated_task = execute_task(task)

        self.assertEqual(
            updated_task.status,
            TaskStatus.COMPLETED,
        )

        self.assertEqual(len(updated_task.results), 2)
        self.assertIsNone(updated_task.error_message)

    @patch("app.execution.task_runner.execute_actions")
    def test_partial_failure_marks_task_failed(
        self,
        mock_execute_actions,
    ):

        task = self.create_task_state()

        mock_execute_actions.return_value = [
            ToolResult(
                success=True,
                tool_name=ToolName.SEARCH_FILES,
                data=[{"name": "resume.pdf"}],
            ),
            ToolResult(
                success=False,
                tool_name=ToolName.SEARCH_FILES,
                error_message="Folder unavailable",
            ),
        ]

        updated_task = execute_task(task)

        self.assertEqual(
            updated_task.status,
            TaskStatus.FAILED,
        )

        self.assertEqual(len(updated_task.results), 2)

        self.assertEqual(
            updated_task.error_message,
            "1 of 2 action(s) failed.",
        )

    def test_task_without_plan_is_rejected(self):

        task = TaskState(
            request=TaskRequest(
                message="Find my resume"
            )
        )

        with self.assertRaises(ValueError):
            execute_task(task)

    @patch("app.execution.task_runner.execute_actions")
    def test_completed_task_cannot_be_executed_again(
        self,
        mock_execute_actions,
    ):

        task = self.create_task_state()
        task.status = TaskStatus.COMPLETED

        with self.assertRaises(ValueError):
            execute_task(task)

        mock_execute_actions.assert_not_called()

    @patch("app.execution.task_runner.execute_actions")
    def test_empty_plan_completes_successfully(
        self,
        mock_execute_actions,
    ):

        task = self.create_task_state()
        task.plan.actions = []

        mock_execute_actions.return_value = []

        updated_task = execute_task(task)

        self.assertEqual(
            updated_task.status,
            TaskStatus.COMPLETED,
        )

        self.assertEqual(updated_task.results, [])

    @patch("app.execution.task_runner.execute_actions")
    def test_task_timestamp_is_updated(
        self,
        mock_execute_actions,
    ):

        task = self.create_task_state()
        original_timestamp = task.updated_at

        mock_execute_actions.return_value = []

        updated_task = execute_task(task)

        self.assertGreaterEqual(
            updated_task.updated_at,
            original_timestamp,
        )

    @patch("app.execution.task_runner.execute_actions")
    def test_ambiguous_directory_search_waits_for_user(
        self,
        mock_execute_actions,
    ):

        task = self.create_chained_task_state()

        search_result = ToolResult(
            success=True,
            tool_name=ToolName.SEARCH_DIRECTORIES,
            data=[
                {
                    "root_folder": "downloads",
                    "relative_path": "Telegram Desktop",
                },
                {
                    "root_folder": "documents",
                    "relative_path": "Telegram Desktop",
                },
            ],
        )

        mock_execute_actions.side_effect = (
            DirectoryMatchAmbiguousError(
                match_count=2,
                execution_results=[search_result],
            )
        )

        updated_task = execute_task(task)

        self.assertEqual(
            updated_task.status,
            TaskStatus.WAITING_FOR_USER,
        )

        self.assertEqual(
            len(updated_task.results),
            1,
        )

        self.assertEqual(
            updated_task.results[0]["tool_name"],
            ToolName.SEARCH_DIRECTORIES.value,
        )

        self.assertIn(
            "2 matching directories",
            updated_task.error_message,
        )

    @patch("app.execution.task_runner.execute_actions")
    def test_chaining_flag_is_forwarded_to_executor(
        self,
        mock_execute_actions,
    ):

        task = self.create_chained_task_state()

        mock_execute_actions.return_value = [
            ToolResult(
                success=True,
                tool_name=ToolName.SEARCH_DIRECTORIES,
                data=[],
            )
        ]

        execute_task(task)

        mock_execute_actions.assert_called_once_with(
            task.plan.actions,
            list_directory_after_search=True,
        )


if __name__ == "__main__":
    unittest.main()
