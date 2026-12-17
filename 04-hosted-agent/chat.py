import os

from openai import OpenAI


def main() -> None:
    with OpenAI(
        base_url=os.getenv("HOSTED_AGENT_BASE_URL", "http://localhost:8088"),
        api_key="local-demo",
        timeout=120,
        max_retries=0,
    ) as client:
        previous_response_id = None
        print("Chat with the local hosted service. Type /exit to leave.")
        while True:
            try:
                prompt = input("You> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if prompt.lower() in ("/exit", "/quit"):
                break
            if not prompt:
                continue
            response = client.responses.create(
                input=prompt, store=True,
                previous_response_id=previous_response_id,
            )
            if response.status != "completed" or not response.output_text:
                raise RuntimeError(f"Hosted response did not complete: {response.status}; {response.error}")
            previous_response_id = response.id
            print(f"Agent> {response.output_text}\n")
