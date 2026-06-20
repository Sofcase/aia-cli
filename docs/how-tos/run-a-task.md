# Run a task

Task mode is a good fit for automatic workflows and for times when you already know what you want and do not need an [interactive session](use-interactive-mode.md).

## Run one task and exit

Use `--prompt` when you already know the exact request:

```bash
aia --prompt "Summarize the auth flow"
```

or:

```bash
aia -p "Summarize the auth flow"
```

You can also pipe a prompt through standard input without any flag:

```bash
echo "Draft a short three-bullet checklist for preparing a CLI tool release" | aia
```

This is the simplest way to use aia in shell scripts or one-off workflows.

## Run batch mode from a prompt file

Use batch mode when you want one output file for several independent prompts.

Create a file with one prompt per line:

```text
Draft a short to-do list for planning a weekend trip
Turn that into a packing checklist
Write a one-paragraph reminder message based on the checklist
```

Run batch mode:

```bash
aia --input prompts.txt --output results.txt
```

Batch mode processes prompts in order and writes each prompt with its response to the output file.

::: callout Note
If you pass both `--input` and `--prompt` in the same command, `--input` takes precedence and the `--prompt` value is ignored. Use one or the other.
:::


## What batch mode does well

Batch mode works well when each prompt stands on its own.

For example:

1. Draft a short to-do list for a busy week
2. Turn that into a daily checklist
3. Write a short reminder message based on the checklist
4. Save all results in one output file

This works because aia reads one prompt per line and runs each prompt in order.

## What batch mode does not do

Batch mode is not a multi-step workflow engine.

Each prompt runs in its own fresh thread, so later prompts do not automatically receive the output from earlier prompts. That means this pattern is reliable:

1. Draft a short to-do list for grocery shopping
2. Draft a separate checklist for cleaning the house
3. Write a short reminder message for paying a bill
4. Review the combined output file

This pattern is not reliable:

1. Generate a plan
2. Refine the previous result
3. Use the result from step 2 to write a final document

Choose batch mode when each prompt stands alone. Choose interactive mode when the next step depends on the previous result.
