import asyncio
import contextlib
import importlib.util
import io
import os
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx2
from agent_framework import ChatResponse, ChatResponseUpdate, Message, ResponseStream
from agent_framework.foundry import RawFoundryChatClient
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import TextContent

PATH = Path(__file__).resolve().parents[1] / "09-remote-mcp" / "main.py"
spec = importlib.util.spec_from_file_location("remote_mcp_lab", PATH)
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)


class RemoteMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_discovery_avoids_inference_and_tool_call_returns_agent_answer(self):
        answer = ChatResponse(messages=[Message("assistant", ["Review merger clearance and IP ownership."])])

        async def updates():
            yield ChatResponseUpdate(role="assistant", contents=answer.messages[0].contents, finish_reason="stop")

        stream = ResponseStream(updates(), finalizer=lambda _: answer)
        with patch.object(RawFoundryChatClient, "get_response", return_value=stream) as model:
            async def serve(server):
                app = server.config.app
                async with app.router.lifespan_context(app):
                    async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app)) as client:
                        async with streamable_http_client(
                            "http://127.0.0.1:8001/mcp", http_client=client,
                        ) as (read, write):
                            async with ClientSession(read, write) as session:
                                await session.initialize()
                                tools = await session.list_tools()
                                self.assertEqual([tool.name for tool in tools.tools], ["legal_advisor"])
                                schema = tools.tools[0].input_schema
                                self.assertIn("task", schema["required"])
                                self.assertEqual(schema["properties"]["task"]["type"], "string")
                                model.assert_not_called()
                                result = await session.call_tool(
                                    "legal_advisor", {
                                        "task": "Explain legal risks in this fictional acquisition in England and Wales.",
                                    },
                                )
                                text = [content.text for content in result.content if isinstance(content, TextContent)]
                                self.assertEqual(text, ["Review merger clearance and IP ownership."])
                                model.assert_called_once()

            with patch.dict(os.environ, {
                "FOUNDRY_PROJECT_ENDPOINT": "https://example.services.ai.azure.com/api/projects/demo",
                "FOUNDRY_MODEL": "demo",
            }), patch.object(lab.uvicorn.Server, "serve", serve), contextlib.redirect_stdout(io.StringIO()):
                await asyncio.wait_for(lab.main(), timeout=30)

    async def test_server_exit_or_failure_closes_agent_and_credential(self):
        for error in (None, RuntimeError("Server failed")):
            with self.subTest(error=error), patch.object(lab, "AzureCliCredential") as credentials:
                with patch.object(lab, "create_agent") as factory, patch.object(lab.uvicorn, "Server") as server:
                    factory.return_value.__aenter__.return_value = MagicMock()
                    server.return_value.serve = AsyncMock(side_effect=error)
                    with contextlib.redirect_stdout(io.StringIO()):
                        if error is None:
                            await lab.main()
                        else:
                            with self.assertRaisesRegex(RuntimeError, "Server failed"):
                                await lab.main()
                    factory.assert_called_once_with(credentials.return_value.__enter__.return_value)
                    factory.return_value.__aexit__.assert_awaited_once()
                    credentials.return_value.__exit__.assert_called_once()


if __name__ == "__main__":
    unittest.main()
