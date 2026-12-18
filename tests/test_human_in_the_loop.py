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

PATH = Path(__file__).resolve().parents[1] / "11-human-in-the-loop" / "main.py"
spec = importlib.util.spec_from_file_location("human_lab", PATH)
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)


class HumanApprovalTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.storage = FileCheckpointStorage(self.directory / "checkpoints")
        self.outbox = self.directory / "outbox" / "approved.txt"
        credential = AzureCliCredential()
        self.addCleanup(credential.close)
        self.client = FoundryChatClient(
            project_endpoint="https://example.services.ai.azure.com/api/projects/demo",
            model="demo", credential=credential,
        )
        self.addAsyncCleanup(self.client.close)
        self.workflow = lab.build_workflow(self.client, self.storage, self.outbox)

    async def start(self):
        self.workflow = lab.build_workflow(self.client, self.storage, self.outbox)
        response = ChatResponse(messages=[Message("assistant", ["Exact draft for human review."])])
        with patch.object(self.client, "get_response", new_callable=AsyncMock, return_value=response):
            return await self.workflow.run("A fictional bike launch.")

    async def test_pause_persists_request_and_fresh_graph_publishes_only_exact_approved_draft(self):
        result = await self.start()
        self.assertEqual(result.get_outputs(), [])
        self.assertFalse(self.outbox.exists())
        request = result.get_request_info_events()[0]
        checkpoint_id = self.workflow.get_last_checkpoint_id()
        fresh_storage = FileCheckpointStorage(self.directory / "checkpoints")
        checkpoint = await fresh_storage.load(checkpoint_id)
        self.assertIn(request.request_id, checkpoint.pending_request_info_events)
        fresh = lab.build_workflow(self.client, fresh_storage, self.outbox)
        with patch.object(self.client, "get_response", new_callable=AsyncMock) as model:
            restored = await fresh.run(checkpoint_id=checkpoint_id)
            pending = restored.get_request_info_events()
            self.assertEqual([(item.request_id, item.data) for item in pending],
                             [(request.request_id, "Exact draft for human review.")])
            self.assertFalse(self.outbox.exists())
            finished = await fresh.run(responses={pending[0].request_id: True})
        model.assert_not_awaited()
        self.assertEqual(self.outbox.read_text(encoding="utf-8"), "Exact draft for human review.")
        self.assertIn("Nothing was sent.", finished.get_outputs()[0])
        final = await fresh_storage.load(fresh.get_last_checkpoint_id())
        self.assertEqual(final.pending_request_info_events, {})

    async def test_separate_process_can_restore_review_and_take_terminal_approval(self):
        await self.start()
        script = """
import asyncio
import importlib.util
import sys
from pathlib import Path
from unittest.mock import Mock
from agent_framework import FileCheckpointStorage

spec = importlib.util.spec_from_file_location("human_lab", sys.argv[1])
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)

async def main():
    storage = FileCheckpointStorage(sys.argv[2])
    workflow = lab.build_workflow(Mock(), storage, Path(sys.argv[3]))
    result = await workflow.run(checkpoint_id=sys.argv[4])
    await lab.review_pending(workflow, result)

asyncio.run(main())
"""
        process = subprocess.run(
            [sys.executable, "-c", script, str(PATH), str(self.storage.storage_path),
             str(self.outbox), self.workflow.get_last_checkpoint_id()],
            input="approve\n", capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertIn("Exact draft for human review.", process.stdout)
        self.assertIn("saved locally", process.stdout)
        self.assertEqual(self.outbox.read_text(encoding="utf-8"), "Exact draft for human review.")

    async def test_rejection_does_not_create_or_overwrite_file(self):
        for existing in (False, True):
            with self.subTest(existing=existing):
                if existing:
                    self.outbox.parent.mkdir(parents=True, exist_ok=True)
                    self.outbox.write_text("Previously approved.", encoding="utf-8")
                workflow = lab.build_workflow(self.client, self.storage, self.outbox)
                response = ChatResponse(messages=[Message("assistant", ["Unapproved new draft."])])
                with patch.object(self.client, "get_response", new_callable=AsyncMock, return_value=response):
                    result = await workflow.run("A bike.")
                request = result.get_request_info_events()[0]
                result = await workflow.run(responses={request.request_id: False})
                self.assertIn("Rejected by the human.", result.get_outputs()[0])
                if existing:
                    self.assertEqual(self.outbox.read_text(encoding="utf-8"), "Previously approved.")
                else:
                    self.assertFalse(self.outbox.exists())

    async def test_invalid_terminal_answers_never_approve_and_pause_keeps_pending_request(self):
        result = await self.start()
        output = io.StringIO()
        with patch("builtins.input", side_effect=["yes", "", "APPROVE IT", "pause"]):
            with contextlib.redirect_stdout(output):
                await lab.review_pending(self.workflow, result)
        self.assertEqual(output.getvalue().count("Enter approve, reject or pause."), 3)
        self.assertIn("Paused without publishing.", output.getvalue())
        self.assertFalse(self.outbox.exists())
        checkpoint = await self.storage.load(self.workflow.get_last_checkpoint_id())
        self.assertEqual(len(checkpoint.pending_request_info_events), 1)

    async def test_end_of_input_or_interrupt_leaves_review_pending(self):
        for error in (EOFError, KeyboardInterrupt):
            with self.subTest(error=error):
                result = await self.start()
                with patch("builtins.input", side_effect=error), contextlib.redirect_stdout(io.StringIO()):
                    await lab.review_pending(self.workflow, result)
                self.assertFalse(self.outbox.exists())
                checkpoint = await self.storage.load(self.workflow.get_last_checkpoint_id())
                self.assertEqual(len(checkpoint.pending_request_info_events), 1)

    async def test_terminal_approve_and_reject_use_native_response_handler(self):
        for decision in ("reject", "approve"):
            with self.subTest(decision=decision):
                result = await self.start()
                output = io.StringIO()
                with patch("builtins.input", return_value=decision), contextlib.redirect_stdout(output):
                    await lab.review_pending(self.workflow, result)
                self.assertEqual(self.outbox.exists(), decision == "approve")
                self.assertIn("saved locally" if decision == "approve" else "Rejected", output.getvalue())

    async def test_empty_model_draft_never_requests_approval_or_writes(self):
        response = ChatResponse(messages=[Message("assistant", [""])])
        with patch.object(self.client, "get_response", new_callable=AsyncMock, return_value=response):
            with self.assertRaises(RuntimeError) as error:
                await self.workflow.run("A bike.")
        self.assertIn("Writer returned no draft.", str(error.exception))
        self.assertFalse(self.outbox.exists())

    def test_terminal_can_exit_before_inference(self):
        result = subprocess.run(
            [sys.executable, str(PATH)], input="/exit\n",
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("No workflow started.", result.stdout)


if __name__ == "__main__":
    unittest.main()
