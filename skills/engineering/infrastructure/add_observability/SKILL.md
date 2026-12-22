---
name: add_observability
description: >
  Instrument a service with structured logs, golden-signal metrics, traces and
  OpenTelemetry, and define SLOs with burn-rate alerts. Use when a service
  has no monitoring, an outage was hard to explain, or alerts are noisy.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/infrastructure/observability.md
  - ../../../../wiki/engineering/infrastructure/reliability_and_slos.md
external: []
---

# Add Observability

**Use this when:** a service needs logs, metrics, traces or alerts, or its alerts need to be reworked around user impact.

## Rules
- **Logs:** one structured (JSON) event per line to stdout, stable field names, a `trace_id` field on every request-scoped line. The platform collects them.
- **Never log** secrets, tokens, passwords, full card numbers or whole request bodies.
- **Metrics:** the four golden signals on every service: latency, traffic, errors, saturation. Record latency of failed requests separately from successful ones.
- **Metric labels have bounded values** (route template, status class, method). Never a user ID, email, session ID or raw URL.
- **Names:** base units (`_seconds`, `_bytes`); counters end in `_total`; a counter never holds a value that can decrease (use a gauge).
- **Traces:** propagate the W3C `traceparent` header on every inbound and outbound HTTP call; use the OpenTelemetry instrumentation for the HTTP framework and client.
- **Ship through an OpenTelemetry Collector** (receiver, processors, exporter, enabled in `service.pipelines`), not straight from every service to the backend.
- **SLOs:** one to three per service, from the user's view (request availability, latency). Target below 100%.
- **Alert on symptoms** (error budget burn), not on causes (CPU). Every page has a runbook link and an owner.
- **Monitor the things that expire:** certificate expiry, backup success age, disk space.

## Steps
1. Inventory what exists: where do logs go, what dashboards exist, what pages today.
2. Add the logging setup once, at startup; add `trace_id` and `route` to request logs.
3. Add the HTTP middleware that records request count, error count and a duration histogram.
4. Add OpenTelemetry: set `OTEL_EXPORTER_OTLP_ENDPOINT` (default `http://localhost:4318` for HTTP, `http://localhost:4317` for gRPC) and `OTEL_SERVICE_NAME`.
5. Deploy a Collector next to the service; check the config with `otelcol validate --config=<file>`; start with a `debug` exporter to prove data arrives, then switch to the real backend.
6. Define the SLO and compute its budget: `(1 - SLO) x window`. For 99.9% over 30 days that is 43.2 minutes of full outage.
7. Add multi-window burn-rate alerts. The SRE Workbook's starting point for a 99.9% SLO over 30 days: page at burn rate 14.4 (1 hour) or 6 (6 hours), ticket at burn rate 1 (3 days). Derive new numbers if the SLO or window differs.
8. Build one dashboard: golden signals, recent deploys, dependency errors. Link it from the alert.
9. Test the alert: induce a failure in staging and see the page arrive.

## Decisions
- If a metric would need a high-cardinality label → put that detail in logs or traces instead.
- If traffic is low (nights, small user base) → burn-rate alerts misfire; widen windows or add a synthetic probe.
- If logging cost climbs → lower levels, sample noisy events and set retention before dropping fields.
- If the team is small → logs plus the four metrics plus one SLO beats a full tracing rollout; add traces when a request crosses two services.
- If the logs must also catch attacks (sign-ins, access denials, admin actions) → also [security_logging](../../../defensive_security/detection_and_monitoring/security_logging/SKILL.md).
- If unsure → grill the maintainer.
