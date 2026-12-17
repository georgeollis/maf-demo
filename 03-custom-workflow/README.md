# 03 - Build your own graph

**Goal:** own each step and the data passed between them.

From the workspace root: `python .\03-custom-workflow\main.py`.

Terminal chat starts by default; no flags are needed (`--chat` also works).
Each message runs the graph again; earlier briefs and results are supplied
to the writer as context. Each new brief is still limited to 500 characters.
Type `/exit` to finish. Use `--demo` for the original fixed bike brief.

In [main.py](main.py), compare `WorkflowBuilder` with the previous lab:

```text
validate brief -> draft with writer agent -> review with reviewer agent -> output
```

`@executor` defines application-owned nodes. `WorkflowContext[str]` declares
the outgoing type; `send_message` moves data along an edge. The terminal
node uses `yield_output`. Unlike the built-in conversation orchestration,
only explicitly selected text crosses each edge.

**Expected:** labeled `DRAFT` and `REVIEW` text.

**Try:** enter a brief longer than 500 characters. The validation node raises
an explicit error before either agent runs. Blank chat input is ignored.
Then change that policy or insert your own node.
