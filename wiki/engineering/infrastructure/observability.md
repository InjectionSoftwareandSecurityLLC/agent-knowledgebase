---
title: Observability
summary: What logs, metrics and traces each answer, how to instrument a service so a failure can be explained from the outside, and how OpenTelemetry and its Collector fit together.
sensitivity: public
skills:
  - ../../../skills/engineering/infrastructure/add_observability/SKILL.md
  - ../../../skills/engineering/infrastructure/run_incident/SKILL.md
external: []
last_verified: 2026-12-11
---

# Observability

> **In short:** A system is observable when its emitted telemetry is enough to explain a problem nobody anticipated. Emit structured logs for events, metrics for rates and levels, and traces for the path of one request, and carry a trace ID through all three. OpenTelemetry is the vendor-neutral way to produce and ship that data.

OpenTelemetry's own primer describes the goal: to handle novel problems nobody anticipated, and to answer the question of why something is happening. For that, application code must emit signals such as traces, metrics and logs, and it is properly instrumented when developers do not need to add more instrumentation to troubleshoot an issue.[^primer]

## What each signal is for

| Signal | Answers | Shape |
|---|---|---|
| Metrics | Is something wrong, and how big is it? | Aggregated numbers over time: error rate, CPU use, request rate[^primer] |
| Logs | What happened in this event? | A recording of an event[^signals] |
| Traces | Where did this request spend its time? | The path of a request through the application[^signals] |

Metrics are cheap to store and good for alerting. Logs hold detail. Traces connect the two across services. OpenTelemetry lists baggage (contextual information passed between signals) alongside these, and profiles (code-level resource use) as further signals.[^signals]

## Metrics

Prometheus, the most common open-source metrics system, defines the types you will use. A counter is cumulative and only increases or resets to zero on restart, such as requests served or errors; do not use one for a value that can decrease, such as running processes. A gauge is a single value that goes up and down, such as memory in use or concurrent requests.[^types]

What to measure first: Google's SRE book gives four golden signals for a user-facing system: latency, traffic, errors and saturation. It adds that you should distinguish the latency of successful requests from that of failed ones, because counting fast errors in overall latency can give misleading numbers.[^sre] Instrument those four on every service before anything exotic.

The trap is label cardinality. Every unique combination of label key-value pairs is a new time series, and Prometheus's naming guidance says not to use labels for dimensions with many values, such as user IDs or email addresses.[^naming] A `user_id` label on a request counter is the standard way to bring a metrics server to its knees. Put per-user detail in logs or traces instead. The same page says to use base units, such as seconds, in names.[^naming]

## Logs

Write one structured event per line, with stable field names, to standard output, and let the platform collect it (see [Linux services and systemd](linux_services_and_systemd.md) for the journal). Include the trace ID so a log line can be joined to its trace.

<!-- check: run -->
```python
import json
import logging
import sys


class JsonFormatter(logging.Formatter):
    def format(self, record):
        entry = {"level": record.levelname, "msg": record.getMessage()}
        entry.update(getattr(record, "fields", {}))
        return json.dumps(entry, sort_keys=True)


handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(JsonFormatter())
log = logging.getLogger("checkout")
log.addHandler(handler)
log.setLevel(logging.INFO)

trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"  # from the incoming traceparent
log.info("payment declined", extra={"fields": {
    "trace_id": trace_id, "route": "/pay", "status": 402}})
```

<!-- check: output -->
```text
{"level": "INFO", "msg": "payment declined", "route": "/pay", "status": 402, "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736"}
```

Never log secrets, tokens, full card numbers or whole request bodies. Decide what is personal data before it lands in a system with a long retention.

## Traces and propagation

A span is a unit of work or operation, and spans are the building blocks of a trace.[^traces] For a trace to cross service boundaries, each service must pass the context on. The W3C Trace Context standard defines the `traceparent` header for that: a version, a 16-byte trace ID, an 8-byte parent ID and trace flags, as lowercase hex separated by dashes.[^w3c] A trace ID or parent ID of all zeros is invalid, and receivers must ignore such a header.[^w3c] Most OpenTelemetry instrumentation for HTTP clients and servers reads and writes it for you, as long as you enable it.

## OpenTelemetry and the Collector

OpenTelemetry provides APIs, SDKs and a wire protocol (OTLP). An SDK's OTLP exporter defaults to `http://localhost:4318` for OTLP over HTTP and `http://localhost:4317` for OTLP over gRPC, and `OTEL_EXPORTER_OTLP_ENDPOINT` overrides it.[^otlp] The Collector is a vendor-agnostic way to receive, process and export telemetry.[^collector] Its configuration has four classes of pipeline components, receivers, processors, exporters and connectors, and each must be enabled in a pipeline in the `service` section to take effect.[^collectorconfig]

```yaml
receivers:
  otlp:
    protocols:
      grpc:
      http:

processors:
  batch:

exporters:
  debug:

service:
  pipelines:
    traces:
      receivers: [otlp]
      processors: [batch]
      exporters: [debug]
```

As a deployment judgement, run a Collector next to the application (or per node) so the app sends to a nearby address and the Collector deals with batching, retries and the destination. Swapping the backend then means editing the Collector, not redeploying every service. The `debug` exporter is for checking that data arrives; replace it with your backend's exporter.

The Collector configuration can be checked with `otelcol validate --config=FILE`.[^collectorconfig]

## What bites

- **High-cardinality labels** on metrics.
- **Alerting on causes, not symptoms.** Page on user-visible failure, such as errors and latency, and use the detail for diagnosis. See [reliability and SLOs](reliability_and_slos.md).
- **No trace ID in logs**, so the three signals cannot be joined.
- **Unbounded logging** that costs more than the service. Sample, set levels, and set retention.
- **Dashboards nobody opens in an incident.** Build the one that [incident response](incident_response.md) needs: the golden signals per service and recent deploys.
- **Observing only the app.** Certificate expiry, disk space and backup success need monitoring too; see [reverse proxies and TLS](reverse_proxies_and_tls_certificates.md) and [backups and recovery](backups_and_recovery.md).

**Defending it in operation:** [Security Logging and Monitoring](../../defensive_security/detection_and_monitoring/security_logging_and_monitoring.md) (Defensive Security).

## References

[^primer]: OpenTelemetry Authors, *Observability primer*, OpenTelemetry documentation. https://opentelemetry.io/docs/concepts/observability-primer/ (accessed 2026-12-11).
[^signals]: OpenTelemetry Authors, *Signals*, OpenTelemetry documentation. https://opentelemetry.io/docs/concepts/signals/ (accessed 2026-12-11).
[^types]: Prometheus Authors, *Metric types*, Prometheus documentation. https://prometheus.io/docs/concepts/metric_types/ (accessed 2026-12-11).
[^naming]: Prometheus Authors, *Metric and label naming*, Prometheus documentation. https://prometheus.io/docs/practices/naming/ (accessed 2026-12-11).
[^sre]: Rob Ewaschuk, *Monitoring Distributed Systems*, in *Site Reliability Engineering*, Google. https://sre.google/sre-book/monitoring-distributed-systems/ (accessed 2026-12-11).
[^traces]: OpenTelemetry Authors, *Traces*, OpenTelemetry documentation. https://opentelemetry.io/docs/concepts/signals/traces/ (accessed 2026-12-11).
[^w3c]: W3C, *Trace Context*, W3C Recommendation. https://www.w3.org/TR/trace-context/ (accessed 2026-12-11).
[^otlp]: OpenTelemetry Authors, *OpenTelemetry Protocol Exporter*, OpenTelemetry specification. https://opentelemetry.io/docs/specs/otel/protocol/exporter/ (accessed 2026-12-11).
[^collector]: OpenTelemetry Authors, *Collector*, OpenTelemetry documentation. https://opentelemetry.io/docs/collector/ (accessed 2026-12-11).
[^collectorconfig]: OpenTelemetry Authors, *Configuration*, OpenTelemetry Collector documentation. https://opentelemetry.io/docs/collector/configuration/ (accessed 2026-12-11).
