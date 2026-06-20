# Tools

Tools are what let aia do work instead of only talking about it.

Without tools, an AI session can only suggest what you should do next. With tools, aia CLI can inspect the working directory, read files, search for content, write changes, and help carry a task forward.

For example, you can ask:

```text
Find the markdown files in this folder and group them by topic.
```

That works because aia can use tools to inspect the directory and search the files.

You can also ask:

```text
Open this config file, explain the important settings, and suggest a safer default.
```

That works because aia can read the file directly instead of guessing.

::: callout Note
aia CLI only supports models with tool use. Models that cannot make tool or function calls will not work with aia CLI.
:::

## What tools make possible

Depending on the task, tools let aia:

- read files
- write or update files
- list directory contents
- search by text or file pattern
- preview potentially destructive actions before approval

## Available tools

The exact tools available in a session depend on the current agent. These are the built-in tools available in aia.

| Tool | What it does |
|---|---|
| `read` | Reads the full contents of a file. |
| `write` | Writes text to a file, creating parent folders if needed. |
| `append` | Adds text to the end of a file, or creates the file if it does not exist. |
| `edit` | Replaces exact text inside an existing file. |
| `make_directory` | Creates a directory, including any missing parent folders. |
| `list_directory` | Lists the files and folders in a directory. |
| `file_tree` | Shows a recursive directory tree. |
| `glob` | Finds files by glob pattern such as `*.md` or `**/*.csv`. |
| `grep` | Searches file contents for a literal text string. |
| `copy` | Copies a file or directory to a new destination without overwriting an existing one. |
| `move_to_trash` | Moves a file or directory to the system trash after confirmation. |

::: callout Warning
`--yolo` skips confirmation prompts for the current run. Use it only when you are comfortable letting aia continue without pausing for approval.
:::

## What keeps tools controlled

Tools do not mean unlimited access.

- File actions stay inside the trusted working area
- Restricted paths block common system locations such as `/etc`, `/sys`, and `/bin`
- Destructive actions require confirmation
- Audit logging can record session events to `~/.aia/audit.log`

