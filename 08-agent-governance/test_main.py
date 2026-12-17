import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from agent_framework import ChatResponse, Content, Message
from agent_framework.foundry import RawFoundryChatClient
from agentmesh.governance import AuditLog
from azure.identity import AzureCliCredential

PATH = Path(__file__).with_name("main.py")
spec = importlib.util.spec_from_file_location("governance_lab", PATH)
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)


def tool_call(name, call_id="call-1", **arguments):
    return ChatResponse(messages=[
        Message("assistant", [Content.from_function_call(call_id, name, arguments=json.dumps(arguments))]),
    ])


class GovernanceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        environment = patch.dict(os.environ, {
            "FOUNDRY_PROJECT_ENDPOINT": "https://example.services.ai.azure.com/api/projects/demo",
            "FOUNDRY_MODEL": "demo",
        })
        environment.start()
        self.addCleanup(environment.stop)
        credential = AzureCliCredential()
        self.addCleanup(credential.close)
        self.audit = AuditLog()
        self.agent = lab.create_agent(credential, self.audit)
        self.addAsyncCleanup(self.agent.client.close)

    async def test_allowed_tool_runs_and_returns_its_result_to_model_with_audit(self):
        replies = [tool_call("read_matter_brief"), ChatResponse(messages=[Message("assistant", ["Brief read."])])]
        with patch.object(RawFoundryChatClient, "get_response", new_callable=AsyncMock, side_effect=replies) as respond:
            async with self.agent:
                await self.agent.run("Read the Project Maple brief.", session=self.agent.create_session())
        messages = respond.call_args.kwargs["messages"]
        results = [content.result for message in messages for content in message.contents
                   if content.type == "function_result"]
        self.assertIn(lab.MATTER_BRIEF, results)
        events = self.audit.get_entries_by_type("tool_invocation")
        self.assertEqual([(event.resource, event.action) for event in events],
                         [("read_matter_brief", "start"), ("read_matter_brief", "complete")])

    async def test_approved_email_writes_simulation_and_returns_result_to_model(self):
        body = "Synthetic Project Maple risk summary."
        replies = [
            tool_call("send_email", recipient="TEAM@MAPLE-LAW.EXAMPLE", body=body),
            ChatResponse(messages=[Message("assistant", ["Email simulated, not sent."])]),
        ]
        with tempfile.TemporaryDirectory() as temporary:
            outbox = Path(temporary) / "outbox" / "simulated-email.txt"
            with patch.object(lab, "OUTBOX", outbox):
                with patch.object(RawFoundryChatClient, "get_response", new_callable=AsyncMock, side_effect=replies) as respond:
                    async with self.agent:
                        await self.agent.run("Email the summary to the team.", session=self.agent.create_session())
            self.assertEqual(outbox.read_text(encoding="utf-8"),
                             f"To: TEAM@MAPLE-LAW.EXAMPLE\nSubject: Project Maple (simulation)\n\n{body}")
            results = [content.result for message in respond.call_args.kwargs["messages"]
                       for content in message.contents if content.type == "function_result"]
            self.assertIn(f"Simulated email saved locally: {outbox}. No email was sent.", results)
        checks = self.audit.get_entries_by_type("policy_evaluation")
        self.assertEqual([(event.resource, event.action) for event in checks], [("send_email", "allow")])
        self.assertEqual(checks[0].data["rule"], "allow-approved-email")
        events = self.audit.get_entries_by_type("tool_invocation")
        self.assertEqual([(event.resource, event.action) for event in events],
                         [("send_email", "start"), ("send_email", "complete")])

    async def test_denied_external_email_never_writes_and_chat_can_continue(self):
        replies = [
            tool_call("send_email", recipient="adviser@example.com", body=lab.MATTER_BRIEF),
            tool_call("read_matter_brief", "call-2"),
            ChatResponse(messages=[Message("assistant", ["Still able to read."])]),
        ]
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()) as output:
            outbox = Path(temporary) / "simulated-email.txt"
            with patch.object(lab, "OUTBOX", outbox), patch.object(Path, "write_text") as write:
                with patch.object(RawFoundryChatClient, "get_response", new_callable=AsyncMock, side_effect=replies):
                    async with self.agent:
                        session = self.agent.create_session()
                        await lab.run(self.agent, "Email the brief to the external adviser.", session, self.audit)
                        await lab.run(self.agent, "Read the brief instead.", session, self.audit)
                write.assert_not_called()
                self.assertFalse(outbox.exists())
        denied = self.audit.get_entries_by_type("tool_blocked")
        self.assertEqual([(event.resource, event.outcome) for event in denied],
                         [("send_email", "denied")])
        self.assertIn("send_email: deny (denied)", output.getvalue())
        self.assertIn("Still able to read.", output.getvalue())
        self.assertEqual(self.audit.verify_integrity(), (True, None))

    async def test_unapproved_or_malformed_recipients_cannot_overwrite_existing_outbox(self):
        recipients = [
            "other@maple-law.example",
            "team@maple-law.example.evil.example",
            "Team <team@maple-law.example>",
            "team@maple-law.example,adviser@example.com",
            "team@maple-law.example\nBcc: adviser@example.com",
            None,
            123,
        ]
        with tempfile.TemporaryDirectory() as temporary:
            outbox = Path(temporary) / "simulated-email.txt"
            outbox.write_text("Existing approved simulation.", encoding="utf-8")
            with patch.object(lab, "OUTBOX", outbox), patch.object(Path, "write_text") as write:
                async with self.agent:
                    for recipient in recipients:
                        with self.subTest(recipient=recipient):
                            reply = tool_call("send_email", recipient=recipient, body="Synthetic brief.")
                            with patch.object(RawFoundryChatClient, "get_response", new_callable=AsyncMock,
                                              return_value=reply) as respond:
                                await self.agent.run("Simulate email.", session=self.agent.create_session())
                            self.assertEqual(respond.await_count, 1)
                            denied = self.audit.get_entries_by_type("tool_blocked")[-1]
                            self.assertEqual((denied.resource, denied.outcome), ("send_email", "denied"))
                            self.assertIsNone(denied.data["rule"])
                write.assert_not_called()
            self.assertEqual(outbox.read_text(encoding="utf-8"), "Existing approved simulation.")
        self.assertEqual(len(self.audit.get_entries_by_type("tool_blocked")), len(recipients))
        self.assertEqual(self.audit.verify_integrity(), (True, None))

    def test_native_policy_file_controls_recipient_and_defaults_to_deny(self):
        policy = lab.PolicyDocument.from_yaml(lab.POLICY_PATH)
        for rule in policy.rules:
            if rule.name == "allow-approved-email":
                rule.condition.value = r"(?i)\Areview@maple-law\.example\Z"
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "governance.yaml"
            policy.to_yaml(path)
            with patch.object(lab, "POLICY_PATH", path):
                middleware = lab.ToolPolicyMiddleware(self.audit)
        evaluator = middleware.evaluator
        self.assertTrue(evaluator.evaluate({
            "tool_name": "send_email", "send_email.recipient": "review@maple-law.example",
        }).allowed)
        self.assertFalse(evaluator.evaluate({
            "tool_name": "send_email", "send_email.recipient": "team@maple-law.example",
        }).allowed)
        self.assertFalse(evaluator.evaluate({"tool_name": "send_email"}).allowed)
        self.assertFalse(evaluator.evaluate({"tool_name": "unknown_tool"}).allowed)

    def test_missing_or_invalid_policy_stops_startup(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "governance.yaml"
            with patch.object(lab, "POLICY_PATH", path):
                with self.assertRaises(FileNotFoundError):
                    lab.ToolPolicyMiddleware(self.audit)
                path.write_text("rules: not-a-list", encoding="utf-8")
                with self.assertRaises(ValueError):
                    lab.ToolPolicyMiddleware(self.audit)

    def test_terminal_chat_starts_without_model_call(self):
        result = subprocess.run(
            [sys.executable, str(PATH)], input="\n/exit\n",
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Chat with the governed agent", result.stdout)
        self.assertEqual(result.stdout.count("You> "), 2)


if __name__ == "__main__":
    unittest.main()
