# What is aia CLI?

aia CLI is an intelligent AI agent for work that should not stop at an answer. It helps you get real tasks done on your local computer instead of stopping at a suggestion.

It works inside a folder you trust, can inspect files, make changes, and show you the result in the same session.

The fastest way to understand it is to start a session:

```bash
aia
```

Then ask for something concrete:

```text
Create a file named summary.md with a 3-bullet summary of this project, then read it back to me.
```

You will see a plan, approve it, and end with a real file on disk. That is the point of aia CLI: real work, on your local computer, with you still in control. Your Work. Your Data.


## Where it fits

Use aia CLI when you want more than an answer.

- Ask for a small file edit and review the result immediately
- Search a project and summarize what matters
- Work through a task in a folder you control instead of copying commands out of a chat window

If you only want open-ended conversation, a general chat assistant is usually a better fit.

::: callout Note
aia CLI only supports models with tool use. Models that cannot make tool or function calls will not work with aia CLI.
:::

## What the session feels like

In interactive mode, you stay in one terminal session and keep moving:

- ask a question
- switch models with `/models`
- start a new session with `/session new`
- inspect available agents with `/agents`
- clear the screen with `/clear`

Type the request directly and aia CLI will decide whether it can answer, inspect, or act.

## What keeps it controlled

The session is intentionally bounded.

- File work stays inside the directory you trusted
- Destructive actions require confirmation
- Model access depends on the providers you configured

That keeps the workflow useful without turning the CLI loose on the rest of your system.


## What aia CLI is not

- Not a general-purpose chat app
- Not cross-platform today
- Not a replacement for reviewing file changes before they matter
