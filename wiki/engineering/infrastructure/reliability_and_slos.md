---
title: Reliability and SLOs
summary: How to turn "it should be reliable" into a measurable target, what an error budget is for, and how to alert on budget burn instead of on every blip.
sensitivity: public
skills:
  - ../../../skills/engineering/infrastructure/add_observability/SKILL.md
  - ../../../skills/engineering/infrastructure/run_incident/SKILL.md
external: []
last_verified: 2026-12-11
---

# Reliability and SLOs

> **In short:** Pick a few measurements of what users experience (SLIs), set a target for each (an SLO) below 100%, and treat the gap between the target and perfect as an error budget you may spend on change. Alert when the budget is burning fast, not whenever a metric twitches.

## Why not 100%

Google's SRE book argues that past a certain point, increasing reliability is worse for a service and its users rather than better. Extreme reliability limits how fast features can be developed and delivered, and an incremental improvement in reliability may cost a hundred times more than the previous one.[^risk] So reliability is a decision about how much failure is acceptable, made on purpose, rather than a goal to maximise.

## SLI, SLO, SLA

The terms are often confused, so the definitions matter.

- An **SLI** (service level indicator) is a carefully defined quantitative measure of some aspect of the service level provided, such as request latency, error rate or availability.[^slo]
- An **SLO** (service level objective) is a target value or range of values for a service level measured by an SLI.[^slo]
- An **SLA** (service level agreement) is an explicit or implicit contract with users that includes consequences of meeting or missing the SLOs. The SRE book's test for telling the two apart: ask what happens if the SLOs are not met, and if there is no explicit consequence, you are almost certainly looking at an SLO.[^slo]

Good SLIs measure the service from the user's side. The book notes that client-side latency is often more relevant, though sometimes only a server-side proxy is available.[^slo] A request-based availability SLI, the fraction of well-formed requests that succeed, is the usual first choice.[^slo]

Two cautions from the same chapter: don't pick a target merely because it matches current performance, and choose just enough SLOs to cover your system's attributes. If you can't ever win a conversation about priorities by quoting an SLO, it's probably not worth having.[^slo]

## The error budget

Because 100% is the wrong target, the SRE book proposes an error budget: a rate at which the SLOs can be missed, tracked on a daily or weekly basis.[^slo] The gap between the SLO violation rate and the budget is an input to deciding when to roll out new releases.[^slo] This turns an argument about caution versus speed into a shared number. While budget remains, ship; when it is spent, put the work into reliability.

Arithmetic is worth doing once. A 99.9% SLO over 30 days leaves a budget of 0.1% of requests.

<!-- check: run -->
```python
MINUTES_PER_DAY = 24 * 60


def budget_minutes(slo: float, days: int) -> float:
    """Minutes of full downtime a request-based SLO allows over the window."""
    return (1 - slo) * days * MINUTES_PER_DAY


def burn_rate(error_ratio: float, slo: float) -> float:
    """How many times faster than 'exactly on budget' errors are arriving."""
    return error_ratio / (1 - slo)


for slo in (0.99, 0.999, 0.9999):
    print(f"{slo:.2%} over 30 days: {budget_minutes(slo, 30):.1f} minutes")

print(f"1.44% errors against a 99.9% SLO: burn rate {burn_rate(0.0144, 0.999):.1f}")
```

<!-- check: output -->
```text
99.00% over 30 days: 432.0 minutes
99.90% over 30 days: 43.2 minutes
99.99% over 30 days: 4.3 minutes
1.44% errors against a 99.9% SLO: burn rate 14.4
```

Each extra nine cuts the allowed failure tenfold, which is why the cost climbs so fast.

## Alerting on burn rate

Burn rate is how fast, relative to the SLO, the service consumes its error budget. A burn rate of 1 means a constant error rate that leaves exactly zero budget at the end of the window: with a 99.9% SLO over 30 days, a constant 0.1% error rate.[^alert] The SRE Workbook recommends alerting on multiple burn rates and windows. Its starting numbers: page at 2% of budget consumed in one hour (burn rate 14.4) or 5% in six hours (burn rate 6), and open a ticket at 10% in three days (burn rate 1). It says the right numbers depend on the service and its baseline load.[^alert]

```yaml
groups:
  - name: slo-burn
    rules:
      - alert: ErrorBudgetFastBurn
        expr: |
          job:slo_errors_per_request:ratio_rate1h{job="web"} > (14.4 * 0.001)
          or
          job:slo_errors_per_request:ratio_rate6h{job="web"} > (6 * 0.001)
        labels:
          severity: page
      - alert: ErrorBudgetSlowBurn
        expr: job:slo_errors_per_request:ratio_rate3d{job="web"} > 0.001
        labels:
          severity: ticket
```

That follows the workbook's own configuration, written as a Prometheus rule file; the `job:slo_errors_per_request:ratio_rate*` recording rules are yours to define. The workbook's reasoning for paging versus ticketing is that if an issue will exhaust the budget within hours or a few days an active notification is appropriate, and otherwise a ticket for the next working day suffices.[^alert] It also warns that these approaches can misbehave for low-traffic services, where a few failed requests are a large fraction of the total.[^alert]

## Making a service more reliable

Not everything is an alert. The usual levers, each covered elsewhere: time-outs, retries with limits and idempotency ([retries, idempotency and timeouts](../backend/retries_idempotency_and_timeouts.md)); shedding load before collapse ([rate limiting and load shedding](../backend/rate_limiting_and_load_shedding.md)); gradual rollouts that can be reversed ([Kubernetes](kubernetes.md)); and recovery from data loss ([backups and recovery](backups_and_recovery.md)). The measurements come from [observability](observability.md), and when the budget is gone the response is [incident response](incident_response.md) followed by a postmortem.

## What bites

- **An SLO nobody uses.** Tie it to decisions: release freezes, priorities, on-call load.
- **SLIs from the inside only.** A service can be "up" while users cannot complete a purchase.
- **Too many SLOs.** Few, defended.
- **Paging on causes** such as high CPU rather than on user-visible symptoms.
- **Copying numbers.** The 14.4 and 6 above fit a 99.9% SLO over 30 days; derive your own for your window.

## References

[^risk]: Marc Alvidrez, *Embracing Risk*, in *Site Reliability Engineering*, Google. https://sre.google/sre-book/embracing-risk/ (accessed 2026-12-11).
[^slo]: Chris Jones, John Wilkes and Niall Murphy with Cody Smith, *Service Level Objectives*, in *Site Reliability Engineering*, Google. https://sre.google/sre-book/service-level-objectives/ (accessed 2026-12-11).
[^alert]: Google, *Alerting on SLOs*, in *The Site Reliability Workbook*. https://sre.google/workbook/alerting-on-slos/ (accessed 2026-12-11).
