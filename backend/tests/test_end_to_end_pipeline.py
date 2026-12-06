
import unittest
from unittest.mock import Mock, patch

from app.orchestrator import process_user_request
from app.planner.planner import (
    PlannerActionOutput,
    PlannerOutput,
)
from app.models.task import (
    TaskStatus,
    TaskType,
)
from app.models.tool import (
    ToolErrorCode,
    ToolName,
    ToolResult,
)


class TestEndToEndPipeline(unittest.TestCase):

    def run_pipeline(
        self,
        planner_output,
        dispatch_side_effect,
        user_request="Run a multi-action LocalPilot request.",
    ):
        """
        Run the real orchestration, planner conversion,
        task runner, and executor.

        Only the LLM response and tool dispatch are mocked.
        """

        planner_chain = Mock()
        planner_chain.invoke.return_value = planner_output

        with patch(
            "app.planner.planner.create_planner",
            return_value=planner_chain,
        ), patch(
            "app.execution.executor.dispatch_tool",
            side_effect=dispatch_side_effect,
        ) as mock_dispatch:

            task_state = process_user_request(user_request)

        return task_state, mock_dispatch, planner_chain

    @staticmethod
    def successful_result(tool_name, data):
        return ToolResult(
            success=True,
            tool_name=tool_name,
            data=data,
        )

    @staticmethod
    def failed_result(tool_name, error_message="Not found"):
        return ToolResult(
            success=False,
            tool_name=tool_name,
            error_code=ToolErrorCode.NOT_FOUND,
            error_message=error_message,
        )

    # --------------------------------------------------------
    # TEST 1: Multiple independent actions
    # --------------------------------------------------------

    def test_multiple_independent_searches_complete_pipeline(self):

        planner_output = PlannerOutput(
            task_type=TaskType.FILE_SEARCH,
            reasoning_summary="Search for two independent files.",
            actions=[
                PlannerActionOutput(
                    action_key="first_search",
                    tool_name=ToolName.SEARCH_FILES,
                    description="Find totalmarks.",
                    arguments={
                        "filename": "totalmarks",
                    },
                ),
                PlannerActionOutput(
                    action_key="second_search",
                    tool_name=ToolName.SEARCH_FILES,
                    description="Find invoice.",
                    arguments={
                        "filename": "invoice",
                    },
                ),
            ],
        )

        def fake_dispatch(tool_name, arguments):

            filename = arguments["filename"]

            return self.successful_result(
                tool_name,
                data=[
                    {
                        "filename": filename,
                        "root_folder": "documents",
                    }
                ],
            )

        task_state, mock_dispatch, planner_chain = (
            self.run_pipeline(
                planner_output,
                fake_dispatch,
                "Find totalmarks and invoice.",
            )
        )

        # The complete task should succeed.
        self.assertEqual(
            task_state.status,
            TaskStatus.COMPLETED,
        )

        self.assertEqual(
            len(task_state.plan.actions),
            2,
        )

        # Both actions should have application-generated UUIDs.
        action_ids = [
            action.action_id
            for action in task_state.plan.actions
        ]

        self.assertEqual(
            len(action_ids),
            len(set(action_ids)),
        )

        # Neither action should depend on the other.
        for action in task_state.plan.actions:
            self.assertEqual(action.depends_on, [])

        # Both tools should have executed.
        self.assertEqual(
            mock_dispatch.call_count,
            2,
        )

        # Results must preserve the original plan order,
        # regardless of execution completion order.
        self.assertEqual(
            task_state.results[0]["data"][0]["filename"],
            "totalmarks",
        )

        self.assertEqual(
            task_state.results[1]["data"][0]["filename"],
            "invoice",
        )

        self.assertTrue(
            all(result["success"] for result in task_state.results)
        )

        planner_chain.invoke.assert_called_once()

    # --------------------------------------------------------
    # TEST 2: Directory search + result-bound listing
    #         + independent file search
    # --------------------------------------------------------

    def test_directory_search_listing_and_independent_search(self):

        planner_output = PlannerOutput(
            task_type=TaskType.DIRECTORY_LISTING,
            reasoning_summary=(
                "Discover a directory, list its contents, "
                "and independently search for a file."
            ),
            actions=[
                PlannerActionOutput(
                    action_key="file_search",
                    tool_name=ToolName.SEARCH_FILES,
                    description="Find totalmarks.",
                    arguments={
                        "filename": "totalmarks",
                    },
                ),
                PlannerActionOutput(
                    action_key="directory_search",
                    tool_name=ToolName.SEARCH_DIRECTORIES,
                    description="Find Telegram Desktop.",
                    arguments={
                        "folder_name": "Telegram Desktop",
                    },
                ),
                PlannerActionOutput(
                    action_key="directory_listing",
                    tool_name=ToolName.LIST_DIRECTORY,
                    description="List the discovered directory.",
                    arguments={},
                    depends_on=[
                        "directory_search",
                    ],
                    directory_listing_from="directory_search",
                ),
            ],
        )

        def fake_dispatch(tool_name, arguments):

            if tool_name == ToolName.SEARCH_FILES:
                return self.successful_result(
                    tool_name,
                    data=[
                        {
                            "filename": "totalmarks.xlsx",
                        }
                    ],
                )

            if tool_name == ToolName.SEARCH_DIRECTORIES:
                return self.successful_result(
                    tool_name,
                    data=[
                        {
                            "folder_name": "Telegram Desktop",
                            "root_folder": "downloads",
                            "relative_path": "Telegram Desktop",
                            "type": "directory",
                        }
                    ],
                )

            if tool_name == ToolName.LIST_DIRECTORY:
                return self.successful_result(
                    tool_name,
                    data=[
                        {
                            "filename": "telegram.exe",
                            "type": "file",
                        },
                        {
                            "filename": "settings.json",
                            "type": "file",
                        },
                    ],
                )

            raise AssertionError(
                "Unexpected tool dispatched: "
                f"{tool_name}"
            )

        task_state, mock_dispatch, _ = self.run_pipeline(
            planner_output,
            fake_dispatch,
            (
                "Find totalmarks, locate Telegram Desktop, "
                "and list its contents."
            ),
        )

        self.assertEqual(
            task_state.status,
            TaskStatus.COMPLETED,
        )

        self.assertEqual(
            len(task_state.plan.actions),
            3,
        )

        # Verify symbolic references became UUID references.
        directory_search_action = (
            task_state.plan.actions[1]
        )

        listing_action = task_state.plan.actions[2]

        self.assertEqual(
            listing_action.depends_on,
            [directory_search_action.action_id],
        )

        self.assertEqual(
            listing_action.directory_listing_from,
            directory_search_action.action_id,
        )

        # The listing action must have been generated from
        # the trusted directory search result.
        listing_calls = [
            call
            for call in mock_dispatch.call_args_list
            if call.kwargs["tool_name"] == ToolName.LIST_DIRECTORY
        ]

        self.assertEqual(len(listing_calls), 1)

        listing_arguments = listing_calls[0].kwargs["arguments"]

        self.assertEqual(
            listing_arguments["folder_name"],
            "downloads",
        )

        self.assertEqual(
            listing_arguments["relative_path"],
            "Telegram Desktop",
        )

        # Verify that the original planned action did not
        # supply a guessed path.
        self.assertEqual(
            listing_action.arguments,
            {},
        )

        self.assertEqual(
            len(task_state.results),
            3,
        )

        self.assertEqual(
            task_state.results[2]["tool_name"],
            ToolName.LIST_DIRECTORY.value,
        )

        self.assertTrue(
            all(result["success"] for result in task_state.results)
        )

        self.assertEqual(
            mock_dispatch.call_count,
            3,
        )

    # --------------------------------------------------------
    # TEST 3: One action fails, another succeeds
    # --------------------------------------------------------

    def test_independent_action_failure_preserves_other_results(self):

        planner_output = PlannerOutput(
            task_type=TaskType.FILE_SEARCH,
            reasoning_summary="Search for two files.",
            actions=[
                PlannerActionOutput(
                    action_key="successful_search",
                    tool_name=ToolName.SEARCH_FILES,
                    description="Find invoice.",
                    arguments={
                        "filename": "invoice",
                    },
                ),
                PlannerActionOutput(
                    action_key="failed_search",
                    tool_name=ToolName.SEARCH_FILES,
                    description="Find missing report.",
                    arguments={
                        "filename": "missing_report",
                    },
                ),
            ],
        )

        def fake_dispatch(tool_name, arguments):

            if arguments["filename"] == "invoice":
                return self.successful_result(
                    tool_name,
                    data=[
                        {
                            "filename": "invoice.xlsx",
                        }
                    ],
                )

            return self.failed_result(
                tool_name,
                "Requested file was not found.",
            )

        task_state, mock_dispatch, _ = self.run_pipeline(
            planner_output,
            fake_dispatch,
        )

        # One failed action makes the overall task FAILED.
        self.assertEqual(
            task_state.status,
            TaskStatus.FAILED,
        )

        self.assertEqual(
            len(task_state.results),
            2,
        )

        # The successful result must not be discarded.
        self.assertTrue(
            task_state.results[0]["success"]
        )

        self.assertEqual(
            task_state.results[0]["data"][0]["filename"],
            "invoice.xlsx",
        )

        self.assertFalse(
            task_state.results[1]["success"]
        )

        self.assertEqual(
            task_state.results[1]["error_code"],
            ToolErrorCode.NOT_FOUND.value,
        )

        self.assertEqual(
            mock_dispatch.call_count,
            2,
        )

        self.assertIsNotNone(
            task_state.error_message
        )

    # --------------------------------------------------------
    # TEST 4: Multiple directory matches
    # --------------------------------------------------------

    def test_ambiguous_directory_result_waits_for_user(self):

        planner_output = PlannerOutput(
            task_type=TaskType.DIRECTORY_LISTING,
            reasoning_summary="Find and list a matching directory.",
            actions=[
                PlannerActionOutput(
                    action_key="directory_search",
                    tool_name=ToolName.SEARCH_DIRECTORIES,
                    description="Find random_ahh.",
                    arguments={
                        "folder_name": "random_ahh",
                    },
                ),
                PlannerActionOutput(
                    action_key="directory_listing",
                    tool_name=ToolName.LIST_DIRECTORY,
                    description="List the matching directory.",
                    arguments={},
                    depends_on=[
                        "directory_search",
                    ],
                    directory_listing_from="directory_search",
                ),
            ],
        )

        def fake_dispatch(tool_name, arguments):

            if tool_name == ToolName.SEARCH_DIRECTORIES:
                return self.successful_result(
                    tool_name,
                    data=[
                        {
                            "folder_name": "random_ahh",
                            "root_folder": "downloads",
                            "relative_path": "random_ahh",
                            "type": "directory",
                        },
                        {
                            "folder_name": "random_ahh",
                            "root_folder": "documents",
                            "relative_path": "random_ahh",
                            "type": "directory",
                        },
                    ],
                )

            raise AssertionError(
                "LIST_DIRECTORY must not execute "
                "when multiple directories match."
            )

        task_state, mock_dispatch, _ = self.run_pipeline(
            planner_output,
            fake_dispatch,
        )

        self.assertEqual(
            task_state.status,
            TaskStatus.WAITING_FOR_USER,
        )

        self.assertEqual(
            len(task_state.results),
            1,
        )

        self.assertTrue(
            task_state.results[0]["success"]
        )

        self.assertEqual(
            task_state.results[0]["tool_name"],
            ToolName.SEARCH_DIRECTORIES.value,
        )

        self.assertIn(
            "2 matching directories",
            task_state.error_message,
        )

        # Only the search executes.
        self.assertEqual(
            mock_dispatch.call_count,
            1,
        )


if __name__ == "__main__":
    unittest.main()
