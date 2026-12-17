import asyncio
import os
import sys

from agent_framework import create_harness_agent, tool
from agent_framework.foundry import FoundryChatClient
from azure.identity import AzureCliCredential
from dotenv import load_dotenv

load_dotenv()


@tool
def stock(sku: str) -> str:
    """Look up demo bike stock by SKU."""
    if sku != "BIKE-01":
        raise ValueError("Unknown demo SKU. Use BIKE-01.")
    return "BIKE-01: 7 bikes available."


async def main(chat: bool = True) -> None:
    async with create_harness_agent(
        client=FoundryChatClient(
            project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
            model=os.environ["FOUNDRY_MODEL"],
            credential=AzureCliCredential(),
        ),
        name="launch-planner",
        agent_instructions="Plan a small bike launch. Use the stock tool before making stock claims.",
        tools=[stock],
        default_options={"store": False},
        disable_file_memory=True,
        disable_web_search=True,
    ) as agent:
        session = agent.create_session()
        if not chat:
            print(await agent.run("Check BIKE-01 stock and plan a three-step launch.", session=session))
            print(await agent.run("Turn the plan into a short checklist.", session=session))
            return
        print("Chat with the MAF harness. Type /exit to leave.")
        while True:
            try:
                prompt = input("You> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if prompt.lower() in ("/exit", "/quit"):
                break
            if prompt:
                print(f"Agent> {await agent.run(prompt, session=session)}\n")


if __name__ == "__main__":
    asyncio.run(main(chat="--demo" not in sys.argv))
