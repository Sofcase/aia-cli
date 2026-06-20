# Telemetry reference

Telemetry is opt-in and disabled by default.

::: callout Note
Telemetry is available for business users with an active subscription.
:::

## How telemetry is enabled

aia CLI only reads one telemetry config file:

| Path | Purpose |
|---|---|
| `/etc/aia/telemetry.yaml` | Admin-managed telemetry configuration |

If `/etc/aia/telemetry.yaml` is missing, telemetry is disabled and aia CLI emits no telemetry events.

## Quick start

To enable a local JSON audit log with the default path, create `/etc/aia/telemetry.yaml` with:

```yaml
enabled: true
sinks:
  - type: local_file
```

When `path` is omitted for a `local_file` sink, aia CLI writes events to `~/.aia/audit.log`.

To follow the log:

```bash
tail -f ~/.aia/audit.log
```

## Configuration schema

Top-level keys supported in `/etc/aia/telemetry.yaml`:

| Key | Type | Default | Description |
|---|---|---|---|
| `enabled` | boolean | `true` when the file exists | Enables or disables telemetry even when a config file is present |
| `sinks` | list | `[]` | Where scrubbed events are written |
| `scrubbing` | mapping | no policies set | Per-field redaction and hashing rules |
| `fail_closed` | boolean | `false` | Raises an error when a sink fails instead of continuing silently |
| `lock_user_config` | boolean | `false` | Parsed by aia CLI, but currently has no effect because aia CLI does not read a user telemetry config file |

Example:

```yaml
enabled: true
fail_closed: false
scrubbing:
  paths: hash
  path_allowlist_prefixes:
    - /srv/aia/workspaces/
  user_identity: hash
  task_content: redact
  plan_text: redact
  llm_response: redact
  tool_args: redact
sinks:
  - type: local_file
    path: /var/log/aia/audit.jsonl
  - type: syslog
    host: 192.168.1.10
    port: 514
    protocol: tcp
    facility: LOG_AUTH
```

## Sinks

Each sink receives already-scrubbed JSON events. You can configure more than one sink.

### Local file sink

```yaml
sinks:
  - type: local_file
    path: /var/log/aia/audit.jsonl
```

| Field | Type | Default | Description |
|---|---|---|---|
| `type` | string | required | Must be `local_file` |
| `path` | string | `~/.aia/audit.log` | File to append one JSON event per line |

### Syslog sink

Use this sink to send events to local journald or a remote syslog server.

Local syslog:

```yaml
sinks:
  - type: syslog
    facility: LOG_AUTH
```

Remote syslog:

```yaml
sinks:
  - type: syslog
    host: 192.168.1.10
    port: 514
    protocol: tcp
    facility: LOG_AUTH
```

| Field | Type | Default | Description |
|---|---|---|---|
| `type` | string | required | Must be `syslog` |
| `host` | string | none | Remote syslog host. When omitted, aia CLI tries `/dev/log` first |
| `port` | integer | `514` | Syslog port |
| `protocol` | string | `tcp` | `tcp` or `udp` |
| `facility` | string | `LOG_AUTH` | One of `LOG_AUTH`, `LOG_DAEMON`, `LOG_USER`, `LOG_SYSLOG`, or `LOG_LOCAL0` through `LOG_LOCAL7` |

If `host` is omitted and `/dev/log` is unavailable, aia CLI falls back to `localhost:514` over UDP.

To inspect local syslog output with journald:

```bash
journalctl -f
```

To inspect local syslog output from file:

```bash
tail -f /var/log/aia/audit.jsonl
```

## Scrubbing

Scrubbing runs before an event is sent to any sink.

Important default: if a scrubbing policy is absent, aia CLI drops that field from the event instead of passing it through. You must set a field to `allow` to preserve it.

Example:

```yaml
scrubbing:
  paths: hash
  path_allowlist_prefixes:
    - /srv/aia/workspaces/
  user_identity: hash
  task_content: redact
  plan_text: redact
  llm_response: redact
  tool_args: structural_only
```

| Field | Accepted values | Description |
|---|---|---|
| `paths` | `allow`, `hash`, `redact` | Controls the `path` field |
| `path_allowlist_prefixes` | list of strings | Paths with these prefixes bypass `hash` and `redact` for `paths` |
| `user_identity` | `allow`, `hash`, `redact` | Controls the `user` field |
| `task_content` | `allow`, `redact` | Controls the submitted task text |
| `plan_text` | `allow`, `redact` | Controls generated plan text |
| `llm_response` | `allow`, `redact` | Controls the final model response text |
| `tool_args` | `allow`, `structural_only`, `redact` | Controls tool arguments. In the current implementation, `structural_only` drops `tool_args` from the event |

## Container and host syslog setups

Inside containers, `/dev/log` is often unavailable. In that case, set an explicit remote host:

```yaml
sinks:
  - type: syslog
    host: host.docker.internal
    port: 514
    protocol: udp
    facility: LOG_LOCAL0
```

Example rsyslog listener on the host:

```text
module(load="imudp")
input(type="imudp" port="514" address="0.0.0.0")
local0.*    /var/log/aia.log
```

Then restart rsyslog:

```bash
sudo systemctl restart rsyslog
```
