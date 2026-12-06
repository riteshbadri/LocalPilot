
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from app.models.task import (
    PlannedAction,
    TaskPlan,
    TaskType,
)
from app.models.tool import ToolName
from app.planner.planner import (
    PlannerActionOutput,
    PlannerOutput,
    plan_task,
)


class FakePlanner:
    def __init__(self, output):
        self.output = output

    def invoke(self, inputs):
        return self.output


class TestDirectoryResultBindingContract(unittest.TestCase):

    def make_search_action(self):
        return PlannedAction(
            tool_name=ToolName.SEARCH_DIRECTORIES,
            description="Find Telegram Desktop",
            arguments={
                "folder_name": "Telegram Desktop",
            },
        )

    def make_bound_listing_action(self, source_id):
        return PlannedAction(
            tool_name=ToolName.LIST_DIRECTORY,
            description="List Telegram Desktop contents",
            arguments={},
            depends_on=[source_id],
            directory_listing_from=source_id,
        )

    def test_valid_directory_listing_binding(self):
        search_action = self.make_search_action()

        listing_action = self.make_bound_listing_action(
            search_action.action_id
        )

        plan = TaskPlan(
            task_type=TaskType.DIRECTORY_LISTING,
            actions=[
                search_action,
                listing_action,
            ],
        )

        self.assertEqual(len(plan.actions), 2)
        self.assertEqual(
            plan.actions[1].directory_listing_from,
            search_action.action_id,
        )

    def test_binding_is_rejected_for_non_listing_tool(self):
        search_action = self.make_search_action()

        with self.assertRaises(ValidationError):
            PlannedAction(
                tool_name=ToolName.SEARCH_FILES,
                description="Search for a file",
                arguments={
                    "filename": "totalmarks",
                },
                depends_on=[search_action.action_id],
                directory_listing_from=search_action.action_id,
            )

    def test_binding_source_must_be_a_dependency(self):
        search_action = self.make_search_action()

        with self.assertRaises(ValidationError):
            PlannedAction(
                tool_name=ToolName.LIST_DIRECTORY,
                description="List a discovered directory",
                arguments={},
                depends_on=[],
                directory_listing_from=search_action.action_id,
            )

    def test_bound_listing_cannot_supply_its_own_arguments(self):
        search_action = self.make_search_action()

        with self.assertRaises(ValidationError):
            PlannedAction(
                tool_name=ToolName.LIST_DIRECTORY,
                description="List Telegram Desktop",
                arguments={
                    "folder_name": "desktop",
                    "relative_path": "Telegram Desktop",
                },
                depends_on=[search_action.action_id],
                directory_listing_from=search_action.action_id,
            )

    def test_binding_source_must_be_directory_search(self):
        source_action = PlannedAction(
            tool_name=ToolName.SEARCH_FILES,
            description="Find a file",
            arguments={
                "filename": "totalmarks",
            },
        )

        listing_action = self.make_bound_listing_action(
            source_action.action_id
        )

        with self.assertRaises(ValidationError):
            TaskPlan(
                task_type=TaskType.DIRECTORY_LISTING,
                actions=[
                    source_action,
                    listing_action,
                ],
            )

    def test_planner_resolves_symbolic_binding_to_uuid(self):
        output = PlannerOutput(
            task_type=TaskType.DIRECTORY_LISTING,
            actions=[
                PlannerActionOutput(
                    action_key="find_telegram",
                    tool_name=ToolName.SEARCH_DIRECTORIES,
                    description="Find Telegram Desktop",
                    arguments={
                        "folder_name": "Telegram Desktop",
                    },
                ),
                PlannerActionOutput(
                    action_key="list_telegram",
                    tool_name=ToolName.LIST_DIRECTORY,
                    description="List Telegram Desktop contents",
                    arguments={},
                    depends_on=["find_telegram"],
                    directory_listing_from="find_telegram",
                ),
            ],
            reasoning_summary="Find the folder before listing it.",
        )

        with patch(
            "app.planner.planner.create_planner",
            return_value=FakePlanner(output),
        ):
            plan = plan_task("Find Telegram Desktop and list its contents")

        search_action = plan.actions[0]
        listing_action = plan.actions[1]

        self.assertEqual(
            listing_action.directory_listing_from,
            search_action.action_id,
        )

        self.assertIn(
            search_action.action_id,
            listing_action.depends_on,
        )

        self.assertEqual(listing_action.arguments, {})

    def test_planner_rejects_unknown_binding_reference(self):
        output = PlannerOutput(
            task_type=TaskType.DIRECTORY_LISTING,
            actions=[
                PlannerActionOutput(
                    action_key="list_telegram",
                    tool_name=ToolName.LIST_DIRECTORY,
                    description="List Telegram Desktop contents",
                    arguments={},
                    depends_on=[],
                    directory_listing_from="missing_search",
                ),
            ],
        )

        with patch(
            "app.planner.planner.create_planner",
            return_value=FakePlanner(output),
        ):
            with self.assertRaisesRegex(
                ValueError,
                "unknown directory search action",
            ):
                plan_task("List Telegram Desktop")

    def test_planner_rejects_binding_without_dependency(self):
        output = PlannerOutput(
            task_type=TaskType.DIRECTORY_LISTING,
            actions=[
                PlannerActionOutput(
                    action_key="find_telegram",
                    tool_name=ToolName.SEARCH_DIRECTORIES,
                    description="Find Telegram Desktop",
                    arguments={
                        "folder_name": "Telegram Desktop",
                    },
                ),
                PlannerActionOutput(
                    action_key="list_telegram",
                    tool_name=ToolName.LIST_DIRECTORY,
                    description="List Telegram Desktop contents",
                    arguments={},
                    depends_on=[],
                    directory_listing_from="find_telegram",
                ),
            ],
        )

        with patch(
            "app.planner.planner.create_planner",
            return_value=FakePlanner(output),
        ):
            with self.assertRaisesRegex(
                ValidationError,
                "must also be declared",
            ):
                plan_task("Find Telegram Desktop and list its contents")


if __name__ == "__main__":
    unittest.main()
