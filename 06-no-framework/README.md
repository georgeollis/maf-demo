# 06 - An agent loop and file tools

**Goal:** understand tool calling without an agent framework. Everything is
in [main.py](main.py), using the OpenAI SDK directly.

## Run

Use the shared Python environment and `.env` setup. This lab needs
`FOUNDRY_OPENAI_ENDPOINT` (your account's OpenAI v1 endpoint) and
`FOUNDRY_MODEL` (your deployment name). Sign in with `az login`.

From the workspace root, start the interactive terminal chat:

```powershell
python .\06-no-framework\main.py
```

No flags are needed (`--chat` also works).

```text
You> Create a note in chat-demo.txt
Agent> ...
You> List my files
Agent> ...
You> Read chat-demo.txt
Agent> ...
You> /exit
```

Try "Create a note in chat-demo.txt", followed by "Read it back".
Ask "List my files" to discover files in the demo workspace.
The same message list holds conversation and tool results across turns.
Type `/exit` to finish. No extra service is required.

For a single response instead of a chat session, supply a prompt:

```powershell
python .\06-no-framework\main.py "Write a two-line bike launch checklist to checklist.txt, then read it back."
```

For standalone installation:
`python -m pip install -r .\06-no-framework\requirements.txt`.

## Walk through the code

1. **Describe tools:** `FILE_TOOL` and `LIST_FILES_TOOL` describe the available operations.
2. **Implement them:** `file` reads, creates or overwrites a UTF-8 text file;
   `list_files` returns a sorted JSON array of workspace-relative file paths
   (or `[]` for an empty workspace). Listing includes subfolders and excludes
   directories and links pointing outside the workspace.
3. **Call the model:** send the conversation and tool definition.
4. **Execute tool calls:** the model requests an operation; Python performs it.
5. **Return results:** append each result using its `tool_call_id` and repeat.
6. **Finish:** return the model's answer when it stops requesting tools.

**Expected:** a `You>` prompt followed by agent replies and printed tool calls.
Created files live in `workspace/` inside this lab. The terminal keeps accepting
messages until you exit. No server or second terminal is needed.

The loop stops after eight model calls per user message. Any filename is
allowed inside the demo workspace, including extensionless files, dotfiles
and paths such as `src\hello.py`. Missing parent folders are created.
**Writes overwrite existing files.** The agent is instructed to read a file
before editing it, but there is no approval prompt or backup. Use demo files.
Files are read and written as UTF-8 text, not binary data; scripts are saved,
not executed. Paths outside the workspace remain blocked.

Try "Read hello.py and add a Greeter class", or "Create src\hello.py".
File-tool errors are printed and returned to the model so the chat can
continue. API errors still stop the program with a visible exception.

This is a teaching example, not a production sandbox. Use synthetic data;
there is no shell, stock API, approval system or separate harness layer.
