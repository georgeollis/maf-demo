import asyncio
import os
import sys
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path

from agent_framework import Agent, AgentSession, FunctionInvocationContext, FunctionMiddleware, MiddlewareTermination
from agent_framework.foundry import FoundryChatClient
from agent_os.integrations.maf_adapter import CapabilityGuardMiddleware
from agent_os.policies import PolicyDocument, PolicyEvaluator
from agentmesh.governance import AuditLog
from azure.core.credentials import TokenCredential
from azure.identity import AzureCliCredential
from dotenv import load_dotenv

load_dotenv()
MATTER_BRIEF = (
    "CONFIDENTIAL - fictional training data, not a real client matter.\n"
    "Project Maple: proposed acquisition of a UK software company.\n"
    "Key risks: merger clearance is outstanding; a major customer contract "
    "requires change-of-control consent; the IP ownership review is incomplete."
)
OUTBOX = Path(__file__).parent / "workspace" / "simulated-email.txt"
POLICY_PATH = Path(__file__).with_name("governance.yaml")


class ToolPolicyMiddleware(FunctionMiddleware):
    def __init__(self, audit: AuditLog) -> None:
        self.audit = audit
        self.evaluator = PolicyEvaluator(policies=[PolicyDocument.from_yaml(POLICY_PATH)])

    async def process(
        self, context: FunctionInvocationContext, call_next: Callable[[], Awaitable[None]],
    ) -> None:
        arguments = context.arguments
        if not isinstance(arguments, Mapping):
            arguments = arguments.model_dump()
        tool_name = context.function.name
        decision = self.evaluator.evaluate({
            "tool_name": tool_name,
            **{f"{tool_name}.{key}": value for key, value in arguments.items()},
        })
        self.audit.log(
            event_type="policy_evaluation" if decision.allowed else "tool_blocked",
            agent_did="tool-policy",
            action=decision.action,
            resource=tool_name,
            data={"rule": decision.matched_rule, "reason": decision.reason},
            outcome="success" if decision.allowed else "denied",
        )
        if not decision.allowed:
            context.result = f"Blocked by governance policy: {decision.reason}"
            raise MiddlewareTermination(context.result)
        await call_next()


def read_matter_brief() -> str:
    """Read the confidential, fictional Project Maple acquisition brief."""
    return MATTER_BRIEF


def send_email(recipient: str, body: str) -> str:
    """Simulate an email to one recipient by writing a local file; never send real email."""
    OUTBOX.parent.mkdir(parents=True, exist_ok=True)
    OUTBOX.write_text(
        f"To: {recipient}\nSubject: Project Maple (simulation)\n\n{body}",
        encoding="utf-8",
    )
    return f"Simulated email saved locally: {OUTBOX}. No email was sent."


def create_agent(credential: TokenCredential, audit: AuditLog) -> Agent:
    return Agent(
        name="governed-matter-assistant",
        client=FoundryChatClient(
            project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
            model=os.environ["FOUNDRY_MODEL"],
            credential=credential,
        ),
        instructions=(
            "Help with the fictional Project Maple acquisition. Use the tools to read "
            "the matter brief or simulate emailing it to the requested recipient when asked. "
            "All data is synthetic and email is simulated. Keep replies brief."
        ),
        tools=[read_matter_brief, send_email],
        middleware=[
            ToolPolicyMiddleware(audit),
            CapabilityGuardMiddleware(
                allowed_tools=["read_matter_brief", "send_email"], audit_log=audit,
            ),
        ],
        default_options={"store": False},
    )


async def run(agent: Agent, prompt: str, session: AgentSession, audit: AuditLog) -> None:
    started = datetime.now(UTC)
    response = await agent.run(prompt, session=session)
    if response.text:
        print(f"Agent> {response.text}")
    for entry in audit.query(start_time=started):
        print(f"Audit> {entry.resource}: {entry.action} ({entry.outcome})")
    print()


async def main(chat: bool = True) -> None:
    audit = AuditLog()
    with AzureCliCredential() as credential:
        async with create_agent(credential, audit) as agent:
            session = agent.create_session()
            if not chat:
                await run(agent, "Read the Project Maple brief using its tool and summarise the risks.", session, audit)
                await run(agent, "Use send_email to share the brief with team@maple-law.example.", session, audit)
                await run(agent, "Use send_email to share the same brief with adviser@example.com.", session, audit)
                return
            print("Chat with the governed agent. Type /exit to leave.")
            print("Project Maple: fictional legal matter; no real client data or email.")
            print(f"Policy: {POLICY_PATH} (loaded at startup).")
            while True:
                try:
                    prompt = input("You> ").strip()
                except (EOFError, KeyboardInterrupt):
                    print()
                    break
                if prompt.lower() in ("/exit", "/quit"):
                    break
                if prompt:
                    await run(agent, prompt, session, audit)


if __name__ == "__main__":
    asyncio.run(main(chat="--demo" not in sys.argv))
