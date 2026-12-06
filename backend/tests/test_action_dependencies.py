
import unittest
from uuid import uuid4
from unittest.mock import Mock, patch

from pydantic import ValidationError

from app.models.task import (
    PlannedAction,
    TaskPlan,
    TaskType,
)
from app.models.tool import ToolName
from app.planner import planner as planner_module


class TestActionDependencies(unittest.TestCase):

    def make_action(self, tool_name, arguments, depends_on=None):
        return PlannedAction(
            tool_name=tool_name,
            description="Test action",
            arguments=arguments,
            depends_on=depends_on or [],
        )

    def make_plan(self, actions):
        return TaskPlan(
            task_type=TaskType.FILE_SEARCH,
            actions=actions,
            reasoning_summary="Testing action dependencies",
        )

    def test_independent_actions_are_valid(self):
        action_one = self.make_action(
            ToolName.SEARCH_FILES,
            {"filename": "report"},
        )

        action_two = self.make_action(
            ToolName.SEARCH_DIRECTORIES,
            {"folder_name": "random_ahh"},
        )

        plan = self.make_plan([action_one, action_two])

        self.assertEqual(len(plan.actions), 2)
        self.assertEqual(plan.actions[0].depends_on, [])
        self.assertEqual(plan.actions[1].depends_on, [])

    def test_valid_action_dependency_is_accepted(self):
        first_action = self.make_action(
            ToolName.SEARCH_DIRECTORIES,
            {"folder_name": "Telegram Desktop"},
        )

        second_action = self.make_action(
            ToolName.LIST_DIRECTORY,
            {
                "folder_name": "downloads",
                "relative_path": "Telegram Desktop",
            },
            depends_on=[first_action.action_id],
        )

        plan = self.make_plan([first_action, second_action])

        self.assertEqual(
            plan.actions[1].depends_on,
            [first_action.action_id],
        )

    def test_unknown_dependency_is_rejected(self):
        unknown_id = uuid4()

        action = self.make_action(
            ToolName.SEARCH_FILES,
            {"filename": "report"},
            depends_on=[unknown_id],
        )

        with self.assertRaises(ValidationError):
            self.make_plan([action])

    def test_self_dependency_is_rejected(self):
        action = self.make_action(
            ToolName.SEARCH_FILES,
            {"filename": "report"},
        )

        action.depends_on = [action.action_id]

        with self.assertRaises(ValidationError):
            self.make_plan([action])

    def test_duplicate_action_ids_are_rejected(self):
        shared_id = uuid4()

        action_one = PlannedAction(
            action_id=shared_id,
            tool_name=ToolName.SEARCH_FILES,
            description="First action",
            arguments={"filename": "report"},
        )

        action_two = PlannedAction(
            action_id=shared_id,
            tool_name=ToolName.SEARCH_FILES,
            description="Second action",
            arguments={"filename": "invoice"},
        )

        with self.assertRaises(ValidationError):
            self.make_plan([action_one, action_two])

    def test_duplicate_dependencies_are_rejected(self):
        first_action = self.make_action(
            ToolName.SEARCH_DIRECTORIES,
            {"folder_name": "Telegram Desktop"},
        )

        second_action = self.make_action(
            ToolName.LIST_DIRECTORY,
            {
                "folder_name": "downloads",
                "relative_path": "Telegram Desktop",
            },
            depends_on=[
                first_action.action_id,
                first_action.action_id,
            ],
        )

        with self.assertRaises(ValidationError):
            self.make_plan([first_action, second_action])

    def test_circular_dependencies_are_rejected(self):
        action_one = self.make_action(
            ToolName.SEARCH_FILES,
            {"filename": "report"},
        )

        action_two = self.make_action(
            ToolName.SEARCH_FILES,
            {"filename": "invoice"},
            depends_on=[action_one.action_id],
        )

        action_one.depends_on = [action_two.action_id]

        with self.assertRaises(ValidationError):
            self.make_plan([action_one, action_two])

    @patch("app.planner.planner.create_planner")
    def test_planner_converts_action_keys_to_uuids(self, mock_create_planner):
        planner_output = planner_module.PlannerOutput(
            task_type=TaskType.DIRECTORY_LISTING,
            reasoning_summary="Find a folder and then list it",
            actions=[
                {
                    "action_key": "find_folder",
                    "tool_name": ToolName.SEARCH_DIRECTORIES,
                    "description": "Find Telegram Desktop",
                    "arguments": {"folder_name": "Telegram Desktop"},
                    "depends_on": [],
                },
                {
                    "action_key": "list_folder",
                    "tool_name": ToolName.LIST_DIRECTORY,
                    "description": "List the discovered folder",
                    "arguments": {
                        "folder_name": "downloads",
                        "relative_path": "Telegram Desktop",
                    },
                    "depends_on": ["find_folder"],
                },
            ],
        )

        mock_planner = Mock()
        mock_planner.invoke.return_value = planner_output
        mock_create_planner.return_value = mock_planner

        plan = planner_module.plan_task(
            "Find Telegram Desktop and list its contents"
        )

        self.assertEqual(len(plan.actions), 2)

        first_action = plan.actions[0]
        second_action = plan.actions[1]

        self.assertEqual(
            second_action.depends_on,
            [first_action.action_id],
        )

    @patch("app.planner.planner.create_planner")
    def test_planner_rejects_unknown_action_reference(
        self,
        mock_create_planner,
    ):
        planner_output = planner_module.PlannerOutput(
            task_type=TaskType.FILE_SEARCH,
            reasoning_summary="Test unknown dependency",
            actions=[
                {
                    "action_key": "find_file",
                    "tool_name": ToolName.SEARCH_FILES,
                    "description": "Find a report",
                    "arguments": {"filename": "report"},
                    "depends_on": ["nonexistent_action"],
                },
            ],
        )

        mock_planner = Mock()
        mock_planner.invoke.return_value = planner_output
        mock_create_planner.return_value = mock_planner

        with self.assertRaises(ValueError):
            planner_module.plan_task("Find a report")


if __name__ == "__main__":
    unittest.main()
