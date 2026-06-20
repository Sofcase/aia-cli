# CLI commands

## Interactive mode

Use interactive mode when you want to stay in one session, keep context across messages, and use slash commands while you work.

### `aia`

With no arguments, `aia` opens an interactive session.

```bash
aia
```

Inside that session, you can send follow-up requests, switch models, move between sessions, and use the built-in slash commands.

### Slash commands

These commands are available inside interactive mode.

| Command | Description |
|---|---|
| `/help` | Show available commands and model configuration help |
| `/models` | Open the model selector |
| `/agents` | List and switch agents |
| `/skills` | List skills available to the current session |
| `/sessions` | List and switch open sessions |
| `/session new [@agent-name]` | Start a new session |
| `/session rename <new-name>` | Rename the current session |
| `/session close <name>` | Close a session |
| `/compact` | Summarize and compress conversation history |
| `/clear` | Clear the terminal screen |
| `/exit` | End the session |

### Interactive-mode flags

**Options:**

| Flag | Description |
|---|---|
| `--yolo` | Skip confirmation prompts for the current run |

::: callout Warning
`--yolo` skips confirmation prompts for the current run. Use it only when you are comfortable letting aia continue without pausing for approval.
:::


## Task mode

Use task mode when you want aia to handle a request, return the result, and hand control straight back to you.

### One-shot prompt

Run one prompt and print the response:

```bash
aia --prompt "What is 2+2?"
aia -p "What is 2+2?"
```

You can use these task-mode flags:

| Flag | Description |
|---|---|
| `--prompt`, `-p` | Prompt to run once and print the result |
| `--input`, `-i` | Input file with one prompt per line |
| `--output`, `-o` | Output file for batch results. Defaults to `results.txt` |
| `--model`, `-m` | Model ID to use instead of the configured default |
| `--models` | List available AI models |
| `--agent`, `-a` | Named agent to run |
| `--yolo` | Skip confirmation prompts for the current run |
| `--help`, `-h` | Show help |
| `--version`, `-v` | Print the version number and exit |

::: callout Warning
`--yolo` skips confirmation prompts for the current run. Use it only when you are comfortable letting aia continue without pausing for approval.
:::


### Standard input

Read one prompt from standard input:

```bash
echo "Summarize README.md" | aia
```

### Prompt file / batch mode

Process multiple prompts from a file:

```bash
aia --input prompts.txt --output results.txt
```

::: callout Note
When `--input` and `--prompt` are both supplied, `--input` takes precedence and `--prompt` is ignored.
:::

For step-by-step examples, see [Run a task](../how-tos/run-a-task.md).
