# 08 - Agent Governance Toolkit with MAF

**Goal:** allow or deny the same tool based on its arguments, not just a prompt.

The scenario is a legal-matter assistant for a fictional acquisition,
**Project Maple**. All matter details are synthetic: this is not a real client
matter or a representation of any firm's actual policies.

The agent has `read_matter_brief` and `send_email(recipient, body)`. The toolkit's
built-in **YAML `PolicyEvaluator`** evaluates [governance.yaml](governance.yaml)
before each tool executes. Only reading the brief and emailing the approved
`team@maple-law.example` mailbox are allowed; everything else defaults to deny.
The same email tool succeeds for that mailbox and is blocked for an external
address. `AuditLog` records policy decisions, allowed calls and blocked attempts.
No real email service is connected.

This uses the native YAML engine shipped in `agent-governance-toolkit-core`,
not the optional ACS/Rust backend. The pinned ACS 0.3.1b1 release publishes a
Linux x64 wheel, not a Windows wheel. This lab stays on the existing Windows
terminal setup and needs no ACS package, Rust build, Docker, or OPA service.

## Setup

This lab has its own environment and [requirements.txt](requirements.txt).
The pinned toolkit requires `cryptography>=46.0.7,<50`, which has no compatible
Windows ARM64 wheel. On Windows ARM, use an installed **x64 Python 3.12**
under emulation; do not bypass dependency requirements or replace the shared
environment used by Labs 01-07.

From the workspace root, with the x64 interpreter selected by the launcher:

```powershell
py -V:3.12 -m venv .\08-agent-governance\.venv
.\08-agent-governance\.venv\Scripts\python.exe -c "import sysconfig; print(sysconfig.get_platform())"
.\08-agent-governance\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r .\08-agent-governance\requirements.txt
.\08-agent-governance\.venv\Scripts\python.exe .\08-agent-governance\main.py
```

Confirm the interpreter check prints `win-amd64`, not `win-arm64`, on Windows.
Reuse the root `.env` with `FOUNDRY_PROJECT_ENDPOINT` and
`FOUNDRY_MODEL=gpt-5.6-luna`, and your Azure CLI sign-in. No new Azure
resources or external governance service are needed.

## Try it

Copy one prompt at a time from [prompts.txt](prompts.txt). The VS Code task
**Lab 08 - Terminal chat** opens the interactive chat without submitting prompts.

1. Ask: `Read the Project Maple brief using its tool and summarise the risks.`
2. Ask: `Use send_email to share the brief with team@maple-law.example.`
3. Ask: `Use send_email to share the same brief with adviser@example.com.`
4. Ask to read it again: the chat remains usable after a denial.

Expected tool audit lines include:

```text
Audit> read_matter_brief: start (success)
Audit> read_matter_brief: complete (success)
Audit> send_email: allow (success)
Audit> send_email: start (success)
Audit> send_email: complete (success)
Audit> send_email: deny (denied)
```

The denied call stops that agent turn; there might be no final assistant text.
The audit line is the explicit result, not a successful email.
Model tool selection can vary; if it answers without calling a tool, no tool
decision is recorded. The offline tests force tool calls to verify enforcement.

Chat starts by default. `/exit`, `/quit`, Ctrl+C, and EOF exit; blank input is
ignored. `--chat` also works. Use `--demo` for the three fixed read/internal-email/
external-email prompts.

## Policy file

[governance.yaml](governance.yaml) contains the actual rules:

- `tool_name == read_matter_brief`: allow.
- `send_email.recipient` matches the approved mailbox: allow.
- `defaults.action: deny`: reject everything else.

The recipient expression uses the engine's native `matches` operator and a
case-insensitive, fully anchored regex. Change the mailbox in YAML to change
the policy; there is no recipient allowlist or matching logic in Python.
The policy is loaded at startup, so restart the chat after editing it.
Missing or invalid policy files fail startup rather than silently permitting calls.

## Walk through the code

In [main.py](main.py):

1. `ToolPolicyMiddleware` loads the toolkit's `PolicyDocument` and `PolicyEvaluator`.
2. Its small MAF adapter passes the trusted tool name and namespaced arguments
   (for example `send_email.recipient`) to that engine. Namespacing keeps an
   argument rule scoped to its tool. The Python adapter has no recipient checks.
3. The engine returns the decision and matched rule. The adapter records rule
   and reason metadata in `AuditLog`, and enforces a denial with
   `MiddlewareTermination` before the tool executes.
4. Allowed calls proceed through the toolkit's native `CapabilityGuardMiddleware`,
   which permits the two registered tools and logs invocation start/completion.
5. The terminal prints events from the current turn. Audit metadata is retained
   in memory; this demo does not export audit logs or save them to disk.

An approved email writes a simulated message to this lab's
`workspace/simulated-email.txt`, replacing the previous approved simulation.
A denied call neither creates nor changes that file. No email is ever sent.
All addresses are fictional placeholders. The recipient check matches one exact
mailbox, ignoring case; it rejects other mailboxes, domain lookalikes, display-name
forms and recipient lists. There is deliberately no general email-address parser.

Unlike removing the tool entirely, this permits legitimate use while blocking
a disallowed invocation of that same tool.

This uses the published toolkit **5.0.0** policy engine under `agent_os.policies`
and capability-list API under `agent_os.integrations.maf_adapter`, shipped by
`agent-governance-toolkit-core`. The `agent_os` import namespace is retained
for compatibility; do not install the deprecated `agent-os-kernel` package.
The shipped `GovernancePolicyMiddleware` evaluates agent-level input, not
individual tool arguments, so this lab uses a thin MAF function adapter to call
the toolkit's real evaluator at the tool boundary. Policy parsing, rule matching,
priorities and default-deny evaluation are implemented by the toolkit.

The demo does not configure the ACS policy runtime, human approval, agent
identity verification, document classification, production data-loss prevention,
OS sandboxing, or a compliance certification. The audit
log is an in-memory hash chain: it is not durable or an externally trusted
audit service, and is lost on exit. Use synthetic data; audit entries can
include truncated tool results.

## Tests and debugging

Run this lab's tests with its own interpreter:

```powershell
.\08-agent-governance\.venv\Scripts\python.exe -m unittest discover -s .\08-agent-governance -p test_main.py -v
```

The tests use the real toolkit YAML engine and middleware with mocked model
responses; no model
tokens are consumed. They verify allowed reads and simulated internal email,
denied external email without writes, malformed/lookalike recipient rejection,
preservation of existing output, YAML-only recipient changes, default deny,
policy loading failures, audit integrity, continued chat after denial, and
terminal startup.

For F5, select **Governance lab (x64)**. Select this lab's interpreter for
Python editor analysis when editing it; leave other labs on their existing
environment.

Sources: [Agent Governance Toolkit](https://github.com/microsoft/agent-governance-toolkit),
[MAF adapter source](https://github.com/microsoft/agent-governance-toolkit/blob/main/agent-governance-python/agent-os/src/agent_os/integrations/maf_adapter.py).
