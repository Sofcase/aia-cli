# Environment variables

## AI provider keys

These variables configure which AI providers are available. aia CLI only shows models for providers that have a key set.

| Variable | Required | Description |
|---|---|---|
| `GOOGLE_API_KEY` | No | Enables Google Gemini models |
| `OPENAI_API_KEY` | No | Enables OpenAI GPT models |
| `ANTHROPIC_API_KEY` | No | Enables Anthropic Claude models |
| `OPENROUTER_API_KEY` | No | Enables OpenRouter (multi-provider gateway) |

At least one of the above must be set, or Ollama must be running, for the agent to function.


## Local inference

| Variable | Default | Description |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Base URL used when aia CLI connects to an Ollama server. |


## Authentication

| Variable | Default | Description |
|---|---|---|
| `AIA_AUTH_URL` | `https://api.aia.example.com` | Base URL for the aia authentication backend. |


## Logging

| Variable | Default | Description |
|---|---|---|
| `AIA_LOG_LEVEL` | `WARNING` | Logging level used when `logging.level` is not set in `~/.aia/config.yaml` |
| `AIA_LOG_FILE` | none | Rotating log file path used when `logging.file` is not set in `~/.aia/config.yaml` |
