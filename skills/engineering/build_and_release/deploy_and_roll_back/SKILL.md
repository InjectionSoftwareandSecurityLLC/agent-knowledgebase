---
name: deploy_and_roll_back
description: >
  Put a new version into production in a controlled way and undo it fast if it
  misbehaves: pick a strategy, define success signals first, watch, decide.
  Use for any production or shared-environment deployment, and for rollbacks.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/build_and_release/deployment_strategies.md
external: []
---

# Deploy and Roll Back

**Use this when:** deploying a service or site, changing production configuration, or reversing a bad release. Scope: universal; a project's own deploy tooling and runbook win.

## Rules
- **A production deploy needs the maintainer's explicit go-ahead,** each time.
- **Deploy a built, tested artifact** that CI produced; never build on the target. The artifact deployed is the one tested.
- **Know the way back before going forward.** Name the previous version, confirm its artifact still exists, and say whether you will roll back or roll forward.
- **Decide the pass or fail signals and thresholds before the deploy:** error rate, latency percentile, saturation, and a business check. Write them down.
- **Deploy small exposures first** (a canary share, one instance, or a flag off), then widen.
- **Configuration changes are deploys.** Stage them the same way as code.
- **Database changes are expand-only in the same release as the code that needs them.** Remove old structures in a later release, so the old code still runs against the new schema.
- **Deploy jobs run only from the main branch or a protected environment,** never on pull requests.
- **No deploy during an open incident** unless it is the fix.
- **Record what was deployed:** version, time, who approved, and the result.

## Steps
1. Preconditions: CI green on the exact commit, changelog updated, previous artifact available, migrations expand-only.
2. State the plan and the signals to the maintainer, and get approval.
3. Deploy to the smallest exposure. Kubernetes rolling update: apply the new image, then `kubectl rollout status deployment/<name>`.
4. Watch the signals for the agreed time. Compare the new version to the old, not to yesterday.
5. Widen in stages (for example a small share, then half, then all), watching at each stage.
6. Pass: finish the rollout, announce, and remove temporary flags soon after.
7. Fail: stop widening and go to the rollback steps below.

## Rolling back
1. Stop the rollout. Send traffic back (flip the flag off, switch the router back, or reduce the canary share to zero).
2. Kubernetes: `kubectl rollout undo deployment/<name>`, then `kubectl rollout status deployment/<name>`. This works only while old revisions are kept (`revisionHistoryLimit`, default 10; 0 disables rollback).
3. Confirm the signals return to normal.
4. Open an incident note: what changed, what failed, how it was detected.
5. Fix forward in a new version; do not redeploy the same artifact unchanged.

## Decisions
- If a data migration already ran and is not backward compatible → roll forward with a fix, not back.
- If the fix is one small, tested change and the pipeline is fast → roll forward; otherwise roll back.
- If an incident begins during a rollout → roll back first, diagnose afterwards.
- If the service has no usable health or readiness check → add one before relying on rolling updates.
- If no signals exist to judge the release → treat the first stage as a test of the monitoring and hold at a small exposure.
- If unsure → grill the maintainer.
