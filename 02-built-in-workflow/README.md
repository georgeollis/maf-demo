# 02 - Use a built-in multi-agent workflow

**Goal:** orchestrate two agents without writing graph plumbing.

From the workspace root: `python .\02-built-in-workflow\main.py`.

Terminal chat starts by default; no flags are needed (`--chat` also works).
Each message runs writer -> reviewer with the previous conversation included.
Type `/exit` to finish. Use `--demo` for the original fixed bike brief.

Walk through [main.py](main.py): a writer and a reviewer share a client.
`SequentialBuilder` wires `writer -> reviewer`, passing conversation context.
`output_from="all"` exposes both agent responses.

**Expected:** an announcement followed by brief feedback. The reviewer sees
the writer's actual output, not a separately reconstructed prompt.

**Try:** add a third agent that rewrites the sentence using the feedback.
Explain that this order is predetermined, not autonomously selected.
