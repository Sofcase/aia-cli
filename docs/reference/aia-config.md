# Config

aia CLI ships with built-in defaults. To customize behavior, use the user-level config file:

- `~/.aia/config.yaml` 

## Models

Use model config to choose a default model and control which models appear in the selector.

The built-in defaults live in `src/aia/config/models.yaml`. Your user config overlays those defaults at the provider level.

### Format

```yaml
models:
  default:
    provider: <string>
    name: <string>

  <provider>:
    - name: <string>
      description: <string>
      temperature: <number>
      max_tokens: <integer>
      top_p: <number>
      reasoning_level: <string>
```

When you list a provider in your config, it **completely replaces** the built-in list for that provider. Providers you do not mention continue to use the built-in defaults.

---

### Fields

### `models.default`

Sets the model aia CLI selects on startup.

```yaml
models:
  default:
    provider: openai
    name: gpt-5.4-mini
```

| Field | Type | Description |
|---|---|---|
| `provider` | string | One of: `google`, `openai`, `anthropic`, `openrouter`, `ollama` |
| `name` | string | Model name as defined in the provider list |

If `default` is not set, aia CLI picks the first available model based on which API keys are present, in this order: Google → OpenAI → Anthropic → OpenRouter → Ollama.

---

### `models.<provider>`

A list of models for a specific provider. Each entry has:

| Field | Type | Required | Description |
|---|---|---|---|
| `name` | string | Yes | Model identifier used when making API calls |
| `description` | string | No | Human-readable label shown in the `/models` menu |
| `temperature` | number | No | Default sampling temperature for this model |
| `max_tokens` | integer | No | Default maximum output tokens for this model |
| `top_p` | number | No | Default nucleus sampling value for this model |
| `reasoning_level` | string | No | Reasoning intensity hint. Supported values: `low`, `medium`, `high`, `xhigh` |

```yaml
models:
  openai:
    - name: gpt-5.4-mini
      description: Balanced performance and cost
      temperature: 0.3
      max_tokens: 8192
    - name: gpt-5.5
      description: Latest and most capable GPT model
      reasoning_level: medium
      top_p: 0.9
```

Inference settings are resolved per knob, not as an all-or-nothing block. Precedence is:

1. Agent frontmatter, when present, for `temperature` and `reasoning_level`
2. `~/.aia/config.yaml`
3. Built-in defaults from `src/aia/config/models.yaml`
4. Provider defaults when a value is still unset

Provider support for `reasoning_level`:

- OpenAI: translated to provider reasoning effort
- Anthropic: translated to thinking budget tokens
- Google: ignored
- OpenRouter: ignored
- Ollama: ignored

Providers supported in `models` are `google`, `openai`, `anthropic`, `openrouter`, and `ollama`.

For a step-by-step guide to choosing a default model and editing this config, see [Configure models](../how-tos/configure-models.md).

## Logging

Logging is also configured through `~/.aia/config.yaml`, using the `logging` section, and can be overridden with environment variables for one-off runs.

For the full logging reference, supported fields, precedence rules, and troubleshooting guidance, see [Logging reference](logging.md).