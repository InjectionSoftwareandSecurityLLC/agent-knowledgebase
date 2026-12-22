---
name: validate_detections
description: >
  Validate that logging, Sigma rules and alert routing work end to end using
  detection-as-code CI fixtures (sigma-cli), atomic endpoint and cloud tests
  (Atomic Red Team, Stratus Red Team) and lab adversary emulation (Apache
  Caldera). Use when testing new detections, onboarding log sources or running
  purple-team checks.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/detection_and_monitoring/detection_validation.md
external:
  - path: ../../../offensive_security/SKILL.md
    by: author
    summary: >
      Authorized offensive security methodology and attack techniques. This
      skill covers defensive validation of our own logging and alerts only.
---

# Validate Detections

**Use this when:** adding or changing detection rules, onboarding a new log pipeline, or running a purple-team check to confirm alerts fire and reach a responder.

## Rules
- Never merge a detection rule without CI checks for metadata, conversion syntax, at least one positive (`must_alert`) fixture, and one near-miss negative (`must_not_alert`) fixture.
- Run adversary emulation (Atomic Red Team, Stratus Red Team, Apache Caldera) only in isolated lab VMs or dedicated sandbox cloud accounts—never against production customer workloads or unauthorized targets.
- Inspect every atomic test command before running it so test hosts do not download untrusted scripts or leak internal details to external URLs.
- Notify anyone watching the pager or commercial EDR console before starting live validation tests.
- Clean up every test artifact (test users, keys, scheduled tasks, cloud resources) immediately after each run.
- Keep offensive attack tradecraft out of defensive playbooks; reference [offensive security](../../../offensive_security/SKILL.md) when planning authorized attack simulation.

## Steps
1. **CI validation (every PR):** run rule lint (`title`, UUIDv4 `id`, `status`, `level`, ATT&CK `tags`), `sigma convert` for your SIEM backend, and `sigma match` against positive fixtures and `--fail-on-match` against negative fixtures.
2. **Scope the live test:** pick one ATT&CK technique, name the disposable test VM or sandbox cloud account, record the start UTC timestamp, and state which log event, rule, and alert channel must fire.
3. **Detonate a single technique:**
   - **Host / endpoint:** run one inspected test from Atomic Red Team (directly or via `Invoke-Atomic`) on the test VM.
   - **Cloud / Kubernetes:** run `stratus warmup`, `stratus detonate`, and immediately `stratus cleanup` with Stratus Red Team in a sandbox account.
   - **Multi-stage lab drill:** run an Apache Caldera adversary profile in a dedicated lab range when testing multi-step correlation and IR playbooks.
4. **Verify all three hops:** confirm (a) raw telemetry arrived in the log store, (b) the converted detection rule triggered, and (c) the alert paged or landed in the expected digest.
5. **Classify and fix gaps:** log whether the test *alerted*, *logged only* (rule/mapping bug), *missed telemetry* (sensor/audit gap), or was *blocked* by hardening; patch the gap, save the real captured JSON event as a new CI fixture, and re-test.
6. **Confirm cleanup:** verify `stratus cleanup` / `revert` and host cleanup succeeded with no lingering test accounts or rules.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Detection-as-code CI rule testing | `sigma-cli` (`sigma match` / `convert`) | Custom Python/pytest fixture runner | LGPL-2.1; `--fail-on-match` turns negative near-miss fixtures into a CI gate |
| Endpoint atomic technique tests | Atomic Red Team | Manual single commands in a test VM | MIT; 1,900+ ATT&CK-mapped tests; run via shell/PowerShell or `Invoke-Atomic` |
| Cloud & Kubernetes attack validation | Stratus Red Team | Manual sandbox CLI scripts | Apache-2.0; self-contained binary with `warmup`, `detonate`, `revert`, `cleanup` |
| Multi-step adversary emulation | Apache Caldera (Incubating) | Chained Atomic Red Team tests | Apache-2.0 (origin MITRE); C2 + plugins for lab exercises; heavier than needed for CI |

## Decisions
- If a rule passes CI fixtures but fails to fire on a live atomic test → check field names and pipeline normalization in the SIEM, then replace synthetic fixtures with the real captured event.
- If live detonation produces no raw log event → fix host/cloud audit settings first ([security_logging](../security_logging/SKILL.md), [monitor_endpoints](../monitor_endpoints/SKILL.md)) before editing rules.
- If a test environment shares an alerting channel with production → tag test hosts clearly and announce the maintenance window so responders do not treat a drill as an active breach.
- If unsure → grill the maintainer.
