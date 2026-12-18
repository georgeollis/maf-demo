# 11 - Human-in-the-loop approval

**Goal:** pause a real MAF workflow for a human decision before a side effect.
Uses the shared environment, `.env`, `FOUNDRY_MODEL` and Azure CLI identity.
No new packages, cloud resources, email service or web UI are needed.

```text
draft with agent -> HumanApproval
                     approve -> save the exact draft
                     reject  -> finish without writing
                     pause   -> leave the request pending
```

## Run

From the workspace root:

```powershell
python .\11-human-in-the-loop\main.py
python .\11-human-in-the-loop\main.py --demo
python .\11-human-in-the-loop\main.py --brief "Announce a commuter bike launch."
```

Enter one brief of at most 500 characters, or `/exit` to leave.
The agent makes one model call, then prints the draft and a checkpoint ID.
This lab runs one workflow and exits rather than starting continuous chat.
Even `--demo` requires a real terminal decision; it never auto-approves.

At `Human>` enter exactly:

- `approve`: write the **exact displayed draft** locally.
- `reject`: finish without creating or changing an announcement.
- `pause`: leave the review pending and exit without publishing.

Case and surrounding whitespace are ignored. Other input is rejected and
prompted again. Ctrl+C, EOF, `/exit` and `/quit` at review also leave it pending;
none means approval.

Approved output goes to this lab's ignored
`workspace\approved-announcement.txt`, replacing the previous approved output.
Nothing is emailed, deployed or published externally. Rejection or pausing
preserves any previously approved output.

## Resume in a new process

Copy the ID printed alongside the draft, then close the terminal or choose
`pause`. In another terminal:

```powershell
python .\11-human-in-the-loop\main.py --resume <checkpoint-id>
```

The native file checkpoint restores the pending request, its ID and original
draft. It does not regenerate the draft or call the model again for that review.
The user must still type `approve` or `reject`. Use the same code and SDK versions
when resuming, and do not modify executor IDs or graph topology.

## Walk through the code

In [main.py](main.py):

1. The writer returns a draft; empty model output fails before review.
2. `HumanApproval`, a native `Executor`, calls
   `ctx.request_info(draft, bool)`. The graph becomes idle with a pending request,
   rather than blocking a workflow node on terminal input.
3. The application reads `result.get_request_info_events()`. Only the terminal
   code reads the human's choice; the model cannot approve its own draft.
4. `workflow.run(responses={request_id: decision})` routes the Boolean response
   to `HumanApproval.decide`. Rejection returns immediately; approval saves the
   original draft. There is no second model call or separate publishing node.
5. `FileCheckpointStorage` saves the pending request, including the draft, in
   `workspace\checkpoints`. No duplicate draft or approval-status state is needed.
   `--resume` restores that request in a fresh process.

For a short presentation, start with `build_workflow`, then show
`HumanApproval.ask` and `HumanApproval.decide`. Those two handlers demonstrate
the whole concept. `review_pending` is just the terminal interface, and `main`
handles command-line options and the existing model connection.

Checkpoints from the earlier three-node version of this demo are not compatible
with this simplified two-node graph. Start a new run after updating the code.

An application could replace the terminal with a review UI or queue while
keeping the same workflow request/response boundary. This demo does not
authenticate reviewers, implement approval expiry, editing/revision cycles,
multi-user access control, or durable compliance auditing.

Checkpoints contain drafts and serialized state, are not encrypted, and must
remain private. Use only synthetic data and trusted local checkpoint files.
The SDK uses restricted pickle-in-JSON serialization. Do not edit or download
checkpoint files from untrusted sources. Old checkpoints can replay work,
including an already-approved write; local file output is not an exactly-once
external action. Never adapt this directly to payments or real email without
reviewer authentication, idempotency and appropriate transaction controls.

## Tests and debugging

```powershell
python -m unittest discover -s tests -p test_human_in_the_loop.py -v
```

Tests use the real workflow, response handler and file storage with a mocked
writer. They verify approval, rejection, invalid answers, EOF/interrupt,
unchanged existing output, and fresh-instance recovery without another model
call. For F5, open [main.py](main.py) and select **Current lab**; break in
`HumanApproval.ask` and `HumanApproval.decide`.
