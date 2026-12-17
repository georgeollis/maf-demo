import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ChatDefaultTests(unittest.TestCase):
    def test_maf_labs_start_chat_without_flags(self):
        for folder in ("01-single-agent", "02-built-in-workflow", "03-custom-workflow", "05-maf-harness", "07-context-provider"):
            with self.subTest(lab=folder):
                result = subprocess.run(
                    [sys.executable, str(ROOT / folder / "main.py")],
                    input="\n/exit\n", capture_output=True, text=True, timeout=30,
                    env={
                        **os.environ,
                        "FOUNDRY_PROJECT_ENDPOINT": "https://example.services.ai.azure.com/api/projects/demo",
                        "FOUNDRY_MODEL": "demo",
                    },
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("Chat with", result.stdout)
                self.assertEqual(result.stdout.count("You> "), 2)


if __name__ == "__main__":
    unittest.main()
