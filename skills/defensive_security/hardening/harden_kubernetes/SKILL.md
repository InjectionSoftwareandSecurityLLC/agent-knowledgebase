---
name: harden_kubernetes
description: >
  Harden Kubernetes clusters and workloads: Pod Security Admission, scoped
  RBAC, enforced NetworkPolicies, encrypted and externalized Secrets,
  admission policies, Cosign signature verification, API audit logging,
  kube-bench and Kubescape. Use when standing up, auditing or deploying to
  a Kubernetes cluster.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/hardening/kubernetes_security.md
external: []
---

# Harden Kubernetes

**Use this when:** configuring a Kubernetes cluster, reviewing cluster RBAC/network/secret hygiene, or adding admission and runtime controls.

## Rules
- Apply container-level hardening to every workload ([harden_containers](../harden_containers/SKILL.md)).
- Enforce Pod Security Admission on every application namespace: test with `warn`/`audit` at `restricted`, enforce `baseline`, then `restricted`.
- Scope RBAC with `Role`/`RoleBinding` and explicit verbs; keep `cluster-admin` and `system:masters` break-glass only.
- Apply default-deny ingress and egress `NetworkPolicy` per namespace, and verify your CNI plugin actually enforces it.
- Enable `etcd` encryption at rest; never store plain `Secret` YAML in Git.
- Enable API server audit logging (`Metadata` minimum, never log `Secrets` request/response bodies) and ship logs off-cluster ([security_logging](../../detection_and_monitoring/security_logging/SKILL.md)).
- When using Cosign for private images, use your own keys/KMS instead of public Fulcio/Rekor keyless mode if signer or image metadata is sensitive.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Cluster & manifest scanning | Kubescape | `kube-bench` for CIS Kubernetes Benchmark node/control-plane checks; `trivy k8s` | Apache-2.0; free, self-hosted; Kubescape checks NSA-CISA, CIS & MITRE; stays local unless account ID is set |
| Admission policy enforcement | Kyverno | OPA Gatekeeper (Rego); built-in `ValidatingAdmissionPolicy` (CEL) for simple rules | Apache-2.0; free, self-hosted; Kyverno uses YAML and verifies image signatures |
| GitOps secret management | External Secrets Operator | Sealed Secrets (`kubeseal`) when no external secret manager is used | Apache-2.0; free, self-hosted; ESO pulls from AWS/Vault/GCP/Azure; Sealed Secrets encrypts per-cluster |
| Image signature verification | Cosign | Notary / Notation | Apache-2.0; free; keyless mode writes to public Rekor log, use own keys/KMS for private images |
| Runtime syscall detection | Falco | Kubescape runtime sensor (Inspektor Gadget) | Apache-2.0; free, self-hosted; needs a SIEM/log sink to be actionable |

## Steps
1. Harden the underlying nodes and container runtime ([harden_linux_host](../harden_linux_host/SKILL.md), [harden_containers](../harden_containers/SKILL.md)); isolate control-plane ports or use a private managed API endpoint.
2. Label application namespaces for Pod Security Admission (`warn`/`audit: restricted`, `enforce: baseline`, then `enforce: restricted`).
3. Audit RBAC for wildcard verbs, `cluster-admin` bindings and unnecessary Pod-creation/Secret-read grants.
4. Confirm your CNI supports `NetworkPolicy`, deploy default-deny ingress/egress policies, and test that blocked Pod-to-Pod traffic fails.
5. Turn on `etcd` encryption at rest and migrate Git-stored secrets to External Secrets Operator or Sealed Secrets.
6. Enable API server audit logs (excluding Secret bodies) and ship them off-cluster.
7. Run `kubescape scan` in CI and on the cluster, plus `kube-bench` on nodes ([audit_configuration](../audit_configuration/SKILL.md)); add Kyverno + Cosign verification when ready to enforce policy-as-code.

## Decisions
- If the cluster is managed (EKS/GKE/AKS) → skip control-plane checks in `kube-bench` and lock down the provider's API endpoint access instead.
- If a workload needs host access or elevated capabilities → put it in a dedicated namespace with `baseline` or `privileged` and a documented exception, never weaken the default namespaces.
- If unsure → grill the maintainer.
