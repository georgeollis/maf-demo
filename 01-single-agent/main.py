import asyncio
import os
import sys

from agent_framework import Agent
from agent_framework.foundry import FoundryChatClient
from azure.identity import AzureCliCredential
from dotenv import load_dotenv

load_dotenv()


async def main(chat: bool = True) -> None:
    async with Agent(
        name="guide",
        client=FoundryChatClient(
            project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
            model=os.environ["FOUNDRY_MODEL"],
            credential=AzureCliCredential(),
        ),
        instructions="Explain concepts in two short sentences.",
    ) as agent:
        if not chat:
            print(await agent.run("What is an agent, compared with a single model call?"))
            return
        session = agent.create_session()
        print("Chat with the agent. Type /exit to leave.")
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
