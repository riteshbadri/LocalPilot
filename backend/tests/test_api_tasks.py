import unittest
from concurrent.futures import Future
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException, Response
from pydantic import ValidationError

from app.api import tasks as task_api
from app.graph.orchestration import _is_cancelled
from app.models.task import TaskStatus


class TestTaskAPI(unittest.TestCase):
    def test_submit_and_retrieve_task(self):
        def complete(run, task_id):
            run(task_id)
            future = Future()
            future.set_result(None)
            return future

        with patch("app.api.tasks.run_task_graph") as run_graph, patch.object(
            task_api._executor, "submit", side_effect=complete
        ):
            run_graph.side_effect = lambda task: self.complete_task(task)
            response = Response()
            submitted = task_api.submit_task(
                task_api.TaskSubmission(message="Find my report"),
                response,
            )

        self.assertIn(
            submitted.status,
            {TaskStatus.PENDING, TaskStatus.COMPLETED},
        )
        self.assertEqual(
            response.headers["Location"],
            f"/api/tasks/{submitted.task_id}",
        )
        stored = task_api.get_task(submitted.task_id)
        self.assertEqual(stored.status, TaskStatus.COMPLETED)
        self.assertEqual(stored.request.message, "Find my report")

    def complete_task(self, task):
        task.status = TaskStatus.COMPLETED
        return task

    def test_cancel_signals_task_and_unknown_id_is_not_found(self):
        task_id = uuid4()
        state = task_api.TaskSubmission(message="Find my report")
        from app.models.task import TaskRequest, TaskState

        task_api._tasks[task_id] = TaskState(
            task_id=task_id,
            request=TaskRequest(message=state.message),
            status=TaskStatus.RUNNING,
        )
        try:
            response = task_api.cancel_task(task_id)
            self.assertEqual(response.status, TaskStatus.CANCEL_REQUESTED)
            self.assertTrue(_is_cancelled(task_id))
        finally:
            task_api._tasks.pop(task_id, None)
            task_api._futures.pop(task_id, None)
            from app.graph.orchestration import clear_task_cancellation
            clear_task_cancellation(task_id)

        with self.assertRaises(HTTPException) as context:
            task_api.get_task(uuid4())
        self.assertEqual(context.exception.status_code, 404)

    def test_invalid_task_submission_is_rejected(self):
        with self.assertRaises(ValidationError):
            task_api.TaskSubmission(message="  ")

    def test_chat_endpoint_returns_a_model_reply_with_context(self):
        model = unittest.mock.MagicMock()
        model.invoke.return_value.content = "I’m doing well, thanks!"
        with patch("app.planner.llm_factory.create_chat_model", return_value=model):
            result = task_api.chat(task_api.ChatSubmission(
                message="How are you?",
                conversation_context="user: Hello\nassistant: Hi!",
            ))
        self.assertEqual(result["reply"], "I’m doing well, thanks!")
        prompt_messages = model.invoke.call_args.args[0]
        self.assertIn("user: Hello", prompt_messages[0].content)
        self.assertEqual(prompt_messages[1].content, "How are you?")


if __name__ == "__main__":
    unittest.main()
