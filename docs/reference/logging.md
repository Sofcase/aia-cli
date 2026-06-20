# Logging reference

## How logging works

For each CLI session, aia CLI configures:

- a stderr log handler
- an optional rotating log file handler

If you do not configure logging, aia CLI logs at `WARNING` level and does not write a log file.

## Configuration sources

Logging can be configured in two places:

| Source | Keys |
|---|---|
| `~/.aia/config.yaml` | `logging.level`, `logging.file`, `logging.format` |
| Environment variables | `AIA_LOG_LEVEL`, `AIA_LOG_FILE`, `AIA_LOG_FORMAT` |

Precedence is per key:

1. `logging.level`, `logging.file`, or `logging.format` in `~/.aia/config.yaml`
2. `AIA_LOG_LEVEL`, `AIA_LOG_FILE`, or `AIA_LOG_FORMAT`
3. Built-in defaults

That means a config file can override the log level while an environment variable still supplies the log file path, or the other way around.

## Configure logging in `~/.aia/config.yaml`

Add a `logging` section to your user config:

```yaml
logging:
  level: INFO
  file: ~/.aia/aia.log
```

Supported fields:

| Field | Type | Default | Description |
|---|---|---|---|
| `level` | string | `WARNING` | Minimum log level written to stderr and any configured log file |
| `file` | string | none | Optional path for a rotating log file |
| `format` | string | see below | Python `logging` format string |

Accepted `level` values are the standard Python logging levels: `DEBUG`, `INFO`, `WARNING`, `ERROR`, and `CRITICAL`.

If `file` points to a directory that does not exist yet, aia CLI creates the parent directories automatically.

## Configure logging with environment variables

For one-off sessions, use environment variables instead of editing the config file.

```bash
export AIA_LOG_LEVEL=DEBUG
export AIA_LOG_FILE=~/.aia/aia.log
export AIA_LOG_FORMAT='%(asctime)s %(levelname)s %(name)s %(message)s'
aia
```

These variables are only used when the corresponding key is not set in `~/.aia/config.yaml`.

## Log destinations

### Stderr

aia CLI always attaches a stderr handler. This is the default destination when no log file is configured.

Example:

```bash
AIA_LOG_LEVEL=INFO aia
```

## Log format

Each log line uses this format by default:

```text
TIMESTAMP LEVEL logger.name message
```

Example:

```text
2026-03-29T14:32:01 WARNING aia.config.loader Failed to load config file /home/user/.aia/config.yaml
```

The format string uses standard [Python `logging` format attributes](https://docs.python.org/3/library/logging.html#logrecord-attributes). You can override it in `~/.aia/config.yaml`:

```yaml
logging:
  format: '%(asctime)s %(levelname)s %(name)s %(message)s'
```

Or for a single session:

```bash
export AIA_LOG_FORMAT='%(levelname)s %(message)s'
```

## Common examples

### Enable debug logs for one run

```bash
AIA_LOG_LEVEL=DEBUG aia
```

### Keep a persistent log file

```yaml
logging:
  level: INFO
  file: ~/.aia/aia.log
```

### Log only errors to a file

```yaml
logging:
  level: ERROR
  file: /var/log/aia/aia.log
```

## Troubleshooting with logs

When aia behaves unexpectedly, the fastest way to see what happened is to rerun the same action with logging enabled and inspect the output immediately.

### Save logs to a file

If you want to inspect a longer session after it ends, write the same output to a file too:

```bash
AIA_LOG_LEVEL=DEBUG AIA_LOG_FILE=~/.aia/aia.log aia
```

Then reproduce the problem and inspect the file:

```bash
tail -n 50 ~/.aia/aia.log
```

### What to look for

#### Config loading problems

If aia CLI cannot read your config file, the logger records a warning from `aia.config.loader`.

Example:

```text
WARNING aia.config.loader Failed to load config file /home/user/.aia/config.yaml
```

Check for:

- invalid YAML syntax
- wrong file path
- unreadable file permissions

#### Startup issues

If aia fails early, rerun with `INFO` first:

```bash
AIA_LOG_LEVEL=INFO aia
```

If that is not enough, rerun with `DEBUG`.

#### Reproducible session problems

When a problem only appears after several steps, write logs to a file so you can review the full sequence after the session ends.

```bash
AIA_LOG_LEVEL=DEBUG AIA_LOG_FILE=~/.aia/aia.log aia
tail -f ~/.aia/aia.log
```

## Choose the right log level

| Level | When to use it |
|---|---|
| `DEBUG` | Deep troubleshooting and reproducing a bug |
| `INFO` | General visibility into session behavior |
| `WARNING` | Default. Only unexpected but non-fatal conditions |
| `ERROR` | Failures you want to capture with minimal noise |
| `CRITICAL` | Severe failures only |

