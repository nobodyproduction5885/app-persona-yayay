# ${class_name}

This package was generated via `scripts/scaffold.py extension-package ${package}`.
It contains a fully wired extension class ready for metrics, tracing, and
event emission.

## Quick Start

1. Enable the extension by adding `${module_path}` to the `EXTENSIONS`
   environment variable.
2. Run `python manage.py extension_catalog --format table` to verify the
   extension is registered.
3. Tail the logs to observe the `${event_name}` observability event emitted
   during bootstrap.

## Telemetry Expectations

- Metrics registry key: `${key}`
- Observability event: `${event_name}`

Extend `extension.py` with domain-specific logic, emit additional metrics via
`context.metrics`, and publish lifecycle events with `context.events.emit()`.

