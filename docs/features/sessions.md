# Sessions

Sessions are what make aia feel like ongoing work instead of a one-shot prompt.

When you start aia in interactive mode, you are not opening a blank request box each time. You are opening a working thread that keeps context, lets you continue where you left off, and gives you room to branch into parallel threads when the task changes.

## Why sessions matter

A session lets you keep momentum.

- Ask a first question
- refine the result
- switch models or agents if needed
- keep building on the same context instead of starting over

That is useful for day-to-day work where the second request depends on the first one.

For example:

```text
Help me plan meals for the next three days.
```

Then later in the same session:

```text
Now turn that into a shopping list grouped by section of the store.
```

## Working with sessions

To see the sessions you currently have open:

```text
/sessions
```

Use this when you want to switch between threads of work without losing the context in either one.

To start a new session:

```text
/session new
```

That is useful when the next task deserves a clean thread instead of being mixed into the current conversation.

If you want the new session to start with a specific agent:

```text
/session new @prime
```

## Renaming and closing sessions

If a session becomes important enough to keep around, give it a clearer name:

```text
/session rename weekly-planning
```

When you no longer need a session, close it:

```text
/session close weekly-planning
```

That helps keep the session list useful instead of turning into a pile of anonymous threads.

## Sessions and background work

Sessions also matter when you delegate work to another agent.

If you start a request with `@agent-name`, aia launches that task in a background session while you stay in the current one.

```text
@analyst Review these notes and turn them into a short update.
```

When that background task finishes, aia surfaces the result back in the parent session. If you want to move into that background thread directly, use `/sessions` and switch to it.

For more on how sessions fit into everyday use, see [Use interactive mode](../how-tos/use-interactive-mode.md). For more on working with named agents, see [Agents](./agents.md).