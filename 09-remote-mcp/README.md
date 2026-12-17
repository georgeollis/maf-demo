# 09 - Expose a MAF agent over remote MCP

**Goal:** use `agent.as_mcp_server()` to expose an agent as an MCP tool over
Streamable HTTP, rather than connecting the agent to somebody else's MCP tools.
The example is a legal guidance agent that explains legal concepts, identifies
risks, and suggests practical next steps. It asks for jurisdiction and essential
missing facts before giving jurisdiction-specific guidance.

```text
MCP client -> HTTP /mcp -> legal_advisor tool -> MAF agent -> FoundryChatClient
```

The server runs locally. "Remote MCP" describes the HTTP transport, as opposed
to a client launching a stdio subprocess; this lab does not deploy to Azure.

## Run

Use the shared root environment and `.env` setup. This lab reads
`FOUNDRY_PROJECT_ENDPOINT` and `FOUNDRY_MODEL=gpt-5.6-luna`, and uses your
Azure CLI identity to access the model. No extra Azure resources are needed.

From the workspace root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\09-remote-mcp\requirements.txt
.\.venv\Scripts\python.exe .\09-remote-mcp\main.py
```

The endpoint is **http://127.0.0.1:8001/mcp**. Keep this terminal open; Ctrl+C
stops the server and closes the agent and credential.

For F5, select **Remote MCP lab (HTTP server)** using the shared interpreter.
Unlike the terminal-chat labs, this sample waits for MCP requests, not `You>`
input. Starting the server and discovering tools do not invoke the model.

## Connect from VS Code

Use **MCP: Add Server**, choose **HTTP**, and enter:

```text
http://127.0.0.1:8001/mcp
```

Alternatively, merge this entry into your workspace's `.vscode/mcp.json`:

```json
{
  "servers": {
    "maf-legal-advisor": {
      "type": "http",
      "url": "http://127.0.0.1:8001/mcp"
    }
  }
}
```

Review the trust prompt and start the connection. In the client's tool picker,
enable `legal_advisor` when you want to invoke it. Discovery exposes one tool
with a required `task` string. A call looks like:

```json
{
  "task": "In a fictional software acquisition in England and Wales, IP ownership review is incomplete. Explain the legal risks and suggest due diligence questions and next steps."
}
```

An MCP-capable client can then ask:

```text
Use legal_advisor to explain the legal risks and next steps for a fictional
software acquisition in England and Wales where IP ownership is unclear.
```

Actual tool calls consume Foundry model tokens. The MCP client receives the
agent's answer as text tool content. Each invocation is independent; this
minimal sample does not retain a multi-turn chat session between calls.

## Walk through the code

In [main.py](main.py):

1. `create_agent` creates a normal MAF agent using `FoundryChatClient`.
2. `agent.as_mcp_server()` exposes that whole agent as one MCP tool. You do not
   manually implement MCP tool schemas or a tool-call loop.
3. The MCP SDK's `streamable_http_app()` provides the HTTP transport and lifespan.
4. Uvicorn serves it on loopback while the agent's async context stays open.

The pinned MCP **2.3.0** API returns a low-level MCP server from
`as_mcp_server`; use its HTTP app, not the old `FastMCP.run()` API.
Both shared and standalone requirements declare the MCP and HTTP-server
dependencies.

## Local-demo boundary

This endpoint has **no caller authentication or TLS** and listens only on
`127.0.0.1`. Any trusted local client that can reach it can invoke the agent
using the server's Azure identity and incur model charges.

Keep the SDK's default Host/Origin checks enabled. Do not bind to `0.0.0.0`,
open a firewall port, or publish a tunnel as a shortcut. A real network/public
deployment needs HTTPS, MCP-compatible caller authentication/authorization,
usage limits, and an appropriate server identity. Use synthetic matter data
only; this lab does not add the governance policy from Lab 08.

The agent provides general legal information, not professional legal advice,
and is not a lawyer. Its instructions require it to state these limits and
recommend qualified legal counsel for matter-specific advice. It has no legal
research tools and cannot verify current law; check authoritative sources and
consult a qualified lawyer before relying on its output. These are model
instructions, not deterministic guarantees.

## Offline checks

From the workspace root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_mcp_server.py -v
```

The tests exercise the real MCP HTTP app and agent adapter with a mocked model.
They verify discovery without inference, a tool invocation returning an agent
answer, and cleanup when serving finishes or fails. No model tokens are used.

Sources: [Microsoft Agent Framework](https://github.com/microsoft/agent-framework),
[MCP Python SDK](https://py.sdk.modelcontextprotocol.io/).
