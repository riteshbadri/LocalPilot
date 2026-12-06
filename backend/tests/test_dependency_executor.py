
import unittest
from uuid import uuid4
from unittest.mock import patch

from app.execution.executor import execute_actions
from app.models.task import PlannedAction
from app.models.tool import (
    ToolErrorCode,
    ToolName,
    ToolResult,
)


class TestDependencyExecutor(unittest.TestCase):

    def make_action(
        self,
        tool_name=ToolName.SEARCH_FILES,
        filename="report",
        action_id=None,
        depends_on=None,
    ):
        if tool_name == ToolName.SEARCH_FILES:
            arguments = {
                "filename": filename,
            }

        elif tool_name == ToolName.SEARCH_DIRECTORIES:
            arguments = {
                "folder_name": filename,
            }

        elif tool_name == ToolName.LIST_DIRECTORY:
            arguments = {
                "folder_name": "downloads",
                "relative_path": filename,
            }

        else:
            raise ValueError(
                "Unsupported test tool."
            )

        return PlannedAction(
            action_id=action_id or uuid4(),
            tool_name=tool_name,
            description="Test action",
            arguments=arguments,
            depends_on=depends_on or [],
        )

    def make_success_result(self, action):
        return ToolResult(
            success=True,
            tool_name=action.tool_name,
            data={
                "completed": True,
            },
        )

    def make_failure_result(self, action):
        return ToolResult(
            success=False,
            tool_name=action.tool_name,
            error_code=ToolErrorCode.NOT_FOUND,
            error_message="Test action failed.",
        )

    @patch(
        "app.execution.executor._execute_actions_in_parallel"
    )
    def test_independent_actions_run_in_first_batch(
        self,
        mock_parallel,
    ):
        action_one = self.make_action(
            filename="report"
        )

        action_two = self.make_action(
            filename="invoice"
        )

        mock_parallel.side_effect = lambda batch: [
            self.make_success_result(action)
            for action in batch
        ]

        results = execute_actions([
            action_one,
            action_two,
        ])

        self.assertEqual(
            mock_parallel.call_count,
            1,
        )

        self.assertEqual(
            len(results),
            2,
        )

        self.assertTrue(
            all(result.success for result in results)
        )

        executed_batch = mock_parallel.call_args[0][0]

        self.assertEqual(
            [action.action_id for action in executed_batch],
            [
                action_one.action_id,
                action_two.action_id,
            ],
        )

    @patch(
        "app.execution.executor._execute_actions_in_parallel"
    )
    def test_dependent_action_waits_for_prerequisite(
        self,
        mock_parallel,
    ):
        prerequisite = self.make_action(
            filename="Telegram Desktop",
            tool_name=ToolName.SEARCH_DIRECTORIES,
        )

        independent = self.make_action(
            filename="totalMarks",
        )

        dependent = self.make_action(
            filename="Telegram Desktop",
            tool_name=ToolName.LIST_DIRECTORY,
            depends_on=[
                prerequisite.action_id,
            ],
        )

        execution_batches = []

        def fake_parallel(batch):

            execution_batches.append([
                action.action_id
                for action in batch
            ])

            return [
                self.make_success_result(action)
                for action in batch
            ]

        mock_parallel.side_effect = fake_parallel

        # Deliberately place the dependent action first.
        actions = [
            dependent,
            independent,
            prerequisite,
        ]

        results = execute_actions(actions)

        self.assertEqual(
            len(execution_batches),
            2,
        )

        # First batch contains independent actions.
        self.assertEqual(
            execution_batches[0],
            [
                independent.action_id,
                prerequisite.action_id,
            ],
        )

        # Second batch contains the dependent action.
        self.assertEqual(
            execution_batches[1],
            [
                dependent.action_id,
            ],
        )

        # Results preserve the original plan order.
        self.assertEqual(
            len(results),
            3,
        )

        self.assertTrue(
            all(result.success for result in results)
        )

    @patch(
        "app.execution.executor._execute_actions_in_parallel"
    )
    def test_failed_prerequisite_skips_dependent_action(
        self,
        mock_parallel,
    ):
        prerequisite = self.make_action(
            filename="Telegram Desktop",
            tool_name=ToolName.SEARCH_DIRECTORIES,
        )

        independent = self.make_action(
            filename="totalMarks",
        )

        dependent = self.make_action(
            filename="Telegram Desktop",
            tool_name=ToolName.LIST_DIRECTORY,
            depends_on=[
                prerequisite.action_id,
            ],
        )

        def fake_parallel(batch):

            results = []

            for action in batch:

                if action.action_id == prerequisite.action_id:
                    results.append(
                        self.make_failure_result(action)
                    )

                else:
                    results.append(
                        self.make_success_result(action)
                    )

            return results

        mock_parallel.side_effect = fake_parallel

        actions = [
            dependent,
            independent,
            prerequisite,
        ]

        results = execute_actions(actions)

        # The dependent action must never be submitted.
        self.assertEqual(
            mock_parallel.call_count,
            1,
        )

        # Original plan order is preserved.
        self.assertFalse(results[0].success)
        self.assertTrue(results[1].success)
        self.assertFalse(results[2].success)

        self.assertEqual(
            results[0].error_code,
            ToolErrorCode.INTERNAL_ERROR,
        )

        self.assertIn(
            "prerequisite",
            results[0].error_message.lower(),
        )

    @patch(
        "app.execution.executor._execute_actions_in_parallel"
    )
    def test_failure_propagates_through_dependency_chain(
        self,
        mock_parallel,
    ):
        action_a = self.make_action(
            filename="Telegram Desktop",
            tool_name=ToolName.SEARCH_DIRECTORIES,
        )

        action_b = self.make_action(
            filename="Telegram Desktop",
            tool_name=ToolName.LIST_DIRECTORY,
            depends_on=[
                action_a.action_id,
            ],
        )

        action_c = self.make_action(
            filename="totalMarks",
            depends_on=[
                action_b.action_id,
            ],
        )

        mock_parallel.side_effect = lambda batch: [
            self.make_failure_result(action)
            for action in batch
        ]

        results = execute_actions([
            action_a,
            action_b,
            action_c,
        ])

        # Only the first action should actually be submitted.
        self.assertEqual(
            mock_parallel.call_count,
            1,
        )

        self.assertEqual(
            len(results),
            3,
        )

        self.assertFalse(results[0].success)
        self.assertFalse(results[1].success)
        self.assertFalse(results[2].success)

        self.assertIn(
            "prerequisite",
            results[1].error_message.lower(),
        )

        self.assertIn(
            "prerequisite",
            results[2].error_message.lower(),
        )

    @patch(
        "app.execution.executor._execute_actions_in_parallel"
    )
    def test_unknown_dependency_is_rejected(
        self,
        mock_parallel,
    ):
        action = self.make_action(
            depends_on=[
                uuid4(),
            ],
        )

        with self.assertRaisesRegex(
            ValueError,
            "unknown dependency",
        ):
            execute_actions([
                action,
            ])

        mock_parallel.assert_not_called()

    @patch(
        "app.execution.executor._execute_actions_in_parallel"
    )
    def test_circular_dependencies_are_rejected(
        self,
        mock_parallel,
    ):
        action_one = self.make_action(
            filename="report"
        )

        action_two = self.make_action(
            filename="invoice"
        )

        action_one.depends_on = [
            action_two.action_id,
        ]

        action_two.depends_on = [
            action_one.action_id,
        ]

        with self.assertRaisesRegex(
            ValueError,
            "Circular",
        ):
            execute_actions([
                action_one,
                action_two,
            ])

        mock_parallel.assert_not_called()

    @patch(
        "app.execution.executor._execute_actions_in_parallel"
    )
    def test_empty_action_list_returns_empty_results(
        self,
        mock_parallel,
    ):
        results = execute_actions([])

        self.assertEqual(
            results,
            [],
        )

        mock_parallel.assert_not_called()


if __name__ == "__main__":
    unittest.main()
