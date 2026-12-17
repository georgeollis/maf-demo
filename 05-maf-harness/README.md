# 05 - Use the built-in MAF harness

**Goal:** show the real `create_harness_agent` factory.

From the workspace root: `python .\05-maf-harness\main.py`.

Terminal chat starts by default; no flags are needed (`--chat` also works).
The harness keeps the same session between messages, including its plan
and tool history. Try asking about BIKE-01 stock, then asking for a launch
checklist. Type `/exit` to finish. Use `--demo` for the original two-prompt
launch-plan example.

Walk through [main.py](main.py):

1. A tiny `@tool` function returns demo inventory.
2. `create_harness_agent` assembles MAF's opinionated agent runtime, including
   tool invocation, planning/todos, mode tracking and context management.
3. Chat turns share one explicit session, so follow-ups refer to earlier turns.

`store=False` keeps history in the harness session rather than also retaining
a separate model-service conversation.

**Expected:** stock-informed launch steps and then a checklist.
The framework's planning/todo behavior is model-driven; not every response
will visibly call every built-in harness tool.

File memory and web search are explicitly disabled to keep the demo local
and small. There is no shell executor and no implicit access to your files.
Context compaction is part of the harness capabilities; this short demo
does not deliberately fill a context window or claim to trigger compaction.

**Try:** remove `session=session` from the chat call and compare continuity.
Contrast the harness with the explicit loop in Lab 06.

This is **not** the Foundry-managed Copilot harness and does not create one.
