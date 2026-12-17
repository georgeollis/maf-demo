import asyncio
import os
import sys
from typing import Never

from agent_framework import Agent, WorkflowBuilder, WorkflowContext, executor
from agent_framework.foundry import FoundryChatClient
from azure.identity import AzureCliCredential
from dotenv import load_dotenv

load_dotenv()


def build_workflow(client: FoundryChatClient, history: str = ""):
    writer = Agent(name="writer", client=client, instructions="Write a bike announcement in one sentence.")
    reviewer = Agent(name="reviewer", client=client, instructions="Suggest one improvement. Be brief.")

    @executor(id="validate")
    async def validate(brief: str, ctx: WorkflowContext[str]) -> None:
        if not brief.strip() or len(brief) > 500:
            raise ValueError("Supply a non-empty brief of at most 500 characters.")
        await ctx.send_message(brief)

    @executor(id="draft")
    async def draft(brief: str, ctx: WorkflowContext[str]) -> None:
        response = await writer.run(f"{history}\nNew brief: {brief}" if history else brief)
        await ctx.send_message(response.text)

    @executor(id="review")
    async def review(text: str, ctx: WorkflowContext[Never, str]) -> None:
        feedback = await reviewer.run(text)
        await ctx.yield_output(f"DRAFT: {text}\nREVIEW: {feedback.text}")

    return (
        WorkflowBuilder(start_executor=validate)
        .add_edge(validate, draft)
        .add_edge(draft, review)
        .build()
    )


async def main(chat: bool = True) -> None:
    async with FoundryChatClient(
        project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
        model=os.environ["FOUNDRY_MODEL"],
        credential=AzureCliCredential(),
    ) as client:
        history = ""
        if chat:
            print("Chat with validate -> draft -> review. Type /exit to leave.")
        while True:
            try:
                prompt = input("You> ").strip() if chat else "A lightweight commuter bike made from recycled aluminium."
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if prompt.lower() in ("/exit", "/quit"):
                break
            if not prompt:
                continue
            result = await build_workflow(client, history).run(prompt)
            output = result.get_outputs()[0]
            print(f"Workflow> {output}\n")
            history += f"\nUser: {prompt}\nWorkflow: {output}\n"
            if not chat:
                break


if __name__ == "__main__":
    asyncio.run(main(chat="--demo" not in sys.argv))
