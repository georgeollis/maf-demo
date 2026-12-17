# 01 - Create an agent

**Goal:** see the smallest useful MAF application.

From the workspace root: `python .\01-single-agent\main.py`.

Terminal chat starts by default; no flags are needed (`--chat` also works).
The agent shares one session across messages. Type `/exit` to finish.
Use `--demo` to run the original fixed-prompt example instead.

Walk through [main.py](main.py):

1. `FoundryChatClient` connects to your existing model deployment.
2. `Agent` adds a name and instructions.
3. `run` sends the prompt and returns an agent response.

**Expected:** a `You>` prompt and short agent replies. Try asking
"What is an agent, compared with a single model call?"

**Try:** change the instructions to explain things to a ten-year-old.
There are no tools or workflow nodes yet.
