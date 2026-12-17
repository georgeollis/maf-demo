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
from unittest.mock import MagicMock, patch

from openai.types.chat import ChatCompletion

LAB = Path(__file__).resolve().parents[1] / "06-no-framework"
spec = importlib.util.spec_from_file_location("file_loop", LAB / "main.py")
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)


def response(arguments=None, call_id="call-1", finish_reason=None, tool_name="file"):
    message = {"role": "assistant", "content": "Done."}
    if arguments is not None:
        message = {"role": "assistant", "content": None, "tool_calls": [{
            "id": call_id, "type": "function",
            "function": {"name": tool_name, "arguments": json.dumps(arguments)},
        }]}
    return ChatCompletion.model_validate({
        "id": "demo", "object": "chat.completion", "created": 0, "model": "demo",
        "choices": [{"index": 0, "message": message,
                     "finish_reason": finish_reason or ("tool_calls" if arguments is not None else "stop")}],
    })


class FileLoopTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        workspace = patch.object(lab, "WORKSPACE", self.root)
        workspace.start()
        self.addCleanup(workspace.stop)
        environment = patch.dict(os.environ, {"FOUNDRY_MODEL": "demo"})
        environment.start()
        self.addCleanup(environment.stop)

    def test_loop_creates_reads_and_returns_tool_results_to_model(self):
        replies = iter([
            response({"operation": "write", "filename": "launch.txt", "content": "Ride today."}),
            response({"operation": "read", "filename": "launch.txt"}, "call-2"),
            response(),
        ])
        conversations = []

        def complete(**kwargs):
            conversations.append(list(kwargs["messages"]))
            return next(replies)

        client = MagicMock()
        client.chat.completions.create.side_effect = complete
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(lab.run(client, "Create and read a note."), "Done.")
        self.assertEqual((self.root / "launch.txt").read_text(), "Ride today.")
        self.assertEqual(conversations[1][-1]["tool_call_id"], "call-1")
        self.assertEqual(conversations[2][-1], {
            "role": "tool", "tool_call_id": "call-2", "content": "Ride today.",
        })

    def test_existing_file_can_be_overwritten(self):
        lab.file("write", "note.txt", "Original")
        lab.file("write", "note.txt", "Replacement")
        self.assertEqual(lab.file("read", "note.txt"), "Replacement")

    def test_any_filename_and_nested_folders_are_supported(self):
        for filename in (".env", "Dockerfile", "my notes.md", "src\\nested\\hello.py"):
            with self.subTest(filename=filename):
                lab.file("write", filename, "Demo content")
                self.assertEqual(lab.file("read", filename), "Demo content")
                self.assertIn(filename, json.loads(lab.list_files()))

    def test_python_script_can_be_created_and_read(self):
        source = 'print("Hello, world!")\n'
        lab.file("write", "hello.py", source)
        self.assertEqual(lab.file("read", "hello.py"), source)

    def test_file_error_is_returned_to_model_and_chat_continues(self):
        client = MagicMock()
        conversations = []
        replies = iter([
            response({"operation": "read", "filename": "missing.txt"}),
            response(),
            response(),
        ])

        def complete(**kwargs):
            conversations.append(list(kwargs["messages"]))
            return next(replies)

        client.chat.completions.create.side_effect = complete
        errors = io.StringIO()
        with patch("builtins.input", side_effect=["Read missing.txt", "List my files", "/exit"]):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
                lab.chat(client)
        self.assertEqual(len(conversations), 3)
        self.assertEqual(conversations[1][-1]["tool_call_id"], "call-1")
        self.assertIn("FileNotFoundError", conversations[1][-1]["content"])
        self.assertIn("FileNotFoundError", errors.getvalue())
        self.assertEqual(conversations[2][-1]["content"], "List my files")

    def test_list_files_creates_empty_workspace(self):
        with patch.object(lab, "WORKSPACE", self.root / "new-workspace"):
            self.assertEqual(json.loads(lab.list_files()), [])

    def test_loop_lists_files_and_returns_names_to_model(self):
        lab.file("write", "zebra.txt", "Last")
        lab.file("write", "alpha.txt", "First")
        (self.root / "folder").mkdir()
        lab.file("write", "folder\\hello.py", "print('Hello')")
        client = MagicMock()
        conversations = []
        replies = iter([response({}, tool_name="list_files"), response()])

        def complete(**kwargs):
            conversations.append(list(kwargs["messages"]))
            self.assertIn("list_files", [tool["function"]["name"] for tool in kwargs["tools"]])
            return next(replies)

        client.chat.completions.create.side_effect = complete
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(lab.run(client, "List my files."), "Done.")
        self.assertEqual(conversations[1][-1]["tool_call_id"], "call-1")
        self.assertEqual(json.loads(conversations[1][-1]["content"]), ["alpha.txt", "folder\\hello.py", "zebra.txt"])

    def test_paths_and_unknown_operations_are_rejected(self):
        for filename in ("..\\note.txt", "../note.txt", "C:\\note.txt", "nested\\..\\..\\note.txt"):
            with self.subTest(filename=filename), self.assertRaises(ValueError):
                lab.file("read", filename)
            with self.subTest(write=filename), self.assertRaises(ValueError):
                lab.file("write", filename, "Must not escape")
        with self.assertRaisesRegex(ValueError, "Unknown file operation"):
            lab.file("delete", "note.txt")

    def test_repeated_tool_calls_stop_at_eight_turns(self):
        lab.file("write", "note.txt", "Hello")
        client = MagicMock()
        client.chat.completions.create.return_value = response({"operation": "read", "filename": "note.txt"})
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "8 model turns"):
                lab.run(client, "Keep reading.")
        self.assertEqual(client.chat.completions.create.call_count, 8)

    def test_incomplete_response_raises_instead_of_reporting_success(self):
        client = MagicMock()
        client.chat.completions.create.return_value = response(finish_reason="length")
        with self.assertRaisesRegex(RuntimeError, "Model did not complete: length"):
            lab.run(client, "Create a note.")

    def test_terminal_chat_keeps_history_and_ignores_blank_input(self):
        conversations = []

        def complete(**kwargs):
            conversations.append(list(kwargs["messages"]))
            return response()

        client = MagicMock()
        client.chat.completions.create.side_effect = complete
        with patch("builtins.input", side_effect=["", "First message", "Follow up", "/exit"]):
            with contextlib.redirect_stdout(io.StringIO()):
                lab.chat(client)
        self.assertEqual(len(conversations), 2)
        self.assertEqual(conversations[1][1]["content"], "First message")
        self.assertEqual(conversations[1][2]["content"], "Done.")
        self.assertEqual(conversations[1][3]["content"], "Follow up")

    def test_terminal_chat_exits_on_end_of_input(self):
        client = MagicMock()
        with patch("builtins.input", side_effect=EOFError), contextlib.redirect_stdout(io.StringIO()):
            lab.chat(client)
        client.chat.completions.create.assert_not_called()

    def test_running_without_arguments_opens_terminal_chat(self):
        result = subprocess.run(
            [sys.executable, str(LAB / "main.py")],
            input="/exit\n", capture_output=True, text=True, timeout=30,
            env={**os.environ, "FOUNDRY_OPENAI_ENDPOINT": "https://example.openai.azure.com/openai/v1"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Chat with the file agent.", result.stdout)
        self.assertIn("You> ", result.stdout)


if __name__ == "__main__":
    unittest.main()
