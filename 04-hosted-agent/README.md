# 04 - Run the agent as a hosted service

**Goal:** separate agent logic from its hosting runtime.

[main.py](main.py) wraps an agent in `ResponsesHostServer`. The server owns
outer conversation history; `store=False` disables duplicate inner service
history. `DefaultAzureCredential` supports local Azure login and hosted
managed identity. This is a real Foundry-compatible adapter, not a custom
Flask imitation.

## Hosted runtime choices

- One stateless agent and its HTTP clients are reused for the server lifetime,
  rather than rebuilt for every message. Conversation state stays in the
  host-managed session.
- The hosting SDK opens and closes the agent's clients, handles health probes,
  streaming, and graceful shutdown. The application separately closes its
  credential, including when startup or serving fails.
- Authentication stays with `DefaultAzureCredential`: local Azure credentials
  during development and the platform-provided identity when hosted. No API
  keys or identity IDs are embedded in the code.
- Hosted agent spans use the platform's `FOUNDRY_AGENT_NAME`; local runs retain
  the friendly demo name.

## Observability

Keep the hosting SDK's built-in logging and OpenTelemetry setup; do not add a
second exporter or call `configure_azure_monitor()` alongside it.
Foundry supplies the managed telemetry configuration when hosted. Local runs
need an approved telemetry destination if you want exported traces.

Prompt, response, and tool-content capture is disabled by default through
`OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=false` in both the local
server and deployment manifest. Tracing is not disabled. Only opt in to content
capture deliberately with synthetic data; telemetry can incur charges.

For Foundry's trace experience, connect an existing Application Insights resource
under **Build > Agents > Traces** if the project does not already have one.
An existing connection does not by itself prove telemetry ingestion or your
permission to query it. After an invocation, allow 1-5 minutes for traces to
appear. This lab does not provision monitoring, change access roles, or copy
connection strings.

See [Foundry tracing setup](https://learn.microsoft.com/azure/foundry/observability/how-to/trace-agent-setup)
and [Agent Framework hosted agents](https://learn.microsoft.com/agent-framework/hosting/foundry-hosted-agent).

## Run locally

From the workspace root, with the shared environment configured:

```powershell
python .\04-hosted-agent\main.py
```

In another terminal:

```powershell
$body = @{input="Suggest a bike launch theme."; store=$false} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8088/responses `
  -ContentType application/json -Body $body
```

**Expected:** a Responses-protocol response with assistant output. Stop the
server with Ctrl+C. Local hosting is not an Azure deployment.

### Terminal chat

Keep the server running and use another terminal:

```powershell
python .\04-hosted-agent\main.py --chat
```

The client in [chat.py](chat.py) connects to `http://localhost:8088` and uses
`previous_response_id` to continue the same conversation. Type `/exit` to
finish; the server keeps running until you stop it separately.

If the local server uses a different address, set `HOSTED_AGENT_BASE_URL`
before starting the client. This client uses a dummy local API key, not cloud
authentication; it is for your local demo server. `store=True` retains chat
responses in the server's configured store so follow-up turns work. Use
synthetic demo data.

## Deploy to an existing project

[azure.yaml](azure.yaml) contains one hosted service, using code deployment:
no new model, Foundry account, ACR or Docker build is requested.
[requirements.txt](requirements.txt) is self-contained for remote dependency
installation. [.agentignore](.agentignore) excludes local secrets and caches.

1. Sign in to **both** Azure CLI and Azure Developer CLI in the intended
   tenant/subscription (`az login`, `azd auth login`). A portal session does
   not authenticate the CLI. If azd cannot resolve the subscription, refresh
   its login before proceeding; do not create a replacement project.
2. Open a terminal in this folder. Create an environment (or select an
   existing one with `azd env select <environment>`) and bind your existing
   project:

   ```powershell
   azd env new <environment>
   azd env set AZURE_AI_PROJECT_ENDPOINT "https://<account>.services.ai.azure.com/api/projects/<project>"
   azd env set AZURE_AI_PROJECT_ID "/subscriptions/<subscription-id>/resourceGroups/<resource-group>/providers/Microsoft.CognitiveServices/accounts/<account>/projects/<project>"
   azd env set AZURE_AI_MODEL_DEPLOYMENT_NAME "gpt-5.6-luna"
   azd env set AZURE_SUBSCRIPTION_ID "<subscription-id>"
   azd env set AZURE_TENANT_ID "<tenant-id>"
   azd env set AZURE_LOCATION "<region>"
   ```

3. Deploy this manifest with `azd deploy --no-prompt`. Do not run provision
   for this existing-project lab. See the
   [official deployment guide](https://learn.microsoft.com/azure/foundry/agents/how-to/deploy-hosted-agent)
   for platform prerequisites.
4. Verify with `azd ai agent show --output json` and one
   `azd ai agent invoke "Suggest a bike launch theme."`.
5. Confirm the hosted identity has model inference access if invocation
   reports a permission error. Network restrictions must also allow inference.

**Costs:** hosted compute and model calls can incur charges. Use the
[hosted-agent lifecycle documentation](https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agents)
to stop the demo version when finished; do not delete the shared resource
group or Foundry project.

Deployment is not complete until the remote agent is active and invocation
succeeds.
