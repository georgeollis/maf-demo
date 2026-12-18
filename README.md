# Microsoft Agent Framework: eleven small demo labs

One concept per folder. Start with a model call wrapped as an agent; add
orchestration, hosting and a harness; inspect the framework-free loop and
then inject custom context, enforce tool governance, expose an agent over MCP,
nest workflows with persisted state and add a human approval boundary.

| Lab | What to show | Suggested time |
| --- | --- | --- |
| [01 - Single agent](01-single-agent/README.md) | `Agent` + `FoundryChatClient` | 5 minutes |
| [02 - Built-in workflow](02-built-in-workflow/README.md) | `SequentialBuilder`: writer -> reviewer | 10 minutes |
| [03 - Custom workflow](03-custom-workflow/README.md) | Typed executors and explicit graph edges | 10 minutes |
| [04 - Hosted agent](04-hosted-agent/README.md) | Same agent, Responses server, Microsoft Foundry hosting | 10 minutes |
| [05 - MAF harness](05-maf-harness/README.md) | Actual `create_harness_agent`, tools and session continuity | 10 minutes |
| [06 - No framework](06-no-framework/README.md) | OpenAI SDK agent loop + file tools | 10 minutes |
| [07 - Context provider](07-context-provider/README.md) | Custom `ContextProvider` reloads a local brief before each turn | 10 minutes |
| [08 - Agent governance](08-agent-governance/README.md) | Legal-matter assistant with native YAML policy engine, toolkit guard and audit log | 10 minutes |
| [09 - Remote MCP server](09-remote-mcp/README.md) | `agent.as_mcp_server()` exposes an agent over Streamable HTTP | 10 minutes |
| [10 - Nested workflows](10-nested-workflow/README.md) | Three workflow layers, isolated state and file-backed checkpoint recovery | 10 minutes |
| [11 - Human in the loop](11-human-in-the-loop/README.md) | Native approval request/response, pause and resume before a local write | 10 minutes |

## Setup (PowerShell)

Use Python **3.12+** and an existing Microsoft Foundry project with a chat
model deployment. All demos use the deployment name `gpt-5.6-luna` through
the shared `FOUNDRY_MODEL` setting. Change the name to match your
deployment; no model or Azure resource is provisioned by these labs.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
az login
```

Skip the copy if `.env` already exists. Fill in the project endpoint and
deployment name there. All labs load it automatically. Local authentication
uses your Azure identity, not an API key. Hosted execution uses managed
identity through `DefaultAzureCredential`; that identity must have model
inference permission (for example **Cognitive Services OpenAI User**) on the
Foundry account. You also need permission to invoke the project/model locally.
Private-network projects require a supported network path; these labs never
change firewall or private-endpoint settings.

On Windows ARM64, if pip tries to compile a native dependency, install with
`python -m pip install --only-binary=:all: -r requirements.txt` to select
compatible prebuilt wheels instead.

Run from this folder:

```powershell
python .\01-single-agent\main.py
python .\02-built-in-workflow\main.py
python .\03-custom-workflow\main.py
python .\05-maf-harness\main.py
python .\07-context-provider\main.py
python .\10-nested-workflow\main.py
python .\11-human-in-the-loop\main.py
python -m unittest discover -s tests -v
```

Labs 04 and 09 start servers; Lab 06 runs in a single terminal.
Lab 09 exposes `http://127.0.0.1:8001/mcp` to local MCP clients; see its
[run and connection instructions](09-remote-mcp/README.md).
Lab 08 has [separate setup instructions](08-agent-governance/README.md#setup)
and its own environment. On Windows ARM64 it needs x64 Python because of
the toolkit's cryptography dependency; Labs 01-07 are unchanged.
Real model calls consume tokens. Outputs vary; do not compare exact wording.

## Secrets and local data

Copy [.env.example](.env.example) to `.env` and keep real endpoints, credentials
and deployment settings local. The Git ignore rules exclude environment files
(except `.env.example`), Azure CLI/deployment state, private keys, local VS Code
settings and MCP connections, generated workspaces, logs and local databases.
Keep example files and tracked source free of real credentials and client data;
ignore rules do not detect secrets embedded in code or remove previously
committed values. If a credential is ever committed, revoke or rotate it and
remove it from Git history before publishing.

Use synthetic data throughout. These are teaching demos, not production
services: file writes can overwrite demo files, and local HTTP endpoints must
not be exposed publicly without appropriate authentication and transport
security. Publishing this source repository does not deploy any service.

## Terminal chat

Labs 01-03 and 05-08 start terminal chat by default. No flags are needed:

```powershell
python .\01-single-agent\main.py
python .\02-built-in-workflow\main.py
python .\03-custom-workflow\main.py
python .\05-maf-harness\main.py
python .\06-no-framework\main.py
python .\07-context-provider\main.py
.\08-agent-governance\.venv\Scripts\python.exe .\08-agent-governance\main.py
```

`--chat` remains supported. Labs 01, 02, 03, 05 and 07 accept `--demo` to run
a fixed prompt instead; Lab 08 runs a fixed read/publish demonstration.

Labs 10 and 11 prompt for one brief and exit after that workflow run. Both
support `--brief` and `--demo`; Lab 11 still requires explicit human approval.
Their native file checkpoints can be restored using `--resume <checkpoint-id>`.
See [nested workflow recovery](10-nested-workflow/README.md#inspect-and-resume)
and [human review recovery](11-human-in-the-loop/README.md#resume-in-a-new-process).
State and generated output stay in each lab's ignored `workspace` directory.

For Lab 04, start `python .\04-hosted-agent\main.py` in one terminal, then
run `python .\04-hosted-agent\main.py --chat` in another. This client talks
to the local hosted Responses service, not directly to the model.

Each chat remembers earlier turns until you exit. Type `/exit` or `/quit`
to finish; Ctrl+C and end-of-input also exit. Empty messages are ignored.
The workflow labs run their full pipeline on every message. Their chat
history is passed explicitly; Lab 03 still validates each new brief against
its 500-character limit. Nothing is deployed by `--chat`.

## Presenting and debugging

Select `.venv` with **Python: Select Interpreter**. Open an entrypoint, set
a breakpoint and press **F5**, choosing **Current lab**. For the hosted lab,
use **Hosted lab (Responses server)**; **Open Agent Inspector** in the task
list opens the Foundry Toolkit inspector against its local port.
For Lab 08, use **Governance lab (x64)** to select its separate interpreter.
For Lab 09, use **Remote MCP lab (HTTP server)**, then connect an MCP client.

The currently available `agent-dev-cli>=0.0.1b260427` requires
`agent-framework-core<1.3.0`, which conflicts with the harness-capable SDK
used here. It is intentionally not installed. Use the direct Python debugger
and Responses host instead of downgrading MAF or forcing incompatible
dependencies. The hosted adapter is a preview; MAF packages are pinned to
the compatible published versions used for these labs.

## The distinction to explain

- **Agent:** model + instructions + tools + conversation.
- **Workflow:** application-owned orchestration between steps/agents.
- **Harness:** runtime around the agent loop: context, planning, permissions,
  limits and tool execution. It is not an evaluation test harness.
- **Hosted agent:** where code runs, not a different orchestration pattern.
- **Context provider:** application-supplied context added before an agent run,
  rather than a tool the model must request.
- **Governance:** deterministic tool capability enforcement and auditing,
  rather than relying only on model instructions.
- **Agent as MCP server:** expose a whole agent as a tool that MCP clients can
  discover and invoke over HTTP, rather than adding MCP tools to that agent.
- **Nested workflow:** compose workflows as executor nodes, with isolated
  child state captured in the parent's checkpoints.
- **Human in the loop:** suspend a workflow for an external decision before
  allowing a side effect, rather than asking the model to approve itself.

Lab 05 uses MAF's built-in harness, **not** the Foundry-managed Copilot harness.
Lab 06 uses the OpenAI SDK directly, with Azure identity for authentication
and no agent framework. You own a small tool-calling loop with file
read/write and listing tools; the SDK only handles model API calls.

## Sources

- [Microsoft Agent Framework](https://github.com/microsoft/agent-framework)
- [Built-in orchestrations](https://github.com/microsoft/agent-framework/tree/main/python/samples/03-workflows/orchestrations)
- [MAF harness](https://github.com/microsoft/agent-framework/tree/main/python/samples/02-agents/harness)
- [Foundry hosted agents](https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agents)
- [Agent Governance Toolkit](https://github.com/microsoft/agent-governance-toolkit)
