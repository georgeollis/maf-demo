import contextlib
import importlib.util
import io
import os
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

PATH = Path(__file__).resolve().parents[1] / "04-hosted-agent" / "chat.py"
spec = importlib.util.spec_from_file_location("hosted_chat", PATH)
chat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chat)

HOST_PATH = PATH.with_name("main.py")
host_spec = importlib.util.spec_from_file_location("hosted_main", HOST_PATH)
hosted = importlib.util.module_from_spec(host_spec)
host_spec.loader.exec_module(hosted)


class HostedRuntimeTests(unittest.TestCase):
    def test_credential_is_shared_and_closed_when_serving_finishes_or_fails(self):
        for error in (None, RuntimeError("Server failed")):
            with self.subTest(error=error), patch.dict(os.environ):
                with patch.object(hosted, "DefaultAzureCredential") as credentials:
                    with patch.object(hosted, "create_agent") as factory, patch.object(hosted, "ResponsesHostServer") as server:
                        server.return_value.run.side_effect = error
                        if error is None:
                            hosted.serve()
                        else:
                            with self.assertRaisesRegex(RuntimeError, "Server failed"):
                                hosted.serve()
                        factory.assert_called_once_with(credentials.return_value.__enter__.return_value)
                        credentials.return_value.__exit__.assert_called_once()

    def test_content_capture_is_opt_in(self):
        key = "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT"
        for initial in (None, "true"):
            with self.subTest(initial=initial), patch.dict(os.environ):
                os.environ.pop(key, None)
                if initial is not None:
                    os.environ[key] = initial
                with patch.object(hosted, "DefaultAzureCredential"), patch.object(hosted, "create_agent"):
                    with patch.object(hosted, "ResponsesHostServer"):
                        hosted.serve()
                self.assertEqual(os.environ[key], "false" if initial is None else initial)


class HostedChatTests(unittest.TestCase):
    def test_follow_up_uses_previous_response_id(self):
        first = MagicMock(id="response-1", status="completed", output_text="Hello.")
        second = MagicMock(id="response-2", status="completed", output_text="Welcome back.")
        with patch.object(chat, "OpenAI") as sdk:
            client = sdk.return_value.__enter__.return_value
            client.responses.create.side_effect = [first, second]
            with patch("builtins.input", side_effect=["", "Hello", "Follow up", "/quit"]):
                with contextlib.redirect_stdout(io.StringIO()):
                    chat.main()
        calls = client.responses.create.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertNotIn("model", calls[0].kwargs)
        self.assertIsNone(calls[0].kwargs["previous_response_id"])
        self.assertEqual(calls[1].kwargs["previous_response_id"], "response-1")

    def test_failed_response_is_not_reported_as_success(self):
        with patch.object(chat, "OpenAI") as sdk:
            client = sdk.return_value.__enter__.return_value
            client.responses.create.return_value = MagicMock(status="failed", error="Demo error")
            with patch("builtins.input", return_value="Hello"), contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "Demo error"):
                    chat.main()


if __name__ == "__main__":
    unittest.main()
