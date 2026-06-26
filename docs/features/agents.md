# Agents

Agents shape how a session behaves.

The model provides the underlying intelligence. The agent provides the working style.

That means the same request can feel different depending on which agent is active. One agent might stay narrowly focused on editing and execution. Another might be better suited to planning, reviewing, or a more specialized workflow.

For example, you might start a fresh session for a different kind of work:

```text
/session new @agent-name
```

Or check what is available:

```text
/agents
```

## Why agents matter

Agents help you avoid forcing one session style onto every kind of task.

- Use one agent for structured editing or implementation work
- Use another for research, planning, or broader task execution

In practice, agents are one of the main reasons aia feels adaptable instead of one-size-fits-all.


## The default agent

aia includes a built-in default agent named `prime`.

If you start aia without choosing an agent, the default agent runs. The default agent is meant to be general-purpose. It is a good fit for everyday work such as planning, writing, reviewing, and lightweight file-based tasks.


## Working with agents in interactive mode

### Get List of available agents

See available agents and switch to a different agent with the following command:

```text
/agents
```

### Starting a new session with a named agent

If you want to start a separate session with a specific agent, open a new session and reference the named agent.

```text
/session new @prime
```

That is useful when you want one session to stay focused on the work already in progress and another session to take on a different role.

### Delegating work to a background agent

Sometimes you do not want to switch sessions at all. You want to stay in the current conversation, hand off a task to another agent, and keep going.

In interactive mode, you can do that by starting your message with `@agent-name` followed by the task.

```text
@prime Review these notes and turn them into a short status update.
```

That launches the named agent in a background session and sends it the task immediately.

This is useful when you want to delegate a piece of work without leaving the session you are already in. For example, you might keep planning in the foreground while another agent drafts a summary or reviews a file in the background.

When the background agent finishes, aia surfaces the result back in the parent session.

You can also use `/sessions` to switch into the background agent session.



## Using agents in task mode

Task mode lets you choose the agent before the run starts.

Use the `--agent` flag:

```bash
aia --agent analyst --prompt "Turn this rough to-do list into a plan for the week."
```

That tells aia to run the task with the named agent instead of the default one.

This works well when you already know the kind of behavior you want for a one-off task, script, or automated workflow.


## Creating a custom agent

Custom agents (or named agents) are Markdown files with YAML frontmatter plus the instruction text for that agent.

A minimal example looks like this:

```md
---
name: planner
description: Organizes tasks into practical plans.
model: gpt-5.4-mini
model_profile: balanced
thinking_effort: medium
discover_skills: true
allowed_tools:
	- read
	- write
	- list_directory
allow_subagents: false
---

You are a planning-focused agent. Turn rough notes and tasks into clear, realistic next steps.
```

The frontmatter gives the agent its name, description, permissions, and other behavior. The body text is the working guidance the agent follows.

### Model and inference settings

Custom agents can also influence which model runs and how that model behaves.

These frontmatter fields are supported:

| Field | Type | Description |
|---|---|---|
| `model` | string | Selects the model ID for this agent |
| `model_profile` | string | Temperature preset: `deterministic`, `balanced`, `creative` |
| `thinking_effort` | string | Reasoning preset: `low`, `medium`, `high`, `xhigh` |

Example:

```md
---
name: analyst
description: Produces careful research summaries.
model: gpt-5.5
model_profile: deterministic
thinking_effort: high
allowed_tools:
	- read
	- grep_search
	- list_directory
---

You are a research-focused agent. Read broadly, verify claims, and write concise findings.
```

`model_profile` maps to a temperature preset:

- `deterministic` → `0.1`
- `balanced` → `0.3`
- `creative` → `0.7`

`thinking_effort` maps to `reasoning_level` for providers that support it.

Inference precedence is per setting, from highest to lowest:

1. Agent frontmatter for `model_profile` and `thinking_effort`
2. `~/.aia/config.yaml` model settings
3. Built-in defaults from `src/aia/config/models.yaml`
4. Provider defaults

That means an agent can make itself more deterministic or more reasoning-heavy without replacing the rest of your model config.

### Enabling skills in an agent

An agent only exposes the skills that its frontmatter allows.

There are two common ways to do that.

#### Enable all discovered skills

If you want the agent to expose all available skills, set:

```md
---
name: planner
description: Organizes tasks into practical plans.
discover_skills: true
---
```

This tells the agent to discover skills from the standard skill folders.

#### Enable specific skills only

If you want the agent to expose only certain skills, list them explicitly:

```md
---
name: planner
description: Organizes tasks into practical plans.
skills:
	- review
	- weekly-plan
---
```

This is useful when you want one agent to expose only the skills that fit its role.

Once the agent exposes a skill, you can confirm it with `/skills` in an interactive session and then use the skill tag in your prompt.

For more on creating the skill itself, see [Skills](./skills.md).

### User-level custom agent

Create a file in:

```text
~/.aia/agents/planner.agent.md
```

Use a user-level agent when you want it available across all of your projects on the same machine.

After that, it should appear in `/agents`, and you can also run it directly in task mode:

```bash
aia --agent planner --prompt "Plan my errands for tomorrow in the most efficient order."
```

### Project-level custom agent

Create a file in:

```text
.aia/agents/planner.agent.md
```

Use a project-level agent when the behavior is specific to one repository, folder, or workflow.

If a project-level agent and a user-level agent share the same name, the project-level one wins.

### Project-wide context with AGENTS.md

There is one related file that is worth knowing about:

```text
AGENTS.md
```

This is not a named agent. It is project-wide context that aia appends to every session started in that working directory.

Use it for shared instructions that should apply across the whole project rather than for a single named agent.

