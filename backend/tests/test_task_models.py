
import unittest

from pydantic import ValidationError

from app.models.task import (
    TaskStatus,
    TaskType,
    TaskRequest,
    PlannedAction,
    TaskPlan,
    TaskState,
)


class TestTaskModels(unittest.TestCase):

    def test_task_request_creation(self):
        request = TaskRequest(
            message="Find totalMarks"
        )

        self.assertEqual(request.message, "Find totalMarks")
        self.assertIsNotNone(request.request_id)
        self.assertIsNotNone(request.submitted_at)

    def test_task_request_rejects_empty_message(self):
        with self.assertRaises(ValidationError):
            TaskRequest(message="   ")

    def test_task_request_rejects_extra_fields(self):
        with self.assertRaises(ValidationError):
            TaskRequest(
                message="Find totalMarks",
                admin=True,
            )

    def test_planned_action_creation(self):
        action = PlannedAction(
            tool_name="search_files",
            description="Search for totalMarks",
            arguments={
                "filename": "totalMarks",
                "locations": ["documents"],
            },
        )

        self.assertEqual(action.tool_name, "search_files")
        self.assertEqual(
            action.arguments["filename"],
            "totalMarks",
        )

    def test_task_plan_creation(self):
        action = PlannedAction(
            tool_name="search_files",
            description="Search Documents",
            arguments={
                "filename": "totalMarks",
            },
        )

        plan = TaskPlan(
            task_type=TaskType.FILE_SEARCH,
            actions=[action],
            reasoning_summary="Search for the requested file.",
        )

        self.assertEqual(plan.task_type, TaskType.FILE_SEARCH)
        self.assertEqual(len(plan.actions), 1)

    def test_task_plan_rejects_invalid_type(self):
        with self.assertRaises(ValidationError):
            TaskPlan(task_type="invalid_task")

    def test_task_state_creation(self):
        request = TaskRequest(
            message="Find totalMarks"
        )

        state = TaskState(
            request=request
        )

        self.assertEqual(state.status, TaskStatus.PENDING)
        self.assertEqual(state.request.message, "Find totalMarks")
        self.assertIsNone(state.plan)
        self.assertEqual(state.results, [])

    def test_task_state_with_plan(self):
        request = TaskRequest(
            message="Find totalMarks"
        )

        action = PlannedAction(
            tool_name="search_files",
            description="Search Documents",
            arguments={
                "filename": "totalMarks",
            },
        )

        plan = TaskPlan(
            task_type=TaskType.FILE_SEARCH,
            actions=[action],
        )

        state = TaskState(
            request=request,
            status=TaskStatus.PLANNING,
            plan=plan,
        )

        self.assertEqual(state.plan.task_type, TaskType.FILE_SEARCH)
        self.assertEqual(len(state.plan.actions), 1)

    def test_task_state_serialization(self):
        state = TaskState(
            request=TaskRequest(
                message="Find totalMarks"
            )
        )

        serialized = state.model_dump(mode="json")

        self.assertEqual(serialized["status"], "pending")
        self.assertEqual(
            serialized["request"]["message"],
            "Find totalMarks",
        )


if __name__ == "__main__":
    unittest.main()
