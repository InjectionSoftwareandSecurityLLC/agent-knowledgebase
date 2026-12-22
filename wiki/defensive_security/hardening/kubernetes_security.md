---
title: Kubernetes Security
summary: "Hardening a Kubernetes cluster across its layers: Pod Security Admission, least-privilege RBAC, NetworkPolicies, Secrets encryption and GitOps secret tools, admission policy (Kyverno, Gatekeeper), Cosign image verification, API audit logging, kube-bench, Kubescape and Falco."
sensitivity: public
skills:
  - ../../../skills/defensive_security/hardening/harden_kubernetes/SKILL.md
external:
  - path: ../../engineering/infrastructure/kubernetes.md
    by: author
    summary: >
      Core Kubernetes objects (Pod, Deployment, Service, Secret) and rollouts;
      this article adds the cluster and workload hardening controls on top.
last_verified: 2026-12-21
---

# Kubernetes Security

> **In short:** Kubernetes defaults favor running workloads quickly over isolating them. Turn on Pod Security Admission at Baseline then Restricted, scope RBAC to namespaces and specific verbs, enforce default-deny NetworkPolicies (and verify your CNI actually implements them), protect Secrets at rest and out of Git, require signed images and admission policies, enable API audit logs, and scan the cluster with kube-bench and Kubescape.

Hardening individual containers is necessary but not sufficient once you run an orchestrator ([container hardening](container_hardening.md)). A cluster adds a control plane API, shared networking across every Pod, multi-tenant namespaces and cluster-wide roles that can read every Secret. The two primary baselines are the **CIS Kubernetes Benchmark** (checked with `kube-bench` in [hardening benchmarks and auditing](hardening_benchmarks_and_auditing.md)) and the **NSA/CISA Kubernetes Hardening Guidance** (originally released August 2021, updated to version 1.2 in August 2022), which frames cluster defense around pod security, network separation, authentication and RBAC, log auditing and supply-chain scanning.[^nsa-blog] The basics of Pods, Deployments and Services live in [Kubernetes](../../engineering/infrastructure/kubernetes.md).

## Pod Security Admission

Kubernetes replaces the deprecated `PodSecurityPolicy` with the built-in **Pod Security Admission** controller, configured with labels on each `Namespace`.[^psa] It enforces the three Pod Security Standards (`privileged`, `baseline`, `restricted` — described in [container hardening](container_hardening.md#when-you-scale-to-kubernetes)) using three independent modes:[^psa]

- **`enforce`:** violations cause the Pod to be rejected.[^psa]
- **`audit`:** violations trigger an audit annotation on the event in the audit log, while allowing the Pod.[^psa]
- **`warn`:** violations trigger a user-facing warning, while allowing the Pod.[^psa]

Because `enforce` applies to Pods while `audit` and `warn` also check higher-level workload objects like Deployments, the safe rollout order is `warn` and `audit` at `restricted` first, then `enforce: baseline`, then `enforce: restricted` once workloads run non-root with dropped capabilities and a read-only root filesystem.[^psa]

<!-- check: skip: needs kubectl and a cluster -->
```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: app-prod
  labels:
    pod-security.kubernetes.io/enforce: restricted
    pod-security.kubernetes.io/enforce-version: latest
    pod-security.kubernetes.io/audit: restricted
    pod-security.kubernetes.io/warn: restricted
```

## RBAC and control-plane isolation

Kubernetes Role-Based Access Control (RBAC) separates namespaced permissions (`Role` and `RoleBinding`) from cluster-wide permissions (`ClusterRole` and `ClusterRoleBinding`).[^rbac] Two rules prevent most privilege escalations:

- **Scope to a namespace and name exact verbs and resources.** Avoid wildcard `*` verbs or resources, and treat `cluster-admin` (and the `system:masters` bootstrap group) as break-glass access rather than daily developer permissions.[^rbac]
- **Watch indirect privilege paths.** Anyone permitted to create Pods in a namespace can mount Secrets in that namespace, so Pod-creation rights imply Secret-read rights there.[^secrets] Permissions to `escalate`, `bind`, `impersonate` or read `secrets` cluster-wide are effectively administrative.

On self-managed clusters, isolate control-plane ports so `etcd`, `kube-scheduler` and `kube-controller-manager` are reachable only from the API server and control-plane nodes, and put the API server endpoint behind your mesh VPN or private network rather than exposing it directly to the internet.[^nsa-blog] On managed clusters (EKS, GKE, AKS), use private API endpoints or strict authorized IP ranges.

## NetworkPolicies: verify the plugin enforces them

By default, every Pod in a cluster can connect to every other Pod across namespaces. A `NetworkPolicy` restricts ingress and egress by Pod selector, namespace selector and IP block.[^netpol]

**The silent trap:** "Network policies are implemented by the network plugin. To use network policies, you must be using a networking solution which supports NetworkPolicy."[^netpol] Creating `NetworkPolicy` objects on a cluster whose CNI plugin ignores them succeeds with zero warnings while allowing all traffic. Verify your CNI supports enforcement (for example Cilium or Calico) and test that a blocked Pod-to-Pod connection actually times out.

Start every application namespace with a default-deny ingress and egress policy, then add explicit allow rules for the ingress controller, DNS (UDP/TCP 53 to `kube-system`), and the specific backend ports needed.

## Secrets: etcd and GitOps

Kubernetes warns directly: "Kubernetes Secrets are, by default, stored unencrypted in the API server's underlying data store (etcd). Anyone with API access can retrieve or modify a Secret, and so can anyone with access to etcd."[^secrets] Base64 in manifests is encoding, not encryption: "The auth value there is base64 encoded; it is obscured but not secret."[^secrets]

Three practices cover secrets safely:

1. **Enable Encryption at Rest** in the API server (ideally backed by a cloud KMS provider) so Secrets in `etcd` are encrypted.[^secrets]
2. **Never commit plain Kubernetes `Secret` YAML to Git.** Choose one of two GitOps patterns:
   - **External Secrets Operator (ESO)** syncs secrets at runtime from an external manager (AWS Secrets Manager, HashiCorp Vault, Google Secret Manager, Azure Key Vault) into Kubernetes Secrets, keeping the source of truth outside the cluster.[^eso]
   - **Sealed Secrets** encrypts a Secret into a `SealedSecret` manifest using the in-cluster controller's public key so the encrypted file can live safely even in a public Git repository and can only be decrypted by the controller inside that target cluster.[^sealed]
3. **Restrict Secret RBAC** so workloads and developers can read only the Secrets in their own namespace.

## Admission policy and image verification

Pod Security Admission validates built-in Pod fields, not custom rules like banning `:latest` image tags, requiring approved registries or verifying image signatures. For that layer, add an admission controller:

- **Kyverno** (`kyverno/kyverno`): YAML-native policy engine that validates, mutates, generates and cleans up resources in admission and background scans, and verifies container image signatures.[^kyverno] Easiest for small platform teams already writing Kubernetes YAML.
- **OPA Gatekeeper** (`open-policy-agent/gatekeeper`): CNCF policy engine using Rego templates and Kubernetes CRDs (`ConstraintTemplate` and `Constraint`), with built-in audit reporting.[^gatekeeper] Fits teams already using Rego across Terraform or API gateways.
- **ValidatingAdmissionPolicy (built-in):** Kubernetes' native CEL-based admission policies cover simple checks without running an extra controller, and Kyverno notes it complements rather than replaces them.[^kyverno]

For supply-chain verification ([supply chain integrity](../devsecops/supply_chain_integrity.md)), sign built images in CI with **Cosign** (`sigstore/cosign`) and enforce signature verification at admission time with Kyverno or Gatekeeper before a Pod starts. **Confidentiality note:** Cosign's default keyless mode uses Sigstore's public Fulcio certificate authority and records entries in the public Rekor transparency log; for internal images where repository names or signer identities are sensitive, use Cosign with your own keys, KMS or a private PKI instead.[^cosign]

## Auditing, cluster scanning and runtime detection

- **API Server Audit Logs:** Enable Kubernetes auditing so API requests leave a trail of who changed RBAC, created Pods or read Secrets.[^audit] Kubernetes defines four levels: `None`, `Metadata` (user, timestamp, resource, verb — no bodies), `Request` (adds request body) and `RequestResponse` (adds both bodies).[^audit] Log `Metadata` for most resources and `Request` or `RequestResponse` for sensitive objects like RBAC changes, while keeping `Secrets` bodies out of audit logs (log `Metadata` only for Secrets so secret values are never copied into log storage). Ship logs off the cluster ([security logging and monitoring](../detection_and_monitoring/security_logging_and_monitoring.md)).
- **kube-bench** (`aquasecurity/kube-bench`): runs the CIS Kubernetes Benchmark checks against control plane and worker nodes (note that on managed clusters, control-plane checks do not apply to customer nodes).[^kubebench]
- **Kubescape** (`kubescape/kubescape`): CNCF incubating tool that scans clusters, YAML manifests and Helm charts against NSA-CISA, MITRE ATT&CK and CIS Benchmarks, and checks images via Grype.[^kubescape] Kubescape can run entirely locally and supports offline vulnerability databases; it sends scan results to a hosted dashboard only if you explicitly configure an account ID.[^kubescape]
- **Falco** (`falcosecurity/falco`): CNCF graduated runtime agent that monitors Linux kernel syscalls (via eBPF or kernel module) enriched with Kubernetes metadata to alert on unexpected shells, sensitive file reads or outbound connections inside running Pods, forwarding events off-host to a SIEM.[^falco]

## How to choose and tool maturity (as of 2026-12)

Start every cluster with built-in controls (**Pod Security Admission**, **RBAC**, **NetworkPolicies**, **etcd encryption**, **API audit logs**) and **Kubescape** (in CI on manifests and on the cluster) plus **kube-bench** on nodes. Add **External Secrets Operator** or **Sealed Secrets** for GitOps secrets, **Kyverno** when you outgrow Pod Security Admission or want image-signature enforcement with **Cosign**, and **Falco** once you have a log sink or SIEM ready to receive runtime alerts.

Release dates and last-push dates below come from each project's GitHub repository; none is archived.[^gh]

| Tool | What it is | License | Maintainer | Latest release | Last push |
|---|---|---|---|---|---|
| kube-bench | CIS Kubernetes Benchmark scanner | Apache-2.0 | Aqua Security | v0.17.0 (2026-11-30) | 2026-12-14 |
| Kubescape | Cluster and manifest posture scanner (NSA-CISA, CIS, MITRE) | Apache-2.0 | CNCF / Kubescape (ARMO) | v4.0.23 (2026-12-17) | 2026-12-21 |
| Kyverno | YAML-native admission and policy engine | Apache-2.0 | CNCF / Kyverno | v1.20.0 (2026-11-12) | 2026-12-21 |
| OPA Gatekeeper | Rego-based Kubernetes admission controller | Apache-2.0 | CNCF / Open Policy Agent | v3.24.0 (2026-12-09) | 2026-12-17 |
| External Secrets Operator | Syncs external secret stores into Kubernetes Secrets | Apache-2.0 | CNCF / External Secrets | helm-chart-3.0.0 (2026-12-18) | 2026-12-21 |
| Sealed Secrets | Encrypts Secrets for safe storage in Git | Apache-2.0 | Bitnami / Broadcom | v0.41.2 (2026-10-26) | 2026-12-18 |
| Cosign | Container image signing and verification | Apache-2.0 | Sigstore / Linux Foundation | v3.1.7 (2026-12-17) | 2026-12-18 |
| Falco | eBPF/syscall runtime threat detection | Apache-2.0 | CNCF / Falco | 0.45.2 (2026-10-29) | 2026-12-21 |

Note on External Secrets Operator: its GitHub `releases/latest` entry tracks the Helm chart tag (`helm-chart-3.0.0`), while the repository holds both controller and chart releases under active development.

## Checking manifests locally

Before deploying a Pod or Deployment manifest, you can catch missing `securityContext` hardening fields locally in Python alongside `kubescape scan`:

<!-- check: run -->
```python
import yaml

MANIFEST = """
apiVersion: apps/v1
kind: Deployment
metadata:
  name: api
spec:
  template:
    spec:
      containers:
        - name: api
          image: registry.example.com/api:1.2.0
          securityContext:
            runAsNonRoot: true
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
"""

doc = yaml.safe_load(MANIFEST)
containers = doc["spec"]["template"]["spec"]["containers"]
issues = []
for c in containers:
    sc = c.get("securityContext", {})
    if not sc.get("runAsNonRoot"):
        issues.append(f"{c['name']}: missing runAsNonRoot: true")
    if sc.get("allowPrivilegeEscalation") is not False:
        issues.append(f"{c['name']}: allowPrivilegeEscalation not false")
    if not sc.get("readOnlyRootFilesystem"):
        issues.append(f"{c['name']}: missing readOnlyRootFilesystem: true")
    drops = [x.upper() for x in sc.get("capabilities", {}).get("drop", [])]
    if "ALL" not in drops:
        issues.append(f"{c['name']}: capabilities.drop lacks ALL")

print(issues or "ok")
```

Output:

<!-- check: output -->
```
ok
```

## Further reading

- [Container Hardening](container_hardening.md): container-level settings (`USER`, `cap_drop`, `read_only`) that Pods build on.
- [Hardening Benchmarks and Configuration Auditing](hardening_benchmarks_and_auditing.md): running `kube-bench` and managing benchmark exceptions.
- [Supply Chain Integrity](../devsecops/supply_chain_integrity.md): image signing, provenance and registry pinning before admission.

## References

[^nsa-blog]: Kubernetes Blog, *A Closer Look at NSA/CISA Kubernetes Hardening Guidance* (with November 2023 update covering v1.0–v1.2). https://kubernetes.io/blog/2021/10/05/nsa-cisa-kubernetes-hardening-guidance/ (accessed 2026-12-21).
[^psa]: The Kubernetes Authors, *Pod Security Admission*, Kubernetes documentation. https://kubernetes.io/docs/concepts/security/pod-security-admission/ (accessed 2026-12-21).
[^rbac]: The Kubernetes Authors, *Using RBAC Authorization*, Kubernetes documentation. https://kubernetes.io/docs/reference/access-authn-authz/rbac/ (accessed 2026-12-21).
[^netpol]: The Kubernetes Authors, *Network Policies*, Kubernetes documentation. https://kubernetes.io/docs/concepts/services-networking/network-policies/ (accessed 2026-12-21).
[^secrets]: The Kubernetes Authors, *Secrets*, Kubernetes documentation. https://kubernetes.io/docs/concepts/configuration/secret/ (accessed 2026-12-21).
[^eso]: External Secrets Operator, *README*. https://raw.githubusercontent.com/external-secrets/external-secrets/main/README.md (accessed 2026-12-21).
[^sealed]: Bitnami, *Sealed Secrets README*. https://raw.githubusercontent.com/bitnami/sealed-secrets/main/README.md (accessed 2026-12-21).
[^kyverno]: Kyverno, *README*. https://raw.githubusercontent.com/kyverno/kyverno/main/README.md (accessed 2026-12-21).
[^gatekeeper]: Open Policy Agent, *Gatekeeper README*. https://raw.githubusercontent.com/open-policy-agent/gatekeeper/master/README.md (accessed 2026-12-21).
[^cosign]: Sigstore, *cosign README*. https://raw.githubusercontent.com/sigstore/cosign/main/README.md (accessed 2026-12-21).
[^audit]: The Kubernetes Authors, *Auditing*, Kubernetes documentation. https://kubernetes.io/docs/tasks/debug/debug-cluster/audit/ (accessed 2026-12-21).
[^kubebench]: Aqua Security, *kube-bench README*. https://raw.githubusercontent.com/aquasecurity/kube-bench/main/README.md (accessed 2026-12-21).
[^kubescape]: Kubescape, *README*. https://raw.githubusercontent.com/kubescape/kubescape/master/README.md (accessed 2026-12-21).
[^falco]: Falco, *README*. https://raw.githubusercontent.com/falcosecurity/falco/master/README.md (accessed 2026-12-21).
[^gh]: GitHub API, `repos/OWNER/REPO` and `repos/OWNER/REPO/releases/latest` for each project in the table (accessed 2026-12-21).
