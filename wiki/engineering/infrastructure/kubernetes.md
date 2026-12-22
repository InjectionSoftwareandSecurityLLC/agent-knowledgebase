---
title: Kubernetes
summary: The few objects an application team actually uses (Pod, Deployment, Service, Secret), how rollouts, probes and resource settings behave, and where Kubernetes is more than a project needs.
sensitivity: public
skills:
  - ../../../skills/engineering/infrastructure/deploy_service/SKILL.md
  - ../../../skills/engineering/infrastructure/expose_service_securely/SKILL.md
external: []
last_verified: 2026-12-11
---

# Kubernetes

> **In short:** Kubernetes keeps a cluster matching a declared desired state. An application is usually a Deployment (which keeps a set of identical Pods running and replaces them gradually on change) behind a Service (a stable address for those Pods). Probes tell it when a Pod can take traffic, and resource requests and limits tell it where Pods fit.

Kubernetes is a system for running containers across many machines. It restarts containers that fail, replaces them, and avoids advertising them to clients until they are ready.[^overview] The cost is a large API surface and a cluster to operate, so the honest first question is whether one host running [Compose](compose_and_local_stacks.md) or a managed platform would do. That is a judgement; the rest of this page assumes you have a cluster.

## The objects you meet first

| Object | What it is |
|---|---|
| Pod | The smallest deployable unit: a group of one or more containers with shared storage and network resources.[^pods] |
| Deployment | Manages a set of Pods for an application workload, usually one that does not keep state.[^deploy] |
| Service | A stable way to reach a changing set of Pods.[^service] |
| Secret | An object for confidential data, with caveats below.[^secret] |

You do not create Pods by hand. A Deployment describes a desired state, and its controller moves the actual state toward it at a controlled rate.[^deploy] Pods come and go, and each has its own IP address, so the Pods running at one moment can differ from those a moment later.[^service] A Service exists to solve that: clients use the Service, not individual Pod addresses.[^service]

## A Deployment

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
spec:
  replicas: 3
  selector:
    matchLabels:
      app: web
  template:
    metadata:
      labels:
        app: web
    spec:
      containers:
        - name: web
          image: registry.example.com/web:1.4.2
          ports:
            - containerPort: 8080
          resources:
            requests:
              cpu: 100m
              memory: 128Mi
            limits:
              memory: 256Mi
          startupProbe:
            httpGet: { path: /healthz, port: 8080 }
            failureThreshold: 30
            periodSeconds: 2
          readinessProbe:
            httpGet: { path: /ready, port: 8080 }
            periodSeconds: 5
          livenessProbe:
            httpGet: { path: /healthz, port: 8080 }
            periodSeconds: 10
```

The `selector` must match the labels in the Pod template. The image tag is a specific version, not `latest`, for the reasons in [containers and images](containers_and_images.md).

## Rollouts

Changing the Pod template creates a new ReplicaSet. The Deployment scales it up while scaling the old one down, replacing Pods at a controlled rate.[^deploy] How aggressive that is depends on `maxUnavailable`, which defaults to 25%, and a bad rollout is stopped automatically from scaling up further, depending on that setting.[^deploy] `kubectl rollout status deployment/web` follows a rollout, and `kubectl rollout undo deployment/web` returns to the previous revision.[^deploy]

Notice what this does not check. The rollout can only judge a release by what the probes report. Without a readiness probe there is no application-specific signal, so a release that starts but cannot serve may still go out; that is a judgement from how the probes are defined.

## Probes

Three probes with three jobs:

- **Liveness** detects a container that has reached a broken state it cannot recover from, so it can be restarted.[^probes]
- **Readiness** is for an application that is temporarily unable to serve, for example while loading data or when an outside service is down. A Pod reporting not ready receives no traffic through Services, and it is not killed.[^probes] Readiness probes run for the container's whole life.[^probes]
- **Startup** protects slow starters: set it with the same check and a `failureThreshold * periodSeconds` long enough to cover the worst-case start, so the liveness probe does not kill the application before it is up.[^probes]

The classic mistake is a liveness probe that checks a dependency such as the database. When the database is down, every Pod fails liveness, all restart, and a dependency outage becomes your outage. Reserve liveness for conditions that a restart can fix. This is a design judgement; the documentation only defines what each probe does.

## Requests and limits

A request tells the scheduler where a Pod fits; it picks a node using it.[^resources] A limit is enforced by the kubelet so the container cannot use more than the limit, and the kubelet reserves at least the request amount for the container.[^resources] Memory limits are enforced by the kernel with out-of-memory kills.[^resources] The sample sets a memory limit and no CPU limit, which is one common choice and a debated one; the documentation describes the mechanisms rather than recommending either.

## Secrets are not encrypted by default

Kubernetes Secrets are by default stored unencrypted in the API server's data store (etcd), and anyone with API access, or with access to etcd, can read them. Anyone who may create a Pod in a namespace can read any Secret there, including indirectly by creating a Deployment.[^secret] The documentation's minimum steps include enabling encryption at rest and least-privilege RBAC for Secrets.[^secret] Treat a Secret object as a delivery mechanism, not a vault; see [cloud networking and identity](cloud_networking_and_identity.md) for identity-based alternatives.

## Getting traffic in

A Service gives Pods a stable address inside the cluster. For traffic from outside, the Ingress API is generally available, but it has been frozen: no further changes, no plans to remove it, and the project recommends Gateway instead.[^ingress] Separately, the Ingress NGINX controller was announced for retirement, with best-effort maintenance to March 2026 and no releases, bug fixes or security fixes after.[^retire] The announced date has passed, so a cluster still running it should be checked and moved to a maintained controller. See [reverse proxies and TLS](reverse_proxies_and_tls_certificates.md).

## What bites

- **No readiness probe**, so rollouts cannot tell good from bad.
- **No memory limit**, so one leak affects the node; or a limit set below real use, so the container is killed repeatedly.
- **Secrets committed as YAML.** A base64 string is an encoding, not protection.
- **Treating Pods as durable.** Local files vanish on replacement; use a persistent volume, and see [backups and recovery](backups_and_recovery.md).

## References

[^overview]: The Kubernetes Authors, *Overview*, Kubernetes Documentation. https://kubernetes.io/docs/concepts/overview/ (accessed 2026-12-11).
[^pods]: The Kubernetes Authors, *Pods*, Kubernetes Documentation. https://kubernetes.io/docs/concepts/workloads/pods/ (accessed 2026-12-11).
[^deploy]: The Kubernetes Authors, *Deployments*, Kubernetes Documentation. https://kubernetes.io/docs/concepts/workloads/controllers/deployment/ (accessed 2026-12-11).
[^service]: The Kubernetes Authors, *Service*, Kubernetes Documentation. https://kubernetes.io/docs/concepts/services-networking/service/ (accessed 2026-12-11).
[^secret]: The Kubernetes Authors, *Secrets*, Kubernetes Documentation. https://kubernetes.io/docs/concepts/configuration/secret/ (accessed 2026-12-11).
[^probes]: The Kubernetes Authors, *Configure Liveness, Readiness and Startup Probes*, Kubernetes Documentation. https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/ (accessed 2026-12-11).
[^resources]: The Kubernetes Authors, *Resource Management for Pods and Containers*, Kubernetes Documentation. https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/ (accessed 2026-12-11).
[^ingress]: The Kubernetes Authors, *Ingress*, Kubernetes Documentation. https://kubernetes.io/docs/concepts/services-networking/ingress/ (accessed 2026-12-11).
[^retire]: Tabitha Sable, *Ingress NGINX Retirement: What You Need to Know*, Kubernetes Blog, 2025. https://kubernetes.io/blog/2025/11/11/ingress-nginx-retirement/ (accessed 2026-12-11).
