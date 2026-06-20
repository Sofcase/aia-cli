# Configure models

The fastest way to understand model configuration is to set one default, open the selector, and see the menu change.

## Set up API keys

aia only shows models for providers that are actually configured. Start by setting the environment variables for the providers you want to use:

```bash
export GOOGLE_API_KEY="your-key"       # Google Gemini
export OPENAI_API_KEY="your-key"       # OpenAI
export ANTHROPIC_API_KEY="your-key"    # Anthropic Claude
export OPENROUTER_API_KEY="your-key"   # OpenRouter
export OLLAMA_BASE_URL="http://localhost:11434"  # Ollama
```

Add these to your `~/.bashrc` or `~/.zshrc` to persist them across sessions.

## Default model

If you do nothing else, aia picks a startup model from the providers you configured.

If you want a predictable startup model, set it explicitly in `~/.aia/config.yaml`:

```yaml
models:
  default:
    provider: openai
    name: gpt-5.4-mini
```

Then start a session:

```bash
aia
```

If that provider is configured, that model will be selected when the session starts.

If `models.default` is not set, aia picks the first available provider in this order: Google, OpenAI, Anthropic, OpenRouter, then Ollama.

## Customise the model list

Create or edit `~/.aia/config.yaml` to decide which models appear in `/models`. You only need to specify the providers you want to change.

```yaml
models:
  default:
    provider: openai
    name: gpt-5.4-mini

  openai:
    - name: gpt-5.4-mini
      description: Balanced performance and cost
      temperature: 0.3
      max_tokens: 8192
    - name: gpt-5.5
      description: Latest and most capable GPT model
      reasoning_level: medium
      top_p: 0.9

  anthropic:
    - name: claude-3-opus-20240229
      description: Most capable Claude model
      max_tokens: 4096

  ollama:
    - name: gemma4:e2b
      description: Gemma 4 E2B (local)
      temperature: 0.3
    - name: qwen3.5:4b
      description: Qwen 3.5 4B (local)
```

When you specify a provider, its list completely replaces the defaults for that provider.

In addition to `name` and `description`, each model entry can set inference defaults:

- `temperature`
- `max_tokens`
- `top_p`
- `reasoning_level`

`reasoning_level` is applied for OpenAI and Anthropic models. For Google, OpenRouter, and Ollama, the value is ignored.

## Switch models during a session

Open the selector in interactive mode:

```
/models
```

If you trimmed the config down to two OpenAI models and one Ollama model, those are the only entries you will see.

The selector only shows providers that are configured. If a provider has no credentials or local endpoint configured, its models stay hidden even if they are present in `config.yaml`.

## Supported providers

| Provider key | Description |
|---|---|
| `google` | Google Gemini models |
| `openai` | OpenAI GPT models |
| `anthropic` | Anthropic Claude models |
| `openrouter` | Multi-provider gateway — use model IDs like `openai/gpt-4-turbo` |
| `ollama` | Local models running on Ollama |

For the full config format and field reference, see [Config](../reference/aia-config.md).
