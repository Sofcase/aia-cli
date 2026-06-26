# Quickstart

In a few minutes, you will install aia CLI, connect a model, and end with a real file created in a folder you control.

## What you need

- Linux (Debian, Ubuntu, Fedora, Arch, or compatible)
- Python 3.11 or higher
- `pip3` and `curl`

## Install aia CLI

The fastest path is the one-line installer:

```bash
curl -sSL https://raw.githubusercontent.com/bizcodepub/aia-cli/main/install.sh | bash
```

The installer will:

1. Check that Python 3.11+ and `pip` are available
2. Download the latest release wheel from GitHub
3. Create a virtual environment at `~/.aia/`
4. Install aia CLI and add the `aia` command to your `PATH`

When it finishes, reload your shell:

```bash
source ~/.bashrc
```

Then confirm the install:

```bash
aia --version
```

## Connect a model

aia CLI needs access to at least one model provider before it can plan and run tasks. Set one API key now:

```bash
# Google Gemini (used by default if set)
export GOOGLE_API_KEY="your-key"

# OpenAI
export OPENAI_API_KEY="your-key"

# Anthropic
export ANTHROPIC_API_KEY="your-key"

# OpenRouter
export OPENROUTER_API_KEY="your-key"
```

If you want these values to persist across sessions, add the matching `export` lines to `~/.bashrc` or `~/.zshrc`.

If you want to run local models instead of using an API key, see [Use local models](../how-to/use-local-models.md).

## Run your first task

Start in a scratch folder:

```bash
mkdir aia_playground
cd aia_playground
aia
```

::: callout Activation
On first launch, aia CLI will prompt you to complete a short activation step before opening the session.
:::

Choose to trust the directory when prompted.

Then paste this task:

```text
Create a file named launch-checklist.md in this folder with a short 3-step launch checklist for a Linux CLI project, then read the file back and suggest one improvement.
```

Approve the plan when aia CLI asks to proceed.

You should see aia CLI create `launch-checklist.md`, read it back, and continue with one follow-up suggestion.

When the task finishes, you can confirm the result yourself:

```bash
cat launch-checklist.md
```

You should have a file on disk with three checklist items, plus a suggested improvement in the session output.

When you are done, type `/exit` to leave the session. You can also type `/help` at any point to see built-in commands and shortcuts.

## Try one more task

Use the same folder and ask for a slightly more practical edit:

```text
Open launch-checklist.md, add a fourth item about writing release notes, and then show me the updated file.
```

At that point you will have seen aia CLI create a file, inspect it, modify it, and show the updated result in the same session.

## Next steps

- [About aia CLI](about-aia-cli.md) — understand the core concepts
- [Use interactive mode](../how-to/use-interactive-mode.md) — get more out of a session
- [Run a task](../how-to/run-a-task.md) — see the execution flow in more detail
- [CLI commands reference](../reference/cli-commands.md) — browse the full command set
