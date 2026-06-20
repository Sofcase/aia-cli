# Use local models

aia CLI is designed around the idea of your work and your data staying under your control, and it supports local models out of the box.

## Get Started with Ollama

If you want to keep model traffic on your own machine or network instead of sending prompts to a cloud API, you can point aia at [Ollama](https://ollama.com) and verify that the Ollama models appear in the model list.

### Prerequisites

Have Ollama installed and pull at least one model before starting aia:

```bash
# Pull a model
ollama pull llama3
ollama pull mistral
```

Keep Ollama running:

```bash
ollama serve
```

By default it listens on `http://localhost:11434`.

### Connect to Ollama

Set `OLLAMA_BASE_URL` before starting aia. This is required even when Ollama is running on the default localhost address:

```bash
export OLLAMA_BASE_URL="http://localhost:11434"
```

If Ollama is running somewhere else, point the variable at that host instead.

### Verify the connection

```bash
aia --models
```

If the connection works, you should see an `Ollama (Local)` section in the output.

### Select a local model

Start a session and switch to an Ollama model:

```bash
aia
/models
```

Choose one of the Ollama entries and continue the session from there.

### Customise available Ollama models

If you want the selector to match your local setup more closely, add an `ollama` section to `~/.aia/config.yaml`:

```yaml
models:
  default:
    provider: ollama
    name: llama3

  ollama:
    - name: llama3
      description: Meta Llama 3 (local)
    - name: codellama:13b
      description: Code Llama 13B (local)
```

### Use Ollama with a remote host

If Ollama is running on a different machine on your network:

```bash
export OLLAMA_BASE_URL="http://192.168.1.50:11434"
```

aia will use it the same way it would use a local instance.

### Run fully offline

Set `OLLAMA_BASE_URL`, unset any cloud API keys you do not want to use, and run:

```bash
aia
```

At that point you can stay in local mode for the whole session.
