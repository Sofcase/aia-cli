# Skills

Skills give aia reusable, focused guidance.

They are a way to load specific know-how into a session without turning every prompt into a long setup message.

For example, instead of explaining the same process every time, a skill can provide a ready-made set of instructions for a task such as:

- reviewing a document
- analyze a list
- build a presentation




## How to use skills

Start by checking which skills are available to the current agent:

```text
/skills
```

That shows the skills you can use in the current session.

To apply a skill, add its tag directly to your message.

For example:

```text
Review this draft and make the structure clearer #review
```

Or:

```text
Analyze this list and group it into clear categories #analysis
```

When you do that, aia loads the guidance for that skill into the current turn.

You can think of it as adding focused instructions without having to type the full setup yourself.

One important detail: skills are tied to the current agent. If a skill is not available for that agent, tagging it will not apply it.

## Creating a skill

A skill is stored as a `SKILL.md` file inside its own folder.

The folder name is the name you use when you tag the skill in a prompt.

For example:

- a folder named `review` gives you `#review`
- a folder named `meeting-notes` gives you `#meeting-notes`
- a folder named `weekly-plan` gives you `#weekly-plan`

A minimal example looks like this:

```md
---
name: Review
description: Reviews drafts and improves structure and clarity.
---

When you use this skill, focus on organization, clarity, and readability.
Point out what is confusing, suggest a cleaner structure, and rewrite only when it helps the user move faster.
```

If that file lives in a folder named `review`, the full structure looks like this:

```text
review/
	SKILL.md
```

And you would use it like this:

```text
Review this draft and make the structure clearer #review
```

### User-level skill
Use a user-level skill when you want it available across your day-to-day work on the same machine.

Create the file at:

```text
~/.aia/skills/review/SKILL.md
```

The full folder structure looks like:

```text
~/.aia/
	skills/
		review/
			SKILL.md
```



### Project-level skill

Use a project-level skill when it is specific to one repository, workspace, or workflow.

Create the file at:

```text
.aia/skills/review/SKILL.md
```

That means the full folder structure looks like this:

```text
.aia/
	skills/
		review/
			SKILL.md
```

::: callout Note
If a project-level skill and a user-level skill use the same folder name, the project-level skill wins.
:::

### Making the skill available

In order for a skill to be used, an agent must expose it, see [Agents](./agents.md).

Once the agent makes it available, you can confirm it with:

```text
/skills
```

Then use it in a prompt with its tag:

```text
Review this draft and tighten the structure #review
```


## Why skills matter

Skills make repeated work more consistent.

- They reduce the amount of setup you need to type
- They help aia follow the same process across similar tasks
- They make specialized workflows easier to reuse
