# Models

Models are the engine behind the session.

If you ask aia to summarize a note, plan a week, or rewrite a draft, the active model is the system doing that reasoning and generation.

For example, you might start a session like this:

```bash
aia
```

Then ask:

```text
Turn this rough list into a clear plan for the day.
```

If the result is slower than you want, or not strong enough for a harder task, you can switch models during the session with `/models`.

## When models matter

Different models are useful for different kinds of work.

- A faster model is useful for lightweight day-to-day tasks
- A stronger model is useful for planning, analysis, or multi-step writing
- A local model is useful when you want your work to stay on your own machine

## Where models come from

aia can work with hosted providers and local models.

Common setups include:

- Gemini with `GOOGLE_API_KEY`
- OpenAI with `OPENAI_API_KEY`
- Anthropic with `ANTHROPIC_API_KEY`
- OpenRouter with `OPENROUTER_API_KEY`
- Ollama with `OLLAMA_BASE_URL`

Built-in defaults ship in `models.yaml`, and your `~/.aia/config.yaml` can do three things:

- Choose the startup model with `models.default`
- Replace the visible model list for any provider
- Set per-model inference defaults such as `temperature`, `max_tokens`, `top_p`, and `reasoning_level`

The `/models` picker only shows models for providers that are actually configured in your environment.

For example, if you configure OpenAI and Ollama, you can keep a short picker with a fast hosted model, a stronger hosted model, and one local fallback.

For setup and configuration, see [Configure models](../how-tos/configure-models.md) and [Config](../reference/aia-config.md).