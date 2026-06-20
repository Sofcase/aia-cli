# Use interactive mode

Running `aia` with no arguments opens the main working mode: one persistent session where you can inspect, revise, and act without restarting the CLI.

## Start a session

```bash
aia
```

You will land at a prompt connected to your configured model.

## Send a message

Type a request and press Enter:

```
Help me plan a simple dinner for four people with a short shopping list.
```

Then keep going in the same session:

```
Now turn that into a checklist I can save for later.
```

The session keeps its own context, so follow-up requests can build on earlier work.

## Slash commands

When you want to do something specific, start with `/` to use a built-in command.

| Command | What it does |
|---|---|
| `/help` | Show available commands and model configuration help |
| `/models` | Open the model selector or list models when no session is active |
| `/agents` | List and switch agents |
| `/skills` | List the skills available to the active session |
| `/sessions` | List and switch open sessions |
| `/session new [@agent-name]` | Start another session |
| `/session rename <new-name>` | Rename the current session |
| `/session close <name>` | Close a session |
| `/compact` | Summarize and compress conversation history |
| `/clear` | Clear the screen |
| `/exit` | End the session |

### Show available commands

```
/help
```

Use this when you want to see the available slash commands and model configuration help inside the session.

### Switch models mid-session

```
/models
```

A selector opens with the models available to your current configuration. Choose one and keep going.

### List and switch agents

```
/agents
```

Use this to see the available agents and switch the current session to a different one.

### View available skills

```
/skills
```

Use this to see the skills available to the current session.

### Start a second session

```
/session new
```

This gives you another working thread without leaving the first one.

If you want to start it with a specific agent:

```
/session new @prime
```

## Compress conversation

To compress older conversation into a shorter working summary and reduce how much of the context window the session is using:

```
/compact
```

## Clear the screen

To clear the screen:

```
/clear
```

This clears the terminal display so you can keep working from a clean prompt.

## End the session

```
/exit
```



