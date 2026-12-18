# 10 - Layered workflows and file-backed state

**Goal:** compose real MAF workflows as nodes of other workflows, then restore
their state from disk. This uses the shared environment, `.env`, Azure CLI
identity and `FOUNDRY_MODEL`; no new packages or services are required.

```text
Launch workflow
  validate -> [Content workflow] -> package
                  outline -> [Writing workflow]
                                 draft -> review
```

## Run

From the workspace root:

```powershell
python .\10-nested-workflow\main.py
python .\10-nested-workflow\main.py --demo
python .\10-nested-workflow\main.py --brief "Launch a recycled commuter bike."
```

Without flags, enter one brief (at most 500 characters), or `/exit` to leave.
This lab runs one workflow and exits; it is not a continuous chat.
Each successful run makes three model calls: outline, draft and review.
The final output includes the original brief and the reviewed announcement.

## Walk through the code

In [main.py](main.py):

1. `WorkflowExecutor` wraps the writing graph inside the content graph, and
   wraps the content graph inside the launch graph. These are native workflow
   nodes, not function calls pretending to be nested workflows.
2. `ctx.send_message()` passes typed strings along edges. A child graph's
   `ctx.yield_output()` becomes a message to the parent's next node.
   The writing wrapper uses `allow_direct_output=True` to make its result the
   content workflow's output; the content wrapper forwards that to `package`.
3. `ctx.set_state()` / `ctx.get_state()` manage workflow-local state. The outer
   graph remembers the original brief, phase and final announcement; the
   content graph owns its outline; the writing graph owns its draft and review.
   Child state is isolated, not implicitly shared with the parent.
4. Only the outer graph has `FileCheckpointStorage`. Its checkpoints include
   nested workflow state automatically, at the outer graph's superstep boundaries.
   There is no separate checkpoint after each inner model call.

## Inspect and resume

Checkpoints live under this lab's ignored `workspace\checkpoints` directory,
resolved relative to the script rather than the current terminal directory.
Each run gets a chain of checkpoint IDs, so new runs do not overwrite old runs.

```powershell
python .\10-nested-workflow\main.py --checkpoints
python .\10-nested-workflow\main.py --resume <checkpoint-id>
```

Listing requires no model call or Azure authentication. The list includes the
timestamp, parent phase and queued message sources. Choose a checkpoint with
`queued from=content-workflow` to replay only packaging: it restores the original
brief and reviewed copy without making another model call.

After an error, list checkpoints and resume the last valid boundary for that
run. A checkpoint with `queued from=validate` restarts the entire content
sub-workflow, including its model calls. An earlier checkpoint can intentionally
replay completed work; a final checkpoint has no remaining work and says so.
Resume in a new terminal/process with the same code and SDK versions.
Do not edit workflow topology or executor IDs between saving and restoring.

Checkpoint files contain model inputs, outputs and serialized state. They are
not encrypted and use the SDK's restricted pickle-in-JSON format, not a plain
application JSON document. Never load untrusted checkpoint files. Use synthetic
data, keep the directory private, and do not commit it. This is single-user demo
storage, not a multi-worker state service or an exactly-once transaction system.

## Tests and debugging

```powershell
python -m unittest discover -s tests -p test_nested_workflow.py -v
```

The tests run the real graphs and file checkpoint backend with mocked model
responses, including fresh-instance recovery without repeating nested calls.
For F5, open [main.py](main.py) and select **Current lab**. Break at `outline`,
`review` and `package` to see the three layers.
