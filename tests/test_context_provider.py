import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from agent_framework import Agent, ChatResponse, InMemoryHistoryProvider, Message
from agent_framework.foundry import FoundryChatClient
from azure.identity import AzureCliCredential

PATH = Path(__file__).resolve().parents[1] / "07-context-provider" / "main.py"
spec = importlib.util.spec_from_file_location("context_lab", PATH)
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)


class ContextProviderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "brief.txt"
        credential = AzureCliCredential()
        self.addCleanup(credential.close)
        self.client = FoundryChatClient(
            project_endpoint="https://example.services.ai.azure.com/api/projects/demo",
            model="demo", credential=credential,
        )
        self.addAsyncCleanup(self.client.close)
        self.agent = Agent(
            client=self.client,
            context_providers=[InMemoryHistoryProvider(), lab.LaunchBriefProvider(self.path)],
            default_options={"store": False},
        )

    async def test_refreshes_brief_without_accumulating_snapshots_and_preserves_chat(self):
        reply = ChatResponse(messages=[Message("assistant", ["Happy to help."])])
        with patch.object(self.client, "get_response", new_callable=AsyncMock, return_value=reply) as respond:
            with contextlib.redirect_stdout(io.StringIO()):
                async with self.agent:
                    session = self.agent.create_session()
                    self.path.write_text("Budget: GBP 1200", encoding="utf-8")
                    await self.agent.run("Suggest a theme.", session=session)
                    first = [message.text for message in respond.call_args.kwargs["messages"]]
                    self.path.write_text("Budget: GBP 2400", encoding="utf-8")
                    await self.agent.run("What is the budget now?", session=session)
                    second = [message.text for message in respond.call_args.kwargs["messages"]]
        self.assertIn("GBP 1200", "\n".join(first))
        self.assertIn("GBP 2400", "\n".join(second))
        self.assertNotIn("GBP 1200", "\n".join(second))
        self.assertEqual(sum("Current launch brief" in message for message in second), 1)
        self.assertIn("Suggest a theme.", second)
        self.assertIn("Happy to help.", second)

    async def test_missing_brief_fails_before_the_model_call(self):
        with patch.object(self.client, "get_response", new_callable=AsyncMock) as respond:
            async with self.agent:
                with self.assertRaises(FileNotFoundError):
                    await self.agent.run("Suggest a launch.")
            respond.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
