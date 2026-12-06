
import threading
import unittest
from unittest.mock import patch

from app.execution.executor import execute_actions
from app.models.task import PlannedAction
from app.models.tool import ToolName, ToolResult


def create_action(description: str) -> PlannedAction:
    """Create a valid independent file-search action."""

    return PlannedAction(
        tool_name=ToolName.SEARCH_FILES,
        description=description,
        arguments={
            "filename": description,
            "locations": ["documents"],
        },
    )


class TestParallelExecutor(unittest.TestCase):

    def test_independent_actions_execute_concurrently(self):
        """
        Verify that multiple actions can run at the same time.

        A threading.Barrier requires all three workers to
        reach the barrier before any can continue.
        """

        barrier = threading.Barrier(3)

        actions = [
            create_action("file_one"),
            create_action("file_two"),
            create_action("file_three"),
        ]

        def mock_execute_action(action):

            barrier.wait(timeout=5)

            return ToolResult(
                success=True,
                tool_name=ToolName.SEARCH_FILES,
                data={"filename": action.arguments["filename"]},
            )

        with patch(
            "app.execution.executor.execute_action",
            side_effect=mock_execute_action,
        ):

            results = execute_actions(actions)

        self.assertEqual(len(results), 3)

        self.assertTrue(
            all(result.success for result in results)
        )

    def test_results_preserve_original_action_order(self):
        """
        Verify that results retain the planned-action order,
        even when actions finish in a different order.
        """

        first_finished = threading.Event()

        actions = [
            create_action("slow_file"),
            create_action("fast_file"),
        ]

        def mock_execute_action(action):

            filename = action.arguments["filename"]

            if filename == "slow_file":

                # Wait until the second action finishes.
                self.assertTrue(
                    first_finished.wait(timeout=5)
                )

            else:
                # The second action finishes first.
                first_finished.set()

            return ToolResult(
                success=True,
                tool_name=ToolName.SEARCH_FILES,
                data={"filename": filename},
            )

        with patch(
            "app.execution.executor.execute_action",
            side_effect=mock_execute_action,
        ):

            results = execute_actions(actions)

        returned_names = [
            result.data["filename"]
            for result in results
        ]

        self.assertEqual(
            returned_names,
            ["slow_file", "fast_file"],
        )

    def test_one_action_failure_does_not_stop_others(self):
        """
        Verify that an unexpected exception in one worker
        becomes a failed ToolResult without stopping other workers.
        """

        actions = [
            create_action("working_file"),
            create_action("failing_file"),
            create_action("another_working_file"),
        ]

        def mock_execute_action(action):

            filename = action.arguments["filename"]

            if filename == "failing_file":
                raise RuntimeError("Simulated execution failure")

            return ToolResult(
                success=True,
                tool_name=ToolName.SEARCH_FILES,
                data={"filename": filename},
            )

        with patch(
            "app.execution.executor.execute_action",
            side_effect=mock_execute_action,
        ):

            results = execute_actions(actions)

        self.assertEqual(len(results), 3)

        self.assertTrue(results[0].success)
        self.assertFalse(results[1].success)
        self.assertTrue(results[2].success)

        self.assertEqual(
            results[1].tool_name,
            ToolName.SEARCH_FILES,
        )


if __name__ == "__main__":
    unittest.main()
