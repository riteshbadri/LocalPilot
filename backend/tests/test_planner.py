
import unittest
from unittest.mock import MagicMock, patch

from pydantic import ValidationError

from app.models.task import TaskPlan, TaskType
from app.models.tool import ToolName
from app.planner.planner import (
    PlannerOutput,
    PlannerActionOutput,
    create_planner,
    plan_task,
    _local_plan,
)


class TestPlanner(unittest.TestCase):

    def setUp(self):
        # Prevent cached chains from leaking between tests.
        create_planner.cache_clear()

    def tearDown(self):
        create_planner.cache_clear()

    def test_common_desktop_requests_are_planned_without_llm(self):
        expectations = {
            "open udpates in settings": (ToolName.OPEN_SETTINGS_PAGE, {"page": "windows_update"}),
            "close notepad": (ToolName.CLOSE_WINDOW, {"window_query": "notepad", "all_matches": False}),
            "open telegram desktop folder": (ToolName.OPEN_DIRECTORY, {"folder_name": "telegram desktop"}),
            "where is telegram desktop folder": (ToolName.SEARCH_DIRECTORIES, {"folder_name": "telegram desktop"}),
            "find document that strats with totalmakrs": (ToolName.SEARCH_FILES, {"filename": "totalmakrs"}),
            "open virus settings": (ToolName.OPEN_SETTINGS_PAGE, {"page": "windows_security"}),
            "delete the leetcode todo": (ToolName.DELETE_TODO, {"title": "leetcode", "first": False}),
            "delete the first point in todo": (ToolName.DELETE_TODO, {"first": True}),
        }
        for request, (tool_name, arguments) in expectations.items():
            with self.subTest(request=request):
                plan = _local_plan(request)
                self.assertIsNotNone(plan)
                self.assertEqual(plan.actions[0].tool_name, tool_name)
                self.assertEqual(plan.actions[0].arguments, arguments)

    def test_broad_file_and_folder_search_plans_both_actions(self):
        plan = _local_plan("find all files and directories regarding total marks")
        self.assertEqual(len(plan.actions), 2)
        self.assertEqual(
            [action.tool_name for action in plan.actions],
            [ToolName.SEARCH_FILES, ToolName.SEARCH_DIRECTORIES],
        )
        self.assertEqual(plan.actions[0].arguments["filename"], "total marks")
        self.assertEqual(plan.actions[1].arguments["folder_name"], "total marks")

    def test_natural_todo_create_delete_and_delete_all_intents(self):
        cases = {
            "create a todo named leetcode": (ToolName.ADD_TODO, {"title": "leetcode"}),
            "add a leetcode todo": (ToolName.ADD_TODO, {"title": "leetcode"}),
            "delete leetcode todo": (ToolName.DELETE_TODO, {"title": "leetcode"}),
            "delete all todos": (ToolName.DELETE_ALL_TODOS, {}),
        }
        for request, expected in cases.items():
            with self.subTest(request=request):
                plan = _local_plan(request)
                self.assertIsNotNone(plan)
                self.assertEqual(plan.actions[0].tool_name, expected[0])
                for key, value in expected[1].items():
                    self.assertEqual(plan.actions[0].arguments[key], value)

    def test_multi_instance_launch_and_close_all_intents(self):
        for request in ("open notepad 3 tabs", "open 3 notepad tabs"):
            with self.subTest(request=request):
                action = _local_plan(request).actions[0]
                self.assertEqual(action.tool_name, ToolName.LAUNCH_APPLICATION)
                self.assertEqual(action.arguments, {"application_name": "notepad", "count": 3})
        action = _local_plan("close all chrome tabs").actions[0]
        self.assertEqual(action.tool_name, ToolName.CLOSE_WINDOW)
        self.assertEqual(action.arguments, {"window_query": "chrome", "all_matches": True})
        self.assertEqual(
            _local_plan("close the excel file").actions[0].arguments["window_query"],
            "excel",
        )

    def test_close_counts_and_natural_todo_note_shorthand(self):
        expectations = {
            "close 2 notepads": ("notepad", 2, False),
            "close all tabs in brave": ("brave", None, True),
            "ckose all chrome": ("chrome", None, True),
        }
        for request, (query, count, all_matches) in expectations.items():
            with self.subTest(request=request):
                action = _local_plan(request).actions[0]
                self.assertEqual(action.tool_name, ToolName.CLOSE_WINDOW)
                self.assertEqual(action.arguments["window_query"], query)
                self.assertEqual(action.arguments.get("count"), count)
                self.assertEqual(action.arguments["all_matches"], all_matches)
        for request in (
            "todo - natural language conversation",
            "natural language conversation - todo",
        ):
            with self.subTest(request=request):
                action = _local_plan(request).actions[0]
                self.assertEqual(action.tool_name, ToolName.ADD_TODO)
                self.assertEqual(action.arguments["title"], "natural language conversation")

    def test_contextual_natural_file_and_multi_application_requests(self):
        plan = _local_plan("Could you please open 2 tabs of Notepad?")
        self.assertEqual(plan.actions[0].arguments, {"application_name": "notepad", "count": 2})
        plan = _local_plan("open chrome and brave")
        self.assertEqual([item.arguments["application_name"] for item in plan.actions], ["chrome", "brave"])
        plan = _local_plan("how many photos are there in total")
        self.assertEqual(plan.actions[0].tool_name, ToolName.COUNT_FILES)
        self.assertEqual(plan.actions[0].arguments["category"], "photos")
        plan = _local_plan("how many photos in the Photos folder")
        self.assertEqual([item.tool_name for item in plan.actions], [ToolName.SEARCH_DIRECTORIES, ToolName.COUNT_FILES])
        self.assertEqual(plan.actions[1].directory_listing_from, plan.actions[0].action_id)
        self.assertEqual(_local_plan("create a new text document in desktop").actions[0].arguments,
                         {"filename": "New Text Document.txt", "location": "desktop"})
        self.assertEqual(_local_plan("create a new excel file").actions[0].arguments,
                         {"filename": "New Workbook.xlsx", "location": "documents"})
        self.assertEqual(_local_plan("open chrome again").actions[0].arguments,
                         {"application_name": "chrome"})

    def test_contextual_natural_file_and_multi_application_requests(self):
        plan = _local_plan("Could you please open 2 tabs of Notepad?")
        self.assertEqual(plan.actions[0].arguments, {"application_name": "notepad", "count": 2})
        plan = _local_plan("open chrome and brave")
        self.assertEqual([item.arguments["application_name"] for item in plan.actions], ["chrome", "brave"])
        plan = _local_plan("how many photos are there in total")
        self.assertEqual(plan.actions[0].tool_name, ToolName.COUNT_FILES)
        self.assertEqual(plan.actions[0].arguments["category"], "photos")
        plan = _local_plan("how many photos in the Photos folder")
        self.assertEqual([item.tool_name for item in plan.actions], [ToolName.SEARCH_DIRECTORIES, ToolName.COUNT_FILES])
        self.assertEqual(plan.actions[1].directory_listing_from, plan.actions[0].action_id)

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
            "conversation_context": "",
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
