import asyncio
import os
import sys

from agent_framework import Agent, Message
from agent_framework.foundry import FoundryChatClient
from agent_framework.orchestrations import SequentialBuilder
from azure.identity import AzureCliCredential
from dotenv import load_dotenv

load_dotenv()


async def main(chat: bool = True) -> None:
    async with FoundryChatClient(
        project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
        model=os.environ["FOUNDRY_MODEL"],
        credential=AzureCliCredential(),
    ) as client:
        writer = Agent(name="writer", client=client, instructions="Write one sentence announcing a new bike.")
        reviewer = Agent(name="reviewer", client=client, instructions="Review the writer's sentence in ten words.")
        history: list[Message] = []
        if chat:
            print("Chat with writer -> reviewer. Type /exit to leave.")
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
            history.append(Message(role="user", contents=[prompt]))
            workflow = SequentialBuilder(participants=[writer, reviewer], output_from="all").build()
            result = await workflow.run(history)
            for response in result.get_outputs():
                history.extend(response.messages)
                print(f"{response.messages[-1].author_name}> {response.text}\n")
            if not chat:
                break


if __name__ == "__main__":
    asyncio.run(main(chat="--demo" not in sys.argv))
