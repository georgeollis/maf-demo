# 07 - A custom context provider

**Goal:** inject fresh reference data before each agent turn, without asking the
model to call a tool.

From the workspace root, with the shared environment configured:

```powershell
python .\07-context-provider\main.py
```

Uses the existing `FOUNDRY_PROJECT_ENDPOINT` and `FOUNDRY_MODEL` settings
(`gpt-5.6-luna`), the shared dependencies, and your Azure CLI sign-in.
Terminal chat starts by default; `/exit`, `/quit`, Ctrl+C, and EOF exit.
`--chat` also works; `--demo` runs one fixed prompt.

## Walk through the code

In [main.py](main.py):

1. `LaunchBriefProvider` extends MAF's `ContextProvider`.
2. Its `before_run` hook reads [launch-brief.txt](launch-brief.txt) before each
   `agent.run()` call. The file is resolved beside the script, not against
   your terminal's current directory.
3. `context.extend_messages(self, ...)` injects the brief as an attributed
   reference message for that run. It is not a system instruction or a tool.
4. `InMemoryHistoryProvider` remembers the conversation but does not store
   other providers' injected context by default. `store=False` disables
   downstream model-service history, so old brief snapshots are not replayed.
   Earlier assistant replies can still contain facts from an older brief.

```text
User message -> before_run loads current brief -> model -> assistant reply
```

The harness calls the provider automatically; the model does not decide when
to load it. The provider does not add another agent loop. There is no vector
database, retrieval service, or new Azure resource.

## Try it

1. Ask: `What is our budget and who is the audience?`
2. Change the budget in [launch-brief.txt](launch-brief.txt) and save.
3. Ask the same question without restarting chat.
4. The terminal prints `Context> Loaded launch-brief.txt` and the reply should
   use the new budget.

Use synthetic demo data: the whole brief is sent to the model on every turn.
Keep it small. Missing or unreadable files raise an error instead of silently
running without context. The instruction to treat the brief as data is not a
security sandbox.

For comparison, Lab 06 lets the model request file access through tools;
this lab's application supplies a known file proactively.

Open [main.py](main.py), set a breakpoint in `before_run`, and press **F5**
with **Current lab** to watch the context being added.
