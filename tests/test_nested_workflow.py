import contextlib
import importlib.util
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from agent_framework import ChatResponse, FileCheckpointStorage, Message
from agent_framework.foundry import FoundryChatClient
from azure.identity import AzureCliCredential

PATH = Path(__file__).resolve().parents[1] / "10-nested-workflow" / "main.py"
spec = importlib.util.spec_from_file_location("nested_lab", PATH)
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)


def reply(text):
    return ChatResponse(messages=[Message("assistant", [text])])


class NestedWorkflowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.storage = FileCheckpointStorage(self.directory)
        credential = AzureCliCredential()
        self.addCleanup(credential.close)
        self.client = FoundryChatClient(
            project_endpoint="https://example.services.ai.azure.com/api/projects/demo",
            model="demo", credential=credential,
        )
        self.addAsyncCleanup(self.client.close)

    async def test_three_layers_pass_real_outputs_and_persist_parent_and_child_state(self):
        workflow = lab.build_workflow(self.client, self.storage)
        prompts = []
        replies = iter([reply("Launch outline."), reply("First draft."), reply("Reviewed copy.")])

        async def respond(**kwargs):
            prompts.append("\n".join(message.text for message in kwargs["messages"]))
            return next(replies)

        with patch.object(self.client, "get_response", side_effect=respond):
            with contextlib.redirect_stdout(io.StringIO()):
                brief = "A recycled commuter bike.".ljust(500)
                result = await workflow.run(brief)
        self.assertEqual(result.get_outputs(), [
            f"BRIEF: {brief}\nANNOUNCEMENT: Reviewed copy.",
        ])
        self.assertIn("A recycled commuter bike.", prompts[0])
        self.assertIn("Launch outline.", prompts[1])
        self.assertIn("First draft.", prompts[2])
        checkpoint = await FileCheckpointStorage(self.directory).load(workflow.get_last_checkpoint_id())
        self.assertEqual(checkpoint.state["brief"], brief)
        self.assertEqual(checkpoint.state["announcement"], "Reviewed copy.")
        self.assertEqual(checkpoint.state["phase"], "complete")
        # Child workflow state is isolated, but included in the parent's native snapshot.
        content = checkpoint.state["_executor_state"]["content-workflow"]["sub_workflow_checkpoint"]
        self.assertEqual(content.state["outline"], "Launch outline.")
        writing = content.state["_executor_state"]["writing-workflow"]["sub_workflow_checkpoint"]
        self.assertEqual(writing.state["draft"], "First draft.")
        self.assertEqual(writing.state["reviewed_copy"], "Reviewed copy.")
        self.assertNotIn("draft", checkpoint.state)

    async def test_fresh_graph_resumes_after_nested_work_without_repeating_model_calls(self):
        workflow = lab.build_workflow(self.client, self.storage)
        with patch.object(self.client, "get_response", new_callable=AsyncMock, side_effect=[
            reply("Outline."), reply("Draft."), reply("Final copy."),
        ]), contextlib.redirect_stdout(io.StringIO()):
            await workflow.run("Original brief.")
        checkpoints = await self.storage.list_checkpoints(workflow_name=lab.WORKFLOW_NAME)
        boundary = next(item for item in checkpoints if "content-workflow" in item.messages)
        fresh = lab.build_workflow(self.client, FileCheckpointStorage(self.directory))
        with patch.object(self.client, "get_response", new_callable=AsyncMock) as model:
            result = await fresh.run(checkpoint_id=boundary.checkpoint_id)
        model.assert_not_awaited()
        self.assertEqual(result.get_outputs(), ["BRIEF: Original brief.\nANNOUNCEMENT: Final copy."])
        script = """
import asyncio
import runpy
import sys
from unittest.mock import Mock
from agent_framework import FileCheckpointStorage

lab = runpy.run_path(sys.argv[1])

async def main():
    workflow = lab["build_workflow"](Mock(), FileCheckpointStorage(sys.argv[2]))
    result = await workflow.run(checkpoint_id=sys.argv[3])
    print(result.get_outputs()[0])

asyncio.run(main())
"""
        process = subprocess.run(
            [sys.executable, "-c", script, str(PATH), str(self.directory), boundary.checkpoint_id],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertIn("BRIEF: Original brief.\nANNOUNCEMENT: Final copy.", process.stdout)

    async def test_invalid_briefs_fail_before_inference(self):
        for brief in ("", " ", "x" * 501):
            with self.subTest(brief=brief):
                workflow = lab.build_workflow(self.client, self.storage)
                with patch.object(self.client, "get_response", new_callable=AsyncMock) as model:
                    with self.assertRaisesRegex(ValueError, "at most 500 characters"):
                        await workflow.run(brief)
                model.assert_not_awaited()

    async def test_failed_child_propagates_error_and_saved_parent_can_retry(self):
        workflow = lab.build_workflow(self.client, self.storage)
        with patch.object(self.client, "get_response", new_callable=AsyncMock,
                          side_effect=RuntimeError("Synthetic model failure")):
            with self.assertRaises(RuntimeError) as error:
                await workflow.run("A bike.")
        self.assertIn("Synthetic model failure", str(error.exception))
        checkpoints = await self.storage.list_checkpoints(workflow_name=lab.WORKFLOW_NAME)
        boundary = next(item for item in checkpoints if "validate" in item.messages)
        fresh = lab.build_workflow(self.client, FileCheckpointStorage(self.directory))
        with patch.object(self.client, "get_response", new_callable=AsyncMock, side_effect=[
            reply("Outline."), reply("Draft."), reply("Recovered copy."),
        ]), contextlib.redirect_stdout(io.StringIO()):
            result = await fresh.run(checkpoint_id=boundary.checkpoint_id)
        self.assertEqual(result.get_outputs(), ["BRIEF: A bike.\nANNOUNCEMENT: Recovered copy."])

    def test_terminal_can_exit_before_inference(self):
        result = subprocess.run(
            [sys.executable, str(PATH)], input="/exit\n",
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("No workflow started.", result.stdout)


if __name__ == "__main__":
    unittest.main()
