import os
import sys

from agent_framework import Agent
from agent_framework.foundry import FoundryChatClient
from agent_framework_foundry_hosting import ResponsesHostServer
from azure.core.credentials import TokenCredential
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv()


def create_agent(credential: TokenCredential) -> Agent:
    return Agent(
        name=os.getenv("FOUNDRY_AGENT_NAME", "bike-guide"),
        client=FoundryChatClient(
            project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
            model=os.environ["FOUNDRY_MODEL"],
            credential=credential,
        ),
        instructions="Help plan bike launches. Answer in two short sentences.",
        default_options={"store": False},
    )


def serve() -> None:
    os.environ.setdefault("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT", "false")
    with DefaultAzureCredential() as credential:
        ResponsesHostServer(
            agent=create_agent(credential), history_source="agent_server",
        ).run()


if __name__ == "__main__":
    if "--chat" in sys.argv:
        from chat import main

        main()
    else:
        serve()
