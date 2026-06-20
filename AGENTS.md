# General
- In all conversations sacrifice grammar for being concise.

# Product Positioning
- Aia CLI is not only a coding tool.
- Aia CLI is a general-purpose AI CLI for workflows, automation, task execution, system interaction, and other agent-driven work.
- When writing docs, prompts, UX copy, or product language, avoid describing aia CLI as primarily a coding assistant unless the surrounding context is specifically about software development use cases.
- Branding should present the app name as `aia CLI`.
- Use `aia CLI` consistently in docs, prompts, UX copy, and product surfaces unless a technical constraint requires different casing.

# Codiing Standards
All code must meet the standards enforced by the following libraries
- Black - Formatting
- Ruff - Linting


# Core Libraries
The capabilities of this application depends on the following libariries. 
- Langgraph
- Rich
- Textual

## Best Practices
Consult the code base and documentation of these libraries:
- to check native functionality first before creating your own logic
- to clarify implementation details and api

# Copyright Headers
All `.py` files under `src/` and `tests/` must include a copyright header as the first lines of the file:

```python
# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.
```

EE-specific files under `src/aia/ee/` must reference the EE license instead:

```python
# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE_EE file in the project root.
```

# Key directories
- Project Memory: `.github/project_memory`
- User Documentation: `docs`

# Running Tests
Always use `uv run pytest` to run tests. Never use `python -m pytest` or `pytest` directly.

```bash
uv run pytest                        # full suite
uv run pytest tests/test_foo.py -x -q  # targeted
```

# Running the App (Live Testing)
- The app requires an activation token on first run or after token expiry. Prompt user to provide activation token before starting app, i.e. `uv run aia`

- Always set `AIA_AUTH_URL` and `OLLAMA_BASE_URL` when starting the TUI locally:

```bash
AIA_AUTH_URL=http://localhost:8000 OLLAMA_BASE_URL=http://localhost:11434 uv run aia
```
- Provide activation token when prompted






