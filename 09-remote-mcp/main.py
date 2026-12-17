import asyncio
import os

import uvicorn
from agent_framework import Agent
from agent_framework.foundry import FoundryChatClient
from azure.core.credentials import TokenCredential
from azure.identity import AzureCliCredential
from dotenv import load_dotenv

load_dotenv()


def create_agent(credential: TokenCredential) -> Agent:
    return Agent(
        name="legal_advisor",
        description="Provide general legal guidance, explain legal risks, and suggest practical next steps.",
        client=FoundryChatClient(
            project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
            model=os.environ["FOUNDRY_MODEL"],
            credential=credential,
        ),
        instructions=(
            "You are a legal guidance assistant. Explain relevant legal concepts, "
            "identify risks, and suggest practical next steps in plain language. "
            "Ask for the jurisdiction and any essential missing facts before "
            "giving jurisdiction-specific guidance. Distinguish supplied facts "
            "from assumptions and do not invent laws, cases, citations, or deadlines. "
            "You have no legal research tools; state when current law needs verification. "
            "Make clear that you are not a lawyer and provide general information, "
            "not a substitute for advice from a qualified lawyer. Recommend consulting "
            "a qualified lawyer for advice specific to the matter, especially for "
            "urgent deadlines or high-stakes decisions. Keep replies brief."
        ),
        default_options={"store": False},
    )


async def main() -> None:
    with AzureCliCredential() as credential:
        async with create_agent(credential) as agent:
            server = agent.as_mcp_server(server_name="MAF legal advisor")
            app = server.streamable_http_app(stateless_http=True, json_response=True)
            print("MCP endpoint: http://127.0.0.1:8001/mcp")
            print("Waiting for an MCP client. Press Ctrl+C to stop.")
            await uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8001)).serve()


if __name__ == "__main__":
    asyncio.run(main())
