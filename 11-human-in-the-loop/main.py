import argparse
import asyncio
import os
from pathlib import Path
from typing import Never

from agent_framework import (
    Agent, Executor, FileCheckpointStorage, Workflow, WorkflowBuilder, WorkflowContext,
    WorkflowRunResult, executor, handler, response_handler,
)
from agent_framework.foundry import FoundryChatClient
from azure.identity import AzureCliCredential
from dotenv import load_dotenv

load_dotenv()
STATE_DIR = Path(__file__).parent / "workspace" / "checkpoints"
OUTBOX = Path(__file__).parent / "workspace" / "approved-announcement.txt"
DEMO_BRIEF = "Announce a new commuter bike at a small local launch event."


class HumanApproval(Executor):
    def __init__(self, outbox: Path) -> None:
        super().__init__(id="human-approval")
        self.outbox = outbox

    @handler
    async def ask(self, draft: str, ctx: WorkflowContext[Never, str]) -> None:
        await ctx.request_info(draft, bool)

    @response_handler
    async def decide(
        self, original_request: str, approved: bool, ctx: WorkflowContext[Never, str],
    ) -> None:
        if not approved:
            await ctx.yield_output("Rejected by the human. No announcement was written.")
            return

        self.outbox.parent.mkdir(parents=True, exist_ok=True)
        self.outbox.write_text(original_request, encoding="utf-8")
        await ctx.yield_output(f"Approved announcement saved locally: {self.outbox}. Nothing was sent.")


def build_workflow(
    client: FoundryChatClient, storage: FileCheckpointStorage, outbox: Path = OUTBOX,
) -> Workflow:
    writer = Agent(
        name="writer", client=client,
        instructions="Write a short bike launch announcement using the supplied brief.",
        default_options={"store": False},
    )

    @executor(id="draft")
    async def draft(brief: str, ctx: WorkflowContext[str]) -> None:
        if not brief.strip() or len(brief) > 500:
            raise ValueError("Supply a non-empty brief of at most 500 characters.")
        response = await writer.run(brief)
        if not response.text.strip():
            raise RuntimeError("Writer returned no draft.")
        await ctx.send_message(response.text)

    return (
        WorkflowBuilder(name="human-approved-launch", start_executor=draft, checkpoint_storage=storage)
        .add_edge(draft, HumanApproval(outbox))
        .build()
    )


async def review_pending(workflow: Workflow, result: WorkflowRunResult) -> None:
    requests = result.get_request_info_events()
    if not requests and not result.get_outputs():
        print("No pending review or remaining steps in this checkpoint.")
        return
    if requests:
        if len(requests) != 1 or requests[0].request_id is None:
            raise RuntimeError("Expected one identifiable human approval request.")
        request = requests[0]
        print(f"\nDraft for human review:\n{request.data}")
        print(f"\nCheckpoint: {workflow.get_last_checkpoint_id()}")
        while True:
            try:
                decision = input("Human> approve / reject / pause: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                decision = "pause"
                print()
            if decision in ("pause", "/exit", "/quit"):
                print("Paused without publishing. Resume with --resume and the checkpoint ID above.")
                return
            if decision in ("approve", "reject"):
                break
            print("Enter approve, reject or pause. Nothing has been published.")
        result = await workflow.run(responses={request.request_id: decision == "approve"})
    for output in result.get_outputs():
        print(f"\n{output}")


async def main() -> None:
    parser = argparse.ArgumentParser(description="A workflow that waits for explicit human approval.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--brief", help="Run a new brief instead of prompting.")
    mode.add_argument("--demo", action="store_true", help="Draft a fixed example; still ask for approval.")
    mode.add_argument("--resume", metavar="CHECKPOINT_ID", help="Restore a pending human review.")
    args = parser.parse_args()
    brief = args.brief
    if args.demo:
        brief = DEMO_BRIEF
    elif not args.resume and brief is None:
        try:
            brief = input("Bike launch brief> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nNo workflow started.")
            return
        if brief.lower() in ("/exit", "/quit"):
            print("No workflow started.")
            return
    storage = FileCheckpointStorage(STATE_DIR)
    with AzureCliCredential() as credential:
        async with FoundryChatClient(
            project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
            model=os.environ["FOUNDRY_MODEL"], credential=credential,
        ) as client:
            workflow = build_workflow(client, storage)
            if args.resume:
                result = await workflow.run(checkpoint_id=args.resume)
            else:
                result = await workflow.run(brief)
            await review_pending(workflow, result)


if __name__ == "__main__":
    asyncio.run(main())
