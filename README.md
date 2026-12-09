<p align="center">
  <img src="assets/aia-os-logo.svg" alt="aia CLI logo" width="80">
  <br>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.11+-blue.svg" alt="Python 3.11+"></a>
  <a href="https://github.com/Sofcase/aia-cli/releases/latest"><img src="https://img.shields.io/github/v/release/Sofcase/aia-cli" alt="Latest release"></a>
</p>

# aia CLI

> A general-purpose Intelligent AI agent.



`aia CLI` is designed for Unix-like systems, including Linux and macOS. It can inspect files, propose a plan, ask for approval, and complete real tasks inside a directory you trust.

## Requirements

- A Unix-like system such as Linux or macOS
- Python 3.11 or higher
- `pip3` and `curl`

## Install

```bash
curl -sSL https://raw.githubusercontent.com/sofcase/aia-cli/main/install.sh | bash
source ~/.bashrc  # or ~/.zshrc
aia --version
```

## Connect a model

Set one provider before starting:

```bash
export GOOGLE_API_KEY="your-key"
export OPENAI_API_KEY="your-key"
export ANTHROPIC_API_KEY="your-key"
export OPENROUTER_API_KEY="your-key"
```

If you want to stay local, see [docs/how-to/use-local-models.md](docs/how-to/use-local-models.md).

Confirm models with:

```bash
aia --models
```


## First session

For the full guided setup and first-run flow, see [docs/get-started/quickstart.md](docs/get-started/quickstart.md).


## Development

```bash
git clone https://github.com/bizcodepub/aia-cli.git
cd aia-cli
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"
```

Build a wheel without bumping the version:

```bash
python build.py --no-bump
```


## License

See [docs/faq/why-this-license.md](docs/faq/why-this-license.md), [LICENSE.md](LICENSE.md), and [LICENSE_EE.md](LICENSE_EE.md).