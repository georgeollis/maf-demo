import argparse
import asyncio
import os
from pathlib import Path
from typing import Never

from agent_framework import (
    Agent, FileCheckpointStorage, Workflow, WorkflowBuilder, WorkflowContext,
    WorkflowExecutor, executor,
)
from agent_framework.foundry import FoundryChatClient
from azure.identity import AzureCliCredential
from dotenv import load_dotenv

load_dotenv()
STATE_DIR = Path(__file__).parent / "workspace" / "checkpoints"
WORKFLOW_NAME = "nested-bike-launch"
DEMO_BRIEF = "Launch a lightweight commuter bike made from recycled aluminium."


def build_workflow(client: FoundryChatClient, storage: FileCheckpointStorage) -> Workflow:
    planner = Agent(
        name="planner", client=client,
        instructions="Turn the bike launch brief into a three-step outline. Be brief.",
        default_options={"store": False},
    )
    writer = Agent(
        name="writer", client=client,
        instructions="Write a two-sentence bike launch announcement using the supplied outline.",
        default_options={"store": False},
    )
    reviewer = Agent(
        name="reviewer", client=client,
        instructions="Improve the supplied announcement. Return only the revised two-sentence announcement.",
        default_options={"store": False},
    )

    @executor(id="validate")
    async def validate(brief: str, ctx: WorkflowContext[str]) -> None:
        if not brief.strip() or len(brief) > 500:
            raise ValueError("Supply a non-empty brief of at most 500 characters.")
        ctx.set_state("brief", brief)
        ctx.set_state("phase", "validated")
        await ctx.send_message(brief)

    @executor(id="outline")
    async def outline(brief: str, ctx: WorkflowContext[str]) -> None:
        response = await planner.run(brief)
        if not response.text.strip():
            raise RuntimeError("Planner returned no outline.")
        ctx.set_state("outline", response.text)
        print("Content workflow> Outline ready.")
        await ctx.send_message(response.text)

    @executor(id="draft")
    async def draft(plan: str, ctx: WorkflowContext[str]) -> None:
        response = await writer.run(plan)
        if not response.text.strip():
            raise RuntimeError("Writer returned no draft.")
        ctx.set_state("draft", response.text)
        print("Writing workflow> Draft ready.")
        await ctx.send_message(response.text)

    @executor(id="review")
    async def review(text: str, ctx: WorkflowContext[Never, str]) -> None:
        response = await reviewer.run(text)
        if not response.text.strip():
            raise RuntimeError("Reviewer returned no announcement.")
        ctx.set_state("reviewed_copy", response.text)
        print("Writing workflow> Review ready.")
        await ctx.yield_output(response.text)

    writing = WorkflowBuilder(name="writing", start_executor=draft).add_edge(draft, review).build()
    writing_step = WorkflowExecutor(writing, id="writing-workflow", allow_direct_output=True)
    content = (
        WorkflowBuilder(name="content", start_executor=outline)
        .add_edge(outline, writing_step)
        .build()
    )
    content_step = WorkflowExecutor(content, id="content-workflow")

    @executor(id="package")
    async def package(copy: str, ctx: WorkflowContext[Never, str]) -> None:
        brief = ctx.get_state("brief")
        if not isinstance(brief, str):
            raise RuntimeError("The parent workflow's brief is missing.")
        result = f"BRIEF: {brief}\nANNOUNCEMENT: {copy}"
        ctx.set_state("announcement", copy)
        ctx.set_state("phase", "complete")
        await ctx.yield_output(result)

    return (
        WorkflowBuilder(name=WORKFLOW_NAME, start_executor=validate, checkpoint_storage=storage)
        .add_edge(validate, content_step)
        .add_edge(content_step, package)
        .build()
    )


async def main() -> None:
    parser = argparse.ArgumentParser(description="Three workflow layers with file-backed state.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--brief", help="Run a new brief instead of prompting.")
    mode.add_argument("--demo", action="store_true", help="Run the fixed bike launch brief.")
    mode.add_argument("--resume", metavar="CHECKPOINT_ID", help="Resume a saved checkpoint.")
    mode.add_argument("--checkpoints", action="store_true", help="List saved checkpoints without inference.")
    args = parser.parse_args()
    storage = FileCheckpointStorage(STATE_DIR)
    if args.checkpoints:
        checkpoints = await storage.list_checkpoints(workflow_name=WORKFLOW_NAME)
        if not checkpoints:
            print("No saved checkpoints.")
        for checkpoint in sorted(checkpoints, key=lambda item: item.timestamp):
            pending = ", ".join(checkpoint.messages) or "none"
            print(
                f"{checkpoint.checkpoint_id}  {checkpoint.timestamp}  "
                f"phase={checkpoint.state.get('phase', 'not started')}  queued from={pending}"
            )
        return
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
            if not result.get_outputs():
                print("No remaining work in this checkpoint. Select an earlier checkpoint to replay steps.")
            for output in result.get_outputs():
                print(f"\n{output}")
            print(f"\nCheckpoint: {workflow.get_last_checkpoint_id()}")
            print(f"State directory: {STATE_DIR}")


if __name__ == "__main__":
    asyncio.run(main())
